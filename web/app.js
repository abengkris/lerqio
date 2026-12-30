/* lerqio UI. Vanilla JS, no dependencies. The server is the only parser. */

(() => {
  'use strict';

  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => Array.from(document.querySelectorAll(sel));

  const state = {
    projects: [],
    current: null,        // project slug
    script: '',           // last saved text
    dirty: false,
    editorRevision: 0,
    savedRevision: 0,
    renderTimer: null,
    saveTimer: null,
    renderAbort: null,
    lastStats: null,
    activeTab: 'editor',
    notes: [],
    noteCategory: null,
    noteEntry: null,
    noteSaved: '',
    noteDirty: false,
    noteRevision: 0,
    noteSavedRevision: 0,
    noteTimer: null,
  };

  let saveLoop = null;
  let saveRequested = false;
  let saveQuiet = true;
  let noteSaveLoop = null;
  let noteSaveRequested = false;
  let noteSaveQuiet = true;
  let noteLoadToken = 0;

  const NOTE_LABELS = {
    bible: 'Bible',
    characters: 'Characters',
    world: 'World',
    research: 'Research',
  };

  const els = {
    editor: $('#editor'),
    preview: $('#preview'),
    previewPane: $('#preview-pane'),
    editorPane: $('#editor-pane'),
    infoPane: $('#info-pane'),
    projectList: $('#project-list'),
    projectsEmpty: $('#projects-empty'),
    projectsPanel: $('#projects-panel'),
    title: $('#project-title'),
    saveStatus: $('#save-status'),
    saveBtn: $('#save-btn'),
    exportBtn: $('#export-btn'),
    exportMenu: $('#export-menu'),
    historyBtn: $('#history-btn'),
    notesBtn: $('#notes-btn'),
    renameBtn: $('#rename-project-btn'),
    deleteBtn: $('#delete-project-btn'),
    renameDialog: $('#rename-dialog'),
    renameForm: $('#rename-form'),
    renameTitle: $('#rename-title'),
    deleteDialog: $('#delete-dialog'),
    deleteMessage: $('#delete-message'),
    outlineList: $('#outline-list'),
    outlineEmpty: $('#outline-empty'),
    sceneList: $('#scene-list'),
    sceneCount: $('#scene-count'),
    stats: $('#stats'),
    findingList: $('#finding-list'),
    findingCount: $('#finding-count'),
    toast: $('#toast'),
    newDialog: $('#new-project-dialog'),
    newForm: $('#new-project-form'),
    historyDialog: $('#history-dialog'),
    historyList: $('#history-list'),
    historyEmpty: $('#history-empty'),
    historyPreview: $('#history-preview'),
    notesDialog: $('#notes-dialog'),
    notesList: $('#notes-list'),
    noteText: $('#note-text'),
    noteStatus: $('#note-status'),
  };

  // ---- helpers ---------------------------------------------------------

  function toast(message, ms = 2600) {
    els.toast.textContent = message;
    els.toast.hidden = false;
    clearTimeout(toast._t);
    toast._t = setTimeout(() => { els.toast.hidden = true; }, ms);
  }

  async function api(path, options = {}) {
    const opts = { ...options, headers: { ...(options.headers || {}) } };
    if (opts.body && typeof opts.body !== 'string') {
      opts.body = JSON.stringify(opts.body);
      opts.headers['Content-Type'] = 'application/json';
    }
    const res = await fetch(path, opts);
    let data = null;
    const type = res.headers.get('Content-Type') || '';
    if (type.includes('application/json')) {
      data = await res.json().catch(() => null);
    }
    if (!res.ok) {
      const message = (data && data.error) || `Request failed (${res.status})`;
      const error = new Error(message);
      error.status = res.status;
      throw error;
    }
    return data;
  }

  function setSaveStatus(text, kind = '') {
    els.saveStatus.textContent = text;
    els.saveStatus.dataset.kind = kind;
  }

  function localStorageKey(slug) {
    return `lerqio:draft:${slug}`;
  }

  function noteDraftKey(slug, category, entry) {
    return `lerqio:note-draft:${slug}:${category}:${entry}`;
  }

  function readNoteDraft(key) {
    const raw = storageGet(key);
    if (raw === null) return null;
    try {
      const data = JSON.parse(raw);
      if (data && data.v === 1 && typeof data.text === 'string') {
        return data.text;
      }
    } catch (err) {
      // Fall through and discard unrecognised draft data.
    }
    storageRemove(key);
    return null;
  }

  function writeNoteDraft(key, text) {
    storageSet(key, JSON.stringify({ v: 1, text }));
  }

  let storageWarningLogged = false;

  function warnStorageUnavailable() {
    if (storageWarningLogged) return;
    storageWarningLogged = true;
    console.warn(
      'Browser storage operation failed; local draft recovery may be unavailable.'
    );
  }

  function removeNoteDrafts(slug) {
    const prefix = `lerqio:note-draft:${slug}:`;
    try {
      const keys = [];
      for (let i = 0; i < localStorage.length; i += 1) {
        const key = localStorage.key(i);
        if (key && key.startsWith(prefix)) keys.push(key);
      }
      keys.forEach((key) => localStorage.removeItem(key));
    } catch (err) {
      warnStorageUnavailable();
    }
  }

  function storageGet(key) {
    try {
      return localStorage.getItem(key);
    } catch (err) {
      warnStorageUnavailable();
      return null;
    }
  }

  function storageSet(key, value) {
    try {
      localStorage.setItem(key, value);
    } catch (err) {
      warnStorageUnavailable();
    }
  }

  function storageRemove(key) {
    try {
      localStorage.removeItem(key);
    } catch (err) {
      warnStorageUnavailable();
    }
  }

  function updateTitle() {
    const project = state.projects.find((p) => p.slug === state.current);
    const name = project ? project.title : 'No project';
    els.title.value = name;
    document.title = project ? `${name} — lerqio` : 'lerqio — screenplay editor';
    const slug = state.current;
    els.exportHtml.href = slug ? `/api/projects/${slug}/export?format=html` : '#';
    els.exportFdx.href = slug ? `/api/projects/${slug}/export?format=fdx` : '#';
    els.exportFountain.href = slug ? `/api/projects/${slug}/export?format=fountain` : '#';
  }

  // ---- projects --------------------------------------------------------

  async function loadProjects() {
    const data = await api('/api/projects');
    state.projects = data.projects || [];
    els.projectList.innerHTML = '';
    for (const project of state.projects) {
      const li = document.createElement('li');
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'project-item' + (project.slug === state.current ? ' active' : '');
      btn.innerHTML = `<span class="project-name"></span><span class="project-meta"></span>`;
      btn.querySelector('.project-name').textContent = project.title;
      btn.querySelector('.project-meta').textContent =
        (project.author ? project.author + ' · ' : '') + project.updated.slice(0, 10);
      btn.addEventListener('click', () => openProject(project.slug));
      li.appendChild(btn);
      els.projectList.appendChild(li);
    }
    els.projectsEmpty.hidden = state.projects.length > 0;
    updateProjectActions();
    if (!state.current && state.projects.length) {
      openProject(state.projects[0].slug);
    }
  }

  function updateProjectActions() {
    const active = Boolean(state.current);
    els.renameBtn.disabled = !active;
    els.deleteBtn.disabled = !active;
  }

  async function openProject(slug) {
    if (state.current) {
      await saveNow(true);
    }
    if (state.current &&
        (els.notesDialog.open || state.noteDirty || noteSaveLoop)) {
      await saveNote(true);
      if (state.noteDirty) {
        toast('Note draft kept; save failed');
      }
    }
    noteLoadToken += 1;
    if (els.notesDialog.open) {
      els.notesDialog.close();
    }
    const project = await api(`/api/projects/${slug}`);
    state.current = slug;
    state.script = project.script;
    state.dirty = false;
    state.editorRevision = 0;
    state.savedRevision = 0;
    state.notes = [];
    state.noteCategory = null;
    state.noteEntry = null;
    state.noteSaved = '';
    state.noteDirty = false;
    state.noteRevision = 0;
    state.noteSavedRevision = 0;
    els.noteText.value = '';
    els.noteText.disabled = true;
    setNoteStatus('');

    // Prefer an unsaved local draft if it differs from the saved file.
    const draftKey = localStorageKey(slug);
    const local = storageGet(draftKey);
    if (local !== null && local !== project.script) {
      els.editor.value = local;
      state.editorRevision = 1;
      state.dirty = true;
      setSaveStatus('Restored unsaved draft', 'warn');
    } else {
      if (local !== null) storageRemove(draftKey);
      els.editor.value = project.script;
      setSaveStatus('Saved', 'ok');
    }

    updateTitle();
    updateProjectActions();
    closeProjectsOnMobile();
    renderProjectListActive();
    scheduleRender(0);
    requestAnimationFrame(() => els.editor.focus());
  }

  function renderProjectListActive() {
    $$('.project-item').forEach((btn) => {
      const name = btn.querySelector('.project-name').textContent;
      const project = state.projects.find((p) => p.slug === state.current);
      btn.classList.toggle('active', !!project && project.title === name);
    });
  }

  async function createProject(title, author) {
    const project = await api('/api/projects', {
      method: 'POST',
      body: { title, author },
    });
    await loadProjects();
    await openProject(project.slug);
    toast('Project created');
  }

  // ---- rename & delete -------------------------------------------------

  function currentProject() {
    return state.projects.find((p) => p.slug === state.current) || null;
  }

  function openRename() {
    const project = currentProject();
    if (!project) return;
    els.renameTitle.value = project.title;
    els.renameDialog.showModal();
    els.renameTitle.focus();
    els.renameTitle.select();
  }

  async function submitRename(event) {
    event.preventDefault();
    const title = els.renameTitle.value.trim();
    if (!title || !state.current) return;
    try {
      await api(`/api/projects/${state.current}/meta`, {
        method: 'PUT',
        body: { title },
      });
      els.renameDialog.close();
      await loadProjects();
      updateTitle();
      toast('Project renamed');
    } catch (err) {
      toast(err.message);
    }
  }

  function openDelete() {
    const project = currentProject();
    if (!project) return;
    els.deleteMessage.textContent =
      `"${project.title}" and its script, notes, and history will be moved to ` +
      'the workspace trash folder. It will no longer appear in lerqio.';
    els.deleteDialog.showModal();
  }

  function clearProjectView() {
    els.editor.value = '';
    els.preview.innerHTML = '';
    els.sceneList.innerHTML = '';
    els.sceneCount.textContent = '0';
    els.outlineList.innerHTML = '';
    els.outlineEmpty.hidden = true;
    els.stats.innerHTML = '';
    els.findingList.innerHTML = '';
    els.findingCount.textContent = '0';
    state.lastStats = null;
  }

  async function confirmDelete() {
    const slug = state.current;
    if (!slug) return;
    await saveNow(true);
    if (state.dirty) {
      toast('Could not save the script before deleting');
      return;
    }
    if (state.current &&
        (els.notesDialog.open || state.noteDirty || noteSaveLoop)) {
      await saveNote(true);
    }
    if (state.noteDirty) {
      toast('Could not save notes before deleting');
      return;
    }
    try {
      await api(`/api/projects/${slug}`, { method: 'DELETE' });
    } catch (err) {
      toast(err.message);
      return;
    }
    storageRemove(localStorageKey(slug));
    removeNoteDrafts(slug);
    els.deleteDialog.close();
    state.current = null;
    state.script = '';
    state.dirty = false;
    state.editorRevision = 0;
    state.savedRevision = 0;
    state.notes = [];
    state.noteCategory = null;
    state.noteEntry = null;
    state.noteSaved = '';
    state.noteDirty = false;
    state.noteRevision = 0;
    state.noteSavedRevision = 0;
    els.noteText.value = '';
    els.noteText.disabled = true;
    setNoteStatus('');
    clearProjectView();
    updateTitle();
    updateProjectActions();
    setSaveStatus('');
    await loadProjects();
    toast('Moved to trash');
  }

  // ---- editor & autosave ----------------------------------------------

  function onEditorInput() {
    const text = els.editor.value;
    state.editorRevision += 1;
    state.dirty = text !== state.script;
    if (state.current) {
      storageSet(localStorageKey(state.current), text);
    }
    if (state.dirty) {
      setSaveStatus('Unsaved…', 'warn');
      scheduleSave();
    } else if (saveLoop) {
      // An in-flight save may persist older text; queue this matching content
      // to be persisted after it finishes.
      saveRequested = true;
    } else {
      clearTimeout(state.saveTimer);
      state.saveTimer = null;
      setSaveStatus('Saved', 'ok');
    }
    scheduleRender(300);
  }

  function scheduleSave() {
    clearTimeout(state.saveTimer);
    state.saveTimer = setTimeout(() => {
      state.saveTimer = null;
      saveNow(true);
    }, 800);
  }

  async function saveLatest(quiet) {
    const slug = state.current;
    if (!slug) return;
    const revision = state.editorRevision;
    const text = els.editor.value;
    if (text === state.script) {
      state.savedRevision = Math.max(state.savedRevision, state.editorRevision);
      state.dirty = false;
      if (!quiet) toast('Saved');
      return;
    }
    state.dirty = true;
    try {
      await api(`/api/projects/${slug}/script`, {
        method: 'PUT',
        body: { script: text, snapshot: true },
      });
      if (slug === state.current) {
        if (revision >= state.savedRevision) {
          state.script = text;
          state.savedRevision = revision;
        }
        if (els.editor.value === state.script) {
          state.savedRevision = state.editorRevision;
          state.dirty = false;
          setSaveStatus('Saved', 'ok');
          if (!quiet) toast('Saved');
        } else {
          state.dirty = true;
          setSaveStatus('Unsaved…', 'warn');
          if (!saveRequested && !state.saveTimer) scheduleSave();
        }
      }
    } catch (err) {
      if (slug === state.current) {
        state.dirty = els.editor.value !== state.script;
        if (state.dirty) {
          setSaveStatus('Save failed', 'error');
        } else {
          setSaveStatus('Saved', 'ok');
        }
        if (!quiet) toast(err.message);
      }
      return;
    }
    const key = localStorageKey(slug);
    if (storageGet(key) === text) storageRemove(key);
  }

  async function drainSaveQueue() {
    while (saveRequested) {
      saveRequested = false;
      const quiet = saveQuiet;
      saveQuiet = true;
      await saveLatest(quiet);
    }
  }

  function saveNow(quiet = false) {
    if (!state.current) return Promise.resolve();
    clearTimeout(state.saveTimer);
    state.saveTimer = null;
    const text = els.editor.value;
    if (!state.dirty && text === state.script) {
      if (!saveLoop) {
        if (!quiet) toast('Nothing to save');
        return Promise.resolve();
      }
      saveRequested = true;
      saveQuiet = saveQuiet && quiet;
      return saveLoop;
    }
    state.dirty = true;
    saveRequested = true;
    saveQuiet = saveLoop ? (saveQuiet && quiet) : quiet;
    if (!saveLoop) {
      saveLoop = drainSaveQueue().finally(() => {
        saveLoop = null;
      });
    }
    return saveLoop;
  }

  // ---- preview & stats -------------------------------------------------

  function scheduleRender(delay = 300) {
    clearTimeout(state.renderTimer);
    state.renderTimer = setTimeout(renderPreview, delay);
  }

  async function renderPreview() {
    if (!state.current) return;
    // Render from the editor text: PUT is not needed, but the API renders the
    // saved file. To keep preview live while typing we send the text through
    // a render call that accepts the unsaved source.
    if (state.renderAbort) state.renderAbort.abort();
    state.renderAbort = new AbortController();
    try {
      const res = await fetch(`/api/projects/${state.current}/render`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ script: els.editor.value }),
        signal: state.renderAbort.signal,
      });
      if (!res.ok) return;
      const data = await res.json();
      els.preview.innerHTML = data.html;
      state.lastStats = data.stats;
      renderStats(data.stats);
    } catch (err) {
      if (err.name !== 'AbortError') {
        // Preview failures are non-fatal; keep the last render.
      }
    }
  }

  function renderStats(stats) {
    const outline = stats.outline || [];
    els.outlineEmpty.hidden = outline.length > 0;
    els.outlineList.innerHTML = '';
    for (const item of outline) {
      const li = document.createElement('li');
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = `outline-item ${item.type}`;
      if (item.type === 'section') btn.classList.add(`depth-${item.depth || 1}`);
      btn.textContent = item.text;
      btn.title = `Line ${item.line}`;
      btn.addEventListener('click', () => jumpToLine(item.line));
      li.appendChild(btn);
      els.outlineList.appendChild(li);
    }

    const scenes = stats.scenes || [];
    els.sceneCount.textContent = String(scenes.length);
    els.sceneList.innerHTML = '';
    for (const scene of scenes) {
      const li = document.createElement('li');
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'scene-item';
      const num = scene.number ? `#${scene.number} ` : '';
      btn.textContent = `${num}${scene.heading}`;
      btn.title = `Line ${scene.line}`;
      btn.addEventListener('click', () => jumpToLine(scene.line));
      li.appendChild(btn);
      els.sceneList.appendChild(li);
    }

    const rows = [
      ['Pages', stats.pages],
      ['Minutes (est.)', stats.minutes],
      ['Scenes', stats.scene_count],
      ['Characters', (stats.characters || []).length],
      ['Locations', (stats.locations || []).length],
    ];
    els.stats.innerHTML = '';
    for (const [label, value] of rows) {
      const dt = document.createElement('dt');
      dt.textContent = label;
      const dd = document.createElement('dd');
      dd.textContent = String(value ?? 0);
      els.stats.append(dt, dd);
    }

    const findings = stats.findings || [];
    els.findingCount.textContent = String(findings.length);
    els.findingList.innerHTML = '';
    if (!findings.length) {
      const li = document.createElement('li');
      li.className = 'finding ok';
      li.textContent = 'No issues found.';
      els.findingList.appendChild(li);
    }
    for (const finding of findings) {
      const li = document.createElement('li');
      li.className = `finding ${finding.severity}`;
      li.textContent = finding.message;
      if (finding.line) {
        li.tabIndex = 0;
        li.addEventListener('click', () => jumpToLine(finding.line));
      }
      els.findingList.appendChild(li);
    }
  }

  function jumpToLine(lineIndex) {
    const text = els.editor.value;
    const lines = text.split('\n');
    const target = Math.max(0, Math.min(lineIndex, lines.length - 1));
    let pos = 0;
    for (let i = 0; i < target; i++) pos += lines[i].length + 1;
    els.editor.focus();
    els.editor.setSelectionRange(pos, pos + lines[target].length);
    // Scroll the textarea so the line is visible.
    const lineHeight = parseFloat(getComputedStyle(els.editor).lineHeight) || 24;
    els.editor.scrollTop = Math.max(0, (target - 3) * lineHeight);
    if (window.matchMedia('(max-width: 720px)').matches) {
      setActiveTab('editor');
    }
  }

  // ---- formatting toolbar ---------------------------------------------

  function insertAtCursor(text, selectOffset, selectLength) {
    const el = els.editor;
    const start = el.selectionStart;
    const end = el.selectionEnd;
    const before = el.value.slice(0, start);
    const after = el.value.slice(end);
    el.value = before + text + after;
    const selStart = start + selectOffset;
    el.setSelectionRange(selStart, selStart + (selectLength ?? 0));
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.focus();
  }

  function applyFormat(kind) {
    const el = els.editor;
    const selected = el.value.slice(el.selectionStart, el.selectionEnd);
    const lineStart = el.value.lastIndexOf('\n', el.selectionStart - 1) + 1;
    const atLineStart = el.selectionStart === lineStart;
    const prefixNewline = atLineStart ? '' : '\n\n';
    const base = prefixNewline.length;
    switch (kind) {
      case 'scene':
        insertAtCursor(`${prefixNewline}INT. LOCATION - DAY\n\n`, base + 5, 8);
        break;
      case 'character':
        insertAtCursor(`${prefixNewline}CHARACTER\n`, base, 9);
        break;
      case 'parenthetical':
        insertAtCursor('(beat)\n', 0, 5);
        break;
      case 'transition':
        insertAtCursor(`${prefixNewline}CUT TO:\n\n`, base, 7);
        break;
      case 'bold':
        insertAtCursor(`**${selected || 'bold'}**`, 2, selected ? selected.length : 4);
        break;
      case 'italic':
        insertAtCursor(`*${selected || 'italic'}*`, 1, selected ? selected.length : 6);
        break;
    }
  }

  // ---- mobile tabs -----------------------------------------------------

  function setActiveTab(tab) {
    state.activeTab = tab;
    const app = $('#app');
    app.dataset.tab = tab;
    $$('.mobile-tabs .tab').forEach((btn) => {
      const active = btn.dataset.tab === tab;
      btn.classList.toggle('active', active);
      btn.setAttribute('aria-selected', active ? 'true' : 'false');
    });
  }

  function closeProjectsOnMobile() {
    els.projectsPanel.classList.remove('open');
    $('#menu-btn').setAttribute('aria-expanded', 'false');
  }

  // ---- history ---------------------------------------------------------

  async function openHistory() {
    if (!state.current) return;
    const data = await api(`/api/projects/${state.current}/history`);
    const items = data.history || [];
    els.historyList.innerHTML = '';
    els.historyEmpty.hidden = items.length > 0;
    els.historyPreview.hidden = true;
    for (const item of items) {
      const li = document.createElement('li');
      const row = document.createElement('div');
      row.className = 'history-row';
      const label = document.createElement('span');
      label.textContent = item.created.replace('T', ' ').replace('Z', ' UTC');
      const viewBtn = document.createElement('button');
      viewBtn.type = 'button';
      viewBtn.className = 'btn';
      viewBtn.textContent = 'View';
      viewBtn.addEventListener('click', () => viewSnapshot(item.id));
      const restoreBtn = document.createElement('button');
      restoreBtn.type = 'button';
      restoreBtn.className = 'btn primary';
      restoreBtn.textContent = 'Restore';
      restoreBtn.addEventListener('click', () => restoreSnapshot(item.id));
      row.append(label, viewBtn, restoreBtn);
      li.appendChild(row);
      els.historyList.appendChild(li);
    }
    els.historyDialog.showModal();
  }

  async function viewSnapshot(id) {
    const data = await api(`/api/projects/${state.current}/history/${id}`);
    els.historyPreview.hidden = false;
    els.historyPreview.textContent = data.script;
  }

  async function restoreSnapshot(id) {
    if (!confirm('Restore this snapshot? The current script will be saved to history first.')) return;
    await api(`/api/projects/${state.current}/restore`, {
      method: 'POST',
      body: { id },
    });
    els.historyDialog.close();
    await openProject(state.current);
    toast('Snapshot restored');
  }

  // ---- notes -----------------------------------------------------------

  function noteTitle(name) {
    const text = name.replace(/-/g, ' ');
    return text.charAt(0).toUpperCase() + text.slice(1);
  }

  function setNoteStatus(text, kind = '') {
    els.noteStatus.textContent = text;
    els.noteStatus.dataset.kind = kind;
  }

  function renderNotesList() {
    els.notesList.innerHTML = '';
    for (const category of state.notes || []) {
      const heading = document.createElement('h3');
      heading.textContent = NOTE_LABELS[category.name] || category.name;
      els.notesList.appendChild(heading);
      for (const entry of category.entries || []) {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'note-link';
        btn.textContent = noteTitle(entry.name);
        if (!entry.updated) btn.title = 'Empty note';
        const active = category.name === state.noteCategory &&
          entry.name === state.noteEntry;
        btn.classList.toggle('active', active);
        btn.setAttribute('aria-pressed', String(active));
        btn.addEventListener('click', () => selectNote(category.name, entry.name));
        els.notesList.appendChild(btn);
      }
    }
  }

  async function openNotes() {
    const slug = state.current;
    if (!slug) return;
    els.notesDialog.showModal();
    setNoteStatus('');
    try {
      const data = await api(`/api/projects/${slug}/notes`);
      if (!els.notesDialog.open || state.current !== slug) return;
      state.notes = data.categories || [];
      const previous = state.noteCategory && state.notes.some(
        (cat) => cat.name === state.noteCategory &&
          cat.entries.some((entry) => entry.name === state.noteEntry));
      renderNotesList();
      if (previous) {
        await selectNote(state.noteCategory, state.noteEntry);
      } else {
        const first = state.notes.find((cat) => cat.entries.length);
        if (first) await selectNote(first.name, first.entries[0].name);
      }
    } catch (err) {
      if (state.current === slug) toast(err.message);
    }
  }

  async function selectNote(category, entry) {
    const slug = state.current;
    if (!slug) return;
    const sameNote = category === state.noteCategory &&
      entry === state.noteEntry;

    if (state.noteDirty || noteSaveLoop) {
      await saveNote(true);
      if (state.current !== slug) return;
      if (state.noteDirty) {
        setNoteStatus('Save failed', 'error');
        if (!sameNote) toast('Could not save note before switching');
        return;
      }
    }

    const token = ++noteLoadToken;
    els.noteText.disabled = true;
    let text = '';
    try {
      const data = await api(`/api/projects/${slug}/notes/${category}/${entry}`);
      text = data.text || '';
    } catch (err) {
      if (token === noteLoadToken && state.current === slug) {
        els.noteText.disabled = false;
        setNoteStatus('Could not load note', 'error');
        toast(err.message);
      }
      return;
    }

    if (token !== noteLoadToken || state.current !== slug ||
        !els.notesDialog.open) {
      return;
    }

    state.noteCategory = category;
    state.noteEntry = entry;
    const key = noteDraftKey(slug, category, entry);
    const local = readNoteDraft(key);
    const restored = local !== null && local !== text;

    els.noteText.disabled = false;
    els.noteText.value = restored ? local : text;
    state.noteSaved = text;
    state.noteRevision = restored ? 1 : 0;
    state.noteSavedRevision = 0;
    state.noteDirty = restored;
    if (restored) {
      setNoteStatus('Restored unsaved draft', 'warn');
    } else {
      if (local !== null) storageRemove(key);
      setNoteStatus(text ? '' : 'Empty note');
    }
    renderNotesList();
    els.noteText.focus();
  }

  function onNoteInput() {
    if (!state.current || !state.noteCategory || !state.noteEntry) return;
    const text = els.noteText.value;
    state.noteRevision += 1;
    state.noteDirty = text !== state.noteSaved;
    writeNoteDraft(noteDraftKey(state.current, state.noteCategory,
      state.noteEntry), text);
    if (state.noteDirty) {
      setNoteStatus('Unsaved…', 'warn');
      scheduleNoteSave();
    } else if (noteSaveLoop) {
      // An in-flight save may persist older text; queue this matching content
      // to be persisted after it finishes.
      noteSaveRequested = true;
    } else {
      clearTimeout(state.noteTimer);
      state.noteTimer = null;
      storageRemove(noteDraftKey(state.current, state.noteCategory,
        state.noteEntry));
      setNoteStatus('Saved', 'ok');
    }
  }

  function scheduleNoteSave() {
    clearTimeout(state.noteTimer);
    state.noteTimer = setTimeout(() => {
      state.noteTimer = null;
      saveNote(true);
    }, 800);
  }

  async function saveNoteLatest(quiet) {
    const slug = state.current;
    const category = state.noteCategory;
    const entry = state.noteEntry;
    if (!slug || !category || !entry) return;
    const revision = state.noteRevision;
    const text = els.noteText.value;
    if (text === state.noteSaved) {
      state.noteSavedRevision = Math.max(state.noteSavedRevision, revision);
      state.noteDirty = false;
      const key = noteDraftKey(slug, category, entry);
      if (readNoteDraft(key) === text) storageRemove(key);
      return;
    }
    state.noteDirty = true;
    try {
      await api(`/api/projects/${slug}/notes/${category}/${entry}`, {
        method: 'PUT',
        body: { text },
      });
      const current = slug === state.current &&
        category === state.noteCategory && entry === state.noteEntry;
      if (current) {
        if (revision >= state.noteSavedRevision) {
          state.noteSaved = text;
          state.noteSavedRevision = revision;
        }
        if (els.noteText.value === state.noteSaved) {
          state.noteSavedRevision = state.noteRevision;
          state.noteDirty = false;
          setNoteStatus('Saved', 'ok');
          if (!quiet) toast('Note saved');
        } else {
          state.noteDirty = true;
          setNoteStatus('Unsaved…', 'warn');
          if (!noteSaveRequested && !state.noteTimer) scheduleNoteSave();
        }
      }
      const key = noteDraftKey(slug, category, entry);
      if (readNoteDraft(key) === text) storageRemove(key);
    } catch (err) {
      const current = slug === state.current &&
        category === state.noteCategory && entry === state.noteEntry;
      if (current) {
        state.noteDirty = els.noteText.value !== state.noteSaved;
        if (state.noteDirty) {
          setNoteStatus('Save failed', 'error');
        } else {
          setNoteStatus('Saved', 'ok');
        }
        if (!quiet) toast(err.message);
      }
    }
  }

  async function drainNoteSaveQueue() {
    while (noteSaveRequested) {
      noteSaveRequested = false;
      const quiet = noteSaveQuiet;
      noteSaveQuiet = true;
      await saveNoteLatest(quiet);
    }
  }

  function saveNote(quiet = false) {
    if (!state.current || !state.noteCategory || !state.noteEntry) {
      return Promise.resolve();
    }
    clearTimeout(state.noteTimer);
    state.noteTimer = null;
    const text = els.noteText.value;
    if (!state.noteDirty && text === state.noteSaved) {
      if (noteSaveLoop) {
        noteSaveRequested = true;
        noteSaveQuiet = noteSaveQuiet && quiet;
        return noteSaveLoop;
      }
      if (!quiet) toast('Nothing to save');
      return Promise.resolve();
    }
    state.noteDirty = true;
    noteSaveRequested = true;
    noteSaveQuiet = noteSaveLoop ? (noteSaveQuiet && quiet) : quiet;
    if (!noteSaveLoop) {
      noteSaveLoop = drainNoteSaveQueue().finally(() => {
        noteSaveLoop = null;
      });
    }
    return noteSaveLoop;
  }

  // ---- wiring ----------------------------------------------------------

  function wire() {
    els.editor.addEventListener('input', onEditorInput);
    els.editor.addEventListener('blur', () => { if (state.dirty) saveNow(true); });

    document.addEventListener('keydown', (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
        e.preventDefault();
        if (els.notesDialog.open) saveNote(false);
        else saveNow(false);
      }
      if (e.key === 'Escape') {
        els.exportMenu.hidden = true;
        closeProjectsOnMobile();
      }
    });

    els.saveBtn.addEventListener('click', () => saveNow(false));

    els.exportBtn.addEventListener('click', () => {
      const open = els.exportMenu.hidden;
      els.exportMenu.hidden = !open;
      els.exportBtn.setAttribute('aria-expanded', String(open));
    });
    document.addEventListener('click', (e) => {
      if (!e.target.closest('.menu-wrap')) {
        els.exportMenu.hidden = true;
        els.exportBtn.setAttribute('aria-expanded', 'false');
      }
    });

    els.historyBtn.addEventListener('click', openHistory);
    $('#close-history').addEventListener('click', () => els.historyDialog.close());

    els.notesBtn.addEventListener('click', openNotes);
    $('#close-notes').addEventListener('click', () => els.notesDialog.close());
    els.noteText.addEventListener('input', onNoteInput);
    els.noteText.addEventListener('blur', () => {
      if (state.noteDirty) saveNote(true);
    });
    els.notesDialog.addEventListener('close', () => {
      noteLoadToken += 1;
      if (state.noteDirty) saveNote(true);
    });

    els.renameBtn.addEventListener('click', openRename);
    els.deleteBtn.addEventListener('click', openDelete);
    $('#cancel-rename').addEventListener('click', () => els.renameDialog.close());
    els.renameForm.addEventListener('submit', submitRename);
    $('#cancel-delete').addEventListener('click', () => els.deleteDialog.close());
    $('#confirm-delete').addEventListener('click', confirmDelete);

    $('#menu-btn').addEventListener('click', () => {
      const open = !els.projectsPanel.classList.contains('open');
      els.projectsPanel.classList.toggle('open', open);
      $('#menu-btn').setAttribute('aria-expanded', String(open));
    });

    $('#new-project-btn').addEventListener('click', () => {
      els.newForm.reset();
      els.newDialog.showModal();
      $('#new-title').focus();
    });
    $('#cancel-new').addEventListener('click', () => els.newDialog.close());
    els.newForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const title = $('#new-title').value.trim();
      const author = $('#new-author').value.trim();
      if (!title) return;
      try {
        await createProject(title, author);
        els.newDialog.close();
      } catch (err) {
        toast(err.message);
      }
    });

    $$('.format-toolbar .chip').forEach((btn) => {
      btn.addEventListener('click', () => applyFormat(btn.dataset.insert));
    });

    $$('.mobile-tabs .tab').forEach((btn) => {
      btn.addEventListener('click', () => setActiveTab(btn.dataset.tab));
    });

    window.addEventListener('resize', () => {
      if (!window.matchMedia('(max-width: 720px)').matches) {
        setActiveTab('editor');
      }
    });

    // Save on tab hide / unload.
    document.addEventListener('visibilitychange', () => {
      if (document.visibilityState === 'hidden') {
        if (state.dirty) saveNow(true);
        if (state.noteDirty) saveNote(true);
      }
    });
    window.addEventListener('pagehide', () => {
      if (state.dirty) saveNow(true);
      if (state.noteDirty) saveNote(true);
    });

    // Keep the editor usable when the on-screen keyboard opens (mobile).
    if (window.visualViewport) {
      const vv = window.visualViewport;
      const apply = () => {
        document.documentElement.style.setProperty('--vvh', `${vv.height}px`);
      };
      vv.addEventListener('resize', apply);
      vv.addEventListener('scroll', apply);
      apply();
    }

    if ('serviceWorker' in navigator &&
        !['127.0.0.1', 'localhost'].includes(location.hostname)) {
      navigator.serviceWorker.register('/sw.js').catch(() => {});
    }
  }

  // Export links are set after the project is loaded.
  els.exportHtml = $('#export-html');
  els.exportFdx = $('#export-fdx');
  els.exportFountain = $('#export-fountain');

  wire();
  loadProjects().catch((err) => toast(err.message));
})();
