const $=s=>document.querySelector(s), main=$('main'), note=$('#status')
let page='edit', c=1, i=0, k=0, alt=false, state, landed=false, busy=false
const esc=t=>String(t??'').replace(/[&<>"']/g,s=>'&#'+s.charCodeAt(0)+';')
const cast=['엘리자베스','다아시','제인','빙리']
let readerId=localStorage.getItem('cv-reader')||'local'
const romans=['III','XVI','XXI','XXXIV','LVIII']
function art(a,m='중립'){
 const id=['liz','darcy','jane','bingley'].indexOf(a.key)
 if(id!==a.actor||id<0||a.work!=='pride-and-prejudice'||!a.moods.includes(m))return '이미지 확인 필요'
 return '<div class="art"><img src="/art/'+a.key+'.png" alt="'+cast[id]+'" style="width:100%;object-fit:contain;max-height:320px"></div>'
}
let seed=901
const rand=()=>((seed=seed*16807%2147483647)/2147483647)
$('#sky').innerHTML=Array.from({length:200},()=>`<i style="top:${rand()*100}%;left:${rand()*100}%;opacity:${rand()*.65}"></i>`).join('')
async function api(op,extra={}){
 const r=await fetch('/api',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({op,c,alt,reader:readerId,requestId:crypto.randomUUID(),...extra})})
 const o=await r.json()
 if(!r.ok||o.error)throw Object.assign(Error(o.error||'연결 실패'),{conflict:!!o.conflict})
 return o
}
function show(title,content){$('dialog article').innerHTML=`<h2>${title}</h2>${content}`;$('dialog').showModal()}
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
 show('내 책갈피',`<p>${alt?'가상 이야기':'원작'} / 인물마다 기억이 분리됩니다.</p>${state.history.map(e=>`<hr><strong>${e.i+1}장　${cast[e.c]} / ${e.mood} / 신뢰 ${e.total}</strong><p>${esc(e.intro)}</p><p>${esc(e.question)} → ${esc(e.reply)}</p>${esc(e.bridge)}<p>${esc(e.join)}</p><small>${e.legacy?'이전 기록에서 복원':e.rev?'승인 이력 #'+e.rev:'기본 원고'}</small>`).join('')||'아직 선택한 장면이 없습니다.'}`)
}
function reader(){
 const s=state, last=s.last, here=s.episode, focus=landed&&last?last.i:here
 if(!last)landed=false
 main.innerHTML=`<div class="line"><span class="eyebrow">PRIDE & PREJUDICE　 /　오만과 편견</span><div class="row"><select id="readerSlot" aria-label="독서 책갈피">${['local','second','third'].map((id,j)=>`<option value="${id}" ${readerId===id?'selected':''}>책갈피 ${j+1}</option>`).join('')}</select><button id="mode">${alt?'가상 이야기 → 원작':'원작 → 가상 이야기'}</button><button id="reset">처음부터 ↺</button></div></div>
 <div class="grid"><figure>${art(s.art,landed?(last.face||'중립'):s.face)}<div class="figtitle literary">${s.actors[c]}</div><figcaption>${landed?'선택의 여운':alt?'만약에':'인물을 바꿔 같은 사건을 읽어 보세요'}</figcaption>${landed?'':voices()}</figure>
 <section><div class="chapter">${alt?'가상 장면':'JANE AUSTEN'}　 /　0${focus+1} — 05</div><div class="bar">${s.titles.map((_,j)=>`<span class="${j<=focus?'lit':''}"></span>`).join('')}</div>
 ${landed?`<p class="muted">${esc(last.intro)}</p><strong>${esc(last.question)}</strong><blockquote>“${esc(last.reply)}”</blockquote><p class="literary">${esc(last.bridge)}</p><p>${esc(last.recall)}</p>${last.confide?`<p class="muted">당신에게만 보인 마음　${last.confide}</p>`:''}<hr><p>${esc(last.join)}</p><button id="next" class="primary">${s.ending?'마지막 장':'다음 사건'}　→</button>`:
 s.ending?`<h1>마지막 장</h1><blockquote>${esc(s.ending)}</blockquote><button id="trail">걸어온 길 보기</button>`:
 `<h1>${s.title}</h1><div class="muted">${s.location}　 /　원문 ${s.chapter}장</div><p class="muted">${esc(s.context)}</p><blockquote>“${esc(s.line)}”</blockquote>
 <small>선택하면 응답과 이어지는 말을 읽고 다음 사건으로 넘어갑니다.</small><div class="choices">${s.moves.map((q,j)=>`<button data-k="${j}"><small>0${j+1}</small> ${esc(q)}</button>`).join('')}</div>
 `}</section></div>`
 bindVoices()
 $('#readerSlot').onchange=ev=>act(async()=>{
   readerId=ev.target.value;localStorage.setItem('cv-reader',readerId)
   landed=false;await render()
 })
 $('#mode').onclick=()=>act(async()=>{alt=!alt;landed=false;await render()})
 $('#reset').onclick=()=>{if(confirm('현재 모드의 경로와 대화를 비울까요?'))act(async()=>{await api('reset',{version:s.version});landed=false;await render()})}
 if($('#next'))$('#next').onclick=()=>act(async()=>{landed=false;await render()})
 if($('#trail'))$('#trail').onclick=trail
 document.querySelectorAll('[data-k]').forEach(b=>b.onclick=()=>act(async()=>{state=await api('pick',{i:here,k:+b.dataset.k,path:s.path,version:s.version});landed=true;reader()}))

}
async function results(){
 const {rows}=await api('results'),g=rows.filter(r=>r.v==='v2')
 main.innerHTML=`<small>QWEN3 4B　 /　2026.12.18</small><h1>한 질문, 네 가지 답</h1>
 <p>24조건 × 4버전의 첫 생성입니다. v3는 첫 구절을, 실험용 v4는 한 문장 제약을 주었습니다. 경고 기준은 실행 시점에 따라 다릅니다.</p>
 <div class="tabs"><select aria-label="실험 조건">${g.map((r,j)=>`<option value="${j}">${cast[r.char-1]} / ${r.q} / ${r.seed}</option>`).join('')}</select><button id="blind">v3 이름 가리기</button></div>
 <article id="comparison"></article><hr><h3>편집한 연결 대사</h3>
 <p>12 → 14　왜 저렇게 말한 거야...?　→　우연이라고 생각했습니다.</p>
 <p>이유를 물으면　→　춤을 거절할 생각이었습니다. 그분을 품평할 필요까지는 없었는데.</p>
 <p>시선이 우연이냐고 물으면　→　우연이라 하기엔 제가 너무 빨리 그쪽을 찾았군요.</p>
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
 if(page==='read'){
   state=await api('state')
   reader(trace)
 }
 else if(page==='edit')await studio()
 else await results()
}
for(const key of ['home','read','edit','lab'])$('#'+key).onclick=()=>act(async()=>{page=key==='home'?'read':key;landed=false;if(page!=='read')alt=false;await render()})
$('#memo').onclick=()=>act(async()=>{if(state&&page==='read')trail();else{page='read';landed=false;await render();trail()}})
act(render)
