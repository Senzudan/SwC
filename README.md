# See What Changes

See What Changes is a local teaching prototype for understanding what a Python function change does. A learner predicts whether two versions have the same or different behavior, then runs a sandbox-backed comparison to see evidence.

## What it does

- Presents three built-in examples or accepts pasted old and new function code.
- Collects the learner's guess before running `compare`; editing code clears the guess and prior result.
- Shows `DIFFERENT` with an input and both observed outputs, or `No difference found in N tries.`
- Runs submitted code only through Docker containers with no network, read-only filesystem, non-root UID, memory and process limits, and a five-second timeout.
- Offers an optional AI guess only after the user's guess is locked. The two requested AI-assisted pair attempts returned `NOT TESTED` because no provider configuration is available; no provider API request was made.

## Setup

Requirements: Python 3.12, Docker Engine, and Docker's Python image build support.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[test,web]'
docker build -t swc-python:phase0 .
python -m swc.webapp
# Open http://127.0.0.1:8501
```

## Gemini API configuration

AI predictions use Gemini through Google's chat-completions-compatible endpoint. The default model is `gemini-3.8-flash`. Create an API key in Google AI Studio, then set these variables in your own terminal before starting the app. The key is read from the environment and is not stored in the repository.

```sh
export SWC_LLM_BASE_URL="https://generativelanguage.googleapis.com/v1beta/openai/"
export SWC_LLM_MODEL="gemini-3.8-flash"
read -s SWC_LLM_API_KEY && export SWC_LLM_API_KEY
```

After the last command, paste your key and press Enter. It will not be shown in the terminal. Keep it private and do not commit it. The code uses only these environment variables; no `.env` file is required.

The FastAPI process runs directly on the host at `127.0.0.1:8501`; it invokes the host Docker CLI and does not mount a Docker socket into an outer container. `app.py` remains until the static page passes acceptance. Build the sandbox image before launch; sandbox containers use `--network none`. The API requires local Host/Origin, JSON content type, caps request and code sizes, and permits one comparison at a time. Keep the app bound to localhost; it is not intended for public deployment. Streamlit `app.py` is retained until the replacement page passes its tests.

## Screenshot

A real screenshot is not yet captured: headless Chrome showed a blank page, and display capture was unavailable. Placeholder:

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

## Measured results

- All 30 pairs in `data/pairs/` are invented examples.
- Sandbox and application tests: 30 passed in 32.73 seconds (latest host run after the comparison and holdout changes).
- Phase 2 corpus: 22 `DIFFERENT`, 8 `NO DIFFERENCE FOUND`, 0 `NOT TESTED`; see `data/phase2_results.json`.
- Phase 2 is **not a clean blind test**. Input-generation rules were changed after reviewing earlier scores.
- The `no_change` labels on `pair_04` and `pair_09` are wrong: their observed outputs differ. This was identified after the comparison run; the labels were not changed.
- All 10 pairs in `data/holdout/` are invented examples. They were compared once; all 10 returned `DIFFERENT`; `data/holdout_results.json` records observations. Holdout metadata has no labels, so misses and false alarms cannot be scored.
- AI prediction remains **not evaluated**. Two user-requested AI-assisted pairs were attempted; both returned `NOT TESTED` because provider configuration was absent, and no model API request was made.
- Streamlit learner study: ___ participants; ___ correct; median completion time ___ . These measurements do not exist yet.

## Limits

The generated inputs are examples, not a proof of equivalence. The 30-pair results are not a clean blind test. Some Python programs that need files, packages, or network access will not work in the sandbox. Container isolation reduces risk but is not a formal guarantee against every escape. Run only on a trusted, up-to-date Docker installation, and do not expose this app publicly.

A localhost HTTP smoke check also exercised one additional comparison without requesting AI while checking mismatched Host/Origin handling.

## Product direction

**Vision:** Nobody should accept a change they don't understand.

- **Now:** guess-then-run for single Python functions; move on when students finish it unaided.
- **1–3 months:** course exercises and a view of common wrong guesses; move on when one lecturer or club uses it repeatedly.
- **3–9 months:** a VS Code or pull-request check; move on when people run it on their own code unprompted.
- **Long term:** a behavior-evidence layer for AI agents, with observed behavior attached to each change; validate whether teams will pay.

## Next steps

- Finish local UI security review and keep the app off public networks.
- Conduct a reviewed local learner study and report measured accuracy and time.
- Evaluate AI prediction with a configured provider and saved raw responses; it remains not evaluated.
- Review the sandbox threat model before considering wider distribution.
