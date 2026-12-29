/* Sandbox network probe, with a negative control.
 *
 *   node tools/pyodide_probe.mjs
 *
 * Runs the same probe twice, each in its own process and its own Pyodide
 * instance:
 *
 *   control  guard imported, lockdown NOT applied  -> requests must get through
 *   locked   lockdown applied                      -> nothing may get through
 *
 * Both point at a canary HTTP server this script starts on 127.0.0.1, so a
 * "blocked" result is a blocked request, not a request that failed because the
 * network was unavailable. Without the control, the locked result would prove
 * nothing.
 */
import { spawn } from 'node:child_process';
import { createServer } from 'node:http';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const pyodideDir = join(root, 'web', 'vendor', 'pyodide');
const OUTPUT = join(root, 'data', 'pyodide_guard_probe.json');

if (process.argv[2] === '--mode') {
  await runMode(process.argv[3], process.argv[4]);
} else {
  await runBoth();
}

async function runMode(mode, target) {
  const require = createRequire(import.meta.url);
  const { loadPyodide } = require(join(pyodideDir, 'pyodide.js'));
  const pyodide = await loadPyodide({ indexURL: `${pyodideDir}/` });
  pyodide.FS.writeFile('/swc_guard.py', readFileSync(join(root, 'web', 'py', 'swc_guard.py'), 'utf8'));
  pyodide.runPython('import sys\nif "/" not in sys.path:\n    sys.path.insert(0, "/")\nimport swc_guard\n');
  const lockReport = mode === 'locked'
    ? JSON.parse(pyodide.runPython('import swc_guard\nswc_guard.lock_down()'))
    : null;
  pyodide.globals.set('SWC_TARGET', target);
  const probe = JSON.parse(pyodide.runPython('swc_guard.probe(SWC_TARGET)'));
  process.stdout.write(JSON.stringify({
    mode,
    python: pyodide.runPython('import sys; sys.version.split()[0]'),
    lockReport,
    probe,
  }));
}

async function runBoth() {
  const hits = { count: 0, paths: [] };
  const server = createServer((request, response) => {
    hits.count += 1;
    hits.paths.push(request.url);
    response.writeHead(200, { 'content-type': 'text/plain' });
    response.end('canary\n');
  });
  await new Promise((done) => server.listen(0, '127.0.0.1', done));
  const port = server.address().port;
  const target = `http://127.0.0.1:${port}/__canary__`;

  const controlHitsBefore = hits.count;
  const control = await spawnMode('control', target);
  const controlHits = hits.count - controlHitsBefore;
  const lockedHitsBefore = hits.count;
  const locked = await spawnMode('locked', target);
  const lockedHits = hits.count - lockedHitsBefore;
  await new Promise((done) => server.close(done));

  const summary = {
    generated_at: new Date().toISOString(),
    target,
    control: {
      python: control.python,
      leaked: control.probe.leaked,
      canary_requests: controlHits,
      note: 'lockdown NOT applied: the probe is expected to reach the canary',
    },
    locked: {
      python: locked.python,
      js_shadowed: locked.lockReport ? locked.lockReport.js : null,
      purged_modules: locked.lockReport ? locked.lockReport.purged_modules : null,
      checks: locked.probe.checks,
      leaked: locked.probe.leaked,
      canary_requests: lockedHits,
      note: 'lockdown applied: no probe may reach the canary',
    },
  };
  mkdirSync(dirname(OUTPUT), { recursive: true });
  writeFileSync(OUTPUT, `${JSON.stringify(summary, null, 2)}\n`);

  const ok = controlHits > 0 && control.probe.leaked.length > 0
    && lockedHits === 0 && locked.probe.leaked.length === 0;
  console.log(JSON.stringify({
    control_canary_hits: controlHits,
    control_leaks: control.probe.leaked.map((item) => item.probe),
    locked_canary_hits: lockedHits,
    locked_leaks: locked.probe.leaked.map((item) => item.probe),
    locked_blocked_probes: locked.probe.checks.filter((item) => item.outcome === 'blocked').length,
    js_shadowed: locked.lockReport ? locked.lockReport.js : null,
    verdict: ok ? 'PASS' : 'FAIL',
    output: OUTPUT,
  }, null, 2));
  process.exitCode = ok ? 0 : 1;
}

function spawnMode(mode, target) {
  return new Promise((done, fail) => {
    const child = spawn(process.execPath, [fileURLToPath(import.meta.url), '--mode', mode, target], {
      cwd: root,
      stdio: ['ignore', 'pipe', 'pipe'],
    });
    let out = '';
    let err = '';
    child.stdout.on('data', (chunk) => { out += chunk; });
    child.stderr.on('data', (chunk) => { err += chunk; });
    child.on('close', (code) => {
      if (code !== 0 || !out.trim()) {
        fail(new Error(`mode ${mode} failed (${code}): ${err.slice(-2000)}`));
        return;
      }
      done(JSON.parse(out));
    });
  });
}
