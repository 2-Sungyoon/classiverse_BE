const $=s=>document.querySelector(s), main=$('main'), note=$('#status')
let page='read', c=1, i=0, k=0, alt=false, state, live=false, landed=false, busy=false
const esc=t=>String(t??'').replace(/[&<>"']/g,s=>'&#'+s.charCodeAt(0)+';')
const cast=['엘리자베스','다아시','제인','빙리']
const romans=['III','XVI','XXI','XXXIV','LVIII']
function art(a,m='중립'){
 const id=['liz','darcy','jane','bingley'].indexOf(a.key)
 if(id!==a.actor||id<0||!a.moods.includes(m))return '이미지 확인 필요'
 const lady=id%2===0, fair=id>=2
 const hair=fair?'#875235':'#302435',coat=['#53677b','#23263c','#8981a3','#335857'][id]
 const mouth=m==='미소'?'M198 208q-10 8-18 1':m==='긴장'?'M198 211l-16 -3':'M198 209q-9 2-17 0'
 return `<div class="art"><svg viewBox="0 0 400 452" role="img" aria-label="${cast[id]} 새로 그린 초상, ${m}">
 <defs><radialGradient id="moon"><stop stop-color="#ffebc9"/><stop offset=".85" stop-color="#e2a681"/><stop offset="1" stop-color="#bd7f74"/></radialGradient>
 <linearGradient id="cloth" x2=".8" y2=".5"><stop stop-color="${coat}"/><stop offset="1" stop-color="#181b30"/></linearGradient>
 <clipPath id="arch"><rect x="55" y="31" width="290" height="384" rx="145"/></clipPath></defs>
 <g fill="none" stroke="#efd3ab" stroke-width=".8"><rect x="48" y="23" width="304" height="400" rx="152"/><rect x="55" y="31" width="290" height="384" rx="145"/><path d="M170 20h60M170 426h60"/></g>
 <g clip-path="url(#arch)"><path fill="#292942" d="M0 0h400v450H0z"/><circle cx="200" cy="180" r="124" fill="url(#moon)"/>
 <g fill="#544261"><path d="M0 300L105 251l95 20 114-43 90 25v200H0z"/><path d="M55 285h56v-46l12-18 13 18v46h132v-23l14-15 16 15v22h75v145H55z" fill="#373451"/></g>
 <g transform="${lady?'translate(400 0) scale(-1 1)':''}">
 <path fill="#c48b71" d="M209 215l-5 55-35 26 106 44 4-69-25-14-5-75z"/>
 <path fill="#925c50" d="M204 257q33-9 44-60l-45 16z"/>
 <path fill="#f2c398" d="M159 127q-2 26 9 48l-15 16 15 5 6 19q4 25 23 20 39-8 54-40l12-48-48-50z"/>
 <path fill="#c7896b" d="M250 141q-13 70-59 94 42-7 59-41l14-54z"/>
 ${lady?`<circle fill="${hair}" cx="258" cy="111" r="39"/><path fill="${hair}" d="M155 159Q115 90 200 79q83 6 79 87t-26 63q-12-14-15-47-38-15-53-64-4 35-30 41"/><path d="M267 113q-32-40-77-36" fill="none" stroke="#fae2c0" stroke-width="7"/>`:`<path fill="${hair}" d="M159 157q-38-32-13-55 9-22 41-19 36-35 73 0 42 4 24 75l-23 63-19-29-15-21-11-42q-55 25-52-3z"/><path d="M142 125q-9-51 72-32m-29 11q58-44 92 10" fill="none" stroke="#ffffff20" stroke-width="4"/>`}
 <ellipse cx="235" cy="180" rx="9" ry="14" fill="#dfaa85"/><path d="M168 163q15-9 29 0M171 175q8-5 18-1" stroke="#543239" fill="none" stroke-width="3"/><circle cx="178" cy="175" r="3" fill="#281c2d"/><path d="${mouth}" fill="none" stroke="#a25050" stroke-width="2.5"/>
 <path fill="url(#cloth)" d="M36 439l65-124 99-55 70 5q65 2 104 119v55z"/>
 ${lady?`<path fill="#d9c9bc" d="M150 286l53-23 61 1-16 36-85 42z"/><path fill="#d59f82" d="M162 283l42-30 60 8-27 33-68 32z"/><circle cx="233" cy="196" r="5" fill="#ffe6b5"/><path d="M185 274q30 34 74-14" stroke="#fff0d1" stroke-dasharray="2 3" stroke-width="4" fill="none"/>`:`<path fill="#f1e1ca" d="M188 234l83 19-65 93-22-70z"/><path fill="${coat}" d="M267 223l35 68-35 2 22 25-97 98zM184 248l12 164-52-99 23-13-26-16z"/><path fill="#a5745e" d="M185 265l41 7-29 11-16 43-12-22z"/>`}
 <path stroke="#ebc999" stroke-width="1" fill="none" d="M116 324l-24 62m188-49l34 55"/>
 </g></g><path d="M200 3l4 13 14 4-14 3-4 12-4-12-14-3 14-4zM200 413l5 10 11 3-11 4-5 11-5-11-11-4 11-3z" fill="#fbe1ae"/></svg></div>`
}
let seed=901
const rand=()=>((seed=seed*16807%2147483647)/2147483647)
$('#sky').innerHTML=Array.from({length:200},()=>`<i style="top:${rand()*100}%;left:${rand()*100}%;opacity:${rand()*.65}"></i>`).join('')
async function api(op,extra={}){
 const r=await fetch('/api',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({op,c,alt,...extra})})
 const o=await r.json()
 if(!r.ok||o.error)throw Error(o.error||'연결 실패')
 return o
}
function show(title,content){$('article').innerHTML=`<h2>${title}</h2>${content}`;$('dialog').showModal()}
$('#close').onclick=()=>$('dialog').close()
async function act(fn){
 if(busy)return
 busy=true;note.textContent='불러오는 중…'
 try{await fn();note.textContent=''}catch(e){note.textContent=e.message;setTimeout(()=>{if(!busy)note.textContent=''},4500)}
 finally{busy=false}
}
const voices=()=>`<div class="voices">${cast.map((n,j)=>`<button data-c="${j}" class="${c===j?'on':''}">${n}</button>`).join('')}</div>`
function bindVoices(){document.querySelectorAll('[data-c]').forEach(b=>b.onclick=()=>act(async()=>{c=+b.dataset.c;k=0;landed=false;await render()}))}
function trail(){
 show('내 책갈피',`<p>${alt?'가상 이야기':'원작'} / 인물마다 기억이 분리됩니다.</p>${state.history.map(e=>`<hr><strong>${e.i+1}장　${cast[e.c]} / ${e.mood} / 신뢰 ${e.total}</strong><p>${esc(e.question)} → ${esc(e.reply)}</p>${esc(e.bridge)}`).join('')||'아직 선택한 장면이 없습니다.'}`)
}
function showTrace(t){
 const checks=t.checks.length?t.checks.join(' / '):'추가 경고 없음'
 show('응답 근거',`<div class="chapter">${esc(t.scene)}　 /　사건 진행 없음</div>
 <div class="trace">${[['기억 범위',t.memory],['질문 분류',t.route],['생성 시도',t.calls+'회 / 최대 2회'],['검사 기록',checks],['응답 출처',t.result]].map(([label,value])=>`<div><strong>${label}</strong><span>${esc(value)}</span></div>`).join('')}</div>
 <p class="muted">규칙 경고는 편집 참고용입니다. 대화가 승인 원고에 자동 반영되지는 않습니다.</p>`)
}
function reader(trace){
 const s=state, last=s.last, here=s.episode, focus=landed&&last?last.i:here
 if(!last)landed=false
 main.innerHTML=`<div class="line"><span class="eyebrow">PRIDE & PREJUDICE　 /　오만과 편견</span><div class="row"><button id="mode">${alt?'가상 이야기 → 원작':'원작 → 가상 이야기'}</button><button id="reset">처음부터 ↺</button></div></div>
 <div class="grid"><figure>${art(s.art,landed?(last.trust===2?'미소':'긴장'):'중립')}<div class="figtitle literary">${s.actors[c]}</div><figcaption>${landed?'선택의 여운':alt?'만약에':'인물을 바꿔 같은 사건을 읽어 보세요'}</figcaption>${landed?'':voices()}</figure>
 <section><div class="chapter">${alt?'가상 장면':'JANE AUSTEN'}　 /　0${focus+1} — 05</div><div class="bar">${s.titles.map((_,j)=>`<span class="${j<=focus?'lit':''}"></span>`).join('')}</div>
 ${landed?`<p class="muted">${esc(last.intro)}</p><strong>${esc(last.question)}</strong><blockquote>“${esc(last.reply)}”</blockquote><p class="literary">${esc(last.bridge)}</p><p>${esc(last.recall)}</p>${last.confide?`<p class="muted">당신에게만 보인 마음　${last.confide}</p>`:''}<hr><p>${esc(last.join)}</p><button id="next" class="primary">${s.ending?'마지막 장':'다음 사건'}　→</button>`:
 s.ending?`<h1>마지막 장</h1><blockquote>${esc(s.ending)}</blockquote><button id="trail">걸어온 길 보기</button>`:
 `<h1>${s.title}</h1><div class="muted">${s.location}　 /　원문 ${s.chapter}장</div><p class="muted">${esc(s.context)}</p><blockquote>“${esc(s.line)}”</blockquote>
 <div class="choices">${s.moves.map((q,j)=>`<button data-k="${j}"><small>0${j+1}</small> ${esc(q)}</button>`).join('')}</div>
 <div class="chat"><div class="line"><label><input id="live" type="checkbox" ${live?'checked':''}> 로컬 AI 대화</label><span class="muted">${live?'Qwen 초안 / 자동 반영 없음':'집필 예문 / 경계 규칙'}</span></div>
 <div class="thread">${s.chat.map(m=>`<div class="you">${esc(m.q)}</div><div class="bubble">${esc(m.answer)}<div class="muted">${esc(m.source)}</div></div>`).join('')}</div>
 ${trace?`<div class="line reason"><span class="muted">${trace.held?'응답 보류':esc(trace.route)}　 /　생성 시도 ${trace.calls}회</span><button id="why">응답 근거 보기 ↗</button></div>`:''}
 <form class="row"><input aria-label="대화 입력" type="text" required maxlength="240" placeholder="${cast[c]}에게 말을 건네세요"><button>보내기 ↑</button></form>
 <details><summary>이 인물의 기억과 말투</summary>${esc(s.role)}<p>${esc(s.seen)}</p>${s.own.map(e=>esc(e.question)+' / '+e.mood).join('<br>')}</details></div>`}</section></div>`
 bindVoices()
 $('#mode').onclick=()=>act(async()=>{alt=!alt;landed=false;await render()})
 $('#reset').onclick=()=>{if(confirm('현재 모드의 경로와 대화를 비울까요?'))act(async()=>{await api('reset');landed=false;await render()})}
 if($('#next'))$('#next').onclick=()=>act(async()=>{landed=false;await render()})
 if($('#trail'))$('#trail').onclick=trail
 document.querySelectorAll('[data-k]').forEach(b=>b.onclick=()=>act(async()=>{await api('pick',{k:+b.dataset.k,path:s.path});landed=true;await render()}))
 if(!$('form'))return
 $('.thread').scrollTop=$('.thread').scrollHeight
 if($('#why'))$('#why').onclick=()=>showTrace(trace)
 $('#live').onchange=e=>{live=e.target.checked;reader(trace)}
 $('form').onsubmit=e=>{e.preventDefault();act(async()=>{
 const q=$('form input').value;note.textContent='대사를 검토하는 중…'
 const r=await api('chat',{q,live,i:here,path:s.path})
 await render(r.trace)
 if(r.trace.held)showTrace(r.trace)
 else $('form input')?.focus({preventScroll:true})
 })}
}
async function studio(){
 const s=await api('studio',{i,k}),p=s.cast[c],b=s.beats[i],e=s.options[k]
 main.innerHTML=`<div class="line"><div><small>MANUSCRIPT　 /　오만과 편견</small><h2>장면 편집실</h2></div>
 <select id="beat" aria-label="에피소드">${s.beats.map((a,j)=>`<option value="${j}" ${i===j?'selected':''}>${j+1}. ${a.title}</option>`).join('')}</select>${voices()}</div><hr>
 <div class="studio"><section>${art(s.art)}<small>CH. ${b.chapters}</small><h2>${p.name}</h2><p>${p.voice}</p>
 <p>${p.desire}</p><p class="muted">${p.address}<br>${p.guard}</p>
 <details><summary>원작 근거와 대화 예시</summary><p>${p.source}</p>${s.questions.map((q,j)=>`<strong>${q}</strong><p>${p.examples[j]}</p>`).join('')}<p>반례　${p.wrong}</p>감정 변화　${p.arc}</details>
 <hr><small>CANON　 /　<a target="_blank" rel="noreferrer" href="https://www.gutenberg.org/files/1342/1342-h/1342-h.htm#CHAPTER_${romans[i]}">영문 원작 ↗</a></small>
 <p>${b.fact}</p><div class="panel">공개 가능한 관찰과 전언<p>${b.seen[c]}</p>해석　${b.private[c]} / 추측　${b.conjecture[c]}</div>
 <details><summary>같은 사건의 네 시점 비교</summary>${b.lines.map((l,j)=>`<strong>${cast[j]}</strong><p>${l}</p>${b.seen[j]}<hr>`).join('')}</details>
 <details><summary>다섯 사건의 인과관계</summary>${s.beats.map(a=>`<p>${a.fact} → ${a.consequence}</p>`).join('')}</details>
 <details><summary>이미지와 감정 확인</summary>${s.asset?'새 SVG 인물 ID 일치':'누락'} / 실제 외형과 감정은 직접 확인
 <div class="row">${s.art.moods.map(m=>`<button data-m="${m}">${m}</button>`).join('')}</div></details></section>
 <section><small>PATHS　 /　${s.count} 경로　 /　이 시점 기준</small><div class="flow"><span>사건 ${i+1} →</span><div>${s.options.map((a,j)=>`<button data-edge="${j}" class="${j===k?'on':''}">${esc(a.question)}</button>`).join('')}</div><span>→ 합류</span></div>
 <div class="panel">${esc(b.lines[c])}<p><strong>${esc(e.question)}</strong></p></div>
 <textarea id="line" rows="3" maxlength="200" aria-label="편집할 대사">${esc(s.body)}</textarea><p class="muted">이어지는 말　${esc(e.bridge)}<br>합류　${b.consequence}<br>다음　${s.beats[i+1]?.lines[c]||'결말'}</p>
 <div class="review-box" aria-live="polite">
 <small>CONTEXT　 /　연결과 말투 검사</small>
 <div id="flags"></div>
 <label id="exception" hidden><input type="checkbox" id="keep"> 이 어미를 유지하고 이유를 남깁니다.</label>
 </div><div id="outcome" class="muted" role="status"></div>
 <textarea id="reason" rows="2" maxlength="500" placeholder="수정 이유, 앞뒤 연결과 말투 검토 소견"></textarea>
 <div class="row"><button id="generate">대사 기획과 검토</button><button id="hold">보류</button><button id="approve" class="primary">수정 승인</button></div>
 <details><summary>비교 실험용 프롬프트 v1~v4</summary>${s.prompts.map((t,j)=>`<strong>v${j+1}</strong><pre>${esc(t)}</pre>`).join('')}</details>
 <details><summary>검토 이력 ${s.records.length}</summary>${s.records.map(r=>`<p>${r.status} / ${r.created}<br>${esc(r.body)}<br>${esc(r.note)}</p>`).join('')}</details>
 <button id="export">두 선택지 JSON 저장 ↓</button></section></div>`
 bindVoices()
 $('#beat').onchange=ev=>act(()=>{i=+ev.target.value;k=0;return studio()})
 document.querySelectorAll('[data-edge]').forEach(btn=>btn.onclick=()=>act(()=>{k=+btn.dataset.edge;return studio()}))
 document.querySelectorAll('[data-m]').forEach(btn=>btn.onclick=()=>{$('.art').outerHTML=art(s.art,btn.dataset.m)})
 const line=$('#line'), keep=$('#keep'), approve=$('#approve'), reason=$('#reason')
 let revision=0, timer, blocked, needsConfirmation
 function syncApproval(){
   approve.disabled=blocked||!line.value.trim()||!reason.value.trim()||(needsConfirmation&&!keep.checked)
   $('#hold').disabled=!line.value.trim()||!reason.value.trim()
 }
 function inspect(report){
   const issues=report.blocking
   blocked=issues.length>0
   needsConfirmation=!blocked&&report.style.length>0
   $('#exception').hidden=!needsConfirmation
   const flags=$('#flags')
   flags.className=blocked?'blocked':needsConfirmation?'warn':'clear'
   flags.textContent=blocked?'보류만 가능　/　'+issues.join(', '):needsConfirmation?'어미 확인　/　'+report.style.join(', '):'규칙 경고 없음　/　맥락과 말투를 직접 확인하세요.'
   syncApproval()
 }
 inspect(s.review)
 keep.onchange=reason.oninput=syncApproval
 function refresh(){
   const current=++revision, body=line.value
   clearTimeout(timer)
   keep.checked=false
   blocked=true
   $('#exception').hidden=true
   $('#flags').textContent='연결을 확인하는 중…'
   syncApproval()
   timer=setTimeout(async()=>{
     if(!line.isConnected)return
     try{
       const report=await api('preview',{i,k,body})
       if(line.isConnected&&current===revision)inspect(report)
     }catch(e){
       if(line.isConnected&&current===revision)$('#flags').textContent=e.message+' 대사를 다시 입력해 주세요.'
     }
   },230)
 }
 line.oninput=()=>{$('#outcome').textContent='';refresh()}
 $('#generate').onclick=()=>act(async()=>{
 if(!line.value.trim())throw Error('다듬을 대사를 먼저 입력해 주세요.')
 note.textContent='로컬 모델이 이 대사만 기획하고 작성한 뒤 검토합니다…'
 const panel=$('#outcome')
 panel.textContent='인물과 장면 확인 → 기획 → 작성 → 검토 → 필요 시 한 번 수정'
 clearTimeout(timer)
 revision++
 line.readOnly=true
 try{
   const out=await api('draft',{i,k,body:line.value})
   panel.innerHTML=`<div class="panel"><strong>${esc(out.source)}　/　${esc(out.model)}</strong>
     ${out.goal?`<p>기획　${esc(out.goal)}</p>`:''}
     ${out.attempts.map((r,n)=>`<p>${n?'수정 후 검토':'초안 검토'}　${esc(r.flags.join(', ')||'통과')}${r.style.length?' / 어미 확인 '+esc(r.style.join(', ')):''}</p>`).join('')}
     ${out.text?`<blockquote>“${esc(out.text)}”</blockquote><button id="useDraft">편집창에 넣기</button>　승인은 별도입니다.`:'<p>원고를 그대로 유지합니다.</p>'}</div>`
   if(out.text)$('#useDraft').onclick=()=>{
     line.value=out.text
     panel.textContent='후보를 편집창에 넣었습니다. 검토 후 승인해 주세요.'
     refresh()
   }
 }catch(e){panel.textContent='처리를 마치지 못해 원고를 유지합니다.';throw e}
 finally{line.readOnly=false;refresh()}
 })
 for(const [sel,status] of [['#approve','승인'],['#hold','보류']])$(sel).onclick=()=>act(async()=>{
 clearTimeout(timer)
 await api('edit',{i,k,status,body:line.value,note:reason.value,base:s.body,keepStyle:keep.checked})
 await studio()
 $('#outcome').textContent=status+' 기록 완료　/　'+(status==='보류'?'검토 이력에서 확인하세요.':'앞으로 읽는 장면에 적용됩니다.')
 })
 $('#export').onclick=()=>act(async()=>{
 const a=document.createElement('a');a.download='chapter-'+(i+1)+'-'+(c+1)+'.json'
 a.href=URL.createObjectURL(new Blob([JSON.stringify(await api('export',{i,k}),null,2)],{type:'application/json'}));a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000)
 })
}
async function results(){
 const {rows}=await api('results'),g=rows.filter(r=>r.v==='v2')
 main.innerHTML=`<small>QWEN3 4B　 /　2026.12.18</small><h1>한 질문, 네 가지 답</h1>
 <p>24조건 × 4버전의 첫 생성입니다. v3는 첫 구절을, 실험용 v4는 한 문장 제약을 주었습니다. 경고 기준은 실행 시점에 따라 다릅니다.</p>
 <div class="tabs"><select aria-label="실험 조건">${g.map((r,j)=>`<option value="${j}">${cast[r.char-1]} / ${r.q} / ${r.seed}</option>`).join('')}</select><button id="blind">v3 이름 가리기</button></div>
 <article id="comparison"></article><hr><h3>편집한 연결 대사</h3>
 <p>12 → 14　왜 저렇게 말한 거야...?　→　우연이라고 생각했습니다.</p>
 <p>이유를 물으면　→　춤을 거절할 생각이었습니다. 그분을 품평할 필요까지는 없었는데.</p>
 <p>시선이 우연이냐고 물으면　→　우연이라 해 두지요. 두 번째까지는 저도 그렇게 여겼습니다.</p>
 <p class="muted">공개 정적 자료와 새 각색 비교입니다. 모델이 위 문장을 생성했다는 뜻은 아닙니다.</p>`
 const compare=()=>{$('#comparison').innerHTML=['v1','v2','v3','v4'].map((v,j)=>{
 const r=rows.filter(a=>a.v===v)[+$('select').value];return `<div class="panel"><strong>${v}　${['이름과 장면','관찰과 어조','한국어 시작어','한 문장 지시'][j]}　 /　${r.ms} ms</strong><p>${esc(r.raw)||'기록 가능한 대사 없음'}</p><span class="muted">${esc(r.flags.join(', ')||'당시 규칙 경고 없음 / 의미 검토 전')}</span></div>`}).join('')}
 $('select').onchange=compare;compare()
 $('#blind').onclick=()=>{const options=rows.filter(r=>r.v==='v3'&&r.q===g[+$('select').value].q)
 if(options.length!==4){note.textContent='네 인물 공통 질문을 선택하세요.';return}
 show('이름을 가리고 읽기',options.sort(()=>Math.random()-.5).map(a=>`<p>${esc(a.raw)}</p><details><summary>화자 확인</summary>${cast[a.char-1]}</details>`).join(''))}
}
async function render(trace){
 $('nav .on')?.classList.remove('on');$('#'+page).classList.add('on')
 state=await api('state')
 if(page==='read')reader(trace)
 else if(page==='edit')await studio()
 else await results()
}
for(const key of ['home','read','edit','lab'])$('#'+key).onclick=()=>act(async()=>{page=key==='home'?'read':key;landed=false;if(page!=='read')alt=false;await render()})
$('#memo').onclick=()=>state&&trail()
act(render)
