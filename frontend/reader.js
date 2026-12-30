'use strict'

// Each step stays attached to the uploaded text. Only the explicit follow-up
// goes through the ordinary (optionally online) Q&A pipeline.
paths.speak = 'M11 4 5 9H2v6h3l6 5z M15 8q4 4 0 8 M18 5q7 7 0 14'
paths.prev = 'M19 12H5m5-5-5 5 5 5'
paths.list = 'M9 6h12M9 12h12M9 18h12M3 5l1 1 2-2M3 11l1 1 2-2M3 17l1 1 2-2'
paths.stop = 'M5 5h14v14H5z'
const guide = {
  index: 0,
  overview: false,
  checked: new Set(),
  extras: new Map(),
  speaking: null,
  pending: new Set(),
}
const currentPoint = () => state.doc.reading.points[guide.index]
const stepButton = (i, label, cls = 'secondary', extra = '') =>
  btn('step', label, cls, `data-i="${i}" ${extra}`)

function largeText(on) {
  document.body.classList.toggle('large-text', on)
  $('large').setAttribute('aria-pressed', String(on))
  $('large').textContent = on ? '标准字' : '大字'
  localStorage.setItem('large-text', on ? '1' : '0')
}
largeText(localStorage.getItem('large-text') === '1')

const localVoices = () =>
  window.speechSynthesis
    ?.getVoices()
    .filter((v) => v.localService && /^(zh|cmn)(-|_|$)/i.test(v.lang)) || []
localVoices()
function stopSpeaking() {
  if (!guide.speaking) return
  const b = guide.speaking.button
  guide.speaking = null
  window.speechSynthesis.cancel()
  if (b) b.innerHTML = ic('speak') + '读给我听'
}
function speak(button, lines) {
  if (guide.speaking) {
    const same = guide.speaking.button === button
    stopSpeaking()
    if (same) return
  }
  const voices = localVoices()
  const voice = voices.find((v) => /zh[-_]CN/i.test(v.lang)) || voices[0]
  if (!voice) return toast('设备上还没有本地中文语音。可以先点右上角的“大字”。')
  const queue = lines.filter(Boolean)
  button.innerHTML = ic('stop') + '停止朗读'
  const job = { button }
  guide.speaking = job
  const next = () => {
    if (guide.speaking !== job) return
    if (!queue.length) return stopSpeaking()
    const u = new SpeechSynthesisUtterance(queue.shift())
    job.utterance = u
    u.voice = voice
    u.lang = voice.lang
    u.rate = 0.88
    u.onend = next
    u.onerror = () => {
      if (guide.speaking !== job) return
      stopSpeaking()
      toast('没有读出声音，请检查设备的中文朗读设置。')
    }
    window.speechSynthesis.speak(u)
  }
  next()
}
function readAloud(b) {
  const warn = readerWarning(state.doc)
  if (guide.overview)
    return speak(b, [
      state.doc.reading.title,
      state.doc.reading.summary,
      state.doc.reading.next_step,
      warn,
      ...priorities().map(({ p }) => p.title + '。' + p.brief),
    ])
  const p = currentPoint(),
    extra = guide.extras.get(guide.index)
  speak(b, [
    warn,
    state.doc.reading.title,
    p.title + '。' + p.answer,
    extra?.plain,
    '接下来，' + p.action,
    '可以这样问对方。' + p.ask,
  ])
}
function openReading(reset = false, start = null) {
  const d = state.doc,
    r = d.reading
  if (!r?.points.length) return page('chat')
  if (reset || guide.id !== d.id) {
    guide.index = r.points[start] ? start : 0
    guide.overview = !r.points[start] && r.points.length > 1
    guide.id = d.id
    guide.checked = new Set()
    guide.extras = new Map()
    guide.pending = new Set()
    try {
      const stored = JSON.parse(localStorage.getItem('checked-' + d.id) || '[]')
      if (Array.isArray(stored))
        for (const key of stored)
          if (r.points.some((p) => p.key === key)) guide.checked.add(key)
    } catch {}
  }
  page('reader')
  $('reader').innerHTML = `<div class="read-shell">
 <div class="read-top">
  <div class="read-file">${file(d)}<strong>${esc(nice(d.title))}</strong>${d.sample ? '<span class="badge example">虚构示例</span>' : ''}</div>
  <div class="read-controls">${btn('read', ic('general') + (d.ocr_pages?.length ? '看识别文字' : '看原文'), 'quiet')}
  ${btn('checklist', ic('list') + '办事清单', 'secondary')}
  ${btn('talk', ic('chat') + (state.turns.length ? '继续提问' : '直接提问'), 'primary')}</div>
 </div>
 ${uploadWarning(d)}
 <div id="readContent"></div>
 <div class="read-notes">${r.review.map((v) => `<p>${ic('inspect')}${esc(v)}</p>`).join('')}
 <p>${ic('general')}以上解读根据文件文字整理，可能有遗漏。重要决定请对照原件。${!d.sample ? btn('correct', esc(label(d)) + ' · 更正', 'textbtn') : ''}</p></div>
 </div>`
  if (guide.overview) overview()
  else drawStep()
  $('reader').scrollTop = 0
}
function quoteLabel(q, d) {
  if (d.ocr_pages?.includes(q.page))
    return d.pages.length === 1
      ? '图片识别文字'
      : '第 ' + q.page + ' 页 · 识别文字'
  return d.title.toLowerCase().endsWith('.pdf')
    ? '第 ' + q.page + ' 页'
    : '文件原文'
}
function glossary(p) {
  const terms = [
    [
      '抵扣',
      '把应付的钱从原本要退给您的钱里减掉。先核对每一笔扣了多少、为什么扣。',
    ],
    [
      '书面通知',
      '用文字把事情告诉对方。请先问清送到哪里、哪种方式算收到，留好送达记录。',
    ],
    [
      '违约金',
      '一方没做到约定的事，按约定可能要付给另一方的钱。要看具体条件和算法。',
    ],
    [
      '工作日',
      '通常指正常上班的日子。遇到节假日或调休，最好请对方写明最后一天的日期。',
    ],
    ['租赁期', '约定从哪天开始租，到哪天结束。'],
    ['承租人', '租房子来住的人，也就是租客。'],
    ['出租人', '把房子租给别人的一方，可以是个人或公司。'],
    ['租金', '租房子要付的房租。留意标价按多久算、每次要交多久的钱。'],
    ['自然损耗', '正常使用一段时间后出现的磨损或老化。'],
    [
      '保修期',
      '可以按保修条件申请维修的时间范围。哪些情况免费，还要看保修范围。',
    ],
    ['自动续费', '到期后可能继续扣下一期的钱，留意关闭续费的时间。'],
    ['报销', '先自己垫付，再按规定向单位申请把钱领回来。'],
  ]
  const text = p.quotes.map((q) => q.text.replace(/\s/g, '')).join(' ')
  const found = terms.filter(([word]) => text.includes(word)).slice(0, 3)
  if (!found.length) return ''
  return `<details class="words"><summary>${ic('books')}这些词是什么意思？ ${ic('down')}</summary>${found.map(([word, note]) => `<p><b>${word}</b>　${note}</p>`).join('')}</details>`
}
function renderExtra() {
  const box = $('extra')
  if (!box) return
  const n = guide.index,
    x = guide.extras.get(n)
  if (guide.pending.has(n))
    box.innerHTML = '<span class="loader"></span> 正在用本机模型细读这条原文…'
  else if (x)
    box.innerHTML = `<strong>再讲细一点</strong><p>${esc(x.plain)}</p><p>还可以问对方「${esc(x.action)}」</p><small>由本机模型解释，请对照下方原文。</small>`
  else if (x === null)
    box.innerHTML =
      '<p>这段话还有不确定的地方。请对照下方原文，或点“接着问”查资料。</p>'
  else
    box.innerHTML = state.ws.providers.local.enabled
      ? btn('explain', ic('books') + '再讲细一点', 'quiet')
      : ''
  box.classList.toggle('expanded', x !== undefined || guide.pending.has(n))
}
function drawStep(focus = false) {
  const d = state.doc,
    points = d.reading.points,
    n = guide.index,
    p = points[n]
  guide.overview = false
  const hash = '#reader/' + d.id + '/' + (n + 1)
  if (!$('steps') || !$('readContent').contains($('steps'))) {
    $('readContent').innerHTML = `<div class="detail-head">
    ${points.length > 1 ? btn('overview', ic('prev') + '全部要点', 'secondary') : ''}
    <p>${esc(d.reading.title)}${d.reading.is_template ? ' · 示范文本，金额和勾选项请对照原件' : ''}</p></div>
    <div class="read-columns">
     <aside class="step-list" aria-label="全部要点"><div class="spread"><b>逐条看</b><span>共 ${points.length} 条</span></div><div id="steps"></div></aside>
     <div id="step" aria-live="polite"></div></div>`
  }
  if (location.hash !== hash)
    history.replaceState(null, '', location.pathname + location.search + hash)
  $('steps').innerHTML = points
    .map((pt, i) =>
      stepButton(
        i,
        `<span>${guide.checked.has(pt.key) ? ic('check') : i + 1}</span>${esc(pt.title)}`,
        'step-link',
        i === n ? 'aria-current="step"' : '',
      ),
    )
    .join('')
  const quoted = [...new Set(p.quotes.map((q) => quoteLabel(q, d)))].join('、')
  $('step').innerHTML = `<article class="reader-card">
 <div class="step-head"><span>第 ${n + 1} 条 / 共 ${points.length} 条</span>
 ${btn('pick', ic('list') + '选一条', 'quiet pick')}
 ${btn('speak', ic('speak') + '读给我听', 'quiet', 'id="speak"')}</div>
 <div class="point-title"><h2 tabindex="-1" id="stepTitle">${esc(p.title)}</h2><span id="stepStatus">${stepStatus(p)}</span></div>
 <p class="plain">${esc(p.answer)}</p>
 <div class="do-next"><h3>${ic('check')}接下来怎么做</h3><p>${esc(p.action)}</p></div>
 <label class="done-line"><input type="checkbox" id="stepDone" ${guide.checked.has(p.key) ? 'checked' : ''}>这件事我办好了</label>
 <div class="say"><div class="spread"><h3>可以这样问对方</h3>${btn('copyAsk', ic('copy') + '复制', 'quiet')}</div><p>“${esc(p.ask)}”</p></div>
 <div id="extra"></div>${glossary(p)}
 <details class="quotes"><summary>${ic('handbook')}${p.quotes.some((q) => d.ocr_pages?.includes(q.page)) ? '对照识别文字' : '对照原文'} <span>${esc(quoted)}</span>${ic('down')}</summary>
 ${p.quotes.map((q, j) => `<blockquote>${esc(q.text)}<div>${btn('locate', esc(quoteLabel(q, d)) + ' · 看上下文 ' + ic('go'), 'quiet', `data-i="${j}"`)}</div></blockquote>`).join('')}</details>
 <div class="step-nav">
 ${stepButton(n - 1, ic('prev') + '上一条', 'quiet', n === 0 ? 'disabled' : '')}
 ${btn('pointAsk', ic('chat') + '接着问', 'secondary')}
 ${n + 1 < points.length ? stepButton(n + 1, '下一条' + ic('arrow'), 'primary') : btn('checklist', '看清单' + ic('arrow'), 'primary')}</div></article>`
  $('stepDone').onchange = (e) => setChecked(n, e.target.checked)
  renderExtra()
  const selected = $('steps').querySelector('[aria-current]')
  const list = selected.parentElement.parentElement
  if (
    selected.offsetTop + selected.offsetHeight >
      list.clientHeight + list.scrollTop ||
    selected.offsetTop < list.scrollTop
  )
    list.scrollTop = selected.offsetTop - list.clientHeight / 2
  if (focus) {
    $('stepTitle').focus({ preventScroll: true })
    if (
      matchMedia('(max-width:810px)').matches ||
      $('step').getBoundingClientRect().top < 75
    )
      $('step').scrollIntoView({ block: 'start' })
    else $('reader').scrollTop = 0
  }
}
function locateQuote(q) {
  const d = state.doc,
    pageText = d.pages[q.page - 1],
    pos = pageText.indexOf(q.text)
  if (pos < 0) return toast('没有定位到这句话，请打开完整原文。')
  modal(
    quoteLabel(q, d),
    `<p class="source-text">${esc(pageText.slice(0, pos))}<mark id="located">${esc(q.text)}</mark>${esc(pageText.slice(pos + q.text.length))}</p>`,
  )
  $('located').scrollIntoView({ block: 'center' })
}
function checklist() {
  const d = state.doc,
    r = d.reading
  modal(
    '办事清单',
    `<div class="to-do"><strong>${esc(nice(d.title))}</strong>
 <p>办完一项就打个勾。进度只保存在这个浏览器里。</p>
 ${r.points.map((p, i) => `<label><input type="checkbox" data-todo="${i}" ${guide.checked.has(p.key) ? 'checked' : ''}><span><b>${esc(p.title)}</b>${esc(p.action)}</span></label>`).join('')}
 <div class="spread"><span id="progress"></span>${btn('print', ic('general') + '打印清单', 'secondary')}</div></div>`,
  )
  const update = () => {
    $('progress').textContent =
      `已办 ${guide.checked.size} / ${r.points.length} 项`
  }
  update()
  $('body')
    .querySelectorAll('[data-todo]')
    .forEach(
      (c) =>
        (c.onchange = () => {
          const i = Number(c.dataset.todo)
          setChecked(i, c.checked)
          update()
        }),
    )
}
function printChecklist() {
  const sheet = document.createElement('section')
  sheet.id = 'print-steps'
  sheet.innerHTML = $('body').innerHTML
  sheet.querySelectorAll('input').forEach((c) => {
    c.checked = guide.checked.has(
      state.doc.reading.points[Number(c.dataset.todo)].key,
    )
  })
  document.body.appendChild(sheet)
  try {
    window.print()
  } finally {
    sheet.remove()
  }
}
function goChat() {
  page('chat')
  drawPinned()
  renderFeed()
  evidence()
  $('question').focus()
}
async function readerAction(b) {
  const a = b.dataset.action,
    n = Number(b.dataset.i),
    d = state.doc
  switch (a) {
    case 'large':
      largeText(!$('large').matches('[aria-pressed=true]'))
      break
    case 'reader': {
      const i = stepIndex(active())
      if (guide.id !== d.id) openReading(true, i)
      else {
        if (i >= 0) {
          guide.index = i
          guide.overview = false
        }
        openReading()
      }
      break
    }
    case 'overview':
      stopSpeaking()
      overview()
      $('overviewTitle').focus({ preventScroll: true })
      break
    case 'message':
      makeMessage()
      break
    case 'draft':
      draftMessage()
      break
    case 'copyMessage':
      await copyMessage()
      break
    case 'step':
      stopSpeaking()
      close()
      guide.index = n
      drawStep(true)
      break
    case 'pick':
      modal('想先看哪一条？', $('steps').innerHTML)
      break
    case 'locate':
      locateQuote(currentPoint().quotes[n])
      break
    case 'checklist':
      stopSpeaking()
      checklist()
      break
    case 'print':
      printChecklist()
      break
    case 'speak':
      readAloud(b)
      break
    case 'copyAsk':
      try {
        await navigator.clipboard.writeText(currentPoint().ask)
        toast('已复制，可以粘贴给对方。')
      } catch {
        modal('长按或选中文字复制', `<p>${esc(currentPoint().ask)}</p>`)
      }
      break
    case 'talk':
      state.focusPoint = null
      goChat()
      break
    case 'pointAsk':
      stopSpeaking()
      state.terms = ''
      modelUI()
      askPoint()
      break
    case 'runPoint':
      await runPoint(b)
      break
    case 'morePoint':
      stopSpeaking()
      askPoint()
      break
    case 'listenAnswer':
      readAnswer(b)
      break
    case 'wholeFile':
      state.focusPoint = null
      drawPinned()
      $('question').focus()
      break
    case 'explain': {
      const i = guide.index,
        pending = guide.pending,
        extras = guide.extras
      if (pending.has(i)) return true
      pending.add(i)
      renderExtra()
      try {
        const res = await api(`documents/${d.id}/reading/${i}/explain`, {
          method: 'POST',
        })
        extras.set(i, res.explanation)
      } catch {
        extras.set(i, null)
      } finally {
        pending.delete(i)
        if (state.doc === d && guide.index === i) renderExtra()
      }
      break
    }
    default:
      return false
  }
  return true
}
