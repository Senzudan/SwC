# Guess what this change does

A small Python change can alter an edge case, an exception, a return type, or the caller's data. See What Changes turns that uncertainty into a prediction exercise: inspect old and new functions, choose “same behaviour” or “different,” then run both and compare the evidence.

The local prototype includes three examples and a paste-your-own path. It asks for a guess before running `compare`, then shows a differing input and both sandbox outputs, or says “No difference found in N tries.” Editing code resets the guess. Submitted code runs in isolated Docker containers. The FastAPI outer process runs on the host with no socket mount. An optional AI guess is requested only after the user's guess is locked. Two requested AI-assisted pairs were tried; AI returned `NOT TESTED` because provider configuration is missing, so no model API call was made.

**Setup:** Python 3.12 and Docker are required. Install with `python -m pip install -e '.[test,web]'`, build with `docker build -t swc-python:phase0 .`, and launch locally using `python -m swc.webapp` at `http://127.0.0.1:8501`.

Screenshot capture is still pending: headless Chrome returned a blank page and the host has no usable display capture. Placeholder:

```text
+--------------------------------------------------+
| Guess what this change does                      |
| Old function             | New function         |
| [paste code]             | [paste code]         |
| Your guess: same / different                     |
| [Lock in guess]  [Run comparison]                |
| Verdict, differing input, old output, new output |
+--------------------------------------------------+
```

**Measured so far:** the app API passed 44 tests in 32.77 seconds. The two requested AI-assisted pairs both produced `DIFFERENT` sandbox findings and AI status `NOT TESTED`; one extra no-AI localhost smoke comparison was used to test Origin validation. All 30 pairs in `data/pairs/` are invented examples. The latest test run passed 44 tests in 32.77 seconds. Two app examples were tried: both returned `DIFFERENT`; AI returned `NOT TESTED` because provider configuration is absent. No further pairs were tried. The rerun on those 30 pairs recorded 22 `DIFFERENT`, 8 `NO DIFFERENCE FOUND`, and 0 `NOT TESTED`. This is not a clean blind test: input-generation rules changed after earlier scores were reviewed. The `no_change` labels for pair_04 and pair_09 are wrong; their observed outputs differ. Labels were not changed.

**Holdout check:** all 10 cases in `data/holdout/` are invented examples. They were compared once; all 10 returned `DIFFERENT`. Their metadata contains no labels, so false alarms and misses cannot be scored. Raw evidence is in `data/holdout_results.json`.

**Limits:** generated inputs sample behavior; they do not prove equivalence. Code needing filesystem access, extra packages, or network may not be supported. The app is local-only and is not approved for public deployment. AI prediction has not been evaluated. Student-study measurements: ___ participants; ___ accuracy; ___ time.

**Product direction:** Nobody should accept a change they don't understand. Now: get students through single-function guess-then-run unaided. In 1–3 months, test a course exercise and common-mistakes view with repeat use by one lecturer or club. In 3–9 months, test a VS Code or pull-request check when people run it unprompted. Long term, validate a behavior-evidence layer for AI-agent changes, including willingness to pay.

**Next:** complete local security review and a student study; evaluate AI prediction separately. No public deployment.
