#!/usr/bin/env python3
"""Static file server for the Pyodide prototype, with hard-coded security headers.

The site itself is fully static: no API, no server-side execution. This script
only exists to serve it with the headers the sandbox depends on. In particular
it gives the worker script *its own* Content-Security-Policy, so the browser
enforces the worker's network limit on the worker itself instead of relying on
inheritance from the page.

    python3 tools/serve_web.py --port 8000

Deployment: serve ``web/`` from any static host that lets you set these headers
(Netlify ``_headers``, Cloudflare Pages ``_headers``, Nginx ``add_header``).
Never drop the worker policy; see docs/pyodide-prototype.md.
"""

from __future__ import annotations

import argparse
import mimetypes
import os
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"

# The page: nothing inline, no external origins at all, one worker from 'self'.
DOCUMENT_CSP = (
    "default-src 'none'; "
    "script-src 'self'; "
    "style-src 'self'; "
    "img-src 'none'; "
    "font-src 'none'; "
    "connect-src 'self'; "
    "worker-src 'self'; "
    "child-src 'none'; "
    "frame-src 'none'; "
    "media-src 'none'; "
    "manifest-src 'none'; "
    "object-src 'none'; "
    "base-uri 'none'; "
    "form-action 'none'; "
    "frame-ancestors 'none'"
)

# The sandbox worker: the only permitted request is the app's own origin, which
# is how the Python runtime itself is loaded. Everything else -- every other
# host, scheme and port -- is refused by the browser.
WORKER_CSP = (
    "default-src 'none'; "
    "script-src 'self' 'wasm-unsafe-eval'; "
    "connect-src 'self'; "
    "worker-src 'none'; "
    "child-src 'none'; "
    "style-src 'none'; "
    "img-src 'none'; "
    "font-src 'none'; "
    "media-src 'none'; "
    "object-src 'none'; "
    "base-uri 'none'; "
    "form-action 'none'; "
    "frame-ancestors 'none'"
)

COMMON_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Embedder-Policy": "require-corp",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Permissions-Policy": (
        "accelerometer=(), camera=(), geolocation=(), gyroscope=(), "
        "microphone=(), payment=(), usb=(), interest-cohort=()"
    ),
}

LONG_CACHE = "public, max-age=31536000, immutable"
NO_STORE = "no-store"

EXTRA_TYPES = {
    ".wasm": "application/wasm",
    ".mjs": "text/javascript; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".py": "text/plain; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".zip": "application/zip",
}


def policy_for(path: str) -> tuple[str | None, str]:
    """Return (content-security-policy, cache-control) for a request path."""
    if path in {"/", "/index.html", "/home.html", "/workspace.html", "/library.html", "/help.html"}:
        return DOCUMENT_CSP, NO_STORE
    if path == "/worker.js":
        return WORKER_CSP, NO_STORE
    if path.startswith("/vendor/"):
        return None, LONG_CACHE
    return None, NO_STORE


class Handler(BaseHTTPRequestHandler):
    server_version = "swc-static"
    sys_version = ""
    protocol_version = "HTTP/1.1"

    def __init__(self, *args, allow_embedding: bool = False, verbose: bool = False, **kwargs):
        self.allow_embedding = allow_embedding
        self.verbose = verbose
        super().__init__(*args, **kwargs)

    def log_message(self, fmt: str, *args) -> None:
        if self.verbose:
            sys.stderr.write("swc-static: " + fmt % args + "\n")

    def do_HEAD(self) -> None:  # noqa: N802 - http.server API
        self._respond(body=False)

    def do_GET(self) -> None:  # noqa: N802 - http.server API
        self._respond(body=True)

    def _respond(self, *, body: bool) -> None:
        path = unquote(urlsplit(self.path).path)
        if path == "/__canary__":
            self._canary(body=body)
            return
        target = self._resolve(path)
        if target is None:
            self._send(HTTPStatus.NOT_FOUND, b"not found\n", "text/plain; charset=utf-8", path, body)
            return
        try:
            payload = target.read_bytes()
        except OSError:
            self._send(HTTPStatus.INTERNAL_SERVER_ERROR, b"unreadable\n", "text/plain; charset=utf-8", path, body)
            return
        self._send(HTTPStatus.OK, payload, self._content_type(target), path, body)

    def _resolve(self, path: str) -> Path | None:
        relative = "index.html" if path in {"", "/"} else path.lstrip("/")
        candidate = (WEB / relative).resolve()
        try:
            candidate.relative_to(WEB.resolve())
        except ValueError:
            return None
        if not candidate.is_file():
            return None
        return candidate

    def _content_type(self, target: Path) -> str:
        suffix = target.suffix.lower()
        if suffix in EXTRA_TYPES:
            return EXTRA_TYPES[suffix]
        guessed, _ = mimetypes.guess_type(target.name)
        return guessed or "application/octet-stream"

    def _canary(self, *, body: bool) -> None:
        """Endpoint used by the browser test: proves whether a request arrived."""
        if self.verbose:
            sys.stderr.write("swc-static: CANARY HIT from %s\n" % (self.headers.get("origin") or "-"))
        self._send(HTTPStatus.OK, b"canary\n", "text/plain; charset=utf-8", "/__canary__", body)

    def _send(self, status: HTTPStatus, payload: bytes, content_type: str, path: str,
              body: bool, extra: dict[str, str] | None = None) -> None:
        policy, cache = policy_for(path)
        if policy and self.allow_embedding and path in {"/", "/index.html"}:
            # Local preview only: the same policy with frame-ancestors relaxed so
            # the page can be shown inside a preview iframe. Nothing else changes,
            # and exactly one policy header is ever sent (browsers intersect them).
            policy = DOCUMENT_CSP.removesuffix("frame-ancestors 'none'") + "frame-ancestors 'self' https:"
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", cache)
        if policy:
            self.send_header("Content-Security-Policy", policy)
        for key, value in COMMON_HEADERS.items():
            self.send_header(key, value)
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if body:
            self.wfile.write(payload)


def serve(host: str, port: int, *, allow_embedding: bool, verbose: bool) -> None:
    def factory(*args, **kwargs):
        return Handler(*args, allow_embedding=allow_embedding, verbose=verbose, **kwargs)

    httpd = ThreadingHTTPServer((host, port), factory)
    httpd.daemon_threads = True
    print(f"serving {WEB} on http://{host}:{port} (allow_embedding={allow_embedding})", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default=os.environ.get("SWC_HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("SWC_PORT", "8000")))
    parser.add_argument(
        "--allow-embedding",
        action="store_true",
        help="relax frame-ancestors for the page so it can be shown in a preview iframe",
    )
    parser.add_argument("--log-requests", action="store_true")
    args = parser.parse_args(argv)
    serve(args.host, args.port, allow_embedding=args.allow_embedding, verbose=args.log_requests)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
