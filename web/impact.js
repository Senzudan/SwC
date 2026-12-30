/* See What Changes — Impact view.
 *
 * A change in one file rarely stays in one file. This view answers two
 * different questions about the same change and keeps the answers apart:
 *
 *   Static  — Python's ast module on both versions: which functions changed,
 *             which functions reach them through resolved calls (LINKED), and
 *             where resolution stops (UNKNOWN).
 *   Observed — both versions of the project run on the prepared inputs inside a
 *             fresh sandbox worker; every call, return and exception per file is
 *             recorded and compared.
 *
 * The learner commits to a set of files before either answer is shown, exactly
 * as in the single-function view. A worker is used once and terminated — by the
 * page on timeout, and after every result.
 *
 * Nothing here claims complete impact coverage. The labels say what was linked
 * and what these inputs observed, and the page repeats that limit next to the
 * result.
 */
(() => {
  'use strict';

  const BUNDLE_URL = '/examples/index.json';
  const WORKER_URL = '/worker.js';
  const RUN_TIMEOUT_MS = 12000;
  const ENGINE_BUDGET_MS = 15000;

  const tabs = {
    compare: document.getElementById('tab-compare'),
    impact: document.getElementById('tab-impact'),
  };
  const panels = {
    compare: document.getElementById('view-compare'),
    impact: document.getElementById('view-impact'),
  };

  const exampleSelect = document.getElementById('impact-example');
  const exampleNote = document.getElementById('impact-note');
  const fileFieldset = document.getElementById('impact-files');
  const lockButton = document.getElementById('impact-lock');
  const runButton = document.getElementById('impact-run');
  const notice = document.getElementById('impact-notice');
  const resultPanel = document.getElementById('impact-result');

  let bundlePromise = null;
  let current = null;
  let lockedGuess = null;
  let lockedFingerprint = null;
  let busy = false;

  /* ------------------------------------------------------------------ tabs */

  function selectView(name) {
    for (const key of Object.keys(tabs)) {
      const active = key === name;
      tabs[key].setAttribute('aria-selected', String(active));
      tabs[key].classList.toggle('tab-active', active);
      panels[key].hidden = !active;
    }
    if (name === 'impact') ensureBundle();
  }

  tabs.compare.addEventListener('click', () => selectView('compare'));
  tabs.impact.addEventListener('click', () => selectView('impact'));

  /* --------------------------------------------------------------- helpers */

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  const STATIC_CHIPS = {
    CHANGED: 'chip-changed',
    LINKED: 'chip-linked',
    UNKNOWN: 'chip-unknown',
    'NO CALL PATH': 'chip-no-call-path',
  };
  const OBSERVED_CHIPS = {
    CHANGED: 'chip-observed',
    SAME: 'chip-same',
    'NOT EXERCISED': 'chip-untested',
  };

  function chip(label, className) {
    return el('span', `chip ${className}`, label);
  }

  function staticChip(label) {
    return chip(label, STATIC_CHIPS[label] || 'chip-untested');
  }

  function observedChip(label) {
    return chip(label, OBSERVED_CHIPS[label] || 'chip-untested');
  }

  function table(headers, rows) {
    const element = el('table', 'inputs');
    const head = el('tr');
    for (const header of headers) head.append(el('th', null, header));
    const thead = el('thead');
    thead.append(head);
    element.append(thead);
    const body = el('tbody');
    for (const cells of rows) {
      const row = el('tr');
      for (const cell of cells) {
        const td = el('td');
        if (cell instanceof Node) td.append(cell);
        else td.textContent = String(cell);
        row.append(td);
      }
      body.append(row);
    }
    element.append(body);
    return element;
  }

  /* ---------------------------------------------------------------- bundle */

  function ensureBundle() {
    if (!bundlePromise) bundlePromise = loadBundle();
    return bundlePromise;
  }

  async function loadBundle() {
    try {
      const response = await fetch(BUNDLE_URL, { cache: 'no-store', credentials: 'omit' });
      if (!response.ok) throw new Error(`could not load the prepared projects (HTTP ${response.status})`);
      const data = await response.json();
      if (!data || !Array.isArray(data.examples) || !data.examples.length) {
        throw new Error('the prepared-project bundle is empty');
      }
      populate(data.examples);
    } catch (error) {
      notice.textContent = `The prepared projects did not load: ${error && error.message ? error.message : error}`;
      lockButton.disabled = true;
      runButton.disabled = true;
    }
  }

  function populate(examples) {
    exampleSelect.replaceChildren();
    for (const example of examples) {
      const option = document.createElement('option');
      option.value = example.key;
      option.textContent = example.label;
      exampleSelect.append(option);
    }
    exampleSelect.addEventListener('change', () => {
      const found = examples.find((example) => example.key === exampleSelect.value);
      if (found) applyExample(found);
    });
    applyExample(examples[0]);
  }

  function applyExample(example) {
    current = example;
    exampleSelect.value = example.key;
    exampleNote.replaceChildren();
    exampleNote.append(document.createTextNode(`${example.note} `));
    exampleNote.append(el('span', 'mono', `entry: ${example.entry}`));
    exampleNote.append(document.createTextNode(
      ` · ${example.files.length} files · ${example.inputs.length} prepared inputs`,
    ));
    rebuildFileChoices(example);
    resetImpact('');
  }

  function rebuildFileChoices(example) {
    const legend = el('legend', 'field-label', 'Which files change behaviour?');
    fileFieldset.replaceChildren(legend);
    for (const name of example.files) {
      const label = el('label', 'choice');
      const box = document.createElement('input');
      box.type = 'checkbox';
      box.value = name;
      box.setAttribute('data-file', name);
      box.addEventListener('change', () => {
        if (lockedGuess || !resultPanel.hidden) {
          resetImpact('Your file selection changed, so your guess and the previous result were cleared.');
        }
      });
      label.append(box, el('span', 'mono', name));
      fileFieldset.append(label);
    }
  }

  /* ----------------------------------------------------------------- state */

  function selectedFiles() {
    return Array.from(fileFieldset.querySelectorAll('input[type="checkbox"]'))
      .filter((box) => box.checked)
      .map((box) => box.value)
      .sort();
  }

  function fingerprint() {
    if (!current) return '';
    return `${current.key}|${selectedFiles().join(',')}`;
  }

  function resetImpact(message) {
    lockedGuess = null;
    lockedFingerprint = null;
    lockButton.disabled = !current;
    runButton.disabled = true;
    resultPanel.hidden = true;
    resultPanel.replaceChildren();
    notice.textContent = message || '';
  }

  lockButton.addEventListener('click', () => {
    if (!current) return;
    lockedGuess = selectedFiles();
    lockedFingerprint = fingerprint();
    lockButton.disabled = true;
    runButton.disabled = false;
    resultPanel.hidden = true;
    resultPanel.replaceChildren();
    notice.textContent = lockedGuess.length
      ? `Guess locked: you expect ${lockedGuess.length} file${lockedGuess.length === 1 ? '' : 's'} to change behaviour.`
      : 'Guess locked: you expect no file to change behaviour.';
  });

  /* --------------------------------------------------------------- sandbox */

  /**
   * Run one impact analysis in a worker that is used exactly once.
   * Resolves with {ok: true, impact} or {ok: false, reason, terminated};
   * never rejects — a failure becomes NOT TESTED.
   */
  function runInSandbox(request, onStatus) {
    return new Promise((resolve) => {
      let worker;
      try {
        worker = new Worker(WORKER_URL);
      } catch (error) {
        resolve({ ok: false, reason: `could not start the sandbox: ${error.message || error}` });
        return;
      }
      let settled = false;

      const finish = (result) => {
        if (settled) return;
        settled = true;
        clearTimeout(timer);
        worker.removeEventListener('message', onMessage);
        worker.removeEventListener('error', onError);
        try {
          worker.terminate();
        } catch (error) {
          /* terminating an already-dead worker is not an error */
        }
        resolve(result);
      };

      const timer = setTimeout(() => {
        finish({
          ok: false,
          terminated: true,
          reason:
            `the sandbox did not finish within ${RUN_TIMEOUT_MS / 1000} s, so the worker was terminated. ` +
            'Nothing is known about which files changed.',
        });
      }, RUN_TIMEOUT_MS);

      const onMessage = (event) => {
        const message = event.data || {};
        if (message.type === 'status') {
          onStatus(message);
          return;
        }
        if (message.type === 'result') {
          if (message.result && Array.isArray(message.result.files)) {
            finish({ ok: true, impact: message.result });
          } else {
            finish({ ok: false, reason: 'the sandbox returned an unreadable impact result' });
          }
          return;
        }
        if (message.type === 'error') {
          finish({ ok: false, reason: `the sandbox failed: ${message.message || 'unknown error'}` });
        }
      };

      const onError = (event) => {
        finish({ ok: false, reason: `could not start the sandbox: ${event.message || 'worker error'}` });
      };

      worker.addEventListener('message', onMessage);
      worker.addEventListener('error', onError);
      worker.postMessage({ type: 'impact', id: 1, ...request });
    });
  }

  runButton.addEventListener('click', async () => {
    if (busy || !current) return;
    if (!lockedGuess || lockedFingerprint !== fingerprint()) {
      resetImpact('Your guess was cleared because the selection changed. Lock in a new guess.');
      return;
    }
    busy = true;
    runButton.disabled = true;
    lockButton.disabled = true;
    resultPanel.hidden = true;
    resultPanel.replaceChildren();
    notice.textContent = 'Starting a clean Python runtime…';

    const started = performance.now();
    const outcome = await runInSandbox(
      {
        old: current.old,
        new: current.new,
        entry: current.entry,
        inputs: current.inputs.map((item) => item.args),
        budget_ms: ENGINE_BUDGET_MS,
      },
      (status) => {
        notice.textContent = status.status === 'booting'
          ? 'Starting a clean Python runtime…'
          : 'Reading the call graph and running both versions…';
      },
    );
    busy = false;
    notice.textContent = '';
    lockButton.disabled = true;
    runButton.disabled = false;
    render(outcome, Math.round(performance.now() - started));
  });

  /* ------------------------------------------------------------- rendering */

  function count(summary, label) {
    return (summary && summary[label]) || 0;
  }

  function outcomeLine(outcome) {
    if (!outcome) return '(no record)';
    if (outcome.status === 'value') return `returned ${outcome.value_repr || outcome.value}`;
    if (outcome.status === 'exception') return `raised ${outcome.type}: ${outcome.message}`;
    return outcome.message || String(outcome.status);
  }

  function render(outcome, wallMs) {
    resultPanel.replaceChildren();
    resultPanel.hidden = false;

    if (!outcome.ok) {
      resultPanel.append(chip('NOT TESTED', 'chip-untested'));
      if (outcome.terminated) resultPanel.append(el('span', 'badge badge-stop', 'worker terminated'));
      resultPanel.append(el('h2', null, 'Not tested.'));
      resultPanel.append(el('p', 'lede', outcome.reason));
      resultPanel.append(el('p', 'hint',
        'Nothing is known about which files changed. Unknown is not the same as unaffected — and a terminated run tells you nothing at all.'));
      return;
    }

    const data = outcome.impact;
    const observedChanged = data.files.filter((file) => file.observed === 'CHANGED');
    const guessed = new Set(lockedGuess || []);
    const hits = observedChanged.filter((file) => guessed.has(file.name));
    const missed = observedChanged.filter((file) => !guessed.has(file.name));
    const falseAlarms = data.files.filter((file) => guessed.has(file.name) && file.observed === 'SAME');
    const untested = data.files.filter((file) => file.observed === 'NOT EXERCISED');

    resultPanel.append(chip(
      `OBSERVED ${observedChanged.length} OF ${data.files.length} FILES CHANGED`,
      observedChanged.length ? 'chip-observed' : 'chip-same',
    ));
    resultPanel.append(el('h2', null,
      observedChanged.length
        ? 'These files behaved differently on the prepared inputs.'
        : 'No file behaved differently on the prepared inputs.'));

    const lede = el('p', 'lede');
    lede.append(document.createTextNode(
      `Both versions of ${data.entry} ran on ${data.runs.length} prepared input${data.runs.length === 1 ? '' : 's'}. `,
    ));
    lede.append(el('strong', null, 'This is not complete impact coverage. '));
    lede.append(document.createTextNode(
      'It is what these inputs exercised, plus what the call graph could resolve.',
    ));
    resultPanel.append(lede);

    const score = el('div', 'scoreboard');
    score.append(el('span', 'scoreboard-label', 'You guessed'));
    score.append(el('span', 'scoreboard-value',
      guessed.size ? `${guessed.size} file${guessed.size === 1 ? '' : 's'}` : 'no file changes'));
    score.append(el('span', 'scoreboard-label', 'Observed changed'));
    score.append(el('span', 'scoreboard-value',
      `${observedChanged.length} file${observedChanged.length === 1 ? '' : 's'}`));
    score.append(el('span',
      hits.length === observedChanged.length && !falseAlarms.length ? 'verdict-note good' : 'verdict-note bad',
      `${hits.length} of your picks changed behaviour`));
    resultPanel.append(score);

    if (missed.length) {
      resultPanel.append(el('p', 'hint',
        `You did not pick ${missed.map((file) => file.name).join(', ')}, which did change behaviour.`));
    }
    if (falseAlarms.length) {
      resultPanel.append(el('p', 'hint',
        `You picked ${falseAlarms.map((file) => file.name).join(', ')}, which was entered and did not change.`));
    }
    if (untested.length) {
      resultPanel.append(el('p', 'hint',
        `Not exercised by these inputs, so no claim either way: ${untested.map((file) => file.name).join(', ')}.`));
    }

    resultPanel.append(el('h3', null, 'Static call graph next to what ran'));
    resultPanel.append(table(
      ['File', 'Static', 'Observed', 'Your guess'],
      data.files.map((file) => [
        el('span', 'mono', file.name),
        staticChip(file.static),
        observedChip(file.observed),
        guessed.has(file.name) ? 'you said it changes' : '—',
      ]),
    ));

    for (const name of data.summary.linked_but_unaffected || []) {
      const callout = el('div', 'callout');
      callout.append(el('strong', null, 'Linked but not affected. '));
      callout.append(document.createTextNode(
        `${name} is reachable from the changed function through resolved calls, and every prepared input left it behaving identically. ` +
        'Reachability is not impact.',
      ));
      resultPanel.append(callout);
    }
    for (const name of data.summary.no_call_path_but_observed_changed || []) {
      const callout = el('div', 'callout');
      callout.append(el('strong', null, 'No call path, still different. '));
      callout.append(document.createTextNode(
        `${name} has no resolved path to the changed function, and its recorded calls or returns still differ — its arguments moved. ` +
        'Static reachability cannot see that.',
      ));
      resultPanel.append(callout);
    }

    resultPanel.append(fileEvidence(data));

    resultPanel.append(el('h3', null, `Entry point ${data.entry} on each prepared input`));
    resultPanel.append(table(
      ['#', 'Input', 'Old version', 'New version'],
      data.runs.map((run) => [
        run.index + 1,
        el('span', 'mono', run.display),
        outcomeLine(run.old),
        outcomeLine(run.new),
      ]),
    ));

    resultPanel.append(metaRow(data, wallMs));
  }

  function fileEvidence(data) {
    const details = el('details', 'tested');
    details.append(el('summary', null, 'Per-file evidence: call paths, unresolved calls, first difference'));
    for (const file of data.files) {
      const block = el('div', 'file-evidence');
      const title = el('h4');
      title.append(el('span', 'mono', file.name), document.createTextNode(' '), staticChip(file.static));
      title.append(document.createTextNode(' '), observedChip(file.observed));
      block.append(title);

      const list = el('ul', 'evidence-list');
      if (file.changed_functions.length) {
        list.append(el('li', null,
          `changed here: ${file.changed_functions.map((item) => `${item.qualname} (${item.change})`).join(', ')}`));
      }
      if (file.module_level_changed) {
        list.append(el('li', null, 'module-level code differs between the two versions'));
      }
      for (const path of file.paths) {
        list.append(el('li', null, `${path.version} call path: ${path.path}`));
      }
      for (const item of file.unresolved) {
        const via = item.via ? ` (via ${item.via})` : '';
        list.append(el('li', 'unresolved',
          `${item.version} line ${item.line}: ${item.expression} — ${item.reason}${via}`));
      }
      for (const note of file.notes) list.append(el('li', null, note));
      if (file.observed === 'NOT EXERCISED') {
        list.append(el('li', null, 'no prepared input entered this file'));
      } else {
        list.append(el('li', null,
          `entered on input${file.inputs_exercised.length === 1 ? '' : 's'} ${file.inputs_exercised.join(', ')}` +
          (file.inputs_differing.length ? `; differed on ${file.inputs_differing.join(', ')}` : '; identical every time')));
      }
      if (file.first_difference) {
        const first = file.first_difference;
        list.append(el('li', null,
          `first difference on input ${file.first_difference_input ? file.first_difference_input.index : '?'}: ` +
          `old ${first.old} / new ${first.new}`));
      }
      block.append(list);
      details.append(block);
    }
    return details;
  }

  function metaRow(data, wallMs) {
    const meta = el('div', 'meta');
    const items = [
      `${data.files.length} files`,
      `${data.runs.length} prepared inputs`,
      `${data.summary.changed_functions} changed functions`,
      data.elapsed_ms === undefined ? null : `${data.elapsed_ms} ms analysis`,
      wallMs === undefined ? null : `${(wallMs / 1000).toFixed(1)} s wall clock`,
    ];
    if (data.runtime && data.runtime.python) items.push(`Python ${data.runtime.python} (Pyodide, WASM)`);
    for (const item of items) if (item) meta.append(el('span', null, item));
    meta.append(el('span', null, 'prepared inputs only — not complete impact coverage'));
    return meta;
  }

  /* Impact is the second tab; the first is the default view. */
  selectView('compare');
})();
