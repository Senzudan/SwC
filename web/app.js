/* See What Changes — page controller.
 *
 * Guess-then-reveal flow, unchanged from the Docker prototype:
 *   1. the learner locks in a guess before any execution happens;
 *   2. editing the code clears the guess and any previous verdict;
 *   3. revealing runs both versions in a fresh sandbox worker;
 *   4. the page reports one of three verdicts, with the evidence behind it.
 *
 * Every comparison gets its own Web Worker, which is terminated as soon as the
 * verdict arrives — or immediately when the wall-clock limit expires. That is
 * what "fresh state per run" and "terminate the worker on timeout" mean here.
 */
(() => {
  'use strict';

  const EXAMPLES = {
    clamp: {
      label: 'Clamp negatives',
      old: 'def f(value: int):\n    return value\n',
      new: 'def f(value: int):\n    return max(0, value)\n',
      functionName: 'f',
      intent: 'Clamp negative values to zero.',
    },
    unique: {
      label: 'Keep unique order',
      old: 'def f(items: list[int]):\n    return list(dict.fromkeys(items))\n',
      new: 'def f(items: list[int]):\n    return sorted(set(items))\n',
      functionName: 'f',
      intent: 'Remove duplicates while preserving the first-seen order.',
    },
    mutation: {
      label: 'Avoid input mutation',
      old: 'def f(items: list[int]):\n    items.sort()\n    return items\n',
      new: 'def f(items: list[int]):\n    return sorted(items)\n',
      functionName: 'f',
      intent: "Return sorted values without changing the caller's list.",
    },
  };

  const RUN_TIMEOUT_MS = 6000;
  const ENGINE_BUDGET_MS = 4500;
  const SEED = 20250617;
  const MAX_EXAMPLES = 20;
  const WORKER_URL = '/worker.js';

  const oldCode = document.getElementById('old-code');
  const newCode = document.getElementById('new-code');
  const functionName = document.getElementById('function-name');
  const intent = document.getElementById('intent');
  const exampleSelect = document.getElementById('example');
  const lockButton = document.getElementById('lock-guess');
  const runButton = document.getElementById('run');
  const notice = document.getElementById('notice');
  const resultPanel = document.getElementById('result');

  let lockedGuess = null;
  let lockedFingerprint = null;
  let busy = false;

  /* ---------------------------------------------------------------- sandbox */

  const pool = {
    idle: null,
    spawn() {
      return new Worker(WORKER_URL);
    },
    take() {
      const worker = this.idle;
      this.idle = null;
      return worker || this.spawn();
    },
    discard(worker) {
      if (!worker) return;
      try {
        worker.terminate();
      } catch (error) {
        /* terminating an already-dead worker is not an error */
      }
      if (this.idle === worker) this.idle = null;
    },
    warm() {
      if (this.idle) return;
      const worker = this.spawn();
      worker.postMessage({ type: 'warm' });
      this.idle = worker;
    },
  };

  window.addEventListener('pagehide', () => {
    pool.discard(pool.idle);
  });

  /**
   * Run one comparison in a worker that is used exactly once.
   * Resolves with a result object; never rejects — a failure becomes NOT TESTED.
   */
  function runInSandbox(request, onStatus) {
    return new Promise((resolve) => {
      const worker = pool.take();
      let settled = false;

      const finish = (result) => {
        if (settled) return;
        settled = true;
        clearTimeout(timer);
        worker.removeEventListener('message', onMessage);
        worker.removeEventListener('error', onError);
        // One run per worker: discard it, then prepare the next one in the
        // background so the following reveal still feels immediate.
        pool.discard(worker);
        setTimeout(() => pool.warm(), 0);
        resolve(result);
      };

      const timer = setTimeout(() => {
        finish({
          verdict: 'NOT TESTED',
          terminated: true,
          timed_out: true,
          inputs_tried: 0,
          reason:
            `the sandbox did not finish within ${RUN_TIMEOUT_MS / 1000} s, ` +
            'so the worker was terminated. No behaviour verdict is available.',
        });
      }, RUN_TIMEOUT_MS);

      const onMessage = (event) => {
        const message = event.data || {};
        if (message.type === 'status') {
          onStatus(message);
          return;
        }
        if (message.type === 'result') {
          finish(message.result || notTested('the sandbox returned an empty result'));
          return;
        }
        if (message.type === 'error') {
          finish(notTested(`the sandbox failed: ${message.message || 'unknown error'}`));
        }
      };

      const onError = (event) => {
        finish(notTested(`could not start the sandbox: ${event.message || 'worker error'}`));
      };

      worker.addEventListener('message', onMessage);
      worker.addEventListener('error', onError);
      worker.postMessage(request);
    });
  }

  function notTested(reason) {
    return { verdict: 'NOT TESTED', reason, inputs_tried: 0 };
  }

  /* ------------------------------------------------------------------ state */

  function fingerprint() {
    return JSON.stringify([oldCode.value, newCode.value, functionName.value]);
  }

  function clearResult() {
    resultPanel.hidden = true;
    resultPanel.replaceChildren();
  }

  function resetGuess(message) {
    lockedGuess = null;
    lockedFingerprint = null;
    runButton.disabled = true;
    lockButton.disabled = false;
    clearResult();
    notice.textContent = message || '';
  }

  /* ------------------------------------------------------------------- flow */

  for (const field of [oldCode, newCode, functionName]) {
    field.addEventListener('input', () => {
      if (lockedGuess || !resultPanel.hidden) {
        resetGuess('The code changed, so your guess and any previous result were cleared.');
      }
    });
  }

  function applyExample(key) {
    const example = EXAMPLES[key];
    if (!example) return;
    oldCode.value = example.old;
    newCode.value = example.new;
    functionName.value = example.functionName;
    intent.value = example.intent;
    resetGuess('');
  }

  for (const [key, example] of Object.entries(EXAMPLES)) {
    const option = document.createElement('option');
    option.value = key;
    option.textContent = example.label;
    exampleSelect.append(option);
  }
  exampleSelect.addEventListener('change', () => {
    if (exampleSelect.value === 'custom') {
      // Switching to "paste your own" keeps the text but clears the verdict, so a
      // result can never sit above code it was not produced from.
      resetGuess('');
      return;
    }
    applyExample(exampleSelect.value);
  });
  applyExample('clamp');
  exampleSelect.value = 'clamp';

  lockButton.addEventListener('click', () => {
    const selected = document.querySelector('input[name="guess"]:checked');
    if (!selected) {
      notice.textContent = 'Choose same behaviour or different first.';
      return;
    }
    lockedGuess = selected.value;
    lockedFingerprint = fingerprint();
    lockButton.disabled = true;
    runButton.disabled = false;
    clearResult();
    notice.textContent = 'Guess locked. Reveal what happened when you are ready.';
  });

  runButton.addEventListener('click', async () => {
    if (busy) return;
    if (!lockedGuess || lockedFingerprint !== fingerprint()) {
      resetGuess('Your guess was cleared because the code changed. Lock in a new guess.');
      return;
    }
    busy = true;
    runButton.disabled = true;
    lockButton.disabled = true;
    clearResult();
    notice.textContent = 'Starting a clean Python runtime…';

    const started = performance.now();
    const result = await runInSandbox(
      {
        type: 'run',
        old: oldCode.value,
        new: newCode.value,
        function_name: functionName.value.trim(),
        seed: SEED,
        max_examples: MAX_EXAMPLES,
        budget_ms: ENGINE_BUDGET_MS,
      },
      (status) => {
        if (status.status === 'booting') {
          notice.textContent = 'Starting a clean Python runtime…';
        } else if (status.status === 'running') {
          notice.textContent = 'Running both versions on the same inputs…';
        }
      },
    );
    result.wall_ms = Math.round(performance.now() - started);

    busy = false;
    notice.textContent = '';
    lockButton.disabled = true;
    runButton.disabled = false;
    render(result);
  });

  /* --------------------------------------------------------------- rendering */

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function card(title, lines, className) {
    const wrapper = el('div', `evidence${className ? ` ${className}` : ''}`);
    wrapper.append(el('h3', null, title));
    for (const line of lines) {
      wrapper.append(el('pre', null, line));
    }
    return wrapper;
  }

  function outcomeLines(outcome, display) {
    // Display strings are built in Python: JSON numbers cannot carry 10**30 or
    // tell 1.0 from 1, so the page never formats values itself.
    if (typeof display === 'string' && display.length) return display.split('\n');
    if (!outcome) return ['(no record)'];
    if (outcome.status === 'value') {
      const lines = [`returned ${describe(outcome.value)}`];
      if (outcome.return_type) lines.push(`type: ${outcome.return_type}`);
      if (outcome.mutated) lines.push('the argument list was modified in place');
      else if (outcome.input_after) lines.push('arguments unchanged');
      if (outcome.stdout) lines.push(`stdout:\n${outcome.stdout}`);
      return lines;
    }
    if (outcome.status === 'exception') {
      const lines = [`raised ${outcome.type}: ${outcome.message}`];
      if (outcome.mutated) lines.push('the argument list was modified in place');
      if (outcome.stdout) lines.push(`stdout:\n${outcome.stdout}`);
      return lines;
    }
    return [outcome.message || String(outcome.status)];
  }

  function describe(value) {
    try {
      return JSON.stringify(value);
    } catch (error) {
      return String(value);
    }
  }

  function guessMatch(verdict) {
    if (verdict === 'DIFFERENT') return lockedGuess === 'different';
    if (verdict === 'NO DIFFERENCE FOUND') return lockedGuess === 'same behaviour';
    return null;
  }

  function render(result) {
    resultPanel.replaceChildren();
    resultPanel.hidden = false;

    const verdict = result.verdict || 'NOT TESTED';
    const chipClass =
      verdict === 'DIFFERENT' ? 'chip-different'
        : verdict === 'NO DIFFERENCE FOUND' ? 'chip-same'
          : 'chip-untested';
    resultPanel.append(el('span', `chip ${chipClass}`, verdict));

    if (result.terminated) {
      resultPanel.append(el('span', 'badge badge-stop', 'worker terminated'));
    }

    if (verdict === 'DIFFERENT') {
      resultPanel.append(el('h2', null, 'The outputs differ.'));
      resultPanel.append(el('p', 'lede', 'One input produced two different outcomes. This input is a reproduction you can keep.'));
      const input = el('div', 'evidence-grid');
      const shownInput = (result.display && result.display.input) || formatInput(result.smallest_differing_input);
      input.append(card('Differing input', [shownInput]));
      resultPanel.append(input);
      const sides = el('div', 'evidence-grid');
      sides.append(card('Old version', outcomeLines(result.old, result.display && result.display.old)));
      sides.append(card('New version', outcomeLines(result.new, result.display && result.display.new)));
      resultPanel.append(sides);
    } else if (verdict === 'NO DIFFERENCE FOUND') {
      resultPanel.append(el('h2', null, `No difference found in ${result.inputs_tried || 0} tried inputs.`));
      const caveat = el('p', 'lede');
      caveat.append(el('strong', null, 'This is not proof of equivalence. '));
      caveat.append(document.createTextNode(
        'It means the inputs below produced identical outcomes. A change that only shows up on an input that was never tried would look exactly like this.',
      ));
      resultPanel.append(caveat);
    } else {
      resultPanel.append(el('h2', null, 'Not tested.'));
      const reason = el('p', 'lede', result.reason || 'The comparison could not be completed.');
      resultPanel.append(reason);
      resultPanel.append(el('p', 'hint',
        'Unknown is not the same as safe. The three verdicts are distinct on purpose: only DIFFERENT carries a reproduction, and only repeated NO DIFFERENCE FOUND runs raise confidence.',
      ));
    }

    const matched = guessMatch(verdict);
    const score = el('div', 'scoreboard');
    score.append(el('span', 'scoreboard-label', 'You guessed'));
    score.append(el('span', 'scoreboard-value', lockedGuess || 'nothing'));
    score.append(el('span', 'scoreboard-label', 'Sandbox observed'));
    score.append(el('span', 'scoreboard-value', observedLabel(verdict)));
    score.append(el('span', matched === null ? 'verdict-note' : matched ? 'verdict-note good' : 'verdict-note bad',
      matched === null ? 'no verdict to compare with' : matched ? 'your guess matched' : 'your guess did not match'));
    resultPanel.append(score);

    if (verdict === 'DIFFERENT' && result.tested_inputs && result.tested_inputs.length > 1) {
      resultPanel.append(testedDetails(result));
    } else if (verdict === 'NO DIFFERENCE FOUND') {
      resultPanel.append(testedDetails(result));
    }

    resultPanel.append(metaRow(result));
  }

  function observedLabel(verdict) {
    if (verdict === 'DIFFERENT') return 'different';
    if (verdict === 'NO DIFFERENCE FOUND') return 'no difference found';
    return 'not tested';
  }

  function formatInput(args) {
    return Array.isArray(args) ? `f(${args.map(describe).join(', ')})` : String(args);
  }

  function testedDetails(result) {
    const details = el('details', 'tested');
    const inputs = Array.isArray(result.tested_inputs) ? result.tested_inputs : [];
    details.append(el('summary', null, `Inputs tried (${inputs.length}) and how they were generated`));
    if (result.strategy && result.strategy.length) {
      const list = el('ul', 'strategy');
      for (const entry of result.strategy) {
        list.append(el('li', null, `argument ${entry.position} — ${entry.description}`));
      }
      details.append(list);
    }
    if (inputs.length) {
      const table = el('table', 'inputs');
      const head = el('tr');
      head.append(el('th', null, '#'), el('th', null, 'arguments'));
      const thead = el('thead');
      thead.append(head);
      table.append(thead);
      const body = el('tbody');
      const displayed = (result.display && result.display.tested_inputs) || [];
      inputs.forEach((args, index) => {
        const row = el('tr');
        row.append(
          el('td', null, index + 1),
          el('td', 'mono', displayed[index] || formatInput(args)),
        );
        body.append(row);
      });
      table.append(body);
      details.append(table);
    }
    return details;
  }

  function metaRow(result) {
    const meta = el('div', 'meta');
    const items = [];
    items.push(`seed ${result.seed === undefined ? '—' : result.seed}`);
    items.push(`${result.evaluations || result.inputs_tried || 0} evaluations`);
    if (result.wall_ms !== undefined) items.push(`${(result.wall_ms / 1000).toFixed(1)} s wall clock`);
    const runtime = result.sandbox && result.sandbox.runtime;
    if (runtime) items.push(`Python ${runtime.python} (Pyodide, WASM)`);
    const probe = result.sandbox && result.sandbox.network_probe;
    if (probe) {
      items.push(probe.leaked && probe.leaked.length
        ? `network probes that got through: ${probe.leaked.length}`
        : `network blocked (${probe.checked} probes)`);
    }
    for (const item of items) meta.append(el('span', null, item));
    if (probe && probe.leaked && probe.leaked.length) {
      meta.append(el('span', 'meta-alarm', 'sandbox network lockdown reported a leak — treat this result as untrusted'));
    }
    return meta;
  }
})();
