/* Run one corpus case inside a fresh Pyodide instance and print JSON.
 *
 *   node tools/pyodide_case_runner.mjs case.json
 *
 * One process per case on purpose: that is how the page behaves (one worker per
 * comparison), so the corpus run exercises the same "fresh interpreter per run"
 * property the product claims.
 */
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const pyodideDir = join(root, 'web', 'vendor', 'pyodide');

const payloadPath = process.argv[2];
if (!payloadPath) {
  console.error('usage: node tools/pyodide_case_runner.mjs case.json');
  process.exit(2);
}
const payload = readFileSync(payloadPath, 'utf8');

// Same entry point the worker imports (web/worker.js uses importScripts on
// pyodide.js), so the corpus run and the page share one runtime loader.
const require = createRequire(import.meta.url);
const { loadPyodide } = require(join(pyodideDir, 'pyodide.js'));

const pyodide = await loadPyodide({ indexURL: `${pyodideDir}/` });
const engine = readFileSync(join(root, 'web', 'py', 'swc_engine.py'), 'utf8');
const guard = readFileSync(join(root, 'web', 'py', 'swc_guard.py'), 'utf8');
const harness = readFileSync(join(here, 'pyodide_case_runner.py'), 'utf8');

pyodide.FS.writeFile('/swc_engine.py', engine);
pyodide.FS.writeFile('/swc_guard.py', guard);
pyodide.FS.writeFile('/swc_case_runner.py', harness);
pyodide.runPython('import sys\nif "/" not in sys.path:\n    sys.path.insert(0, "/")\n');

// Import first: the engine's own stdlib imports predate the audit hook, exactly
// as they do in web/worker.js.
pyodide.runPython('import swc_case_runner');
const guardReport = JSON.parse(pyodide.runPython('import swc_guard\nswc_guard.lock_down()'));
const probe = JSON.parse(pyodide.runPython('import swc_guard\nswc_guard.probe()'));

pyodide.globals.set('SWC_CASE_JSON', payload);
pyodide.globals.set('SWC_LOCKDOWN_JSON', JSON.stringify({
  lockdown: { js: guardReport.js, leaked: probe.leaked, probes: probe.checks.length },
}));
let output;
try {
  // The final document is serialised by Python, not by JSON.stringify: JavaScript
  // numbers cannot carry 10**30 or tell 1.0 from 1, and this run is an exact-diff.
  output = pyodide.runPython('swc_case_runner.run_case(SWC_CASE_JSON, SWC_LOCKDOWN_JSON)');
} catch (error) {
  // A case that breaks the harness is a finding, not a reason to abandon the run.
  output = JSON.stringify({
    harness_error: `${(error && error.type) || 'Error'}: ${(error && error.message) || error}`,
    runtime: { python: pyodide.runPython('import sys; sys.version.split()[0]') },
    rows: [],
    verdict: { verdict: 'NOT TESTED' },
  });
}
process.stdout.write(output);
