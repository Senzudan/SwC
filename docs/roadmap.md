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
- [x] Confirm the full GitHub Actions workflow passes for the merged first-run experience (PR #20, run 52716185103).
- [x] Confirm Cloudflare Pages preview for the first-run change (PR #20, commit 4b56f12).\n- [ ] Verify the production deployment source SHA separately.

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

- [x] Prepare an adult-only formative study protocol, consent script, task guide, scoring rubric and non-identifying data template (PR pending; supervisor review required).\n- [ ] Recruit adult volunteers and run the formative learner study only after approval.\n- [ ] Analyze and publish the anonymized findings.
- [ ] Run developer review-task comparison: diff vs graph vs evidence-labelled report.
- [ ] Measure relevant consequences found, false alarms, misses, time and understanding of unknowns.
- [ ] Inspect failure cases before expanding features.

## Next engineering activities (in order)\n\n1. Evidence-record adapter that emits OBSERVED, LINKED and UNKNOWN records alongside the current report without changing the report contract.\n2. Schema-instance validation for all three prepared projects under host CPython and browser Pyodide, including parity checks.\n3. Provenance display in the Whole project result, with explicit runtime/input limitations.\n4. Developer review-task comparison (diff vs graph vs evidence-labelled report) after the beginner pilot protocol is reviewed.\n5. Revisit case progression only after issue #13 produces actual learner findings.\n\n## Later, only after validation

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