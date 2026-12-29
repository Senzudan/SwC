import asyncio
import importlib.util
import json
import os
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from swc import webapp


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(webapp, "compare", lambda *args, **kwargs: {
        "verdict": "DIFFERENT",
        "seed": 17,
        "inputs_tried": 1,
        "smallest_differing_input": ["<script>alert(1)</script>"],
        "old": {"status": "value", "value": "<b>old</b>"},
        "new": {"status": "value", "value": "<img src=x>"},
    })
    return TestClient(webapp.app, base_url="http://127.0.0.1:8501")


def payload(**overrides):
    data = {
        "old": "def f():\n    return 1\n",
        "new": "def f():\n    return 2\n",
        "function_name": "f",
        "intent": "change value",
        "guess": "different",
        "ai_requested": False,
    }
    data.update(overrides)
    return data


def test_host_rejects_foreign_host(client):
    response = client.post("/api/compare", headers={"host": "evil.example", "content-type": "application/json"}, content=json.dumps(payload()))
    assert response.status_code == 403


def test_origin_rejects_foreign_origin(client):
    response = client.post("/api/compare", headers={"origin": "https://evil.example", "content-type": "application/json"}, content=json.dumps(payload()))
    assert response.status_code == 403


def test_origin_allows_matching_local_origin(client):
    good = client.post("/api/compare", headers={"origin": "http://127.0.0.1:8501", "host": "127.0.0.1:8501", "content-type": "application/json"}, content=json.dumps(payload()))
    assert good.status_code == 200


def test_requires_json_content_type(client):
    response = client.post("/api/compare", content=json.dumps(payload()), headers={"content-type": "text/plain"})
    assert response.status_code == 415


def test_rejects_oversized_body_before_parse(client):
    body = b" " * (webapp.MAX_BODY_BYTES + 1)
    response = client.post("/api/compare", content=body, headers={"content-type": "application/json"})
    assert response.status_code == 413


def test_rejects_individual_code_over_limit(client):
    response = client.post("/api/compare", json=payload(old="x" * (webapp.MAX_CODE_BYTES + 1)))
    assert response.status_code == 413


def test_one_compare_at_a_time(client, monkeypatch):
    started = threading.Event()
    release = threading.Event()

    def blocking_compare(*args, **kwargs):
        started.set()
        release.wait(timeout=3)
        return {"verdict": "NO DIFFERENCE FOUND", "inputs_tried": 1}

    monkeypatch.setattr(webapp, "compare", blocking_compare)
    body = json.dumps(payload())
    headers = {"content-type": "application/json", "host": "127.0.0.1:8501"}
    first_response = {}

    def first_call():
        first_response["response"] = client.post("/api/compare", content=body, headers=headers)

    thread = threading.Thread(target=first_call)
    thread.start()
    assert started.wait(timeout=2)
    second = client.post("/api/compare", content=body, headers=headers)
    release.set()
    thread.join(timeout=5)
    assert second.status_code == 429
    assert first_response["response"].status_code == 200


def test_ai_requested_only_after_locked_guess_and_failure_does_not_block_compare(client, monkeypatch):
    monkeypatch.setattr(webapp, "predict", lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("provider down")))
    response = client.post("/api/compare", json=payload(ai_requested=True))
    assert response.status_code == 200
    body = response.json()
    assert body["comparison"]["verdict"] == "DIFFERENT"
    assert body["ai"]["status"] == "NOT TESTED"
    assert "provider down" not in json.dumps(body)


def test_missing_provider_marks_ai_not_tested_without_blocking_compare(client, monkeypatch):
    monkeypatch.delenv("SWC_LLM_BASE_URL", raising=False)
    monkeypatch.delenv("SWC_LLM_MODEL", raising=False)
    monkeypatch.delenv("SWC_LLM_API_KEY", raising=False)
    response = client.post("/api/compare", json=payload(ai_requested=True))
    assert response.status_code == 200
    body = response.json()
    assert body["comparison"]["verdict"] == "DIFFERENT"
    assert body["ai"]["status"] == "NOT TESTED"
    assert "SWC_LLM_API_KEY" not in json.dumps(body)


def test_static_page_uses_text_content_not_innerhtml():
    js = (Path(__file__).parents[1] / "static" / "app.js").read_text()
    html = (Path(__file__).parents[1] / "static" / "index.html").read_text()
    assert "innerHTML" not in js
    assert "textContent" in js
    assert "Guess what this" in html


def test_app_edit_resets_guess_and_result():
    js = (Path(__file__).parents[1] / "static" / "app.js").read_text()
    assert "resetOnEdit" in js
    assert "lockedGuess = null" in js
    assert "clearResult()" in js


def test_server_binds_only_loopback():
    source = (Path(__file__).parents[1] / "src" / "swc" / "webapp.py").read_text()
    assert 'uvicorn.run(app, host="127.0.0.1"' in source


def test_output_is_only_from_existing_compare_entrypoint(monkeypatch, client):
    invoked = []
    monkeypatch.setattr(webapp, "compare", lambda *args, **kwargs: invoked.append("compare") or {"verdict": "NO DIFFERENCE FOUND", "inputs_tried": 1})
    response = client.post("/api/compare", json=payload())
    assert response.status_code == 200
    assert invoked == ["compare"]
    source = (Path(__file__).parents[1] / "src" / "swc" / "webapp.py").read_text()
    assert "from .runner import run_function" not in source


def test_static_security_headers_present(client):
    response = client.get("/")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "default-src 'self'" in response.headers["content-security-policy"]


def test_ai_call_is_not_in_compare_handler_unless_requested(monkeypatch, client):
    calls = []
    monkeypatch.setattr(webapp, "predict", lambda *a, **k: calls.append(1) or {"status": "CONFIRMED"})
    response = client.post("/api/compare", json=payload(ai_requested=False))
    assert response.status_code == 200
    assert calls == []
