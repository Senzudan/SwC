# SwC data platform roadmap

**Status (2026-12-30):** source inventory and local manifest tooling are being established. Only the three first-party synthetic projects are currently available. No external benchmark files, repository snapshots or training data have been imported.

## Objective

Build a reproducible, rights-aware corpus of Python software changes for deterministic change-impact experiments, evidence-quality analysis and later prediction research. A large download is not automatically a useful dataset: SwC needs before/after revisions, changed paths, tests, environments, provenance and known omissions.

## Source selection

| Source | Published scale / structure | Fit for SwC | Current decision |
|---|---|---|---|
| SwC prepared projects | 3 synthetic multi-file projects | Existing end-to-end contracts and fixtures | Available |
| SWE-bench | 2,294 original tasks; 300 Lite; 500 Verified; task repos include issues, revisions, tests, patches, eval script and Dockerfile | Best first project-level external candidate | Candidate; not imported |
| PyBugHive | 149 manually validated reproducible bugs from 11 Python projects | Strong curated project-level cases | Metadata-only until dataset licence is clarified |
| PyResBugs | 5,007 residual bug/fix snippet pairs | Supplementary snippet-level fault corpus | Candidate; source-project rights still need review |
| AIFaultBench | 774 reproducible AI-software fault cases; package claims CC BY 4.0 | Later AI-software reliability track | Candidate; underlying repo rights required |
| PyTraceBugs | Buggy/stable Python function snippets | Supplementary snippet classification data | Candidate; archive/source rights need review |
| Exception Handling Bugs in Python | Focused bug/fix and taxonomy records | Useful domain-specific slice | Metadata-only until rights clarified |
| BugsInPy | Reproducible Python project bugs with Docker framework | Potential project-level cases | Blocked pending upstream licence clarification |

**Do not conflate granularity.** Snippet pairs may support code-level classification but cannot support claims about which files in an entire repository were affected. Issue-fix tests show the intended fix signal, not exhaustive file-level impact labels.

## Manual intake stages

### Stage 0 — inventory only

Record the public source URL, source revision if known, published version, declared package licence and unresolved rights questions in data/case-sources.json. Keep statuses conservative: available, candidate_not_imported or blocked_license_review. Do not mirror or redistribute unapproved files.

### Stage 1 — choose one case, not an entire dataset

The first external pilot should be one Python task from SWE-bench (or one PyBugHive case after licence clarification). Pin the dataset/task ID, immutable task-repository revision, original project URL, base/fixed commits, changed-file list, reference patch, tests, test command, environment/Docker image digest, rights review and known omissions.

### Stage 2 — local-only raw intake

Keep source data outside the public Git working tree or in ignored local directories:
- data/raw/<dataset>/<revision>/ — immutable source checkout/archive, never committed;
- data/staged/ — temporary conversion and validation workspace;
- data/manifests/ — compact JSON manifests with revision, rights-review URL, file paths, byte counts and SHA-256 hashes;
- data/derived/ — regenerated normalized records, never treated as raw source;
- data/exports/ — only validated, rights-cleared cases intentionally approved for distribution.

The tools/build_dataset_manifest.py tool hashes an existing checkout. It does not download, copy, execute or publish source data. It requires a full commit SHA and an HTTPS link to the recorded rights review. It skips Git internals, virtual environments, caches, .DS_Store and symlinks.

Example after rights review:

    python tools/build_dataset_manifest.py \
      --root /path/to/pinned/checkout \
      --dataset-id swebench-python-pilot \
      --source-url https://github.com/SWE-bench/SWE-bench \
      --source-revision <full-40-or-64-character-commit-sha> \
      --rights-review-url <https-url-to-recorded-review> \
      --output /path/to/manifests/swebench-python-pilot.json

The placeholders are not actual revisions or completed reviews. A human must verify licences, task correctness and execution.

### Stage 3 — normalize metadata, preserve raw evidence

Keep source identity, change identity, test identity, static findings, runtime findings, human/model predictions and limitations as separate layers. Every derived row must reference the source manifest and be reproducible from it.

## Library/tooling choices

Keep the static website and comparison runtime small. Add data dependencies in a separate optional environment only when the first source is approved.

| Tool | Purpose | When to add |
|---|---|---|
| Python standard library + Git CLI | Local checkout, file hashing and manifests | Now; manifest builder uses only this |
| jsonschema | Validate source and import contracts | Already a test dependency |
| Hugging Face datasets / huggingface_hub | Access selected Hugging Face datasets and metadata | Only for approved sources; prefer selected files/streaming over full download |
| PyArrow / Parquet | Compact columnar storage for normalized tables | After the first validated case set exists |
| DuckDB | Local SQL exploration over Parquet/JSON | When case count makes plain JSON cumbersome |
| Polars | Memory-conscious transformations and profiling | When a repeatable ETL step exists |
| Docker | Reproduce repository-specific test environments | Required for SWE-bench and similar tasks |
| pytest | Regression tests for parsers, adapters and evidence expectations | Already used |

Do not install pandas, PyArrow, DuckDB, Polars or Hugging Face libraries into the browser bundle or the base application environment. Lock optional dependency versions when the first source and local workflow are selected.

## Storage and future SaaS boundary

For the manual stage: local disk + small versioned manifests + Parquet + DuckDB. Keep raw data out of Git and back it up separately.

A future hosted service could use object storage for immutable source artefacts, a relational metadata store and queued isolated workers. Cloudflare Pages is only the static frontend; it is not a corpus store or safe arbitrary-code execution environment. No Cloudflare storage, customer repository access or hosted worker is configured by this roadmap.

Before hosted ingestion, require a threat model, tenancy boundaries, retention/deletion policy, quotas, per-source licence controls, provenance checks and a separate product approval.

## AI / ML path — later

1. Build a rights-cleared, deterministic evaluation corpus before training.
2. Create repository-held-out and time-held-out splits to reduce leakage from memorized codebases and duplicate fixes.
3. Label source changes, static relationships, file exercise, runtime trace changes and unknown separately.
4. Keep benchmark test results, human labels and SwC runtime observations as separate evidence sources.
5. Capture human/model guesses before revealing results; measure precision, recall, calibration, abstention and failure cases.
6. Train a baseline only after enough defensible labels exist; compare it against deterministic analysis and simple statistical baselines.
7. Keep model output as GUESSED until separate runtime or human verification produces the corresponding evidence.

The long-term SaaS direction is a hypothesis, not a validated product claim. No training, prediction service, customer data workflow, account, billing or commercial deployment is implemented here.
