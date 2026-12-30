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
    challenge: document.getElementById('tab-challenge'),
    compare: document.getElementById('tab-compare'),
    impact: document.getElementById('tab-impact'),
  };
  const panels = {
    challenge: document.getElementById('view-challenge'),
    compare: document.getElementById('view-compare'),
    impact: document.getElementById('view-impact'),
  };

  const exampleSelect = document.getElementById('impact-example');
  const exampleNote = document.getElementById('impact-note');
  const fileFieldset = document.getElementById('impact-files');
  const runButton = document.getElementById('impact-run');
  const notice = document.getElementById('impact-notice');
  const resultPanel = document.getElementById('impact-result');

  const requestedProject = new URLSearchParams(window.location.search).get('project');
  let bundlePromise = null;
  let current = null;
  let lockedGuess = null;
  let lockedFingerprint = null;
  let busy = false;

  /* ------------------------------------------------------------------ tabs */

  function selectView(name, options = {}) {
    for (const key of Object.keys(tabs)) {
      const active = key === name;
      tabs[key].setAttribute('aria-selected', String(active));
      tabs[key].tabIndex = active ? 0 : -1;
      tabs[key].classList.toggle('tab-active', active);
      panels[key].hidden = !active;
    }
    if (name === 'challenge') {
      if (window.swcChallenge) window.swcChallenge.activate();
    } else {
      if (window.swcChallenge) window.swcChallenge.pause();
    }
    if (name === 'impact') ensureBundle();
    if (options.focus) tabs[name].focus();
  }

  function handleTabKeydown(event) {
    const currentKey = Object.keys(tabs).find((key) => tabs[key] === event.currentTarget);
    if (!currentKey) return;
    const order = Object.keys(tabs);
    const currentIndex = order.indexOf(currentKey);
    let nextIndex = currentIndex;
    if (event.key === 'ArrowRight' || event.key === 'ArrowDown') {
      nextIndex = (currentIndex + 1) % order.length;
    } else if (event.key === 'ArrowLeft' || event.key === 'ArrowUp') {
      nextIndex = (currentIndex - 1 + order.length) % order.length;
    } else if (event.key === 'Home') {
      nextIndex = 0;
    } else if (event.key === 'End') {
      nextIndex = order.length - 1;
    } else {
      return;
    }
    event.preventDefault();
    selectView(order[nextIndex], { focus: true });
  }

  for (const key of Object.keys(tabs)) {
    tabs[key].addEventListener('click', () => selectView(key));
    tabs[key].addEventListener('keydown', handleTabKeydown);
  }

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

  function table(headers, rows, className = '') {
    const element = el('table', className ? 'inputs ' + className : 'inputs');
    const head = el('tr');
    for (const header of headers) head.append(el('th', null, header));
    const thead = el('thead');
    thead.append(head);
    element.append(thead);
    const body = el('tbody');
    for (const cells of rows) {
      const row = el('tr');
      for (const [index, cell] of cells.entries()) {
        const td = el('td');
        td.dataset.label = headers[index] || '';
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
    const requested = examples.find((example) => example.key === requestedProject);
    applyExample(requested || examples[0]);
    if (requestedProject && !requested) {
      notice.textContent = 'The requested project is not available. Showing the first prepared project instead.';
    }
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
    runButton.disabled = !current;
    resultPanel.hidden = true;
    resultPanel.replaceChildren();
    notice.textContent = message || '';
  }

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
      lockedGuess = selectedFiles();
      lockedFingerprint = fingerprint();
    }
    if (lockedFingerprint !== fingerprint()) {
      resetImpact('Your guess was cleared because the selection changed. Choose again and run.');
      return;
    }
    busy = true;
    runButton.disabled = true;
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
      resultPanel.append(el('span', 'chip sr-only', 'NOT TESTED'));
      resultPanel.append(el('h2', 'project-lead', 'We could not test this project.'));
      resultPanel.append(el('p', 'project-table-note', outcome.reason));
      if (outcome.terminated) resultPanel.append(el('p', 'project-table-note', 'The worker was terminated.'));
      resultPanel.append(el('p', 'project-table-note',
        'Nothing is known about which files changed. Unknown is not the same as unaffected.'));
      return;
    }

    const data = outcome.impact;
    const observedChanged = data.files.filter((file) => file.observed === 'CHANGED');
    const guessed = new Set(lockedGuess || []);
    const hits = observedChanged.filter((file) => guessed.has(file.name));
    const missed = observedChanged.filter((file) => !guessed.has(file.name));
    const falseAlarms = data.files.filter((file) => guessed.has(file.name) && file.observed === 'SAME');
    const untested = data.files.filter((file) => file.observed === 'NOT EXERCISED');
    const noPath = data.summary.no_call_path_but_observed_changed || [];
    const linkedSame = data.summary.linked_but_unaffected || [];

    resultPanel.append(el('span', 'chip sr-only',
      `OBSERVED ${observedChanged.length} OF ${data.files.length} FILES CHANGED`));

    if (noPath.length) {
      resultPanel.append(el('h2', 'project-lead',
        'This file had no link to the change. It changed anyway.'));
      resultPanel.append(el('p', 'project-table-note', noPath.join(', ')));
    } else {
      resultPanel.append(el('h2', 'project-lead',
        observedChanged.length
          ? 'These files changed when the project ran.'
          : 'No file changed on the prepared inputs.'));
    }
    resultPanel.append(el('p', 'project-table-note',
      `Observed changed: ${observedChanged.length} of ${data.files.length} files. Both versions ran on ${data.runs.length} prepared inputs.`));

    const summary = el('div', 'scoreboard');
    summary.append(el('span', 'scoreboard-label', 'Your prediction'));
    summary.append(el('span', 'scoreboard-value',
      guessed.size ? `${guessed.size} files` : 'No files selected'));
    summary.append(el('span', 'verdict-note',
      `${hits.length} of ${observedChanged.length} changed files predicted`));
    resultPanel.append(summary);

    const details = el('details', 'result-details');
    details.append(el('summary', null, 'Details'));
    const content = el('div', 'result-detail-content');
    content.append(el('h3', null, 'File impact'));
    content.append(table(
      ['File', 'Linked?', 'Changed when run?'],
      data.files.map((file) => [
        el('span', 'mono', file.name),
        file.static === 'CHANGED' ? 'Changed here'
          : file.static === 'LINKED' ? 'Yes'
            : file.static === 'UNKNOWN' ? 'Unknown' : 'No',
        file.observed === 'CHANGED' ? 'Yes'
          : file.observed === 'SAME' ? 'No' : 'Not exercised',
      ]),
      'file-summary-table',
    ));

    if (linkedSame.length) {
      const callout = el('p', 'callout');
      callout.append(el('strong', null, 'A linked file can still behave the same. '));
      callout.append(document.createTextNode(
        `${linkedSame.join(', ')} was reachable through resolved calls, but the prepared runs observed no change. Reachability is not impact.`,
      ));
      content.append(callout);
    }
    if (noPath.length) {
      const callout = el('p', 'callout');
      callout.append(el('strong', null, 'No call path, still different. '));
      callout.append(document.createTextNode(
        `${noPath.join(', ')} changed in the recorded runs even though no resolved call path linked it to the source change.`,
      ));
      content.append(callout);
    }
    if (missed.length) content.append(el('p', 'project-table-note',
      `You did not select ${missed.map((file) => file.name).join(', ')}, which did change when run.`));
    if (falseAlarms.length) content.append(el('p', 'project-table-note',
      `You selected ${falseAlarms.map((file) => file.name).join(', ')}, which was entered and did not change.`));
    if (untested.length) content.append(el('p', 'project-table-note',
      `Not exercised by these inputs: ${untested.map((file) => file.name).join(', ')}.`));

    content.append(fileEvidence(data));
    content.append(el('h3', null, `Entry point ${data.entry} on each prepared input`));
    content.append(table(
      ['#', 'Input', 'Before', 'After'],
      data.runs.map((run) => [
        run.index + 1,
        el('span', 'mono', run.display),
        outcomeLine(run.old),
        outcomeLine(run.new),
      ]),
    ));
    content.append(metaRow(data, wallMs));
    details.append(content);
    resultPanel.append(details);
  }

  function fileEvidence(data) {
    const section = el('section', 'file-evidence-list');
    section.append(el('h3', null, 'Per-file evidence'));
    for (const file of data.files) {
      const block = el('div', 'file-evidence');
      block.append(el('h4', null, file.name));
      const semanticLabels = el('span', 'sr-only');
      semanticLabels.append(staticChip(file.static), observedChip(file.observed));
      block.append(semanticLabels);
      const list = el('ul', 'evidence-list');
      list.append(el('li', null, `Static: ${file.static}; observed: ${file.observed}`));
      if (file.changed_functions.length) {
        list.append(el('li', null,
          `changed here: ${file.changed_functions.map((item) => `${item.qualname} (${item.change})`).join(', ')}`));
      }
      if (file.module_level_changed) list.append(el('li', null, 'module-level code differs between the two versions'));
      for (const path of file.paths) list.append(el('li', null, `${path.version} call path: ${path.path}`));
      for (const item of file.unresolved) {
        const via = item.via ? ` (via ${item.via})` : '';
        list.append(el('li', null,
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
          `first difference on input ${file.first_difference_input ? file.first_difference_input.index : '?'}: old ${first.old} / new ${first.new}`));
      }
      block.append(list);
      section.append(block);
    }
    return section;
  }

  function metaRow(data, wallMs) {
    const meta = el('div', 'meta');
    const items = [
      `${data.files.length} files`,
      `${data.runs.length} prepared inputs`,
      `${data.summary.changed_functions} changed functions`,
      data.elapsed_ms === undefined ? null : `${data.elapsed_ms} ms analysis`,
      wallMs === undefined ? null : `${(wallMs / 1000).toFixed(1)} s wall clock`,
      data.runtime && data.runtime.python ? `Python ${data.runtime.python} (Pyodide, WASM)` : null,
      'prepared inputs only — not complete impact coverage',
    ];
    for (const item of items) if (item) meta.append(el('span', null, item));
    return meta;
  }

  // A case-library link can open the Whole project view on its selected example.
  // The ordinary workspace URL still opens the guided challenge first.
  selectView(requestedProject ? 'impact' : 'challenge');
})();
