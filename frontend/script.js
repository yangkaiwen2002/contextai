/* ContextAI — frontend logic
 *
 * No framework. Sections:
 *   1. Config & state
 *   2. Markdown renderer
 *   3. Chat rendering
 *   4. Health polling
 *   5. Upload flow
 *   6. Query flow
 *   7. Input auto-resize & key bindings
 */

// ─── 1. Config & state ────────────────────────────────────

const API = 'http://localhost:8000';

let selectedFiles = [];     // files staged for upload
let isThinking   = false;   // prevent concurrent queries

// ─── 2. Minimal markdown renderer ────────────────────────
//
// Handles: headings, bold, italic, inline code, bullet lists,
// ordered lists, and paragraphs. Escapes HTML before applying
// patterns so AI output cannot inject arbitrary markup.

function escapeHtml(str) {
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

/** Convert inline markdown patterns in an already-escaped string. */
function inlineMarkdown(escaped) {
  return escaped
    // inline code  — must come before bold/italic
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    // bold-italic
    .replace(/\*\*\*(.+?)\*\*\*/g, '<strong><em>$1</em></strong>')
    // bold
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    // italic
    .replace(/\*(.+?)\*/g, '<em>$1</em>');
}

/**
 * Render markdown text to an HTML string.
 * Splits on double newlines to find block-level elements, then
 * processes inline patterns per block.
 */
function renderMarkdown(raw) {
  const paragraphs = raw.split(/\n{2,}/);

  const blocks = paragraphs.map(para => {
    const trimmed = para.trim();
    if (!trimmed) return '';

    const lines = trimmed.split('\n');

    // Headings
    if (lines.length === 1) {
      if (trimmed.startsWith('### ')) return `<h4>${inlineMarkdown(escapeHtml(trimmed.slice(4)))}</h4>`;
      if (trimmed.startsWith('## '))  return `<h3>${inlineMarkdown(escapeHtml(trimmed.slice(3)))}</h3>`;
      if (trimmed.startsWith('# '))   return `<h2>${inlineMarkdown(escapeHtml(trimmed.slice(2)))}</h2>`;
    }

    // Unordered list — every line starts with "- " or "* "
    if (lines.every(l => /^[-*]\s/.test(l))) {
      const items = lines
        .map(l => `<li>${inlineMarkdown(escapeHtml(l.replace(/^[-*]\s/, '')))}</li>`)
        .join('');
      return `<ul>${items}</ul>`;
    }

    // Ordered list — every line starts with "N. "
    if (lines.every(l => /^\d+\.\s/.test(l))) {
      const items = lines
        .map(l => `<li>${inlineMarkdown(escapeHtml(l.replace(/^\d+\.\s/, '')))}</li>`)
        .join('');
      return `<ol>${items}</ol>`;
    }

    // Mixed block: join lines with <br>, apply inline markdown
    const html = lines.map(l => inlineMarkdown(escapeHtml(l))).join('<br>');
    return `<p>${html}</p>`;
  });

  return blocks.join('');
}

// ─── 3. Chat rendering ────────────────────────────────────

const chatMessages = document.getElementById('chatMessages');
const emptyState   = document.getElementById('emptyState');

/** Remove the empty state once the first message appears. */
function hideEmptyState() {
  if (emptyState) {
    emptyState.remove();
  }
}

/**
 * Append a user message bubble to the chat.
 * @param {string} text  Plain text from the input box.
 */
function appendUserMessage(text) {
  hideEmptyState();

  const row = document.createElement('div');
  row.className = 'message message--user';
  row.innerHTML = `
    <div class="msg-avatar">You</div>
    <div class="msg-body">
      <div class="msg-bubble">${escapeHtml(text)}</div>
    </div>
  `;
  chatMessages.appendChild(row);
  scrollToBottom();
  return row;
}

/**
 * Append a temporary "Thinking…" bubble.
 * Returns the element so it can be replaced later.
 */
function appendThinkingBubble() {
  hideEmptyState();

  const row = document.createElement('div');
  row.className = 'message message--ai';
  row.id = 'thinkingBubble';
  row.innerHTML = `
    <div class="msg-avatar">C</div>
    <div class="msg-body">
      <div class="msg-bubble">
        <span class="thinking-dots">
          <span></span><span></span><span></span>
        </span>
      </div>
    </div>
  `;
  chatMessages.appendChild(row);
  scrollToBottom();
  return row;
}

/**
 * Replace the thinking bubble with the real AI response.
 * @param {object} data  API response: { answer, sources, confidence, key_context }
 */
function replaceThinkingWithAnswer(data) {
  const thinking = document.getElementById('thinkingBubble');
  if (thinking) thinking.remove();

  const row = document.createElement('div');
  row.className = 'message message--ai';

  // Render answer as markdown
  const answerHtml = renderMarkdown(data.answer || '');

  // Build sources HTML
  let sourcesHtml = '';
  if (data.sources && data.sources.length > 0) {
    // Deduplicate by file name for the pill display, but still show all chunks.
    const pills = data.sources
      .map(s => `<li><span class="source-tag">${escapeHtml(s.file)} · chunk&nbsp;${s.chunk_id}</span></li>`)
      .join('');
    sourcesHtml = `
      <div class="msg-sources">
        <strong>Sources</strong>
        <ul>${pills}</ul>
      </div>
    `;
  }

  row.innerHTML = `
    <div class="msg-avatar">C</div>
    <div class="msg-body">
      <div class="msg-bubble">${answerHtml}</div>
      ${sourcesHtml}
    </div>
  `;
  chatMessages.appendChild(row);
  scrollToBottom();
}

/**
 * Append an error message styled as a system notice.
 * @param {string} message  Error description.
 */
function appendErrorMessage(message) {
  const thinking = document.getElementById('thinkingBubble');
  if (thinking) thinking.remove();

  const row = document.createElement('div');
  row.className = 'message message--ai';
  row.innerHTML = `
    <div class="msg-avatar" style="background:#374151">!</div>
    <div class="msg-body">
      <div class="msg-bubble" style="border-color:#fecaca;color:#dc2626">
        ${escapeHtml(message)}
      </div>
    </div>
  `;
  chatMessages.appendChild(row);
  scrollToBottom();
}

function scrollToBottom() {
  chatMessages.scrollTop = chatMessages.scrollHeight;
}

// ─── 4. Health polling ────────────────────────────────────

const connDot  = document.getElementById('connDot');
const connText = document.getElementById('connText');
const statDocs   = document.getElementById('statDocs');
const statChunks = document.getElementById('statChunks');

async function checkHealth() {
  try {
    const res  = await fetch(`${API}/health`);
    const data = await res.json();

    connDot.className  = 'conn-dot online';
    connText.textContent = 'Connected';
    statDocs.textContent   = data.documents_indexed;
    statChunks.textContent = data.total_chunks;
  } catch {
    connDot.className  = 'conn-dot offline';
    connText.textContent = 'Backend offline';
    statDocs.textContent   = '—';
    statChunks.textContent = '—';
  }
}

checkHealth();
setInterval(checkHealth, 12000);

// ─── 5. Upload flow ───────────────────────────────────────

const fileInput   = document.getElementById('fileInput');
const dropZone    = document.getElementById('dropZone');
const fileList    = document.getElementById('fileList');
const uploadBtn   = document.getElementById('uploadBtn');
const uploadStatus = document.getElementById('uploadStatus');

function renderFileList() {
  fileList.innerHTML = '';
  selectedFiles.forEach((file, idx) => {
    const pill = document.createElement('div');
    pill.className = 'file-pill';
    pill.innerHTML = `
      <span title="${escapeHtml(file.name)}">${escapeHtml(file.name)}</span>
      <button aria-label="Remove ${escapeHtml(file.name)}" data-idx="${idx}">&times;</button>
    `;
    fileList.appendChild(pill);
  });
  uploadBtn.disabled = selectedFiles.length === 0;
}

function addFiles(files) {
  for (const f of files) {
    if (!selectedFiles.find(e => e.name === f.name)) {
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
  addFiles(
    Array.from(e.dataTransfer.files).filter(f => /\.(txt|md)$/i.test(f.name))
  );
});

uploadBtn.addEventListener('click', async () => {
  if (!selectedFiles.length) return;

  uploadBtn.disabled  = true;
  uploadStatus.className = 'upload-status';
  uploadStatus.textContent = `Uploading ${selectedFiles.length} file(s)…`;

  const results = await Promise.allSettled(selectedFiles.map(uploadFile));
  const ok   = results.filter(r => r.status === 'fulfilled').map(r => r.value);
  const fail = results.filter(r => r.status === 'rejected').map(r => r.reason);

  if (fail.length === 0) {
    uploadStatus.className   = 'upload-status ok';
    uploadStatus.textContent = ok.map(r => `✓ ${r.filename} (${r.chunks_created} chunks)`).join('  ');
    selectedFiles = [];
    renderFileList();
  } else {
    uploadStatus.className   = 'upload-status err';
    uploadStatus.textContent =
      ok.map(r => `✓ ${r.filename}`).join(' ') + '  ' +
      fail.map(e => `✗ ${e}`).join('  ');
  }

  uploadBtn.disabled = selectedFiles.length === 0;
  checkHealth();
});

async function uploadFile(file) {
  const fd = new FormData();
  fd.append('file', file);
  const res  = await fetch(`${API}/api/upload`, { method: 'POST', body: fd });
  const data = await res.json();
  if (!res.ok) throw `${file.name}: ${data.detail || res.statusText}`;
  return data;
}

// ─── 6. Query flow ────────────────────────────────────────

const queryInput = document.getElementById('queryInput');
const sendBtn    = document.getElementById('sendBtn');

async function sendMessage() {
  const text = queryInput.value.trim();
  if (!text || isThinking) return;

  // Optimistically clear input and show user message.
  queryInput.value = '';
  autoResizeTextarea();
  appendUserMessage(text);

  isThinking     = true;
  sendBtn.disabled = true;
  appendThinkingBubble();

  try {
    const res = await fetch(`${API}/api/query`, {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify({ query: text, top_k: 5 }),
    });

    const data = await res.json();

    if (!res.ok) {
      appendErrorMessage(data.detail || `Error ${res.status}: ${res.statusText}`);
    } else {
      replaceThinkingWithAnswer(data);
    }
  } catch (err) {
    appendErrorMessage(`Could not reach the backend. Is it running? (${err.message})`);
  } finally {
    isThinking      = false;
    sendBtn.disabled  = false;
    queryInput.focus();
  }
}

sendBtn.addEventListener('click', sendMessage);

// ─── 7. Input auto-resize & key bindings ──────────────────

function autoResizeTextarea() {
  queryInput.style.height = 'auto';
  queryInput.style.height = Math.min(queryInput.scrollHeight, 160) + 'px';
}

queryInput.addEventListener('input', autoResizeTextarea);

queryInput.addEventListener('keydown', e => {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    sendMessage();
  }
});
