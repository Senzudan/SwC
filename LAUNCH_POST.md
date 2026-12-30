# See What Changes: guess first, then inspect the evidence

See What Changes is a Python learning prototype built around one question: **what did this code change actually do?** It asks the learner to make a prediction before showing the comparison. The result is evidence from the inputs that were tried—not a proof that two programs are equivalent.

## Start with Impact: cart_pricing

The **Impact** view opens on `cart_pricing`. It is a small multi-file example designed to show why source-level reachability and observed behaviour are different questions.

The learner first predicts which files will be affected. The view then places two kinds of information side by side:

- **Static analysis** uses Python's `ast` module to inspect changed functions and resolved call paths. Its labels are `CHANGED`, `LINKED`, `UNKNOWN`, and `NO CALL PATH`.
- **Observed behaviour** comes from running the old and new project versions on the project's prepared inputs. Its labels are `CHANGED`, `SAME`, and `NOT EXERCISED`.

The cart example includes two useful disagreements: `badge.py` is statically linked but observed unchanged on the prepared inputs; `formatting.py` has no resolved call path to the changed function but its recorded behaviour changes. These are not contradictions. They show why a static lead must not be presented as runtime proof, and why a small set of observations cannot establish complete impact.

The other prepared projects are `date_formatting` and `input_validation`.

## Guess-first function comparison

The function-comparison view offers three built-in examples and lets a learner paste old and new Python functions. The learner locks in a guess—same behaviour or different behaviour—before running the comparison. Editing either version clears the previous guess and result.

When a difference is found, the interface shows an input and the old and new observed outcomes. The comparison can also report differences in return values or types, exceptions, printed output, and input mutation where those are captured by the selected execution path.

A result such as “no difference found” means only that no difference was found among the inputs tried. It does not prove equivalence.

## Implementations in this repository

There are two distinct execution paths:

| | Docker-backed function app | Browser-based Pyodide prototype |
| --- | --- | --- |
| Code location | `src/swc/` | `web/` |
| Execution | Docker container per evaluation | Pyodide in a Web Worker |
| Input search | Hypothesis | Deterministic seeded generator and edge battery |
| Interface | Local FastAPI app | Static web page |
| Current verification boundary | Docker-dependent tests and local runs | Node/jsdom and runtime probes; real-browser checks are pending |

The paths are not interchangeable, and their generated inputs are not directly comparable. The `swc diff` prototype in `tools/swc_diff.py` reports static and observed information for prepared projects or two Git revisions; it is not part of the installed package.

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

Open `http://127.0.0.1:8501`.

These are local development instructions. This repository does not establish that the product is deployed.

## What the current evidence does—and does not—say

- The prepared examples and comparison pairs are **invented examples**, not a real-world bug-fix benchmark.
- Runtime observations cover **only the inputs tried**. A `SAME` result is not a proof of equivalence; `NOT EXERCISED` means the prepared run did not enter that file.
- Static analysis follows only call sites it can resolve. Dynamic dispatch and other unresolved paths can produce `UNKNOWN`; `NO CALL PATH` is not a claim that a file is unaffected.
- **AI prediction is not evaluated.** No model accuracy, usefulness, or reliability claim is made.
- **Real-browser checks are pending.** The recorded Node/jsdom checks are not a substitute for running the page and worker in a real browser. Do not describe browser verification as complete until those checks have been run and confirmed.
- The Docker and browser paths have different execution environments and limitations. Neither should be described as secure or as a guarantee against every form of hostile code.
- No public deployment is claimed.

## Verification provenance

The README's previously recorded non-Docker test result of `237 passed in 32.52s` and associated prototype checks were documented at commit:

`1ea4e93a5bf59a5d9b37f5a592185b3d1924a53c`

That SHA identifies the repository commit containing the recorded figures; it is not evidence of a CI run at that commit. The counts are historical local results, not a fresh test run performed for this documentation change. Real-browser verification remains pending.

## Dataset and evaluation caveats

The 30 cases under `data/pairs/` are invented. The recorded Phase 2 totals (`22 DIFFERENT`, `8 NO DIFFERENCE FOUND`, `0 NOT TESTED`) are not a clean blind accuracy benchmark: input-generation rules changed after earlier scores had been reviewed. The saved labels for `pair_04` and `pair_09` were noted as incorrect despite differing saved outputs.

The 10 holdout cases are also invented and do not have ground-truth labels. Their results cannot be used to calculate accuracy, misses, or false alarms. AI prediction has not been evaluated.

## Product direction

**Nobody should accept a change they don't understand.**

The current prototype is a learning experience: make a prediction, run a comparison, and inspect the evidence and its limits. Future directions may include course exercises and developer workflows, but those are plans—not current product capabilities.
