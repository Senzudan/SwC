(() => {
  const $ = (id) => document.getElementById(id);
  const oldCode = $('old-code');
  const newCode = $('new-code');
  const functionName = $('function-name');
  const intent = $('intent');
  const guessRadios = [...document.querySelectorAll('input[name="guess"]')];
  const lockButton = $('lock-guess');
  const runButton = $('run');
  const aiToggle = $('ai-opt-in');
  const resultPanel = $('result');
  const notice = $('notice');
  let lockedGuess = null;
  let lastFingerprint = '';
  let examples = {};

  function clearResult() {
    resultPanel.replaceChildren();
    resultPanel.hidden = true;
    notice.textContent = '';
  }
  function codeFingerprint() {
    return JSON.stringify([oldCode.value, newCode.value, functionName.value, intent.value]);
  }
  function resetOnEdit() {
    lockedGuess = null;
    guessRadios.forEach((radio) => { radio.checked = false; });
    lastFingerprint = '';
    runButton.disabled = true;
    aiToggle.disabled = true;
    aiToggle.checked = false;
    lockButton.disabled = false;
    clearResult();
  }
  [oldCode, newCode, functionName, intent].forEach((node) => node.addEventListener('input', resetOnEdit));

  fetch('/api/examples').then((res) => res.json()).then((data) => {
    examples = data;
    Object.entries(data).forEach(([key, value]) => {
      const option = document.createElement('option');
      option.value = key;
      option.textContent = value.label;
      $('example').append(option);
    });
  }).catch(() => { notice.textContent = 'Examples could not be loaded; you can paste code instead.'; });

  $('example').addEventListener('change', () => {
    const picked = examples[$('example').value];
    if (picked) {
      oldCode.value = picked.old;
      newCode.value = picked.new;
      functionName.value = picked.function_name;
      intent.value = picked.intent;
    }
    resetOnEdit();
  });

  lockButton.addEventListener('click', () => {
    const selected = document.querySelector('input[name="guess"]:checked');
    if (!selected) {
      notice.textContent = 'Choose same behaviour or different first.';
      return;
    }
    lockedGuess = selected.value;
    lastFingerprint = codeFingerprint();
    runButton.disabled = false;
    aiToggle.disabled = false;
    lockButton.disabled = true;
    notice.textContent = 'Guess locked. Reveal the sandbox evidence when ready.';
  });

  function addText(parent, tag, text, className) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    node.textContent = text == null ? 'null' : String(text);
    parent.append(node);
    return node;
  }
  function showResult(payload) {
    clearResult();
    resultPanel.hidden = false;
    const comparison = payload.comparison || {};
    const verdict = comparison.verdict || 'NOT TESTED';
    addText(resultPanel, 'span', verdict, 'verdict');
    if (verdict === 'DIFFERENT') {
      addText(resultPanel, 'h2', 'The outputs differ.');
      const inputGrid = document.createElement('div');
      inputGrid.className = 'evidence-grid';
      const inputCard = document.createElement('div');
      inputCard.className = 'evidence actual';
      addText(inputCard, 'h3', 'Differing input');
      addText(inputCard, 'pre', JSON.stringify(comparison.smallest_differing_input, null, 2));
      inputGrid.append(inputCard);
      resultPanel.append(inputGrid);
      const sides = document.createElement('div');
      sides.className = 'evidence-grid';
      [['Old output', comparison.old], ['New output', comparison.new]].forEach(([title, value]) => {
        const card = document.createElement('div');
        card.className = 'evidence';
        addText(card, 'h3', title);
        addText(card, 'pre', JSON.stringify(value, null, 2));
        sides.append(card);
      });
      resultPanel.append(sides);
    } else if (verdict === 'NO DIFFERENCE FOUND') {
      addText(resultPanel, 'h2', `No difference found in ${comparison.inputs_tried} tries.`);
    } else {
      addText(resultPanel, 'p', comparison.reason || payload.error || 'Unsupported code or sandbox failure.');
    }

    const actual = verdict === 'DIFFERENT' ? 'different' : verdict === 'NO DIFFERENCE FOUND' ? 'same behaviour' : null;
    const row = document.createElement('div');
    row.className = 'evidence-grid actual';
    const you = document.createElement('div');
    you.className = 'evidence';
    addText(you, 'h3', 'You');
    addText(you, 'pre', lockedGuess || 'No guess locked');
    row.append(you);
    if (payload.ai) {
      const ai = document.createElement('div');
      ai.className = 'evidence';
      addText(ai, 'h3', "AI's guess");
      addText(ai, 'span', payload.ai.status || 'NOT TESTED', 'ai-status');
      if (payload.ai.prediction) {
        addText(ai, 'pre', JSON.stringify(payload.ai.prediction, null, 2));
      }
      if (payload.ai.reason) addText(ai, 'p', payload.ai.reason);
      row.append(ai);
    }
    const actualCard = document.createElement('div');
    actualCard.className = 'evidence';
    addText(actualCard, 'h3', 'What actually happened');
    addText(actualCard, 'pre', actual || 'Not tested');
    row.append(actualCard);
    resultPanel.append(row);
  }

  runButton.addEventListener('click', async () => {
    if (!lockedGuess || lastFingerprint !== codeFingerprint()) {
      notice.textContent = 'Your guess was cleared because the code changed. Lock in a new guess.';
      resetOnEdit();
      return;
    }
    runButton.disabled = true;
    lockButton.disabled = true;
    notice.textContent = 'Running both versions in isolated sandboxes…';
    try {
      const response = await fetch('/api/compare', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({
          old: oldCode.value,
          new: newCode.value,
          function_name: functionName.value,
          intent: intent.value,
          guess: lockedGuess,
          ai_requested: aiToggle.checked,
        }),
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.error || `Request failed (${response.status})`);
      notice.textContent = '';
      showResult(payload);
    } catch (error) {
      notice.textContent = `Could not complete comparison: ${error.message}`;
      runButton.disabled = false;
      lockButton.disabled = false;
    }
  });
})();
