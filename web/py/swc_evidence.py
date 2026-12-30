"""Pure report-to-evidence adapter. The analysis engine/report contract is not modified."""
from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any

SCHEMA_VERSION = "1.0"
SOURCE_TYPES = {"prepared_example", "git_revision", "external_benchmark", "uploaded_project"}
EXECUTION_STATUSES = {"not_run", "completed", "failed", "not_tested", "not_exercised"}
STATIC_LABELS = {"CHANGED", "LINKED", "UNKNOWN", "NO CALL PATH"}
OBSERVED_LABELS = {"CHANGED", "SAME", "NOT EXERCISED"}
PREDICTION_LABELS = {"SAME", "DIFFERENT", "AFFECTED", "NOT_AFFECTED"}


def _map(value: Any, name: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ValueError(f"{name} must be an object")
    return value


def _text(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    return value


def _time(value: Any, name: str) -> str:
    value = _text(value, name)
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{name} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{name} must include a timezone")
    return value


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def _unique(values: Sequence[Any]) -> list[str]:
    result, seen = [], set()
    for value in values:
        if isinstance(value, str) and value and value not in seen:
            seen.add(value)
            result.append(value)
    return result


def _context(context: Mapping[str, Any]):
    p_in = _map(context.get("provenance"), "context.provenance")
    source_type = _text(p_in.get("source_type"), "provenance.source_type")
    if source_type not in SOURCE_TYPES:
        raise ValueError(f"unsupported provenance.source_type: {source_type}")
    provenance = {"source_type": source_type, "case_id": _text(p_in.get("case_id"), "provenance.case_id")}
    for key in ("repository_url", "base_commit", "head_commit", "source_license"):
        if p_in.get(key) is not None:
            provenance[key] = _text(p_in[key], f"provenance.{key}")

    a_in = _map(context.get("analysis"), "context.analysis")
    analysis = {
        "tool": _text(a_in.get("tool"), "analysis.tool"),
        "tool_version": _text(a_in.get("tool_version"), "analysis.tool_version"),
        "created_at": _time(a_in.get("created_at"), "analysis.created_at"),
    }
    execution = None
    if context.get("execution") is not None:
        e_in = _map(context["execution"], "context.execution")
        status = _text(e_in.get("status"), "execution.status")
        if status not in EXECUTION_STATUSES:
            raise ValueError(f"unsupported execution.status: {status}")
        execution = {"status": status}
        for key in ("run_id", "runtime", "runtime_version", "input_digest"):
            if e_in.get(key) is not None:
                execution[key] = _text(e_in[key], f"execution.{key}")
        if e_in.get("completed_at") is not None:
            execution["completed_at"] = _time(e_in["completed_at"], "execution.completed_at")
    return provenance, analysis, execution


def _id(case_id, path, claim_type, method, provenance, discriminator):
    identity = {
        "case_id": case_id, "path": path, "claim_type": claim_type, "method": method,
        "base_commit": provenance.get("base_commit"),
        "head_commit": provenance.get("head_commit"),
        "discriminator": discriminator,
    }
    return "sha256:" + hashlib.sha256(_json(identity).encode("utf-8")).hexdigest()


def _record(*, case_id, path, claim_type, summary, provenance, analysis, evidence,
            limitations, discriminator, symbol=None, execution=None, prediction=None,
            unknown_reason=None):
    result = {
        "schema_version": SCHEMA_VERSION,
        "claim_id": _id(case_id, path, claim_type, analysis["method"], provenance, discriminator),
        "claim_type": claim_type,
        "subject": {"path": path},
        "summary": summary,
        "provenance": dict(provenance),
        "analysis": dict(analysis),
        "evidence": evidence,
        "limitations": _unique(limitations),
    }
    if symbol:
        result["subject"]["symbol"] = symbol
    if execution is not None:
        result["execution"] = dict(execution)
    if prediction is not None:
        result["prediction"] = dict(prediction)
    if unknown_reason:
        result["unknown_reason"] = unknown_reason
    return result


def _unknown(*, case_id, path, reason, provenance, analysis, evidence,
             limitations, discriminator, execution=None):
    return _record(
        case_id=case_id, path=path, claim_type="UNKNOWN", summary=reason,
        provenance=provenance,
        analysis={
            "method": analysis.get("method", "static_ast"),
            "tool": analysis["tool"], "tool_version": analysis["tool_version"],
            "created_at": analysis["created_at"],
        },
        evidence=evidence, limitations=limitations, discriminator=discriminator,
        execution=execution, unknown_reason=reason,
    )


def _file_execution(execution, status, count):
    if execution is None:
        return None
    result = {"status": status, "input_count": count}
    for key in ("run_id", "runtime", "runtime_version", "completed_at", "input_digest"):
        if execution.get(key) is not None:
            result[key] = execution[key]
    return result


def _execution_complete(execution):
    return (
        execution is not None
        and execution.get("status") == "completed"
        and all(isinstance(execution.get(key), str) and execution[key]
                for key in ("run_id", "runtime", "runtime_version", "completed_at"))
    )


def _static(file, case_id, provenance, analysis, limits):
    path = _text(file.get("name"), "file.name")
    label = _text(file.get("static"), f"{path}.static")
    if label not in STATIC_LABELS:
        raise ValueError(f"{path}: unsupported static label {label!r}")
    if label == "CHANGED":
        # Direct source-diff anchors are not one of the four claim types.
        return [], {
            "path": path, "static_label": "CHANGED",
            "changed_functions": list(file.get("changed_functions") or []),
            "module_level_changed": bool(file.get("module_level_changed", False)),
            "summary": "This file is in the direct source-change set; this is not a runtime behavior claim.",
        }
    if label == "LINKED":
        paths = file.get("paths") or []
        if not isinstance(paths, list) or not paths:
            reason = "The report labelled this file LINKED but supplied no resolved path evidence."
            return [_unknown(
                case_id=case_id, path=path, reason=reason, provenance=provenance,
                analysis={**analysis, "method": "static_ast"},
                evidence=[{"kind": "manual_note", "detail": reason, "source_path": path}],
                limitations=limits + ["A LINKED label without a resolved path is not a positive link claim."],
                discriminator="static-linked-without-path",
            )], None
        evidence, targets = [], []
        for raw in paths:
            row = _map(raw, f"{path}.paths[]")
            resolved = _text(row.get("path"), f"{path}.paths[].path")
            target = resolved.split(" -> ")[-1]
            targets.append(target)
            version = row.get("version")
            evidence.append({
                "kind": "resolved_call",
                "detail": resolved + (f" (version: {version})" if isinstance(version, str) else ""),
                "source_path": path, "target_symbol": target,
            })
        return [_record(
            case_id=case_id, path=path, claim_type="LINKED",
            summary="Static analysis resolved one or more source-level paths from this file to changed code. This does not establish a runtime behavior difference.",
            provenance=provenance,
            analysis={"method": "static_ast", **analysis},
            evidence=evidence,
            limitations=limits + ["A resolved static path is not proof that this file's runtime behavior changed."],
            discriminator="static-linked", symbol=", ".join(_unique(targets)),
        )], None
    if label == "NO CALL PATH":
        reason = "The supported static resolver found no resolved call path for this file. This is not evidence that the file is unaffected."
        return [_unknown(
            case_id=case_id, path=path, reason=reason, provenance=provenance,
            analysis={**analysis, "method": "static_ast"},
            evidence=[{"kind": "no_resolved_path", "detail": reason, "source_path": path}],
            limitations=limits + ["NO CALL PATH describes the resolver's supported patterns; it is not a no-impact verdict."],
            discriminator="static-no-resolved-path",
        )], None

    unresolved = file.get("unresolved") or []
    evidence, reasons = [], []
    for raw in unresolved:
        row = _map(raw, f"{path}.unresolved[]")
        if isinstance(row.get("reason"), str) and row["reason"]:
            reasons.append(row["reason"])
        detail = {key: row[key] for key in ("function", "line", "expression", "reason", "via", "version") if row.get(key) is not None}
        item = {"kind": "unresolved_call", "detail": _json(detail), "source_path": path}
        if isinstance(row.get("line"), int) and row["line"] > 0:
            item["source_line"] = row["line"]
        evidence.append(item)
    if not evidence:
        reason = "The static resolver marked this file UNKNOWN but supplied no structured unresolved-call detail."
        evidence = [{"kind": "manual_note", "detail": reason, "source_path": path}]
    else:
        reason = "Static resolution is incomplete: " + "; ".join(_unique(reasons))
    return [_unknown(
        case_id=case_id, path=path, reason=reason, provenance=provenance,
        analysis={**analysis, "method": "static_ast"}, evidence=evidence,
        limitations=limits + ["UNKNOWN means static evidence is unresolved; it does not mean unaffected."],
        discriminator="static-unknown",
    )], None


def _observed(file, case_id, provenance, analysis, execution, limits):
    path = _text(file.get("name"), "file.name")
    label = _text(file.get("observed"), f"{path}.observed")
    run_key = (execution or {}).get("run_id", "unattributed")
    if label not in OBSERVED_LABELS:
        raise ValueError(f"{path}: unsupported observed label {label!r}")
    exercised = file.get("inputs_exercised") or []
    differing = file.get("inputs_differing") or []
    for name, values in (("inputs_exercised", exercised), ("inputs_differing", differing)):
        if not isinstance(values, list) or any(not isinstance(v, int) or v < 1 for v in values):
            raise ValueError(f"{path}.{name} must contain positive input indexes")

    if label == "NOT EXERCISED":
        reason = "None of the prepared inputs entered this file. There is no runtime observation for this file; NOT EXERCISED is not the same as SAME."
        return _unknown(
            case_id=case_id, path=path, reason=reason, provenance=provenance,
            analysis={**analysis, "method": "runtime_trace"},
            evidence=[{"kind": "not_exercised", "detail": reason, "source_path": path}],
            limitations=limits + ["NOT EXERCISED is not evidence of unchanged behavior."],
            discriminator="runtime-not-exercised-" + run_key,
            execution=_file_execution(execution, "not_exercised", 0),
        )

    if label == "CHANGED" and not differing:
        reason = "The report says CHANGED but lists no differing input for this file; the report is internally inconsistent."
        return _unknown(
            case_id=case_id, path=path, reason=reason, provenance=provenance,
            analysis={**analysis, "method": "runtime_trace"},
            evidence=[{"kind": "manual_note", "detail": reason, "source_path": path}],
            limitations=limits, discriminator="runtime-changed-without-witness-" + run_key,
            execution=_file_execution(execution, (execution or {}).get("status", "not_tested"), len(exercised)),
        )
    if label == "SAME" and differing:
        reason = "The report says SAME but also lists differing inputs for this file; the report is internally inconsistent."
        return _unknown(
            case_id=case_id, path=path, reason=reason, provenance=provenance,
            analysis={**analysis, "method": "runtime_trace"},
            evidence=[{"kind": "manual_note", "detail": reason, "source_path": path}],
            limitations=limits, discriminator="runtime-same-with-differing-inputs-" + run_key,
            execution=_file_execution(execution, (execution or {}).get("status", "not_tested"), len(exercised)),
        )

    if not exercised:
        reason = f"The report says {label}, but no prepared input is listed as entering this file. No OBSERVED claim is emitted."
        status = (execution or {}).get("status", "not_tested")
        if status not in EXECUTION_STATUSES:
            status = "not_tested"
        return _unknown(
            case_id=case_id, path=path, reason=reason, provenance=provenance,
            analysis={**analysis, "method": "runtime_trace"},
            evidence=[{"kind": "manual_note", "detail": reason, "source_path": path}],
            limitations=limits + ["Runtime evidence requires at least one input that exercised this file."],
            discriminator="runtime-label-without-exercised-input-" + run_key,
            execution=_file_execution(execution, status, 0),
        )

    if not _execution_complete(execution):
        status = (execution or {}).get("status", "missing")
        if status not in EXECUTION_STATUSES:
            status = "not_tested"
        required_fields = {
            "run_id": "run ID",
            "runtime": "runtime identity",
            "runtime_version": "runtime version",
            "completed_at": "completion timestamp",
        }
        missing_fields = [
            label for key, label in required_fields.items()
            if not isinstance((execution or {}).get(key), str) or not (execution or {}).get(key)
        ]
        missing_detail = ", ".join(missing_fields) if missing_fields else "completed execution status"
        reason = (
            f"The report says {label}, but complete runtime provenance was not supplied "
            f"(execution status: {status}; missing: {missing_detail}). No OBSERVED claim is emitted."
        )
        return _unknown(
            case_id=case_id, path=path, reason=reason, provenance=provenance,
            analysis={**analysis, "method": "runtime_trace"},
            evidence=[{"kind": "manual_note", "detail": reason, "source_path": path}],
            limitations=limits + ["An unattributed runtime label is not an OBSERVED claim."],
            discriminator="runtime-provenance-incomplete-" + run_key,
            execution=_file_execution(execution, status, len(exercised)),
        )

    if label == "CHANGED":
        detail = {"result": "CHANGED", "inputs_exercised": exercised, "inputs_differing": differing, "first_difference": file.get("first_difference")}
        first_input = file.get("first_difference_input")
        input_ref = first_input.get("display") if isinstance(first_input, Mapping) else None
        summary = f"Runtime traces differed for this file on {len(differing)} of {len(exercised)} file-exercising prepared inputs."
    else:
        detail = {"result": "SAME", "inputs_exercised": exercised, "explanation": "Per-file runtime traces matched for the listed inputs that entered this file."}
        input_ref = "prepared input indexes: " + ", ".join(str(value) for value in exercised)
        summary = f"Runtime traces matched for this file on {len(exercised)} file-exercising prepared inputs."
    evidence = {"kind": "input_output", "detail": _json(detail), "source_path": path}
    if isinstance(input_ref, str) and input_ref:
        evidence["input_ref"] = input_ref
    file_exec = _file_execution(execution, "completed", len(exercised))
    limitations = limits + ["Runtime observations cover only prepared inputs that entered this file during this run."]
    if label == "SAME":
        limitations.append("SAME over a finite input set does not prove equivalence or safety.")
    return _record(
        case_id=case_id, path=path, claim_type="OBSERVED", summary=summary,
        provenance=provenance,
        analysis={"method": "runtime_trace", **analysis},
        evidence=[evidence], limitations=limitations,
        discriminator="runtime-" + label.lower() + "-" + run_key, execution=file_exec,
    )


def _predictions(predictions, case_id, paths, provenance, analysis, context, limits):
    if not isinstance(predictions, Sequence) or isinstance(predictions, (str, bytes)):
        raise ValueError("predictions must be a sequence of prediction objects")
    reveal_at = _time(context.get("revealed_at", analysis["created_at"]), "context.revealed_at")
    reveal_dt = datetime.fromisoformat(reveal_at.replace("Z", "+00:00"))
    records = []
    for index, raw in enumerate(predictions):
        row = _map(raw, f"predictions[{index}]")
        path = _text(row.get("path"), f"predictions[{index}].path")
        if path not in paths:
            raise ValueError(f"prediction path is not present in the report: {path}")
        actor = _text(row.get("actor"), f"predictions[{index}].actor")
        if actor not in {"human", "model"}:
            raise ValueError(f"unsupported prediction actor: {actor}")
        label = _text(row.get("label"), f"predictions[{index}].label")
        if label not in PREDICTION_LABELS:
            raise ValueError(f"unsupported prediction label: {label}")
        predicted_at = _time(row.get("predicted_at"), f"predictions[{index}].predicted_at")
        if datetime.fromisoformat(predicted_at.replace("Z", "+00:00")) >= reveal_dt:
            raise ValueError("a GUESSED prediction must be timestamped before results were revealed")
        prediction = {"actor": actor, "label": label, "predicted_at": predicted_at}
        if actor == "model":
            prediction["model_id"] = _text(row.get("model_id"), f"predictions[{index}].model_id")
        method = "human_prediction" if actor == "human" else "model_prediction"
        detail = f"{actor} predicted {label} for {path} before the result was revealed."
        records.append(_record(
            case_id=case_id, path=path, claim_type="GUESSED", summary=detail,
            provenance=provenance,
            analysis={"method": method, "tool": analysis["tool"], "tool_version": analysis["tool_version"], "created_at": predicted_at},
            evidence=[{"kind": "prediction", "detail": detail, "source_path": path}],
            limitations=limits + ["A prediction is an expectation recorded before the result; it is not runtime evidence."],
            discriminator=f"prediction-{actor}-{label}-{predicted_at}-{index}",
            prediction=prediction,
        ))
    return records


def build_evidence_document(
    report: Mapping[str, Any],
    context: Mapping[str, Any],
    predictions: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Adapt a report without replacing or mutating it.

    context.provenance requires source_type/case_id; context.analysis requires
    tool/tool_version/created_at. OBSERVED additionally requires execution status,
    run_id, runtime, runtime_version and completed_at, plus per-file exercised inputs.
    Direct source changes are returned separately in change_anchors.
    """
    report = _map(report, "report")
    context = _map(context, "context")
    provenance, analysis, execution = _context(context)
    case_id = provenance["case_id"]
    files = report.get("files")
    if not isinstance(files, list):
        raise ValueError("report.files must be a list")
    raw_limits = report.get("limits") or []
    if not isinstance(raw_limits, list):
        raise ValueError("report.limits must be a list")
    limits = _unique(raw_limits)
    records, anchors, paths = [], [], set()
    for raw in sorted(files, key=lambda item: str(item.get("name", "")) if isinstance(item, Mapping) else ""):
        file = _map(raw, "report.files[]")
        path = _text(file.get("name"), "file.name")
        if path in paths:
            raise ValueError(f"report.files contains duplicate path: {path}")
        paths.add(path)
        static_records, anchor = _static(file, case_id, provenance, analysis, limits)
        records.extend(static_records)
        if anchor is not None:
            anchors.append(anchor)
        records.append(_observed(file, case_id, provenance, analysis, execution, limits))
    if predictions:
        records.extend(_predictions(predictions, case_id, paths, provenance, analysis, context, limits))
    return {"schema_version": SCHEMA_VERSION, "case_id": case_id, "change_anchors": anchors, "records": records}
