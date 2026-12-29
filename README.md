# See What Changes

See What Changes is a local teaching prototype for understanding what a Python function change does. A learner predicts whether two versions have the same or different behavior, then sees sandbox execution evidence.

## What it does

- Offers three built-in examples or accepts pasted old and new Python functions.
- Collects the learner's guess before comparison; editing code clears the guess and prior result.
- Shows `DIFFERENT` with an input and both observed outputs, or `No difference found in N tries.`
- Runs submitted code only through Docker containers with `--network none`, a read-only filesystem, non-root UID, memory/process limits, and a five-second timeout.
- The outer FastAPI app runs on the host at `127.0.0.1`; it does not run in an outer container or mount a Docker socket. Do not expose it publicly.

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
