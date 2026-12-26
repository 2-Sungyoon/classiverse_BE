import {esc} from './quality_ui.js'

const panels={
  records:()=>import('./reviews_view.js'),
  scenes:async()=>({mount:scenes}),
  korean:()=>import('./korean_view.js'),
  calendar:()=>import('./calendar_view.js'),
  operations:async()=>({mount:operations})
}

async function request(module,action,payload={}){
  const response=await fetch('/api',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({op:'quality',module,action,payload})})
  const data=await response.json()
  if(!response.ok)throw Error(data.error||'자료를 가져오지 못했습니다.')
  return data
}

async function openPanel(){
  const name=Object.hasOwn(panels,location.hash.slice(1))?location.hash.slice(1):'records'
  const root=document.createElement('section')
  root.textContent='기록을 여는 중…'
  document.querySelector('#workspace').replaceChildren(root)
  for(const a of document.querySelectorAll('nav a')){
    if(a.hash==='#'+name)a.setAttribute('aria-current','page')
    else a.removeAttribute('aria-current')
  }
  try{
    const {mount}=await panels[name]()
    await mount(root,(action,data)=>request(name,action,data))
  }catch(e){
    root.innerHTML=`<p class="blocked" role="alert">${esc(e.message)}</p><button>다시 열기</button>`
    root.querySelector('button').onclick=openPanel
  }
}
window.addEventListener('hashchange',openPanel)
openPanel()

async function scenes(root,call){
  const book=await call('list'), rows=book.rows
  const options=(arr)=>arr.map(v=>`<option>${esc(v)}</option>`).join('')
  const field=(name,values)=>`<label>${name}<select>${options(values)}</select></label>`
  root.innerHTML=`<div class="line"><h2>${esc(book.title)}의 장면 근거</h2><a target="_blank" rel="noopener" href="${esc(book.source)}">영문 원문 ↗</a></div>
    <p class="muted">${esc(book.scope)}　/　${esc(book.edition)}　/　자료판 ${esc(book.version)}</p>
    <div class="row">${field('모드',['원작','가상'])}${field('화자',[...new Set(rows.map(r=>r.actor))])}
    ${field('사건',[...new Set(rows.map(r=>r.episode))])}<span class="q-badge"></span></div>
    <div id="sceneLines"></div><p class="muted">원고 기준 버전　${esc(book.pack)}</p>`
  const [mode,actor,ep]=root.querySelectorAll('select')
  const list=dict=>Object.entries(dict).map(([k,v])=>`<li><b>${esc(k)}</b>　${esc(v)}</li>`).join('')
  const goal=r=>`<p>${esc(r.focus)}</p><b>필수 의미</b><ul class="q-steps">${list(r.required)}</ul>
     <b>허용 해석과 설정</b><ul class="q-steps">${list(r.readings)}</ul>`
  function show(){
    const kind=mode.selectedIndex?'if':'canon'
    const filtered=rows.filter(r=>r.mode===kind&&r.actor===actor.value&&r.episode===Number(ep.value))
    const r=filtered[0]
    root.querySelector('.q-badge').textContent=`현재 ${filtered.length}개 / 모드 전체 ${rows.filter(v=>v.mode===kind).length}개`
    root.querySelector('#sceneLines').innerHTML=`<div class="panel"><h3>${esc(r.actor)}의 지식 범위</h3>
      ${Array.from(new Map(filtered.flatMap(s=>s.events.map(e=>[e.id,e]))).values()).map(e=>`<p><small>${esc(e.id)}　/　${esc(e.chapter)}장</small>　${esc(e.actor)} → ${esc(e.target)}　${esc(e.action)}　<span class="q-badge">${esc(e.knowledge)}</span></p>`).join('')}
      <p class="warn">${esc(r.limit)}</p></div><div class="q-pair">${filtered.map(s=>`<article class="panel">
      <small>${esc(s.scene)}</small><h3>${esc(s.question)}</h3>
      ${s.mode==='canon'? `<div class="q-badge">인용 가능　${esc(Object.keys(s.facts).join(' / '))}　·　${esc(s.chapters)}장</div>`:''}${goal(s)}
      ${s.reserve?`<details><summary>다른 편집 목적 보기</summary>${goal(s.reserve)}</details>`:''}</article>`).join('')}</div>`
  }
  for(const select of [mode,actor,ep])select.onchange=show
  show()
}

async function operations(root,call){
  const labels={pick:'선택',edit:'편집',chat:'대화',draft:'집필'}
  const table=(headers,rows)=>`<div class="q-scroll"><table><thead><tr>${headers.map(h=>`<th>${h}</th>`).join('')}</tr></thead>
    <tbody>${rows.map(row=>`<tr>${row.map(c=>`<td>${esc(c??'—')}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`
  const render=({totals,recent,tasks,notes})=>{
    root.innerHTML=`<div class="line"><h2>처리 경로와 사용자 관찰</h2><button id="reload">새로고침</button></div>
    <p class="muted">최근 30일, 최대 5천 요청 중 기존 결과 재전송을 뺀 서버 처리 시간입니다. 대기와 실행은 작업 스레드 기준이며 단위는 ms입니다. 원문, 사용자 ID, 프롬프트는 여기 저장하지 않습니다.</p>
    ${totals.length?table(['경로','원고 자료판','기록 수','중앙값','95백분위수'],totals.map(t=>[labels[t.action],t.pack,t.count,t.median,t.p95])):'<p>아직 쌓인 요청 기록이 없습니다.</p>'}
    <details><summary>최근 요청 ${recent.length}건 보기</summary>${table(['시각 UTC','경로','단계','응답 구분','대기','실행','호출','전체'],recent.map(r=>[r.created,labels[r.action],r.phase,r.outcome,r.queue,r.generation,r.calls,r.elapsed]))}</details>
    <div class="q-pair"><article class="panel">
    <small>관찰 기록　/　${notes.length}건</small><h3>과제를 수행한 사람이 무엇을 했나요?</h3>
    <p class="muted">과제 문장만 읽어 주세요. 실제 사용자에게 기록 목적과 보존 기간을 알려 동의를 받은 뒤 개인을 알아볼 수 있는 내용은 제외합니다.</p>
    <form><label>과제<select name="task">${tasks.map(([id,name])=>`<option value="${id}">${id}　${esc(name)}</option>`).join('')}</select></label>
    <p class="q-quote" id="script"></p><details><summary>진행자용 관찰 기준</summary><p id="cue"></p></details>
    <div class="row"><label>도움<select required name="help"><option value="">선택</option><option>없음</option><option>힌트</option><option>개입</option></select></label>
    <label>결과<select required name="outcome"><option value="">선택</option><option>완수</option><option>오완료</option><option>중단</option></select></label>
    <label>다시 말한 횟수<input type="number" min="0" max="100" name="repeats" required></label></div>
    <label>관찰한 행동<textarea required maxlength="400" name="observed"></textarea></label>
    <label>해석과 다음 조치<textarea required maxlength="400" name="hypothesis"></textarea></label>
    <label>동의한 보존 일수<input name="days" type="number" min="1" max="30" required></label>
    <label><input type="checkbox" name="consent" required> 기록과 보존 기간에 동의받았습니다.</label>
    <button class="primary">관찰 기록</button><output role="alert"></output></form></article>
    <article class="panel"><small>현장 노트　/　UTC</small><h3>도움 없이 완수한 관찰 건수</h3>
    <div class="q-stat">${notes.length?`${notes.filter(n=>n.help==='없음'&&n.outcome==='완수').length} / ${notes.length}`:'—'}</div>
    <p class="muted">한 행은 과제 한 번입니다. 만료된 행은 운영 기록을 다음에 열 때 정리합니다.</p>
    ${notes.map(n=>`<div class="round"><b>${esc(n.task)}　${esc(n.code)}　${esc(n.outcome)}</b><br>${esc(n.created)}
    <p>도움 ${esc(n.help)}　/　재진술 ${n.repeats}회</p><p>${esc(n.observed)}</p><p class="q-badge">해석　${esc(n.hypothesis)}</p>
    <div class="line"><span>만료 ${esc(n.expires)}</span><button data-remove="${esc(n.id)}">기록 삭제</button></div></div>`).join('')}</article></div>`
    const f=root.querySelector('form')
    const run=async(action,payload)=>{
      const submit=f.querySelector('button')
      if(submit.disabled)return
      submit.disabled=true
      try{render(await call(action,payload))}catch(e){f.querySelector('output').textContent=e.message}
      finally{submit.disabled=false}
    }
    const cue=()=>{
      const item=tasks[f.elements.task.selectedIndex]
      root.querySelector('#script').textContent=item[2]
      root.querySelector('#cue').textContent=item.slice(3).join(' / ')
    }
    f.elements.task.onchange=cue
    cue()
    f.onsubmit=e=>{
      e.preventDefault()
      const data=Object.fromEntries(new FormData(f))
      run('observe',{...data,repeats:Number(data.repeats),days:Number(data.days),consent:f.elements.consent.checked})
    }
    root.querySelector('#reload').onclick=()=>run('list')
    for(const b of root.querySelectorAll('[data-remove]'))b.onclick=()=>{
      if(confirm('이 관찰 기록을 삭제할까요? 삭제 후 복원할 수 없습니다.'))run('delete',{id:b.dataset.remove,confirm:true})
    }
  }
  render(await call('list'))
}

