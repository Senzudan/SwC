/* See What Changes — sandbox worker.
 *
 * This worker is the only place submitted Python runs. It is created once per
 * comparison and terminated afterwards, so every run starts from a fresh
 * interpreter: no globals, no imports, no caches, no leftovers.
 *
 * The worker script is served with its own Content-Security-Policy
 * (connect-src 'self'), so the browser refuses any cross-origin request from
 * inside it. Once the Python runtime is booted, swc_guard.lock_down() removes
 * the JavaScript network APIs and installs import/audit hooks as well.
 */
'use strict';

const PYODIDE_DIR = '/vendor/pyodide/';
const ASSETS = {
  engine: '/py/swc_engine.py',
  project: '/py/swc_project.py',
  guard: '/py/swc_guard.py',
};

let pyodide = null;
let booting = null;
let used = false;

function send(message) {
  self.postMessage(message);
}

async function loadText(url) {
  const response = await fetch(url, { cache: 'no-store', credentials: 'omit' });
  if (!response.ok) {
    throw new Error(`could not load ${url} (HTTP ${response.status})`);
  }
  return response.text();
}

function boot() {
  if (booting) return booting;
  booting = (async () => {
    const started = Date.now();
    importScripts(`${PYODIDE_DIR}pyodide.js`);
    if (typeof self.loadPyodide !== 'function') {
      throw new Error('Pyodide loader did not register a loadPyodide function');
    }
    const [engineSource, projectSource, guardSource] = await Promise.all(
      [loadText(ASSETS.engine), loadText(ASSETS.project), loadText(ASSETS.guard)],
    );
    pyodide = await self.loadPyodide({ indexURL: PYODIDE_DIR });
    pyodide.FS.writeFile('/swc_engine.py', engineSource);
    pyodide.FS.writeFile('/swc_project.py', projectSource);
    pyodide.FS.writeFile('/swc_guard.py', guardSource);
    pyodide.runPython('import sys\nif "/" not in sys.path:\n    sys.path.insert(0, "/")\n');
    // Import the engine before lockdown: the engine pulls in stdlib modules
    // (platform, random, ...) that the audit hook would otherwise refuse.
    const runtime = JSON.parse(pyodide.runPython(
      'import json, swc_engine, swc_project\njson.dumps(swc_engine.runtime_info())',
    ));
    const guardReport = JSON.parse(pyodide.runPython(
      'import swc_guard\nswc_guard.lock_down()',
    ));
    const probeReport = JSON.parse(pyodide.runPython(
      'import swc_guard\nswc_guard.probe()',
    ));
    return { runtime, guardReport, probeReport, bootMs: Date.now() - started };
  })();
  return booting;
}

async function run(message) {
  if (used) throw new Error('this sandbox worker has already run once');
  used = true;
  send({ type: 'status', id: message.id, status: 'booting' });
  const booted = await boot();
  send({
    type: 'status',
    id: message.id,
    status: 'running',
    runtime: booted.runtime,
    guard: booted.guardReport,
    probe: booted.probeReport,
    bootMs: booted.bootMs,
  });
  const impact = message.type === 'impact';
  const request = impact
    ? {
      old: message.old,
      new: message.new,
      entry: message.entry,
      inputs: message.inputs || [],
      budget_ms: message.budget_ms,
    }
    : {
      old: message.old,
      new: message.new,
      function_name: message.function_name,
      seed: message.seed,
      max_examples: message.max_examples,
      fixed_inputs: message.fixed_inputs || [],
      budget_ms: message.budget_ms,
    };
  pyodide.globals.set('SWC_REQUEST_JSON', JSON.stringify(request));
  const output = pyodide.runPython(
    impact
      ? 'import swc_project\nswc_project.impact_json(SWC_REQUEST_JSON)'
      : 'import swc_engine\nswc_engine.compare_json(SWC_REQUEST_JSON)',
  );
  const result = JSON.parse(output);
  result.sandbox = {
    runtime: booted.runtime,
    guard: {
      js: booted.guardReport.js,
      audit_hook: booted.guardReport.audit_hook,
    },
    network_probe: {
      leaked: booted.probeReport.leaked,
      checked: booted.probeReport.checks.length,
    },
    boot_ms: booted.bootMs,
  };
  send({ type: 'result', id: message.id, result });
}

self.onmessage = (event) => {
  const message = event.data;
  if (!message) return;
  if (message.type === 'warm') {
    // Prepare a spare interpreter in the background. Warming does not consume
    // the worker: a later `run` message reuses the same booted runtime.
    boot()
      .then((booted) => send({ type: 'warm-ready', bootMs: booted.bootMs }))
      .catch((error) => send({ type: 'warm-failed', message: String(error && error.message || error) }));
    return;
  }
  if (message.type !== 'run' && message.type !== 'impact') return;
  run(message).catch((error) => {
    send({
      type: 'error',
      id: message.id,
      message: error && error.message ? String(error.message) : String(error),
    });
  });
};

self.onerror = (event) => {
  send({ type: 'error', message: String(event.message || event) });
};
