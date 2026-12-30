# SwC roadmap

## Product direction

SwC is an evidence-backed change-impact investigation tool, not an AI code reviewer. The four claim types remain distinct: OBSERVED, LINKED, GUESSED and UNKNOWN. The current workspace remains a Python prototype; the public overview, case library and Help Centre explain that boundary.

## Release and product foundation

- [x] Reproducible Pages dependency installation with npm ci and a committed lockfile.
- [x] Remove high-severity npm audit findings.
- [x] Add real Chromium verification for challenge, CSP, timeout behavior and phone layouts.
- [x] Add keyboard navigation and responsive Whole project results.
- [x] Add a public overview, case library and Help Centre.
- [x] Add a source registry distinguishing available examples from external candidates.
- [x] Define a provenance-first evidence record schema.
- [x] Document research evidence and its limitations.
- [x] Correct the stale Pages test assertion that expected npm install after the build moved to npm ci.
- [x] Full GitHub Actions workflow passed for PR #20 (run 52716185103).
- [x] Cloudflare Pages preview deployed for PR #20 (commit 4b56f12).
- [ ] Verify the current production deployment source SHA separately; a PR preview is not production verification.

## Evidence model

- [x] Define OBSERVED / LINKED / GUESSED / UNKNOWN semantics.
- [x] Define a machine-readable first-pass evidence schema.
- [ ] #22 — Add an adapter that emits evidence records alongside the current comparison report without changing the report contract.
- [ ] Validate schema instances for all prepared projects under host CPython and browser Pyodide, including parity checks.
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
- [ ] #14 — Improve the prepared-project progression only after #13 produces actual learner findings.

## Product validation

- [x] Draft an adult-only formative study protocol, consent script, task guide, scoring rubric and non-identifying data template (PR #21; adult-supervisor review still required).
- [ ] #13 — Obtain approval, recruit adult volunteers, run baseline and assisted tasks, complete delayed transfer and report anonymized findings.
- [ ] #23 — Compare developer reasoning with diff vs graph vs evidence-labelled report, after #13 and #22 are complete.
- [ ] Measure relevant consequences found, false alarms, misses, time and understanding of unknowns.
- [ ] Inspect failure cases before expanding features.

## Next sequence

1. Review and merge PR #21 only after its CI passes; have a responsible adult supervisor review the protocol before any recruitment.
2. In parallel, implement #22 as a pure report adapter. Preserve existing report JSON and do not alter the comparison engine or worker.
3. Run the #13 adult-only learner pilot only after approval. Keep participant-level records outside this public repository.
4. Build provenance display and host/Pyodide adapter parity checks after #22.
5. Run #23 developer comparison only after the study protocol and evidence records are stable.
6. Use actual #13 findings to decide whether to change the examples under #14.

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
