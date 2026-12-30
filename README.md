# See What Changes (SwC)

**See What Changes is an evidence-led Python change-impact investigation prototype.** It helps a reviewer keep four different things separate:

- **OBSERVED** — behaviour actually recorded on the inputs that ran.
- **LINKED** — a static source relationship resolved by the analyser.
- **GUESSED** — a human or model prediction made before the evidence is revealed.
- **UNKNOWN** — the available analysis cannot support a conclusion.

SwC is not an AI code reviewer and does not certify a change as safe.

## Explore the product

- [Overview](web/home.html) — product purpose and workflow.
- [Case library](web/library.html) — prepared examples and external benchmark source status.
- [Help centre](web/help.html) — labels, evidence, dataset intake and troubleshooting.
- [Workspace](web/workspace.html) — the current Python comparison prototype.

## Current capabilities

The browser workspace includes an eight-change prediction challenge, a comparison workspace for two standalone Python functions, and Whole project analysis over three prepared multi-file examples: cart_pricing, date_formatting and input_validation. It separates static call-path analysis from runtime event comparison for the prepared inputs.

The public root (`/`) is a beginner-facing overview. The interactive workspace is available at `/workspace.html`, alongside the case library and Help Centre. These are static informational pages; they do not imply user accounts, persistence, billing, repository upload or external benchmark execution.

## Dataset status

- SwC's three prepared multi-file examples are available in the browser prototype. They are synthetic teaching scenarios, not real-world bug-fix benchmark cases.
- SWE-bench is a candidate source, not yet imported. The upstream harness uses Docker; each task and underlying repository licence must be checked.
- BugsInPy is a research lead only. Its repository has an open licence-clarification issue, so SwC does not bundle or redistribute its cases.

See [docs/dataset-intake.md](docs/dataset-intake.md) and [data/case-sources.json](data/case-sources.json).

## Evidence contract

The first-pass evidence schema is in [schemas/evidence-record.schema.json](schemas/evidence-record.schema.json), with semantics in [docs/evidence-model.md](docs/evidence-model.md). The existing report engine has not yet been migrated to emit this schema as its canonical output.

## Run locally

### Browser prototype

Requirements: Python 3.12 (pinned in `.python-version`), Node.js 22 or later, and npm.

    npm ci
    npm run build:pages
    python3 tools/serve_web.py --port 8000

Open http://127.0.0.1:8000 for the overview, then choose “Open workspace”.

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

    npm ci
    npm audit --audit-level=high
    npm run build:pages
    python -m pytest -q
    npm run verify:ui
    npm run verify:impact
    CHROME_PATH=/usr/bin/chromium npm run verify:browser

The Python suite requires the Docker image swc-python:phase0. The browser check requires Chromium. The browser runner supports Python's standard library only and does not run arbitrary benchmark Docker tasks.

## Limitations

- The three prepared projects are synthetic and do not constitute a real-world bug-fix benchmark.
- Runtime results cover only the inputs tried. SAME is not proof of equivalence.
- Static analysis covers resolved call sites and may not understand dynamic dispatch, callbacks, runtime injection or generated code.
- NOT EXERCISED and NOT TESTED are not safety claims.
- The in-browser worker and network restrictions are not a formal isolation proof.
- AI predictions are not evaluated or calibrated.
- Saved projects, repository upload, accounts, persistence and billing are not implemented.
- The evidence schema is a proposed contract; the engine still emits its existing report format.

## Product hypothesis

Reviewers need to inspect the source of each claim about a change: what executed, what was statically linked, what was predicted and what remains unknown. SwC must validate whether that separation improves review accuracy without adding noise or overconfidence.

## Research

See [docs/research-evidence.md](docs/research-evidence.md) for the measured evidence, limitations and validation question.