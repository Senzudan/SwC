# SwC evidence model

## Purpose

SwC is an evidence-backed change-impact investigation tool. An observed runtime result, a static dependency path, a prediction and an unknown are different claims. They must remain distinguishable in storage, reports and future APIs.

This document defines the intended record format for new work. The existing UI and engine have not yet been migrated to emit these records.

## Four claim types

| Type | Meaning | Minimum supporting record |
|---|---|---|
| OBSERVED | Both revisions were executed on recorded inputs and a runtime event or outcome was observed. | Run ID, exact revisions, runtime/version, input count and before/after evidence. |
| LINKED | Static analysis resolved a source-level relationship to changed code. | Analysis method/version, source location, target symbol and resolved path. |
| GUESSED | A human or model predicted a result before evidence was revealed. | Actor, prediction label and timestamp. |
| UNKNOWN | The analysis cannot support a conclusion for this subject. | Explicit reason and missing or unresolved evidence. |

These are provenance types, not levels on a confidence scale. Do not compress them into one risk score.

## Record contract

The machine-readable starting point is schemas/evidence-record.schema.json. Each record has a stable claim ID and schema version; a subject path and optional symbol/line range; provenance with dataset/case ID, repository URL, base/head revisions and licence metadata; analysis method, tool/version and timestamp; evidence records with source locations and explicit evidence kinds; optional execution and prediction metadata; and limitations that travel with the claim.

### Required distinctions

1. OBSERVED is valid only when execution completed and at least one input was tried.
2. LINKED records a resolved static relationship; it does not imply a runtime difference.
3. GUESSED must never be upgraded to OBSERVED without an actual run.
4. UNKNOWN must include a reason; it must never default to no-impact.
5. NOT EXERCISED and NOT TESTED are execution states, not positive no-impact verdicts.
6. A finite set of matching outputs does not prove equivalence.
7. Do not emit a numeric confidence field until the method is calibrated against labelled cases.

## Example records

A static edge can be represented by a LINKED claim with subject path invoice.py, symbol invoice_summary, analysis method static_ast, and an evidence item recording the resolved target pricing.discount_for plus source path and line. This is an illustrative record shape, not a new execution result.

An OBSERVED claim must additionally include a completed run, runtime identity, non-zero input count and recorded evidence. A GUESSED claim uses a prediction object. An UNKNOWN claim uses an explicit unknown_reason.

## Migration sequence

1. Preserve the current report JSON and tests.
2. Add an adapter that emits evidence records alongside existing report fields.
3. Test adapter parity against prepared examples and current browser/Python runtimes.
4. Add provenance display in the result details.
5. Only then make the evidence record the canonical API response.

Do not rewrite the comparison engine and report schema in the same change.