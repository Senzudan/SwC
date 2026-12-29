# Guess what this change does

A small Python edit can change edge cases, exceptions, return types, or mutate data. See What Changes asks a learner to guess first, then compares two function versions and shows sandbox evidence.

Choose one of three examples or paste old and new functions. Lock in “same behaviour” or “different”; then inspect the observed input and both outputs. The local FastAPI app runs on `127.0.0.1`; submitted Python runs only in the Docker sandbox. No public deployment or model calls are part of this verification.

**Setup:** Python 3.12 and Docker. From a clean clone, install `python -m pip install -e '.[test,web]'`, build `docker build -t swc-python:phase0 .`, run `python -m pytest -q`, then start `python -m swc.webapp` and open `http://127.0.0.1:8501`.

**Clean-clone check:** `45 passed in 34.66s`. All three built-in examples returned `DIFFERENT` in sandbox runs:
- Clamp negatives: input `[-1]`, old `-1`, new `0`.
- Keep unique order: input `[[0, -1]]`, old `[0, -1]`, new `[-1, 0]`.
- Avoid input mutation: input `[[0, -1]]`; the comparison includes mutation evidence.

**Benchmark caveats:** all 30 existing pair cases are invented. The recorded `22 DIFFERENT`, `8 NO DIFFERENCE FOUND`, `0 NOT TESTED` results are not a clean blind test because input generation changed after earlier scores were reviewed. `pair_04` and `pair_09` have incorrect `no_change` labels despite differing saved outputs. The 10 invented holdout cases have no labels, so their one-run results are not an accuracy score. AI prediction is not evaluated; no model was called.

**Limits:** generated inputs sample behavior; they do not prove equivalence. The app is local-only. User study results: ___ participants; ___ accuracy; ___ median time.

**Next:** review the local sandbox threat model, collect licensed real cases with labels frozen before comparison, then run a consent-based student study. AI prediction evaluation requires explicit provider/budget approval.
