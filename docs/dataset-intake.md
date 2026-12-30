# Dataset intake and verification policy

## Why SwC needs cases

SwC needs reproducible code-change cases, not a miscellaneous collection of CSVs. A usable case lets someone inspect the issue, exact source revisions, patch, tests, runtime environment and what the tests actually establish.

## Sources reviewed

### SwC prepared projects — available

The repository currently contains three synthetic multi-file teaching projects: cart_pricing, date_formatting and input_validation. They explain static call paths, dynamic dispatch and observed behaviour. They are not real-world bug-fix benchmark data.

### SWE-bench — candidate, not imported

The official project describes issue-fix tasks collected from GitHub. Published variants include the full 2,294-instance set, SWE-bench Lite (300), and SWE-bench Verified (500). Its evaluation harness uses Docker to recreate repository environments and run tests.

Sources:
- https://github.com/SWE-bench/SWE-bench
- https://www.swebench.com/SWE-bench/faq/
- https://www.swebench.com/SWE-bench/reference/cli/

SWE-bench is a promising source of issue descriptions, base commits, reference patches and tests. A fail-to-pass test is an issue-resolution signal; it does not label every file that may be behaviourally affected. Every task inherits the licence and reuse terms of the underlying project. A benchmark repository licence does not override those project-level terms.

Integration is blocked until SwC has controlled Docker execution, task pinning, resource limits and provenance capture.

### BugsInPy — licence review required

The upstream project describes a database of existing bugs in Python projects for controlled testing and debugging studies. Its setup uses Docker.

Sources:
- https://github.com/soarsmu/BugsInPy
- https://github.com/soarsmu/BugsInPy/issues/94

The upstream repository has an open issue asking for licence clarification. Do not bundle, redistribute or mirror its benchmark files or patches until the repository and underlying project licences are checked. It is currently a research lead only.

## Minimum case manifest

Every imported case must pin:
- Dataset ID, upstream case ID and source URL.
- Repository URL, immutable base commit and fixed commit.
- Issue/bug statement and reference patch identifier.
- Changed paths and language/runtime version.
- Test files, test command and expected fail-to-pass/pass-to-pass outcomes where supplied.
- Environment specification, including Docker image digest where applicable.
- Licence for benchmark metadata and each underlying repository.
- Import date, importer/tool version, file hashes and validation status.
- Known omissions and execution constraints.

See data/case-sources.json for the source registry. Candidate sources are not available cases.

## Intake pipeline

1. Discover: select one task and verify the upstream record.
2. Pin: record immutable base/fixed revisions and content hashes.
3. Review rights: record benchmark and underlying repository licences; stop if reuse is unclear.
4. Reproduce: build the source environment and run the benchmark tests in an isolated, resource-limited environment.
5. Extract: parse changed files and static relationships without modifying the original case.
6. Observe: run old and fixed revisions on documented inputs; store the run ID, runtime, input set and outputs.
7. Cross-check: compare observations with the benchmark's intended fix/test outcomes. Do not reinterpret one as the other.
8. Publish: include only validated metadata and links to upstream material where redistribution is not permitted.

## Current product boundary

The browser worker supports the Python standard library and the three prepared SwC projects. It does not run SWE-bench or BugsInPy task environments. Do not expose an Import benchmark button until the ingestion, licensing and Docker execution pipeline exists and has been tested.