# See What Changes

See What Changes (SwC) is a Python learning prototype. It asks learners to predict what a code change will do before running both versions and examining evidence. It has an eight-change challenge, a function comparison workspace, and a multi-file Whole project view.

## Start with the eight-change challenge

The first screen is an eight-change challenge. Before running a comparison, choose **Same** or **Different**. One click locks the prediction and runs both versions. Progress and score remain visible as you work through the examples.

The result appears in plain language first. Open **Details** for the seed, evaluations, runtime information, tested inputs and supporting evidence. “No difference found” means only that no difference appeared among the tested inputs; it is not proof that the functions are equivalent.

The **Paste your own** tab compares old and new versions of one Python function. The **Whole project** tab lets you predict which files will behave differently in one of three prepared examples:

- cart_pricing
- date_formatting
- input_validation

Whole-project output keeps static call-path analysis separate from observed behaviour. CHANGED, LINKED, UNKNOWN and NO CALL PATH describe the source graph. CHANGED, SAME and NOT EXERCISED describe only the prepared runtime inputs. A file can be linked and behave the same, or have no resolved link and still change when run.

The prepared projects are teaching examples, not a benchmark of real-world bug fixes. They do not establish complete impact coverage.

## Implementations

| | Docker-backed function app | Browser-based Pyodide prototype |
| --- | --- | --- |
| Code | src/swc/ | web/ |
| Execution | Docker container per evaluation | Pyodide in a Web Worker |
| Input generation | Hypothesis | Deterministic seeded generator and edge battery |
| Interface | Local FastAPI app | Static web page |
| Verification boundary | Docker-dependent tests and local runs | Node/jsdom and real Chromium checks |

The browser path supports the Python standard library only. Unsupported imports or code requiring files, databases, additional packages or network access are reported as NOT TESTED. The two execution paths use different runtimes and input generators; their generated inputs are not directly comparable.

## Run locally

### Browser prototype

Requirements: Python 3, Node.js 22 or later, and npm.

    npm ci
    npm run build:pages
    python3 tools/serve_web.py --port 8000

Open http://127.0.0.1:8000.

### Docker-backed app and tests

Requirements: Python 3.12 and Docker Engine.

    python3.12 -m venv .venv
    . .venv/bin/activate
    python -m pip install -e ".[test,web]"
    docker build -t swc-python:phase0 .
    python -m pytest -q
    python -m swc.webapp

Open http://127.0.0.1:8501.

## Build and verification

The Pages build uses npm ci and the committed package-lock.json, then vendors and verifies the pinned Pyodide 0.27.8 runtime. Cloudflare Pages output is web/.

Run the same checks used in GitHub Actions:

    npm ci
    npm audit --audit-level=high
    npm run build:pages
    python -m pytest -q
    npm run verify:ui
    npm run verify:impact
    CHROME_PATH=/usr/bin/chromium npm run verify:browser

The Python tests require Docker and the swc-python:phase0 image. The browser check requires a real Chromium binary; jsdom tests do not replace browser verification. GitHub Actions runs the dependency audit, build, Python suite, DOM smoke checks and real-browser verification on pull requests and pushes to main.

## Limitations

- Prepared examples and the 30 pair cases in data/pairs/ are invented. They are not a real-world bug-fix benchmark.
- Runtime results apply only to the inputs tried. SAME is not proof of equivalence; NOT EXERCISED means the prepared run did not enter that file.
- Static analysis covers resolved call sites only. NO CALL PATH does not mean unaffected; unresolved dynamic behaviour may be labelled UNKNOWN.
- The browser path supports the Python standard library only. Unsupported imports and dependencies are reported as NOT TESTED.
- The in-browser worker lifecycle and network restrictions are not a formal isolation proof. The browser process hosting the page is still involved.
- AI prediction is not evaluated. No model accuracy, reliability or complete-impact claim is made.

## Product direction

**Nobody should accept a change they don't understand.**

The current product is a learning prototype: predict first, compare, and inspect evidence with its limitations. Course exercises, editor integration, and pull-request workflows are future directions, not current capabilities.
