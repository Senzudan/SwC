"""LLM-backed behavior prediction with a provider-neutral interface."""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from typing import Any, Protocol

from .runner import run_function


class LLMClient(Protocol):
    def complete(self, *, system: str, user: str) -> "LLMResponse": ...


@dataclass
class LLMResponse:
    text: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    cost_usd: float | None = None
    raw: Any = None


class CompatibleChatClient:
    """Small HTTP adapter for chat-completions-compatible APIs."""

    def __init__(self, base_url: str, model: str, api_key: str, timeout: float = 30):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout = timeout

    def complete(self, *, system: str, user: str) -> LLMResponse:
        import urllib.error
        import urllib.request

        url = self.base_url
        if not url.endswith("/chat/completions"):
            url += "/chat/completions"
        payload = json.dumps({
            "model": self.model,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }).encode("utf-8")
        request = urllib.request.Request(
            url,
            data=payload,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                body = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"LLM request failed: {type(exc).__name__}: {exc}") from exc
        try:
            choice = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ValueError("LLM response is missing choices[0].message.content") from exc
        usage = body.get("usage") or {}
        cost = body.get("cost_usd")
        if cost is None and isinstance(body.get("usage"), dict):
            cost = body["usage"].get("cost_usd")
        return LLMResponse(
            text=choice,
            input_tokens=usage.get("prompt_tokens"),
            output_tokens=usage.get("completion_tokens"),
            cost_usd=cost,
            raw=body,
        )


def client_from_env() -> CompatibleChatClient:
    base_url = os.environ.get("SWC_LLM_BASE_URL")
    model = os.environ.get("SWC_LLM_MODEL")
    api_key = os.environ.get("SWC_LLM_API_KEY")
    if not base_url or not model or not api_key:
        raise RuntimeError(
            "set SWC_LLM_BASE_URL, SWC_LLM_MODEL, and SWC_LLM_API_KEY to configure an LLM provider"
        )
    return CompatibleChatClient(base_url, model, api_key)


def predict(
    old: str,
    new: str,
    function_name: str,
    intent: str,
    *,
    client: LLMClient | None = None,
) -> dict[str, Any]:
    """Ask an LLM to predict behavior change, then validate by running its case.

    The model receives only the old/new source and stated intent. It is not given
    labels, fixed inputs, or execution results. Invalid JSON/schema gets one retry.
    """
    if client is None:
        client = client_from_env()

    system = (
        "Predict whether two Python function versions behave differently. "
        "Respond only as a JSON object with exactly these keys: "
        "will_behaviour_change (boolean), example_input (array of positional args), "
        "expected_old (JSON value), expected_new (JSON value). "
        "If you predict no change, still give one illustrative example input and "
        "the expected results for both versions. Do not include markdown."
    )
    user = json.dumps({
        "function_name": function_name,
        "stated_intent": intent,
        "old_code": old,
        "new_code": new,
    }, ensure_ascii=False)

    raw_responses: list[str] = []
    timings: list[float] = []
    tokens_in: list[int] = []
    tokens_out: list[int] = []
    costs: list[float] = []
    parsed = None
    validation_error = None

    for attempt in range(2):
        retry_user = user
        if attempt and validation_error:
            retry_user += "\nYour previous response was invalid: " + validation_error + ". Return corrected JSON only."
        started = time.monotonic()
        try:
            response = client.complete(system=system, user=retry_user)
        except Exception as exc:
            return {
                "status": "NOT TESTED",
                "reason": f"LLM request failed: {type(exc).__name__}: {exc}",
                "raw_responses": raw_responses,
                "model_time_seconds": sum(timings),
                "cost_usd": sum(costs) if costs else None,
            }
        timings.append(time.monotonic() - started)
        raw_responses.append(response.text)
        if response.input_tokens is not None:
            tokens_in.append(response.input_tokens)
        if response.output_tokens is not None:
            tokens_out.append(response.output_tokens)
        if response.cost_usd is not None:
            costs.append(response.cost_usd)
        try:
            parsed = _parse_prediction(response.text)
            validation_error = None
            break
        except ValueError as exc:
            validation_error = str(exc)

    if parsed is None:
        return {
            "status": "NOT TESTED",
            "reason": f"invalid model JSON after one retry: {validation_error}",
            "raw_responses": raw_responses,
            "model_time_seconds": sum(timings),
            "cost_usd": sum(costs) if costs else None,
            "input_tokens": sum(tokens_in) if tokens_in else None,
            "output_tokens": sum(tokens_out) if tokens_out else None,
        }

    args = parsed["example_input"]
    old_result = run_function(old, function_name, json_copy(args), observe_mutation=True)
    new_result = run_function(new, function_name, json_copy(args), observe_mutation=True)
    actual_old = _actual_value(old_result)
    actual_new = _actual_value(new_result)
    changed = _different(old_result, new_result)
    prediction_matches = (
        parsed["will_behaviour_change"] == changed
        and _expected_matches(parsed["expected_old"], actual_old)
        and _expected_matches(parsed["expected_new"], actual_new)
    )

    if old_result.get("status") not in {"value", "exception"} or new_result.get("status") not in {"value", "exception"}:
        verdict = "NOT TESTED"
        reason = "sandbox returned a timeout or container error"
    elif prediction_matches:
        verdict = "CONFIRMED"
        reason = None
    else:
        verdict = "WRONG"
        reason = "sandbox observation did not match predicted change flag and expected results"

    return {
        "status": verdict,
        "reason": reason,
        "prediction": parsed,
        "observed_old": old_result,
        "observed_new": new_result,
        "raw_responses": raw_responses,
        "model_time_seconds": sum(timings),
        "cost_usd": sum(costs) if costs else None,
        "input_tokens": sum(tokens_in) if tokens_in else None,
        "output_tokens": sum(tokens_out) if tokens_out else None,
    }


def _parse_prediction(text: str) -> dict[str, Any]:
    try:
        value = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"not valid JSON: {exc.msg}") from exc
    expected = {"will_behaviour_change", "example_input", "expected_old", "expected_new"}
    if not isinstance(value, dict) or set(value) != expected:
        raise ValueError("JSON must contain exactly the four required keys")
    if not isinstance(value["will_behaviour_change"], bool):
        raise ValueError("will_behaviour_change must be boolean")
    if not isinstance(value["example_input"], list):
        raise ValueError("example_input must be an array of positional arguments")
    return value


def json_copy(value: Any) -> Any:
    return json.loads(json.dumps(value, ensure_ascii=False))


def _actual_value(result: dict[str, Any]) -> Any:
    if result.get("status") == "value":
        return result.get("value")
    if result.get("status") == "exception":
        return {"exception_type": result.get("type"), "message": result.get("message")}
    return {"status": result.get("status"), "type": result.get("type"), "message": result.get("message")}


def _expected_matches(expected: Any, actual: Any) -> bool:
    return expected == actual


def _different(old_result: dict[str, Any], new_result: dict[str, Any]) -> bool:
    if old_result.get("status") != new_result.get("status"):
        return True
    if old_result.get("status") == "value":
        return (
            old_result.get("return_type") != new_result.get("return_type")
            or old_result.get("value") != new_result.get("value")
            or old_result.get("input_after") != new_result.get("input_after")
        )
    if old_result.get("status") == "exception":
        return (
            old_result.get("type") != new_result.get("type")
            or old_result.get("input_after") != new_result.get("input_after")
        )
    return old_result != new_result
