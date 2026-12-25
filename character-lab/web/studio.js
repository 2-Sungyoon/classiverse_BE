function reviewHTML(out) {
  const plan=out.plan
  const proof=out.attempts.map((a,index)=>{
    const result=a.review
    const evidence=result?Object.entries(result.checks).map(([key,quote])=>
      `<li>${esc(out.required?.[key]||key)}　${quote?`<mark>“${esc(quote)}”</mark>`:'<b class="blocked">누락</b>'}</li>`).join(''):''
    return `<div class="round"><small>${index?'수정본':'첫 원고'}　/　${esc(a.verdict)}</small>
      <p>“${esc(a.line)}”</p><div>집필 근거　${esc(a.fact_ids.join(', '))}　/　${esc(a.reading_id)}</div>
      ${result?`<div>검토 근거　${esc(result.used_facts.join(', ')||'확인 필요')}</div><ul>${evidence}</ul>`:''}
      ${a.flags.length?`<p class="blocked">${esc(a.flags.join(' / '))}</p>`:''}
      ${[...a.style,...a.hints].map(h=>`<div class="warn">${esc(h)}</div>`).join('')}
      ${result?.fix?`<p>수정 의견　${esc(result.fix)}</p>`:''}</div>`
  }).join('')
  return `<strong>${esc(out.source)}</strong>
    <div>${esc(out.model)}　${out.calls!=null?esc(out.calls)+'회 호출':''}</div>
    ${plan?`<p>기획　${esc(plan.strategy)}<br>선택한 자료　${esc(plan.fact_ids.join(', '))}　/　${esc(plan.reading_id)}</p>`:''}
    <details><summary>이 작업의 자료와 해석</summary>${Object.entries({...out.facts,...out.readings}).map(([id,t])=>`<p>${esc(id)}　${esc(t)}</p>`).join('')}</details>
    ${proof}${out.digest?`<small>모델 ${esc(out.digest.slice(0,16))}　/　자료 ${esc(out.pack)}</small>`:''}`
}

async function studio(restore=null){
  const emphasis=restore?.emphasis||'default'
  const s=await api('studio',{i,k,emphasis}),p=s.cast[c],b=s.beats[i],e=s.options[k],card=s.brief
  const isDarcy=s.scene==='0-1-0'
  const fields={i,k,pack:s.pack,baseRev:s.baseRev}
  const heading=s.baseRev?`승인 #${s.baseRev}`:'기본 원고'
  const facts=Object.entries(card.facts).map(([id,t])=>`<p><b>${esc(id)}</b>　${esc(t)}</p>`).join('')
  const format=items=>Object.values(items).map(esc).join(' / ')
  main.innerHTML=`<div class="line"><div><small>MANUSCRIPT　 /　오만과 편견</small><h2>장면 편집실</h2></div>
    <select id="beat" aria-label="에피소드">${s.beats.map((a,j)=>`<option value="${j}" ${i===j?'selected':''}>${j+1}. ${esc(a.title)}</option>`).join('')}</select>${voices()}</div>
    <div class="line editor-edge"><small>사건 ${i+1}　 /　${s.count} 경로　 /　${heading}</small>
    <div class="row">${s.options.map((a,j)=>`<button data-edge="${j}" class="${j===k?'on':''}">${esc(a.question)}</button>`).join('')}</div></div>
    <div class="studio manuscript"><section>
    <small>01　 /　장면과 인물</small>${art(s.art,s.face)}<h2>${esc(p.name)}</h2>
    <strong>${esc(card.character.stage)}</strong><p>${esc(p.voice)}</p><p>${esc(p.desire)}</p>
    <p class="muted">${esc(p.address)}<br>${esc(p.guard)}</p>
    <div class="panel"><small>이 화자가 아는 범위　/　${esc(card.chapters)}장</small>${facts}
    <strong>경계</strong><p>${esc(card.character.limit)}</p>
    <strong>감정과 추측</strong><p>${esc(b.private[c])}　/　${esc(b.conjecture[c])}</p></div>
    <details><summary>원작과 현재의 각색</summary><a target="_blank" rel="noreferrer" href="https://www.gutenberg.org/files/1342/1342-h/1342-h.htm#CHAPTER_${romans[i]}">영문 원작 ↗</a>
    <p>${esc(b.fact)}</p><p>장면 연출　${esc(card.character.staging)}</p><p>${esc(p.source)}</p>
    ${s.questions.map((q,j)=>`<strong>${esc(q)}</strong><p>${esc(p.examples[j])}</p>`).join('')}
    <p>반례　${esc(p.wrong)}</p>감정 변화　${esc(p.arc)}</details>
    <details><summary>같은 사건의 네 시점</summary>${b.lines.map((l,j)=>`<strong>${esc(cast[j])}</strong><p>${esc(l)}</p>${esc(b.seen[j])}<hr>`).join('')}</details>
    <details><summary>다섯 사건의 인과관계</summary>${s.beats.map(a=>`<p>${esc(a.fact)} → ${esc(a.consequence)}</p>`).join('')}</details>
    <details><summary>이미지와 감정</summary>${s.asset?'인물 ID 일치':'자산 확인 필요'}　/　${esc(e.mood)} → ${esc(s.face)}
    <div class="row">${s.art.moods.map(m=>`<button data-m="${m}">${esc(m)}</button>`).join('')}</div></details></section>
    <section><small>02　 /　앞뒤를 이어 읽기</small>
    ${isDarcy?`<label class="focus-choice">편집 기준<select id="emphasis"><option value="default">외모를 거론한 동기</option><option value="reserve" ${emphasis==='reserve'?'selected':''}>거절 의도와 망설임</option></select></label>`:''}
    <h3>${esc(card.focus)}</h3><p>반드시 담을 내용　${format(card.required)}</p>
    <p class="muted">허용 해석　${format(card.readings)}</p>
    <div class="panel">${esc(b.lines[c])}<p><strong>독자　${esc(e.question)}</strong></p></div>
    <p class="muted">${heading}　${esc(s.body)}</p>
    <label>작업 중인 대사<textarea id="line" rows="4" maxlength="200">${esc(restore?.body??s.body)}</textarea></label>
    <p>이어지는 말　${esc(e.bridge)}</p>
    <details><summary>다른 선택과 합류 이후 살펴보기</summary>
    ${s.options.map((x,j)=>j===k?'':`<p><strong>${esc(x.question)}</strong><br>${esc(s.neighbors[j])}</p>`).join('')}
    <p>합류　${esc(b.consequence)}</p><p>다음　${esc(s.beats[i+1]?.lines[c]||'결말')}</p></details>
    <div class="row"><button id="generate">대사 기획과 검토</button><button id="cancel" hidden>생성 취소</button></div>
    <div id="outcome" role="status"></div>
    <details><summary>최근 집필 기록 ${s.runs.length}</summary>${s.runs.map(r=>`<details><summary>${esc(r.created)} UTC　/　${esc(r.report.source)}</summary>
      <p>당시 원고　${esc(r.original)}</p>${reviewHTML(r.report)}</details>`).join('')}</details>
    <details><summary>기존 비교 실험용 프롬프트 v1~v4</summary>${s.prompts.map((t,j)=>`<strong>v${j+1}</strong><pre>${esc(t)}</pre>`).join('')}</details>
    </section><section><small>03　 /　검토와 결정</small>
    <div id="conflict" role="alert"></div>
    <div class="review-box" aria-live="polite"><strong id="flags"></strong><div id="hints"></div>
    <label id="exception" hidden><input type="checkbox" id="keep"> 이 어미를 유지하고 이유를 남깁니다.</label></div>
    <label><input id="confirm" type="checkbox"> 질문의 요지, 인물의 관찰 범위와 앞뒤 대사를 확인했습니다.</label>
    <label class="reason-label">편집 사유<textarea id="reason" rows="4" maxlength="500" placeholder="선택한 해석과 표현을 남겨 주세요.">${esc(restore?.note||'')}</textarea></label>
    <div class="row"><button id="hold" disabled>보류</button><button id="approve" class="primary" disabled>수정 승인</button></div>
    <p class="muted">이미 연 장면은 유지됩니다. 새 원고는 다음에 처음 여는 장면에 적용됩니다.</p>
    <details><summary>검토 이력 ${s.records.length}</summary>${s.records.map((r,j)=>`<div class="round"><small>#${r.id}　${esc(r.status)}　/　${esc(r.created)} UTC</small>
    <p>${esc(r.body)}</p><p>${esc(r.note)}</p>
    <p class="muted">${r.prior==null?'이전 기록':`${r.run_id?'집필 후보':'직접 편집'}　/　기준 ${r.prior}　/　${esc(r.pack)}`}</p>
    ${r.run_id?`<button data-report="${r.id}">당시 검토 보기</button>`:''}
    <button data-copy="${j}">이 문장으로 다시 편집</button></div>`).join('')}</details>
    <button id="export">두 선택지 JSON 저장 ↓</button></section></div>`
  bindVoices()
  const line=$('#line'), keep=$('#keep'), approve=$('#approve'), hold=$('#hold')
  const reason=$('#reason'), confirm=$('#confirm'), panel=$('#outcome'), generate=$('#generate')
  let revision=0,timer,preview=null,runId=null,pending=null
  const buffer=()=>({body:line.value,note:reason.value,emphasis})
  $('#beat').onchange=ev=>act(async()=>{i=+ev.target.value;k=0;await studio()})
  document.querySelectorAll('[data-edge]').forEach(btn=>btn.onclick=()=>act(async()=>{k=+btn.dataset.edge;await studio()}))
  document.querySelectorAll('[data-m]').forEach(btn=>btn.onclick=()=>{$('.art').outerHTML=art(s.art,btn.dataset.m)})
  document.querySelectorAll('[data-copy]').forEach(btn=>btn.onclick=()=>{
    if(pending)return
    line.value=s.records[+btn.dataset.copy].body
    line.dispatchEvent(new Event('input'));line.focus()
  })
  document.querySelectorAll('[data-report]').forEach(btn=>btn.onclick=()=>act(async()=>{
    const report=await api('report',{i,k,editId:+btn.dataset.report})
    show('승인 당시의 집필 기록',reviewHTML(report))
  }))
  if($('#emphasis'))$('#emphasis').onchange=ev=>act(()=>studio({...buffer(),emphasis:ev.target.value}))
  function sync(){
    const ready=preview&&line.value.trim()&&reason.value.trim()&&!pending
    hold.disabled=!ready
    approve.disabled=!ready||preview.blocking.length>0||!confirm.checked||(preview.style.length>0&&!keep.checked)
    generate.disabled=!!pending||!line.value.trim()
  }
  function conflict(err){
    if(!line.isConnected)return
    preview=null;sync()
    $('#conflict').innerHTML=`<p class="blocked">${esc(err.message)}</p><button id="rebase">입력한 문장을 유지하고 최신 원고 불러오기</button>`
    $('#rebase').onclick=()=>act(()=>studio(buffer()))
  }
  function refresh(){
    const seq=++revision, body=line.value.trim()
    clearTimeout(timer)
    keep.checked=confirm.checked=false
    preview=null
    $('#exception').hidden=true
    $('#hints').textContent=''
    $('#flags').textContent=body?'대사와 연결을 확인하는 중…':'편집할 문장을 입력해 주세요.'
    sync()
    if(!body)return
    timer=setTimeout(async()=>{
      if(!line.isConnected)return
      try{
        const r=await api('preview',{...fields,body,emphasis,runId})
        if(!line.isConnected||seq!==revision)return
        preview=r
        $('#flags').className=r.blocking.length?'blocked':r.style.length?'warn':'clear'
        $('#flags').textContent=r.blocking.length?'보류만 가능　/　'+r.blocking.join(', '):r.style.length?'어미 확인　/　'+r.style.join(', '):'규칙상 차단 없음'
        $('#hints').innerHTML=`<p>${esc(r.register)}　/　${runId?'검토한 후보':'직접 편집'}</p>`+r.hints.map(h=>`<p>${esc(h)}</p>`).join('')
        $('#exception').hidden=!!r.blocking.length||!r.style.length
        sync()
      }catch(err){if(line.isConnected&&seq===revision)conflict(err)}
    },240)
  }
  keep.onchange=confirm.onchange=reason.oninput=sync
  line.oninput=()=>{runId=null;panel.replaceChildren();refresh()}
  $('#cancel').onclick=async()=>{
    if(!pending)return
    const requestId=pending
    try{
      const r=await api('cancel',{requestId})
      if(pending===requestId)panel.textContent=r.cancelled?'생성을 중단하고 있습니다.':'이미 끝났거나 접수 중인 작업입니다.'
    }catch(err){panel.textContent=err.message}
  }
  generate.onclick=async()=>{
    if(pending||busy)return
    const requestId=crypto.randomUUID()
    pending=requestId
    line.readOnly=true;sync()
    const cancel=$('#cancel')
    cancel.hidden=false
    panel.textContent='장면 기준 확인 → 기획 → 집필 → 근거 검토 → 필요 시 한 번 수정'
    try{
      const out=await api('draft',{...fields,body:line.value,emphasis,requestId})
      if(!line.isConnected||pending!==requestId)return
      panel.innerHTML=`<div class="panel">${reviewHTML(out)}${out.text?'<button id="useDraft">편집창에 넣기</button>':'<p>현재 원고를 유지합니다.</p>'}</div>`
      if(out.text)$('#useDraft').onclick=()=>{
        line.value=out.text
        runId=out.runId
        $('#useDraft').remove()
        refresh()
      }
    }catch(err){if(line.isConnected){panel.textContent=err.message;if(err.conflict)conflict(err)}}
    finally{pending=null;cancel.hidden=true;line.readOnly=false;if(line.isConnected)sync()}
  }
  for(const [sel,status] of [['#approve','승인'],['#hold','보류']])$(sel).onclick=()=>act(async()=>{
    if(!preview||pending)return
    line.readOnly=reason.readOnly=true
    try{
      await api('edit',{...fields,...buffer(),status,previewId:preview.previewId,confirmed:confirm.checked,keepStyle:keep.checked})
      await studio(null)
      $('#outcome').textContent=status+' 기록 완료'
    }catch(err){if(err.conflict)conflict(err);else throw err}
    finally{line.readOnly=reason.readOnly=false}
  })
  $('#export').onclick=()=>act(async()=>{
    const a=document.createElement('a')
    a.download='chapter-'+(i+1)+'-'+(c+1)+'.json'
    a.href=URL.createObjectURL(new Blob([JSON.stringify(await api('export',{i,c}),null,2)],{type:'application/json'}))
    a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000)
  })
  refresh()
}
