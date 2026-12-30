# Pyodide prototype: See What Changes without Docker

Status: **prototype, not deployed**. Nothing in this document claims a browser has
executed the page; the verification table below says exactly what has run and
what has not.

## What this is

A static site that keeps the guess-then-reveal flow of the Docker prototype and
replaces the container with Python compiled to WebAssembly (Pyodide 0.27.8,
CPython 3.12.7) running inside a dedicated Web Worker.

- No server-side execution. No API. No upload: the submitted code never leaves the
  browser tab.
- Same three verdicts, same evidence, same seed conventions as `src/swc/compare.py`.
- The worker is **used once per comparison** and terminated when the answer arrives
  or when the wall-clock limit expires (6 s).
- The worker is served with its own Content-Security-Policy that permits exactly one
  origin — the page's own — and the runtime's JavaScript network APIs are removed
  before any submitted code runs.

```
web/
  index.html         guess-then-reveal page (no inline script, CSP-compatible)
  app.js             UI state machine, one worker per run, 6 s watchdog
  worker.js          boots Pyodide, applies the guard, then answers exactly one run
  py/swc_engine.py   comparison engine: deterministic, stdlib only
  py/swc_guard.py    in-worker network lockdown + self-probe
  style.css
tools/
  serve_web.py       static server that sets the headers the sandbox depends on
  vendor_pyodide.py  copies Pyodide from node_modules into web/vendor (gitignored)
  ui_smoke.mjs       page logic in jsdom, worker stubbed (18 checks)
  pyodide_probe.mjs  network probe inside real Pyodide, with a negative control
  pyodide_case_runner.mjs / .py   one corpus case in a fresh Pyodide, under lockdown
  run_differential.py             every corpus case, both implementations, diffed
  verify_browser.mjs              browser CSP/timeout/state test (needs Chromium)
```

## Run it locally

```sh
npm install                  # pyodide 0.27.8, plus jsdom for the page-logic test
python3 tools/vendor_pyodide.py
python3 tools/serve_web.py --port 8000 --allow-embedding
# open http://127.0.0.1:8000
```

`--allow-embedding` relaxes **only** `frame-ancestors` so the page can sit in a
preview iframe; the deployed configuration keeps `frame-ancestors 'none'`. The
worker policy is identical either way.

Tests (the Docker tests in `tests/test_runner.py`, `tests/test_pairs.py` and
`tests/test_webapp.py` still need Docker and are not part of this run):

```sh
python -m pytest tests/test_engine_contract.py tests/test_engine_parity.py \
                 tests/test_web_csp.py tests/test_web_assets.py \
                 tests/test_guard_host.py tests/test_web_runtime.py -q
python tools/run_differential.py          # regenerates docs/pyodide-differential-report.md
```

## Why the engine is a port, not a rewrite

`web/py/swc_engine.py` keeps the contract of `swc.compare`:

| Concern | Kept identical |
| --- | --- |
| Verdicts | `DIFFERENT`, `NO DIFFERENCE FOUND`, `NOT TESTED` |
| Evidence | `status`, `value`, `fingerprint` (type tag), `return_type`, `input_after`, `mutated`, `stdout` |
| Outcome signature | value/exception, return type or exception type, frozen fingerprint, stdout, post-call arguments, `0x…` addresses normalised |
| Argument rules | one top-level function, positional only, no defaults/varargs; annotations read with `ast`; unannotated lists typed from the sample input |
| Error wording | `could not derive input strategies: …`, `… is unsupported in the sandbox: …`, `No differing input among N …` |
| Seeds | `seed` is echoed and fully determines the candidate sequence |

Two deliberate differences, both reported to the UI rather than hidden:

1. **Input generation.** Hypothesis is not available in the browser. The prototype
   uses a deterministic edge battery (`0, ±1, 256, 2**60+1, ±10**30`, `""`, unicode,
   empty/short/repeated lists, …) followed by seeded random draws. `inputs_tried`
   is therefore not comparable to a Hypothesis run count.
2. **Timeouts.** Nothing inside CPython can preempt `while True: pass`. The engine
   checks a cooperative budget between candidates; the page enforces the hard limit
   by terminating the worker.

`tests/test_engine_parity.py` compares the in-browser evaluator against the *actual*
program the Docker runner executes (`src/swc/runner.py::_CONTAINER_PROGRAM`) on 37
cases, including sets, tuples, generators, `SystemExit`, `RecursionError`, memory
addresses in messages, mutation and printed output.

The engine adds `value_repr` and `display` strings so the page shows exactly what
Python saw: once a result crosses into JavaScript, `10**30` becomes `1e+30` and `1.0`
becomes `1`. The differential harness ignores those display-only fields.

## Security model

Four layers, in the order a hostile input meets them:

| Layer | What it does | Where |
| --- | --- | --- |
| 1. Page CSP | `default-src 'none'`, `script-src 'self'`, `worker-src 'self'`, `connect-src 'self'`, no inline script, no `unsafe-eval` | `tools/serve_web.py`, `tests/test_web_csp.py` |
| 2. Worker CSP | the worker script's own policy: `default-src 'none'`, `connect-src 'self'`, `worker-src 'none'`, `script-src 'self' 'wasm-unsafe-eval'` | same |
| 3. Runtime lockdown | after boot, every network-capable JS global (`fetch`, `XMLHttpRequest`, `WebSocket`, `EventSource`, `importScripts`, `WebTransport`, `RTCPeerConnection`, `Request`, `navigator.sendBeacon`) is replaced by a throwing stub; `sys.addaudithook` refuses `socket`/`ssl`/`urllib`/`http`/`subprocess`/`ctypes`/`pyodide.http` and `os.system`, `subprocess.Popen`, `ctypes.dlopen` events; modules Pyodide boots with are evicted from `sys.modules` so the hook is actually reached | `web/py/swc_guard.py` |
| 4. Disposal | one worker per run; terminated on result or timeout; the interpreter, its memory and any files it wrote in the in-memory filesystem are discarded | `web/app.js`, `web/worker.js` |

`connect-src 'self'` is not `'none'`: the worker must load the Python runtime from
its own origin before submitted code exists. The tightening that follows — removing
the JS APIs and evicting the network modules — means submitted code cannot use even
that one allowed origin. The probe measures this rather than asserting it:

```
control (lockdown not applied): canary requests 1, leaks 8
locked  (lockdown applied):     canary requests 0, leaks 0, probes blocked 11
```

The control is what makes the result meaningful: the same probe, aimed at a local
canary server, gets through when the lockdown is off.

What is **not** claimed: a Web Worker is not a security boundary against a browser
exploit, Pyodide's WASM sandbox is not a formal isolation proof, and there is no
memory or CPU quota beyond the 6-second kill and the browser's own limits. The
Docker path's read-only filesystem, 64 MiB memory cap, 32-process limit and dropped
capabilities have no equivalent here — they are simply absent.

## Verification status

| Check | Status |
| --- | --- |
| Engine matches the container program on 37 evidence cases | **executed, pass** (`tests/test_engine_parity.py`) |
| Engine contract, determinism, per-evaluation state reset | **executed, pass** (`tests/test_engine_contract.py`) |
| Served CSP: page and worker, MIME types, traversal, single policy header | **executed, pass** (`tests/test_web_csp.py`) |
| Shipped code fits the policy (no inline script, no absolute URLs, one fetch site) | **executed, pass** (`tests/test_web_assets.py`) |
| Audit hook blocks network/process/native modules (subprocess, negative control) | **executed, pass** (`tests/test_guard_host.py`) |
| Network blocked inside real Pyodide, with a negative control | **executed, pass** (`tools/pyodide_probe.mjs`) |
| Page logic: guess gate, three verdicts, timeout termination, one worker per run | **executed, pass, in jsdom** (`tools/ui_smoke.mjs`) |
| All 40 corpus cases, both implementations, evidence diffed | **executed, 0 disagreements** (`tools/run_differential.py`) |
| Impact view: static labels vs prepared claims, all three projects | **executed, pass** (`tests/test_impact_analysis.py`) |
| Impact view: analysis and traces identical in Pyodide and on CPython, under lockdown | **executed, 3/3** (`tools/pyodide_impact_runner.mjs`) |
| Impact view: `web/worker.js` itself answers an impact request | **executed, pass** in Node with `postMessage`/`importScripts`/`fetch` shimmed (`tools/pyodide_worker_impact.mjs`) |
| Impact view: tabs, bundle fetch, guess gate, 12 s terminate-on-timeout | **executed, pass, in jsdom** (`tools/impact_smoke.mjs`) |
| Browser enforcement of CSP, real page, real Pyodide, real timeout | **not executed here** — no Chromium binary in the build environment and package installs unavailable. `tools/verify_browser.mjs` is committed and ready; do not claim this until it passes |
| Container isolation (read-only FS, memory/pids limits, capabilities) | **not applicable** to this path; unchanged Docker tests still need Docker |

Do not read "0 disagreements" as "the port is proven correct". It means that on this
corpus, on these 26 inputs per case, the two implementations reported identical
evidence and verdicts. The corpus is 40 invented cases; there is still no licensed,
frozen benchmark of real changes.

## The Impact view

The page has a second tab that runs three prepared multi-file projects instead of one
pasted function. It uses the same worker, the same lockdown and the same
one-worker-per-run rule; the worker gains one message type that calls
`swc_project.impact_json` instead of `swc_engine.compare_json`.

The analysis and its limits are documented in `docs/impact-view.md`. In short:
Python's `ast` produces a `CHANGED`/`LINKED`/`UNKNOWN`/`NO CALL PATH` label per file
from resolved call sites, `sys.settrace` records every call/return/exception per file
while both versions run on the prepared inputs, and the page shows both answers with
one prepared case where they disagree in each direction. Coverage is partial by
construction and labelled that way on the page and in the result document.

## Deploying later (not done)

Serve `web/` from a static host that can set headers, and copy the two policies
verbatim:

- `/` and `/index.html`: `DOCUMENT_CSP` from `tools/serve_web.py`
- `/worker.js`: `WORKER_CSP` from the same file — this header is the network limit
  and must not be dropped, weakened, or moved to a meta tag (meta tags do not apply
  to workers)
- `/vendor/*`: `Cache-Control: public, max-age=31536000, immutable`, and
  `application/wasm` for `.wasm`
- Also keep `X-Content-Type-Options: nosniff`, `Cross-Origin-Opener-Policy:
  same-origin`, `Cross-Origin-Embedder-Policy: require-corp`,
  `Cross-Origin-Resource-Policy: same-origin`

Netlify/Cloudflare `_headers`, Nginx `add_header`, or equivalent. Then re-run
`tools/verify_browser.mjs` against the deployed origin before any announcement.

## Known gaps

- Playwright/Pyodide first load is ~2.5 s (13 MB runtime); the page warms one spare
  worker after each run to hide it. On a slow connection the first reveal is slow.
- Only the Python standard library is available. Anything else becomes `NOT
  TESTED` — the honest verdict, but a real product limit.
- Deterministic generation covers common shapes (ints, floats, strings, bools,
  lists, dicts, `Optional`/unions by name). Arbitrary classes, files, env vars and
  closures are out of scope, exactly as in the Docker prototype.
- The shrinker is a greedy local rewriter, not Hypothesis's shrinker. It is
  deterministic, but it will not always find the minimal reproduction.
- Impact coverage is three prepared projects with prepared inputs. Treat `SAME` and
  `NOT EXERCISED` as statements about those inputs, never as a safety claim, and do
  not describe the view as complete impact analysis.
