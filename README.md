# See What Changes

See What Changes is a local Python learning prototype. It asks the learner to predict what a code change will do before showing comparison evidence. It also includes a multi-file **Impact** view that separates static call-path analysis from observed behaviour on prepared inputs.

## Start with Impact: cart_pricing

The Impact view opens on `cart_pricing`. The learner predicts which files will be affected, then sees two separate answers:

- **Static:** `CHANGED`, `LINKED`, `UNKNOWN`, or `NO CALL PATH`, based on Python AST analysis and resolved call sites.
- **Observed:** `CHANGED`, `SAME`, or `NOT EXERCISED`, based on running old and new project versions on the prepared inputs.

In the cart example, `badge.py` is linked to the changed function but is observed unchanged on the prepared inputs. `formatting.py` has no resolved call path to the changed function but its recorded behaviour changes. This demonstrates why static reachability and runtime observations must remain separate. Neither is complete impact coverage.

The other prepared projects are `date_formatting` and `input_validation`. Details and label definitions are in [docs/impact-view.md](docs/impact-view.md).

## Guess-first function comparison

The function-comparison view offers three built-in examples or accepts pasted old and new Python functions. The learner must lock in a guess—same behaviour or different behaviour—before comparison. Editing the code clears the previous guess and result.

When a difference is found, the interface shows an input and both observed outcomes. “No difference found” means no difference was found among the inputs tried; it does not prove equivalence.

## Implementations

| | Docker-backed function app | Browser-based Pyodide prototype |
| --- | --- | --- |
| Code | `src/swc/` | `web/` |
| Execution | Docker container per evaluation | Pyodide in a Web Worker |
| Input generation | Hypothesis | Deterministic seeded generator and edge battery |
| Interface | Local FastAPI app | Static web page |
| Verification boundary | Docker-dependent tests and local runs | Node/jsdom and runtime probes; real-browser checks pending |

The two paths have different runtimes and input generators. Their generated inputs are not directly comparable. The `swc diff` prototype in `tools/swc_diff.py` reports static and observed information for prepared projects or two Git revisions; it is not part of the installed package.

## Run locally

### Browser prototype

Requirements: Python 3 and Node.js/npm.

```sh
npm install
python3 tools/vendor_pyodide.py
python3 tools/serve_web.py --port 8000
```

Open `http://127.0.0.1:8000`.

### Docker-backed app

Requirements: Python 3.12 and Docker Engine.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[test,web]'
docker build -t swc-python:phase0 .
python -m pytest -q
python -m swc.webapp
```

Open `http://127.0.0.1:8501`. These are local development instructions; no deployment is claimed.

## Verification and limitations

The README's previously recorded non-Docker result was **237 passed in 32.52s**, documented at commit `1ea4e93a5bf59a5d9b37f5a592185b3d1924a53c`. This is historical local verification recorded in the repository, not a fresh run for this documentation change and not a verified CI result at that SHA.

The recorded prototype checks also include 18/18 page-logic checks and 33/33 Impact DOM checks using jsdom, 3/3 host/Pyodide Impact parity checks, and 40/40 corpus verdict agreement. These results were documented at the same commit. **Real-browser checks are pending** and require user confirmation before being treated as complete; jsdom and Node checks are not real-browser verification.

- The prepared examples and the 30 pair cases are **invented**; they are not a real-world bug-fix benchmark.
- Runtime results cover **only the inputs tried**. `SAME` is not proof of equivalence; `NOT EXERCISED` means the prepared run did not enter that file.
- Static analysis covers resolved call sites only. `NO CALL PATH` does not mean unaffected; unresolved dynamic behaviour may be labelled `UNKNOWN`.
- AI prediction is **not evaluated**. No model accuracy or reliability claim is made.
- The Docker and browser paths have different limitations. This project does not claim that either path is secure or guarantees protection against every hostile program.
- This repository does not claim a public deployment.

## Dataset caveats

All 30 cases in `data/pairs/` are invented examples. The recorded Phase 2 totals (`22 DIFFERENT`, `8 NO DIFFERENCE FOUND`, `0 NOT TESTED`) are not a clean blind accuracy result because input-generation rules changed after earlier scores had been reviewed. The saved labels for `pair_04` and `pair_09` were noted as incorrect despite differing saved outputs.

The 10 holdout cases are invented and have no ground-truth labels, so their one-run findings cannot be used to calculate accuracy, misses, or false alarms. AI prediction is not evaluated.

## Product direction

**Nobody should accept a change they don't understand.**

The current product is a learning prototype: predict first, compare, and inspect evidence with its limitations. Course exercises, editor integration, and pull-request workflows are future directions, not current capabilities.
