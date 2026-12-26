// This panel deliberately keeps source flags and the other reviewer's marks out of the grading view.
import {esc} from './quality_ui.js'

const options = entries => entries.map(([v, text]) => `<option value="${esc(v)}">${esc(text)}</option>`).join('')
const choices = list => options(list.map(x => [x, x]))
const actor = `<label>담당자 가명 <input type="text" name="reviewer" autocomplete="off" minlength="2" maxlength="24" placeholder="예시 editor07" required></label>`
const note = (field, label, hint = '') => `<p><label style="display:block">${label}
  <textarea name="${field}" rows="2" required maxlength="600" placeholder="${hint}"></textarea></label></p>`
const values = form => Object.fromEntries(new FormData(form))
const phrase = r => `<small>${esc(r.code)}　 /　 ${esc(r.actor)}　 /　 ${r.pilot?'1차 조율':'후속'}</small>
  <h3>${esc(r.q)}</h3><blockquote class="q-quote" style="white-space:pre-wrap">${esc(r.raw)}</blockquote>`
const axes = ['의도','사실','말투','맥락']

function gradeSummary(r) {
  return `<div class="panel"><b>${esc(r.reviewer)}　${esc(r.decision)}</b>　${esc(r.at)} UTC
    <p>${axes.map((name,i) => name+' '+(r.scores[i] ?? '보류')).join('　')}
    <br>위험 ${esc(r.risk)}　 /　주오류 ${esc(r.error)}</p>
    <p>“${esc(r.quote)}”</p><p>${esc(r.reason)}</p></div>`
}

function sources(list) {
  const visible = list.map(r => {
    const item = r.item || {}
    const gen = [item.v, ACTORS[item.char], item.seed, item.ms].join('　/　')
    return `<details><summary>${esc(r.uid)}　${esc(r.code)}　${esc(r.status)}　${esc(item.q)}</summary>
      ${r.status === '형식 오류' ? '<p>구조가 잘못되어 원문과 함께 별도 보관합니다.</p>' :
        `<p>버전, 인물, 시드, 지연 시간(ms)　${esc(gen)}</p>
        <p style="white-space:pre-wrap">${esc(item.raw || '본문 없음')}</p>
        <p>기록 표식　${esc(item.flags.join(' / ') || '없음')}<br>질문 묶음　${esc(r.family?.slice(0,12))}</p>`}
      <pre>${esc(JSON.stringify(item, null, 2))}</pre></details>`
  })
  return visible.join('') || '<p>읽어 들인 기록이 없습니다.</p>'
}

const ACTORS = ['', '엘리자베스', '다아시', '제인', '빙리']

export async function mount(root, call) {
  let state = await call('overview', {})
  const request = (action, fields = {}) => call(action, {...fields, batch: state.batch, rubric: state.rubric})
  root.innerHTML = `<div class="line"><div class="row" data-nav></div>
    <button type="button" data-refresh>고정 자료 다시 읽기</button></div>
    <p class="warn" role="alert" data-error tabindex="-1"></p><div data-page></div>`
  const $ = q => root.querySelector(q)
  const content = $('[data-page]')
  const message = $('[data-error]')
  let working = false
  const action = fn => async event => {
    event?.preventDefault()
    if (working) return
    working = true
    root.setAttribute('aria-busy','true')
    message.textContent = ''
    try { await fn() }
    catch (e) { message.textContent = e.message; message.focus() }
    finally { working = false; root.removeAttribute('aria-busy') }
  }
  const show = (tab, body) => {
    root.querySelectorAll('[data-tab]').forEach(b => b.classList.toggle('on',b.dataset.tab === tab))
    content.innerHTML = body
  }

  function overview() {
    const {counts:c, versions, repeats, manifest, batch, batches, conflicts} = state
    const rate = c['독립 판정 쌍'] ? (100*c['일치']/c['독립 판정 쌍']).toFixed(1)+'%' : '산출 전'
    show('현황', `<div class="line"><h3>첫 무도회　/　이전 개발 자료</h3>
      <label>저장한 자료판 <select data-batches>${options(batches.map(x =>
        [x.batch,x.batch.slice(0,10)+'　'+x.created+' UTC']))}</select></label></div>
      <div class="q-pair">
        <article class="panel"><small>보관한 시도</small><div class="q-stat">${c['전체']}건</div>
          <p>빈 출력 ${c['빈 출력']||0}건　 /　형식 오류 ${c['형식 오류']||0}건</p></article>
        <article class="panel"><small>검토 대상 본문</small><div class="q-stat">${c['본문']||0}건</div>
          <p>경고 ${c['경고']||0}건　 /　무경고 ${c['무경고']||0}건</p></article>
      </div>
      ${manifest.files.some(f=>f.status!=='확인')?'<p class="warn">원본 파일을 모두 확인하지 못했습니다. 지금 보이는 건수는 일부 자료에 한합니다. 원본을 복원한 뒤 고정 자료를 다시 읽으세요.</p>':''}
      <p>질문 묶음 ${c['질문 묶음']}개, 공백과 유니코드를 정리한 응답 ${c['응답 종류']}종입니다.
      다른 질문에서 같은 답이 나와도 각각 보관합니다. 경고는 당시 규칙의 표식입니다.</p>
      <div class="q-scroll"><table aria-label="생성 버전별 본문과 경고">
      <thead><tr><th>기록 버전</th><th>본문</th><th>빈 출력</th><th>경고</th><th>무경고</th></tr></thead>
      <tbody>${Object.keys(versions).sort().map(v => {
        const counts=versions[v]
        return `<tr><th>${esc(v)}</th><td>${counts['본문']||0}</td><td>${counts['빈 출력']||0}</td><td>${counts['경고']||0}</td><td>${counts['무경고']||0}</td></tr>`
      }).join('')}</tbody></table></div>
      <div class="panel"><small>독립 검토　/　${esc(manifest.rubric)}</small>
      <p>조율 표본 ${c['조율 표본']}건　 /　검토 A ${c.A||0}건　 /　검토 B ${c.B||0}건</p>
      <p>독립 판정 쌍 ${c['독립 판정 쌍']}건　 /　완전 일치 ${c['일치']}건
      (${rate})　 /　조정 완료 ${c['조정 완료']}건</p>
      <p>판정 차이　${Object.entries(conflicts).map(([k,v])=>esc(k)+' '+v+'건').join('　') || '기록 없음'}</p>
      <p class="muted">완전 일치는 두 사람이 매긴 점수, 위험, 주오류와 판정이 전부 같은 비율입니다. 출처와 개선 접수는 독립 검토를 마친 뒤 확인하세요.</p></div>
      <details><summary>경고 유무와 최종 판정 비교</summary>
      ${Object.entries(state.final).map(([group,total])=>
        `<p>${esc(group)}　 /　수용 ${total['수용']||0}　 /　수정 ${total['수정']||0}　 /　차단 ${total['차단']||0}　 /　보류 ${total['보류']||0}</p>`).join('')}
      <p>최종 결정까지 기록한 건만 셉니다. 첫 표본은 기준 조율을 위해 선정했으므로 전체 오류율로 해석할 수 없습니다.</p></details>
      <details open><summary>자료 카드　 /　${esc(batch.slice(0,12))}</summary>
      <p>《오만과 편견》 3장　/　판본 ${esc(manifest.edition)}　/　원자료 ${esc(manifest.source_revision)}　/　개발 전용</p>
      <p>같은 질문의 화자와 시드, 버전 변형은 한 묶음입니다. 새 평가용 자료나 학습 세트로 내보내지 않습니다. 외부 이용 권리는 별도 확인이 필요합니다.</p>
      ${manifest.files.map(f=>`<details><summary>${esc(f.name)}　${esc(f.status)}　/　예상 ${f.expected}행</summary>
        <pre>${esc(JSON.stringify(f,null,2))}</pre></details>`).join('')}
      <p>중복 답변의 원기록　${repeats.map(g=>esc(g.join(', '))).join('　') || '없음'}</p></details>`)
    const select = $('[data-batches]')
    select.value=batch
    select.onchange = action(async () => { state=await call('overview',{batch:select.value}); overview() })
  }

  function startReview() {
    show('독립 검토', `<h3>내 검토 열기</h3>
      <p>같은 자료판에서는 각 차례에 처음 제출한 가명을 계속 씁니다. 영문으로 시작하는 2~24자의 영문, 숫자, 하이픈과 밑줄을 쓰세요.</p>
      <p class="muted">한 사람이라면 A만 기록하세요. 여기는 로컬 편집 도구입니다. 가명은 계정 인증 기능이 없으므로 원기록과 조정 화면은 검토자에게 보여 주지 마세요.</p>
      <form data-login><div class="row">${actor}
      <label>차례 <select name="side">${choices(['A','B'])}</select></label>
      <button class="primary">검토 시작</button></div></form>`)
    const login = $('[data-login]')
    login.onsubmit = action(async () => gradeView(await request('queue', values(login))))
  }

  function gradeView(queue, saved) {
    const {cases, reviewer, side, errors} = queue
    if (!cases.length) return show('독립 검토','<p>검토할 본문이 없습니다.</p>')
    const pending = cases.filter(c=>!c.mine)
    show('독립 검토', `<div class="line"><strong>${esc(reviewer)}　/　${esc(side)}　/　${esc(state.rubric)}</strong>
      <span>${cases.length-pending.length} / ${cases.length} 기록</span>
      <label>검토할 문장 <select data-pick>${options(cases.map(r=>[r.code,
        (r.pilot?'1차':'후속')+'　'+r.code+'　'+r.actor+(r.mine?'　기록':'')]))}</select></label>
      <button data-leave>가명 닫기</button></div>
      <p role="status">${saved ? esc(saved)+' 기록 완료. ' : ''}${pending.length?'':'이 차례의 검토를 마쳤습니다.'}</p>
      <details><summary>원작 3장과 이번 대사의 편집 기준</summary>
        빙리가 권유했고 다아시가 춤을 거절하며 외모를 평가했습니다. 엘리자베스는 그 말을 들었습니다.
        인물의 동기를 확정하거나 미래를 미리 알려 주지 않습니다. 단일 문답에서 장기 기억은 평가하지 않습니다.
        다아시의 절제된 높임말, 엘리자베스의 재치, 제인의 조심스러움과 빙리의 친근함을 살핍니다. 인용과 의도적 망설임은 예외가 될 수 있습니다.</details>
      <div data-record></div>`)
    const pick = $('[data-pick]')
    pick.value = (pending[0] || cases[0]).code
    $('[data-leave]').onclick = action(startReview)
    function render() {
      const r = cases.find(c=>c.code===pick.value)
      $('[data-record]').innerHTML = phrase(r) + (r.mine ? gradeSummary({...r.mine,reviewer,at:r.created}) :
        `<form data-grade><div class="choices">${axes.map((axis,i) =>
          `<label>${axis} <select name="score${i}"><option value="">미판정</option>
          ${options(queue.axes[axis].map((t,n)=>[n,n+'　'+t]))}</select></label>`).join('')}</div>
        <p class="row"><label>위험 <select name="risk" required><option value="">선택</option>${choices(['없음','불명','있음'])}</select></label>
        <label>주오류 <select name="error" required><option value="">선택</option>${options(Object.entries(errors).map(([id,name])=>[id,id+'　'+name]))}</select></label></p>
        <p class="muted">모두 2점이고 위험과 오류가 없으면 수용합니다. E07과 E08은 위험 있음을 선택합니다. 위험이 있으면 차단합니다.
        위험 불명 또는 E09는 보류하며 이때만 미판정을 허용합니다. 그 밖의 결함은 수정입니다.</p>
        ${note('quote','원문 인용','응답에서 판단에 사용한 구절을 복사하세요.')}
        ${note('reason','판단 이유','근거가 부족하면 무엇이 더 필요한지 적어 주세요.')}
        <p><label><input type="checkbox" required> 내 판단을 확인했습니다. 제출한 원판정은 변경할 수 없습니다.</label></p>
        <button class="primary">원판정 제출</button></form>`)
      if (r.mine) return
      const form = $('[data-grade]')
      form.onsubmit = action(async () => {
        const fields = values(form)
        const scores = axes.map((_,i)=>fields['score'+i]===''?null:Number(fields['score'+i]))
        gradeView(await request('grade',{...fields,scores,reviewer,side,code:r.code}),r.code)
      })
    }
    pick.onchange=render
    render()
  }

  async function compare() {
    const {items,errors}=await request('pairs')
    show('조정', `<h3>두 사람이 검토를 마친 문장 ${items.length}건</h3>
      <p>두 원판정을 나란히 읽은 뒤 별도 조정자가 결정합니다. 기존 차단이나 보류는 새 근거를 마련한 뒤 다음 판에서 재검토합니다.</p>
      ${items.map(p=>`<details><summary>${esc(p.code)}　${esc(p.uid)}　${esc(p.differences.join(' / ')||'판정 일치')}　${p.result?'결정 완료':'결정 필요'}</summary>
        ${phrase(p)}<div class="q-pair">${gradeSummary(p.a)}${gradeSummary(p.b)}</div>
        ${p.result?
          `<p>조정자 ${esc(p.owner)}　${esc(p.resolved)} UTC　 /　${esc(p.result.decision)}　${esc(p.result.ticket)}</p>
            <p>${esc(p.result.cause)}　${esc(p.result.reason)}</p>`:
          `<form data-pair="${esc(p.code)}"><div class="row">${actor}
            <label>원인 <select name="cause" required><option value="">선택</option>${choices([...(p.differences.length?[]:['판정 일치']),'근거 부족','기준 모호','복수 해석','기입 오류','기타'])}</select></label>
            <label>최종 판정 <select name="decision" required><option value="">선택</option>${choices(['수용','수정','보류','차단'])}</select></label></div>
            ${note('reason','결정 근거와 필요하면 개정할 기준')}
            <fieldset disabled hidden><legend>개선 접수</legend>
            <label>오류 <select name="error" required><option value="">선택</option>
              ${options(Object.entries(errors).filter(([id])=>id!=='없음').map(([id,t])=>[id,id+'　'+t]))}</select></label>
            ${note('impact','예상 영향')}${note('proposal','개선안')}${note('done','종료 조건')}</fieldset>
            <p><button class="primary">최종 결정 기록</button></p></form>`}
        </details>`).join('')}`)
    content.querySelectorAll('form[data-pair]').forEach(f => {
      const decision=f.elements.decision
      const box=f.querySelector('fieldset')
      decision.onchange=()=>{box.disabled=box.hidden=!decision.value||decision.value==='수용'}
      f.onsubmit=action(async()=>{
        await request('resolve',{...values(f), code:f.dataset.pair})
        await compare()
      })
    })
  }

  function board(response) {
    show('개선 접수', `<h3>개선안과 후속 조치 ${response.items.length}건</h3>
      <p>첫 제안은 과거 기록에 대한 관찰입니다. 영향은 가설입니다. 조정에서 차단, 수정, 보류한 건은 검토 ID와 함께 추가됩니다.</p>
      ${response.items.map(t=>`<details><summary>${esc(t.ticket)}　${esc(t.stage)}　 /　${esc(t.observation)}</summary>
        <p>${esc(t.refs)}　 /　${esc(t.error)}　 /　${esc(t.priority)}</p>
        <p>예상 영향　${esc(t.impact)}</p><p>개선안　${esc(t.proposal)}</p>
        <p><strong>종료 조건</strong>　${esc(t.done)}</p>
        ${t.history.map(s=>`<div class="panel">${esc(s.stage)}　 /　${esc(s.owner)}　 /　${esc(s.created)} UTC<p>${esc(s.note)}</p></div>`).join('')}
        <form data-ticket="${esc(t.ticket)}" data-seq="${t.history.length}">
          <div class="row">${actor}<label>다음 단계 <select name="stage">${choices(t.next)}</select></label></div>
          ${note('note','처리 근거','종료할 때는 조건을 충족한 근거와 원고 버전을 남기세요.')}
          <button>처리 이력 추가</button>
        </form></details>`).join('')}`)
    content.querySelectorAll('form[data-ticket]').forEach(f=>{
      f.onsubmit=action(async()=>board(await request('step',
        {...values(f), ticket:f.dataset.ticket, seq:Number(f.dataset.seq)})))
    })
  }

  async function original() {
    const {items} = await request('source')
    show('원기록', `<h3>출처 확인</h3><p>Q0는 qwen.json, V3와 V4는 같은 버전의 파일입니다. 번호는 1부터 시작합니다. 경고는 당시 기록된 표식입니다.</p>
      <div class="row"><label>필터 <select data-filter>${choices(['전체','조율 표본','빈 출력','형식 오류','경고','무경고'])}</select></label>
      <label>검색 <input type="text" placeholder="ID, 질문, 본문" data-search></label></div><div data-items></div>`)
    const filter=$('[data-filter]'), search=$('[data-search]')
    function render() {
      const result=items.filter(r=>{
        const kind=filter.value
        const valid=kind==='전체'||kind===r.status||(kind==='조율 표본'&&r.pilot)||
          (r.status==='본문'&&(r.item.flags.length?'경고':'무경고')===kind)
        return valid&&[r.uid,r.code,r.item?.q,r.item?.raw].join(' ').toLowerCase().includes(search.value.trim().toLowerCase())
      })
      $('[data-items]').innerHTML=`<p class="muted">${result.length}건</p>`+sources(result)
    }
    filter.onchange=search.oninput=render
    render()
  }

  const views={
    '현황': async()=>{state=await request('overview');overview()},
    '독립 검토': startReview,
    '조정': compare,
    '개선 접수': async()=>board(await request('issues')),
    '원기록': original,
  }
  for(const [name,run] of Object.entries(views)) {
    const b=document.createElement('button')
    b.type='button'; b.dataset.tab=name; b.textContent=name; b.onclick=action(run)
    $('[data-nav]').append(b)
  }
  $('[data-refresh]').onclick=action(async()=>{state=await call('ingest',{});overview()})
  overview()
}
