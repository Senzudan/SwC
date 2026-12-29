"""Local-only FastAPI service for the static See What Changes page."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import BaseHTTPMiddleware

from .compare import compare
from .predict import predict


ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "static"
MAX_BODY_BYTES = 64 * 1024
MAX_CODE_BYTES = 16 * 1024
_run_lock = threading.Lock()

EXAMPLES = {
    "clamp": {
        "label": "Clamp negatives",
        "old": "def f(value: int):\n    return value\n",
        "new": "def f(value: int):\n    return max(0, value)\n",
        "function_name": "f",
        "intent": "Clamp negative values to zero.",
    },
    "unique": {
        "label": "Keep unique order",
        "old": "def f(items: list[int]):\n    return list(dict.fromkeys(items))\n",
        "new": "def f(items: list[int]):\n    return sorted(set(items))\n",
        "function_name": "f",
        "intent": "Remove duplicates while preserving first-seen order.",
    },
    "mutation": {
        "label": "Avoid input mutation",
        "old": "def f(items: list[int]):\n    items.sort()\n    return items\n",
        "new": "def f(items: list[int]):\n    return sorted(items)\n",
        "function_name": "f",
        "intent": "Return sorted values without changing the caller's list.",
    },
}


class LocalRequestGuard(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        host_header = request.headers.get("host", "")
        host = host_header.rsplit(":", 1)[0].strip("[]").lower()
        if host not in {"127.0.0.1", "localhost"}:
            return JSONResponse({"error": "Host must be localhost or 127.0.0.1"}, status_code=403)

        origin = request.headers.get("origin")
        if origin:
            parsed = urlsplit(origin)
            origin_host = (parsed.hostname or "").lower()
            request_host = host
            if origin_host not in {"127.0.0.1", "localhost"} or origin_host != request_host:
                return JSONResponse({"error": "Origin must match the local host"}, status_code=403)
            if parsed.scheme not in {"http", "https"}:
                return JSONResponse({"error": "Invalid Origin scheme"}, status_code=403)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
        return response


app = FastAPI(title="See What Changes", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(LocalRequestGuard)


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html", media_type="text/html; charset=utf-8")


@app.get("/style.css")
def stylesheet() -> FileResponse:
    return FileResponse(STATIC / "style.css", media_type="text/css; charset=utf-8")


@app.get("/app.js")
def javascript() -> FileResponse:
    return FileResponse(STATIC / "app.js", media_type="application/javascript; charset=utf-8")


@app.get("/api/examples")
def examples() -> JSONResponse:
    return JSONResponse(EXAMPLES)


@app.post("/api/compare")
async def compare_endpoint(request: Request) -> JSONResponse:
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type != "application/json":
        return JSONResponse({"error": "Content-Type must be application/json"}, status_code=415)
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > MAX_BODY_BYTES:
                return JSONResponse({"error": "Request body exceeds size limit"}, status_code=413)
        except ValueError:
            return JSONResponse({"error": "Invalid Content-Length"}, status_code=400)
    chunks = []
    total = 0
    try:
        async for chunk in request.stream():
            total += len(chunk)
            if total > MAX_BODY_BYTES:
                return JSONResponse({"error": "Request body exceeds size limit"}, status_code=413)
            chunks.append(chunk)
        body = b"".join(chunks)
    except Exception:
        return JSONResponse({"error": "Could not read request body"}, status_code=400)
    try:
        payload = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JSONResponse({"error": "Invalid JSON"}, status_code=400)
    if not isinstance(payload, dict):
        return JSONResponse({"error": "JSON body must be an object"}, status_code=400)

    old = payload.get("old")
    new = payload.get("new")
    name = payload.get("function_name")
    intent = payload.get("intent", "")
    guess = payload.get("guess")
    wants_ai = payload.get("ai_requested", False)
    if not all(isinstance(v, str) for v in (old, new, name, intent)):
        return JSONResponse({"error": "old, new, function_name and intent must be strings"}, status_code=422)
    if len(old.encode("utf-8")) > MAX_CODE_BYTES or len(new.encode("utf-8")) > MAX_CODE_BYTES:
        return JSONResponse({"error": "Each function source exceeds the code size limit"}, status_code=413)
    if guess not in {"same behaviour", "different"}:
        return JSONResponse({"error": "Lock in a guess before comparing"}, status_code=422)
    if not isinstance(wants_ai, bool):
        return JSONResponse({"error": "ai_requested must be a boolean"}, status_code=422)

    if not _run_lock.acquire(blocking=False):
        return JSONResponse({"error": "A comparison is already running"}, status_code=429)

    try:
        try:
            result = await run_in_threadpool(compare, old, new, name, seed=20250617, max_examples=20)
        except Exception as exc:
            return JSONResponse({"verdict": "NOT TESTED", "reason": f"Comparison failed: {type(exc).__name__}"}, status_code=200)

        response = {"comparison": result, "guess": guess, "ai": None}
        if wants_ai:
            try:
                ai_result = await run_in_threadpool(predict, old, new, name, intent)
                status = ai_result.get("status")
                response["ai"] = {
                    "status": status if status in {"CONFIRMED", "WRONG", "NOT TESTED"} else "NOT TESTED",
                    "prediction": ai_result.get("prediction"),
                    "reason": ai_result.get("reason"),
                }
            except Exception as exc:
                response["ai"] = {"status": "NOT TESTED", "reason": f"AI prediction unavailable: {type(exc).__name__}"}
        return JSONResponse(response)
    finally:
        _run_lock.release()


def run_local() -> None:
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8501, access_log=False)


if __name__ == "__main__":
    run_local()
