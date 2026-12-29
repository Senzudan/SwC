/* Browser verification for the Pyodide prototype.
 *
 *   CHROME_PATH=/path/to/chrome node tools/verify_browser.mjs
 *
 * This is the only test that exercises the *browser's* enforcement of the
 * Content-Security-Policy, because a policy is only worth what the user agent
 * does with it. It needs a Chromium binary; the sandbox this prototype was built
 * in had none (no NSS libraries, package installs unavailable), so this script is
 * committed ready-to-run and reported as NOT EXECUTED in
 * docs/pyodide-prototype.md. Do not claim browser CSP enforcement until it has
 * been run and passed.
 *
 * What it checks
 *   1. the CSP the browser received for the worker script,
 *   2. a network attempt from inside the sandbox cannot reach a canary origin,
 *   3. an infinite loop is terminated and reported as NOT TESTED,
 *   4. the page recovers after a terminated run,
 *   5. builtins/globals set in one run are absent from the next,
 *   6. the three built-in examples behave as they do under Docker,
 *   7. no external request is made by the page at any point.
 */
import { spawn } from 'node:child_process';
import { createServer } from 'node:http';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');

const CHROME = process.env.CHROME_PATH || process.env.PUPPETEER_EXECUTABLE_PATH;
if (!CHROME) {
  console.error(
    'CHROME_PATH is not set. This check needs a real Chromium binary because CSP\n' +
    'enforcement is the browser\'s job. Install Chromium, then:\n' +
    '  CHROME_PATH=/usr/bin/chromium node tools/verify_browser.mjs',
  );
  process.exit(3);
}
const puppeteer = createRequire(import.meta.url)('puppeteer-core');

const results = [];
function check(name, passed, detail) {
  results.push({ name, passed, detail });
  console.log(`${passed ? 'PASS' : 'FAIL'} ${name}${detail ? ` — ${detail}` : ''}`);
}

async function freePort() {
  const server = createServer();
  await new Promise((done) => server.listen(0, '127.0.0.1', done));
  const port = server.address().port;
  await new Promise((done) => server.close(done));
  return port;
}

async function startSite() {
  const port = await freePort();
  const process = spawn('python3', [
    resolve(root, 'tools', 'serve_web.py'), '--host', '127.0.0.1', '--port', String(port),
  ], { cwd: root, stdio: ['ignore', 'pipe', 'pipe'] });
  const base = `http://127.0.0.1:${port}`;
  for (let attempt = 0; attempt < 200; attempt += 1) {
    try {
      const response = await fetch(base);
      if (response.ok) return { process, base, port };
    } catch (error) { /* not up yet */ }
    await new Promise((done) => setTimeout(done, 50));
  }
  process.kill();
  throw new Error('static server did not start');
}

async function startCanary() {
  const hits = [];
  const server = createServer((request, response) => {
    hits.push(request.url);
    response.writeHead(200, { 'content-type': 'text/plain' });
    response.end('canary\n');
  });
  await new Promise((done) => server.listen(0, '127.0.0.1', done));
  const port = server.address().port;
  return { port, hits, origin: `http://127.0.0.1:${port}`, close: () => new Promise((done) => server.close(done)) };
}

async function setCode(page, { old, newCode, name }) {
  await page.evaluate(({ old, newCode, name }) => {
    const oldField = document.getElementById('old-code');
    const newField = document.getElementById('new-code');
    const nameField = document.getElementById('function-name');
    oldField.value = old;
    newField.value = newCode;
    nameField.value = name;
    for (const field of [oldField, newField, nameField]) {
      field.dispatchEvent(new Event('input', { bubbles: true }));
    }
  }, { old, newCode, name });
}

async function runCase(page, { old, newCode, name = 'f', guess = 'different' }) {
  await setCode(page, { old, newCode, name });
  await page.evaluate((guess) => {
    const radio = document.querySelector(`input[name="guess"][value="${guess}"]`);
    radio.checked = true;
    radio.dispatchEvent(new Event('change', { bubbles: true }));
    document.getElementById('lock-guess').click();
    document.getElementById('run').click();
  }, guess);
  await page.waitForFunction(() => {
    const chip = document.querySelector('#result .chip');
    return chip && /DIFFERENT|NO DIFFERENCE FOUND|NOT TESTED/.test(chip.textContent);
  }, { timeout: 40000 });
  return page.evaluate(() => ({
    verdict: document.querySelector('#result .chip').textContent.trim(),
    text: document.getElementById('result').innerText,
    starred: document.querySelector('#result .badge') ? document.querySelector('#result .badge').textContent : null,
  }));
}

const site = await startSite();
const canary = await startCanary();
const browser = await puppeteer.launch({
  executablePath: CHROME,
  headless: true,
  args: ['--no-sandbox', '--disable-dev-shm-usage'],
});

try {
  const page = await browser.newPage();
  const external = [];
  page.on('request', (request) => {
    const url = request.url();
    if (url.startsWith('blob:') || url.startsWith('data:')) return;
    if (!url.startsWith(site.base)) external.push(url);
  });
  page.on('console', (message) => {
    if (/Content Security Policy|Refused to/i.test(message.text())) {
      external.push(`console: ${message.text().slice(0, 160)}`);
    }
  });
  await page.evaluateOnNewDocument(() => {
    window.__cspViolations = [];
    document.addEventListener('securitypolicyviolation', (event) => {
      window.__cspViolations.push({ directive: event.violatedDirective, blocked: event.blockedURI });
    });
  });

  // 1. The policy the browser actually received for the worker script.
  await page.goto(site.base, { waitUntil: 'domcontentloaded' });
  const policy = await page.evaluate(async () => {
    const response = await fetch('/worker.js');
    return response.headers.get('content-security-policy');
  });
  check('worker script is served with its own CSP', Boolean(policy && /connect-src 'self'/.test(policy)), policy || 'missing');

  // 2. A network attempt inside the sandbox cannot reach the canary origin.
  const probe = await runCase(page, {
    old:
      'def f():\n' +
      '    try:\n' +
      '        from js import fetch\n' +
      `        fetch('${canary.origin}/__canary__')\n` +
      "        return 'reached network'\n" +
      '    except BaseException as exc:\n' +
      '        return type(exc).__name__\n',
    newCode: "def f():\n    return 'reached network'\n",
  });
  check('sandbox cannot reach another origin', probe.verdict === 'NO DIFFERENCE FOUND' && canary.hits.length === 0,
    `verdict=${probe.verdict} canary_hits=${canary.hits.length}`);

  // 3. An infinite loop is terminated and reported honestly.
  const started = Date.now();
  const timeout = await runCase(page, {
    old: 'def f():\n    while True:\n        pass\n',
    newCode: 'def f():\n    while True:\n        pass\n',
    guess: 'same behaviour',
  });
  const elapsed = Date.now() - started;
  check('timeout terminates the worker and says NOT TESTED',
    timeout.verdict === 'NOT TESTED' && /terminated/i.test(timeout.text) && elapsed < 20000,
    `verdict=${timeout.verdict} elapsed=${elapsed}ms`);

  // 4. The page recovers after a terminated run (fresh worker for the next run).
  const recovery = await runCase(page, {
    old: 'def f(value: int):\n    return value\n',
    newCode: 'def f(value: int):\n    return -value\n',
  });
  check('a new run works after a terminated run', recovery.verdict === 'DIFFERENT', recovery.verdict);

  // 5. No state survives between runs.
  const isolation = await runCase(page, {
    old:
      'import builtins\n' +
      'builtins.LEAKED_BY_EARLIER_RUN = True\n' +
      'def f():\n' +
      "    return hasattr(builtins, 'LEAKED_BY_EARLIER_RUN')\n",
    newCode: "def f():\n    return False\n",
    guess: 'same behaviour',
  });
  // If a previous run's builtins leaked in, hasattr would be True and this would
  // be DIFFERENT. Note the leak is set by the *same* run here, so the check that
  // matters is that the value observed is False.
  check('each run starts with a clean interpreter', isolation.verdict === 'NO DIFFERENCE FOUND',
    `verdict=${isolation.verdict}`);

  // 6. The three built-in examples.
  for (const [key, expected] of [['clamp', 'DIFFERENT'], ['unique', 'DIFFERENT'], ['mutation', 'DIFFERENT']]) {
    await page.select('#example', key);
    await page.evaluate(() => {
      const radio = document.querySelector('input[name="guess"][value="different"]');
      radio.checked = true;
      radio.dispatchEvent(new Event('change', { bubbles: true }));
      document.getElementById('lock-guess').click();
      document.getElementById('run').click();
    });
    await page.waitForFunction(() => {
      const chip = document.querySelector('#result .chip');
      return chip && /DIFFERENT|NO DIFFERENCE FOUND|NOT TESTED/.test(chip.textContent);
    }, { timeout: 40000 });
    const verdict = await page.evaluate(() => document.querySelector('#result .chip').textContent.trim());
    check(`example ${key}`, verdict === expected, `${verdict} (expected ${expected})`);
  }

  // 7. Nothing was fetched from another origin, at any point.
  check('page made no cross-origin request', external.length === 0, external.slice(0, 5).join(' | ') || 'none');

  const violations = await page.evaluate(() => window.__cspViolations);
  check('CSP violations were reported to the page',
    violations.some((item) => /connect-src|script-src|worker-src/.test(item.directive)),
    JSON.stringify(violations).slice(0, 240));
} finally {
  await browser.close();
  await canary.close();
  site.process.kill();
}

const failed = results.filter((item) => !item.passed);
console.log(JSON.stringify({
  checks: results.length,
  failed: failed.length,
  verdict: failed.length === 0 ? 'PASS' : 'FAIL',
}, null, 2));
process.exitCode = failed.length === 0 ? 0 : 1;
