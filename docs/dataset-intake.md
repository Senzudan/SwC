# Dataset intake and verification policy

## Why SwC needs cases

SwC needs reproducible code-change cases, not a miscellaneous collection of CSVs or indiscriminate source dumps. A useful project-level case includes an issue, exact before/after revisions, changed files, patch, tests, pinned environment and evidence describing what those tests actually establish.

## Source status

The machine-readable inventory is data/case-sources.json. Statuses are conservative:
- available: first-party examples already in the browser prototype;
- candidate_not_imported: interesting source; no source artefacts copied into SwC;
- blocked_license_review: files and patches must not be redistributed until terms are clarified.

## Candidate sources

### SWE-bench — candidate, not imported

Officially listed variants include full (2,294), Lite (300), Verified (500), Multilingual (300) and Multimodal v2 (480). The current task-repository layout contains task metadata, tests, issue text, optional hints, reference patch, test patch, evaluation script and Dockerfile.

This is the strongest first project-level external candidate. Start with one Python task from a single repository, then verify that repository's licence, exact task revision, expected test results, environment and provenance. The benchmark repository licence does not override licences in underlying projects. A fail-to-pass test is not a complete list of all affected files.

Sources:
- https://github.com/SWE-bench/SWE-bench
- https://www.swebench.com/SWE-bench/reference/cli/
- https://www.swebench.com/

### PyBugHive — metadata only until rights are clarified

PyBugHive describes 149 manually validated reproducible bugs across 11 Python projects, with issue summaries, patches, tests and setup commands. It is a strong project-level research candidate, but GitHub currently shows no declared repository licence. Do not copy or redistribute its dataset, code or patches until benchmark and underlying project rights are clear.

Sources:
- https://github.com/pybughive/pybughive
- https://pybughive.github.io/

### PyResBugs — candidate, snippet-level

PyResBugs describes 5,007 residual Python bug/fix pairs with natural-language descriptions. Its dataset repository declares MIT, but underlying source projects still require per-repository rights checks. Its granularity is paired snippets; it cannot independently serve as file-level, multi-file impact ground truth.

Source:
- https://github.com/dessertlab/PyResBugs

### AIFaultBench — candidate, later AI reliability track

The dataset card describes 774 reproducible AI-software fault cases and reports CC BY 4.0 packaging. Original bug reports and source repositories retain their own rights and must be reviewed individually.

Sources:
- https://huggingface.co/datasets/mehilshah/AIFaultBench
- https://zenodo.org/records/21782307

### PyTraceBugs — supplementary snippet candidate

PyTraceBugs describes buggy and stable Python function/method snippets. This may help with later snippet classification, but does not provide whole-project dependency paths or complete test environments. Verify the archive and each source project's rights before reuse.

Source:
- https://github.com/acheshkov/pytracebugs

### Exception Handling Bugs in Python — metadata only

This repository contains a domain-specific collection of exception-handling bugs, fixes, anti-patterns and validation annotations. Repository metadata does not show a declared licence. Do not redistribute data until rights are clarified.

Source:
- https://github.com/exception-handling/exception-handling-bugs

### BugsInPy — blocked pending licence clarification

The upstream repository describes a benchmark of bugs in Python projects and provides a Docker-based setup. Its repository does not declare a clear top-level licence; upstream issue #94 explicitly raises this question. Do not bundle, mirror or redistribute its cases or patches until benchmark and underlying project terms are verified.

Sources:
- https://github.com/soarsmu/BugsInPy
- https://github.com/soarsmu/BugsInPy/issues/94

## Minimum case manifest

Every imported case must pin dataset/task ID, exact source URL, immutable dataset revision, project base/fixed commits, changed paths, reference patch, test files/commands/results, runtime/environment/Docker image digest, benchmark and underlying-project licence evidence, import tool/version, file hashes, validation status and limitations.

The local-only manifest tool records file paths, byte sizes and SHA-256 hashes for an already-approved checkout. It does not download, copy or execute benchmark code. See docs/data-platform-roadmap.md for the staged process.

## Intake pipeline

1. Select one task, not an entire dataset.
2. Review benchmark and underlying repository rights. Leave metadata-only or blocked when anything is unclear.
3. Pin immutable revisions and content hashes.
4. Reproduce the environment and run tests in an isolated, resource-limited Docker environment where required.
5. Extract changed files and static relationships in a separate derived layer.
6. Run old/fixed revisions on documented inputs and store actual run/runtime/input/output provenance.
7. Compare runtime observations with benchmark issue/fix/test outcomes without treating them as the same label.
8. Publish only validated metadata and permitted artefacts.

## Current product boundary

The browser worker supports the Python standard library and three prepared SwC projects. It does not run SWE-bench, PyBugHive, PyResBugs, AIFaultBench or BugsInPy task environments. Do not expose an Import benchmark button until rights-aware ingestion, pinned environments and isolated execution have been implemented and tested.
