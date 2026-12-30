/* Check evidence adapter parity under host CPython and the browser Pyodide runtime.
 *
 * npm run verify:evidence
 *
 * All timestamps, commits and run IDs here are explicit test fixtures, not
 * production provenance. Both runtimes receive identical contexts and inputs.
 */
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const bundlePath = process.argv[2] || join(root, 'web', 'examples', 'index.json');
const bundle = JSON.parse(readFileSync(bundlePath, 'utf8'));
const pyodideDir = join(root, 'web', 'vendor', 'pyodide');

function canonical(value) {
  if (Array.isArray(value)) return value.map(canonical);
  if (value && typeof value === 'object') {
    return Object.fromEntries(Object.keys(value).sort().map((key) => [key, canonical(value[key])]));
  }
  return value;
}

const hostScript = String.raw\`
import json, sys
from pathlib import Path
root = Path.cwd()
sys.path.insert(0, str(root / "web" / "py"))
import swc_project, swc_evidence
bundle = json.loads(sys.stdin.read())
output = {}
for example in bundle["examples"]:
    key = example["key"]
    request = {
        "old": example["old"],
        "new": example["new"],
        "entry": example["entry"],
        "inputs": [row["args"] for row in example["inputs"]],
    }
    context = {
        "provenance": {
            "source_type": "prepared_example",
            "case_id": key,
            "base_commit": "parity-fixture-base",
            "head_commit": "parity-fixture-head",
        },
        "analysis": {
            "tool": "SwC evidence parity fixture",
            "tool_version": "test-fixture",
            "created_at": "2026-12-30T09:00:00Z",
        },
        "execution": {
            "status": "completed",
            "run_id": "parity-fixture-" + key,
            "runtime": "parity-fixture-runtime",
            "runtime_version": "parity-fixture-version",
            "completed_at": "2026-12-30T08:59:30Z",
            "input_digest": "parity-fixture-inputs-" + key,
        },
        "revealed_at": "2026-12-30T09:00:00Z",
    }
    predictions = [{
        "path": example["files"][0],
        "actor": "human",
        "label": "AFFECTED",
        "predicted_at": "2026-12-30T08:58:00Z",
    }]
    report = swc_project.impact(request["old"], request["new"], request["entry"], request["inputs"])
    output[key] = swc_evidence.build_evidence_document(report, context, predictions)
print(json.dumps(output, sort_keys=True, separators=(",", ":")))
\`;

const hostOutput = execFileSync(
  process.env.SWC_PYTHON || 'python3',
  ['-c', hostScript],
  { cwd: root, input: JSON.stringify(bundle), encoding: 'utf8', maxBuffer: 16 * 1024 * 1024 },
);
const host = JSON.parse(hostOutput);
const require = createRequire(import.meta.url);
const { loadPyodide } = require(join(pyodideDir, 'pyodide.js'));
const pyodide = await loadPyodide({ indexURL: \`\${pyodideDir}/\` });

pyodide.FS.writeFile('/swc_project.py', readFileSync(join(root, 'web', 'py', 'swc_project.py'), 'utf8'));
pyodide.FS.writeFile('/swc_evidence.py', readFileSync(join(root, 'web', 'py', 'swc_evidence.py'), 'utf8'));
pyodide.FS.writeFile('/swc_guard.py', readFileSync(join(root, 'web', 'py', 'swc_guard.py'), 'utf8'));
pyodide.runPython('import sys\\nif "/" not in sys.path:\\n    sys.path.insert(0, "/")');
pyodide.runPython('import swc_project, swc_evidence, swc_guard');
const guard = JSON.parse(pyodide.runPython('import swc_guard\\nswc_guard.lock_down()'));
if (guard.audit_hook !== true) throw new Error('Pyodide audit hook did not activate');

const results = {};
for (const example of bundle.examples) {
  const key = example.key;
  const input = {
    request: {
      old: example.old,
      new: example.new,
      entry: example.entry,
      inputs: example.inputs.map((row) => row.args),
    },
    context: {
      provenance: {
        source_type: 'prepared_example',
        case_id: key,
        base_commit: 'parity-fixture-base',
        head_commit: 'parity-fixture-head',
      },
      analysis: {
        tool: 'SwC evidence parity fixture',
        tool_version: 'test-fixture',
        created_at: '2026-12-30T09:00:00Z',
      },
      execution: {
        status: 'completed',
        run_id: \`parity-fixture-\${key}\`,
        runtime: 'parity-fixture-runtime',
        runtime_version: 'parity-fixture-version',
        completed_at: '2026-12-30T08:59:30Z',
        input_digest: \`parity-fixture-inputs-\${key}\`,
      },
      revealed_at: '2026-12-30T09:00:00Z',
    },
    predictions: [{
      path: example.files[0],
      actor: 'human',
      label: 'AFFECTED',
      predicted_at: '2026-12-30T08:58:00Z',
    }],
  };
  pyodide.globals.set('SWC_EVIDENCE_INPUT', JSON.stringify(input));
  const encoded = pyodide.runPython(
    'import json, swc_project, swc_evidence\\n'
    + '_item = json.loads(SWC_EVIDENCE_INPUT)\\n'
    + '_req = _item["request"]\\n'
    + '_report = swc_project.impact(_req["old"], _req["new"], _req["entry"], _req["inputs"])\\n'
    + 'json.dumps(swc_evidence.build_evidence_document(_report, _item["context"], _item["predictions"]), sort_keys=True, separators=(",", ":"))',
  );
  results[key] = JSON.parse(encoded);
}

const failures = [];
for (const example of bundle.examples) {
  const key = example.key;
  if (JSON.stringify(canonical(host[key])) !== JSON.stringify(canonical(results[key]))) {
    failures.push({ key, host: host[key], pyodide: results[key] });
  }
}
if (failures.length) {
  console.error(JSON.stringify({ verdict: 'FAIL', failures }, null, 2));
  process.exit(1);
}
console.log(JSON.stringify({
  verdict: 'PASS',
  projects: bundle.examples.map((example) => example.key),
  records: Object.fromEntries(Object.entries(results).map(([key, value]) => [key, value.records.length])),
  pyodidePython: pyodide.runPython('import sys; sys.version.split()[0]'),
  lockdown: guard.audit_hook,
}, null, 2));
