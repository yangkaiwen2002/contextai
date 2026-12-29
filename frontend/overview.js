'use strict'

// Keep checklist state separate from the document and from the model's interpretation.
// Older numeric positions cannot reliably identify a clause after re-ranking.
const statusLabel = {
  open: '有空白或选项',
  check: '要再问问',
  stated: '文件有写',
}
function stepIndex(turn, d = state.doc) {
  const ref = turn?.reading_point
  if (!ref || !d?.reading) return -1
  return d.reading.points.findIndex((p) =>
    ref.key ? p.key === ref.key : p.title === ref.title,
  )
}
function priorities() {
  return state.doc.reading.points
    .map((p, i) => ({ p, i }))
    .sort(
      (a, b) =>
        Number(guide.checked.has(a.p.key)) -
          Number(guide.checked.has(b.p.key)) ||
        Number(a.p.status === 'stated') - Number(b.p.status === 'stated'),
    )
}
function stepStatus(p) {
  if (guide.checked.has(p.key))
    return `<span class="point-status done">${ic('check')}已办</span>`
  return `<span class="point-status ${p.status}">${statusLabel[p.status] || '请核对'}</span>`
}
function uploadWarning(d) {
  if (!d.ocr_pages?.length) return ''
  const where =
    d.pages.length > 1 ? '第 ' + d.ocr_pages.join('、') + ' 页' : '这份文件'
  return `<p class="ocr-note">${ic('inspect')}${where}的文字由本机识别。请拿原件核对金额、日期和打勾的选项，手写内容可能看不清。</p>`
}
function readerWarning(d) {
  return (
    (d.ocr_pages?.length
      ? '有些文字从图片识别，请拿原件核对数字和勾选项。'
      : '') +
    (d.sample ? '这是虚构示例。' : '') +
    (d.reading.summary.includes('示范文本') ? d.reading.summary : '') +
    d.reading.review.filter((v) => v.includes('没有读出文字')).join('')
  )
}
function overview() {
  const d = state.doc,
    r = d.reading
  guide.overview = true
  const items = priorities()
  const left = items.filter(({ p }) => !guide.checked.has(p.key))
  const confirm = left.filter(({ p }) => p.status !== 'stated')
  const top = items.slice(0, 3),
    other = items.slice(3)
  const heading = left.length
    ? confirm.length
      ? '这些地方，先问清楚'
      : '先看这几件事'
    : '清单里的事都已勾选'
  const row = ({ p, i }) =>
    stepButton(
      i,
      `<span class="overview-num">${i + 1}</span>
 <span class="overview-main"><strong>${esc(p.title)}</strong>${stepStatus(p)}<span>${esc(p.brief)}</span></span>${ic('arrow')}`,
      'overview-row',
    )
  const intro = r.summary.includes('示范文本')
    ? r.summary
    : confirm.length
      ? `文件里有 ${confirm.length} 项还要核对。点开一条，就能看原文和下一步怎么做。`
      : '点开一条，就能看原文和下一步怎么做。'
  const next = left.length ? left.slice(0, 3) : items.slice(0, 3)
  const issue = r.review
    .filter((t) => t.includes('没有读出文字') || t.includes('没找到明确'))
    .join(' ')
  $('readContent').innerHTML = `<section class="overview">
  <div class="overview-head"><h1 id="overviewTitle" tabindex="-1">${heading}</h1>
    ${btn('speak', ic('speak') + '读给我听', 'quiet', 'id="speak"')}</div>
  <p class="overview-intro">${esc(intro)}</p>
  ${issue ? `<p class="missing-text">${esc(issue)}</p>` : ''}
  <div class="overview-grid"><div>
    <div class="overview-rows">${top.map(row).join('')}</div>
    ${other.length ? `<h2>其他要点</h2><div class="overview-rows">${other.map(row).join('')}</div>` : ''}
  </div><aside class="takeaway">
   <h2>${ic('chat')}可以这样问对方</h2>
   <ol>${next.map(({ p }) => `<li>${esc(p.ask)}</li>`).join('')}</ol>
   ${btn('message', ic('edit') + '选问题，整理成一段话', 'primary')}
   <small>您可以修改、复制，自己决定发给谁。</small>
  </aside></div></section>`
  const hash = '#reader/' + d.id
  if (location.hash !== hash)
    history.replaceState(null, '', location.pathname + location.search + hash)
  $('reader').scrollTop = 0
}
function makeMessage() {
  stopSpeaking()
  const picks = priorities()
  if (!$('dialog').open || !$('messageText')) guide.picked = null
  const total = picks.filter(({ p }) => !guide.checked.has(p.key)).length
  modal(
    '想问对方哪些事？',
    `<div id="messageList">
 <p>选好后可以改文字。不会自动发送。</p>
 ${picks.map(({ p, i }, pos) => `<label><input type="checkbox" data-pick="${i}" ${(guide.picked ? guide.picked.has(i) : pos < Math.min(3, total || 3)) ? 'checked' : ''}><span>${esc(p.title)}</span></label>`).join('')}
 <div class="sticky-actions">${btn('draft', '整理问题' + ic('arrow'), 'primary', 'id="toDraft"')}</div></div>`,
  )
  const update = () => {
    const count = document.querySelectorAll('#messageList :checked').length
    $('toDraft').disabled = !count
    $('toDraft').textContent = count
      ? '整理选中的 ' + count + ' 个问题'
      : '请先选一个问题'
  }
  $('messageList').onchange = update
  update()
}
function draftMessage() {
  guide.picked = new Set(
    Array.from(document.querySelectorAll('#messageList :checked'), (el) =>
      Number(el.dataset.pick),
    ),
  )
  const qs = Array.from(
    guide.picked,
    (index, i) => `${i + 1}. ${state.doc.reading.points[index].ask}`,
  )
  if (!qs.length) return
  const text = [
    qs.length === 1
      ? '您好，想请您确认一件事。'
      : '您好，有几件事想请您确认一下。',
    ...qs,
    '麻烦您回复一下，谢谢！',
  ].join('\n\n')
  modal(
    '给对方的话',
    `<div class="message-preview">
 <p>可以直接修改下面的文字。复制后，粘贴到您常用的聊天软件里。</p>
 <textarea id="messageText" aria-label="可以修改的问题" rows="11">${esc(text)}</textarea>
 <div class="spread">${btn('message', '重新选择', 'quiet')}${btn('copyMessage', ic('copy') + '复制这段话', 'primary')}</div><p id="copied" role="status"></p></div>`,
  )
}
async function copyMessage() {
  const box = $('messageText')
  if (!box.value.trim()) {
    box.focus()
    return
  }
  try {
    await navigator.clipboard.writeText(box.value)
    $('copied').textContent = '已复制，没有发送给任何人。'
  } catch {
    box.focus()
    box.select()
    $('copied').textContent = '已选中文字，请使用设备上的复制功能。'
  }
}
function setChecked(i, done) {
  const d = state.doc,
    points = d.reading.points
  if (done) guide.checked.add(points[i].key)
  else guide.checked.delete(points[i].key)
  localStorage.setItem('checked-' + d.id, JSON.stringify([...guide.checked]))
  if (guide.overview) {
    const top = $('reader').scrollTop
    overview()
    $('reader').scrollTop = top
  } else {
    const number = document.querySelector(`#steps [data-i="${i}"] span`)
    if (number) number.innerHTML = done ? ic('check') : String(i + 1)
    if (guide.index === i) {
      $('stepDone').checked = done
      $('stepStatus').innerHTML = stepStatus(points[i])
    }
  }
}
