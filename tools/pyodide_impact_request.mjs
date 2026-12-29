/* Run prepared impact runs inside Pyodide and print the result documents.
 *
 *   node tools/pyodide_impact_request.mjs request.json
 *
 * request.json: {"old": {file: source}, "new": {file: source},
 *                "runs": [{"entry": "module.function", "inputs": [[...], ...]}, ...]}
 *
 * One interpreter, one lockdown, every run. This is the same module the page's
 * worker imports (`web/py/swc_project.py`), so `tools/swc_diff.py --sandbox
 * pyodide` executes both revisions exactly where the demo does.
 */
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const pyodideDir = join(root, 'web', 'vendor', 'pyodide');
const requestPath = process.argv[2];
if (!requestPath) {
  console.error('usage: node tools/pyodide_impact_request.mjs request.json');
  process.exit(2);
}
const request = JSON.parse(readFileSync(requestPath, 'utf8'));

const require = createRequire(import.meta.url);
const { loadPyodide } = require(join(pyodideDir, 'pyodide.js'));

const pyodide = await loadPyodide({ indexURL: `${pyodideDir}/` });
pyodide.FS.writeFile('/swc_project.py', readFileSync(join(root, 'web', 'py', 'swc_project.py'), 'utf8'));
pyodide.FS.writeFile('/swc_guard.py', readFileSync(join(root, 'web', 'py', 'swc_guard.py'), 'utf8'));
pyodide.runPython('import sys\nif "/" not in sys.path:\n    sys.path.insert(0, "/")\n');

// Import before lockdown: the engine's own stdlib imports predate the audit hook.
pyodide.runPython('import swc_project');
const guard = JSON.parse(pyodide.runPython('import swc_guard\nswc_guard.lock_down()'));

pyodide.globals.set('SWC_PROJECT_JSON', JSON.stringify(request.old));
pyodide.globals.set('SWC_PROJECT_NEW_JSON', JSON.stringify(request.new));

const documents = [];
for (const run of request.runs) {
  pyodide.globals.set('SWC_ENTRY', run.entry);
  pyodide.globals.set('SWC_INPUTS_JSON', JSON.stringify(run.inputs));
  try {
    // Serialise in Python: a returned dict arrives as a JS Map, and JSON.parse of
    // that is not the document the CLI expects.
    const text = pyodide.runPython(
      'import json, swc_project\n'
      + 'json.dumps(swc_project.observe(json.loads(SWC_PROJECT_JSON),'
      + ' json.loads(SWC_PROJECT_NEW_JSON), SWC_ENTRY, json.loads(SWC_INPUTS_JSON)))',
    );
    documents.push(JSON.parse(text));
  } catch (error) {
    // A run that breaks the harness is a finding, not a reason to abandon the report.
    documents.push({
      entry: run.entry,
      error: `${(error && error.type) || 'Error'}: ${(error && error.message) || error}`,
    });
  }
}

process.stdout.write(JSON.stringify({
  runtime: {
    python: pyodide.runPython('import sys; sys.version.split()[0]'),
    audit_hook: guard.audit_hook === true,
  },
  documents,
}));
