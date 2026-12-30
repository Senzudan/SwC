# See What Changes (SwC)

**See What Changes is an evidence-led Python change-impact investigation prototype.** It helps a reviewer keep four different things separate:

- **OBSERVED** — behaviour actually recorded on the inputs that ran.
- **LINKED** — a static source relationship resolved by the analyser.
- **GUESSED** — a human or model prediction made before the evidence is revealed.
- **UNKNOWN** — the available analysis cannot support a stronger conclusion.

SwC is not an AI code reviewer and does not certify a change as safe.

## Explore the product

- Overview: web/home.html
- Case library: web/library.html
- Help centre: web/help.html
- Workspace: web/workspace.html

## Current capabilities

The browser workspace includes an eight-change prediction challenge, a comparison workspace for two standalone Python functions, and Whole project analysis over three prepared multi-file examples: cart_pricing, date_formatting and input_validation. It separates static call-path analysis from runtime event comparison for the prepared inputs.

The public root is a beginner-facing overview. The interactive workspace is available at /workspace.html, alongside the case library and Help Centre. These static pages do not imply accounts, persistence, billing, repository upload or external benchmark execution.

## Dataset status

Only three synthetic SwC teaching projects are currently available in the browser. External candidates are catalogued but not imported:
- SWE-bench — project-level issue/fix/test tasks; Docker required.
- PyBugHive — manually validated Python bugs; no repository licence currently declared.
- PyResBugs and PyTraceBugs — supplementary snippet-level datasets, not complete multi-file impact ground truth.
- AIFaultBench — later AI-software reliability candidate.
- Exception Handling Bugs — domain-specific candidate with unclear repository licence.
- BugsInPy — blocked pending licence clarification.

No external raw corpus or source repository snapshot is stored in this repository. See docs/dataset-intake.md, docs/data-platform-roadmap.md and data/case-sources.json.

## Evidence contract

The machine-readable schema is in schemas/evidence-record.schema.json, with semantics in docs/evidence-model.md. A pure report adapter now emits a separate evidence document alongside the existing report. The browser UI is not wired to it yet because the runtime does not provide a genuine run ID and completion provenance.

## Run locally

Requirements: Python 3.12 (pinned in .python-version), Node.js 22 or later, and npm.

    npm ci
    npm run build:pages
    python3 tools/serve_web.py --port 8000

Open http://127.0.0.1:8000 for the overview, then choose Open workspace.

## Docker-backed app and tests

Requirements: Python 3.12 and Docker Engine.

    python3.12 -m venv .venv
    . .venv/bin/activate
    python -m pip install -e ".[test,web]"
    docker build -t swc-python:phase0 .
    python -m pytest -q
    python -m swc.webapp

Open http://127.0.0.1:8501.

## Optional local data tools

No external dataset download is part of the browser build. After source rights and environment have been reviewed, use the local manifest utility against an existing checkout:

    python tools/build_dataset_manifest.py --help

The utility hashes files in place; it does not download, copy or execute source code. Its manifest output must be outside the source checkout. Keep raw corpora in ignored local directories such as data/raw, data/staged and data/derived, not in this Git repository.

## Build and verification

    npm ci
    npm audit --audit-level=high
    npm run build:pages
    python -m pytest -q
    npm run verify:ui
    npm run verify:impact
    npm run verify:evidence
    CHROME_PATH=/usr/bin/chromium npm run verify:browser

The Python suite requires the Docker image swc-python:phase0. The browser check requires Chromium. The browser runner supports Python's standard library only and does not run external benchmark Docker tasks.

## Limitations

- The three prepared projects are synthetic, not a real-world bug-fix benchmark.
- External datasets are catalogued as candidates; no external data has been imported.
- Runtime results cover only the inputs tried. SAME is not proof of equivalence.
- Static analysis covers supported resolved call sites and may not understand dynamic dispatch, callbacks, monkey-patching, generated code or runtime injection.
- NOT EXERCISED and NOT TESTED are not safety claims.
- The in-browser worker/network restrictions are not a formal isolation proof.
- AI predictions are not evaluated or calibrated.
- Saved projects, repository upload, accounts, persistence and billing are not implemented.
- The evidence adapter is not yet wired to a browser producer of genuine runtime provenance.

## Product hypothesis

Reviewers need to inspect the source of each claim about a change: what executed, what was statically linked, what was predicted and what remains unknown. SwC must validate whether this separation improves review accuracy without adding noise or overconfidence.

See docs/research-evidence.md for the measured evidence, limitations and validation question.
