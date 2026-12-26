// A route opens exactly one reading or conversation scope. All edges live on the server.
const main = document.querySelector('main')
const notice = document.querySelector('.notice')
const params = new URLSearchParams(location.search)
const chatMode = location.pathname === '/chat'
const url = (path, fields={}) => path + (Object.keys(fields).length ? '?' + new URLSearchParams(fields) : '')
const esc = value => String(value ?? '').replace(/[&<>"']/g, c=>'&#'+c.charCodeAt(0)+';')
const slots = ['local','second','third']
let slot = localStorage.getItem('cv-reader')
if (!slots.includes(slot)) slot = slots[0]
const cast = ['darcy','liz','jane','bingley']
const planets = ['pride-and-prejudice','sherlock-holmes']
const backIcon = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" aria-hidden="true"><path d="M15 4l-8 8 8 8"/></svg>'
let books, book, chapter, actor, timer
let waiting = false
const scope = () => ({work:book?.id,edition:book?.edition,chapter:chapter?.id,actor:actor?.id})
const route = (path, chapterId, actorId) => url(path,{work:book.id,...(chapterId?{chapter:chapterId}:{}),...(actorId?{actor:actorId}:{})})
const home = chatMode?'/chat':'/'
const nav = (back,title,side='') => '<header class="top"><a class="back" aria-label="뒤로" href="'+esc(back)+'">'+backIcon+
  '</a><div>'+title+'</div>'+side+'</header>'
const footer = () => '<footer class="bottom">'+(chatMode?'<a href="/">내 서재</a>':'<a href="/chat">캐릭터와 대화하기</a>')+
  '<a href="/production">콘텐츠 제작실</a></footer>'
const picture = id => book.id==='pride-and-prejudice' && cast.includes(id)
const head = (p, cls='') => picture(p.id)
  ? '<img src="/art/'+p.id+'.png" alt="'+esc(p.name)+'" class="'+cls+'">'
  : '<span class="avatar" aria-hidden="true">'+esc(p.name[0])+'</span>'
function planet(b, cls='') {
  return planets.includes(b.id)?'<img class="'+cls+'" src="/art/'+b.id+'.png" alt="">':''
}
function info(value) {
  clearTimeout(timer)
  notice.hidden=false
  notice.textContent=value
  timer=setTimeout(()=>{notice.hidden=true},5200)
}
async function api(op,action,args={}) {
  const res=await fetch('/api',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({op,action,reader:slot,requestId:crypto.randomUUID(),...scope(),...args})})
  const value=await res.json()
  if (!res.ok) throw Object.assign(new Error(value.error||'다시 시도해 주세요.'),{conflict:res.status===409})
  return value
}
async function act(fn) {
  if(waiting) return
  waiting=true
  main.setAttribute('aria-busy','true')
  try{await fn()}catch(err){
    info(err.message)
    if(!main.firstChild || err.conflict) {
      main.innerHTML='<div class="stack"><p>'+esc(err.message)+'</p><a class="pill" href="'+esc(location.pathname+location.search)+'">다시 열기</a><a href="/">서재로 돌아가기</a></div>'
    }
  }finally{waiting=false; main.removeAttribute('aria-busy')}
}
function library(){
  main.innerHTML='<div class="shelf-title"><div class="row"><span class="brand">CLASSIVERSE</span>'+
    '<select aria-label="책갈피" class="picker">'+slots.map((id,i)=>'<option value="'+id+'" '+(slot===id?'selected':'')+'>책갈피 '+(i+1)+'</option>').join('')+'</select></div>'+
    '<br><h1>'+(chatMode?'누구와 이야기할까요?':'오늘은 어떤 세계로 떠날까요?')+'</h1></div>'+
    '<div class="library">'+books.map(b=>'<a class="book" href="'+esc(url(home,{work:b.id}))+'">'+planet(b)+
      '<small>'+esc(b.author)+'　/　'+b.chapters.length+'화</small><h2>'+esc(b.title)+'</h2>'+
      '<small>'+b.chapters.filter(c=>c.done).length+'화 완독</small><span class="more">↗</span></a>').join('')+'</div>'+footer()
  main.querySelector('select').onchange=e=>{localStorage.setItem('cv-reader',e.target.value);location.reload()}
}
function chapters() {
  const rows=book.chapters.map((c,i)=>{
    const available=chatMode ? i===0||c.done : c.unlocked
    const status=!available?'잠김':chatMode?(c.done?'완독한 시점':'첫 만남'):Object.values(c.states).some(s=>s.reading)?'이어서':c.done?'완독':'읽기'
    const content='<span class="number">'+String(i+1).padStart(2,'0')+'</span><span><strong>'+esc(c.title)+'</strong>'+
      (available?'<small>'+esc(c.summary)+'</small>':'')+'</span><small>'+status+'</small>'
    return available?'<a class="chapter" href="'+esc(route(home,c.id))+'">'+content+'</a>':'<div class="chapter quiet">'+content+'</div>'
  }).join('')
  main.innerHTML=nav(home,chatMode?'캐릭터 대화':'작품 소개')+'<div class="stack">'+planet(book,'cover')+
    '<div><small>'+esc(book.author)+'</small><h1>'+esc(book.title)+'</h1></div><p>'+esc(book.synopsis)+'</p>'+
    '<small>'+(chatMode?'첫 만남에서는 가볍게 인사를 나눕니다. 회차를 마치면 그때 만난 인물과 장면을 돌아볼 수 있습니다.':'한 인물의 이야기를 끝까지 읽으면 다음 회차가 열립니다.')+'</small><div>'+rows+'</div></div>'+footer()
}
function people(){
  const rows=book.actors.filter(a=>chapter.actors.includes(a.id)).map(a=>{
    const state=chapter.states[a.id]
    if(chatMode&&!state.done&&book.chapters[0]!==chapter) return ''
    const status=chatMode?(state.done?'이 회차의 대화':'첫 만남'):(state.reading?'이어서 읽기':state.done?'완독 기록':'처음 읽기')
    return '<a class="person" href="'+esc(route(home,chapter.id,a.id))+'">'+head(a)+
      '<span>'+esc(a.name)+'<small>'+status+'　·　친밀도 '+a.trust+'</small></span><span class="arrow">›</span></a>'
  }).join('')
  main.innerHTML=nav(route(home),esc(book.title))+'<div class="stack"><div><small>'+
    (book.chapters.indexOf(chapter)+1)+'화　'+esc(chapter.title)+'</small><h1>'+
    (chatMode?'누구와 대화할까요?':'누구의 시점으로 이야기를 볼까요?')+
    '</h1></div><div class="people">'+(rows||'<p>이 회차를 먼저 읽어 주세요.</p>')+'</div></div>'
}
function stage(){
  if(!picture(actor.id)) return planet(book) || head(actor)
  const poster='/art/'+actor.id+'.png'
  const movie=matchMedia('(prefers-reduced-motion: reduce)').matches?'':'<video loop autoplay muted playsinline preload="auto" poster="'+poster+
    '" aria-label="'+esc(actor.name)+'" src="/art/'+actor.id+'.mp4"></video>'
  return movie||head(actor)
}
function play(state) {
  const send=(action,args={})=>act(async()=>play(await api('story',action,{session:state.session,version:state.version,...args})))
  if(state.done) {
    const next=book.chapters[book.chapters.indexOf(chapter)+1]
    main.innerHTML=nav(route('/',chapter.id),esc(chapter.title))+'<section class="stack"><div class="stage">'+head(actor)+'</div>'+
      '<div class="complete"><h1>'+esc(actor.name)+'의 이야기를 마쳤어요</h1><p>이 회차에서 얻은 친밀도　+'+state.trust+
      '</p><p class="quiet">'+esc(state.picked.join('  /  '))+'</p><small>'+(state.revision?'승인 '+state.revision+'판':'기본 원고')+'</small></div>'+
      '<div class="choices">'+(next?'<a href="'+esc(route('/',next.id))+'">다음 회차 읽기</a>':'<a href="/">내 서재</a>')+
      '<a href="'+esc(route('/',chapter.id))+'">다른 시점으로 읽기</a><a href="'+esc(route('/chat',chapter.id,actor.id))+'">이 인물과 대화하기</a></div>'+
      '<button class="quiet" id="again">최신 원고로 다시 읽기</button></section>'
    main.querySelector('#again').onclick=()=>send('restart')
    return
  }
  // Keep the original movie playing between turns instead of seeking to frame zero.
  if(!main.querySelector('.read')) {
    main.innerHTML='<article class="read">'+nav(route('/',chapter.id),esc(book.title)+'<span class="who">'+esc(actor.name)+'</span>',
      '<button id="reset" class="tiny" aria-label="이 회차 다시 시작">처음</button>')+
      '<div class="scene" aria-live="polite"><h1>'+esc(chapter.title)+'</h1><div class="speech"></div></div>'+
      '<figure class="stage">'+stage()+'</figure><div class="choices"></div></article>'
    const movie=main.querySelector('video')
    if(movie){
      const fallback=()=>{if(movie.isConnected)movie.outerHTML=head(actor)}
      movie.onerror=fallback
      movie.muted=true
      movie.play().catch(fallback)
    }
  }
  main.querySelector('#reset').onclick=()=>{
    if(confirm('현재 진행 위치를 최신 원고 첫 장면으로 바꿀까요? 완독 기록은 새로 마칠 때 갱신됩니다.')) send('restart')
  }
  main.querySelector('.speech').textContent=state.text
  const buttons=main.querySelector('.choices')
  const labels=state.choices.length?state.choices:['이야기 마치기']
  buttons.replaceChildren(...labels.map((label,i)=>{
    const el=document.createElement('button')
    el.textContent=label
    el.onclick=()=>state.choices.length?send('next',{choice:i}):send('finish')
    return el
  }))
  window.scrollTo(0,0)
}
function editionLabel(revision) {
  return revision ? '승인 원고 '+revision+'판' : '기본 원고'
}
function evidence(turn) {
  const e=turn.evidence
  if(!e) return ''
  const index=e.text.indexOf(turn.quote)
  if(index<0 || !turn.quote) return ''
  return '<details class="evidence"><summary>'+esc(editionLabel(e.revision))+' · '+
    (e.kind==='대사'?'읽은 장면 ':'내가 고른 선택 ')+esc(e.position)+'</summary><p>'+
    esc(e.text.slice(0,index))+'<mark>'+esc(turn.quote)+'</mark>'+
    esc(e.text.slice(index+turn.quote.length))+'</p></details>'
}
function room(state, draft='') {
  main.innerHTML='<div class="room">'+nav(route('/chat',chapter.id),esc(actor.name)+'<br><small>'+
    (state.completed?esc(chapter.title):'첫 만남')+'</small>','<button class="tiny" id="clear">지우기</button>')+
    '<div class="thread" role="log">'+head(actor)+'<div class="intro">'+
    (state.completed?'내가 읽은 장면과 선택을 기억해요.':'첫 인사를 건네 보세요.')+
    '<br>대화는 독서 진행과 친밀도에 영향을 주지 않아요.'+
    (state.completed?'<button type="button" id="replay" aria-expanded="false" aria-controls="path">읽은 경로 다시 보기</button>':'')+
    '</div><div id="path" hidden></div>'+
    state.turns.map(t=>'<div class="bubble mine">'+esc(t.q)+'</div><div class="bubble">'+esc(t.answer)+'</div><small>'+
      esc(t.source)+'</small>'+evidence(t)).join('')+'</div><div class="feedback" role="status">'+esc(state.notice)+'</div>'+
    '<form class="composer"><input required autocomplete="off" maxlength="200" aria-label="캐릭터에게 보내는 말" placeholder="한마디 건네기"><button>보내기</button></form></div>'
  const input=main.querySelector('input'),thread=main.querySelector('.thread')
  input.value=draft
  thread.scrollTop=thread.scrollHeight
  const base={version:state.version,anchor:state.anchor}
  const replay=main.querySelector('#replay'),path=main.querySelector('#path')
  if(replay) replay.onclick=()=>act(async()=>{
    if(path.hidden) {
      const result=await api('persona','route',base)
      const list=items=>'<ol>'+items.map(item=>'<li>'+esc(item)+'</li>').join('')+'</ol>'
      path.innerHTML='<strong>'+esc(editionLabel(result.revision))+' · 읽은 장면</strong>'+list(result.lines)+
        (result.choices.length?'<strong>내가 고른 선택</strong>'+list(result.choices):'')
    }
    path.hidden=!path.hidden
    replay.textContent=path.hidden?'읽은 경로 다시 보기':'경로 접기'
    replay.setAttribute('aria-expanded',String(!path.hidden))
  })
  main.querySelector('#clear').onclick=()=>{
    if(confirm('이 책갈피의 현재 대화 기록을 지울까요?'))act(async()=>room(await api('persona','clear',base)))
  }
  main.querySelector('form').onsubmit=e=>{
    e.preventDefault()
    const q=input.value.trim()
    if(!q) return
    act(async()=>{
      main.querySelector('.feedback').textContent='대답을 기다리는 중입니다.'
      input.readOnly=true
      try{
        const reply=await api('persona','ask',{...base,q})
        room(reply,reply.notice?q:'')
        main.querySelector('input').focus({preventScroll:true})
      }finally{
        input.readOnly=false
        if(input.isConnected) main.querySelector('.feedback').textContent=''
      }
    })
  }
}
act(async()=>{
  books=(await api('story','shelf')).books
  book=books.find(b=>b.id===params.get('work'))
  if(!book) return library()
  chapter=book.chapters.find(c=>c.id===params.get('chapter'))
  if(!chapter||!chapter.unlocked) return chapters()
  actor=book.actors.find(a=>a.id===params.get('actor')&&chapter.actors.includes(a.id))
  if(!actor) return people()
  if(chatMode) room(await api('persona','history'))
  else play(await api('story','read'))
})
window.addEventListener('pageshow',e=>{if(e.persisted) location.reload()})
