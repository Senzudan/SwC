# Impact view: which files does a change reach?

The single-function view answers "does this change behave differently?". The
Impact view asks a different question: **when one file in a small project changes,
which other files behave differently?** It answers that question twice, with two
methods that are allowed to disagree, and it says up front that its coverage is
partial.

Three prepared projects, no pasted code, no generated inputs. This is a
deliberately small, inspectable demonstration, not an impact-analysis product.

## Two answers, kept apart

| Static (`ast` on both versions) | Meaning |
| --- | --- |
| `CHANGED` | This file defines a function whose source changed, or its module-level code changed. |
| `LINKED` | The analyser resolved every call on at least one path from a function here to a changed function. |
| `UNKNOWN` | A call on a path from here could not be resolved, so "unaffected" would be a guess. |
| `NO CALL PATH` | Every call the analyser saw was resolved and none reaches a change. **Not the same as unaffected** — see below. |

| Observed (both versions executed) | Meaning |
| --- | --- |
| `CHANGED` | On at least one prepared input, the recorded calls/returns/exceptions inside this file differed. |
| `SAME` | The file was entered, and every recording was identical on every prepared input. |
| `NOT EXERCISED` | No prepared input reached this file. Says nothing either way. |

`LINKED` is a claim about call sites. `SAME` is a claim about these inputs. Neither
is a claim of complete coverage, and the page prints that next to the result.

### "NO CALL PATH" is not "unaffected"

The label used to read `UNAFFECTED`. That was the wrong word: it sounds like a
promise about behaviour, when all the analyser can say is that no call site it
could resolve leads from this file to the change. So the label now reads
`NO CALL PATH` — the logic behind it is byte-for-byte the same, and the engine, the
page, the CLI and the JSON all use the new words.

`cart_pricing/formatting.py` is the case the demo is built around. It has no call
path to the changed function, and its recorded returns still change, because the
new discount makes the number it receives smaller. A file with no call path is a
file the static view cannot explain, not a file that is safe. The page says this in
its legend, and the CLI's reason line says *"no resolved call path to a changed
function"* rather than anything that could be read as "unaffected".

## The three prepared projects

Each lives in `web/examples/<key>/` as `meta.json` plus `old/` and `new/` trees.
`meta.json` carries the claims the tests assert. The bundle's order is the page's
order: `tools/build_impact_examples.py` pins `cart_pricing` first, so the Impact tab
opens on the cart project every time.

| Project | Files | Entry point | Changed | Static `UNKNOWN` | Observed |
| --- | --- | --- | --- | --- | --- |
| `cart_pricing` | `badge.py`, `cart.py`, `formatting.py`, `invoice.py`, `pricing.py` | `invoice.invoice_summary` | `pricing.py` | — | 4 changed, `badge.py` same |
| `date_formatting` | `calendar_view.py`, `dates.py`, `formatters.py`, `mailer.py`, `render.py`, `static_page.py` | `mailer.reminder` | `dates.py` | `render.py`, `mailer.py` | 4 changed, 2 not exercised |
| `input_validation` | `audit.py`, `fields.py`, `forms.py`, `messages.py`, `validators.py` | `forms.submit` | `validators.py` | `fields.py`, `forms.py`, `audit.py` | 4 changed, `audit.py` not exercised |

The four cases worth looking at, all asserted in `tests/test_impact_analysis.py`:

- **Linked but observed unchanged** (`cart_pricing`, `badge.py`). `badge.discount_badge`
  calls the changed `pricing.discount_for`, so the call graph links it. On both
  prepared totals the badge answers `"none"` / `"discount"` exactly as before, so
  observation says `SAME`. Reachable is not affected.
- **Unreachable but different** (`cart_pricing`, `formatting.py`). No call path to
  the change — it just formats whatever number it is given. The new discount makes
  the number smaller, so `formatting.money` is called with a different argument and
  its recorded return moves. Static reachability cannot see data flowing in.
- **Entered only by one version** (`input_validation`, `messages.py`). The old
  validator accepted the address, so `messages.error_text` was never called; the new
  one rejects it and the message is produced. The file's record differs because the
  old version has no record at all.
- **Dynamic dispatch** (`date_formatting`, `render.py`). `render.render_event` picks
  a formatter out of a module-level dict, so the analyser cannot say which function
  runs. It reports `UNKNOWN` with the line, the expression and the reason, and
  `mailer.py` inherits `UNKNOWN` because it calls `render.render_event`.
  `input_validation/fields.py` is the same story with
  `getattr(validators, "is_valid_" + name)`.

## The `swc diff` command

The page shows the same report for the three prepared projects. `tools/swc_diff.py`
prints it for any project of the same shape, from a prepared pair or from two git
revisions:

```sh
python tools/swc_diff.py --pair web/examples/cart_pricing
python tools/swc_diff.py --pair web/examples/cart_pricing --json /tmp/cart.json
python tools/swc_diff.py --repo . --base HEAD~1 --head HEAD --dir web/examples/cart_pricing/new
python tools/swc_diff.py --repo . --base HEAD~1 --head HEAD --dir path/to/flat/project \
    --spec runs.json --sandbox pyodide --fail-on-observed
```

- `--pair DIR` reads `meta.json` plus the `old/` and `new/` trees, exactly as the
  page's bundle does.
- `--repo/--base/--head/--dir` reads both revisions through `git show`, so the
  working tree is never consulted, and the directory must be flat (the project's
  parser resolves sibling modules only).
- `--spec runs.json` supplies prepared runs: `{"runs": [{"entry": "cart.checkout_total",
  "inputs": [[[200]]], "note": "one cart"}]}`. `inputs` is a list of argument lists;
  each run is called once per revision with a JSON copy of its arguments.
- `--sandbox auto|host|pyodide` chooses where both revisions execute. `auto` prefers
  the vendored Pyodide, because that is where student code runs; `host` skips the
  browser runtime for a faster loop.
- `--json PATH` writes the same document the page renders. `--fail-on-observed`
  exits 1 when at least one file's recording differs — the honest "did my change
  alter behaviour" gate for a demo, not a CI verdict.

The report uses one line per fact, and the words mean exactly what they mean on the
page:

| Line | What it asserts |
| --- | --- |
| `STATIC CHANGED` | This file defines a function whose source changed, or its module-level code changed. A deleted file is also `CHANGED`. |
| `STATIC LINKED` | A resolved call path from here reaches a changed function. The path is printed. |
| `STATIC UNKNOWN` | Something on the way could not be resolved, so "unaffected" would be a guess — including an import of a module that no longer exists, which fails before any call happens. |
| `STATIC NO CALL PATH` | Every call the analyser saw resolved, and none reaches the change. Not a claim that the file is unaffected. |
| `IMPORTS` / `IMPORTED-BY` | File-level import edges, direct and indirect, unioned across both revisions. **A lead, not evidence.** |
| `CALLS` | The resolved call path found in each revision. **A lead.** |
| `OBSERVED DIFFERENT` / `SAME` | Both revisions really ran on the prepared inputs and the recordings did (or did not) differ. **This is the evidence.** |
| `OBSERVED NOT EXERCISED` / `NOT TESTED` | No recording entered this file, or no run touched the project at all. Neither. |

Two lines are printed under every report: *"Observed is evidence. IMPORTS and CALLS
are leads. NOT TESTED is neither."* and *"Not complete impact coverage: prepared runs
and resolved call sites only."* They are not decoration — they are the difference
between this command and a tool that would tell a student their change is safe.

A run that raises on both revisions is reported as `Raised: … raised TypeError on both
revisions — not evidence either way` rather than being turned into a `SAME` verdict.
An import edge is not a call: `cart_pricing` prints `badge.py` as `LINKED` and
`SAME` in the same block, which is the whole point of keeping the two answers apart.

## How the static analysis works

`web/py/swc_project.py` parses both trees with `ast` and builds a per-function call
graph.

- **Changed functions**: each module's functions and methods are keyed by
  qualified name; a function is changed when its `ast.unparse` text differs, or when
  it was added/removed. Module-level code that is not an import or a definition is
  compared the same way.
- **Resolution**: a bare name resolves to a module-local function, an imported
  symbol in the project, or an external (standard-library/builtin) call. `mod.func`
  resolves when `mod` is an imported project module. `self.method` resolves inside a
  project class.
- **Unresolved, therefore `UNKNOWN`**: `getattr`/`setattr`/`vars`/`eval`/`exec`/
  `globals`/`__import__`, calls of a parameter or of a local variable (the dispatch
  table case), calls through a subscript (`FORMATTERS[style](...)`), calls of a
  computed expression, `import *`, relative imports, and project functions passed as
  callbacks.
- **Opaque, counted, not `UNKNOWN`**: method calls on values whose type is unknown
  (`value.strip()`, `TEXTS.get(key)`, `payload.items()`). They cannot reach a project
  function unless the value happens to be an instance of a project class, which this
  analyser does not track. Each file's count is reported as `opaque_calls` and
  repeated in a note, so the assumption is visible rather than hidden. Without this
  distinction every file would be `UNKNOWN` and the labels would say nothing.
- **Propagation**: `LINKED` when a function reaches a changed function through
  resolved project edges; `UNKNOWN` when it does not reach a change but does reach a
  function that the analyser cannot resolve. Reported paths are shortest-path strings
  such as `invoice.invoice_total -> cart.checkout_total -> pricing.discount_for`, so
  direct and indirect callers are distinguished in the evidence.

## How observation works

`_run_project` installs a project snapshot (`sys.modules` entries for the project
modules, restored afterwards), executes both trees, and calls the entry point with a
JSON round-trip copy of the prepared arguments, so one version cannot hand a mutated
list to the other.

`sys.settrace` records `call` (arguments fingerprinted), `return` (value
fingerprinted) and `exception` (type and message) events for every frame whose
filename starts with the project prefix — that is, for every function in every file
of the project, including functions reached through a dispatch table the static
analysis called `UNKNOWN`. Line events are switched off in the trace function
(`frame.f_trace_lines = False`), so the cost stays proportional to calls rather than
to lines. Events per file are capped at 300.

Two versions are compared per file, event by event, in order. The first difference is
reported as `old … / new …` with the input it came from. `sys.settrace` (rather than
`sys.setprofile`) is used because a profile hook cannot tell "returned `None`" from
"raised".

## What this view does not claim

- **Not complete impact coverage.** Three prepared projects, two or three prepared
  inputs each, resolved call sites only. `result["limits"]` carries that text and the
  page prints it with the result.
- `NOT EXERCISED` is an absence of evidence, not evidence of safety.
- A file can be `LINKED` and unchanged, or `NO CALL PATH` and changed. Both happen in
  the prepared set, on purpose.
- Prepared inputs travel to the sandbox as JSON, so a float argument written as
  `20.0` arrives as `20`. The prepared inputs avoid floats for that reason;
  `tests/test_impact_examples.py` enforces it. This was found by the Pyodide parity
  run below, which disagreed with the host on exactly those strings until the cart
  inputs were made integral.

## Verification

```sh
python -m pytest tests/test_impact_analysis.py tests/test_impact_examples.py -q   # 78 checks
python -m pytest tests/test_swc_diff_static.py tests/test_swc_diff_report.py \
    tests/test_swc_diff_git.py -q                                                 # 22 checks
node tools/impact_smoke.mjs                       # 33 DOM checks (jsdom, stubbed worker)
node tools/pyodide_impact_runner.mjs              # all three projects inside Pyodide
node tools/pyodide_worker_impact.mjs cart_pricing # web/worker.js itself, globals shimmed
python3 tools/build_impact_examples.py            # regenerate web/examples/index.json
```

Measured on this branch:

```text
78 passed                 impact analysis + example/bundle contract
33/33 DOM checks          tab switch, bundle fetch, guess gate, clearing, render, 12 s timeout
3/3 projects identical    host CPython 3.11.2 vs Pyodide 3.12.7 (audit hook installed)
worker glue               statuses booting → running, result identical to the engine's,
                          network probes leaked: 0, JS globals shadowed: 10
22 passed                 swc diff: imports, deleted modules, git revisions, report, JSON,
                          Pyodide and host agree on every label
```

The `swc diff` command is verified in host mode and through the vendored Pyodide
0.27.8; Docker parity is **not** claimed for it. The same labels and the same exit
codes come out of both runtimes on `cart_pricing`, and a git-mode run is exercised on
a throwaway two-commit repository in the tests.

What is **not** verified: a real browser. There is no Chromium binary in this
environment, so the CSP, the tab UI and the worker boot are exercised only through
jsdom with a stubbed worker plus a Node run of `web/worker.js` with shimmed globals.
`tools/verify_browser.mjs` still has to pass before anything is announced.

## Why this is not a general impact analyser

It has no type inference, no cross-module constant propagation, no decorator or
monkeypatch modelling, no `importlib`, no generated code, and it only runs prepared
projects. It is a demonstration that the two answers are different and that the
static answer cannot be quietly upgraded into a safety claim.
