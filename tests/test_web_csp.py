"""The CSP and headers the static site actually serves.

The worker's network limit is enforced by the browser from the response headers
of the *worker script*, so the served policy is the security control. These tests
run a real server and read real responses: they check the policy exists, that it
is narrow, that the worker gets its own policy rather than inheriting the page's,
and that no response ever sends two conflicting policies (browsers intersect
them, so a second policy silently tightens and a sloppy one silently wins).
"""

import http.client
import json
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def start_server(*extra: str) -> tuple[subprocess.Popen, int]:
    port = free_port()
    process = subprocess.Popen(
        [sys.executable, str(ROOT / "tools" / "serve_web.py"),
         "--host", "127.0.0.1", "--port", str(port), *extra],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    deadline = time.time() + 20
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return process, port
        except OSError:
            if process.poll() is not None:
                raise AssertionError(process.stderr.read())
            time.sleep(0.05)
    raise AssertionError("server did not start")


@pytest.fixture(scope="module")
def server():
    process, port = start_server()
    yield port
    process.terminate()
    process.wait(timeout=10)


@pytest.fixture(scope="module")
def embedding_server():
    process, port = start_server("--allow-embedding")
    yield port
    process.terminate()
    process.wait(timeout=10)


def get(port: int, path: str, method: str = "GET") -> tuple[int, list[tuple[str, str]], bytes]:
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    connection.request(method, path)
    response = connection.getresponse()
    body = response.read()
    headers = response.getheaders()
    connection.close()
    return response.status, headers, body


def header_values(headers, name: str) -> list[str]:
    return [value for key, value in headers if key.lower() == name.lower()]


def policy(headers) -> str:
    values = header_values(headers, "Content-Security-Policy")
    assert len(values) == 1, f"expected exactly one CSP header, got {values}"
    return values[0]


def directives(value: str) -> dict[str, list[str]]:
    result = {}
    for part in value.split(";"):
        part = part.strip()
        if not part:
            continue
        name, _, rest = part.partition(" ")
        result[name.lower()] = rest.split()
    return result


def test_page_policy_blocks_everything_except_its_own_assets(server):
    for path in ("/", "/index.html", "/home.html", "/workspace.html", "/library.html", "/help.html"):
        status, headers, _ = get(server, path)
        assert status == 200
        parsed = directives(policy(headers))
        assert policy(headers) == __import__("tools.serve_web", fromlist=["DOCUMENT_CSP"]).DOCUMENT_CSP
    assert parsed["default-src"] == ["'none'"]
    assert parsed["script-src"] == ["'self'"]
    assert parsed["worker-src"] == ["'self'"]
    assert parsed["connect-src"] == ["'self'"]
    assert parsed["base-uri"] == ["'none'"]
    assert parsed["frame-ancestors"] == ["'none'"]
    assert parsed["object-src"] == ["'none'"]
    for name, sources in parsed.items():
        for source in sources:
            assert source not in {"*", "http:", "https:", "data:", "blob:"}, (name, source)
            assert "unsafe-inline" not in source, (name, source)


def test_worker_gets_its_own_strict_policy(server):
    status, headers, _ = get(server, "/worker.js")
    assert status == 200
    parsed = directives(policy(headers))
    assert parsed["default-src"] == ["'none'"]
    assert parsed["connect-src"] == ["'self'"], "the worker may only load the app's own runtime"
    assert parsed["worker-src"] == ["'none'"], "a sandboxed worker may not spawn workers"
    assert parsed["child-src"] == ["'none'"]
    assert parsed["img-src"] == ["'none'"]
    assert parsed["object-src"] == ["'none'"]
    # WASM compilation needs 'wasm-unsafe-eval'; full 'unsafe-eval' is never granted.
    assert "'wasm-unsafe-eval'" in parsed["script-src"]
    assert "'unsafe-eval'" not in parsed["script-src"]


def test_worker_policy_is_stricter_than_the_page_policy(server):
    page = directives(policy(get(server, "/")[1]))
    worker = directives(policy(get(server, "/worker.js")[1]))
    assert set(worker) >= {"default-src", "connect-src", "worker-src"}
    assert worker["connect-src"] == page["connect-src"] == ["'self'"]
    for directive, sources in worker.items():
        if directive not in page:
            continue
        if sources == ["'none'"]:
            continue  # strictly narrower than anything the page allows
        assert set(sources) <= set(page[directive]) | {"'wasm-unsafe-eval'"}, directive
    assert "img-src" in worker and worker["img-src"] == ["'none'"]


def test_worker_source_is_never_served_without_a_policy(server):
    """A missing policy must fail loudly, not fall back to inheritance."""
    for path in ("/worker.js", "/app.js", "/"):
        _, headers, _ = get(server, path)
        if path == "/worker.js":
            assert header_values(headers, "Content-Security-Policy")
    # Any other script the worker could import must come from 'self' only.
    status, _, body = get(server, "/app.js")
    assert status == 200
    assert b"https://" not in body and b"http://" not in body


def test_cross_origin_isolation_headers_are_present(server):
    _, headers, _ = get(server, "/")
    assert header_values(headers, "X-Content-Type-Options") == ["nosniff"]
    assert header_values(headers, "Cross-Origin-Embedder-Policy") == ["require-corp"]
    assert header_values(headers, "Cross-Origin-Opener-Policy") == ["same-origin"]
    assert header_values(headers, "Referrer-Policy") == ["no-referrer"]
    assert header_values(headers, "Permissions-Policy")


def test_content_types_let_the_browser_run_the_runtime(server):
    cases = {
        "/": "text/html; charset=utf-8",
        "/worker.js": "text/javascript; charset=utf-8",
        "/app.js": "text/javascript; charset=utf-8",
        "/py/swc_engine.py": "text/plain; charset=utf-8",
        "/py/swc_guard.py": "text/plain; charset=utf-8",
    }
    for path, expected in cases.items():
        status, headers, _ = get(server, path)
        assert status == 200, path
        assert header_values(headers, "Content-Type") == [expected], path


@pytest.mark.parametrize("path", [
    "/../src/swc/compare.py",
    "/..%2fsrc%2fswc%2fcompare.py",
    "/py/../../src/swc/runner.py",
    "/vendor/../../../etc/passwd",
])
def test_path_traversal_is_refused(server, path):
    status, _, body = get(server, path)
    assert status == 404
    assert b"def " not in body


def test_canary_endpoint_answers_so_the_browser_test_can_detect_arrivals(server):
    status, headers, body = get(server, "/__canary__")
    assert status == 200
    assert body == b"canary\n"
    assert header_values(headers, "Cache-Control") == ["no-store"]


def test_head_requests_work(server):
    status, headers, body = get(server, "/", method="HEAD")
    assert status == 200
    assert body == b""


def test_embedding_override_changes_only_frame_ancestors(server, embedding_server):
    strict = directives(policy(get(server, "/")[1]))
    relaxed = directives(policy(get(embedding_server, "/")[1]))
    assert strict["frame-ancestors"] == ["'none'"]
    assert strict["frame-ancestors"] != relaxed["frame-ancestors"]
    strict.pop("frame-ancestors")
    relaxed.pop("frame-ancestors")
    assert strict == relaxed
    # The worker keeps the strict policy even when the page relaxes embedding.
    strict_worker = directives(policy(get(server, "/worker.js")[1]))
    relaxed_worker = directives(policy(get(embedding_server, "/worker.js")[1]))
    assert strict_worker == relaxed_worker
    assert relaxed_worker["frame-ancestors"] == ["'none'"]


def test_cloudflare_pages_headers_match_static_server_policy():
    """The deployable Cloudflare Pages rules match the local server's security headers."""
    headers_file = (ROOT / "web" / "_headers").read_text(encoding="utf-8")
    from tools.serve_web import COMMON_HEADERS, DOCUMENT_CSP, LONG_CACHE, NO_STORE, WORKER_CSP

    assert headers_file.count("Content-Security-Policy:") == 7
    assert "Content-Security-Policy: " + DOCUMENT_CSP in headers_file
    assert "Content-Security-Policy: " + WORKER_CSP in headers_file
    assert "frame-ancestors 'none'" in headers_file
    assert "frame-ancestors 'self'" not in headers_file
    assert "Cache-Control: " + NO_STORE in headers_file
    assert "Cache-Control: " + LONG_CACHE in headers_file
    for name, value in COMMON_HEADERS.items():
        assert f"{name}: {value}" in headers_file
    blocks = {}
    current = None
    for line in headers_file.splitlines():
        if line and not line[0].isspace() and line.startswith("/"):
            current = line
            blocks[current] = []
        elif current and line.strip():
            blocks[current].append(line.strip())
    assert "/" in blocks and "/index.html" in blocks and "/workspace.html" in blocks
    assert blocks["/"] == ["Content-Security-Policy: " + DOCUMENT_CSP]
    assert blocks["/index.html"] == ["Content-Security-Policy: " + DOCUMENT_CSP]
    assert blocks["/worker.js"].count("Content-Security-Policy: " + WORKER_CSP) == 1
    for page in ("/home.html", "/workspace.html", "/library.html", "/help.html"):
        assert blocks[page] == ["Content-Security-Policy: " + DOCUMENT_CSP]


def test_pages_build_outputs_headers_and_vendored_pyodide():
    manifest = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
    assert manifest["scripts"]["build:pages"] == "sh tools/build_pages.sh"
    script = (ROOT / "tools" / "build_pages.sh").read_text(encoding="utf-8")
    assert "npm ci" in script
    assert "npm install" not in script
    assert "python3 tools/vendor_pyodide.py" in script
    assert "test -f web/_headers" in script
    assert "web/" in script


def test_vendored_runtime_is_cacheable_and_typed(server):
    wasm = ROOT / "web" / "vendor" / "pyodide" / "pyodide.asm.wasm"
    if not wasm.is_file():
        pytest.skip("vendored Pyodide runtime not present; run npm install && npm run vendor")
    status, headers, _ = get(server, "/vendor/pyodide/pyodide.asm.wasm")
    assert status == 200
    assert header_values(headers, "Content-Type") == ["application/wasm"]
    assert "immutable" in header_values(headers, "Cache-Control")[0]
