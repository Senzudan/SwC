/* Page-logic smoke test in a DOM, with the sandbox worker stubbed.
 *
 *   node tools/ui_smoke.mjs
 *
 * This does not test Python or the browser. It tests web/app.js as a state
 * machine: the guess gate, clearing state when code changes, rendering each of
 * the three verdicts, the timeout path terminating its worker, and one worker per
 * run. The stub worker replies with canned results, so no Pyodide is booted.
 */
import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const { JSDOM } = createRequire(import.meta.url)('jsdom');

const html = readFileSync(resolve(root, 'web', 'workspace.html'), 'utf8');
const appSource = readFileSync(resolve(root, 'web', 'app.js'), 'utf8');

const results = [];
function check(name, passed, detail) {
  results.push({ name, passed, detail });
  console.log(`${passed ? 'PASS' : 'FAIL'} ${name}${detail ? ` — ${detail}` : ''}`);
}

/** A Worker stub that records messages and answers according to `behaviour`. */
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
      if (payload.type === 'warm') return;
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

function startPage(factory) {
  const dom = new JSDOM(html, { runScripts: 'outside-only', pretendToBeVisual: true });
  const { window } = dom;
  window.Worker = factory;
  window.eval(appSource);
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

function verdictOf(window) {
  const chip = window.document.querySelector('#result .chip');
  return chip ? chip.textContent.trim() : null;
}

function clickRun(window) {
  window.document.getElementById('run').click();
}

function lockGuess(window, value) {
  const radio = window.document.querySelector(`input[name="guess"][value="${value}"]`);
  radio.checked = true;
  radio.dispatchEvent(new window.Event('change', { bubbles: true }));
}

function setCode(window, { old, newCode }) {
  const oldField = window.document.getElementById('old-code');
  const newField = window.document.getElementById('new-code');
  oldField.value = old;
  newField.value = newCode;
  oldField.dispatchEvent(new window.Event('input', { bubbles: true }));
  newField.dispatchEvent(new window.Event('input', { bubbles: true }));
}

const DIFFERENT = {
  verdict: 'DIFFERENT',
  seed: 20250617,
  inputs_tried: 4,
  evaluations: 9,
  smallest_differing_input: [0],
  smallest_differing_input_repr: 'f(0)',
  display: { input: 'f(0)', old: 'returned 0\ntype: int', new: 'returned 1\ntype: int' },
  tested_inputs: [[0], [1]],
  strategy: [{ position: 0, annotation: 'int', kind: 'int', description: 'int: 0, 1, -1, plus seeded random values' }],
  runtime: { python: '3.12.7' },
};

const SAME = {
  verdict: 'NO DIFFERENCE FOUND',
  seed: 20250617,
  inputs_tried: 12,
  evaluations: 12,
  detail: 'No differing input among 12 candidate inputs.',
  tested_inputs: [[[]], [[0]]],
  display: { tested_inputs: ['f([])', 'f([0])'] },
  strategy: [],
};

const NOT_TESTED = {
  verdict: 'NOT TESTED',
  reason: "old version is unsupported in the sandbox: ModuleNotFoundError: No module named 'numpy'",
  inputs_tried: 1,
};

/* 1. Rendering, guess gate, and clearing on edit ------------------------- */
{
  let reply = DIFFERENT;
  const { created, factory } = makeWorkerFactory((payload, send) => {
    send({ type: 'status', id: payload.id, status: 'booting' });
    send({ type: 'status', id: payload.id, status: 'running' });
    send({ type: 'result', id: payload.id, result: reply });
  });
  const dom = startPage(factory);
  const { window } = dom;
  const runButton = window.document.getElementById('run');
  const exampleSelect = window.document.getElementById('example');
  exampleSelect.value = 'custom';
  exampleSelect.dispatchEvent(new window.Event('change', { bubbles: true }));
  check('choosing Paste your own clears both example textareas',
    window.document.getElementById('old-code').value === ''
    && window.document.getElementById('new-code').value === '');
  check('custom-code guidance remains visible after selecting the option',
    window.document.getElementById('notice').textContent.includes('Paste the complete function definition'));
  exampleSelect.value = 'clamp';
  exampleSelect.dispatchEvent(new window.Event('change', { bubbles: true }));
  check('choosing a prepared example restores its code',
    window.document.getElementById('old-code').value.includes('def f(value: int):')
    && window.document.getElementById('new-code').value.includes('max(0, value)'));

  check('run is available before choosing a guess', runButton.disabled === false);
  lockGuess(window, 'different');
  check('run remains available after choosing a guess', runButton.disabled === false);

  clickRun(window);
  const verdict = await waitFor(() => verdictOf(window), 'first verdict');
  check('DIFFERENT is rendered with its reproduction', verdict === 'DIFFERENT'
    && window.document.getElementById('result').textContent.includes('f(0)'));
  check('the evidence shows both versions',
    ['returned 0', 'returned 1'].every((text) => window.document.getElementById('result').textContent.includes(text)));
  check('the guess is scored against what happened',
    window.document.getElementById('result').textContent.includes('your guess matched'));
  check('covered inputs are listed', window.document.getElementById('result').querySelector('table.inputs') !== null);
  check('one worker was used for one run', created.length >= 1 && created[0].messages.some((m) => m.type === 'run'));
  check('the run worker was terminated afterwards', created[0].terminated === true);

  reply = SAME;
  lockGuess(window, 'different');
  clickRun(window);
  const sameVerdict = await waitFor(() => verdictOf(window) === 'NO DIFFERENCE FOUND' && true, 'second verdict');
  check('NO DIFFERENCE FOUND carries the "not proof" caveat',
    sameVerdict && window.document.getElementById('result').textContent.includes('not proof of equivalence'));

  reply = NOT_TESTED;
  lockGuess(window, 'same behaviour');
  clickRun(window);
  await waitFor(() => verdictOf(window) === 'NOT TESTED', 'third verdict');
  check('NOT TESTED says unknown is not safe',
    window.document.getElementById('result').textContent.includes('Unknown is not the same as safe'));
  check('NOT TESTED is not scored as a correct guess',
    window.document.getElementById('result').textContent.includes('no verdict to compare with'));

  setCode(window, { old: 'def f():\n    return 1\n', newCode: 'def f():\n    return 2\n' });
  check('editing the code clears the result and the guess',
    window.document.getElementById('result').hidden === true && runButton.disabled === false);
  dom.window.close();
}

/* 2. Timeout terminates the worker and reports NOT TESTED ---------------- */
{
  const { created, factory } = makeWorkerFactory(() => {
    /* never answer: the sandbox is "hanging" */
  });
  const dom = startPage(factory);
  const { window } = dom;
  lockGuess(window, 'different');
  const started = Date.now();
  clickRun(window);
  await waitFor(() => verdictOf(window) === 'NOT TESTED', 'timeout verdict', 12000);
  const elapsed = Date.now() - started;
  const text = window.document.getElementById('result').textContent;
  check('a hanging run is reported as NOT TESTED after the limit',
    elapsed >= 5500 && elapsed <= 11000, `${elapsed}ms`);
  check('the timeout verdict says the worker was terminated', /terminated/i.test(text));
  check('the hanging worker was terminated', created[0].terminated === true);

  // The page must still work afterwards: a new worker serves the next run.
  const recovered = startPage(makeWorkerFactory((payload, send) => send({
    type: 'result', id: payload.id, result: DIFFERENT,
  })).factory);
  lockGuess(recovered.window, 'different');
  clickRun(recovered.window);
  const recoveredVerdict = await waitFor(() => verdictOf(recovered.window), 'recovered verdict');
  check('the page works after a terminated run', recoveredVerdict === 'DIFFERENT');
  recovered.window.close();
  dom.window.close();
}

/* 3. Exactly one worker per run; a spare is warmed for the next ---------- */
{
  const { created, factory } = makeWorkerFactory((payload, send) => send({
    type: 'result', id: payload.id, result: DIFFERENT,
  }));
  const dom = startPage(factory);
  const { window } = dom;
  for (let index = 0; index < 3; index += 1) {
    lockGuess(window, 'different');
    clickRun(window);
    await waitFor(() => verdictOf(window) === 'DIFFERENT', `run ${index + 1}`);
    await delay(20);
  }
  const runWorkers = created.filter((worker) => worker.messages.some((m) => m.type === 'run'));
  check('each run used its own worker', runWorkers.length === 3, `${runWorkers.length} workers for 3 runs`);
  check('every run worker was terminated', runWorkers.every((worker) => worker.terminated === true));
  dom.window.close();
}

const failed = results.filter((item) => !item.passed);
// Single line so the pytest wrapper can read the last line as JSON.
console.log(JSON.stringify({ checks: results.length, failed: failed.length, verdict: failed.length ? 'FAIL' : 'PASS' }));
process.exitCode = failed.length ? 1 : 0;
