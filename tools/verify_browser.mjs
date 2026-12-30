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
  const pasteVisible = await page.$eval('#view-compare', (element) => !element.hidden);
  if (!pasteVisible) await page.click('#tab-compare');
  await setCode(page, { old, newCode, name });
  await page.evaluate((guess) => {
    const radio = document.querySelector(`input[name="guess"][value="${guess}"]`);
    radio.checked = true;
    radio.dispatchEvent(new Event('change', { bubbles: true }));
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

  await page.goto(site.base, { waitUntil: 'domcontentloaded' });
  check('public root explains SwC before exposing the workspace',
    await page.$eval('h1', (element) => element.textContent.trim() === 'Understand what a Python code change affects.')
    && await page.$eval('body', (element) => element.innerText.includes('You can start without knowing Python.'))
    && await page.$eval('a[href="/workspace.html"]', (element) => element.textContent.includes('Open')));

  await page.goto(`${site.base}/workspace.html`, { waitUntil: 'domcontentloaded' });
  check('challenge is the first screen',
    await page.$eval('#view-challenge', (element) => !element.hidden)
    && await page.$eval('#tab-challenge', (element) => element.getAttribute('aria-selected') === 'true'));
  check('workspace explains the guided task in plain language',
    await page.$eval('#title', (element) => element.textContent.trim() === 'Compare two versions of Python code')
    && await page.$eval('.dek', (element) => element.textContent.includes('same examples'))
    && await page.$eval('.beginner-note', (element) => element.textContent.includes('do not need to write code')));
  check('the first challenge presents before/after code and two large choices',
    await page.$eval('#challenge-old-code', (element) => element.textContent.length > 0)
    && await page.$eval('#challenge-new-code', (element) => element.textContent.length > 0)
    && await page.$eval('#guess-same', (element) => element.textContent.trim() === 'Same')
    && await page.$eval('#guess-different', (element) => element.textContent.trim() === 'Different'));
  check('challenge progress starts at one of eight',
    await page.$eval('#challenge-progress', (element) => Number(element.max) === 8 && Number(element.value) === 1));
  await page.click('#tab-compare');
  await page.select('#example', 'custom');
  check('choosing Paste your own clears the supplied example',
    await page.$eval('#old-code', (element) => element.value === '')
    && await page.$eval('#new-code', (element) => element.value === ''));
  check('custom-code form tells the beginner what to paste',
    await page.$eval('#paste-code-help', (element) => element.textContent.includes('complete function definition')));
  await page.select('#example', 'clamp');
  await page.click('#tab-challenge');
  await page.focus('#tab-challenge');
  await page.keyboard.press('ArrowRight');
  check('ArrowRight moves focus and selection to Paste your own',
    await page.$eval('#tab-compare', (element) => element.getAttribute('aria-selected') === 'true'
      && element.tabIndex === 0 && document.activeElement === element));
  await page.keyboard.press('ArrowRight');
  check('ArrowRight moves from Paste your own to Whole project',
    await page.$eval('#tab-impact', (element) => element.getAttribute('aria-selected') === 'true'
      && element.tabIndex === 0 && document.activeElement === element));
  await page.keyboard.press('End');
  check('End keeps focus on the final tab',
    await page.$eval('#tab-impact', (element) => element.getAttribute('aria-selected') === 'true'
      && document.activeElement === element));
  await page.keyboard.press('Home');
  check('Home returns to Challenge',
    await page.$eval('#tab-challenge', (element) => element.getAttribute('aria-selected') === 'true'
      && element.tabIndex === 0 && document.activeElement === element));
  await page.click('#guess-different');
  await page.waitForFunction(() => {
    const chip = document.querySelector('#result .chip');
    return chip && chip.textContent.trim() === 'DIFFERENT';
  }, { timeout: 40000 });
  check('one click on Different locks the guess and runs the comparison',
    await page.$eval('#result', (element) => element.textContent.includes('You were right.')
      || element.textContent.includes('Your guess was off.'))
    && await page.$eval('#challenge-action', (element) => !element.hidden));
  await page.reload({ waitUntil: 'domcontentloaded' });
  check('challenge resets to its first card on a fresh page load',
    await page.$eval('#challenge-progress', (element) => Number(element.value) === 1)
    && await page.$eval('#tab-challenge', (element) => element.getAttribute('aria-selected') === 'true'));

  // 1. The policy the browser actually received for the worker script.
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
  const seedState = await runCase(page, {
    old: 'import builtins\ndef f():\n    builtins.LEAKED_BY_EARLIER_RUN = True\n    return True\n',
    newCode: 'import builtins\ndef f():\n    builtins.LEAKED_BY_EARLIER_RUN = True\n    return True\n',
    guess: 'same behaviour',
  });
  const isolation = await runCase(page, {
    old: "import builtins\ndef f():\n    return hasattr(builtins, 'LEAKED_BY_EARLIER_RUN')\n",
    newCode: 'def f():\n    return False\n',
    guess: 'same behaviour',
  });
  check('each run starts with a clean interpreter',
    seedState.verdict === 'NO DIFFERENCE FOUND' && isolation.verdict === 'NO DIFFERENCE FOUND',
    `seed=${seedState.verdict} next=${isolation.verdict}`);

  // 6. The built-in examples.
  for (const [key, expected] of [
    ['clamp', 'DIFFERENT'], ['unique', 'DIFFERENT'], ['mutation', 'DIFFERENT'],
    ['noneFalsy', 'DIFFERENT'], ['dictGet', 'DIFFERENT'], ['division', 'DIFFERENT'],
    ['slice', 'DIFFERENT'], ['sort', 'DIFFERENT'], ['copy', 'DIFFERENT'],
    ['copySame', 'NO DIFFERENCE FOUND'], ['setOrder', 'DIFFERENT'],
    ['widerExcept', 'DIFFERENT'], ['sameExcept', 'NO DIFFERENCE FOUND'],
  ]) {
    await page.select('#example', key);
    await page.evaluate(() => {
      const radio = document.querySelector('input[name="guess"][value="different"]');
      radio.checked = true;
      radio.dispatchEvent(new Event('change', { bubbles: true }));
      document.getElementById('run').click();
    });
    await page.waitForFunction(() => {
      const chip = document.querySelector('#result .chip');
      return chip && /DIFFERENT|NO DIFFERENCE FOUND|NOT TESTED/.test(chip.textContent);
    }, { timeout: 40000 });
    const verdict = await page.evaluate(() => document.querySelector('#result .chip').textContent.trim());
    check(`example ${key}`, verdict === expected, `${verdict} (expected ${expected})`);
    const flags = await page.$eval('#result .observed-flags', (element) => element.textContent);
    const expectedFlag = {
      dictGet: 'Exception removed', noneFalsy: 'Output changed', sort: 'Mutation changed',
    }[key];
    if (expectedFlag) check(`observed flag ${key} names the witness`, flags.includes(expectedFlag) && flags.includes('f('), flags);
    if (key === 'sameExcept') check('same result says nothing found in N inputs', /nothing found in \d+ inputs/.test(flags), flags);
  }

  // 7. Editing after a result clears the stale evidence.
  await page.evaluate(() => {
    const field = document.getElementById('new-code');
    field.value += '# edited after result\\n';
    field.dispatchEvent(new Event('input', { bubbles: true }));
  });
  check('editing after a result clears that result', await page.$eval('#result', (element) => element.hidden));

  // 8. Syntax errors remain NOT TESTED rather than becoming a behavior verdict.
  const syntax = await runCase(page, {
    old: 'def f(:\\n    return 1\\n', newCode: 'def f():\\n    return 1\\n',
  });
  check('syntax error is reported as NOT TESTED', syntax.verdict === 'NOT TESTED' && /syntax/i.test(syntax.text));

  // A case-library link opens the requested project, not the default first project.
  await page.goto(`${site.base}/workspace.html?project=input_validation#view-impact`, { waitUntil: 'domcontentloaded' });
  await page.waitForFunction(() => document.querySelectorAll('#impact-example option').length > 0, { timeout: 10000 });
  check('case-library deep link opens Whole project on Input validation',
    await page.$eval('#view-impact', (element) => !element.hidden)
    && await page.$eval('#impact-example', (element) => element.value === 'input_validation'));

  // 9. Whole project details remain readable at mobile widths.
  // Set mobile emulation before the first project run; Chromium can reload
  // when the isMobile flag changes.
  await page.setViewport({ width: 375, height: 812, isMobile: true, hasTouch: true });
  await page.reload({ waitUntil: 'domcontentloaded' });
  await page.click('#tab-impact');
  await page.waitForFunction(() => document.querySelectorAll('#impact-example option').length > 0, { timeout: 10000 });
  check('Whole project tab opens with prepared examples', await page.$eval('#view-impact', (element) => !element.hidden));
  check('static and observed label guides appear before prediction controls',
    await page.$eval('.project-vocabulary', (element) => {
      const controls = document.getElementById('impact-files');
      return element.getBoundingClientRect().bottom < controls.getBoundingClientRect().top
        && element.textContent.includes('A connection is not proof of a behaviour change');
    }));
  check('Whole project run button is available', await page.$eval('#impact-run', (element) => element.disabled === false));
  await page.click('#impact-run');
  await page.waitForFunction(() => {
    const result = document.querySelector('#impact-result');
    return result && !result.hidden && result.textContent.trim().length > 0;
  }, { timeout: 40000 });
  check('Whole project tab runs and renders its result',
    await page.$eval('#impact-result', (element) => !element.hidden && element.textContent.trim().length > 0));
  const impactDetails = await page.$('#impact-result details.result-details > summary');
  check('Whole project result exposes expandable file details', Boolean(impactDetails));
  if (impactDetails) await impactDetails.click();
  await page.waitForFunction(() => document.querySelectorAll('#impact-result .file-summary-table tbody tr').length > 0,
    { timeout: 5000 });
  const impactPhone = await page.evaluate(() => {
    const row = document.querySelector('#impact-result .file-summary-table tbody tr');
    return {
      width: document.documentElement.clientWidth,
      scroll: document.documentElement.scrollWidth,
      rows: document.querySelectorAll('#impact-result .file-summary-table tbody tr').length,
      labeledCells: Array.from(document.querySelectorAll('#impact-result .file-summary-table td'))
        .every((cell) => Boolean(cell.dataset.label)),
      display: row ? getComputedStyle(row).display : 'missing',
    };
  });
  check('Whole project details remain readable at 375px',
    impactPhone.scroll <= impactPhone.width && impactPhone.rows > 0
      && impactPhone.labeledCells && impactPhone.display === 'block',
    JSON.stringify(impactPhone));
  await page.setViewport({ width: 320, height: 740, isMobile: true, hasTouch: true });
  const narrowImpactPhone = await page.evaluate(() => {
    const summary = document.querySelector('#impact-result .file-summary-table');
    return {
      width: document.documentElement.clientWidth,
      scroll: document.documentElement.scrollWidth,
      summaryWidth: summary ? summary.getBoundingClientRect().width : 0,
    };
  });
  check('Whole project details do not overflow at 320px',
    narrowImpactPhone.scroll <= narrowImpactPhone.width
      && narrowImpactPhone.summaryWidth > 0
      && narrowImpactPhone.summaryWidth <= narrowImpactPhone.width,
    JSON.stringify(narrowImpactPhone));

  await page.setViewport({ width: 1280, height: 900, isMobile: false, hasTouch: false });
  await page.reload({ waitUntil: 'domcontentloaded' });

  // 10. Light and dark system themes apply readable page surfaces.
  await page.emulateMediaFeatures([{ name: 'prefers-color-scheme', value: 'light' }]);
  const lightBackground = await page.$eval('body', (element) => getComputedStyle(element).backgroundColor);
  await page.emulateMediaFeatures([{ name: 'prefers-color-scheme', value: 'dark' }]);
  const darkBackground = await page.$eval('body', (element) => getComputedStyle(element).backgroundColor);
  check('light and dark themes have distinct backgrounds', lightBackground !== darkBackground,
    `light=${lightBackground} dark=${darkBackground}`);

  // 11. Check the primary challenge layout at narrow phone widths.
  await page.click('#tab-challenge');
  await page.setViewport({ width: 375, height: 812, isMobile: true, hasTouch: true });
  const phone = await page.evaluate(() => ({
    width: document.documentElement.clientWidth,
    scroll: document.documentElement.scrollWidth,
    columns: getComputedStyle(document.querySelector('.code-grid')).gridTemplateColumns,
  }));
  check('narrow phone layout has no horizontal overflow', phone.scroll <= phone.width && !phone.columns.includes(' '), JSON.stringify(phone));
  await page.setViewport({ width: 320, height: 740, isMobile: true, hasTouch: true });
  const narrowPhone = await page.evaluate(() => ({
    width: document.documentElement.clientWidth,
    scroll: document.documentElement.scrollWidth,
  }));
  check('320px phone layout has no horizontal overflow',
    narrowPhone.scroll <= narrowPhone.width, JSON.stringify(narrowPhone));

  // 12. Nothing was fetched from another origin, at any point.
  check('page made no cross-origin request', external.length === 0, external.slice(0, 5).join(' | ') || 'none');

  const violations = await page.evaluate(() => window.__cspViolations);
  check('page reports no unexpected CSP violations', violations.length === 0,
    JSON.stringify(violations).slice(0, 240) || 'none');

  // The challenge is the primary view. Resume it and answer all eight cards one at a time.
  await page.emulateMediaFeatures([{ name: 'prefers-color-scheme', value: 'light' }]);
  await page.setViewport({ width: 1280, height: 900 });
  await page.click('#tab-challenge');
  const challengeVerdicts = {
    noneFalsy: 'DIFFERENT', dictGet: 'DIFFERENT', division: 'DIFFERENT', slice: 'DIFFERENT',
    sort: 'DIFFERENT', setOrder: 'DIFFERENT', copySame: 'NO DIFFERENCE FOUND', sameExcept: 'NO DIFFERENCE FOUND',
  };
  let challengeScored = 0;
  for (let index = 0; index < 8; index += 1) {
    const key = await page.$eval('#example', (element) => element.value);
    const verdictExpected = challengeVerdicts[key];
    const guess = verdictExpected === 'DIFFERENT' ? 'different' : 'same behaviour';
    await page.click(guess === 'different' ? '#guess-different' : '#guess-same');
    await page.waitForFunction(() => {
      const result = document.querySelector('#result');
      return result && !result.hidden && result.querySelector('.plain-explanation');
    }, { timeout: 40000 });
    const actual = await page.$eval('#result .chip', (element) => element.textContent.trim());
    const explain = await page.$eval('#result .plain-explanation', (element) => element.textContent.trim().split(/(?<=[.!?])\s+/).length);
    check(`challenge example ${key}`, actual === verdictExpected, `${actual} (expected ${verdictExpected})`);
    check(`challenge explanation ${key} has two sentences`, explain === 2, `${explain} sentences`);
    if (actual === verdictExpected) challengeScored += 1;
    await page.click('#challenge-action');
  }
  check('challenge score appears after all eight answers',
    (await page.$eval('#challenge-score', (element) => element.textContent)).includes(`${challengeScored} / ${challengeScored} correct`));
  await page.evaluate(() => { Object.defineProperty(navigator, 'clipboard', { value: { writeText: async (text) => { window.__copiedChallenge = text; } }, configurable: true }); });
  await page.click('#copy-challenge-result');
  check('copy my result contains the final score', await page.evaluate(() => window.__copiedChallenge.includes('Challenge score:')));
  check('challenge includes two observed same-result cases',
    challengeScored === 8 && Object.values(challengeVerdicts).filter((verdict) => verdict === 'NO DIFFERENCE FOUND').length >= 2,
    `${challengeScored}/8 scored`);

  const flagCases = [
    ['new exception', 'def f(x: int):\n    return x + 1\n', 'def f(x: int):\n    return 1 / 0\n', 'New exception'],
    ['exception removed', 'def f(x: int):\n    return 1 / 0\n', 'def f(x: int):\n    return x\n', 'Exception removed'],
    ['return type changed', 'def f(x: int):\n    return x\n', 'def f(x: int):\n    return float(x)\n', 'Return type changed'],
    ['mutation changed', 'def f(items: list[int]):\n    items.sort()\n    return items\n', 'def f(items: list[int]):\n    return sorted(items)\n', 'Mutation changed'],
    ['output changed', 'def f(x: int):\n    return x\n', 'def f(x: int):\n    return x + 1\n', 'Output changed'],
  ];
  for (const [name, old, newCode, expectedFlag] of flagCases) {
    const outcome = await runCase(page, { old, newCode });
    const flags = await page.$eval('#result .observed-flags', (element) => element.textContent);
    check(`flag case ${name}`, outcome.verdict === 'DIFFERENT' && flags.includes(expectedFlag) && flags.includes('f('), flags);
  }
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
