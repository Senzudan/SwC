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
      fixedInputs: [[-1]],
      explanation: 'The old version returns negative numbers unchanged, while the new version replaces them with zero. The engine shows a negative input where those results differ.'
    },
    unique: {
      label: 'Keep unique order',
      old: 'def f(items: list[int]):\n    return list(dict.fromkeys(items))\n',
      new: 'def f(items: list[int]):\n    return sorted(set(items))\n',
      functionName: 'f',
      intent: 'Remove duplicates while preserving the first-seen order.',
      fixedInputs: [[[2, 1]]],
      explanation: 'The old version keeps the items in their original order, while the new version sorts the unique values. An unsorted list makes the output difference visible.'
    },
    mutation: {
      label: 'Avoid input mutation',
      old: 'def f(items: list[int]):\n    items.sort()\n    return items\n',
      new: 'def f(items: list[int]):\n    return sorted(items)\n',
      functionName: 'f',
      intent: "Return sorted values without changing the caller's list.",
      explanation: 'Both return a sorted list, but sort() changes its input while sorted() returns a new list. The comparison also checks whether the argument changed.',
    },
    noneFalsy: {
      label: '== None vs a falsy check',
      old: "def f(value: int):\n    if value == None:\n        return 'missing'\n    return 'value'\n",
      new: "def f(value: int):\n    if not value:\n        return 'missing'\n    return 'value'\n",
      functionName: 'f',
      intent: 'Treat only None as missing.',
      fixedInputs: [[0]],
      explanation: 'Checking for None matches only the missing value, while a falsy check also matches 0 and other empty values. The shown input demonstrates where the results differ.',
    },
    dictGet: {
      label: 'dict[key] vs .get()',
      old: 'def f(data: dict[str, int], key: str):\n    return data[key]\n',
      new: 'def f(data: dict[str, int], key: str):\n    return data.get(key)\n',
      functionName: 'f',
      intent: 'Return None when a key is missing.',
      fixedInputs: [[{ answer: 42 }, 'missing']],
      explanation: 'Indexing a missing key raises KeyError, while .get() returns None by default. The shown input demonstrates the exception-versus-value difference.',
    },
    division: {
      label: '/ vs //',
      old: 'def f(value: int):\n    return value / 2\n',
      new: 'def f(value: int):\n    return value // 2\n',
      functionName: 'f',
      intent: 'Divide by two and keep a fractional result.',
      fixedInputs: [[1]],
      explanation: 'A single slash divides to a floating-point result, while a double slash floors to an integer here. Odd and negative values can make the numeric difference especially visible.',
    },
    slice: {
      label: 'Slice off-by-one',
      old: 'def f(items: list[int]):\n    return items[:-1]\n',
      new: 'def f(items: list[int]):\n    return items[:]\n',
      functionName: 'f',
      intent: 'Return a copy of the full list.',
      fixedInputs: [[ [1] ]],
      explanation: 'The old slice drops the last item, while the new slice keeps every item. A one-item list makes the off-by-one difference obvious.',
    },
    sort: {
      label: 'sort() vs sorted()',
      old: 'def f(items: list[int]):\n    items.sort()\n    return items\n',
      new: 'def f(items: list[int]):\n    return sorted(items)\n',
      functionName: 'f',
      intent: 'Return sorted values without changing the caller list.',
      fixedInputs: [[[2, 1]]],
      explanation: 'Both return a sorted list, but sort() changes its input while sorted() returns a new list. The comparison also checks whether the argument changed.',
    },
    copy: {
      label: 'Shallow vs deep copy',
      old: 'import copy\ndef f(items: list[list[int]]):\n    result = copy.copy(items)\n    result[0].append(2)\n    return result\n',
      new: 'import copy\ndef f(items: list[list[int]]):\n    result = copy.deepcopy(items)\n    result[0].append(2)\n    return result\n',
      functionName: 'f',
      intent: 'Change a nested item without changing the caller data.',
      fixedInputs: [[[[1]]]],
      explanation: 'A shallow copy shares inner lists with the original, so the append changes the input too. A deep copy makes its own inner lists and leaves the input alone.',
    },
    copySame: {
      label: 'Shallow vs deep copy, same output',
      old: 'import copy\ndef f(items: list[list[int]]):\n    return copy.copy(items)\n',
      new: 'import copy\ndef f(items: list[list[int]]):\n    return copy.deepcopy(items)\n',
      functionName: 'f',
      intent: 'Compare nested copy results without editing them.',
      fixedInputs: [[[[1]]]],
      explanation: 'Both copies contain the same nested values when nothing is edited. A shallow copy can still share inner lists if later code changes them.',
    },
    setOrder: {
      label: 'set() can lose order',
      old: 'def f(items: list[int]):\n    return list(dict.fromkeys(items))\n',
      new: 'def f(items: list[int]):\n    return list(set(items))\n',
      functionName: 'f',
      intent: 'Remove duplicates while keeping first-seen order.',
      fixedInputs: [[[2, 1]]],
      explanation: 'dict.fromkeys keeps the first-seen order, while a set does not promise that order. The engine reports a difference only when its tested input actually shows one.',
    },
    widerExcept: {
      label: 'A wider except clause',
      old: 'def f(value):\n    try:\n        return value + 1\n    except ValueError:\n        return 0\n',
      new: 'def f(value):\n    try:\n        return value + 1\n    except Exception:\n        return 0\n',
      functionName: 'f',
      intent: 'Show how a wider handler changes a TypeError into a return value.',
      fixedInputs: [['x']],
      explanation: 'The wider handler catches TypeError as well as ValueError, so it can turn an error into a return value. The shown non-number input demonstrates that difference.',
    },
    sameExcept: {
      label: 'A wider except clause, no error raised',
      old: 'def f(value: int):\n    try:\n        return value + 1\n    except ValueError:\n        return 0\n',
      new: 'def f(value: int):\n    try:\n        return value + 1\n    except Exception:\n        return 0\n',
      functionName: 'f',
      intent: 'Show when widening an exception handler changes nothing.',
      fixedInputs: [[1]],
      explanation: 'The wider handler matters only if an exception happens, and these tested integers do not raise one. Both versions returned the same results for the inputs tried, which does not prove they always behave the same.',
    },
  };

  const RUN_TIMEOUT_MS = 6000;
  const ENGINE_BUDGET_MS = 4500;
  const SEED = 20250617;
  const MAX_EXAMPLES = 20;
  const WORKER_URL = '/worker.js';
  const CHALLENGE_KEYS = [
    'noneFalsy', 'dictGet', 'division', 'slice', 'sort', 'copySame', 'setOrder', 'sameExcept',
  ];

  const oldCode = document.getElementById('old-code');
  const newCode = document.getElementById('new-code');
  const functionName = document.getElementById('function-name');
  const intent = document.getElementById('intent');
  const exampleSelect = document.getElementById('example');
  const runButton = document.getElementById('run');
  const challengeAction = document.getElementById('challenge-action');
  const challengeStatus = document.getElementById('challenge-status');
  const copyChallengeButton = document.getElementById('copy-challenge-result');
  const challengeCopyStatus = document.getElementById('challenge-copy-status');
  const challengeOldCode = document.getElementById('challenge-old-code');
  const challengeNewCode = document.getElementById('challenge-new-code');
  const challengeProgress = document.getElementById('challenge-progress');
  const challengeProgressLabel = document.getElementById('challenge-progress-label');
  const challengeScore = document.getElementById('challenge-score');
  const guessSameButton = document.getElementById('guess-same');
  const guessDifferentButton = document.getElementById('guess-different');
  const guessActions = document.getElementById('guess-actions');
  let challengePaused = false;
  const notice = document.getElementById('notice');
  const resultPanel = document.getElementById('result');

  let lockedGuess = null;
  let lockedFingerprint = null;
  let busy = false;
  let challenge = null;
  let challengeRound = 0;
  let challengeCorrect = 0;
  let challengeText = '';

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
    runButton.disabled = false;
    clearResult();
    notice.textContent = message || '';
  }

  /* ------------------------------------------------------------------- flow */

  for (const field of [oldCode, newCode, functionName]) {
    field.addEventListener('input', () => {
      if (lockedGuess || !resultPanel.hidden) {
        if (challenge && !challengePaused) {
          challenge.answers = challenge.answers.filter((answer) => answer.round !== challengeRound);
          challenge.correct = challenge.answers.filter((answer) => answer.scored && answer.matched).length;
          challengeCorrect = challenge.correct;
          updateChallengeProgress();
        }
        resetGuess('The code changed, so your guess and any previous result were cleared.');
      }
    });
  }

  function applyExample(key) {
    const example = EXAMPLES[key];
    if (!example) return;
    exampleSelect.value = key;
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
  for (const key of CHALLENGE_KEYS) {
    if (!exampleSelect.querySelector(`option[value="${key}"]`)) {
      const option = document.createElement('option');
      option.value = key;
      option.textContent = EXAMPLES[key].label;
      exampleSelect.append(option);
    }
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

  function updateChallengeProgress() {
    const scored = challenge ? challenge.answers.filter((answer) => answer.scored).length : 0;
    challengeProgress.value = challenge ? challengeRound + 1 : CHALLENGE_KEYS.length;
    challengeProgressLabel.textContent = challenge
      ? `Change ${challengeRound + 1} of ${CHALLENGE_KEYS.length}`
      : 'Challenge complete';
    challengeScore.textContent = challenge
      ? `${challengeCorrect} / ${scored} correct`
      : challengeScore.textContent;
  }

  function showChallengeExample(key) {
    const example = EXAMPLES[key];
    if (!example) return;
    challengeOldCode.textContent = example.old.trimEnd();
    challengeNewCode.textContent = example.new.trimEnd();
    oldCode.value = example.old;
    newCode.value = example.new;
    functionName.value = example.functionName;
    intent.value = example.intent;
    exampleSelect.value = key;
  }

  function loadChallengeRound() {
    const key = CHALLENGE_KEYS[challengeRound];
    applyExample(key);
    showChallengeExample(key);
    for (const radio of document.querySelectorAll('input[name="guess"]')) radio.checked = false;
    challengeStatus.textContent = `Make your prediction for change ${challengeRound + 1}.`;
    challengeAction.hidden = true;
    challengeAction.textContent = challengeRound === CHALLENGE_KEYS.length - 1 ? 'See your score' : 'Next change';
    copyChallengeButton.hidden = true;
    challengeCopyStatus.textContent = '';
    guessSameButton.disabled = false;
    guessDifferentButton.disabled = false;
    updateChallengeProgress();
  }

  function startChallenge() {
    if (challenge) return;
    challenge = { answers: [], correct: 0 };
    challengeRound = 0;
    challengeCorrect = 0;
    challengeText = '';
    challengePaused = false;
    exampleSelect.disabled = true;
    challengeScore.textContent = '0 / 0 correct';
    loadChallengeRound();
  }

  function recordChallengeAnswer(verdict, matched) {
    if (!challenge || challengePaused || challenge.answers.some((answer) => answer.round === challengeRound)) return;
    const example = EXAMPLES[CHALLENGE_KEYS[challengeRound]];
    const guess = lockedGuess;
    const scored = verdict !== 'NOT TESTED' && matched !== null;
    const correct = scored && matched;
    if (correct) challenge.correct += 1;
    challenge.answers.push({
      round: challengeRound,
      label: example.label,
      guess,
      verdict,
      matched: Boolean(correct),
      scored,
    });
    challengeCorrect = challenge.correct;
    challengeStatus.textContent = scored
      ? (correct ? 'Your prediction was right. Both versions have run.' : 'Your prediction was off. Both versions have run.')
      : 'This change was not scored because it could not be tested.';
    challengeAction.textContent = challengeRound === CHALLENGE_KEYS.length - 1
      ? 'See your score'
      : 'Next change';
    challengeAction.hidden = false;
    guessSameButton.disabled = true;
    guessDifferentButton.disabled = true;
    updateChallengeProgress();
  }

  challengeAction.addEventListener('click', () => {
    if (!challenge) {
      startChallenge();
      return;
    }
    if (!challenge.answers.some((answer) => answer.round === challengeRound)) {
      challengeStatus.textContent = 'Make a prediction and run both versions before moving on.';
      return;
    }
    if (challengeRound < CHALLENGE_KEYS.length - 1) {
      challengeRound += 1;
      loadChallengeRound();
      return;
    }
    const scored = challenge.answers.filter((answer) => answer.scored).length;
    challengeText = [
      `Challenge score: ${challengeCorrect}/${scored} scored`,
      ...challenge.answers.map((answer, index) =>
        `${index + 1}. ${answer.label}: guess ${answer.guess}; observed ${answer.verdict}; ${answer.scored ? (answer.matched ? 'correct' : 'incorrect') : 'not scored'}`),
    ].join('\\n');
    challengeStatus.textContent = `You got ${challengeCorrect} of ${scored} scored predictions right.`;
    challengeScore.textContent = `${challengeCorrect} / ${scored} correct`;
    challengeProgress.value = CHALLENGE_KEYS.length;
    challengeProgressLabel.textContent = 'Challenge complete';
    challengeAction.textContent = 'Try all eight again';
    exampleSelect.disabled = false;
    challenge = null;
    copyChallengeButton.hidden = false;
  });

  function useVisualGuess(value) {
    const radio = document.querySelector(`input[name="guess"][value="${value}"]`);
    if (!radio || busy) return;
    radio.checked = true;
    radio.dispatchEvent(new Event('change', { bubbles: true }));
    guessSameButton.disabled = true;
    guessDifferentButton.disabled = true;
    runButton.click();
  }

  guessSameButton.addEventListener('click', () => useVisualGuess('same behaviour'));
  guessDifferentButton.addEventListener('click', () => useVisualGuess('different'));

  copyChallengeButton.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(challengeText);
      challengeCopyStatus.textContent = 'Challenge result copied.';
    } catch (error) {
      challengeCopyStatus.textContent = 'Copy is unavailable in this browser.';
    }
  });

  runButton.addEventListener('click', async () => {
    if (busy) return;
    if (!lockedGuess || lockedFingerprint !== fingerprint()) {
      const selected = document.querySelector('input[name="guess"]:checked');
      if (!selected) {
        notice.textContent = 'Choose same behaviour or different first.';
        return;
      }
      lockedGuess = selected.value;
      lockedFingerprint = fingerprint();
    }
    if (lockedFingerprint !== fingerprint()) {
      resetGuess('Your guess was cleared because the code changed. Choose a new guess and run again.');
      return;
    }
    busy = true;
    runButton.disabled = true;
    guessSameButton.disabled = true;
    guessDifferentButton.disabled = true;
    clearResult();
    notice.textContent = 'Starting a clean Python runtime…';

    const started = performance.now();
    const result = await runInSandbox(
      {
        type: 'run',
        old: oldCode.value,
        new: newCode.value,
        function_name: functionName.value.trim(),
        fixed_inputs: EXAMPLES[exampleSelect.value]
          ? (EXAMPLES[exampleSelect.value].fixedInputs || [])
          : [],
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
    runButton.disabled = false;
    if (!challenge || challengePaused) {
      guessSameButton.disabled = false;
      guessDifferentButton.disabled = false;
    }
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
    const matched = guessMatch(verdict);
    const accessibleVerdict = el('span', 'chip sr-only', verdict);
    resultPanel.append(accessibleVerdict);

    if (verdict === 'DIFFERENT') {
      const input = (result.display && result.display.input)
        || formatInput(result.smallest_differing_input);
      const oldText = (result.display && result.display.old) || outcomeLines(result.old).join('\\n');
      const newText = (result.display && result.display.new) || outcomeLines(result.new).join('\\n');
      const firstLine = (value) => String(value).split('\\n')[0].replace(/^returned /, '');
      const before = firstLine(oldText);
      const after = firstLine(newText);
      const response = matched === null
        ? 'This run could not be scored.'
        : matched ? 'You were right.' : 'Your guess was off.';
      resultPanel.append(el('h2', 'result-lead', `${input}: before ${before}, after ${after}. ${response}`));
      resultPanel.append(el('p', 'result-subline',
        'Both versions ran on the same inputs. The example below is a reproduction of the difference.'));
    } else if (verdict === 'NO DIFFERENCE FOUND') {
      resultPanel.append(el('h2', 'result-lead',
        `No difference found in ${result.inputs_tried || 0} tested inputs.`));
      resultPanel.append(el('p', 'result-caveat',
        "No difference found is not proof they're the same."));
      resultPanel.append(el('p', 'result-subline',
        'The inputs tried produced the same outcomes. A difference on an untried input would not show up here.'));
    } else {
      resultPanel.append(el('h2', 'result-lead', 'We could not test this change.'));
      resultPanel.append(el('p', 'result-subline', result.reason || 'The comparison could not be completed.'));
    }

    const details = el('details', 'result-details');
    details.append(el('summary', null, 'Details'));
    const content = el('div', 'result-detail-content');
    if (result.terminated) content.append(el('p', null, 'The worker was terminated.'));
    if (verdict === 'DIFFERENT') {
      const input = (result.display && result.display.input) || formatInput(result.smallest_differing_input);
      const sides = el('div', 'evidence-grid');
      sides.append(card('Before', outcomeLines(result.old, result.display && result.display.old)));
      sides.append(card('After', outcomeLines(result.new, result.display && result.display.new)));
      content.append(card('Input that showed the difference', [input]));
      content.append(sides);
    } else if (verdict === 'NO DIFFERENCE FOUND') {
      content.append(el('p', null, 'This is not proof of equivalence. No difference was found among the inputs tried.'));
    } else {
      content.append(el('p', null,
        'Unknown is not the same as safe. A run that could not be completed does not tell you whether the change behaves the same or differently.'));
    }

    const selectedExample = EXAMPLES[exampleSelect.value] || null;
    const explanation = selectedExample
      ? selectedExample.explanation
      : 'Both functions ran on the same inputs. This result describes only what those tests observed, not every possible behavior.';
    content.append(el('p', 'plain-explanation', explanation));
    content.append(observedFlags(result));

    if (!challenge || challengePaused) {
      const score = el('div', 'scoreboard');
      score.append(el('span', 'scoreboard-label', 'You guessed'));
      score.append(el('span', 'scoreboard-value', lockedGuess || 'nothing'));
      score.append(el('span', 'scoreboard-label', 'Observed'));
      score.append(el('span', 'scoreboard-value', observedLabel(verdict)));
      score.append(el('span', matched === null ? 'verdict-note' : matched ? 'verdict-note good' : 'verdict-note bad',
        matched === null ? 'no verdict to compare with' : matched ? 'your guess matched' : 'your guess did not match'));
      content.append(score);
    } else {
      recordChallengeAnswer(verdict, matched);
      content.append(el('p', 'scoreboard-value',
        matched === null ? 'This prediction was not scored.' : matched ? 'your guess matched' : 'your guess did not match'));
    }

    if (verdict === 'DIFFERENT' && result.tested_inputs && result.tested_inputs.length > 1) {
      content.append(testedDetails(result));
    } else if (verdict === 'NO DIFFERENCE FOUND') {
      content.append(testedDetails(result));
    }
    content.append(metaRow(result));
    details.append(content);
    resultPanel.append(details);
  }

  function observedFlags(result) {
    const panel = el('section', 'observed-flags');
    panel.append(el('h3', null, 'What the run observed'));
    if (result.verdict === 'NOT TESTED') {
      panel.append(el('p', null, 'Not tested: no observed behavior flags are available.'));
      return panel;
    }
    if (result.verdict !== 'DIFFERENT') {
      panel.append(el('p', null, `nothing found in ${result.inputs_tried || 0} inputs`));
      panel.append(el('p', 'hint', 'This is not proof of equivalence or safety.'));
      return panel;
    }

    const oldResult = result.old || {};
    const newResult = result.new || {};
    const input = (result.display && result.display.input) || formatInput(result.smallest_differing_input);
    const flags = [];
    if (oldResult.status !== 'exception' && newResult.status === 'exception') {
      flags.push(['New exception', `${input}: old ${oldResult.status || 'unknown'}; new raised ${newResult.type || 'an exception'}.`]);
    }
    if (oldResult.status === 'exception' && newResult.status !== 'exception') {
      flags.push(['Exception removed', `${input}: old raised ${oldResult.type || 'an exception'}; new ${newResult.status || 'unknown'}.`]);
    }
    if (oldResult.status === 'value' && newResult.status === 'value'
      && oldResult.return_type && newResult.return_type
      && oldResult.return_type !== newResult.return_type) {
      flags.push(['Return type changed', `${input}: old ${oldResult.return_type}; new ${newResult.return_type}.`]);
    }
    if (typeof oldResult.mutated === 'boolean' && typeof newResult.mutated === 'boolean'
      && oldResult.mutated !== newResult.mutated) {
      flags.push(['Mutation changed', `${input}: old input ${oldResult.mutated ? 'changed' : 'unchanged'}; new input ${newResult.mutated ? 'changed' : 'unchanged'}.`]);
    }
    const oldValue = oldResult.value_repr === undefined ? JSON.stringify(oldResult.value) : oldResult.value_repr;
    const newValue = newResult.value_repr === undefined ? JSON.stringify(newResult.value) : newResult.value_repr;
    if ((oldResult.status === 'value' && newResult.status === 'value'
      && (oldValue !== newValue || oldResult.stdout !== newResult.stdout))
      || (oldResult.status === 'exception' && newResult.status === 'exception'
        && (oldResult.type !== newResult.type || oldResult.message !== newResult.message
          || oldResult.stdout !== newResult.stdout))) {
      flags.push(['Output changed', `${input}: old ${outcomeLines(oldResult, result.display && result.display.old).join('; ')}; new ${outcomeLines(newResult, result.display && result.display.new).join('; ')}.`]);
    }
    if (!flags.length) {
      panel.append(el('p', null, `nothing found in ${result.inputs_tried || 0} inputs`));
      panel.append(el('p', 'hint', 'A difference was observed, but none of these specific flags explains it.'));
      return panel;
    }
    const list = el('ul', 'observed-flag-list');
    for (const [label, evidence] of flags) {
      const item = el('li');
      item.append(el('strong', null, `${label}: `), document.createTextNode(evidence));
      list.append(item);
    }
    panel.append(list);
    return panel;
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
    details.append(el('summary', null, `${inputs.length} inputs checked and how they were chosen`));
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
    if (result.inputs_tried !== undefined) items.push(`${result.inputs_tried} inputs checked`);
    if (result.seed !== undefined) items.push(`seed ${result.seed}`);
    if (result.evaluations !== undefined) items.push(`${result.evaluations} evaluations`);
    if (result.wall_ms !== undefined) items.push(`${(result.wall_ms / 1000).toFixed(1)} s elapsed`);
    const runtime = result.sandbox && result.sandbox.runtime;
    if (runtime) items.push(`Python ${runtime.python} (Pyodide, WASM)`);
    const probe = result.sandbox && result.sandbox.network_probe;
    if (probe) {
      items.push(probe.leaked && probe.leaked.length
        ? `network probes that got through: ${probe.leaked.length}`
        : `network blocked (${probe.checked} probes)`);
    }
    for (const item of items) meta.append(el('span', null, item));
    if (result.seed !== undefined) items.unshift(`seed ${result.seed}`);
    if (result.evaluations !== undefined) items.push(`${result.evaluations} evaluations`);
    if (probe && probe.leaked && probe.leaked.length) {
      meta.append(el('span', 'meta-alarm', 'sandbox network lockdown reported a leak — treat this result as untrusted'));
    }
    for (const item of items) {
      if (item && !Array.from(meta.children).some((child) => child.textContent === item)) {
        /* The items above are source metadata, not verdicts or guarantees. */
      }
    }
    return meta;
  }

  window.swcMoveComparisonUI = (viewName) => {
    const suffix = viewName === 'compare' ? 'compare' : 'challenge';
    const guessMount = document.getElementById(`${suffix === 'compare' ? 'paste' : 'challenge'}-guess-mount`);
    const outputMount = document.getElementById(`${suffix === 'compare' ? 'paste' : 'challenge'}-output`);
    if (guessMount) guessMount.append(guessActions);
    if (outputMount) outputMount.append(notice, resultPanel);
  };

  window.swcChallenge = {
    activate() {
      challengePaused = false;
      if (!challenge) startChallenge();
      else {
        exampleSelect.disabled = true;
        showChallengeExample(CHALLENGE_KEYS[challengeRound]);
        const alreadyAnswered = challenge.answers.some((answer) => answer.round === challengeRound);
        challengeAction.hidden = !alreadyAnswered;
        challengeAction.textContent = challengeRound === CHALLENGE_KEYS.length - 1
          ? 'See your score' : 'Next change';
        guessSameButton.disabled = alreadyAnswered;
        guessDifferentButton.disabled = alreadyAnswered;
      }
      window.swcMoveComparisonUI('challenge');
      updateChallengeProgress();
    },
    pause() {
      challengePaused = true;
      exampleSelect.disabled = false;
      challengeAction.hidden = true;
      window.swcMoveComparisonUI('compare');
    },
    start() {
      if (!challenge) startChallenge();
      this.activate();
    },
  };

  window.swcMoveComparisonUI('challenge');
  startChallenge();
})();
