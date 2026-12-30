'use strict'
const $ = (id) => document.getElementById(id),
  esc = (s) =>
    String(s ?? '').replace(
      /[&<>"']/g,
      (k) =>
        ({
          '&': '&amp;',
          '<': '&lt;',
          '>': '&gt;',
          '"': '&quot;',
          "'": '&#39;',
        })[k],
    )
const paths = {
  chat: 'M21 14a4 4 0 0 1-4 4H9l-6 4V7a4 4 0 0 1 4-4h10a4 4 0 0 1 4 4z M7 9h10 M7 13h6',
  books: 'M3 4h4v16H3z M10 4v16 M13 5l5-1 4 15-5 1z',
  chart: 'M3 3v18h18 M8 16v-5 M13 16V6 M18 16V9',
  upload: 'M12 16V3 M7 8l5-5 5 5 M4 14v6h16v-6',
  down: 'm6 9 6 6 6-6',
  up: 'M12 20V4 M5 11l7-7 7 7',
  plus: 'M12 5v14 M5 12h14',
  close: 'M6 6l12 12 M6 18 18 6',
  search: 'M18 10a8 8 0 1 1-16 0 8 8 0 1 1 16 0 M16 16l6 6',
  lock: 'M5 10h14v11H5z M8 10V7a4 4 0 1 1 8 0v3 M12 14v3',
  external: 'M14 4h6v6 M20 4 10 14 M10 5H4v15h15v-6',
  panel: 'M3 4h18v16H3z M15 4v16',
  rail: 'M3 4h18v16H3z M9 4v16',
  inspect: 'M12 2 3 6v6q0 6 9 10 9-4 9-10V6Z M8 12l3 3 5-6',
  layers: 'M2 7l10-5 10 5-10 5z M2 12l10 5 10-5 M2 17l10 5 10-5',
  globe:
    'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M2 12h20 M12 2q-8 10 0 20 8-10 0-20',
  settings:
    'M3 6h5m5 0h8M3 17h9m5 0h4M13 6a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0 M17 17a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0',
  lease: 'M2 11 12 3l10 8 M5 9v12h14V9 M10 21v-7h4v7',
  api: 'm7 7-5 5 5 5 M17 7l5 5-5 5 M14 4l-4 16',
  travel: 'M4 7h16q2 0 2 2v10H2V9q0-2 2-2 M8 7V4h8v3 M7 8v10M17 8v10',
  warranty:
    'M4 4h16v13H4z M16 14v7l-3-2-3 2v-7 M17 11a4 4 0 1 1-8 0 4 4 0 1 1 8 0',
  handbook: 'M12 6Q7 2 2 5v14q5-3 10 1 5-4 10-1V5q-5-3-10 1v14',
  general: 'M5 2h9l5 5v15H5z M14 2v6h5 M9 12h6M9 16h4',
  arrow: 'M5 12h14m-5-5 5 5-5 5',
  go: 'M6 18 18 6M7 6h11v11',
  play: 'M6 3v18l15-9z',
  time: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M12 6v6l4 3',
  copy: 'M8 8h12v13H8zM4 15H3V3h12v1',
  edit: 'M3 21l5-1L21 7l-4-4L4 16z M14 6l4 4',
  trash: 'M4 6h16M6 6l1 15h10l1-15M9 6V3h6v3m-5 4v7m4-7v7',
  check: 'M4 12l5 5L20 6',
  new: 'M13 4H4v16h16v-9 M12 12l9-9m-7 0h7v7',
  pin: 'M20 10q0 5-8 12-8-7-8-12a8 8 0 1 1 16 0 M15 10a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
}
const ic = (k) =>
  `<i><svg viewBox="0 0 24 24" aria-hidden="true"><path d="${paths[k] || paths.general}"/></svg></i>`
document
  .querySelectorAll('[data-i]')
  .forEach((el) => (el.outerHTML = ic(el.dataset.i)))
const topic = {
  lease: '住房租赁',
  api: 'API 文档',
  travel: '差旅报销',
  handbook: '员工手册',
  warranty: '售后保修',
  general: '通用文档',
}
const scope = {
  BJ: '北京',
  CA: '加州',
  HK: '香港',
  plus: 'Plus',
  standard: 'Standard',
  v1: 'v1',
  v2: 'v2',
  '*': '通用标准',
  '': '范围未指定',
}
const kind = {
  official: '官方资料',
  personal: '自有资料',
  example: '示例制度',
  document: '当前文档',
  web: '网页原文',
}
const modes = { keyword: '关键词检索', hybrid: '混合检索', vector: '向量检索' }
const state = {
  doc: null,
  ws: null,
  provider: 'local',
  online: true,
  documentOnly: false,
  terms: '',
  tab: 'sources',
  active: -1,
  turns: [],
  role: 'document',
  session: '',
  busy: false,
  focusPoint: null,
  lib: [],
}
const newSession = () => crypto.randomUUID()
const option = (k, t) => `<option value="${esc(k)}">${esc(t)}</option>`
const options = (obj) =>
  Object.entries(obj)
    .map(([k, v]) => option(k, v))
    .join('')
const btn = (a, label, cls = 'textbtn', extra = '') =>
  `<button type="button" data-action="${a}" class="${cls}" ${extra}>${label}</button>`
const iconBtn = (a, k, title, cls = '') =>
  btn(a, ic(k), 'icon ' + cls, `title="${title}" aria-label="${title}"`)
const label = (r) =>
  r.topic === 'general'
    ? topic.general
    : [topic[r.topic], scope[r.scope]].filter(Boolean).join(' · ')
const file = (r) => `<span class="file ${esc(r.topic)}">${ic(r.topic)}</span>`
const badge = (r) => `<span class="badge ${r.kind}">${kind[r.kind]}</span>`
const nice = (s) => s.replace(/\.(md|txt|pdf|docx|png|jpe?g|heic|heif)$/i, '')
const short = (s) =>
  s
    .replace(/(^|\n)#+\s*/g, ' ')
    .replace(/\n/g, ' ')
    .trim()
function marked(t, terms = []) {
  const safe = terms
    .filter(Boolean)
    .slice(0, 30)
    .sort((a, b) => b.length - a.length)
    .map((k) => String(k).replace(/[.*+?^{}$()|[\]\\]/g, '\\$&'))
  if (!safe.length) return esc(t)
  return String(t)
    .split(new RegExp('(' + safe.join('|') + ')', 'ig'))
    .map((p, i) => (i % 2 ? '<mark>' + esc(p) + '</mark>' : esc(p)))
    .join('')
}
function link(url, title) {
  try {
    if (new URL(url).protocol === 'https:')
      return `<a href="${esc(url)}" target="_blank" rel="noreferrer noopener">${esc(title || new URL(url).hostname)} ${ic('external')}</a>`
  } catch {}
  return ''
}
let toastTimer
function toast(s) {
  $('toast').textContent = s
  $('toast').hidden = false
  clearTimeout(toastTimer)
  toastTimer = setTimeout(() => ($('toast').hidden = true), 3700)
}
function modal(title, body) {
  if (guide.speaking?.button?.closest('dialog')) stopSpeaking()
  $('dt').textContent = title
  $('body').innerHTML = body
  if (!$('dialog').open) $('dialog').showModal()
  $('dialog').scrollTop = 0
}
const close = () => $('dialog').close()
async function api(path, opts = {}) {
  const res = await fetch('/api/' + path, opts)
  const json = await res.json()
  if (!res.ok)
    throw new Error(
      typeof json.detail === 'string'
        ? json.detail
        : '请求失败，请检查输入或服务状态。',
    )
  return json
}
function page(key) {
  if (!$('reader').hidden) stopSpeaking()
  if ($('dialog').open) close()
  const hash =
    key === 'reader' || key === 'chat' ? '#' + key + '/' + state.doc.id : ''
  if (location.hash !== hash)
    history.replaceState(null, '', location.pathname + location.search + hash)
  $('model').hidden = key !== 'chat'
  document.body.dataset.view = key
  document
    .querySelectorAll('nav button')
    .forEach((b) =>
      b.classList.toggle(
        'on',
        b.dataset.page === (['chat', 'reader'].includes(key) ? 'home' : key),
      ),
    )
  for (const name of ['home', 'reader', 'chat', 'library', 'bench'])
    $(name).hidden = key !== name
  if (key === 'home' && state.ws) landing()
  if (key === 'library') loadLibrary()
  if (key === 'bench' && !$('scores').innerHTML)
    $('scores').innerHTML =
      '<div class="sheet"><h3>评估范围</h3><p class="muted">识别文件范围，从知识库查找预先标注的目标条目。评估资料排名，不调用生成模型，也不评价答案正确性。</p></div>'
}
function drawList() {
  const q = $('filter').value.toLowerCase()
  const docs = ordered().filter((d) =>
    (d.title + label(d)).toLowerCase().includes(q),
  )
  let html = ''
  for (const group of [0, 1, 2]) {
    const list = docs.filter(
      (d) => (d.sample ? 2 : d.role === 'reference' ? 1 : 0) === group,
    )
    if (!list.length && (group !== 0 || q)) continue
    html += `<div class="caption">${['我的文档', '我的知识库', '示例文档'][group]} <span class="count">${list.length}</span></div>`
    if (!list.length)
      html += btn('upload', ic('upload') + '拖入或上传文件', 'drop')
    for (const d of list)
      html += btn(
        'doc',
        file(d) +
          `<div><b>${esc(nice(d.title))}</b><small>${esc(label(d))}</small></div>`,
        'docbtn ' + (state.doc?.id === d.id ? 'current' : ''),
        `data-id="${d.id}" title="${esc(d.title)}"`,
      )
  }
  $('list').innerHTML = html || '<p class="note">未找到匹配文档</p>'
}
function modelUI() {
  $('model').innerHTML =
    esc(state.ws.providers[state.provider].name) + ic('down')
  $('online').setAttribute('aria-pressed', state.online)
  $('online').innerHTML = state.documentOnly
    ? ic('handbook') + '只看文件'
    : ic('globe') + '联网搜索'
  $('online').title = state.documentOnly ? '更改回答依据' : '开启或关闭联网搜索'
  $('notice').textContent =
    (['local', 'extract'].includes(state.provider)
      ? '本机处理'
      : '云端生成 · 将发送问题与相关片段') +
    (state.online
      ? state.terms
        ? ' · 搜索词已自定义'
        : ' · 仅用公开主题词联网'
      : state.documentOnly
        ? ' · 只看这份文件，不搜索网页'
        : ' · 文件和知识库，不搜索网页') +
    ' · 重要信息请核对原文'
}
async function init(preferred) {
  state.ws = await api('workspace')
  $('total').textContent = state.ws.total
  $('files').accept =
    '.md,.txt,.pdf,.docx' +
    (state.ws.local_ocr ? ',.jpg,.jpeg,.png,.heic,.heif' : '')
  if (!state.ws.providers[state.provider].enabled) state.provider = 'extract'
  if (!state.ws.embedding.available) {
    $('mode').value = 'keyword'
    for (const k of ['mode', 'libmode'])
      for (const o of $(k).options) o.disabled = o.value !== 'keyword'
  }
  modelUI()
  const doc =
    state.ws.documents.find(
      (d) => d.id === (preferred || localStorage.getItem('last-doc')),
    ) || state.ws.documents[0]
  if (preferred && doc?.id === preferred)
    await selectDoc(doc.id, location.hash === '#chat/' + doc.id)
  else page('home')
}
let seq = 0
async function selectDoc(id, chat = false) {
  const n = ++seq
  const d = await api('documents/' + id)
  if (n !== seq) return
  state.doc = d
  state.focusPoint = null
  state.terms = ''
  state.tab = 'sources'
  localStorage.setItem('last-doc', d.id)
  state.session =
    (d.sample
      ? sessionStorage.getItem('sample-' + d.id)
      : d.history.at(-1)?.session_id) || newSession()
  if (d.sample) sessionStorage.setItem('sample-' + d.id, state.session)
  state.turns = d.history.filter((r) => r.session_id === state.session)
  state.active = state.turns.length - 1
  restoreContext()
  $('question').value = ''
  $('question').style.height = ''
  $('chat').classList.remove('showRail', 'showRight')
  drawList()
  modelUI()
  drawTitle()
  evidence()
  if (d.reading?.points?.length && !chat)
    return openReading(
      true,
      location.hash === opened?.[0] && opened[2] ? Number(opened[2]) - 1 : null,
    )
  page('chat')
  renderFeed()
}
function drawTitle() {
  let d = state.doc
  $('subtop').innerHTML =
    `<div class="line">${iconBtn('rail', 'rail', '文档列表', 'mobile')}${btn('read', esc(nice(d.title)), 'rowtitle', 'title="查看原文"')}${d.sample ? '<span class="badge example wide">示例</span>' : ''}</div>
 <div class="line actions">${btn('read', ic('general') + '<span class="wide">原文</span>', 'textbtn', 'title="原文"')}${iconBtn('sessions', 'time', '历史对话')}${iconBtn('new', 'new', '新对话')}${!d.sample ? iconBtn('delete', 'trash', '移除文档') : ''}${iconBtn('panel', 'panel', '查看来源', $('chat').classList.contains('fold') ? '' : 'mobile')}</div>`
}
function questions() {
  let d = state.doc
  if (d.questions.length) return d.questions
  let similar = state.ws.documents.find(
    (r) => r.sample && r.topic === d.topic && r.scope === d.scope,
  )
  return [
    '这份文件里，我最需要留意什么？',
    ...(similar?.questions.slice(0, 2) || [
      '有哪些重要日期和金额？',
      '我需要准备哪些材料？',
    ]),
  ]
}
function renderFeed() {
  const d = state.doc
  $('feed').innerHTML = state.turns.length
    ? state.turns.map(turnHTML).join('')
    : `<div class="intro">
 <img alt="" src="/reading.svg"><h1>想了解这份文档的什么内容？</h1>
 <p>${d.references.length ? '结合原文和 ' + d.references.length + ' 条相关资料回答，点击引用可核对出处。' : '从这份文档中查找答案，点击引用可核对原文。'}</p>
 <div class="prompts">${questions()
   .map((q, i) =>
     btn(
       'suggest',
       ic(['chat', 'inspect', 'search'][i]) + esc(q) + ic('go'),
       'suggest',
       `data-i="${i}"`,
     ),
   )
   .join('')}</div></div>`
  if (state.turns.length) {
    const feed = $('feed')
    const latest = feed.querySelector('.turn:last-child .review-answer')
    feed.scrollTop = latest
      ? feed.scrollTop +
        latest.getBoundingClientRect().top -
        feed.getBoundingClientRect().top -
        56
      : feed.scrollHeight
  }
}
function cite(n, i) {
  return btn(
    'cite',
    n,
    'ref',
    `data-i="${i}" data-n="${n - 1}" aria-label="查看引用 ${n}"`,
  )
}
function reviewHTML(turn, index) {
  const sources = (item) =>
    item.sources
      .map((n) => {
        const s = turn.sources[n - 1]
        const label = s.title.toLowerCase().endsWith('.pdf')
          ? '第 ' + s.page + ' 页'
          : '原文'
        if (index === null) return inlineSource(s)
        return btn(
          'cite',
          ic('handbook') + esc(label) + ' [' + n + ']',
          'review-quote',
          `data-i="${index}" data-n="${n - 1}" aria-label="查看${label}引用 ${n}"`,
        )
      })
      .join('')
  return `<div class="review-answer"><h3>${esc(turn.review_summary)}</h3>${turn.review_items
    .map(
      (item, k) => `
    <section><h4>${k + 1}. ${esc(item.title)}</h4>
    <p>${esc(item.answer)}</p>
    <p class="review-action"><b>下一步</b>${esc(item.action)}</p>
    <div class="review-sources">${sources(item)}</div></section>`,
    )
    .join('')}</div>`
}
function linkedSource(turn, n) {
  return turn.claims.some((c) => c.source === n || c.sources?.includes(n))
}
function turnHTML(t, i) {
  const model = t.review_items
    ? '逐项核对原文 · 未调用模型'
    : t.call?.model || (t.status === 'excerpt' ? '原文摘录' : '检索结果')
  const comparison = (t.comparisons || [])
    .map(
      (x) =>
        `<div class="compare"><b>${ic('inspect')} 条款对照</b><br>${esc(x.text)} ${x.sources.map((n) => cite(n, i)).join('')}</div>`,
    )
    .join('')
  const refPoint = t.reading_point
  const attached = refPoint && state.doc.reading?.points[stepIndex(t)]
  const from = (r) =>
    ({
      document: '您这份文件',
      official: '参考资料',
      personal: '您的资料',
      web: '网上查到的原文',
      example: '示例资料',
    })[r.kind]
  const context =
    attached &&
    attached.title === refPoint.title &&
    (!t.source_scope || t.source_scope === 'all') &&
    attached.quotes.every((q, k) => t.sources[k]?.text === q.text) &&
    !t.claims.some((c) => t.sources[c.source - 1]?.kind === 'document') &&
    t.claims.length &&
    !/(只|仅)(能|想|需要)?(根据|按|引用|用|从|考虑|参考|依据|看|读)/.test(
      t.question,
    )
      ? `<div class="guide-context"><b>您正在看的条款</b><p>${esc(attached.plain)} ${attached.quotes.map((q, k) => (t.sources[k]?.text === q.text ? cite(k + 1, i) : '')).join('')}</p></div>`
      : ''
  return `<article class="turn"><div class="ask">${esc(t.question)}</div><div class="answername"><img src="/mark.svg" alt="">ContextAI <small>${esc(model)}</small></div>
 ${context}
 ${t.review_items ? reviewHTML(t, i) : t.claims.length ? t.claims.map((c, j) => `${j === 0 || t.sources[t.claims[j - 1].source - 1].kind !== t.sources[c.source - 1].kind ? '<b class="claim-from">' + from(t.sources[c.source - 1]) + '</b>' : ''}<p>${esc(c.text)}${cite(c.source, i)}</p>`).join('') : `<p>${esc(t.answer)}</p>`}
 ${comparison}
 <div class="line">${btn('turn', ic('books') + '查看资料', 'textbtn', `data-i="${i}"`)}
 ${btn('process', ic('layers') + '检索过程', 'textbtn', `data-i="${i}"`)}
 ${btn('copy', ic('copy'), 'icon', `title="复制回答与来源" data-i="${i}"`)}
 <span class="fine">${(t.latency_ms / 1000).toFixed(2)} s</span></div></article>`
}

const active = () => state.turns[state.active]
function verifyLabel(v) {
  if (!v) return ''
  return v.status === 'matched'
    ? `<span class="match">${ic('inspect')}${v.secondary ? '官方指南有匹配' : '原文有匹配'}</span>`
    : `<span class="badge warn">${v.status === 'unavailable' ? '暂无法核对' : v.status === 'blocked' ? '来源待确认' : '未匹配原文'}</span>`
}
function sourceCard(r, i, type = 'source') {
  return btn(
    type,
    `<div class="tagline">${type === 'source' ? '<b>[' + (i + 1) + ']</b>' : ''}${badge(r)}${verifyLabel(r.verification)}</div>
 <h3>${esc(r.kind === 'document' ? r.source + ' · ' + nice(r.title) : r.title)}</h3>
 <div class="snip">${marked(short(r.text), r.terms)}</div>
 ${r.terms?.length ? `<div class="stats">命中 · ${esc(r.terms.slice(0, 5).join('、'))}</div>` : ''}`,
    'card',
    `data-i="${i}"`,
  )
}
function scores(r) {
  if (r.bm25 === undefined) return ''
  return `<div class="stats">${r.sparse_rank ? 'BM25 ' + r.bm25.toFixed(2) + ' (#' + r.sparse_rank + ')' : ''} ${r.dense_rank ? '向量 ' + r.cosine.toFixed(3) + ' (#' + r.dense_rank + ')' : ''} ${r.rrf ? 'RRF ' + r.rrf.toFixed(5) : ''}</div>`
}
function evidence(t = active()) {
  const d = state.doc
  const scopeInfo = `<div class="scopebox"><div class="spread"><strong>${ic('pin')}检索范围</strong>${!d.sample ? iconBtn('correct', 'edit', '调整范围') : ''}</div><b>${esc(label(d))}</b><p class="muted">${esc(d.reason)}</p>
 <div class="fine">原文 ${d.chunks} 个片段 · 知识库 ${d.references.length} 条</div></div>`
  let b = ''
  if (!t) {
    b =
      `<div class="headrow">关联资料 <span>${d.references.length}</span></div>` +
      d.references
        .slice(0, 4)
        .map((r, i) => sourceCard(r, i, 'related'))
        .join('') +
      (d.references.length
        ? btn('more', '查看相关知识库 ' + ic('arrow'))
        : '<p class="muted">暂无匹配资料。请核对适用范围，或在知识库添加自己的参考文件。</p>')
  } else {
    const titles = { sources: '相关资料', web: '联网搜索', trace: '检索过程' }
    b = `<div class="tabs">${Object.keys(titles)
      .map((k) =>
        btn('tab', titles[k], state.tab === k ? 'on' : '', `data-k="${k}"`),
      )
      .join('')}</div>`
    const w = t.web || {}
    if (state.tab === 'trace') {
      let steps = [
        ['识别范围', d.reason],
        ['检索问题', t.search_query],
        [
          modes[t.mode],
          `${t.doc_count} 个文档片段 + ${t.ref_count} 条参考资料 · ${t.retrieval_ms} ms`,
        ],
      ]
      if (t.review_items)
        steps = [
          [
            '逐项核对原文',
            t.review_items.length +
              ' 项问题，' +
              t.sources.length +
              ' 段原文 · ' +
              t.retrieval_ms +
              ' ms',
          ],
          ['资料范围', '只用这份文件。没有联网或调用生成模型。'],
        ]
      if (!t.review_items && t.mode !== 'keyword')
        steps.push([
          state.ws.embedding.name,
          `${state.ws.embedding.dimension} 维 · 余弦相似度`,
        ])
      if (!t.review_items && t.mode === 'hybrid')
        steps.push([
          'RRF 合并排序',
          '按两路名次的倒数相加，k = 60。优先保留文件和参考资料各一条。',
        ])
      if (w.query)
        steps.push([
          'Bing 搜索',
          w.query + ' · ' + (w.results || []).length + ' 条结果',
        ])
      if (t.call)
        steps.push([
          t.call.model,
          `输入 ${t.call.input_tokens} / 输出 ${t.call.output_tokens} tokens · ${t.call.duration_ms} ms · 过滤 ${t.call.rejected} 条无效引用或数字`,
        ])
      else if (!t.review_items)
        steps.push([
          '未调用生成模型',
          t.status === 'excerpt' ? '只展示原文。' : '没有可用依据。',
        ])
      b += `<div class="flow">${steps.map(([h, v]) => `<section><b>${esc(h)}</b><p class="muted">${esc(v)}</p></section>`).join('')}</div>`
      b += t.sources
        .map(
          (r, i) =>
            `<div class="card">[${i + 1}] ${esc(r.title)}${scores(r)}</div>`,
        )
        .join('')
    } else if (state.tab === 'web') {
      b += `<div class="note">${esc(w.query ? 'Bing · ' + w.query : w.status === 'off' ? '本次未联网。' : '本次未发送搜索词。')}<br>${esc(w.note || '仅使用许可域名中可定位的原文。搜索摘要不作为回答依据。')}</div>`
      b += t.sources
        .map((r, i) => (r.verification ? sourceCard(r, i) : ''))
        .join('')
      if (w.results?.length)
        b +=
          '<div class="headrow">搜索结果 <span>不等于引用来源</span></div>' +
          w.results
            .map(
              (h) =>
                `<div class="card">${link(h.url, h.title)}<div class="fine">${esc(h.domain)} ${verifyLabel(h.verification)}</div></div>`,
            )
            .join('')
    } else {
      if (w.status === 'unavailable')
        b +=
          '<p class="note">未取得可用的搜索结果。已单独核对可访问的原始链接。</p>'
      b += t.sources.length
        ? t.sources
            .map(
              (r, i) =>
                (linkedSource(t, i + 1)
                  ? '<span class="used">回答引用了这条</span>'
                  : '') + sourceCard(r, i),
            )
            .join('')
        : '<p class="note">暂未找到匹配资料。</p>'
    }
  }
  $('evidence').innerHTML = scopeInfo + b
  $('evidence').scrollTop = 0
}
function showSource(r) {
  state.openRow = r
  const v = r.verification
  modal(
    r.title,
    `<div class="tagline">${badge(r)} ${esc(label(r))}</div><p><strong>${esc(r.source)}</strong></p>
 <p>${marked(r.text, r.terms)}</p>${scores(r)}
 ${r.terms?.length ? '<p class="muted">关键词命中 · ' + esc(r.terms.join('、')) + '</p>' : ''}
 ${r.kind === 'document' ? btn('read', '阅读完整原文 ' + ic('arrow'), 'secondary') : ''}
 ${r.kind === 'personal' ? btn('doc', '查看资料文件', 'secondary', `data-id="${r.doc_id}"`) : ''}
 ${r.kind === 'example' ? '<p class="note">本条是虚构制度，仅适用于内置示例。</p>' : ''}
 ${
   r.url
     ? `<p>${link(r.url)}</p>${r.updated ? '<div class="fine">资料日期 · ' + esc(r.updated) + '</div>' : ''}${v ? `<div class="note">${verifyLabel(v)}<p>${esc(v.excerpt)}</p>${v.secondary ? link(v.url, '加州司法部指南') : ''}<div class="fine">${esc(v.detail)}<br>核对时间 · ${esc(new Date(v.checked_at).toLocaleString())}</div></div>` : '<p class="muted">知识库摘要，尚未在本轮在线核对。</p>'}
 ${r.kind === 'official' ? btn('verify', ic('globe') + '核对原始网页', 'secondary') : ''}`
     : ''
 }
 ${r.topic === 'lease' && r.kind !== 'document' ? '<p class="fine">请确认实际出租方、适用条件和最新条文。此处仅供阅读核对。</p>' : ''}`,
  )
}
function showPanel() {
  $('chat').classList.remove('fold', 'showRail')
  $('chat').classList.add('showRight')
  drawTitle()
}
async function ask(q, point = null, progress = null) {
  if (state.busy || !q.trim()) return
  state.busy = true
  const d = state.doc,
    form = {
      doc_id: d.id,
      session_id: state.session,
      query: q.trim(),
      mode: $('mode').value,
      provider: state.provider,
      online: state.online,
      document_only: state.documentOnly,
      public_terms: point === null ? state.terms : '',
      point,
    }
  if (!state.turns.length) $('feed').innerHTML = ''
  $('feed').insertAdjacentHTML(
    'beforeend',
    `<div class="turn" id="pending"><div class="ask">${esc(q)}</div><div class="answername"><img src="/mark.svg" alt="">ContextAI</div><span class="loader"></span> <span id="stage">正在识别文档范围…</span> <small class="fine" id="elapsed"></small></div>`,
  )
  $('feed').scrollTop = $('feed').scrollHeight
  $('send').disabled = true
  $('question').value = ''
  $('question').style.height = ''
  $('mode').disabled = true
  const start = Date.now(),
    timer = setInterval(() => {
      if ($('elapsed'))
        $('elapsed').textContent =
          ((Date.now() - start) / 1000).toFixed(1) + ' s'
    }, 100)
  state.tab = 'sources'
  let done = false
  try {
    const res = await fetch('/api/query/stream', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(form),
    })
    if (!res.ok) throw Error('请求失败，请检查文件与问题内容。')
    const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
    let buf = ''
    while (true) {
      const part = await reader.read()
      if (part.done) break
      const lines = (buf + part.value).split('\n')
      buf = lines.pop()
      for (const line of lines) {
        const x = JSON.parse(line)
        if (x.event === 'error') throw Error(x.detail)
        if (x.event === 'scope')
          $('stage').textContent =
            `正在检索 ${x.doc_count} 个片段和 ${x.ref_count} 条参考资料…`
        if (x.event === 'retrieved' || x.event === 'evidence') {
          $('stage').textContent =
            x.method === 'document_review'
              ? '正在逐项核对原文…'
              : x.event === 'retrieved' && x.public_query
                ? '正在搜索并核对原文 · ' + x.public_query
                : form.provider === 'extract'
                  ? '正在摘录原文…'
                  : '正在用 ' +
                    state.ws.providers[form.provider].name +
                    ' 生成回答…'
          $('evidence').innerHTML =
            '<div class="headrow">检索到的资料</div>' +
            x.sources.map((r, i) => sourceCard(r, i, 'pending')).join('')
          state.pending = x.sources
          progress?.(
            x.event === 'retrieved' && x.public_query
              ? '正在核对公开资料…'
              : '正在整理回答…',
          )
        }
        if (x.event === 'answer') {
          state.turns.push(x)
          if (x.source_scope === 'document') setChoice('file')
          else if (!x.review_items && x.web.status === 'off' && form.online)
            setChoice('local')
          else drawPinned()
          d.history.push(x)
          state.active = state.turns.length - 1
          done = true
          state.terms = ''
          modelUI()
          renderFeed()
          evidence()
        }
      }
    }
    if (!done) throw Error('连接中断，请重试。')
    return active()
  } catch (e) {
    $('question').value = q
    renderFeed()
    evidence()
    toast(e.message)
  } finally {
    clearInterval(timer)
    state.busy = false
    $('send').disabled = false
    $('mode').disabled = false
  }
}
function updateScopes() {
  const filter = $('topic').value
  const codes = filter
    ? state.ws.scopes[filter]
    : Object.keys(scope).filter((x) => x && x !== '*')
  $('scope').innerHTML =
    option('', '全部范围') + codes.map((k) => option(k, scope[k])).join('')
}
let libSeq = 0
async function loadLibrary() {
  const n = ++libSeq
  const params = new URLSearchParams({
    topic: $('topic').value,
    scope: $('scope').value,
    q: $('key').value,
    mode: $('libmode').value,
  })
  $('librows').innerHTML = '<div class="note">正在检索…</div>'
  try {
    const { rows } = await api('knowledge?' + params)
    if (n !== libSeq) return
    state.lib = rows
    $('libnote').textContent =
      '共 ' +
      state.ws.total +
      ' 条资料 · 示例制度只用于示例文档。点击资料可核对原文。'
    $('librows').innerHTML =
      `<div class="headrow">${rows.length} 条结果</div><div class="grid">${rows.map((r, i) => btn('librow', `<div class="tagline">${badge(r)} ${esc(label(r))}</div><h3>${esc(r.title)}</h3><div class="snip">${marked(r.text, r.terms)}</div>${scores(r)}<div class="fine">${esc(r.source)} ${ic('go')}</div>`, 'kcard', `data-i="${i}"`)).join('')}</div>` +
      (rows.length
        ? ''
        : '<div class="note">没有匹配的资料。试试其他关键词，或移除筛选条件。</div>')
  } catch (e) {
    $('librows').textContent = e.message
  }
}
async function benchmark() {
  $('run').disabled = true
  $('scores').innerHTML =
    '<p class="note"><span class="loader"></span> 正在逐题检索并与目标来源核对…</p>'
  try {
    const rows = []
    for (const mode of state.ws.embedding.available
      ? ['keyword', 'vector', 'hybrid']
      : ['keyword'])
      rows.push(await api('evaluation?mode=' + mode, { method: 'POST' }))
    const pct = (x) => (100 * x).toFixed(1) + '%'
    $('scores').innerHTML =
      `<div class="grid">${rows.map((r) => `<div class="sheet"><b>${modes[r.mode]}</b><p class="metrics">${pct(r.recall)}</p><p class="fine">Recall@3 · MRR@3 ${r.mrr.toFixed(3)}</p></div>`).join('')}</div>
  <div class="sheet"><h3>逐题排名 · 范围识别 ${pct(rows[0].routing)}</h3><p class="muted">每题一个目标条目。前 3 名内命中计为召回，MRR 按命中名次的倒数取平均。结果只衡量这组样例的检索表现。</p>
  <table><thead><tr><th>文档与问题</th><th>目标资料</th>${rows.map((r) => '<th>' + modes[r.mode] + '</th>').join('')}</tr></thead><tbody>
  ${rows[0].cases.map((c, i) => `<tr><td>${esc(c.question)}<div class="fine">${esc(c.doc)}</div></td><td>${esc(c.expected)}</td>${rows.map((r) => `<td title="${esc(r.cases[i].hits.map((h) => h.title).join(' / '))}">${r.cases[i].rank || '未命中'}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`
  } catch (e) {
    $('scores').textContent = e.message
  } finally {
    $('run').disabled = false
  }
}

async function upload(files, role) {
  if (state.busy || !files.length) return
  state.busy = true
  let last,
    count = 0,
    errors = []
  for (const f of files) {
    try {
      if (state.ws.local_ocr && /\.(png|heic|heif|jpe?g|pdf)$/i.test(f.name))
        modal(
          '正在读文件',
          `<p>${esc(f.name)}</p><p><span class="loader"></span> 如果文件包含扫描页或照片，首次识别可能需要稍等。</p><p>图片只在本机识别。请保留原件以便核对。</p>`,
        )
      else toast('正在读取 ' + f.name)
      const form = new FormData()
      form.set('file', f)
      form.set('role', role)
      last = await api('upload', { method: 'POST', body: form })
      count++
    } catch (e) {
      errors.push(f.name + ' · ' + e.message)
    }
  }
  state.busy = false
  $('files').value = ''
  if (last) {
    $('filter').value = ''
    await init(last.id)
    if (count > 1 || role === 'reference')
      toast(
        '已导入 ' +
          count +
          ' 份' +
          (role === 'reference' ? '知识库资料' : '文档'),
      )
    if (role === 'reference') routeEditor()
  }
  if (errors.length)
    modal('部分文件未导入', errors.map((e) => '<p>' + esc(e) + '</p>').join(''))
}
function routeEditor() {
  const d = state.doc
  modal(
    '确认适用范围',
    `<p>${esc(d.title)}</p><p class="muted">${esc(d.reason)}</p>
 <div class="line"><select id="cat">${options(topic)}</select><select id="loc"></select></div>
 <p class="fine">按类型和适用范围匹配知识库。地区不明确时，暂不引用地区规定。修改范围会清除使用旧范围的相关对话。</p>
 ${btn('saveRoute', '确认范围', 'primary')}`,
  )
  $('cat').value = d.topic
  const change = () => {
    $('loc').innerHTML =
      option('', '未指定') +
      state.ws.scopes[$('cat').value].map((k) => option(k, scope[k])).join('')
  }
  change()
  $('loc').value = d.scope
  $('cat').onchange = change
}
function sessions() {
  const d = state.doc
  const list = [...new Set(d.history.map((t) => t.session_id))].reverse()
  modal(
    '历史对话',
    `<p class="muted">${esc(d.title)}</p>${list.map((id) => btn('switchSession', esc(d.history.find((t) => t.session_id === id).question) + ic('arrow'), 'choice ' + (id === state.session ? 'on' : ''), `data-id="${esc(id)}"`)).join('') || '<p>还没有历史对话。</p>'}
 <div class="spread">${btn('new', ic('plus') + '新对话', 'primary')}${state.turns.length ? btn('clear', '删除当前对话', 'textbtn danger') : ''}</div>`,
  )
}
function resetSession(id) {
  close()
  state.session = id
  if (state.doc.sample) sessionStorage.setItem('sample-' + state.doc.id, id)
  state.turns = state.doc.history.filter((t) => t.session_id === id)
  state.active = state.turns.length - 1
  restoreContext()
  state.tab = 'sources'
  state.terms = ''
  $('question').value = ''
  modelUI()
  renderFeed()
  evidence()
}
function showModels() {
  const desc = {
    local: '本地 llama.cpp · 文档内容留在本机',
    extract: '只提供相关段落，不生成新内容',
    openai: 'OpenAI Responses API · 云端',
    claude: 'Anthropic Messages API · 云端',
  }
  modal(
    '回答方式',
    Object.entries(state.ws.providers)
      .map(([k, m]) =>
        btn(
          'provider',
          `<div><b>${esc(m.name)}</b><small>${desc[k]}</small></div>${m.enabled ? (state.provider === k ? ic('check') : '') : '未配置'}`,
          'choice ' + (state.provider === k ? 'on' : ''),
          `data-k="${k}" ${m.enabled ? '' : 'disabled'}`,
        ),
      )
      .join('') +
      `<p class="note">云端模式会发送本轮问题、相关上文和检索片段。在 backend/.env 中配置 OPENAI_API_KEY 或 ANTHROPIC_API_KEY，然后重启服务。</p>
 <p class="fine">向量检索 · ${state.ws.embedding.available ? esc(state.ws.embedding.name) + ' / ' + state.ws.embedding.dimension + ' 维' : '未配置'}</p>`,
  )
}
function showSettings() {
  modal(
    '回答依据',
    `<div class="follow"><label for="scopeChoice">查哪些资料</label>
    <select id="scopeChoice">${sourceChoices()}</select>
    <div id="webTerms"><p>默认只用公开主题词搜索网页。您也可以为下一问指定搜索词。</p>
    <label class="find">${ic('globe')}<input id="public" maxlength="100" placeholder="公开搜索词，不要包含个人信息" value="${esc(state.terms)}"></label>
    <p class="fine">自定义搜索词会原样发送到 Bing。重要信息请核对原文。</p></div>
    <p class="privacy">${['local', 'extract'].includes(state.provider) ? '问题和条款在本机处理。' : '您选了云端模型。即使关闭网页搜索，问题和相关内容也会发给模型。'}</p>
    ${btn('setTerms', '保存设置', 'primary')}</div>`,
  )
  const choice = $('scopeChoice')
  choice.value = sourceChoice()
  choice.onchange = () => {
    $('webTerms').hidden = choice.value !== 'all'
  }
  choice.onchange()
}
async function action(b) {
  const { action: a, i, k, id, n } = b.dataset,
    d = state.doc
  if (state.busy && !['home', 'close', 'pending', 'panel'].includes(a))
    return toast('正在处理当前请求，请稍候。')
  if (await readerAction(b)) return
  switch (a) {
    case 'home':
      return page('home')
    case 'talkHistory':
      stopSpeaking()
      goChat()
      return
    case 'chooseDoc':
      state.role = 'document'
      $('files').click()
      return
    case 'all':
      if (!state.ws.documents.some((d) => !d.sample))
        return toast('还没有文件，点上传文件开始。')
      return modal(
        '全部文件',
        state.ws.documents
          .filter((d) => !d.sample)
          .map((d) =>
            btn('doc', esc(d.title), 'choice', 'data-id="' + d.id + '"'),
          )
          .join(''),
      )
    case 'close':
      return close()
    case 'doc':
      close()
      return selectDoc(id)
    case 'suggest':
      return ask(questions()[i], state.focusPoint)
    case 'tools':
      return modal(
        '更多功能',
        btn(
          'models',
          '回答方式 · ' +
            esc(state.ws.providers[state.provider].name) +
            ic('go'),
          'choice',
        ) +
          btn('bench', '检索评估' + ic('chart'), 'choice') +
          btn('all', '我的文件' + ic('general'), 'choice') +
          '<p class="note">上传后先在这台设备上整理要点。追问时可以选择是否联网，也可以在回答方式里切换模型。</p>',
      )
    case 'bench':
      return page('bench')
    case 'models':
      return showModels()
    case 'provider':
      state.provider = k
      modelUI()
      return close()
    case 'settings':
      return showSettings()
    case 'setTerms':
      setChoice($('scopeChoice').value)
      if (state.online) state.terms = $('public').value.trim()
      modelUI()
      return close()
    case 'online':
      if (state.documentOnly) return showSettings()
      setChoice(state.online ? 'local' : 'all')
      return
    case 'reference':
    case 'upload':
      state.role = a === 'reference' ? 'reference' : 'document'
      modal(
        a === 'reference' ? '添加到知识库' : '上传文档',
        `<p class="muted">${a === 'reference' ? '参考文件会参与相同范围的自有文档问答。上传后请确认适用范围。' : '上传的文件保存在本机。可直接拖入文档或从电脑中选择。'}</p>
    ${btn('choose', ic('upload') + '选择文件', 'drop')}<p class="fine">支持 PDF、DOCX、TXT 和 Markdown。${state.ws.local_ocr ? '也可上传 JPG、PNG、HEIC 照片或含 12 页以内扫描页的 PDF。' : '请使用能复制文字的文件。'}每份不超过 8 MB。</p>`,
      )
      return
    case 'choose':
      close()
      $('files').click()
      return
    case 'new':
      resetSession(newSession())
      $('question').focus()
      return
    case 'read':
      return modal(
        d.title,
        uploadWarning(d) +
          d.pages
            .map(
              (p, i) =>
                `<div class="caption">${d.pages.length > 1 ? '第 ' + (i + 1) + ' 页' : '文档原文'}</div><p>${esc(p)}</p>`,
            )
            .join(''),
      )
    case 'sessions':
      return sessions()
    case 'switchSession':
      return resetSession(id)
    case 'delete':
      return modal(
        '移除文档',
        `<p>从本机删除「${esc(d.title)}」及引用它的对话记录？此操作无法撤销。</p>${btn('remove', '确认移除', 'secondary danger')}`,
      )
    case 'remove':
      await api('documents/' + d.id, { method: 'DELETE' })
      localStorage.removeItem('checked-' + d.id)
      state.doc = null
      close()
      return init()
    case 'clear':
      return modal(
        '删除当前对话',
        `<p>删除当前对话和来源快照？文件将保留。</p>${btn('clearConfirm', '确认删除', 'secondary danger')}`,
      )
    case 'clearConfirm':
      await api('documents/' + d.id + '/history?session_id=' + state.session, {
        method: 'DELETE',
      })
      close()
      return selectDoc(d.id)
    case 'correct':
      return routeEditor()
    case 'saveRoute': {
      const body = { topic: $('cat').value, scope: $('loc').value }
      if (body.topic === d.topic && body.scope === d.scope) return close()
      await api('documents/' + d.id, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
      close()
      localStorage.removeItem('checked-' + d.id)
      return init(d.id)
    }
    case 'librow':
      return showSource(state.lib[i])
    case 'related':
      return showSource(d.references[i])
    case 'pending':
      return showSource(state.pending[i])
    case 'source':
      return showSource(active().sources[i])
    case 'verify': {
      let r = state.openRow
      b.textContent = '正在核对网页…'
      b.disabled = true
      try {
        r.verification = await api('verify/' + r.id, { method: 'POST' })
        if (state.openRow === r && $('dialog').open) showSource(r)
        if (state.doc) evidence()
      } finally {
        b.disabled = false
      }
      return
    }
    case 'cite':
      state.active = Number(i)
      state.tab = 'sources'
      evidence()
      return showSource(active().sources[n])
    case 'copy': {
      const t = state.turns[i]
      await navigator.clipboard.writeText(
        [
          t.answer,
          ...(t.comparisons || []).map(
            (x) => x.text + ' [' + x.sources.join(', ') + ']',
          ),
          ...t.sources.flatMap((r, k) =>
            linkedSource(t, k + 1) ||
            (t.comparisons || []).some((c) => c.sources.includes(k + 1))
              ? [`[${k + 1}] ${r.title} · ${r.source} ${r.url || ''}`]
              : [],
          ),
        ].join('\n'),
      )
      return toast('已复制回答和来源')
    }
    case 'process':
    case 'turn':
      state.active = Number(i)
      state.tab = a === 'process' ? 'trace' : 'sources'
      showPanel()
      return evidence()
    case 'tab':
      state.tab = k
      return evidence()
    case 'more':
      $('topic').value = d.topic
      updateScopes()
      $('scope').value = d.scope
      $('key').value = ''
      return page('library')
    case 'panel':
      if (matchMedia('(max-width:960px)').matches) {
        $('chat').classList.remove('showRail')
        $('chat').classList.toggle('showRight')
      } else $('chat').classList.toggle('fold')
      return drawTitle()
    case 'rail':
      $('chat').classList.remove('showRight')
      $('chat').classList.toggle('showRail')
      return
    case 'benchmark':
      return benchmark()
  }
}
document.addEventListener('click', (e) => {
  const b = e.target.closest('button')
  if (e.target === $('dialog')) return close()
  if (!b) return
  if (b.dataset.page) page(b.dataset.page)
  if (b.dataset.action) action(b).catch((err) => toast(err.message))
})
$('dialog').addEventListener('close', () => {
  if (guide.speaking?.button?.closest('dialog')) stopSpeaking()
})
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') $('chat').classList.remove('showRail', 'showRight')
})
$('files').onchange = (e) =>
  upload([...e.target.files], state.role).catch((err) => toast(err.message))
window.ondragover = (e) => {
  e.preventDefault()
  document.body.classList.add('over')
}
window.ondragleave = () => document.body.classList.remove('over')
window.ondrop = (e) => {
  e.preventDefault()
  document.body.classList.remove('over')
  const role = $('dialog').open
    ? state.role
    : !$('library').hidden
      ? 'reference'
      : 'document'
  close()
  upload([...e.dataTransfer.files], role).catch((err) => toast(err.message))
}
$('composer').onsubmit = (e) => {
  e.preventDefault()
  ask($('question').value, state.focusPoint)
}
$('question').onkeydown = (e) => {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
    e.preventDefault()
    $('composer').requestSubmit()
  }
}
$('question').oninput = (e) => {
  e.target.style.height = 'auto'
  e.target.style.height = e.target.scrollHeight + 'px'
}
$('filter').oninput = drawList
let timer
$('key').oninput = () => {
  clearTimeout(timer)
  timer = setTimeout(loadLibrary, 320)
}
$('topic').innerHTML = option('', '全部分类') + options(topic)
$('topic').onchange = () => {
  updateScopes()
  loadLibrary()
}
$('scope').onchange = $('libmode').onchange = loadLibrary
updateScopes()
const opened = location.hash.match(
  /^#(?:reader|chat)\/([A-Za-z0-9_-]+)(?:\/(\d+))?$/,
)
window.addEventListener('DOMContentLoaded', () =>
  init(opened?.[1]).catch((e) => {
    $('home').innerHTML =
      '<p class="note">加载工作台失败 · ' +
      esc(e.message) +
      '。请检查本地服务并刷新。</p>'
  }),
)

const examplesMap = [
  ['lease-bj', '租房合同', '房租怎么交，押金能退多少？', 'lease'],
  ['service-notice', '小区通知', '停水影响哪几栋楼，几点恢复？', 'time'],
  ['warranty-plus', '产品保修', '坏了找谁修，寄回去要带什么？', 'warranty'],
  ['travel-hk', '出差报销', '哪些钱能报，要留什么凭证？', 'travel'],
  ['handbook-hk', '员工手册', '怎样申请在家办公和培训？', 'handbook'],
  ['vendor-quotes', '供应商报价', '首年费用里包含哪些服务？', 'layers'],
  ['project-notes', '会议纪要', '谁负责，什么时候做完？', 'chat'],
  ['api-v2', '技术文档', '遇到请求限制，什么时候重试？', 'api'],
  ['retrieval-study', '实验报告', '哪种方法找得准，代价是多少？', 'chart'],
]
function ordered() {
  const docs = state.ws.documents,
    order = examplesMap.map((x) => x[0])
  return [...docs].sort(
    (a, b) =>
      (a.sample ? (order.includes(a.id) ? order.indexOf(a.id) : 100) : -1) -
      (b.sample ? (order.includes(b.id) ? order.indexOf(b.id) : 100) : -1),
  )
}
function landing() {
  const docs = ordered(),
    mine = docs.filter((d) => !d.sample)
  const group = examplesMap.filter(([id]) => docs.some((d) => d.id === id))
  const docBtn = (d) =>
    btn(
      'doc',
      esc(scope[d.scope] || nice(d.title)),
      'variant',
      `data-id="${d.id}" title="${esc(d.title)}"`,
    )
  $('home').innerHTML =
    `<div class="welcome"><div><h1>看不懂的条款，帮您逐条讲清楚</h1><p>上传合同、通知或保修单，直接看重点。每一条都告诉您是什么意思、接下来怎么办。</p>
 <div class="line">${btn('chooseDoc', ic('upload') + '上传文件，帮我读', 'primary')}<span class="fine">${state.ws.local_ocr ? '支持照片、扫描件、PDF、Word（.docx）、TXT 和 MD' : '支持可选中文字的 PDF、Word（.docx）、TXT 和 MD'}<br>每份最多 8 MB，文件保存在本机。</span></div></div><img src="/reading.svg" alt=""></div>
 ${
   mine.length
     ? `<div class="spread"><h2>我的文件</h2>${btn('all', '全部文件 ' + ic('arrow'))}</div><div class="myfiles">${mine
         .slice(0, 4)
         .map((d) =>
           btn(
             'doc',
             file(d) + `<b class="rowtitle">${esc(nice(d.title))}</b>`,
             'docbtn',
             `data-id="${d.id}"`,
           ),
         )
         .join('')}</div>`
     : ''
 }
 <div class="spread"><h2>没有文件？先试一份</h2><span class="fine">${docs.length - mine.length} 份虚构示例</span></div>
 <div class="gallery">${group
   .map(([id, title, description, icon]) => {
     const d = docs.find((d) => d.id === id),
       variants =
         d.topic === 'general'
           ? []
           : docs.filter((m) => m.sample && m.topic === d.topic)
     return `<section class="scene"><button data-action="doc" data-id="${id}" class="openScene"><div class="spread"><span class="file ${d.topic}">${ic(icon)}</span>${ic('go')}</div><b>${title}</b><p>${description}</p></button><div class="variants">${variants.length ? variants.map(docBtn).join('') : btn('doc', esc(nice(d.title).split(' · ')[0]), 'variant', `data-id="${id}"`)}</div></section>`
   })
   .join('')}</div>
 <div class="homefoot"><span>${ic('lock')} 文件保存在本机 · 追问时可关闭联网</span><a href="/docs" target="_blank" rel="noopener">API 文档 ${ic('external')}</a></div>`
}
