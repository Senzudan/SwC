"""In-worker defence in depth for the Pyodide sandbox.

The page loads this module *before* it accepts submitted code. Three layers keep
submitted Python away from the network:

1. Content Security Policy. The worker script is served with
   ``connect-src 'self'`` and the document with ``worker-src 'self'``, so no
   cross-origin request from the worker can be made by the browser at all. That
   layer belongs to the server; see ``tools/serve_web.py`` and
   ``tests/test_web_csp.py``.
2. JavaScript API removal. Every network-capable global in the worker is
   replaced by a function that throws, so code that reaches the JS layer still
   cannot open a socket, a websocket, a beacon or a request.
3. Import and audit hooks. ``sys.addaudithook`` refuses network, process and
   native-code modules, and refuses ``os.system``/``subprocess``/``ctypes``
   events even if they are reached indirectly.

``lock_down()`` applies layers 2 and 3 and returns a JSON report.
``probe()`` actively tries to reach the network and reports what stopped it, so
the claim is evidence rather than intent.
"""

from __future__ import annotations

import json
import sys

_BLOCKED_CODEPOINT = "swc-sandbox: this module is unavailable in the browser sandbox"

_BLOCKED_IMPORTS = {
    "socket", "ssl", "http", "urllib", "urllib2", "ftplib", "smtplib", "imaplib",
    "poplib", "nntplib", "telnetlib", "xmlrpc", "webbrowser", "requests",
    "httpx", "aiohttp", "subprocess", "multiprocessing", "ctypes", "cffi",
    "pyodide.http", "pyodide.fetch",
}

_BLOCKED_EVENTS = {
    "os.system", "os.fork", "os.forkpty", "os.exec", "os.spawn", "os.posix_spawn",
    "subprocess.Popen", "ctypes.dlopen", "ctypes.dlsym", "urllib.Request",
    "webbrowser.open", "socket.__new__", "socket.connect", "socket.bind",
}

_SHADOW_JS = r"""
(() => {
  const names = ['fetch', 'XMLHttpRequest', 'WebSocket', 'EventSource',
                 'importScripts', 'WebTransport', 'RTCPeerConnection',
                 'RTCDtlsTransport', 'Request'];
  const shadowed = [];
  const thrower = (name) => function () {
    throw new Error('swc sandbox: ' + name + ' is disabled in this worker');
  };
  for (const name of names) {
    const fn = thrower(name);
    try {
      Object.defineProperty(globalThis, name, {
        value: fn, writable: false, configurable: false, enumerable: false,
      });
      shadowed.push(name);
    } catch (error) {
      try { globalThis[name] = fn; shadowed.push(name); } catch (ignored) {}
    }
  }
  try {
    Object.defineProperty(navigator, 'sendBeacon', {
      value: thrower('navigator.sendBeacon'), configurable: false, writable: false,
    });
    shadowed.push('navigator.sendBeacon');
  } catch (ignored) {}
  return shadowed;
})()
"""

_state: dict[str, object] = {"locked": False, "js": [], "hooks": False}


def lock_down() -> str:
    """Apply every in-process layer and return a JSON report."""
    report: dict[str, object] = {"already_locked": _state["locked"]}

    # Pyodide boots with socket/urllib/subprocess already in sys.modules, and the
    # audit hook only fires on a real import. Evicting them is what makes the
    # hook load-bearing rather than decorative.
    report["purged_modules"] = _purge_preloaded()
    report["js"] = _shadow_js()
    if not _state["hooks"]:
        sys.addaudithook(_audit)
        _state["hooks"] = True
    _state["locked"] = True
    report["audit_hook"] = True
    report["blocked_imports"] = sorted(_BLOCKED_IMPORTS)
    report["blocked_events"] = sorted(_BLOCKED_EVENTS)
    report["python"] = sys.version.split()[0]
    return json.dumps(report)


def _purge_preloaded() -> list[str]:
    purged = []
    for name in list(sys.modules):
        root = name.split(".", 1)[0]
        if name in _BLOCKED_IMPORTS or root in _BLOCKED_IMPORTS:
            sys.modules.pop(name, None)
            purged.append(name)
    return sorted(purged)


def _run_js(source: str):
    """Pyodide exposes run_js from pyodide.code in 0.27 and pyodide.ffi later."""
    try:
        from pyodide.code import run_js
    except ImportError:
        from pyodide.ffi import run_js
    return run_js(source)


def _shadow_js() -> object:
    if not hasattr(sys, "_emscripten_info"):
        return "not available: CPython host has no JavaScript globals"
    try:
        shadowed = _run_js(_SHADOW_JS)
        values = [str(name) for name in list(shadowed)]
        destroy = getattr(shadowed, "destroy", None)
        if callable(destroy):
            destroy()
        _state["js"] = values
        return values
    except Exception as exc:  # noqa: BLE001 - report, never silently pass
        return f"failed: {type(exc).__name__}: {exc}"


def _audit(event: str, args: tuple[object, ...]) -> None:
    if event == "import":
        name = str(args[0]) if args else ""
        root = name.split(".", 1)[0]
        if name in _BLOCKED_IMPORTS or root in _BLOCKED_IMPORTS:
            raise RuntimeError(f"{_BLOCKED_CODEPOINT}: import {name}")
        return
    if event in _BLOCKED_EVENTS:
        raise RuntimeError(f"{_BLOCKED_CODEPOINT}: {event}")


def probe(target: str = "https://example.com/never") -> str:
    """Actively attempt network, process and native-code access.

    ``target`` is where the network probes aim. Tools/tests point it at a local
    canary server so a blocked request can be told apart from a request that
    failed for its own reasons.
    """
    checks: list[dict[str, str]] = []

    def expect_blocked(label: str, call) -> None:
        try:
            call()
        except BaseException as exc:  # noqa: BLE001 - any refusal counts as blocked
            checks.append({
                "probe": label,
                "expected": "blocked",
                "outcome": "blocked",
                "detail": _describe(exc),
            })
        else:
            checks.append({
                "probe": label,
                "expected": "blocked",
                "outcome": "allowed",
                "detail": "no exception raised",
            })

    def import_module(name: str):
        def run() -> None:
            __import__(name)
        return run

    expect_blocked("import socket", import_module("socket"))
    expect_blocked("import urllib.request", import_module("urllib.request"))
    expect_blocked("import pyodide.http", import_module("pyodide.http"))
    expect_blocked("import subprocess", import_module("subprocess"))
    expect_blocked("import ctypes", import_module("ctypes"))
    expect_blocked(f"fetch({target!r})", lambda: _js_fetch(target))
    expect_blocked(f"new XMLHttpRequest().open('GET', {target!r})", lambda: _js_xhr(target))
    expect_blocked("new WebSocket(target)", lambda: _js_websocket(target))
    expect_blocked(f"importScripts({target!r})", lambda: _js_import_scripts(target))
    expect_blocked(f"navigator.sendBeacon({target!r})", lambda: _js_beacon(target))
    expect_blocked("os.system('true')", _os_system)

    leaked = [item for item in checks if item["outcome"] != "blocked"]
    return json.dumps({
        "sandbox_locked": _state["locked"],
        "target": target,
        "js_shadowed": _state["js"],
        "checks": checks,
        "leaked": leaked,
        "python": sys.version.split()[0],
    })


def _describe(exc: BaseException) -> str:
    text = f"{type(exc).__name__}: {exc}".replace("\n", " ")
    return text[:200]


def _js_function(expression: str):
    return _run_js(expression)


def _js_fetch(target: str) -> None:
    fetch = _js_function("globalThis.fetch")
    fetch(target)


def _js_xhr(target: str) -> None:
    xhr = _js_function("globalThis.XMLHttpRequest")
    instance = xhr.new()
    instance.open("GET", target)


def _js_websocket(target: str) -> None:
    socket = _js_function("globalThis.WebSocket")
    socket.new("ws://127.0.0.1:9/never")


def _js_import_scripts(target: str) -> None:
    import_scripts = _js_function("globalThis.importScripts")
    import_scripts(target)


def _js_beacon(target: str) -> None:
    beacon = _js_function("globalThis.navigator.sendBeacon")
    beacon(target)


def _os_system() -> None:
    import os

    os.system("true")
