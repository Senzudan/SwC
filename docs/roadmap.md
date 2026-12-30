# SwC roadmap

## Product direction

SwC is an evidence-backed change-impact investigation tool, not an AI code reviewer. The four claim types remain distinct: OBSERVED, LINKED, GUESSED and UNKNOWN. The current workspace remains a Python prototype; the public overview, case library and Help Centre explain that boundary.

The longer-term direction is a rights-aware, reproducible corpus that can support statistical and ML research. Large data acquisition is staged: metadata first, then one licensed and reproducible case, then a measured corpus. Dataset size is not a success metric by itself.

## Release and product foundation

- [x] Reproducible Pages dependency installation with npm ci and a committed lockfile.
- [x] Remove high-severity npm audit findings.
- [x] Add real Chromium verification for challenge, CSP, timeout behavior and phone layouts.
- [x] Add keyboard navigation and responsive Whole project results.
- [x] Add a public overview, case library and Help Centre.
- [x] Add a source registry distinguishing available examples from external candidates.
- [x] PR #20 — beginner-first UX; GitHub Actions and Cloudflare preview succeeded.
- [x] PR #21 — adult-only learner-study protocol and instruments prepared.
- [x] PR #24 — provenance-aware report adapter merged; full workflow run 52723262820 passed, including Python tests, CPython/Pyodide parity, DOM, browser and CSP checks.
- [ ] Verify current production deployment source SHA separately. A PR preview is not production verification.

## Evidence model

- [x] Define OBSERVED / LINKED / GUESSED / UNKNOWN semantics.
- [x] Define a machine-readable evidence schema.
- [x] Add a pure adapter alongside the existing Impact report; source-change anchors are separate from behavioral claims.
- [x] Validate records for all three prepared projects and run host CPython/Pyodide parity checks.
- [ ] Add a genuine runtime-provenance producer to the browser runner.
- [ ] Display provenance (revision, method, input, runtime and limitations) beside result claims.
- [ ] Keep the existing report contract stable until the production producer and UI display are verified.
- [ ] Only consider numeric confidence after a labelled evaluation set and calibration study exist.

## Data platform and case library

- [x] Maintain a source registry with rights status, granularity and execution requirements.
- [x] Catalogue SWE-bench, PyBugHive, PyResBugs, AIFaultBench, PyTraceBugs, Exception Handling Bugs and BugsInPy.
- [x] Add a local manifest builder for an already-approved dataset checkout; it hashes files without copying or publishing them.
- [x] Ignore local raw, staged and derived corpora in Git.
- [ ] #25 — Build the first rights-cleared external case intake and validate one pinned task end-to-end.
- [ ] Select one Python SWE-bench task from a single project after review of the project-level licence and exact environment; alternatively use PyBugHive only after licence clarification.
- [ ] Build a pinned, isolated Docker intake/execution pipeline with quotas, timeouts and cleanup.
- [ ] Add one rights-cleared external case with source manifest, test outcomes, static evidence, runtime evidence and limitations.
- [ ] Add a separate optional data environment (Hugging Face datasets, PyArrow/Parquet, DuckDB, Polars) only when the first source and local workflow justify it.
- [ ] Preserve upstream IDs, immutable revisions, licence decisions, file hashes and attribution.
- [ ] Keep snippet-level corpora separate from project-level impact cases.
- [ ] #14 — Improve prepared-project progression using actual learner findings.

## Product validation

- [x] Draft and merge adult-only formative study protocol, consent script, task guide, scoring rubric and non-identifying data template (PR #21).
- [ ] #13 — Obtain required approval, recruit adult volunteers, run baseline and assisted tasks, complete delayed transfer and report anonymized findings.
- [ ] #23 — Compare developer reasoning with diff vs graph vs evidence-labelled report, after #13 and stable evidence provenance.
- [ ] Measure relevant consequences found, false alarms, misses, time and understanding of unknowns.
- [ ] Inspect failure cases before expanding features.

## Next sequence

1. Complete #25's first licensed, pinned external case intake; do not start with a full-corpus download.
2. Add genuine runtime provenance and display merged evidence records in the workspace.
3. Obtain adult-supervisor and any applicable ethics approvals before #13 recruitment or data collection.
4. Run the adult-only learner pilot and report anonymized positive, mixed and negative findings.
5. Use actual #13 findings to decide whether to change project progression under #14.
6. Start #23 only after evidence provenance and learner-validation work are stable.

## Later, only after validation

- Rights-cleared, deduplicated corpus with repository-held-out and time-held-out splits.
- Local Parquet + DuckDB analytics before any hosted data platform.
- Hosted object storage, metadata database and queued isolated workers after threat-model and product approval.
- Evidence-grounded statistical baselines, then ML predictions only after enough reliable labels exist.
- Saved projects and analysis history with explicit retention/deletion controls.
- CLI/GitHub Action integrations only after a repeated workflow is demonstrated.
- Accounts, team workspaces and billing only after product validation and appropriate approvals.

## Explicitly out of scope for this phase

- Downloading every candidate dataset.
- Reusing unlicensed benchmark or underlying repository code.
- Training or deploying an AI model before a defensible evaluation corpus exists.
- AI-generated code-review verdicts or confidence-looking scores without calibration.
- Arbitrary repository execution in the browser.
- Claims of complete impact coverage or release safety.
- Private/customer repository access, fake testimonials, synthetic customer counts, billing screens or pretend persistence.
