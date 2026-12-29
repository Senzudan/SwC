/* Drive web/worker.js itself in Node, with the browser globals shimmed.
 *
 *   node tools/pyodide_worker_impact.mjs [example-key]
 *
 * Everything the page relies on is in worker.js: the boot order, the lockdown
 * before any project code runs, the JSON hand-off into Python, the result
 * envelope, and the sandbox report. `tools/pyodide_impact_runner.mjs` proves the
 * analysis matches CPython, but it calls swc_project directly; this script goes
 * through the worker's own `onmessage` handler instead, which is as close to the
 * page as it gets without a browser. The only shims are the three globals a
 * worker has and Node does not: postMessage, importScripts and fetch.
 */
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const pyodideDir = join(root, 'web', 'vendor', 'pyodide');
const require = createRequire(import.meta.url);
const { loadPyodide } = require(join(pyodideDir, 'pyodide.js'));

const key = process.argv[2] || 'cart_pricing';
const bundle = JSON.parse(readFileSync(join(root, 'web', 'examples', 'index.json'), 'utf8'));
const example = bundle.examples.find((item) => item.key === key);
if (!example) {
  console.error(`unknown example ${key}`);
  process.exit(2);
}

const workerSource = readFileSync(join(root, 'web', 'worker.js'), 'utf8');
const files = {
  '/py/swc_engine.py': join(root, 'web', 'py', 'swc_engine.py'),
  '/py/swc_project.py': join(root, 'web', 'py', 'swc_project.py'),
  '/py/swc_guard.py': join(root, 'web', 'py', 'swc_guard.py'),
};

const messages = [];
const self = {
  postMessage(message) {
    messages.push(message);
  },
  onmessage: null,
  onerror: null,
  // The shim stands in for the browser loader: same module, local index URL.
  loadPyodide: (options) => loadPyodide({ ...options, indexURL: `${pyodideDir}/` }),
};

function importScripts(url) {
  if (!String(url).endsWith('pyodide.js')) throw new Error(`unexpected importScripts(${url})`);
  // loadPyodide is already on `self`; loading the script is a no-op here.
}

async function workerFetch(url) {
  const path = files[String(url)];
  if (!path) {
    return { ok: false, status: 404, text: async () => '' };
  }
  const body = readFileSync(path, 'utf8');
  return { ok: true, status: 200, text: async () => body };
}

// Evaluate the worker exactly as a worker scope would: no module syntax, the
// globals it expects in scope, and `self` pointing at the message port.
const load = new Function('self', 'importScripts', 'fetch', workerSource);
load(self, importScripts, workerFetch);
if (typeof self.onmessage !== 'function') {
  console.error('worker.js did not install an onmessage handler');
  process.exit(1);
}

const started = Date.now();
self.onmessage({
  data: {
    type: 'impact',
    id: 7,
    old: example.old,
    new: example.new,
    entry: example.entry,
    inputs: example.inputs.map((item) => item.args),
    budget_ms: 15000,
  },
});

const deadline = Date.now() + 120000;
let result = null;
let failure = null;
while (Date.now() < deadline) {
  const finished = messages.find((message) => message.type === 'result' || message.type === 'error');
  if (finished) {
    if (finished.type === 'result') result = finished.result;
    else failure = finished.message;
    break;
  }
  await new Promise((done) => setTimeout(done, 25));
}

if (failure) {
  process.stdout.write(JSON.stringify({ ok: false, error: failure, messages }));
  process.exit(1);
}
if (!result) {
  process.stdout.write(JSON.stringify({ ok: false, error: 'the worker never answered', messages }));
  process.exit(1);
}

process.stdout.write(JSON.stringify({
  ok: true,
  statuses: messages.filter((message) => message.type === 'status').map((message) => message.status),
  result,
  wall_ms: Date.now() - started,
}));
