/* Impact-view smoke test in a DOM, with the sandbox worker stubbed.
 *
 *   node tools/impact_smoke.mjs
 *
 * This does not test Python or a browser. It tests web/impact.js as a state
 * machine: the tab switch, the bundle fetch, the file-guess gate, clearing on a
 * changed selection, rendering a real result document, and the terminate-on-
 * timeout path. The stub worker replies with the *actual* engine output for the
 * cart project, computed by Python here, so the DOM is exercised on a document
 * the engine really produces rather than on a hand-written one.
 */
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const { JSDOM } = createRequire(import.meta.url)('jsdom');
const python = process.env.SWC_PYTHON || 'python3';

const html = readFileSync(resolve(root, 'web', 'workspace.html'), 'utf8');
const appSource = readFileSync(resolve(root, 'web', 'app.js'), 'utf8');
const impactSource = readFileSync(resolve(root, 'web', 'impact.js'), 'utf8');
const bundlePath = resolve(root, 'web', 'examples', 'index.json');
const bundleText = readFileSync(bundlePath, 'utf8');

/* The real result document for the cart project, produced by the same engine the
 * worker imports. One Python call keeps the fixture from drifting. */
const pythonScript = `
import json, sys
sys.path.insert(0, ${JSON.stringify(resolve(root, 'web', 'py'))})
import swc_project
bundle = json.load(open(${JSON.stringify(bundlePath)}, encoding="utf-8"))
example = {item["key"]: item for item in bundle["examples"]}["cart_pricing"]
request = {
    "old": example["old"],
    "new": example["new"],
    "entry": example["entry"],
    "inputs": [item["args"] for item in example["inputs"]],
}
sys.stdout.write(swc_project.impact_json(json.dumps(request)))
`;
const realResult = JSON.parse(execFileSync(python, ['-c', pythonScript], {
  encoding: 'utf8',
  cwd: root,
  maxBuffer: 8 * 1024 * 1024,
}));

const results = [];
function check(name, passed, detail) {
  results.push({ name, passed, detail });
  console.log(`${passed ? 'PASS' : 'FAIL'} ${name}${detail ? ` — ${detail}` : ''}`);
}

function makeWorkerFactory(behaviour) {
  const created = [];
  class StubWorker {
    constructor(url) {
      this.url = url;
      this.messages = [];
      this.listeners = { message: [], error: [] };
      this.terminated = false;
      created.push(this);
    }

    addEventListener(type, listener) {
      this.listeners[type].push(listener);
    }

    removeEventListener(type, listener) {
      this.listeners[type] = this.listeners[type].filter((item) => item !== listener);
    }

    postMessage(payload) {
      this.messages.push(payload);
      behaviour(payload, (data) => {
        if (this.terminated) return;
        setTimeout(() => {
          for (const listener of this.listeners.message) listener({ data });
        }, 0);
      });
    }

    terminate() {
      this.terminated = true;
    }
  }
  return { created, factory: StubWorker };
}

const fetched = [];
function startPage(factory) {
  const dom = new JSDOM(html, { runScripts: 'outside-only', pretendToBeVisual: true });
  const { window } = dom;
  window.Worker = factory;
  window.fetch = (url) => {
    fetched.push(String(url));
    return Promise.resolve({
      ok: true,
      status: 200,
      json: async () => JSON.parse(bundleText),
      text: async () => bundleText,
    });
  };
  window.eval(appSource);
  window.eval(impactSource);
  return dom;
}

const delay = (ms) => new Promise((done) => setTimeout(done, ms));

async function waitFor(predicate, label, timeout = 3000) {
  const deadline = Date.now() + timeout;
  while (Date.now() < deadline) {
    const value = predicate();
    if (value) return value;
    await delay(10);
  }
  throw new Error(`timed out waiting for ${label}`);
}

const boxes = (window) => Array.from(
  window.document.querySelectorAll('#impact-files input[type="checkbox"]'),
);
const resultText = (window) => window.document.getElementById('impact-result').textContent;
const chipText = (window) => {
  const chip = window.document.querySelector('#impact-result .chip');
  return chip ? chip.textContent.trim() : null;
};

function lockImpact(window, names) {
  for (const box of boxes(window)) box.checked = names.includes(box.value);
}

/* 1. Tab switching and the bundle ---------------------------------------- */
{
  const { factory } = makeWorkerFactory(() => {});
  const dom = startPage(factory);
  const { window } = dom;
  const doc = window.document;

  check('the challenge is the default view',
    doc.getElementById('view-challenge').hidden === false
    && doc.getElementById('view-compare').hidden === true
    && doc.getElementById('view-impact').hidden === true);
  check('the project tab starts unselected',
    doc.getElementById('tab-impact').getAttribute('aria-selected') === 'false');

  doc.getElementById('tab-impact').click();
  check('the project tab reveals the impact view',
    doc.getElementById('view-impact').hidden === false
    && doc.getElementById('view-compare').hidden === true);
  check('the project tab becomes the selected tab',
    doc.getElementById('tab-impact').getAttribute('aria-selected') === 'true'
    && doc.getElementById('tab-compare').getAttribute('aria-selected') === 'false'
    && doc.getElementById('tab-challenge').getAttribute('aria-selected') === 'false');
  check('only the selected tab is in the tab sequence',
    doc.getElementById('tab-impact').tabIndex === 0
    && doc.getElementById('tab-compare').tabIndex === -1
    && doc.getElementById('tab-challenge').tabIndex === -1);
  const arrowEvent = new window.KeyboardEvent('keydown', { key: 'ArrowLeft', bubbles: true, cancelable: true });
  doc.getElementById('tab-impact').dispatchEvent(arrowEvent);
  check('ArrowLeft moves to the previous tab and focuses it',
    arrowEvent.defaultPrevented
    && doc.getElementById('tab-compare').getAttribute('aria-selected') === 'true'
    && doc.activeElement === doc.getElementById('tab-compare'));
  const homeEvent = new window.KeyboardEvent('keydown', { key: 'Home', bubbles: true, cancelable: true });
  doc.getElementById('tab-compare').dispatchEvent(homeEvent);
  check('Home returns to the first tab',
    homeEvent.defaultPrevented
    && doc.getElementById('tab-challenge').getAttribute('aria-selected') === 'true'
    && doc.activeElement === doc.getElementById('tab-challenge'));
  const endEvent = new window.KeyboardEvent('keydown', { key: 'End', bubbles: true, cancelable: true });
  doc.getElementById('tab-challenge').dispatchEvent(endEvent);
  check('End moves to the last tab',
    endEvent.defaultPrevented
    && doc.getElementById('tab-impact').getAttribute('aria-selected') === 'true'
    && doc.activeElement === doc.getElementById('tab-impact'));

  await waitFor(() => doc.querySelectorAll('#impact-example option').length > 0, 'the examples');
  check('the bundle is fetched once from the app origin',
    fetched.filter((url) => url === '/examples/index.json').length === 1, fetched.join(', '));
  check('all three prepared projects are offered',
    doc.querySelectorAll('#impact-example option').length === 3);
  check('the first project is the cart project',
    doc.getElementById('impact-example').value === 'cart_pricing');

  const names = boxes(window).map((box) => box.value);
  check('one checkbox per file, in bundle order',
    names.join(',') === 'badge.py,cart.py,formatting.py,invoice.py,pricing.py', names.join(','));
  check('the project note names the entry point',
    doc.getElementById('impact-note').textContent.includes('invoice.invoice_summary'));

  doc.getElementById('tab-compare').click();
  doc.getElementById('tab-impact').click();
  check('switching tabs does not refetch the bundle',
    fetched.filter((url) => url === '/examples/index.json').length === 1);
  dom.window.close();
}

/* 2. The guess gate, and a real result ----------------------------------- */
{
  const { created, factory } = makeWorkerFactory((payload, send) => {
    send({ type: 'status', id: payload.id, status: 'booting' });
    send({ type: 'status', id: payload.id, status: 'running' });
    send({ type: 'result', id: payload.id, result: realResult });
  });
  const dom = startPage(factory);
  const { window } = dom;
  const doc = window.document;
  const reveal = doc.getElementById('impact-run');

  doc.getElementById('tab-impact').click();
  await waitFor(() => boxes(window).length > 0, 'the file choices');

  check('run is enabled when the prepared project is loaded', reveal.disabled === false);

  lockImpact(window, ['cart.py', 'pricing.py']);
  check('choosing files keeps the single run button available', reveal.disabled === false);

  const firstBox = boxes(window)[0];
  firstBox.checked = !firstBox.checked;
  firstBox.dispatchEvent(new window.Event('change', { bubbles: true }));
  check('changing the selection clears the previous result and allows another run',
    reveal.disabled === false && doc.getElementById('impact-result').hidden === true);

  lockImpact(window, ['cart.py', 'pricing.py']);
  reveal.click();
  const firstChip = await waitFor(() => chipText(window), 'the impact result');
  const changedCount = realResult.files.filter((file) => file.observed === 'CHANGED').length;
  check('the result reports how many files changed',
    firstChip === `OBSERVED ${changedCount} OF ${realResult.files.length} FILES CHANGED`, firstChip);

  const message = created[created.length - 1].messages.find((payload) => payload.type === 'impact');
  check('the worker receives an impact request for this project',
    Boolean(message)
    && message.entry === 'invoice.invoice_summary'
    && message.inputs.length === 2
    && Object.keys(message.old).length === 5,
    message ? `${message.entry}, ${message.inputs.length} inputs` : 'no message');
  check('the run worker was terminated afterwards',
    created[created.length - 1].terminated === true);

  const text = resultText(window);
  check('the file table lists every file with both labels',
    doc.querySelectorAll('#impact-result table.inputs tbody tr').length >= realResult.files.length
    && realResult.files.every((file) => text.includes(file.name)));
  check('the file summary table carries mobile-readable column labels',
    doc.querySelectorAll('#impact-result .file-summary-table td[data-label]').length === realResult.files.length * 3
    && Array.from(doc.querySelectorAll('#impact-result .file-summary-table td')).every((cell) => cell.dataset.label));
  check('static labels are shown next to observed labels',
    ['CHANGED', 'LINKED', 'NO CALL PATH', 'SAME'].every((label) => text.includes(label)));
  check('the linked-but-observed-same case is explained by name',
    text.includes('A linked file can still behave the same') && text.includes('badge.py'));
  check('a file with no call path that still moved is called out',
    text.includes('No call path, still different') && text.includes('formatting.py'));
  check('the result repeats that coverage is incomplete',
    text.includes('not complete impact coverage'));
  check('the scoreboard scores the guess against what ran',
    text.includes('changed files predicted'));
  check('files that changed but were not selected are named',
    text.includes('You did not select') && text.includes('invoice.py'));
  check('per-file evidence carries a resolved call path',
    text.includes('invoice.invoice_total -> cart.checkout_total -> pricing.discount_for'));
  check('the entry point outcomes for both versions are listed',
    doc.querySelectorAll('#impact-result table.inputs').length >= 2 && text.includes('returned'));
  check('the footer says the inputs were prepared',
    text.includes('prepared inputs only'));

  const select = doc.getElementById('impact-example');
  select.value = 'date_formatting';
  select.dispatchEvent(new window.Event('change', { bubbles: true }));
  await waitFor(() => boxes(window).length === 6, 'the date project files');
  check('switching project rebuilds choices, clears results, and allows a new run',
    doc.getElementById('impact-result').hidden === true
    && reveal.disabled === false
    && boxes(window).every((box) => box.checked === false));
  dom.window.close();
}

/* 3. No boxes means "nothing changes", and the guess is still locked ------- */
{
  const { factory } = makeWorkerFactory(() => {});
  const dom = startPage(factory);
  const { window } = dom;
  const doc = window.document;
  doc.getElementById('tab-impact').click();
  await waitFor(() => boxes(window).length > 0, 'the file choices');
  lockImpact(window, []);
  check('an empty selection is accepted and run stays enabled',
    doc.getElementById('impact-run').disabled === false);
  dom.window.close();
}

/* 4. Timeout terminates the worker and reports NOT TESTED ---------------- */
{
  const { created, factory } = makeWorkerFactory(() => {
    /* never answer: the sandbox is "hanging" */
  });
  const dom = startPage(factory);
  const { window } = dom;
  const doc = window.document;
  doc.getElementById('tab-impact').click();
  await waitFor(() => boxes(window).length > 0, 'the file choices');
  lockImpact(window, ['pricing.py']);
  const started = Date.now();
  doc.getElementById('impact-run').click();
  const chip = await waitFor(() => chipText(window), 'the timeout verdict', 25000);
  const elapsed = Date.now() - started;
  check('a hung sandbox becomes NOT TESTED after the timeout',
    chip === 'NOT TESTED' && elapsed >= 11000, `${chip} after ${elapsed} ms`);
  check('the timed-out worker was terminated', created[created.length - 1].terminated === true);
  check('the timeout result says nothing is known',
    resultText(window).includes('Nothing is known about which files changed')
    && /worker (was )?terminated/i.test(resultText(window)));
  dom.window.close();
}

const summary = {
  verdict: results.every((item) => item.passed) ? 'PASS' : 'FAIL',
  checks: results.length,
  failed: results.filter((item) => !item.passed),
};
console.log(JSON.stringify(summary));
process.exit(summary.verdict === 'PASS' ? 0 : 1);
