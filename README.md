# See What Changes

See What Changes is a local teaching prototype for understanding what a Python function change does. A learner predicts whether two versions have the same or different behavior, then sees sandbox execution evidence.

## What it does

- Offers three built-in examples or accepts pasted old and new Python functions.
- Collects the learner's guess before comparison; editing code clears the guess and prior result.
- Shows `DIFFERENT` with an input and both observed outputs, or `No difference found in N tries.`
- A second **Impact** view opens on the `cart_pricing` project, then runs three prepared multi-file projects: the learner guesses which files change behaviour, then sees the `ast` call graph (`CHANGED` / `LINKED` / `UNKNOWN` / `NO CALL PATH`) next to what the sandbox observed per file (`CHANGED` / `SAME` / `NOT EXERCISED`). Coverage there is explicitly partial; see `docs/impact-view.md`.
- A `swc diff` command prints the same two answers for one prepared project or for two git revisions, and can write the report as JSON. It is a prototype script in `tools/`, not part of the installed package; see `docs/impact-view.md`.
- Runs submitted code only through Docker containers with `--network none`, a read-only filesystem, non-root UID, memory/process limits, and a five-second timeout.
- The outer FastAPI app runs on the host at `127.0.0.1`; it does not run in an outer container or mount a Docker socket. Do not expose it publicly.

## Two implementations in this repository

| | Docker path (`src/swc/`) | Static Pyodide path (`web/`) |
| --- | --- | --- |
| Execution | one container per evaluation, `--network none`, read-only FS, 64 MiB, 32 pids, 5 s | Pyodide 0.27.8 (CPython 3.12.7) in a Web Worker, network blocked by CSP and runtime lockdown, 6 s watchdog, one worker per run |
| Hosting | local FastAPI service on `127.0.0.1` | static files only; code never leaves the tab |
| Comparison engine | Hypothesis + `find()` | deterministic seeded generator with an explicit edge battery |
| Status | reference implementation; its tests need Docker | prototype; **not deployed** |

The Pyodide path is documented in `docs/pyodide-prototype.md`, its product
reasoning in `docs/product-response.md`, its differential results in
`docs/pyodide-differential-report.md`, and the multi-file Impact view in
`docs/impact-view.md`.

## Static Pyodide prototype (no Docker)

```sh
npm install                          # pyodide 0.27.8 + jsdom for the page-logic test
python3 tools/vendor_pyodide.py      # copies the 13 MiB runtime into web/vendor (gitignored)
python3 tools/serve_web.py --port 8000 --allow-embedding
# open http://127.0.0.1:8000
```

`--allow-embedding` relaxes only `frame-ancestors` so the page can be shown in a
preview iframe; the deployable configuration keeps `frame-ancestors 'none'`. The
worker script is served with its own stricter policy either way, so the network
limit is the worker's, not the page's.

Run the checks that do not need Docker:

```sh
python -m pytest tests/test_engine_contract.py tests/test_engine_parity.py \
                 tests/test_web_csp.py tests/test_web_assets.py \
                 tests/test_guard_host.py tests/test_web_runtime.py \
                 tests/test_app_state.py \
                 tests/test_impact_analysis.py tests/test_impact_examples.py \
                 tests/test_swc_diff_static.py tests/test_swc_diff_report.py \
                 tests/test_swc_diff_git.py -q
python tools/run_differential.py     # rewrites docs/pyodide-differential-report.md
python3 tools/build_impact_examples.py   # rewrites web/examples/index.json
```

Measured on this branch, in the environment described below:

```text
237 passed in 32.52s                   # eleven non-Docker suites, incl. Impact and swc diff
18/18 page-logic checks                # tools/ui_smoke.mjs (jsdom, stubbed worker)
33/33 impact DOM checks                # tools/impact_smoke.mjs (jsdom, real result document)
3/3 impact parity                      # host CPython 3.11.2 vs Pyodide 3.12.7, audit hook on
control 1 canary hit / 8 leaks         # tools/pyodide_probe.mjs, lockdown NOT applied
locked  0 canary hits / 0 leaks        # same probe with lockdown applied, 11 probes blocked
40/40 verdict agreement                # all 30 pairs + 10 holdout, 26 inputs each
0 evidence disagreements               # 2,080 comparisons, host CPython 3.11 vs Pyodide 3.12.7
```

### Verification status of the Pyodide path

| Check | Status |
| --- | --- |
| Evaluator matches the Docker container program on 37 evidence cases | executed, pass |
| Served CSP (page and worker), MIME types, path traversal, single policy header | executed, pass |
| Shipped JS fits that policy (no inline script, no absolute URLs, one fetch site) | executed, pass |
| Network blocked inside real Pyodide, with a negative control | executed, pass |
| Page logic: guess gate, three verdicts, 6 s timeout termination, one worker per run | executed, pass (jsdom) |
| All 40 corpus cases, both implementations, every evidence field diffed | executed, 0 disagreements |
| Impact: static labels and observed labels match the prepared claims in all three projects | executed, pass |
| Impact: the linked-but-observed-unchanged case (`badge.py`) is linked, entered and unchanged | executed, pass |
| Impact: analysis and traces identical in Pyodide and on host CPython, under lockdown | executed, 3/3 projects |
| Impact: `web/worker.js` runs the impact request with `postMessage`/`importScripts`/`fetch` shimmed | executed, pass (Node, not a browser) |
| Impact: page logic (tabs, bundle fetch, guess gate, 12 s terminate-on-timeout) | executed, pass (jsdom) |
| Impact: `swc diff` reports the same labels in host CPython and in Pyodide, exits 1 on `--fail-on-observed` | executed, pass |
| `swc diff` in git mode (changed function, whitespace-only commit, deleted module) | executed, pass on a throwaway two-commit repository |
| `swc diff` parity with the Docker path | **not claimed** — the command has no Docker runner |
| **Browser enforcement of the CSP on a real page with real Pyodide** | **not executed** — no Chromium binary was available in the build environment; `tools/verify_browser.mjs` is ready and must pass before any announcement |
| Container isolation (read-only FS, memory/pids, capabilities) | not applicable to this path; unchanged Docker tests still need Docker |

### Limits specific to this path

- Standard library only. Anything else is reported as `NOT TESTED`, not guessed at.
- No memory or CPU quota: the only resource control is the 6-second termination.
- A Web Worker is not a security boundary against a browser exploit. The network,
  process and native-code doors are closed and measured; the room is still the
  user's browser.
- Deterministic input generation is not Hypothesis. `inputs_tried` values are not
  comparable between the two paths; verdicts and evidence are.
- The Impact view covers **three prepared projects with prepared inputs only**. Its
  static labels come from resolved call sites (dynamic dispatch is `UNKNOWN`), and
  method calls on values of unknown type are treated as outside the project. It is
  not complete impact coverage and never says it is. Prepared inputs travel as JSON,
  so float arguments lose their `.0`; the prepared inputs are integral.

## Setup from a clean clone

Requirements: Python 3.12 and Docker Engine.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[test,web]'
docker build -t swc-python:phase0 .
python -m pytest -q
python tools/run_phase2.py
python -m swc.webapp
```

Open `http://127.0.0.1:8501`. The FastAPI service requires local Host/Origin, JSON requests, caps request/code sizes, and allows one comparison at a time. Streamlit `app.py` remains in the repository; the static page is served by FastAPI.

## Measured local verification

From a fresh local clone on the current web-app branch:

```text
45 passed in 34.66s
```

The 30-pair Phase 2 run recorded `22 DIFFERENT`, `8 NO DIFFERENCE FOUND`, and `0 NOT TESTED`.

## Dataset caveats

- **All 30 cases in `data/pairs/` are invented examples.** No real open-source bug-fix benchmark is included.
- **The 30-pair results were not a clean blind test.** Input-generation rules were changed after earlier scores were reviewed.
- The `no_change` labels for `pair_04` and `pair_09` were wrong: saved sandbox observations show different outputs. Labels were not edited.
- The 10 holdout cases are invented and their metadata has no labels. Their one-run `DIFFERENT` findings are not an accuracy result; misses and false alarms cannot be calculated.
- AI prediction is **not evaluated**. No model calls were made in the clean-clone verification.
- Student results: ___ participants; ___ correct; median completion time ___ .

## Limits and next steps

Finite generated input searches do not prove equivalence. Programs needing external files, packages, network, databases, or project setup may be unsupported and should be marked `NOT TESTED`. Container isolation is not a formal guarantee against every escape. Keep code execution local.

Next: conduct a consent-based local learner study; create a licensed, frozen benchmark before claiming accuracy; evaluate AI predictions only after an explicitly approved provider configuration and budget.

## Product direction

**Vision:** Nobody should accept a change they don't understand.

- **Now:** guess-then-run for a single Python function; students should complete it unaided.
- **1–3 months:** course exercises and common wrong guesses, adopted repeatedly by one lecturer or club.
- **3–9 months:** a VS Code or pull-request check used unprompted by developers.
- **Long term:** behavior evidence attached to changes made by AI agents, validated against team willingness to pay.

## Screenshot

A genuine screenshot is not yet available; previous local capture attempts produced blank images or failed due to unavailable display capture. Replace this placeholder with a real capture before publication.

```text
[Local screenshot of Guess what this change does goes here]
```
