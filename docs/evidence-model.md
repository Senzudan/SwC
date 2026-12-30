# SwC evidence model

## Purpose

SwC is an evidence-backed change-impact investigation tool. An observed runtime result, a static dependency path, a prediction and an unknown are different claims. They must remain distinguishable in storage, reports and future APIs.

The machine-readable contract is schemas/evidence-record.schema.json (schema version 1.0). The report adapter in web/py/swc_evidence.py emits a separate evidence document; it does not replace or modify the existing swc_project.impact() report.

## Four claim types

| Type | Meaning | Minimum supporting record |
|---|---|---|
| OBSERVED | A completed, attributable run recorded a per-file trace or outcome on inputs that entered the file. | Explicit run ID, runtime/version, completion timestamp, non-zero per-file input count and evidence. |
| LINKED | Static analysis resolved a source-level path from the file to changed code. | Analysis method/version and one or more resolved paths. |
| GUESSED | A human or model prediction recorded before the result was revealed. | Actor, label and timestamp before reveal; model ID for model predictions. |
| UNKNOWN | The available evidence cannot support a stronger claim. | Explicit reason; unresolved or missing evidence where available. |

These are provenance types, not levels on a confidence scale. Do not compress them into one risk score.

## Adapter output

The build_evidence_document(report, context, predictions=None) function returns:

- schema_version: evidence contract version.
- case_id: explicit provenance case identifier.
- change_anchors: files whose static label is CHANGED, kept separately because a direct source-diff fact is not one of the four behavioral/evidence claim types.
- records: schema-valid claims for other static and runtime findings, plus only explicitly supplied predictions.

The adapter is pure Python and uses only the standard library. It is intentionally not called by the browser UI yet. The current report JSON and worker remain unchanged.

### Required caller context

context.provenance requires source_type and case_id. Optional repository URL, base/head commit and source licence are copied only when supplied; the adapter never invents them.

context.analysis requires tool, tool_version and timezone-aware created_at.

An OBSERVED claim is emitted only when context.execution explicitly supplies:
- status: completed;
- a real run_id;
- runtime and runtime_version;
- timezone-aware completed_at;
- and the file has a non-empty inputs_exercised list in the report.

The record execution.input_count is the number of prepared inputs that actually entered that particular file, not the total number of inputs submitted to the project. input_digest is copied only when the caller provides it. Missing runtime metadata results in UNKNOWN, not OBSERVED.

For predictions, the caller must pass an explicit predictions list containing file path, actor, label and timezone-aware predicted_at. The timestamp must precede context.revealed_at (or analysis.created_at if no reveal timestamp is supplied). Model predictions also require model_id. The adapter never infers GUESSED from a checkbox or reconstructs a prediction after the result.

## Required distinctions

1. OBSERVED is valid only when execution completed, caller supplied run/runtime/timestamp provenance and at least one input exercised the file.
2. LINKED records a resolved static relationship; it does not imply a runtime difference.
3. Directly changed source files appear under change_anchors, not as LINKED or OBSERVED solely because their source changed.
4. NO CALL PATH maps to UNKNOWN with an explicit reason. It is not a no-impact finding.
5. Static UNKNOWN retains its unresolved call/dynamic-dispatch explanation.
6. NOT EXERCISED maps to UNKNOWN, not OBSERVED SAME.
7. GUESSED must be an explicit timestamped prediction made before result disclosure; it is never upgraded to OBSERVED.
8. A finite set of matching traces does not prove equivalence or safety.
9. No numeric confidence field is emitted.

## Validation and parity

- tests/test_evidence_adapter.py validates records against the JSON Schema with Draft 2020-12.
- It covers all three prepared projects, including LINKED/SAME, NO CALL PATH/CHANGED, dynamic UNKNOWN and NOT EXERCISED.
- npm run verify:evidence runs the adapter and prepared-project reports under host CPython and vendored Pyodide, then compares canonical outputs.
- Runtime IDs, timestamps and revisions in parity tests are explicit test fixtures, not production provenance.

## Migration sequence

1. Preserve the current report JSON and tests.
2. Add this adapter alongside the report.
3. Test adapter output and schema validity across prepared examples and host/Pyodide runtimes.
4. Add provenance display in result details, with a real producer for each required context field.
5. Only then consider making evidence records the canonical API response.

Do not rewrite the comparison engine and report schema in the same change. Do not wire the adapter to the browser UI until the UI can supply genuine run IDs, runtime identity and timestamps.
