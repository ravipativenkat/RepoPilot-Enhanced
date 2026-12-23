(() => {
  const viewNames = new Set(['overview', 'security', 'team']);
  const panelButtons = Array.from(document.querySelectorAll('[data-panel]'));
  const panels = Array.from(document.querySelectorAll('[data-view]'));

  function showPanel(name) {
    if (!viewNames.has(name)) return;
    for (const panel of panels) panel.hidden = panel.dataset.view !== name;
    for (const button of panelButtons) {
      const selected = button.dataset.panel === name;
      button.classList.toggle('is-active', selected);
      button.setAttribute('aria-pressed', String(selected));
      if (button.getAttribute('role') === 'tab') button.setAttribute('aria-selected', String(selected));
    }
  }

  for (const button of panelButtons) {
    button.addEventListener('click', () => showPanel(button.dataset.panel));
  }

  for (const toggle of document.querySelectorAll('.finding-toggle')) {
    toggle.addEventListener('click', () => {
      const expanded = toggle.getAttribute('aria-expanded') === 'true';
      toggle.setAttribute('aria-expanded', String(!expanded));
      const detail = toggle.nextElementSibling;
      if (detail instanceof HTMLElement) detail.hidden = expanded;
    });
  }

  const scanButton = document.querySelector('#run-scan');
  const scanStatus = document.querySelector('#scan-status');
  scanButton?.addEventListener('click', () => {
    if (scanStatus) scanStatus.textContent = 'Sample scan complete · No files were read · 3 example findings';
    scanButton.innerHTML = '<span aria-hidden="true">✓</span> Sample scan complete';
    window.setTimeout(() => {
      scanButton.innerHTML = '<span aria-hidden="true">↻</span> Run sample scan';
    }, 2200);
  });
})();
