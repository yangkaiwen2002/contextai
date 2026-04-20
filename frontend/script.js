const API = 'http://localhost:8000';

// ── Helpers ────────────────────────────────────────────────

function escapeHtml(str) {
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function setVisible(el, visible) {
  el.hidden = !visible;
}

function confidenceLabel(score) {
  if (score >= 0.7) return { label: `${Math.round(score * 100)}% confidence`, cls: 'badge--high' };
  if (score >= 0.4) return { label: `${Math.round(score * 100)}% confidence`, cls: 'badge--medium' };
  return { label: `${Math.round(score * 100)}% confidence`, cls: 'badge--low' };
}

// ── Health check ───────────────────────────────────────────

async function checkHealth() {
  const badge = document.getElementById('healthBadge');
  try {
    const res = await fetch(`${API}/health`);
    if (!res.ok) throw new Error('Non-OK response');
    const data = await res.json();
    badge.textContent = `✓ ${data.documents_indexed} docs · ${data.total_chunks} chunks`;
    badge.className = 'badge badge--healthy';
  } catch {
    badge.textContent = '✗ Backend offline';
    badge.className = 'badge badge--error';
  }
}

checkHealth();
setInterval(checkHealth, 15000);

// ── File selection & drag-drop ──────────────────────────────

const fileInput  = document.getElementById('fileInput');
const dropZone   = document.getElementById('dropZone');
const fileList   = document.getElementById('fileList');
const uploadBtn  = document.getElementById('uploadBtn');
let selectedFiles = [];

function renderFileList() {
  fileList.innerHTML = '';
  selectedFiles.forEach((file, idx) => {
    const pill = document.createElement('span');
    pill.className = 'file-pill';
    pill.innerHTML = `${escapeHtml(file.name)}<button aria-label="Remove ${escapeHtml(file.name)}" data-idx="${idx}">&times;</button>`;
    fileList.appendChild(pill);
  });
  uploadBtn.disabled = selectedFiles.length === 0;
}

function addFiles(newFiles) {
  for (const f of newFiles) {
    if (!selectedFiles.find(existing => existing.name === f.name)) {
      selectedFiles.push(f);
    }
  }
  renderFileList();
}

fileInput.addEventListener('change', () => {
  addFiles(Array.from(fileInput.files));
  fileInput.value = '';
});

fileList.addEventListener('click', e => {
  const btn = e.target.closest('button[data-idx]');
  if (!btn) return;
  selectedFiles.splice(Number(btn.dataset.idx), 1);
  renderFileList();
});

dropZone.addEventListener('dragover', e => {
  e.preventDefault();
  dropZone.classList.add('drag-over');
});

['dragleave', 'dragend'].forEach(evt =>
  dropZone.addEventListener(evt, () => dropZone.classList.remove('drag-over'))
);

dropZone.addEventListener('drop', e => {
  e.preventDefault();
  dropZone.classList.remove('drag-over');
  addFiles(Array.from(e.dataTransfer.files).filter(f => f.name.match(/\.(txt|md)$/i)));
});

// ── Upload ──────────────────────────────────────────────────

const uploadStatus = document.getElementById('uploadStatus');

uploadBtn.addEventListener('click', async () => {
  if (!selectedFiles.length) return;
  uploadBtn.disabled = true;
  uploadStatus.textContent = `Uploading ${selectedFiles.length} file(s)…`;
  uploadStatus.className = 'status-msg';

  const results = await Promise.allSettled(
    selectedFiles.map(file => uploadFile(file))
  );

  const succeeded = results.filter(r => r.status === 'fulfilled').map(r => r.value);
  const failed    = results.filter(r => r.status === 'rejected').map(r => r.reason);

  if (failed.length === 0) {
    uploadStatus.textContent = succeeded.map(r => `✓ ${r.filename}: ${r.chunks_created} chunks`).join('  ');
    uploadStatus.className = 'status-msg success';
    selectedFiles = [];
    renderFileList();
  } else {
    const okMsg  = succeeded.length ? succeeded.map(r => `✓ ${r.filename}`).join(', ') + '  ' : '';
    const errMsg = failed.map(e => `✗ ${e}`).join('  ');
    uploadStatus.textContent = okMsg + errMsg;
    uploadStatus.className = 'status-msg error';
  }

  uploadBtn.disabled = selectedFiles.length === 0;
  checkHealth();
});

async function uploadFile(file) {
  const fd = new FormData();
  fd.append('file', file);
  const res = await fetch(`${API}/api/upload`, { method: 'POST', body: fd });
  const data = await res.json();
  if (!res.ok) throw `${file.name}: ${data.detail || res.statusText}`;
  return data;
}

// ── Query ───────────────────────────────────────────────────

const questionInput    = document.getElementById('questionInput');
const askBtn           = document.getElementById('askBtn');
const loadingIndicator = document.getElementById('loadingIndicator');
const answerPanel      = document.getElementById('answerPanel');
const queryError       = document.getElementById('queryError');

async function runQuery() {
  const question = questionInput.value.trim();
  if (!question) {
    questionInput.focus();
    return;
  }

  const topK = Number(document.getElementById('topK').value);

  setVisible(answerPanel, false);
  setVisible(queryError, false);
  setVisible(loadingIndicator, true);
  askBtn.disabled = true;

  try {
    const res = await fetch(`${API}/api/query`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question, top_k: topK }),
    });

    const data = await res.json();
    setVisible(loadingIndicator, false);

    if (!res.ok) {
      queryError.textContent = data.detail || `Error ${res.status}`;
      setVisible(queryError, true);
      return;
    }

    renderAnswer(data);
    setVisible(answerPanel, true);
  } catch (err) {
    setVisible(loadingIndicator, false);
    queryError.textContent = `Network error: ${err.message}`;
    setVisible(queryError, true);
  } finally {
    askBtn.disabled = false;
  }
}

function renderAnswer(data) {
  // Answer text
  document.getElementById('answerText').textContent = data.answer;

  // Confidence badge
  const conf = confidenceLabel(data.confidence);
  const badge = document.getElementById('confidenceBadge');
  badge.textContent = conf.label;
  badge.className = `badge ${conf.cls}`;

  // Key context
  const kc = (data.key_context || '').trim();
  const kcBlock = document.getElementById('keyContextBlock');
  if (kc) {
    document.getElementById('keyContextText').textContent = kc;
    setVisible(kcBlock, true);
  } else {
    setVisible(kcBlock, false);
  }

  // Sources
  const list = document.getElementById('sourcesList');
  list.innerHTML = '';
  if (data.sources && data.sources.length) {
    data.sources.forEach(src => {
      const li = document.createElement('li');
      li.className = 'source-item';
      li.innerHTML = `
        <div class="source-meta">
          <span class="source-file">${escapeHtml(src.source_file)}</span>
          <span class="source-score">score ${src.score.toFixed(3)}</span>
          <span class="source-score">${escapeHtml(src.chunk_id.slice(0, 8))}&hellip;</span>
        </div>
        <div class="source-text">${escapeHtml(src.text)}</div>
      `;
      list.appendChild(li);
    });
    setVisible(document.getElementById('sourcesBlock'), true);
  } else {
    setVisible(document.getElementById('sourcesBlock'), false);
  }
}

askBtn.addEventListener('click', runQuery);

questionInput.addEventListener('keydown', e => {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    runQuery();
  }
});
