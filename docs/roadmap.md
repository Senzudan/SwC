# SwC roadmap

## Product direction

SwC is an evidence-backed change-impact investigation tool, not an AI code reviewer. The four claim types remain distinct: OBSERVED, LINKED, GUESSED and UNKNOWN. The current workspace is still a Python prototype; the public overview, case library and Help Centre explain that boundary.

## Release and product foundation

- [x] Reproducible Pages dependency installation with npm ci and a committed lockfile.
- [x] Remove high-severity npm audit findings.
- [x] Add real Chromium verification for challenge, CSP, timeout behaviour and phone layouts.
- [x] Add keyboard navigation and responsive Whole project results.
- [x] Add a public overview, case library and Help Centre.
- [x] Add a source registry distinguishing available examples from external candidates.
- [x] Define a provenance-first evidence record schema.
- [x] Document research evidence and its limitations.
- [x] Correct the stale Pages test assertion that expected npm install after the build moved to npm ci.
- [ ] Confirm the full GitHub Actions workflow passes after this correction.
- [ ] Confirm Cloudflare Pages production configuration and deployed source SHA.

## Evidence model

- [x] Define OBSERVED / LINKED / GUESSED / UNKNOWN semantics.
- [x] Define a machine-readable first-pass evidence schema.
- [ ] Add an adapter that emits evidence records alongside existing comparison reports.
- [ ] Test schema instances for prepared projects across host CPython and Pyodide.
- [ ] Display provenance (revision, method, input, runtime and limitations) beside report claims.
- [ ] Only consider numeric confidence after a labelled evaluation set and calibration study exist.

## Case library

- [x] Record current synthetic projects and source metadata.
- [x] Review SWE-bench as a Docker-based candidate source.
- [x] Flag BugsInPy for licence clarification before reuse.
- [ ] Select a small SWE-bench task subset and verify exact commits, tests, environments and underlying project licences.
- [ ] Build a pinned, isolated Docker ingestion/execution pipeline before importing external tasks.
- [ ] Add one verified external case end-to-end before increasing dataset size.
- [ ] Preserve upstream case IDs, file hashes and source attributions.

## Product validation

- [ ] Run the formative learner study in learner-study-plan.md.
- [ ] Run developer review-task comparison: diff vs graph vs evidence-labelled report.
- [ ] Measure relevant consequences found, false alarms, misses, time and understanding of unknowns.
- [ ] Inspect failure cases before expanding features.

## Later, only after validation

- Saved projects and analysis history with explicit data-retention controls.
- GitHub repository ingestion using a reviewed security architecture.
- CLI / GitHub Action that reuses the same evidence records.
- Team workspaces, authentication and billing only after a repeated workflow and willingness to pay are demonstrated.

## Explicitly out of scope for this phase

- AI-generated code-review verdicts.
- Arbitrary repository execution in the browser.
- Claims of complete impact coverage or release safety.
- Importing benchmark code whose reuse terms are unclear.
- Fake testimonials, synthetic customer counts, billing screens or pretend persistence.