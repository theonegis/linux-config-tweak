const title = document.querySelector('#document-title');
const status = document.querySelector('#status');
const recent = document.querySelector('#recent');
const recentPanel = document.querySelector('#recent-panel');
const recentToggle = document.querySelector('#toggle-recent');
const fileInput = document.querySelector('#file-input');
const dropOverlay = document.querySelector('#drop-overlay');
const editorHost = document.querySelector('#editor-host');
const exportMenu = document.querySelector('#export');
const newButton = document.querySelector('#new');
const openButton = document.querySelector('#open');
const saveButton = document.querySelector('#save');
const controls = [title, newButton, openButton, saveButton, ...exportMenu.querySelectorAll('button')];
const formats = {
  docx: { label: 'Word', mime: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document', extensions: ['.docx'] },
  md: { label: 'Markdown', mime: 'text/markdown', extensions: ['.md', '.markdown'] },
  html: { label: 'HTML', mime: 'text/html', extensions: ['.html', '.htm'] },
  json: { label: 'JSON', mime: 'application/json', extensions: ['.json'] },
};
const recentDocuments = new Map();
const lastDocumentKey = 'jitword-local-current';
const recentHiddenKey = 'jitword-local-recent-hidden';
let db;
let editor;
let current;
let draftTimer;
let draftRevision = 0;
let savedRevision = 0;
let busy = true;

function setRecentHidden(hidden) {
  recentPanel.hidden = hidden;
  recentPanel.parentElement.classList.toggle('sidebar-hidden', hidden);
  recentToggle.setAttribute('aria-expanded', String(!hidden));
}

setRecentHidden(localStorage.getItem(recentHiddenKey) === 'true');
recentToggle.addEventListener('click', () => {
  const hidden = !recentPanel.hidden;
  setRecentHidden(hidden);
  localStorage.setItem(recentHiddenKey, String(hidden));
});

function setStatus(message, kind = '') {
  status.textContent = message;
  status.dataset.kind = kind;
}

function openDatabase() {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open('jitword-local', 1);
    request.onupgradeneeded = () => request.result.createObjectStore('documents', { keyPath: 'id' });
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

function transact(mode, operation) {
  return new Promise((resolve, reject) => {
    const transaction = db.transaction('documents', mode);
    const request = operation(transaction.objectStore('documents'));
    transaction.oncomplete = () => resolve(request.result);
    transaction.onabort = () => reject(transaction.error || request.error);
  });
}

function renderRecent() {
  const list = [...recentDocuments.values()].sort((left, right) => right.updatedAt - left.updatedAt);
  const selected = document.activeElement?.dataset.documentId;
  recent.replaceChildren(...list.map(item => {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'recent-document';
    button.dataset.documentId = item.id;
    button.disabled = busy;
    button.setAttribute('aria-current', String(item.id === current?.id));
    const label = document.createElement('span');
    label.textContent = item.title;
    const detail = document.createElement('span');
    detail.className = 'recent-detail';
    detail.textContent = item.dirty || !item.filename ? '本地草稿' : item.filename;
    button.append(label, detail);
    button.addEventListener('click', () => run(async () => {
      if (item.id === current.id) return;
      await flushDraft();
      const document = await transact('readonly', store => store.get(item.id));
      await showDocument(document);
      setStatus('已打开草稿');
    }));
    return button;
  }));
  if (selected && !busy) recent.querySelector(`[data-document-id="${selected}"]`)?.focus();
}

function remember(document) {
  const { id, title, updatedAt, dirty, filename } = document;
  recentDocuments.set(id, { id, title, updatedAt, dirty, filename });
}

async function persist(document) {
  await transact('readwrite', store => store.put(document));
  remember(document);
}

async function flushDraft() {
  clearTimeout(draftTimer);
  draftTimer = undefined;
  const revision = draftRevision;
  if (revision <= savedRevision) return;
  await persist(structuredClone(current));
  savedRevision = Math.max(savedRevision, revision);
}

function scheduleDraft() {
  current.updatedAt = Date.now();
  current.dirty = true;
  draftRevision += 1;
  clearTimeout(draftTimer);
  setStatus('正在保存草稿…');
  draftTimer = setTimeout(() => {
    const document = current;
    flushDraft().then(() => {
      renderRecent();
      if (current === document && savedRevision === draftRevision && !busy) setStatus('草稿已保存');
    }).catch(error => reportError('草稿保存失败', error));
  }, 280);
}

async function showDocument(document, replaceEditor = true) {
  if (replaceEditor) await mountEditor(document);
  current = document;
  title.value = document.title;
  window.document.title = `${document.title} · JitWord 本地文档`;
  localStorage.setItem(lastDocumentKey, document.id);
  renderRecent();
}

function emptyDocument() {
  return {
    id: crypto.randomUUID(),
    title: '未命名文档',
    format: 'docx',
    content: { type: 'doc', content: [{ type: 'paragraph' }] },
    updatedAt: Date.now(),
    dirty: true,
  };
}

function formatFor(filename) {
  const suffix = filename.toLowerCase().match(/\.[^.]+$/)?.[0];
  return Object.keys(formats).find(key => formats[key].extensions.includes(suffix));
}

function filenameFor(format) {
  const base = current.title.replace(/[<>:"/\\|?*\x00-\x1F]/g, '_').trim() || '未命名文档';
  return base + '.' + format;
}

function pickerType(format) {
  const { label, mime, extensions } = formats[format];
  return { description: label, accept: { [mime]: extensions } };
}

function reportError(message, error) {
  if (error?.name !== 'AbortError') setStatus(`${message} · ${error?.message || error}`, 'error');
}

function setBusy(value) {
  busy = value;
  for (const control of controls) control.disabled = value;
  for (const button of recent.querySelectorAll('button')) button.disabled = value;
  editorHost.inert = value;
}

async function run(operation, errorMessage = '操作失败') {
  if (busy) return;
  setBusy(true);
  try {
    await operation();
  } catch (error) {
    reportError(errorMessage, error);
  } finally {
    setBusy(false);
  }
}

async function newDocument() {
  await flushDraft();
  const document = emptyDocument();
  await persist(document);
  await showDocument(document);
  setStatus('新建文档');
}

async function openFile(file, handle) {
  const format = formatFor(file.name);
  if (!format) throw new Error('请选择 DOCX、Markdown、HTML 或 JSON 文件');
  await flushDraft();
  setStatus('正在打开文件…');
  const previous = current;
  try {
    if (handle) {
      const candidates = [...recentDocuments.values()].filter(item => item.filename === file.name);
      for (const item of candidates) {
        const draft = await transact('readonly', store => store.get(item.id));
        if (draft.handle && await handle.isSameEntry(draft.handle)) {
          if (draft.dirty || draft.diskModified === file.lastModified) {
            await showDocument(draft);
            setStatus(draft.dirty ? '已恢复此文件的草稿' : '已打开本地文件');
            return;
          }
          break;
        }
      }
    }
    await editor.importFile(format, file, { mode: 'replace' });
    const document = {
      id: crypto.randomUUID(),
      title: file.name.replace(/\.[^.]+$/, ''),
      filename: file.name,
      format,
      handle,
      diskModified: file.lastModified,
      content: editor.getJData(),
      updatedAt: Date.now(),
      dirty: false,
    };
    await persist(document);
    await showDocument(document);
    setStatus('已打开本地文件');
  } catch (error) {
    await showDocument(previous);
    throw error;
  }
}

async function chooseFile() {
  if (typeof window.showOpenFilePicker !== 'function') {
    fileInput.value = '';
    fileInput.click();
    return;
  }
  const [handle] = await window.showOpenFilePicker({
    types: Object.keys(formats).map(pickerType),
    excludeAcceptAllOption: true,
  });
  await openFile(await handle.getFile(), handle);
}

async function download(format) {
  await flushDraft();
  const filename = filenameFor(format);
  await editor.exportFile(format, { filename, autoDownload: true });
  setStatus(`已导出 ${filename}`);
}

async function saveFile() {
  const format = current.format;
  let handle = current.handle;

  if (handle) {
    const permission = await handle.requestPermission({ mode: 'readwrite' });
    if (permission !== 'granted') throw new Error('文件写入权限未授予，可以使用导出保存副本');
  } else if (typeof window.showSaveFilePicker === 'function') {
    handle = await window.showSaveFilePicker({
      suggestedName: filenameFor(format),
      types: [pickerType(format)],
      excludeAcceptAllOption: true,
    });
  } else {
    await download(format);
    return;
  }

  await flushDraft();
  setStatus('正在写入本地文件…');
  const blob = await editor.exportFile(format, { filename: handle.name, autoDownload: false });
  if (!(blob instanceof Blob) || !blob.size) throw new Error('文件生成失败');
  if (current.handle) {
    const disk = await handle.getFile();
    if (disk.lastModified !== current.diskModified &&
        !window.confirm('磁盘中的文件已在应用外修改。是否用当前内容覆盖？')) {
      setStatus('已保留磁盘上的文件');
      return;
    }
  }
  const writable = await handle.createWritable();
  try {
    await writable.write(blob);
    await writable.close();
  } catch (error) {
    await writable.abort().catch(() => {});
    throw error;
  }

  const disk = await handle.getFile();
  const saved = {
    ...current,
    handle,
    filename: handle.name,
    diskModified: disk.lastModified,
    updatedAt: Date.now(),
    dirty: false,
  };
  await persist(saved);
  await showDocument(saved, false);
  setStatus(`已保存到磁盘 · ${handle.name}`);
}

function encodeAttachment(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });
}

function registerEvents() {
  newButton.addEventListener('click', () => run(newDocument));
  openButton.addEventListener('click', () => run(chooseFile, '打开失败'));
  saveButton.addEventListener('click', () => run(saveFile, '保存失败'));
  fileInput.addEventListener('change', () => {
    const file = fileInput.files[0];
    if (file) run(() => openFile(file), '打开失败');
  });
  exportMenu.addEventListener('click', event => {
    const format = event.target.closest('[data-export]')?.dataset.export;
    if (format) {
      exportMenu.open = false;
      run(() => download(format), '导出失败');
    }
  });
  title.addEventListener('input', () => {
    current.title = title.value.trim() || '未命名文档';
    document.title = `${current.title} · JitWord 本地文档`;
    scheduleDraft();
  });
  title.addEventListener('blur', () => { title.value = current.title; });

  const shortcuts = { n: newButton, o: openButton, s: saveButton };
  document.addEventListener('keydown', event => {
    if (!(event.ctrlKey || event.metaKey) || event.altKey || event.shiftKey) return;
    const button = shortcuts[event.key.toLowerCase()];
    if (!button) return;
    event.preventDefault();
    if (!event.repeat) button.click();
  }, { capture: true });

  document.addEventListener('dragover', event => {
    if (!event.dataTransfer.types.includes('Files')) return;
    event.preventDefault();
    dropOverlay.hidden = busy;
    event.dataTransfer.dropEffect = busy ? 'none' : 'copy';
  }, { capture: true });
  document.addEventListener('dragleave', event => {
    if (!event.relatedTarget) dropOverlay.hidden = true;
  });
  document.addEventListener('drop', event => {
    if (!event.dataTransfer.types.includes('Files')) return;
    event.preventDefault();
    event.stopPropagation();
    dropOverlay.hidden = true;
    const file = event.dataTransfer.files[0];
    if (busy || !file) return;
    const selected = [...event.dataTransfer.items].find(item => item.kind === 'file');
    const handlePromise = selected?.getAsFileSystemHandle?.();
    run(async () => {
      const handle = await handlePromise?.catch(() => undefined);
      await openFile(file, handle?.kind === 'file' ? handle : undefined);
    }, '打开失败');
  }, { capture: true });

  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') flushDraft().catch(error => reportError('草稿保存失败', error));
  });
  window.addEventListener('beforeunload', event => {
    if (savedRevision < draftRevision) {
      event.preventDefault();
      event.returnValue = true;
      flushDraft().catch(error => reportError('草稿保存失败', error));
    }
  });
}

function mountEditor(document) {
  editor?.destroy();
  return new Promise(resolve => {
    editor = new window.PxEditor.Jitword({
      hold: editorHost,
      appTitle: 'JitWord 本地文档',
      logoHref: '/',
      documentTitle: document.title,
      enableAI: false,
      enableAISettings: false,
      enableAuth: false,
      enableAutoLoad: false,
      enableAutoSave: false,
      enableCollaboration: false,
      enableCollaborationCursor: false,
      enableCreateDocument: false,
      enableDocumentList: false,
      enableReadMode: false,
      enableShare: false,
      enableVersions: false,
      showOnlineUsers: false,
      showRightToolbar: false,
      docsConfig: { autoLoad: false },
      value: document.content,
      uploadAPI: encodeAttachment,
      onEditorReady: tiptap => {
        tiptap.on('update', () => {
          if (busy) return;
          current.content = tiptap.getJSON();
          scheduleDraft();
        });
        resolve();
      },
    });
  });
}

async function start() {
  db = await openDatabase();
  for (const document of await transact('readonly', store => store.getAll())) remember(document);
  const lastId = localStorage.getItem(lastDocumentKey);
  const restored = lastId && await transact('readonly', store => store.get(lastId));
  window.__PX_EXCEL_VIEWER_BASE__ = '/cdn';
  window.__PX_PPT_VIEWER_BASE__ = '/cdn';
  await showDocument(restored || emptyDocument());
  registerEvents();
  setBusy(false);
  setStatus(restored ? '已恢复上次文档' : '本机编辑');
}

navigator.locks.request('jitword-local-editor', { ifAvailable: true }, async lock => {
  if (!lock) {
    setStatus('另一个窗口正在编辑，请关闭该窗口后刷新', 'error');
    return;
  }
  await start();
  await new Promise(resolve => window.addEventListener('pagehide', () => {
    flushDraft().catch(error => reportError('草稿保存失败', error)).finally(resolve);
  }, { once: true }));
}).catch(error => reportError('应用启动失败', error));
