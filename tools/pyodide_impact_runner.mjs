/* Run the Impact analysis for every prepared project inside Pyodide, print JSON.
 *
 *   node tools/pyodide_impact_runner.mjs [web/examples/index.json]
 *
 * The point is parity: the static analysis and the per-file runtime traces must
 * come out the same in the browser runtime as they do on host CPython, or the
 * page would be showing something the tests never saw. One process, one lockdown,
 * three projects — the lockdown is applied before the projects are executed, so
 * this also shows that `ast`, `sys.settrace` and `exec` still work with the audit
 * hook installed.
 */
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const pyodideDir = join(root, 'web', 'vendor', 'pyodide');
const bundlePath = process.argv[2] || join(root, 'web', 'examples', 'index.json');
const bundle = JSON.parse(readFileSync(bundlePath, 'utf8'));

const require = createRequire(import.meta.url);
const { loadPyodide } = require(join(pyodideDir, 'pyodide.js'));

const pyodide = await loadPyodide({ indexURL: `${pyodideDir}/` });
pyodide.FS.writeFile('/swc_engine.py', readFileSync(join(root, 'web', 'py', 'swc_engine.py'), 'utf8'));
pyodide.FS.writeFile('/swc_project.py', readFileSync(join(root, 'web', 'py', 'swc_project.py'), 'utf8'));
pyodide.FS.writeFile('/swc_guard.py', readFileSync(join(root, 'web', 'py', 'swc_guard.py'), 'utf8'));
pyodide.runPython('import sys\nif "/" not in sys.path:\n    sys.path.insert(0, "/")\n');

// Import before lockdown, as web/worker.js does, then lock down for real.
pyodide.runPython('import swc_project');
const guardReport = JSON.parse(pyodide.runPython('import swc_guard\nswc_guard.lock_down()'));

const results = {};
for (const example of bundle.examples) {
  const request = {
    old: example.old,
    new: example.new,
    entry: example.entry,
    inputs: example.inputs.map((item) => item.args),
    budget_ms: 15000,
  };
  pyodide.globals.set('SWC_REQUEST_JSON', JSON.stringify(request));
  results[example.key] = JSON.parse(
    pyodide.runPython('import swc_project\nswc_project.impact_json(SWC_REQUEST_JSON)'),
  );
}

process.stdout.write(JSON.stringify({
  runtime: { python: pyodide.runPython('import sys; sys.version.split()[0]') },
  lockdown: { blocked_imports: guardReport.blocked_imports.length, audit_hook: guardReport.audit_hook },
  locked: guardReport.audit_hook === true,
  results,
}));
