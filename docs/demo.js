(() => {
  const repositories = [
    { name: 'RepoPilot-Enhanced', language: 'Python', description: 'No description set on GitHub.', updated: '2026-12-23', url: 'https://github.com/ravipativenkat/RepoPilot-Enhanced' },
    { name: 'seating-management-system', language: 'Python', description: 'No description set on GitHub.', updated: '2026-09-25', url: 'https://github.com/ravipativenkat/seating-management-system' },
    { name: 'pdf-rag-mobile-app', language: 'C++', description: 'AI-powered PDF question answering mobile app using Flutter, FastAPI, RAG, and Groq.', updated: '2026-09-13', url: 'https://github.com/ravipativenkat/pdf-rag-mobile-app' },
    { name: 'aivoa-complaint-system', language: 'JavaScript', description: 'AI-powered Pharmaceutical Complaint Management System using React, FastAPI, Groq LLM, and SQLite.', updated: '2026-07-26', url: 'https://github.com/ravipativenkat/aivoa-complaint-system' },
    { name: 'doc-qa-rag', language: 'Python', description: 'No description set on GitHub.', updated: '2026-07-15', url: 'https://github.com/ravipativenkat/doc-qa-rag' },
    { name: 'binance-futures-trading-bot', language: 'Python', description: 'No description set on GitHub.', updated: '2026-07-15', url: 'https://github.com/ravipativenkat/binance-futures-trading-bot' },
    { name: 'mern-employee-salary-management', language: 'JavaScript', description: 'Fullstack employee salary management application made with MySQL, Express, React, and Node.js.', updated: '2026-06-27', url: 'https://github.com/ravipativenkat/mern-employee-salary-management' },
    { name: 'paywave-wifi', language: 'HTML', description: 'QR-based WiFi access system for payments.', updated: '2026-05-05', url: 'https://github.com/ravipativenkat/paywave-wifi' },
    { name: 'KYC_Project', language: 'Apex', description: 'No description set on GitHub.', updated: '2026-04-22', url: 'https://github.com/ravipativenkat/KYC_Project' },
    { name: 'user-management-system', language: 'Java', description: 'Full Stack User Management System using Spring Boot, Angular, and Oracle DB with CRUD operations and authentication.', updated: '2026-04-14', url: 'https://github.com/ravipativenkat/user-management-system' },
    { name: 'it-helpdesk-ticket-system', language: 'HTML', description: 'No description set on GitHub.', updated: '2025-11-20', url: 'https://github.com/ravipativenkat/it-helpdesk-ticket-system' },
    { name: 'venkat', language: 'HTML', description: 'No description set on GitHub.', updated: '2024-03-06', url: 'https://github.com/ravipativenkat/venkat' },
  ];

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

  const grid = document.querySelector('#repository-grid');
  const search = document.querySelector('#repo-search');
  const emptyState = document.querySelector('#empty-repos');
  const total = document.querySelector('#repo-total');
  const count = document.querySelector('#repo-count');

  function formatDate(value) {
    return new Intl.DateTimeFormat('en', { month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC' })
      .format(new Date(`${value}T00:00:00Z`));
  }

  function createRepositoryCard(repository) {
    const card = document.createElement('article');
    card.className = 'repository-card';

    const top = document.createElement('div');
    top.className = 'repository-card-top';
    const icon = document.createElement('span');
    icon.className = 'repository-icon';
    icon.setAttribute('aria-hidden', 'true');
    icon.textContent = '⌘';
    const language = document.createElement('span');
    language.className = 'language-pill';
    language.textContent = repository.language;
    top.append(icon, language);

    const title = document.createElement('h3');
    title.textContent = repository.name;
    const description = document.createElement('p');
    description.className = 'repository-description';
    description.textContent = repository.description;

    const updated = document.createElement('p');
    updated.className = 'repository-updated';
    updated.textContent = `Updated ${formatDate(repository.updated)}`;

    const actions = document.createElement('div');
    actions.className = 'repository-actions';
    const preview = document.createElement('button');
    preview.className = 'repo-preview-button';
    preview.type = 'button';
    preview.textContent = 'Preview sample';
    preview.setAttribute('aria-label', `Preview sample workspace for ${repository.name}`);
    preview.addEventListener('click', () => selectRepository(repository));

    const github = document.createElement('a');
    github.className = 'repo-github-link';
    github.href = repository.url;
    github.target = '_blank';
    github.rel = 'noopener noreferrer';
    github.textContent = 'GitHub ↗';
    actions.append(preview, github);
    card.append(top, title, description, updated, actions);
    return card;
  }

  function renderRepositories(query = '') {
    if (!grid) return;
    const normalized = query.trim().toLowerCase();
    const matches = repositories.filter((repository) =>
      `${repository.name} ${repository.language} ${repository.description}`.toLowerCase().includes(normalized));
    grid.replaceChildren(...matches.map(createRepositoryCard));
    if (emptyState) emptyState.hidden = matches.length > 0;
    if (count) count.textContent = `${matches.length} ${matches.length === 1 ? 'project' : 'projects'}`;
  }

  function selectRepository(repository) {
    const elements = {
      title: document.querySelector('#selected-repo-title'),
      description: document.querySelector('#selected-repo-description'),
      sidebar: document.querySelector('#selected-repo-sidebar'),
      language: document.querySelector('#selected-repo-language'),
      crumb: document.querySelector('#selected-repo-crumb'),
      status: document.querySelector('#scan-status'),
      scanButton: document.querySelector('#run-scan'),
    };
    if (elements.title) elements.title.textContent = repository.name;
    if (elements.description) elements.description.textContent = repository.description;
    if (elements.sidebar) elements.sidebar.textContent = repository.name;
    if (elements.language) elements.language.textContent = repository.language;
    if (elements.crumb) elements.crumb.textContent = repository.name;
    if (elements.status) elements.status.textContent = 'Sample preview selected · no repository scan was run';
    if (elements.scanButton) elements.scanButton.innerHTML = '<span aria-hidden="true">↻</span> Run sample scan';
    document.querySelector('#demo')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  if (total) total.textContent = String(repositories.length);
  renderRepositories();
  search?.addEventListener('input', () => renderRepositories(search.value));

  const scanButton = document.querySelector('#run-scan');
  const scanStatus = document.querySelector('#scan-status');
  scanButton?.addEventListener('click', () => {
    if (scanStatus) scanStatus.textContent = 'Sample scan complete · No repository files were read · 3 example findings';
    scanButton.innerHTML = '<span aria-hidden="true">✓</span> Sample scan complete';
    window.setTimeout(() => {
      scanButton.innerHTML = '<span aria-hidden="true">↻</span> Run sample scan';
    }, 2200);
  });
})();
