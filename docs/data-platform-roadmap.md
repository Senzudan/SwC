# SwC data platform roadmap

**Status (2026-12-30):** source inventory and local manifest tooling are being established. Only the three first-party synthetic projects are available in SwC. No external benchmark files, repository snapshots or training data have been imported.

## Objective

Build a reproducible, rights-aware corpus of Python software changes that can later support deterministic change-impact experiments, evidence-quality analysis and prediction research. A large download is not automatically a useful dataset: SwC needs before/after revisions, changed paths, tests, environments, provenance and known omissions.

## Candidate sources

| Source | Publicly described scale / granularity | Fit for SwC | Decision |
|---|---|---|---|
| SwC prepared projects | 3 synthetic multi-file projects | Existing end-to-end contracts and fixtures | Available |
| SWE-bench | 2,294 original tasks; 300 Lite; 500 Verified; 300 Multilingual; 480 Multimodal v2 | Best first project-level external candidate | Candidate; not imported |
| PyBugHive | 149 manually validated reproducible bugs from 11 projects | Strong curated project-level cases | Metadata-only until dataset licence clarified |
| PyResBugs | 5,007 residual bug/fix snippet pairs | Supplementary snippet-level fault corpus | Candidate; source-project rights still require review |
| AIFaultBench | 774 reproducible AI-software fault cases; package metadata says CC BY 4.0 | Later AI-software reliability track | Candidate; underlying source rights required |
| PyTraceBugs | Buggy/stable Python function snippets | Supplementary snippet-classification data | Candidate; archive/source rights need review |
| Exception Handling Bugs in Python | Domain-specific bug/fix and taxonomy records | Useful specialized slice | Metadata-only until rights clarified |
| BugsInPy | Reproducible Python project bug cases | Potential project-level cases | Blocked pending upstream licence clarification |

Snippet pairs can support code-level classification but cannot establish which files in an entire repository were affected. Issue-fix tests show the intended fix signal, not an exhaustive file-level impact map.

## Manual intake stages

### Stage 0 — inventory only

Maintain the source registry at data/case-sources.json. Record public source URL, known version, published scale, granularity, repository licence status, underlying-project review requirement and current import status. Do not mirror or redistribute unapproved artefacts.

### Stage 1 — choose one case, not an entire dataset

The first external pilot should be one Python task from SWE-bench, or one PyBugHive case after licence clarification. Pin task ID, immutable task-repository revision, original project URL, base/fixed commits, changed-file list, reference patch, tests, test command, environment/Docker image digest, rights review and known omissions.

### Stage 2 — local-only raw intake

Keep source data outside the public Git working tree or in ignored local directories:
- data/raw/<dataset>/<revision>/ — immutable source checkout/archive, never committed;
- data/staged/ — temporary conversion and validation workspace;
- data/manifests/ — compact JSON manifests with revision, rights-review URL, paths, byte counts and SHA-256 hashes;
- data/derived/ — regenerated normalized records, separate from raw source;
- data/exports/ — only validated, rights-cleared cases intentionally approved for distribution.

tools/build_dataset_manifest.py hashes an existing checkout. It does not download, copy, execute or publish source data. It requires a full commit SHA and an HTTPS link to recorded rights review; it skips .git, virtual environments, caches, .DS_Store and symlinks.

Example after rights review:

    python tools/build_dataset_manifest.py --root /path/to/pinned/checkout --dataset-id swebench-python-pilot --source-url https://github.com/SWE-bench/SWE-bench --source-revision FULL_COMMIT_SHA --rights-review-url HTTPS_REVIEW_URL --output /path/to/manifests/swebench-python-pilot.json

The placeholders above are not actual revisions or completed rights reviews. A human must verify licences, task correctness and execution.

### Stage 3 — normalize without losing provenance

Keep source identity, change identity, test identity, static findings, runtime findings, human/model predictions and limitations as separate layers. Every derived row must reference the source manifest and be reproducible from it.

## Tools and storage

Keep data tooling separate from the browser and core app. Start with the Python standard library, Git CLI, pytest and the existing jsonschema test dependency. Add optional tools only when a first dataset justifies them:
- Hugging Face datasets / huggingface_hub for selected dataset records, not bulk downloads by default.
- PyArrow / Parquet for compact normalized tables.
- DuckDB for local SQL exploration over Parquet/JSON.
- Polars for memory-conscious ETL when a repeatable transform exists.
- Docker for repository-specific test environments.

Do not install pandas, PyArrow, DuckDB, Polars or Hugging Face packages in the browser bundle or base application. Lock optional versions only when the source and local workflow are selected.

For the manual stage, use local disk + versioned manifests + Parquet + DuckDB. A future hosted service could use object storage, relational metadata and queued isolated workers. Cloudflare Pages is only the static frontend; it is not corpus storage or a safe arbitrary-code execution environment. Hosted ingestion needs threat-model, tenancy, retention/deletion, quotas, source-rights and product-approval work.

## AI / ML path — later

1. Build a rights-cleared, deterministic evaluation corpus before training.
2. Use repository-held-out and time-held-out splits to reduce leakage from memorized projects and duplicate fixes.
3. Label source changes, static relationships, file exercise, runtime trace changes and unknown separately.
4. Keep benchmark tests, human labels and SwC runtime observations as separate evidence sources.
5. Capture predictions before revealing outcomes; measure precision, recall, calibration, abstention and failure cases.
6. Train a baseline only after enough defensible labels exist; compare against deterministic and simple statistical baselines.
7. Keep model output as GUESSED until separate runtime or human verification produces the corresponding evidence.

The long-term SaaS direction is a hypothesis, not a validated product claim. No training, prediction service, customer-data workflow, account, billing or commercial deployment exists here.
