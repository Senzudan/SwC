import json

from swc.predict import LLMResponse, _parse_prediction, predict


class FakeClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def complete(self, *, system, user):
        self.calls.append((system, user))
        return self.responses.pop(0)


def response(change, example, old, new):
    return json.dumps({
        "will_behaviour_change": change,
        "example_input": example,
        "expected_old": old,
        "expected_new": new,
    })


def test_parse_rejects_extra_fields():
    try:
        _parse_prediction('{"will_behaviour_change": false, "example_input": [], "expected_old": 1, "expected_new": 1, "label": "no_change"}')
    except ValueError as exc:
        assert "exactly" in str(exc)
    else:
        raise AssertionError("extra fields must be rejected")


def test_predict_retries_invalid_json_once_then_confirms_in_sandbox():
    client = FakeClient([
        LLMResponse("not json", input_tokens=2, output_tokens=1),
        LLMResponse(response(True, [4], 4, 5), input_tokens=3, output_tokens=2),
    ])
    result = predict(
        "def f(value):\n    return value\n",
        "def f(value):\n    return value + 1\n",
        "f",
        "increment by one",
        client=client,
    )
    assert len(client.calls) == 2
    assert result["status"] == "CONFIRMED"
    assert result["observed_old"]["value"] == 4
    assert result["observed_new"]["value"] == 5
    prompt_data = json.loads(client.calls[0][1])
    assert set(prompt_data) == {"function_name", "stated_intent", "old_code", "new_code"}


def test_predict_marks_wrong_expected_value():
    client = FakeClient([LLMResponse(response(True, [2], 2, 9))])
    result = predict(
        "def f(value):\n    return value\n",
        "def f(value):\n    return value + 1\n",
        "f",
        "increment",
        client=client,
    )
    assert result["status"] == "WRONG"


def test_predict_not_tested_without_provider_config(monkeypatch):
    for key in ("SWC_LLM_BASE_URL", "SWC_LLM_MODEL", "SWC_LLM_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    from swc.predict import client_from_env

    try:
        client_from_env()
    except RuntimeError as exc:
        assert "SWC_LLM_BASE_URL" in str(exc)
    else:
        raise AssertionError("missing provider configuration must fail closed")
