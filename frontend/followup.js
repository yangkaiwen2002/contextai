'use strict'

const readerQuestions = {
  rent: '房租按月算还是按季算？每次交多少，哪天交？',
  deposit: '退房后，押金什么时候能退？可以扣哪些钱？',
  exit: '我提前搬走，需要怎么通知对方？会扣钱吗？',
  term: '哪天能拿钥匙，哪天开始算房租？',
  renew: '房东不再出租和我提前搬走，各自要提前多久通知？',
  penalty: '什么情况要赔钱？文件里写了怎么算吗？',
  handover: '交房前要做哪几件事？',
  bills: '哪些费用归我付，哪些归出租方付？',
  repair: '正常使用时东西坏了，我该找谁？谁出修理费？',
  identity: '签字前，要请对方出示什么证明？',
  notice: '哪些人受影响？什么时候开始，什么时候恢复？',
  warranty: '从哪天开始算保修期，什么时候到期？',
  coverage: '这种损坏能免费修吗？还缺什么信息？',
  expense: '我能报多少钱？还需要哪些凭证？',
  evidence: '哪些材料准备好了，还有哪些要补？',
  refund: '什么时候还能取消或退款？',
}
function drawPinned() {
  const index = state.focusPoint,
    p = state.doc.reading?.points[index]
  const bar = $('backread')
  bar.hidden = !state.doc.reading?.points?.length
  bar.innerHTML =
    btn('reader', ic('handbook') + '返回逐条解读', 'secondary') +
    (p
      ? `<span>${esc(p.title)}${state.documentOnly ? ' · 只看文件' : ''}</span>${btn('wholeFile', '改问整份文件', 'quiet')}`
      : '')
}
function ruleForPoint(p) {
  if (p.key === 'deposit' && state.doc.scope)
    return '押金退还要等多久？请分开说合同约定和当地规定，哪些条件还得确认？'
  return ''
}
const originLabel = {
  document: '这份文件',
  official: '知识库资料',
  personal: '您添加的资料',
  example: '示例资料',
  web: '网上找到的原文',
}
function sourceChoices() {
  return ` <option value="all">文件、知识库和联网搜索</option>
 <option value="local">文件和知识库</option>
 <option value="file">只看这份文件</option>
`
}
function sourceChoice() {
  return state.documentOnly ? 'file' : state.online ? 'all' : 'local'
}
function setChoice(choice) {
  state.documentOnly = choice === 'file'
  state.online = choice === 'all'
  state.terms = ''
  modelUI()
  drawPinned()
}
function restoreContext() {
  const last = state.turns.at(-1)
  const i = stepIndex(last)
  state.focusPoint = i >= 0 ? i : null
  if (last?.source_scope === 'document' || last?.source_scope === 'conflict') {
    state.documentOnly = true
    state.online = false
  } else if (last && !last.review_items && last.web?.status === 'off') {
    state.online = false
  }
  drawPinned()
}
function askPoint(text = '') {
  const p = currentPoint()
  const suggestion =
    readerQuestions[p.key] || `关于“${p.title}”，文件里怎么写？还有什么没说清？`
  const other = ruleForPoint(p)
  const options = [suggestion, ...(other ? [other] : [])]
  modal(
    p.title,
    `<div class="follow"><strong>点一句就能问</strong>
 ${options.map((s, i) => btn('runPoint', esc(s) + ic('arrow'), 'choice', `data-question="${esc(s)}" data-i="${i}"`)).join('')}
 <label for="follow">也可以自己问</label><textarea id="follow" rows="2" maxlength="700" placeholder="把不明白的地方写在这里">${esc(text)}</textarea>
 <label class="follow-scope">回答依据
 <select id="followScope">
 ${sourceChoices()}
 </select></label>
 <p class="privacy" id="followPrivacy"></p>
 <button type="button" class="primary" data-action="runPoint">发送问题 ${ic('arrow')}</button></div>`,
  )
  const select = $('followScope')
  select.value = sourceChoice()
  function privacy() {
    const local = ['local', 'extract'].includes(state.provider)
    $('followPrivacy').textContent =
      (local
        ? '问题和条款在本机处理。'
        : '将把问题和相关内容发送给您选择的云端模型。') +
      (select.value === 'all' ? '仅用公开主题词搜索网页。' : '不搜索网页。')
    const second = document.querySelector('#body [data-question][data-i="1"]')
    if (second) second.hidden = select.value === 'file'
  }
  select.onchange = privacy
  privacy()
}
function readAnswer(b) {
  const t = active()
  if (!t) return
  if (t.review_items)
    return speak(b, [
      t.review_summary,
      ...t.review_items.flatMap((x) => [x.title, x.answer, x.action]),
    ])
  const lines = t.claims.map(
    (c) => originLabel[t.sources[c.source - 1].kind] + '。' + c.text,
  )
  speak(b, [
    readerWarning(state.doc),
    t.question,
    ...(lines.length ? lines : [t.answer]),
    ...(t.comparisons || []).map((c) => c.text),
  ])
}
function inlineSource(s) {
  const file = s.kind === 'document'
  const ocr = file && state.doc.ocr_pages?.includes(s.page)
  const title = ocr ? '识别文字 · 请核对原件' : file ? s.source : s.title
  const v = s.verification
  return `<details class="inline-source"><summary>${ic('handbook')}${esc(title)}${ic('down')}</summary>
 <p>${esc(s.text)}</p>
 ${s.url ? link(s.url, s.source || '打开原始网页') : ''}
 ${v?.status === 'matched' ? `<p>网页里找到了相关表述，请核对全文和适用条件。</p><blockquote>${esc(v.excerpt)}</blockquote>${v.secondary ? link(v.url, '核对所用的指南') : ''}` : s.kind === 'official' ? '<p>本次未能在原始网页核对这条资料。</p>' : ''}
 </details>`
}
function showPointResult(t) {
  const grouped = new Map()
  for (const claim of t.claims) {
    const s = t.sources[claim.source - 1]
    const group = grouped.get(claim.source) || { s, lines: [] }
    group.lines.push(claim.text)
    grouped.set(claim.source, group)
  }
  const response = Array.from(
    grouped,
    ([, g]) => `<section><b>${originLabel[g.s.kind]}</b>
 ${g.lines.map((x) => `<p>${esc(x)}</p>`).join('')}${inlineSource(g.s)}</section>`,
  ).join('')
  const p = currentPoint()
  modal(
    p.title,
    `<div class="short-reply">
 <div class="spread"><strong>${t.source_scope === 'document' ? '只看这份文件' : '您的问题'}</strong>
 ${btn('listenAnswer', ic('speak') + '读给我听', 'quiet')}</div><p class="reader-question">${esc(t.question)}</p>
 ${t.review_items ? reviewHTML(t, null) : response || `<p>${esc(t.answer)}</p>`}
 ${(t.comparisons || []).map((x) => `<p class="compare">${esc(x.text)}</p>`).join('')}
 <div class="sticky-actions">
 ${btn('talkHistory', '完整对话和来源', 'quiet')}${btn('morePoint', '继续问这一条', 'primary')}</div></div>`,
  )
}
async function runPoint(b) {
  const q = b.dataset.question || $('follow').value.trim()
  if (!q) {
    $('follow').focus()
    return
  }
  const choice = $('followScope').value
  state.focusPoint = guide.index
  setChoice(choice)
  modal(
    currentPoint().title,
    `<div class="follow"><p>${esc(q)}</p>
 <p role="status"><span class="loader"></span> <span id="readerProgress">正在读这一条…</span></p></div>`,
  )
  const progress = $('readerProgress')
  const t = await ask(q, guide.index, (v) => {
    progress.textContent = v
  })
  if (!$('dialog').open || !progress.isConnected) {
    if (t) toast('已经答好了，点“继续提问”可以查看。')
    return
  }
  if (!t) {
    askPoint(q)
    return
  }
  showPointResult(t)
}
