import {esc, download} from './quality_ui.js'

export async function mount(root,call){
  const fields = {speaker:'답하는 인물',focus:'한국어 현상',context:'직전 발화와 상황',question:'사용자 발화',
                  meaning:'꼭 담을 의미',response:'허용하는 대사',avoid:'피해야 할 답',source:'출처와 창작 범위'}
  let selected, cache
  const el=id=>root.querySelector('#'+id)
  const copy=(d,prefix)=>Object.fromEntries(Object.entries(fields).map(([name])=>[name,d.get(prefix+name)]))
  const form=(prefix,d={})=>Object.entries(fields).map(([k,v],i)=>`<label>${v}
    ${i<2?`<input required maxlength="${i?48:32}" name="${prefix+k}" value="${esc(d[k])}">`:
    `<textarea required rows="2" maxlength="${i===2?300:i===7?200:240}" name="${prefix+k}">${esc(d[k])}</textarea>`}
    </label>`).join('')
  const handle='<label>가명 코드<input required name="operator" pattern="[a-zA-Z][a-zA-Z0-9_\\-]{1,23}" maxlength="24" placeholder="예시 editor07"></label>'
  const note='<label>판단 근거 또는 변경 이유<textarea name="note" maxlength="300" required></textarea></label>'
  const bind=(id,fn)=>el(id).onsubmit=async ev=>{
    ev.preventDefault()
    const f=ev.currentTarget, data=new FormData(f), b=f.querySelector('button[type=submit]')
    b.disabled=true
    try{await fn(data)}catch(e){f.querySelector('output').textContent=e.message}finally{b.disabled=false}
  }
  async function reload(key){
    cache=await call('list')
    selected=cache.cases.find(x=>x.uid===key)||cache.cases[0]
    draw()
  }
  function draw(){
    const d=selected.doc, old=selected, partner=cache.cases.find(o=>o.uid===d.partner)
    const summary=doc=>`<div class="muted">${esc(doc.context)}</div><h3>${esc(doc.question)}</h3>
      <p class="q-quote">${esc(doc.response)}</p><strong>필수 의미</strong><p>${esc(doc.meaning)}</p>
      <div class="muted">피할 답　${esc(doc.avoid)}<br>근거　${esc(doc.source)}</div>`
    root.innerHTML=`<div class="line"><h2>한국어 대조쌍</h2><div class="row"><button id="newPair">새 묶음 작성</button>
      <button id="download">승인된 후보 JSONL</button></div></div>
      <p class="muted">같은 표현의 뜻을 바꾸는 단서를 찾습니다. 공개한 초안은 계속 개발용으로 남습니다. 학습 후보는 두 문장 모두 채택돼야 내보낼 수 있습니다.</p>
      <div class="row"><select id="koPick" aria-label="문장">${cache.cases.map(x=>`<option value="${esc(x.uid)}" ${old.uid===x.uid?'selected':''}>${esc(x.uid)}　${esc(x.doc.focus)}　/　${esc(x.verdict||'미검토')}</option>`).join('')}</select>
      <span class="q-badge">${esc(old.purpose)}　${esc(old.family)}　/　${old.rev}판</span>
      <span>${esc(cache.rubric)}</span></div><output id="exportNote" role="status"></output>
      <div class="q-pair">
        <article class="panel"><small>선택한 문장　/　${esc(d.speaker)}</small>${summary(d)}</article>
        <article class="panel"><small>대조할 문장　/　${esc(partner.doc.speaker)}</small>${summary(partner.doc)}
        <button id="swap">${esc(partner.uid)} 검토하기</button></article>
      </div>
      ${old.flags.map(x=>`<p class="warn">${esc(x)}</p>`).join('')}
      <div class="panel"><h3>편집 결정　/　${esc(old.verdict||'미검토')}</h3>
      <p class="muted">작성자 ${esc(old.writer)}　/　${esc(old.note)}　/　${esc(old.created)} UTC</p>
      ${old.verdict?`<p>${esc(old.inspector)}　${esc(old.reason)}</p>`:
        `<form id="koJudge"><div class="row">${handle}<label>판정<select name="verdict">
        <option>보류</option><option>수정 요청</option><option>채택</option><option>제외</option></select></label></div>
        ${note}<label><input name="verified" type="checkbox"> 출처와 사용 권한, 개인정보, 다른 용도의 자료와 의미가 겹치는지 확인했습니다.</label>
        <button class="primary" type="submit">판정 기록</button><output role="status"></output></form>`}
      <details class="round"><summary>새 판으로 수정</summary><p>한쪽을 수정하면 두 문장의 판이 함께 올라가고 채택 여부를 다시 검토합니다.</p>
        <form id="koEdit">${form('',d)}${handle}${note}<button type="submit">수정본 등록</button><output role="status"></output></form></details>
      ${old.previous.map(x=>`<details><summary>${x.rev}판　${esc(x.verdict||'미검토')}　${esc(x.writer)}</summary>
        ${summary(x.doc)}<p>${esc(x.note)}　${esc(x.inspector)}　${esc(x.reason)}</p></details>`).join('')}</div>`
    el('koPick').onchange=e=>{selected=cache.cases.find(x=>x.uid===e.target.value);draw()}
    el('swap').onclick=()=>{selected=partner;draw()}
    el('newPair').onclick=newPair
    el('download').onclick=async()=>{
      try{
        const out=await call('export')
        download(`ko-${out.batch.slice(0,12)}.jsonl`,out.rows.map(x=>JSON.stringify(x)).join('\n')+'\n')
        el('exportNote').textContent=`후보 ${out.rows.length}건을 내려받았습니다. 묶음 ${out.batch.slice(0,12)}. 학습은 실행되지 않습니다.`
      }catch(e){el('exportNote').textContent=e.message}
    }
    const change=(action,payload)=>call(action,{id:old.uid,rev:old.rev,partnerRev:partner.rev,...payload}).then(x=>reload(x.id))
    if(!old.verdict)bind('koJudge',f=>change('decide',{...Object.fromEntries(f),verified:f.has('verified')}))
    bind('koEdit',f=>change('revise',{doc:copy(f,''),operator:f.get('operator'),note:f.get('note')}))
  }
  function newPair(){
    root.innerHTML=`<div class="line"><h2>두 조건을 한 묶음으로 등록</h2><button id="cancelPair">목록으로</button></div>
    <p>발화 또는 앞말이 달라질 때 답이 어떻게 달라지는지 적습니다. 실제 개인정보를 넣지 마세요. 용도는 등록 뒤 고정됩니다.</p>
    <form id="koNew"><div class="row">${handle}<label>묶음 ID<input required name="group" maxlength="48" placeholder="예시 park-negation"></label>
    <label>용도<select name="purpose"><option>개발</option><option>학습 후보</option><option>평가 보류</option></select></label></div>
    <p class="muted">같은 사건의 변형은 같은 용도로 두세요. 평가 보류는 내보내기에서 제외되며 편집자에게는 보입니다.</p>
    <div class="q-pair"><article class="panel"><h3>조건 A</h3>${form('a')}</article>
    <article class="panel"><h3>조건 B</h3>${form('b')}</article></div>
    <button type="submit" class="primary">두 문장 등록</button><output role="status"></output></form>`
    el('cancelPair').onclick=draw
    bind('koNew',f=>call('new',{first:copy(f,'a'),second:copy(f,'b'),group:f.get('group'),purpose:f.get('purpose'),operator:f.get('operator')}).then(x=>reload(x.id)))
  }
  await reload()
}

