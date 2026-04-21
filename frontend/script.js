/* ContextAI Debug Console — frontend logic
 *
 * Sections:
 *   1.  Config & state
 *   2.  Utilities (escapeHtml, markdown, score colour)
 *   3.  Panel renderers
 *       3a. Answer panel
 *       3b. Confidence panel
 *       3c. Agent timeline
 *       3d. Retrieval candidates
 *       3e. Decision engine
 *       3f. Raw trace
 *   4.  Main renderResults()
 *   5.  Query flow
 *   6.  Health polling
 *   7.  Upload flow
 *   8.  Session management
 *   9.  Input resize & key bindings
 */

// ── 1. Config & state ────────────────────────────────────────────────────────

const API = 'http://localhost:8000';

let isRunning  = false;
let sessionId  = localStorage.getItem('contextai_session') || null;
let activeIter = 0;            // which retrieval-iteration tab is shown
let lastData   = null;         // most recent QueryResponse

// ── 2. Utilities ─────────────────────────────────────────────────────────────

function esc(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

/* Minimal markdown → HTML (heading, bold, italic, code, lists, paragraphs). */
function md(raw) {
  return raw.split(/\n{2,}/).map(para => {
    const t = para.trim();
    if (!t) return '';
    const lines = t.split('\n');
    const inline = s => esc(s)
      .replace(/`([^`]+)`/g, '<code>$1</code>')
      .replace(/\*\*\*(.+?)\*\*\*/g, '<strong><em>$1</em></strong>')
      .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
      .replace(/\*(.+?)\*/g,     '<em>$1</em>');

    if (lines.length === 1) {
      if (t.startsWith('### ')) return `<h4>${inline(t.slice(4))}</h4>`;
      if (t.startsWith('## '))  return `<h3>${inline(t.slice(3))}</h3>`;
      if (t.startsWith('# '))   return `<h2>${inline(t.slice(2))}</h2>`;
    }
    if (lines.every(l => /^[-*]\s/.test(l))) {
      return `<ul>${lines.map(l => `<li>${inline(l.replace(/^[-*]\s/, ''))}</li>`).join('')}</ul>`;
    }
    if (lines.every(l => /^\d+\.\s/.test(l))) {
      return `<ol>${lines.map(l => `<li>${inline(l.replace(/^\d+\.\s/, ''))}</li>`).join('')}</ol>`;
    }
    return `<p>${lines.map(inline).join('<br>')}</p>`;
  }).join('');
}

/* Return a CSS class suffix based on a 0–1 score. */
function scoreClass(v) {
  return v >= 0.65 ? 'hi' : v >= 0.38 ? 'mid' : 'lo';
}

/* Percent string from 0–1 float. */
function pct(v) { return `${Math.round(v * 100)}%`; }

/* Score bar HTML. */
function scoreBar(value, cls) {
  const c = cls || scoreClass(value);
  return `
    <div class="score-bar-track">
      <div class="score-bar-fill ${c}" style="inline-size:${Math.max(pct(value), '3%')}"></div>
    </div>`;
}

/* Confidence badge HTML. */
function confBadge(value, label) {
  const tier = label || (value >= 0.72 ? 'high' : value >= 0.45 ? 'medium' : 'low');
  const cls  = tier === 'high' ? 'high' : tier === 'medium' ? 'medium' : 'low';
  return `<span class="badge badge--${cls}">${pct(value)} ${tier.toUpperCase()}</span>`;
}

// ── 3a. Answer panel ─────────────────────────────────────────────────────────

function renderAnswer(data) {
  const badges = document.getElementById('answerBadges');
  const body   = document.getElementById('answerBody');

  const cb = data.confidence_breakdown;
  badges.innerHTML = [
    confBadge(data.confidence, cb?.retrieval_label),
    `<span class="badge badge--neutral">⏱ ${Math.round(data.latency_ms)}ms</span>`,
    `<span class="badge badge--neutral">↺ ${data.iterations} iter</span>`,
  ].join('');

  let html = md(data.answer || '');

  if (data.key_context) {
    html += `
      <div class="answer-key-context">
        <span class="answer-key-context-label">Key context</span>
        ${esc(data.key_context)}
      </div>`;
  }

  body.innerHTML = html;
}

// ── 3b. Confidence panel ─────────────────────────────────────────────────────

function renderConfidence(cb, blended) {
  const body = document.getElementById('confidenceBody');
  if (!cb) {
    body.innerHTML = `<span style="color:var(--text-faint);font-size:0.8rem">No data</span>`;
    return;
  }

  const row = (label, val) => {
    const c = scoreClass(val);
    return `
      <div class="conf-item">
        <div class="conf-item-header">
          <span class="conf-item-label">${label}</span>
          <span class="conf-item-value ${c}">${pct(val)}</span>
        </div>
        ${scoreBar(val, c)}
      </div>`;
  };

  body.innerHTML = `
    <div class="conf-row">
      ${row('Retrieval', cb.retrieval)}
      ${row('LLM self-report', cb.llm)}
      <div class="conf-divider"></div>
      ${row('Blended (0.6×llm + 0.4×ret)', cb.blended)}
    </div>`;
}

// ── 3c. Agent timeline ───────────────────────────────────────────────────────

function renderTimeline(data) {
  const body = document.getElementById('timelineBody');
  const meta = document.getElementById('timelineMeta');
  const trace = data.reasoning_trace || [];

  meta.textContent = `${data.iterations} iter · ${Math.round(data.latency_ms)}ms`;

  if (!trace.length) {
    body.innerHTML = `<span style="color:var(--text-faint);font-size:0.8rem">No trace</span>`;
    return;
  }

  const dotClass = { search: 'search', evaluate: 'evaluate', synthesize: 'synthesize' };
  const dotLabel = { search: 'S', evaluate: 'E', synthesize: '✓' };

  const steps = trace.map(step => {
    const dc = dotClass[step.action] || 'search';
    const dl = dotLabel[step.action] || step.step;

    let content = `<div class="timeline-action">${esc(step.action)}</div>`;

    if (step.query) {
      content += `<div class="timeline-query">"${esc(step.query)}"</div>`;
    }
    if (step.result_count != null) {
      content += `<div class="timeline-note">${step.result_count} candidates retrieved</div>`;
    }
    if (step.note) {
      // Highlight evaluation result
      if (step.action === 'evaluate') {
        const sufficient = /has_enough=true/.test(step.note);
        const label  = sufficient ? 'sufficient' : 'insufficient';
        const cls    = sufficient ? 'sufficient' : 'insufficient';
        const icon   = sufficient ? '✓' : '↻';
        content += `<div class="timeline-eval ${cls}">${icon} ${label}</div>`;
        const confMatch = step.note.match(/confidence=([\d.]+)/);
        if (confMatch) {
          content += `<div class="timeline-note">confidence ${confMatch[1]}</div>`;
        }
      } else {
        content += `<div class="timeline-note">${esc(step.note)}</div>`;
      }
    }

    return `
      <div class="timeline-step">
        <div class="timeline-dot timeline-dot--${dc}">${dl}</div>
        <div class="timeline-content">${content}</div>
      </div>`;
  });

  body.innerHTML = `<div class="timeline">${steps.join('')}</div>`;
}

// ── 3d. Retrieval candidates ──────────────────────────────────────────────────

function renderRetrieval(agentIterations) {
  const meta = document.getElementById('retrievalMeta');
  const body = document.getElementById('retrievalBody');

  if (!agentIterations || agentIterations.length === 0) {
    meta.textContent = '';
    body.innerHTML = `<span style="color:var(--text-faint);font-size:0.8rem">No retrieval data</span>`;
    return;
  }

  const totalCandidates = agentIterations.reduce((s, i) => s + i.candidates.length, 0);
  meta.textContent = `${totalCandidates} candidates across ${agentIterations.length} search${agentIterations.length > 1 ? 'es' : ''}`;

  // Build tabs if more than one iteration.
  let tabsHtml = '';
  if (agentIterations.length > 1) {
    const tabs = agentIterations.map((iter, idx) =>
      `<button class="iter-tab ${idx === activeIter ? 'active' : ''}"
               onclick="switchIterTab(${idx})"
               data-iter="${idx}">
         Search ${iter.number}
       </button>`
    ).join('');
    tabsHtml = `<div class="iter-tabs" id="iterTabs">${tabs}</div>`;
  }

  body.innerHTML = tabsHtml + `<div id="iterCandidates"></div>`;
  renderIterCandidates(agentIterations);
}

function switchIterTab(idx) {
  activeIter = idx;
  document.querySelectorAll('.iter-tab').forEach((btn, i) => {
    btn.classList.toggle('active', i === idx);
  });
  if (lastData) renderIterCandidates(lastData.agent_iterations);
}

function renderIterCandidates(agentIterations) {
  const container = document.getElementById('iterCandidates');
  if (!container) return;

  const iter = agentIterations[activeIter];
  if (!iter || !iter.candidates.length) {
    container.innerHTML = `<span style="color:var(--text-faint);font-size:0.8rem">No candidates</span>`;
    return;
  }

  const queryHtml = `
    <div style="margin-block-end:0.65rem;font-size:0.78rem;color:var(--text-muted)">
      Query: <em style="color:var(--text)">"${esc(iter.query)}"</em>
      ${iter.evaluation
        ? `&nbsp;·&nbsp;<span class="timeline-eval ${iter.evaluation === 'sufficient' ? 'sufficient' : 'insufficient'}">${iter.evaluation}</span>`
        : ''}
    </div>`;

  const cards = iter.candidates.map((c, i) => {
    const vectorPct = pct(c.vector_score);
    const bm25Pct   = pct(c.bm25_score);
    const rrfPct    = pct(c.rrf_score);
    const vc = scoreClass(c.vector_score);
    const bc = scoreClass(c.bm25_score);
    const rc = scoreClass(c.rrf_score);

    return `
      <div class="chunk-card">
        <div class="chunk-card-header">
          <span class="chunk-rank">#${i + 1}</span>
          <span class="chunk-file">${esc(c.file)}</span>
          <span class="chunk-id">${esc(c.chunk_id.slice(0, 8))}…</span>
        </div>
        <div class="chunk-card-scores">
          <div class="score-row">
            <span class="score-row-label">vector sim</span>
            ${scoreBar(c.vector_score, vc)}
            <span class="score-row-value">${vectorPct}</span>
          </div>
          <div class="score-row">
            <span class="score-row-label">bm25</span>
            ${scoreBar(c.bm25_score, bc)}
            <span class="score-row-value">${bm25Pct}</span>
          </div>
          <div class="score-row">
            <span class="score-row-label">rrf (fused)</span>
            ${scoreBar(c.rrf_score, rc)}
            <span class="score-row-value">${rrfPct}</span>
          </div>
        </div>
        <div class="chunk-preview">${esc(c.preview)}</div>
      </div>`;
  }).join('');

  container.innerHTML = queryHtml + cards;
}

// ── 3e. Decision engine ───────────────────────────────────────────────────────

function renderDecision(reranked) {
  const body = document.getElementById('decisionBody');

  if (!reranked || reranked.length === 0) {
    body.innerHTML = `<span style="color:var(--text-faint);font-size:0.8rem">No data</span>`;
    return;
  }

  const cards = reranked.map((c, i) => {
    const dc  = scoreClass(c.decision_score);
    const rc  = scoreClass(c.rrf_score);
    const tc  = c.term_coverage;
    const tcc = scoreClass(tc);

    return `
      <div class="chunk-card">
        <div class="chunk-card-header">
          <span class="chunk-rank">#${i + 1}</span>
          <span class="chunk-file">${esc(c.file)}</span>
          <span class="decision-score-big ${dc}" style="margin-inline-start:auto">${pct(c.decision_score)}</span>
        </div>
        <div class="chunk-card-scores">
          <div class="score-row">
            <span class="score-row-label">rrf input</span>
            ${scoreBar(c.rrf_score, rc)}
            <span class="score-row-value">${pct(c.rrf_score)}</span>
          </div>
          <div class="score-row">
            <span class="score-row-label">term coverage</span>
            ${scoreBar(tc, tcc)}
            <span class="score-row-value">${pct(tc)}</span>
          </div>
          <div class="score-row">
            <span class="score-row-label">decision score</span>
            ${scoreBar(c.decision_score, dc)}
            <span class="score-row-value">${pct(c.decision_score)}</span>
          </div>
        </div>
        <div class="chunk-card-header" style="background:#fff;border-block-start:none;border-block-end:none;gap:0.4rem">
          <span style="font-size:0.68rem;color:var(--text-faint)">formula: 0.65×rrf + 0.25×term_cov + 0.10×len</span>
          <span class="length-pill ${c.length_ok ? 'ok' : 'bad'}" style="margin-inline-start:auto">
            len ${c.length_ok ? '✓' : '✗'}
          </span>
        </div>
        <div class="chunk-preview">${esc(c.preview)}</div>
      </div>`;
  }).join('');

  body.innerHTML = cards;
}

// ── 3f. Raw trace ─────────────────────────────────────────────────────────────

function renderRawTrace(data) {
  const pre = document.getElementById('traceBody');

  const payload = {
    latency_ms:          data.latency_ms,
    iterations:          data.iterations,
    confidence:          data.confidence,
    confidence_breakdown:data.confidence_breakdown,
    reasoning_trace:     data.reasoning_trace,
    agent_iterations:    (data.agent_iterations || []).map(iter => ({
      number:           iter.number,
      query:            iter.query,
      evaluation:       iter.evaluation,
      eval_confidence:  iter.eval_confidence,
      candidates_count: iter.candidates?.length ?? 0,
    })),
    reranked_count: data.reranked_chunks?.length ?? 0,
  };

  pre.textContent = JSON.stringify(payload, null, 2);
}

// ── 4. Main renderResults ─────────────────────────────────────────────────────

function renderResults(data) {
  lastData   = data;
  activeIter = 0;

  renderAnswer(data);
  renderConfidence(data.confidence_breakdown, data.confidence);
  renderTimeline(data);
  renderRetrieval(data.agent_iterations);
  renderDecision(data.reranked_chunks);
  renderRawTrace(data);

  document.getElementById('emptyState').classList.add('hidden');
  document.getElementById('loadingState').classList.add('hidden');
  document.getElementById('resultsArea').classList.remove('hidden');
}

function showLoading() {
  document.getElementById('emptyState').classList.add('hidden');
  document.getElementById('resultsArea').classList.add('hidden');
  document.getElementById('loadingState').classList.remove('hidden');
}

function showError(msg) {
  document.getElementById('loadingState').classList.add('hidden');
  // Show error in answer panel without wiping other panels.
  document.getElementById('resultsArea').classList.remove('hidden');
  document.getElementById('answerBadges').innerHTML = `<span class="badge badge--low">ERROR</span>`;
  document.getElementById('answerBody').innerHTML =
    `<p style="color:var(--score-lo)">${esc(msg)}</p>`;
}

// ── 5. Query flow ─────────────────────────────────────────────────────────────

const queryInput = document.getElementById('queryInput');
const runBtn     = document.getElementById('runBtn');

async function runQuery() {
  const text = queryInput.value.trim();
  if (!text || isRunning) return;

  isRunning        = true;
  runBtn.disabled  = true;
  showLoading();

  try {
    const body = { query: text, top_k: 5 };
    if (sessionId) body.session_id = sessionId;

    const res  = await fetch(`${API}/api/query`, {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify(body),
    });
    const data = await res.json();

    if (!res.ok) {
      showError(data.detail || `Error ${res.status}: ${res.statusText}`);
    } else {
      renderResults(data);
    }
  } catch (err) {
    showError(`Cannot reach backend. Is it running? (${err.message})`);
  } finally {
    isRunning       = false;
    runBtn.disabled = false;
    queryInput.focus();
  }
}

runBtn.addEventListener('click', runQuery);

// ── 6. Health polling ─────────────────────────────────────────────────────────

const connDot    = document.getElementById('connDot');
const connText   = document.getElementById('connText');
const statDocs   = document.getElementById('statDocs');
const statChunks = document.getElementById('statChunks');

async function checkHealth() {
  try {
    const res  = await fetch(`${API}/health`);
    const data = await res.json();
    connDot.className    = 'conn-dot online';
    connText.textContent = 'Connected';
    statDocs.textContent   = data.documents_indexed;
    statChunks.textContent = data.total_chunks;
  } catch {
    connDot.className    = 'conn-dot offline';
    connText.textContent = 'Backend offline';
    statDocs.textContent   = '—';
    statChunks.textContent = '—';
  }
}

checkHealth();
setInterval(checkHealth, 12000);

// ── 7. Upload flow ────────────────────────────────────────────────────────────

const fileInput    = document.getElementById('fileInput');
const dropZone     = document.getElementById('dropZone');
const fileList     = document.getElementById('fileList');
const uploadBtn    = document.getElementById('uploadBtn');
const uploadStatus = document.getElementById('uploadStatus');

let selectedFiles = [];

function renderFileList() {
  fileList.innerHTML = '';
  selectedFiles.forEach((f, idx) => {
    const pill = document.createElement('div');
    pill.className = 'file-pill';
    pill.innerHTML = `
      <span title="${esc(f.name)}">${esc(f.name)}</span>
      <button data-idx="${idx}" aria-label="Remove">&times;</button>`;
    fileList.appendChild(pill);
  });
  uploadBtn.disabled = selectedFiles.length === 0;
}

function addFiles(files) {
  for (const f of files) {
    if (!selectedFiles.find(e => e.name === f.name)) selectedFiles.push(f);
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

dropZone.addEventListener('dragover', e => { e.preventDefault(); dropZone.classList.add('drag-over'); });
['dragleave', 'dragend'].forEach(ev => dropZone.addEventListener(ev, () => dropZone.classList.remove('drag-over')));
dropZone.addEventListener('drop', e => {
  e.preventDefault();
  dropZone.classList.remove('drag-over');
  addFiles(Array.from(e.dataTransfer.files).filter(f => /\.(txt|md)$/i.test(f.name)));
});

uploadBtn.addEventListener('click', async () => {
  if (!selectedFiles.length) return;
  uploadBtn.disabled    = true;
  uploadStatus.className   = 'upload-status';
  uploadStatus.textContent = `Uploading ${selectedFiles.length} file(s)…`;

  const results = await Promise.allSettled(selectedFiles.map(uploadFile));
  const ok   = results.filter(r => r.status === 'fulfilled').map(r => r.value);
  const fail = results.filter(r => r.status === 'rejected').map(r => r.reason);

  if (!fail.length) {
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

// ── 8. Session management ─────────────────────────────────────────────────────

const sessionBtn  = document.getElementById('sessionBtn');
const sessionInfo = document.getElementById('sessionInfo');

function renderSessionInfo() {
  sessionInfo.textContent = sessionId ? `${sessionId.slice(0, 8)}…` : 'No session';
  sessionBtn.textContent  = sessionId ? 'New session' : 'Start session';
}

async function startNewSession() {
  try {
    const res  = await fetch(`${API}/api/memory/session`, { method: 'POST' });
    const data = await res.json();
    sessionId  = data.session_id;
    localStorage.setItem('contextai_session', sessionId);
  } catch {
    sessionId = null;
    localStorage.removeItem('contextai_session');
  }
  renderSessionInfo();
}

sessionBtn.addEventListener('click', startNewSession);
if (!sessionId) startNewSession(); else renderSessionInfo();

// ── 9. Input resize & key bindings ────────────────────────────────────────────

function autoResize() {
  queryInput.style.height = 'auto';
  queryInput.style.height = Math.min(queryInput.scrollHeight, 120) + 'px';
}

queryInput.addEventListener('input', autoResize);
queryInput.addEventListener('keydown', e => {
  if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); runQuery(); }
});
