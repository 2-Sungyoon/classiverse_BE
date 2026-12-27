// A work, chapter and narrator determine the revision history together.
const $ = selector => document.querySelector(selector)
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => '&#' + c.charCodeAt(0) + ';')
const options = (items, selected, title) => items.map(item =>
  `<option value="${esc(item.id)}" ${item.id === selected ? 'selected' : ''}>${esc(title(item))}</option>`).join('')
const toggle = (selector, attr, value) => document.querySelectorAll(selector).forEach(button =>
  button.setAttribute('aria-pressed', String(button.dataset[attr] === value)))
const checked = value => value ? 'checked' : ''
const disabled = value => value ? 'disabled' : ''
const byId = (rows, id) => rows.find(row => row.id === id)
const id = () => crypto.randomUUID()
const controls = $('#scope')
const message = $('#message')
const detail = $('#detail')
const viewport = $('#viewport')
let books, book, chapter, actor, draft, graph, nodeId, sources, priorGraph
let page = 'story', tool = 'edit', dirty = false, busy = false, instruction = '', query = ''
let drawTimer, route = -1, reason = '', readAll = false
const proposalEdits = new Map()
const node = () => byId(graph.nodes,nodeId)
const review = () => dirty ? null : draft.review
const paths = () => review()?.paths || []
const issues = () => review()?.issues || []
const selectedScope = () => ({ work:book.id, edition: book.edition, chapter:chapter.id, actor:actor.id })
const avatar = () => book.id==='pride-and-prejudice' && ['darcy','bingley','jane','liz'].includes(actor.id)
  ? `<img src="/art/${actor.id}.png" width="40" height="42" alt="" class="portrait">` : ''

function notify(text,error=false) {
  message.className = error ? 'error' : ''
  message.textContent = text
}
async function send(payload) {
  const response = await fetch('/api', {
    method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)
  })
  const result = await response.json()
  if (!response.ok || result.error) {
    throw Object.assign(Error(result.error || '처리하지 못했습니다.'),{ conflict:response.status === 409 })
  }
  return result
}
const call = (action,extra={}) => send({
  op:'production', action, requestId:id(), ...selectedScope(), rev:draft.rev, ...extra
})

async function run(label, fn, cancellable=false) {
  if (busy) return
  busy = true
  $('#screens').inert = controls.inert = true
  notify(label)
  message.className = 'pending'
  const requestId = id()
  if (cancellable) {
    const cancel = document.createElement('button')
    cancel.className = 'tiny'
    cancel.textContent = '취소'
    message.append(cancel)
    cancel.onclick = async () => {
      cancel.disabled = true
      try {
        const result = await send({op:'cancel',requestId})
        if (cancel.isConnected) cancel.textContent = result.cancelled ? '취소 요청됨' : '처리 상태 확인 중'
      } catch {
        if (cancel.isConnected) { cancel.disabled = false; cancel.textContent = '다시 취소' }
      }
    }
  }
  try {
    await fn(requestId)
    if (message.className === 'pending') notify('')
  } catch (error) {
    notify(error.message, true)
    if (error.conflict || !draft) {
      const reload = document.createElement('button')
      reload.textContent = draft ? '최신 판 열기' : '다시 열기'
      reload.onclick = () => {
        if (mayLeave()) location.reload()
      }
      message.append(reload)
    }
  } finally {
    busy = false
    $('#screens').inert = controls.inert = false
  }
}
function mayLeave() {
  return (!dirty && !proposalEdits.size) || confirm('저장하지 않은 원고와 근거 후보 수정이 사라집니다. 계속하시겠습니까?')
}
window.addEventListener('beforeunload',event=>{
  if (dirty || proposalEdits.size || busy) { event.preventDefault(); event.returnValue = true }
})

function renderScope() {
  controls.innerHTML = `<label>작품<select id="work">${options(books,book.id,r=>r.title)}</select></label>
    <label>챕터<select id="chapter">${options(book.chapters,chapter.id,r=>r.title)}</select></label>
    <label>화자<select id="actor">${options(book.actors.filter(a=>chapter.actors.includes(a.id)),actor.id,r=>r.name)}</select></label>`
}
function choose(workId,chapterId,actorId) {
  const nextBook = byId(books,workId) || books[0]
  const nextChapter = byId(nextBook.chapters,chapterId) || nextBook.chapters[0]
  const nextActor = byId(nextBook.actors, nextChapter.actors.includes(actorId) ? actorId : nextChapter.actors[0])
  return {work:nextBook.id, edition:nextBook.edition, chapter:nextChapter.id, actor:nextActor.id}
}
async function open(scope) {
  const value = await send({op:'production',action:'open',requestId:id(),...scope})
  book = byId(books,scope.work)
  chapter = byId(book.chapters,scope.chapter)
  actor = byId(book.actors,scope.actor)
  page = 'story'
  tool = 'edit'
  nodeId = null
  sources = null
  proposalEdits.clear()
  query = ''
  instruction = value.review?.resume_available ? value.review.instruction || '' : ''
  renderScope()
  accept(value)
  history.replaceState(null,'','?' + new URLSearchParams(scope))
  viewport.scrollTop = 0
  center()
}
controls.onchange = event => {
  const target = event.target
  const next = choose($('#work').value, target.id === 'work' ? null : $('#chapter').value,
    target.id === 'work' ? null : $('#actor').value)
  renderScope()
  if (mayLeave()) run('챕터를 여는 중입니다.',()=>open(next))
}
function accept(value, previous=null) {
  draft = value
  priorGraph = previous
  graph = structuredClone(value.graph)
  nodeId = node()?.id || graph.start
  dirty = readAll = false
  reason = ''
  route = -1
  $('#screens').hidden = false
  render()
}
function render() {
  toggle('[data-page]','page',page)
  for (const name of ['story','source','history']) $('#'+name).hidden = name !== page
  $('#actions').innerHTML = page === 'story' ? `
    <button class="weak" id="revert" hidden>수정 취소</button>
    <button data-op="save">초안 저장</button><button data-op="inspect">전체 경로 검토</button>
    <button data-op="generate" class="primary">AI 챕터 집필</button>` : ''
  updateVersion()
  if (page === 'story') { draw(); inspect() }
  if (page === 'history') renderHistory()
  if (page === 'source') renderSource()
}
function updateVersion() {
  if ($('#revert')) $('#revert').hidden = !dirty
  $('#version').innerHTML = `<small>현재 ${draft.rev}판　/　${draft.published ? '공개 '+draft.published+'판' : '기본 원고 공개'}
    ${dirty ? '<span class="warn">　저장 전</span>' : ''}</small>`
}
function change() {
  dirty = true
  readAll = false
  route = -1
  updateVersion()
  clearTimeout(drawTimer)
  drawTimer = setTimeout(draw,120)
}
function selectNode(selected,locate=true) {
  nodeId = selected
  tool = 'edit'
  draw()
  inspect()
  if (locate) center()
  else if (matchMedia('(max-width: 980px)').matches) $('.inspector').scrollIntoView({block:'start'})
}
function center() {
  const active = $('#graph [aria-current]')
  if (!active) return
  const target = active.getBoundingClientRect(), panel = viewport.getBoundingClientRect()
  viewport.scrollBy(target.left + target.width/2 - panel.left - panel.width/2,
                    target.top + target.height/2 - panel.top - panel.height/2)
}

// Longest predecessor depth keeps joins below both incoming paths. Any cycle
// under construction is still visible and editable before server inspection.
function layers() {
  const indegree = new Map(graph.nodes.map(n=>[n.id,0]))
  const depth = new Map()
  for (const n of graph.nodes) for (const edge of n.choices) {
    if (indegree.has(edge.to)) indegree.set(edge.to,indegree.get(edge.to)+1)
  }
  const queue = graph.nodes.filter(n=>!indegree.get(n.id))
  const rows = []
  for (const n of queue) {
    const row = depth.get(n.id) || 0
    ;(rows[row] ||= []).push(n)
    for (const {to} of n.choices) {
      if (!indegree.has(to)) continue
      depth.set(to,Math.max(row+1,depth.get(to) || 0))
      indegree.set(to,indegree.get(to)-1)
      if (!indegree.get(to)) queue.push(byId(graph.nodes,to))
    }
  }
  for (const n of graph.nodes) if (indegree.get(n.id)) rows.push([n])
  return rows
}
function draw() {
  clearTimeout(drawTimer)
  if (!graph || page !== 'story') return
  const path = paths()[route]
  const marked = new Set(issues().map(issue=>issue.node))
  const single = graph.nodes.filter(n=>n.choices.length === 1).length
  const double = graph.nodes.filter(n=>n.choices.length === 2).length
  $('#summary').textContent = `장면 ${graph.nodes.length}개　/　진행 ${single}개　/　분기 ${double}개`
  $('#route').innerHTML = `<option value="-1">${paths().length?'전체 흐름':'검토 후 경로 선택'}</option>` + paths().map((p,i)=>
    `<option value="${i}">경로 ${i+1} (${p.length}개 장면)</option>`).join('')
  $('#route').value = String(route)
  $('#route').disabled = !paths().length
  const card = n => {
    const kind = n.id === graph.start ? '시작' : !n.choices.length ? '끝' : n.common ? '공통' : n.choices.length === 2 ? '분기' : '진행'
    const badge = n.common ? 'join' : n.choices.length === 2 ? 'split' : ''
    const mark = marked.has(n.id)
    return `<button class="node ${path && !path.includes(n.id) ? 'inactive' : ''} ${mark ? 'marked' : ''}"
      data-id="${esc(n.id)}" ${nodeId === n.id ? 'aria-current="true"' : ''}>
      <span><code>${esc(n.id)}</code><span class="flag ${badge}">${kind}</span>
      ${mark ? '<span class="flag fault">확인</span>' : ''}</span>
      <span class="snippet">${esc(n.text || '대사 입력')}</span>
      <span class="ports">${n.choices.map(e=>`<span><b>${esc(e.label || '빈 선택지')}</b></span>`).join('')}</span></button>`
  }
  $('#graph').innerHTML = layers().map(row=>`<div class="layer">${row.map(card).join('')}</div>`).join('')
  requestAnimationFrame(connect)
}
function connect() {
  if (page !== 'story' || !graph) return
  const path = paths()[route]
  const base = $('#canvas').getBoundingClientRect()
  const cards = new Map([...document.querySelectorAll('.node')].map(n=>[n.dataset.id,n]))
  const lines = []
  for (const n of graph.nodes) {
    const from = cards.get(n.id)
    if (!from) continue
    const ports = from.querySelectorAll('.ports span')
    n.choices.forEach(({to},i)=>{
      if (!cards.has(to) || !ports[i]) return
      const a = ports[i].getBoundingClientRect(), b = cards.get(to).getBoundingClientRect()
      const x = a.left+a.width/2-base.left, y = from.getBoundingClientRect().bottom-base.top
      const end = b.left+b.width/2-base.left, bottom = b.top-base.top-3, mid = (y+bottom)/2
      const hot = path ? path.some((id,j)=>id===n.id && path[j+1]===to) : [n.id,to].includes(nodeId)
      lines.push(`<path class="${hot?'hot':path?'dim':''}" d="M${x} ${y} C${x} ${mid} ${end} ${mid} ${end} ${bottom} m-4 -5 4 5 4 -5"/>`)
    })
  }
  $('#wires').innerHTML = lines.join('')
}
new ResizeObserver(connect).observe($('#canvas'))
$('#route').onchange = event => { route = Number(event.target.value); draw() }
$('#locate').onclick = center
$('#compact').onclick = event => {
  const compact = $('#canvas').classList.toggle('compact')
  event.target.setAttribute('aria-pressed',String(compact))
  event.target.textContent = compact ? '원래 크기' : '축소'
  requestAnimationFrame(()=>{ connect(); center() })
}
$('#graph').onclick = event => {
  const button = event.target.closest('[data-id]')
  if (button) selectNode(button.dataset.id,false)
}

function instructionBox() {
  return `<label>집필과 검토 요청 <textarea id="instruction" rows="2" maxlength="400"
    placeholder="이 인물이 아는 사실과 추측을 말투에서 구분해 주세요.">${esc(instruction)}</textarea></label>`
}
function issuesList(rows) {
  return rows.map(item=>`<div class="group">
    <div class="row"><strong class="${item.level==='block'?'bad':'warn'}">${item.level==='block'?'승인 차단':'확인 권장'}</strong>
    ${item.node ? `<button class="tiny" data-go="${esc(item.node)}">${esc(item.node)} 열기</button>` : ''}
    ${item.path ? `<button class="tiny" data-path="${esc(item.path-1)}">경로 ${esc(item.path)}</button>` : ''}</div>
    <p>${esc(item.message)}</p>${item.quote ? `<blockquote>${esc(item.quote)}</blockquote>` : ''}</div>`).join('')
}
function inspect() {
  toggle('[data-tool]','tool',tool)
  if (tool === 'checks') return renderChecks()
  if (tool === 'publish') return renderPublish()
  const n = node()
  const inbound = graph.nodes.flatMap(p=>p.choices.filter(e=>e.to===n.id).map(e=>({p,e})))
  const available = graph.nodes.filter(p=>p.id!==n.id)
  const transitions = n.choices.map((edge,i)=>`<div class="group">
    <div class="row spread"><strong>${n.choices.length===1?'한 번 눌러 진행':'선택지 '+(i+1)}</strong>
      <button class="tiny" data-insert="${i}" ${disabled(graph.nodes.length>=48)}>사이에 장면 추가</button>
      <button class="weak tiny" data-drop="${i}">연결 끊기</button></div>
    <label>버튼 문구<input maxlength="70" data-edge="${i}" data-field="label" value="${esc(edge.label)}"></label>
    <div class="pair"><label>이동할 장면<select data-edge="${i}" data-field="to">${options(available,edge.to,r=>r.id+'　'+r.text.slice(0,15))}</select></label>
      <label>신뢰 변화<select data-edge="${i}" data-field="trust">${[0,1,2].map(v=>`<option value="${v}" ${v===edge.trust?'selected':''}>+${v}</option>`).join('')}</select></label></div>
    <div><button class="tiny" data-go="${esc(edge.to)}">${esc(edge.to)} →</button>
    <span class="muted">${esc(byId(graph.nodes,edge.to)?.text)}</span></div>
  </div>`).join('')
  const canSplit = n.choices.length===1 && graph.nodes.length<=46 && byId(graph.nodes,n.choices[0].to)?.choices.length
  detail.innerHTML = `<div class="row spread"><div class="row">${avatar()}<h2>${esc(actor.name)}</h2></div><code>${esc(n.id)}</code></div>
    <details><summary>챕터와 화자 설정</summary>${profile()}</details>
    ${issuesList(issues().filter(issue=>issue.node===n.id))}
    ${inbound.length ? `<details open><summary>이 장면에 도착한 경로 ${inbound.length}개</summary>
      <div class="stack">${inbound.map(({p,e})=>`<div><button class="tiny" data-go="${esc(p.id)}">← ${esc(p.id)}</button>
      <span class="muted">${esc(p.text)}</span><p class="accent">독자　${esc(e.label)}</p></div>`).join('')}</div></details>` : ''}
    <label>대사<textarea id="line" maxlength="200" rows="3">${esc(n.text)}</textarea></label>
    <div class="pair"><label>감정<input id="mood" maxlength="30" value="${esc(n.mood)}"></label>
    <label class="check" style="align-self:end"><input id="common" type="checkbox" ${checked(n.common)}>공통 사건으로 고정</label></div>
    <details><summary>인용할 근거 1~6개　<span id="refs">${esc(n.facts.join(', '))}</span></summary>
      <div class="stack">${draft.facts.map(f=>`<label class="check"><input type="checkbox" data-ref="${esc(f.id)}" ${checked(n.facts.includes(f.id))}>
        <span><b>${esc(f.id)}</b>　${esc(f.text)}<small>${esc(f.source)}</small></span></label>`).join('')}</div></details>
    ${instructionBox()}
    <button data-op="regenerate" ${disabled(n.common)}>이 대사만 AI로 다시 쓰기</button>
    <small id="modelHint">${n.common?'공통 사건의 대사는 직접 편집해 주세요.':'모델은 연결을 유지합니다. 생성 후 전체 경로를 검토합니다.'}</small>
    <h3 class="divider">다음 장면</h3>
    ${transitions || '<small>이어지는 버튼이 없는 마지막 장면입니다.</small>'}
    <div class="row">
      ${n.choices.length<2 ? `<button id="addLink" ${disabled(available.length<=n.choices.length)}>기존 장면 연결</button>` : ''}
      ${!n.choices.length ? `<button id="append" ${disabled(graph.nodes.length>=48)}>마지막 장면 추가</button>` : ''}
      ${canSplit ? `<button id="fork">두 갈래 직접 만들기</button>
        <button data-op="branch" ${disabled(n.common)}>AI로 두 갈래 만들기</button>` : ''}
      ${n.id!==graph.start ? '<button id="remove" class="weak">장면 삭제</button>' : ''}
    </div>
    <small>두 갈래는 다섯 번 이내에 공통 사건에서 합류합니다. 마지막 장면은 하나입니다. 최대 48개 장면, 16개 경로까지 지원합니다.</small>`
}
function profile() {
  return `<div class="stack"><p>${esc(chapter.summary)}</p>
    <p><b>말투</b>　${esc(actor.voice)}</p><p><b>바라는 것</b>　${esc(actor.desire)}</p>
    <p><b>행동 원칙</b>　${esc(actor.guard)}</p>
    ${actor.address ? `<p><b>호칭</b>　${esc(actor.address)}</p>` : ''}
    ${draft.facts[0]?.limit ? `<p class="warn"><b>관찰 범위</b>　${esc(draft.facts[0].limit)}</p>` : ''}
    ${draft.previous ? `<details open><summary>직전 회차의 같은 인물　/　${esc(draft.previous.chapter)}</summary>
      <p class="muted">${draft.previous.revision ? '승인 '+draft.previous.revision+'판' : '기본 원고'}의 모든 경로가 공유하는 마지막 대사입니다.</p>
      <blockquote>${esc(draft.previous.ending)}</blockquote>
      <ul>${draft.previous.events.map(t=>`<li>${esc(t)}</li>`).join('')}</ul></details>` : ''}
    ${(actor.examples||[]).map(t=>`<blockquote>${esc(t)}</blockquote>`).join('')}</div>`
}
detail.oninput = event => {
  const field = event.target
  if (field.id==='instruction') { instruction = field.value; return }
  if (field.id==='reason') { reason = field.value; return }
  if (field.id==='readAll') { readAll = field.checked; return }
  const n = node()
  if (field.id === 'line') n.text = field.value
  else if (field.id === 'mood') n.mood = field.value
  else if (field.id === 'common') {
    n.common = field.checked
    $('[data-op="regenerate"]').disabled = n.common
    if ($('[data-op="branch"]')) $('[data-op="branch"]').disabled = n.common
    $('#modelHint').textContent = n.common ? '공통 사건의 대사는 직접 편집해 주세요.' : '연결을 유지하고 대사만 다시 씁니다.'
  } else if (field.dataset.ref) {
    if (field.checked && n.facts.length>=6) {
      field.checked = false; notify('근거를 최대 6개까지 선택할 수 있습니다.',true); return
    }
    n.facts = [...detail.querySelectorAll('[data-ref]:checked')].map(c=>c.dataset.ref)
    $('#refs').textContent = n.facts.join(', ')
  } else if (field.dataset.field) {
    const {edge,field:key} = field.dataset
    n.choices[edge][key] = key==='trust' ? Number(field.value) : field.value
    if (key==='to') { change(); inspect(); return }
  } else return
  change()
}
function newScene(to) {
  const n = {id:'s-'+id().slice(0,10),text:'',mood:node().mood,common:false,facts:[...node().facts],
    choices:to ? [{label:'계속 읽기',to,trust:0}] : []}
  graph.nodes.push(n)
  return n
}
function restructure(btn) {
  const n = node()
  let next = nodeId
  if (btn.hasAttribute('data-insert')) {
    const e = n.choices[+btn.dataset.insert]
    next = e.to = newScene(e.to).id
  } else if (btn.id==='append') {
    next = newScene().id
    n.choices.push({label:'계속 읽기',to:next,trust:0})
  } else if (btn.id==='fork') {
    const link = n.choices[0]
    const merge = byId(graph.nodes,link.to)
    if (!merge?.choices.length) { notify('마지막 장면 앞에 공통 사건을 먼저 추가해 주세요.',true); return }
    merge.common = true
    n.choices = [0,1].map(()=>{
      const reaction = newScene(merge.id)
      reaction.choices[0].label = link.label
      return {label:'',to:reaction.id,trust:link.trust}
    })
    notify('두 선택지의 문구와 각 장면의 반응을 작성해 주세요.')
  } else if (btn.id==='addLink') {
    const to = graph.nodes.find(p=>p.id!==n.id && !n.choices.some(e=>e.to===p.id))
    if (!to) return
    n.choices.push({label:'',to:to.id,trust:0})
    notify('버튼 문구와 연결할 장면을 지정해 주세요.')
  } else if (btn.hasAttribute('data-drop')) {
    n.choices.splice(+btn.dataset.drop,1)
  } else if (btn.id==='remove') {
    const incoming = graph.nodes.flatMap(p=>p.choices).filter(e=>e.to===n.id)
    if (incoming.length && n.choices.length!==1) {
      notify('이 장면으로 이어지는 연결을 먼저 다른 곳으로 바꿔 주세요.',true); return
    }
    if (!confirm('이 장면을 삭제하고 앞 장면을 다음 장면에 바로 연결할까요?')) return
    for (const e of incoming) e.to = n.choices[0].to
    graph.nodes = graph.nodes.filter(p=>p.id!==n.id)
    next = graph.start
  } else return
  change()
  selectNode(next)
}

function reportDetails(report) {
  const {plan, attempts=[], assessments=[]} = report
  const planText = plan ? `<details><summary>기획과 집필 근거</summary>
    <p>${esc(plan.strategy)}</p>
    ${Object.entries(plan.fact_ids).map(([key,refs])=>`<small>${esc(key)}　/　${esc(refs.join(', '))}</small>`).join('')}
    ${Object.entries(plan.forks).map(([key,pair])=>`<div class="record">
      <button class="tiny" data-go="${esc(key)}">${esc(key)} 분기</button>
      <div>① ${esc(pair.a)}</div><div>② ${esc(pair.b)}</div>
    </div>`).join('')}</details>` : ''
  const changes = attempts.filter(item=>item.before).map(item=>`<details>
    <summary>${esc(item.before.id)} 재집필 전 원고</summary>
    <blockquote>${esc(item.before.text)}</blockquote>${issuesList(item.issues)}
    </details>`).join('')
  const quotes = assessments.map(r=>`<details>
    <summary>경로 ${r.path}에서 인용한 답변과 합류 대사</summary>
    ${Object.entries(r.checks).map(([key,check])=>`<div class="record">
      <div class="row"><button class="tiny" data-go="${esc(key)}">분기 ${esc(key)}</button>
      <button class="tiny" data-go="${esc(report.forks[key])}">합류 ${esc(report.forks[key])}</button></div>
      <small>답변</small><blockquote>${esc(check.reply)}</blockquote>
      <small>합류</small><blockquote>${esc(check.join)}</blockquote>
    </div>`).join('')}</details>`).join('')
  return planText+changes+quotes
}
// Show what the current generation request changed before the editor approves it.
function revisionDiff() {
  if (!priorGraph) return ''
  const line = n => [n.text, n.mood, n.facts.join(', '), n.common?'공통 사건':'',
    ...n.choices.map(c=>c.label+' → '+c.to)].filter(Boolean).join(' / ')
  const changes = graph.nodes.flatMap(n=>{
    const before = byId(priorGraph.nodes,n.id)
    if (before && line(before)===line(n)) return []
    return [`<div class="record">
      <div><button class="tiny" data-go="${esc(n.id)}">${esc(n.id)} 열기</button></div>
      ${before?`<small>직전 원고</small><blockquote>${esc(line(before))}</blockquote>`:''}
      <small>${before?'변경':'추가'}</small><p>${esc(line(n))}</p>
    </div>`]
  })
  return changes.length?`<details><summary>직전 요청으로 달라진 장면 ${changes.length}개</summary>${changes.join('')}</details>`:''
}
function renderChecks() {
  const report = review()
  detail.innerHTML = `<h2>모든 경로의 앞뒤 맥락</h2>
    ${instructionBox()}
    <div class="row"><button data-op="review">AI 맥락 검토</button><button id="readPath" ${disabled(!paths().length)}>경로 따라 읽기</button></div>
    <small>상단 전체 경로 검토는 서버 규칙을 사용합니다. AI 집필과 검토는 이 기기의 모델을 호출하며 초안이 저장됩니다.</small>
    ${report ? `<div class="group"><strong>${paths().length}개 경로　/　${issues().length}개 확인 사항</strong>
      <span class="${report.status==='hold'?'warn':'ok'}">${report.status==='hold'?'보류 상태':draft.published===draft.rev?'승인 완료':'편집자 판단 대기'}</span>
      <small>${esc(report.model || '규칙 검토')}　${esc(report.source || '')}</small>
      ${report.model ? `<small>이번 모델 요청 ${esc(report.calls)}회　/　근거 검색 ${report.retrieval?.length || 0}건</small>
        ${report.reused_paths?.length ? `<small>이전 검토의 ${esc(report.reused_paths.join(', '))}번 경로는 인용을 다시 확인했습니다.</small>` : ''}
        ${report.resume_available ? '<small>같은 원고와 지시로 AI 맥락 검토를 다시 누르면 근거와 모델을 확인한 뒤 이어갑니다.</small>' : ''}
        ${report.instruction?`<blockquote>${esc(report.instruction)}</blockquote>`:''}
        ${report.retrieval?.length ? `<details><summary>검색한 근거</summary>${factList(draft.facts.filter(f=>report.retrieval.includes(f.id)))}</details>` : ''}` : ''}
      <div class="row">${paths().map((p,i)=>`<button data-path="${i}" class="tiny">${i+1}번 · ${p.length}장면</button>`).join('')}</div></div>
      ${revisionDiff()}
      ${issuesList(issues())}
      ${reportDetails(report)}` :
      '<p class="muted">아직 이 원고의 검토 결과가 없습니다. 상단에서 전체 경로를 검토해 주세요.</p>'}`
}
function viewPath(index) {
  const path = paths()[index]
  if (!path) return
  route = index
  draw()
  $('#modal article').innerHTML = `<h2>경로 ${index+1}　/　${esc(actor.name)}</h2>
    ${path.map((key,i)=>{
      const n = byId(graph.nodes,key)
      const edge = n.choices.find(e=>e.to===path[i+1])
      return `<div class="record"><small>${esc(key)}　${esc(n.mood)} ${n.common ? '　공통 사건' : ''}</small>
        <p>${esc(n.text)}</p>${edge ? `<p class="accent">독자　${esc(edge.label)}</p>` : ''}
        <div><button class="tiny" data-go="${esc(key)}">장면 수정</button></div></div>`
    }).join('')}`
  $('#modal').showModal()
  $('#modal').scrollTop = 0
}
function renderPublish() {
  const allowed = review()?.status === 'ready' && draft.token && !issues().some(i=>i.level==='block')
  detail.innerHTML = `<h2>${esc(chapter.title)}</h2>
    <p>${esc(actor.name)}의 ${draft.rev}판　/　${dirty?'저장 전 변경 있음':allowed?'승인 가능':draft.published===draft.rev?'공개 중':'검토 또는 수정 필요'}</p>
    <p class="muted">승인하면 다음에 이 챕터를 처음 여는 독자에게 적용됩니다. 이미 연 장면에는 영향을 주지 않습니다.</p>
    <label>결정 사유<textarea id="reason" rows="3" maxlength="400" placeholder="유지하거나 고칠 표현과 그 이유를 적어 주세요.">${esc(reason)}</textarea></label>
    <label class="check"><input id="readAll" type="checkbox" ${checked(readAll)}>선택별 반응과 공통 사건을 모든 경로에서 확인했습니다.</label>
    <div class="row"><button data-op="approve" class="primary" ${disabled(!allowed)}>이 원고 승인</button>
      <button data-op="hold" ${disabled(dirty)}>저장한 원고 보류</button>
      <button data-op="export">원고 JSON 저장</button></div>
    <small>파일에는 화면의 원고와 작품, 판본, 챕터, 화자 정보가 담깁니다. 저장 전 초안도 내보낼 수 있습니다.</small>`
}

function renderHistory() {
  const actions = {save:'저장',approve:'승인',hold:'보류',restore:'복원',generate:'챕터 집필',branch:'분기 생성',
    regenerate:'부분 집필',inspect:'규칙 검토',review:'AI 검토'}
  $('#history').innerHTML = `<div class="panel inset stack"><h2>${esc(chapter.title)}　/　${esc(actor.name)}</h2>
    <p class="muted">이전 원고는 새 초안으로 복원합니다. 새로 승인하기 전에는 독자에게 공개된 판이 유지됩니다.</p>
    <label>복원 사유<input id="restoreReason" maxlength="400"></label>
    ${draft.rev ? '<div><button data-restore="0">기본 원고로 복원</button></div>' : ''}
    ${draft.history.map(h=>`<div class="record">
      <div class="row spread"><strong>${esc(h.rev)}판　${esc(actions[h.action]||h.action)}</strong>
        ${h.rev===draft.published?'<span class="tag">공개 중</span>':''}
        <button class="tiny" data-restore="${h.rev}" ${disabled(h.rev===draft.rev)}>새 초안으로 복원</button>
      </div><small>${esc(h.created)} UTC</small><p>${esc(h.reason)}</p></div>`).join('') || '<p>저장된 이력이 없습니다.</p>'}</div>`
}
function factList(list) {
  return list.map(f=>`<div class="record"><small>${esc(f.id)}　${esc(f.source)}　${esc(f.knowledge)}</small><p>${esc(f.text)}</p></div>`).join('') ||
    '<small>이 범위의 자료가 없습니다.</small>'
}
function renderSource() {
  const revealed = book.chapters.slice(0,book.chapters.indexOf(chapter)+1).map(c=>c.id)
  const relations = (book.relations || []).filter(r=>[r.from,r.to].includes(actor.id) && revealed.includes(r.revealFrom))
  const name = id => byId(book.actors,id)?.name || book.supporting?.[id] || id
  const source = String(book.source || '')
  const link = /^https:\/\/www\.gutenberg\.org\//.test(source)
    ? `<a href="${esc(source)}" target="_blank" rel="noopener noreferrer">등록된 원작 ↗</a>` : esc(source)
  $('#source').innerHTML = `<div class="stack">
    <div class="panel stack inset">
      <div class="row spread"><h2>${esc(book.title)}</h2>${link}</div>
      <small>${esc(book.author)}　/　${esc(book.edition)}</small>
      <details><summary>이 시점의 인물 관계와 화자 설정</summary>${profile()}
        <ul class="vspace">${relations.map(r=>`<li>${esc(name(r.from))} → ${esc(name(r.to))}　${esc(r.type)}
          <small>${esc(byId(book.chapters,r.revealFrom)?.title)}부터 공개</small></li>`).join('')}</ul></details>
      <h3>${esc(actor.name)}에게 허용된 근거</h3>
      <div>${factList(draft.facts)}</div>
    </div>
    <div class="panel stack inset">
      <h2>원작 텍스트 가져오기</h2>
      <small>현재 작품과 판본이 일치하는 Project Gutenberg 원문을 선택해 주세요. 영어 장 제목이 포함된 UTF-8 텍스트 파일(6MB 이내)을 사용할 수 있습니다.</small>
      <label>판본 출처<input id="bookSource" value="${esc(source)}" readonly></label>
      <small>${esc(book.rights)}</small>
      <label>원문 파일<input type="file" id="txtFile" accept="text/plain,.txt"></label>
      <label class="check"><input type="checkbox" id="rights">판본과 이용 권한을 확인했습니다.</label>
      <button data-source="ingest">원문 등록</button>
    </div>
  </div><div class="stack"><div class="panel stack inset">
    <h2>근거 검색과 추출</h2>
    <small>${esc(chapter.title)}　/　${esc(actor.name)}의 시점입니다. 원문 파일을 등록하면 영어 단어로 검색하고 사건 후보를 추출할 수 있습니다.</small>
    <form class="row" id="searchForm"><input class="fill" aria-label="검색어" id="query" maxlength="120" placeholder="인물, 장면, 사건" value="${esc(query)}">
      <button>검색</button></form>
    <button class="primary" data-source="extract">로컬 AI로 사건 후보 추출</button>
    <p class="muted">${esc(sources.info)}</p>
    <details ${sources.hits.length?'open':''}><summary>검색 결과 ${sources.hits.length}개</summary>${factList(sources.hits)}</details>
    <details><summary>추가 승인 근거 ${sources.approved.length}개</summary>${factList(sources.approved)}</details>
  </div>
  <div class="panel stack inset"><h2>채택 전 검토　${sources.candidates.length}건</h2>
    <small>인용문과 사실을 대조해 주세요. 검토한 근거는 이 챕터와 화자의 집필에만 허용되며, 기존 원고는 다시 검토해야 합니다.</small>
    ${sources.candidates.map((c,i)=>`<div class="record">
      <small>${esc(c.source)}　${esc(c.kind)}</small>
      <blockquote>${esc(c.quote)}</blockquote>
      <label>사건 설명 (한 줄, 160자 이내)<textarea rows="3" maxlength="160" data-candidate="${i}">${esc(proposalEdits.get(c.id)?.text ?? c.text)}</textarea></label>
      <label>판단 사유<input data-rationale="${i}" maxlength="400" value="${esc(proposalEdits.get(c.id)?.reason)}"></label>
      <div class="row"><button data-source="adopt" data-candidate-index="${i}">현재 시점의 근거로 채택</button>
        <button data-source="reject" data-candidate-index="${i}">반려</button></div>
    </div>`).join('')}
  </div></div>`
  $('#searchForm').onsubmit = event => {
    event.preventDefault()
    sourceAction('search')
  }
}
$('#source').oninput = event => {
  const {candidate, rationale} = event.target.dataset
  const index = candidate ?? rationale
  if (index===undefined) return
  const current = sources.candidates[index]
  const text = $(`[data-candidate="${index}"]`).value
  const reason = $(`[data-rationale="${index}"]`).value
  if (text===current.text && !reason) proposalEdits.delete(current.id)
  else proposalEdits.set(current.id,{text,reason})
}

const sourceLabels = {sources:'원작 자료를 확인하고 있습니다.',ingest:'원문을 등록하고 있습니다.',
  search:'근거를 검색하고 있습니다.',extract:'로컬 모델이 사건 후보를 추출하고 있습니다.',
  adopt:'근거를 반영하고 있습니다.',reject:'사건 후보를 반려하고 있습니다.'}
function sourceAction(action,index) {
  if ((action==='adopt'||action==='ingest') && dirty) {
    notify('분기 편집에서 변경한 원고를 먼저 저장해 주세요.',true)
    return
  }
  run(sourceLabels[action], async requestId=>{
    const args = {requestId}
    if (action==='ingest') {
      const file = $('#txtFile').files[0]
      if (!file || file.size>6*1024*1024 || !file.size) throw Error('6MB 이내의 텍스트 파일을 선택해 주세요.')
      if (!$('#rights').checked) throw Error('판본과 이용 권한을 먼저 확인해 주세요.')
      try { args.text = new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer()) }
      catch { throw Error('파일을 UTF-8 텍스트로 읽지 못했습니다.') }
      args.source = book.source
      args.rights = true
    } else if (action==='search'||action==='extract') {
      args.query = query = $('#query').value.trim()
      if (!query) throw Error('검색어를 입력해 주세요.')
    } else if (action==='adopt' || action==='reject') {
      args.id = sources.candidates[index].id
      if (action==='adopt') args.text = $(`[data-candidate="${index}"]`).value.trim()
      args.reason = $(`[data-rationale="${index}"]`).value.trim()
      if (args.text==='' || !args.reason) throw Error('사건 설명과 판단 사유를 확인해 주세요.')
    }
    sources = await call(action,args)
    for (const key of proposalEdits.keys()) {
      if (!byId(sources.candidates,key)) proposalEdits.delete(key)
    }
    page = 'source'
    if (action==='adopt'||action==='ingest') accept(await call('open'))
    else render()
    notify(sources.info || '원작 자료를 불러왔습니다.')
  },action==='extract')
}
function download() {
  const payload = {...selectedScope(),rev:draft.rev,unsaved:dirty,graph}
  const url = URL.createObjectURL(new Blob([JSON.stringify(payload,null,2)],{type:'application/json;charset=utf-8'}))
  const link = document.createElement('a')
  link.href = url
  link.download = [book.id,chapter.id,actor.id,draft.rev].join('-')+'.json'
  link.click()
  setTimeout(()=>URL.revokeObjectURL(url),1000)
}
const names = {generate:'챕터 집필',regenerate:'선택한 대사 집필',branch:'분기 생성',review:'AI 경로 검토',inspect:'전체 경로 검토',
  approve:'승인',hold:'보류',restore:'원고 복원',save:'초안 저장'}
function submit(action,target) {
  if (action==='export') return download()
  const ai = ['generate','regenerate','branch','review'].includes(action)
  const args = {}
  if (action==='restore') {
    args.target = target
    args.reason = $('#restoreReason').value.trim()
    if (dirty && !confirm('저장하지 않은 원고를 이전 판으로 바꿀까요?')) return
  } else if (['approve','hold'].includes(action)) {
    args.reason = reason.trim()
    if (dirty) { notify('최신 원고를 먼저 저장해 주세요.',true); return }
    if (action==='approve') {
      if (!readAll) { notify('전체 경로를 검토하고 확인란을 선택해 주세요.',true); return }
      args.confirmed = readAll
      args.token = draft.token
      args.graph = graph
    }
  } else {
    args.graph = graph
    if (ai) args.instruction = instruction.trim()
    if (action==='regenerate'||action==='branch') args.node = nodeId
  }
  if (args.reason==='') { notify('결정 사유를 작성해 주세요.',true); return }
  if (action==='branch') {
    const edge = node().choices[0]
    const end = byId(graph.nodes,edge.to)
    if (!confirm(`“${edge.label}” 버튼을 두 갈래로 바꾸고 반응 두 개를 집필합니다. 다음 장면을 공통 사건으로 지정해도 될까요?\n\n${end.text}`)) return
  }
  if (['generate','regenerate'].includes(action)) {
    const scope = action==='generate'?'이 챕터의 원고를':'현재 대사를'
    if (!confirm(`${scope} 로컬 모델로 다시 작성합니다. 집필 결과는 새 초안으로 저장됩니다. 계속할까요?`)) return
  }
  run(names[action]+' 작업 중입니다.',async requestId=>{
    const result = await call(action,{...args,requestId})
    page = 'story'
    tool = (ai || action==='inspect') ? 'checks' : 'edit'
    accept(result,ai ? graph : null)
    if (action==='restore') center()
    const held = result.review?.status === 'hold'
    notify(held ? '검토가 보류되었습니다. 확인 사항과 사유를 살펴보세요.' : names[action]+' 결과를 저장했습니다.',held)
  },ai)
}
document.addEventListener('click',event=>{
  const button = event.target.closest('button')
  if (!button || busy) return
  const data = button.dataset
  if (button.id==='revert') {
    if (confirm('마지막 저장 이후 수정한 내용을 되돌릴까요?')) { accept(draft,priorGraph); center() }
  } else if (data.page) {
    if (data.page==='source') return sourceAction('sources')
    page = data.page
    render()
  } else if (data.tool) {
    tool = data.tool
    inspect()
  } else if (data.go) {
    if ($('#modal').open) $('#modal').close()
    selectNode(data.go)
  } else if (data.path!==undefined) viewPath(Number(data.path))
  else if (button.id==='readPath') viewPath(Math.max(0,route))
  else if (data.op) submit(data.op)
  else if (data.restore!==undefined) submit('restore',Number(data.restore))
  else if (data.source) sourceAction(data.source,Number(data.candidateIndex))
  else if (detail.contains(button)) restructure(button)
})

run('작품 목록을 불러오고 있습니다.',async()=>{
  const catalog = await send({op:'production',action:'catalog',requestId:id()})
  books = catalog.books
  if (!books.length) throw Error('등록된 작품이 없습니다.')
  const q = new URLSearchParams(location.search)
  await open(choose(q.get('work'),q.get('chapter'),q.get('actor')))
})
