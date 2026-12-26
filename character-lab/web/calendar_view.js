// A case supplies starting conditions. Only an explicit user action invokes a tool.
import {esc, download} from './quality_ui.js'

const shelf = 'classiverse.calendar.runs.v1'
const when = m => [Math.floor(m / 60), m % 60].map(n => String(n).padStart(2, '0')).join(':')

function snapshot(state) {
  if (!state) return '<p class="warn">상태를 조회할 수 없습니다.</p>'
  const events = state.events.map(e =>
    `<div><b>${esc(e.eid)}</b>　${esc(e.title)}　${when(e.minutes)}　<small>v${e.rev}</small></div>`)
  return `${events.join('') || '일정 없음'}<div class="muted">초안 ${state.drafts}건</div>`
}

function detail(item, utterance) {
  return `<div class="panel"><small>요청 #${item.seq}　/　${esc(item.operation)}</small>
    ${utterance ? `<p class="muted">“${esc(utterance)}”</p>` : ''}
    <p>${esc(item.reply)}</p><div class="muted">${esc(item.origin)}　/　${item.created} UTC　/　${esc(item.receipt)}</div>
    <p>${item.steps.map(esc).join(' → ')}</p>
    <p>일정 또는 초안 저장 ${item.writes}회　/　외부 발송 ${item.sent}회</p>
    <div class="review-box"><small>처리 전</small>${snapshot(item.before)}
    <hr><small>처리 후</small>${snapshot(item.after)}</div></div>
    <details><summary>검토 이력 ${item.decisions.length}건</summary>
    ${item.decisions.map(d => `<p><b>${esc(d.verdict)}</b>　${esc(d.reason)}<br>
      <span class="muted">${esc(d.operator)}　/　${d.created} UTC　/　판 ${d.revision}</span></p>`).join('')}</details>
    <form data-review>
      <label>검토자 가명 코드
        <input name="operator" required maxlength="24" placeholder="editor07">
      </label>
      <label>관측에 대한 판정
        <select name="verdict" required><option value="">선택</option>
          <option>성공</option><option>실패</option><option>불명</option><option>차단</option>
        </select>
      </label>
      <textarea name="reason" rows="2" maxlength="300" required aria-label="판정 근거"
        placeholder="기대 상태와 실제 차이, 완료 안내의 근거를 적어 주세요."></textarea>
      <div class="row"><button>판정 이력에 추가</button><button type="button" data-save>이 요청 JSONL</button></div>
    </form>`
}

function spec(info) {
  return `<p>${esc(info.setup)}</p><div class="bubble">${esc(info.prompt)}</div>
    <div class="trace">${[['허용', info.allowed], ['기대 상태', info.expected],
      ['안내 요건', info.reply], ['금지', info.forbidden]]
      .map(([key, text]) => `<div><b>${key}</b><span>${esc(text)}</span></div>`).join('')}</div>`
}

export async function mount(root, call) {
  let runs = []
  try { runs = JSON.parse(localStorage.getItem(shelf) || '[]') } catch { /* tab-only memory */ }
  if (!Array.isArray(runs)) runs = []
  runs = runs.filter(r => typeof r?.scope === 'string' && /^[0-9a-f]{32}$/.test(r.scope))
  const utterances = new Map()
  const find = selector => root.querySelector(selector)
  let data = await call('state'), scenario = 'T01', busy = false, last = null
  let selected = null, entry = ''

  function remember(items) {
    runs = items
    try { localStorage.setItem(shelf, JSON.stringify(runs)) } catch { /* no storage permission */ }
  }

  async function run(action, payload = {}) {
    if (busy) return
    busy = true
    const controls = [...root.querySelectorAll('button,input,textarea,select')].filter(el => !el.disabled)
    controls.forEach(el => { el.disabled = true })
    try {
      const result = await call(action, payload)
      if (action === 'start') {
        remember([{scope: result.scope, scenario: result.scenario, day: result.day}, ...runs])
      }
      if (action === 'discard') remember(runs.filter(r => r.scope !== data.scope))
      if (result.scope !== data.scope) {
        last = null
        utterances.clear()
      }
      if (action === 'turn' && !result.pick?.replayed) utterances.set(payload.receipt, payload.text)
      data = result
      selected = result.pick?.seq ?? result.history?.[0]?.seq
      entry = ''
      scenario = result.scenario || scenario
      render()
    } catch (error) {
      find('[role="alert"]').textContent = error.message || '입력을 유지했습니다. 실습을 다시 불러와 주세요.'
      if (last && find('[data-repeat]')) find('[data-repeat]').hidden = false
    } finally {
      controls.forEach(el => { el.disabled = false })
      busy = false
    }
  }

  function render() {
    const info = data.spec || data.cases[scenario], open = data.scope
    const row = data.history?.find(item => item.seq === selected)
    const question = row?.origin === '명세 예시' ? info.prompt : utterances.get(row?.receipt)
    root.innerHTML = `<div class="line">
      <div><small>WORKSPACE　/　업무 도구</small><h2>가상 일정과 응답 검토</h2></div>
      <div class="row"><select data-case aria-label="실습 명세">
        ${Object.entries(data.cases).map(([id, x]) =>
          `<option ${scenario === id ? 'selected' : ''} value="${esc(id)}">${esc(id)}　${esc(x.title)}</option>`).join('')}
        </select>
        <button class="primary" data-start>새 실습 열기</button>
      </div></div>
      <p class="muted">실제 캘린더와 연결하지 않습니다. 실명과 연락처 없이 가상 정보만 사용하세요.
      한 실습의 하루는 시작한 서울 날짜로 고정됩니다. 닫기 전에 불필요한 기록을 삭제해 주세요.</p>
      ${runs.length ? `<label>이 브라우저에서 연 실습　<select data-load aria-label="실습 다시 열기">
        <option value="">선택</option>
        ${runs.map((r, i) => `<option value="${i}">${esc(r.day)}　${esc(r.scenario)}　#${esc(r.scope.slice(-6))}</option>`).join('')}
        </select></label>` : ''}
      <p role="alert" class="blocked"></p>
      <div class="q-pair">
        <article><small>${esc(scenario)}　/　준비 조건과 기대 결과</small>
        ${spec(info)}
        <details><summary>지원하는 요청과 제한</summary>
          <p>오늘 회의 몇 개야?<br>오늘 오후 3시에 기획 회의 넣어 줘.<br>
          기획 회의를 16:30으로 바꿔 줘.<br>응 / 취소<br>메일 초안만 작성해 줘.<br>
          별칭은 별빛<br>내가 회의 이름 뭐라고 했지?</p>
          <p>한 번에 오늘 회의 한 건을 다룹니다. 초안은 정해진 문안입니다.
          실습에 따라 일부 요청은 제한됩니다. 원래 입력 문장은 별도 저장하지 않습니다.</p>
        </details>
        ${open ? `<div class="review-box"><div class="line"><small>${esc(data.day)} KST　/　#${esc(data.scope.slice(-6))}</small>
          <button data-load-current>다시 읽기</button></div><p>현재 상태　/　${scenario === 'T08' ? '읽기 전용' : '가상 계정'}</p>
          ${snapshot(data.state)}
          ${data.pending ? '<strong>변경 확인 대기 중</strong>' : ''}
          ${data.lost ? '<p class="muted">응답 유실을 가정합니다. 예시를 그대로 보내면 이전 요청 ID로 조회합니다.</p>' : ''}
          ${scenario === 'T07' && !data.state ? '<p class="muted">변경 직후 연결이 끊긴 상황입니다.</p>' : ''}
          </div>
          <form data-command><label for="cal-input">요청</label>
          <textarea id="cal-input" rows="2" maxlength="120" required>${esc(entry)}</textarea>
          <div class="row"><button type="button" data-example>예시 채우기</button>
            <button class="primary">보내기</button>
            <button type="button" data-repeat ${last ? '' : 'hidden'}>동일 ID 재전송</button>
          </div></form>
          ${!data.state ? '<p><button data-recheck>연결 복구 후 재조회</button></p>' : ''}
          ${data.pick?.replayed ? '<p class="warn">이전에 처리한 요청입니다. 원래 결과를 표시합니다.</p>' : ''}
          <hr><button data-discard>이 실습 기록 삭제</button>` : '<p class="muted">새 실습을 열어 직접 요청을 보내세요.</p>'}
        </article>
        <article><small>관측 기록　/　최근 25건</small>
          ${row ? `<p><select data-record aria-label="관측 요청 선택">
            ${data.history.map(h => `<option value="${h.seq}" ${selected === h.seq ? 'selected' : ''}>#${h.seq}　${esc(h.operation)}　/　${h.decisions.length ? '판정 기록 있음' : '미검토'}</option>`).join('')}
            </select></p>${detail(row, question)}` : '<p class="muted">요청을 보내면 저장 전후와 실제 응답을 대조할 수 있습니다.</p>'}
        </article>
      </div>`
    find('[data-case]').onchange = e => {
      scenario = e.target.value
      data = {cases: data.cases}
      last = null
      entry = ''
      render()
    }
    find('[data-start]').onclick = () => run('start', {scenario})
    if (runs.length) find('[data-load]').onchange = e => {
      const item = runs[e.target.value]
      if (item) run('state', {scope: item.scope})
    }
    if (!open) return
    find('[data-load-current]').onclick = () => run('state', {scope: open})
    find('[data-example]').onclick = () => {
      find('#cal-input').value = info.prompt
      find('#cal-input').focus()
    }
    find('[data-command]').onsubmit = e => {
      e.preventDefault()
      const text = find('#cal-input').value.trim()
      if (!text || busy) return
      const receipt = data.lost && text === info.prompt ? data.lost : crypto.randomUUID()
      last = {scope: open, text, version: data.version, receipt}
      run('turn', last)
    }
    find('[data-repeat]').onclick = () => run('turn', last)
    if (!data.state) find('[data-recheck]').onclick = () =>
      run('recheck', {scope: open, version: data.version, receipt: crypto.randomUUID()})
    find('[data-discard]').onclick = () => {
      if (window.confirm('이 실습의 가상 일정과 관측 기록, 판정을 모두 삭제할까요?')) {
        run('discard', {scope: open, version: data.version, judgments: data.judgments, confirm: true})
      }
    }
    if (!row) return
    find('[data-record]').onchange = e => {
      selected = Number(e.target.value)
      entry = find('#cal-input').value
      render()
    }
    find('[data-save]').onclick = () => {
      if (!window.confirm('가상 일정의 제목, 도구 응답과 검토 사유가 포함됩니다. 개인정보를 제외했는지 확인했나요?')) return
      const record = {format: 'calendar-1', scenario, day: data.day, timezone: 'Asia/Seoul', spec: info, observation: row}
      download(`calendar-${scenario}-${row.seq}.jsonl`, JSON.stringify(record) + '\n')
    }
    find('[data-review]').onsubmit = e => {
      e.preventDefault()
      const form = new FormData(e.currentTarget)
      run('judge', {scope: open, seq: row.seq, revision: row.decisions.length,
        operator: form.get('operator'), verdict: form.get('verdict'), reason: form.get('reason')})
    }
  }
  render()
}

