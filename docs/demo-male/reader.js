/* Original episode metadata. Each line is addressable for later generated audio. */
const episode = [
  {id:1,emotion:'confused',lines:[{id:'01-01',speaker:'한서진',kind:'thought',text:'대체… 내 몸에 무슨 일이 일어난 거지?',x:54,y:76,w:39}],sfx:[{text:'지지직—',x:58,y:55}]},
  {id:2,emotion:'surprised',lines:[{id:'02-01',speaker:'한서진',text:'내가 한 건가?',x:7,y:76,w:33}],sfx:[]},
  {id:3,emotion:'suspense',lines:[],sfx:[{text:'또각… 또각…',x:13,y:76}]},
  {id:4,emotion:'confident',lines:[{id:'04-01',speaker:'백도현',text:'드디어 찾았군.',x:6,y:72,w:35}],sfx:[]},
  {id:5,emotion:'wary',lines:[{id:'05-01',speaker:'한서진',text:'누구십니까?',x:57,y:74,w:34}],sfx:[]},
  {id:6,emotion:'controlled',lines:[{id:'06-01',speaker:'백도현',text:'나는 너 같은 사람들을 모으고 있다. 세상이 감당하지 못하는 힘을 가진 사람들.',x:6,y:72,w:56}],sfx:[]},
  {id:7,emotion:'persuasive',lines:[{id:'07-01',speaker:'백도현',text:'우리 조직에 들어와라. 네가 가진 힘의 정체를 알려주지.',x:6,y:71,w:51}],sfx:[]},
  {id:8,emotion:'indifferent',lines:[{id:'08-01',speaker:'한서진',text:'싫다면요?',x:56,y:73,w:33}],sfx:[]},
  {id:9,emotion:'threatening',lines:[{id:'09-01',speaker:'백도현',text:'선택권이 있다고 생각하나?',x:6,y:72,w:44}],sfx:[{text:'쿠구구궁!',x:54,y:53,gold:true}]},
  {id:10,emotion:'shocked',lines:[{id:'10-01',speaker:'백도현',kind:'thought',text:'뭐지? 내 중력이 통하지 않아?',x:6,y:73,w:43}],sfx:[]},
  {id:11,emotion:'discovery',lines:[{id:'11-01',speaker:'한서진',kind:'thought',text:'힘의 방향과 구조가… 전부 보여.',x:51,y:74,w:42}],sfx:[]},
  {id:12,emotion:'curious',lines:[{id:'12-01',speaker:'한서진',text:'이런 식으로 사용하는 건가?',x:55,y:73,w:39}],sfx:[{text:'우우우웅—',x:9,y:53}]},
  {id:13,emotion:'panicked',lines:[{id:'13-01',speaker:'백도현',text:'말도 안 돼… 내 능력을 복제했다고?',x:6,y:71,w:49}],sfx:[{text:'쾅!',x:69,y:53,gold:true}]},
  {id:14,emotion:'cold',lines:[{id:'14-01',speaker:'한서진',text:'이제 제가 질문해도 되겠습니까?',x:53,y:74,w:42}],sfx:[]},
  {id:15,emotion:'ominous',lines:[{id:'15-01',speaker:'한서진',text:'당신이 모았다는 초능력자들.',x:6,y:67,w:52},{id:'15-02',speaker:'한서진',text:'전부 얼마나 강하죠?',x:46,y:84,w:46}],sfx:[]}
];

// Voice pipeline integration point: use id, speaker, emotion and text; attach an audio URL later.
episode.splice(episode.findIndex(p=>p.id===1)+0,0,{id:'n01',image:'./assets/panels/narration-original.png',emotion:'narration',lines:[{id:'n01',speaker:'한서진',kind:'narration',text:"나는 그날도 평범한 하루가 끝날 거라고 생각했다.",x:10,y:12,w:80}],sfx:[]});
episode.splice(episode.findIndex(p=>p.id===1)+1,0,{id:'n02',image:'./assets/panels/narration-original.png',emotion:'narration',lines:[{id:'n02',speaker:'한서진',kind:'narration',text:"하지만 지금 내 손에는 설명할 수 없는 힘이 흐르고 있었다.",x:10,y:12,w:80}],sfx:[]});
episode.splice(episode.findIndex(p=>p.id===11)+1,0,{id:'n03',image:'./assets/panels/narration-original.png',emotion:'narration',lines:[{id:'n03',speaker:'한서진',kind:'narration',text:"그 순간 나는 알았다. 이 힘은 남의 능력을 이해하고 다시 바꿀 수 있다는 것을.",x:10,y:12,w:80}],sfx:[]});
episode.splice(episode.findIndex(p=>p.id===14)+1,0,{id:'n04',image:'./assets/panels/narration-original.png',emotion:'narration',lines:[{id:'n04',speaker:'한서진',kind:'narration',text:"나는 그가 모은 사람들이 어떤 힘을 지녔는지 직접 확인하고 싶었다.",x:10,y:12,w:80}],sfx:[]});
episode.splice(episode.findIndex(p=>p.id==='n01')+1,0,{id:'n05',image:'./assets/panels/narration-original.png',emotion:'narration',lines:[{id:'n05',speaker:'한서진',kind:'narration',text:"나는 그날 저녁도 평소처럼 교실에 홀로 남아 있었다. 창밖에는 비가 내렸고, 복도에서는 아무 소리도 들리지 않았다. 모든 것이 익숙해 보였다. 내 손끝에서 낯선 빛이 피어나기 전까지는, 내게 그런 힘이 생길 거라고는 상상조차 하지 못했다.",x:8,y:9,w:84}],sfx:[]});
window.webtoonEpisode = episode;
const comic = document.querySelector('#comic');
const make = (name, className, text) => { const el=document.createElement(name); if(className)el.className=className; if(text)el.textContent=text; return el; };
episode.forEach((panel, i) => {
  const section=make('section','panel'); section.id=`cut-${String(panel.id).padStart(2,'0')}`; section.dataset.cut=panel.id; section.dataset.emotion=panel.emotion;
  const img=make('img'); img.src=panel.image||`./assets/panels/${String(panel.id).padStart(2,'0')}.jpg`; img.alt=`${String(panel.id).padStart(2,'0')}컷 그림`; img.loading=i<2?'eager':'lazy'; img.decoding='async';
  section.append(img);
  panel.lines.forEach(line=>{const bubble=make('div',`dialogue ${line.kind||''} ${line.x>45?'right':''}`); bubble.dataset.lineId=line.id; bubble.dataset.speaker=line.speaker; bubble.dataset.emotion=panel.emotion; bubble.style.setProperty('--x',`${line.x}%`);bubble.style.setProperty('--y',`${line.y}%`);bubble.style.setProperty('--w',`${line.w}%`);if(line.kind==='narration'){bubble.append(make('p','',line.text))}else{bubble.append(make('span','speaker',line.speaker+(line.kind==='thought'?' · 독백':'')),make('p','',line.text))};section.append(bubble);});
  panel.sfx.forEach(effect=>{const el=make('span',`sfx ${effect.gold?'gold':''}`,effect.text);el.style.setProperty('--x',`${effect.x}%`);el.style.setProperty('--y',`${effect.y}%`);section.append(el);});
  comic.append(section);
  if(i<episode.length-1)comic.append(make('div','panel-gap'));
});

const transcript=document.querySelector('#transcript');
transcript.append(make('h2','', '1화 대사'));
const list=make('ol');
episode.forEach(panel=>panel.lines.forEach(line=>{const item=make('li');const label=make('b','',`${String(panel.id).padStart(2,'0')}컷 · ${line.speaker}${line.kind==='thought'?' (독백)':''} — `);item.append(label,document.createTextNode(line.text));list.append(item);}));
transcript.append(list);
document.querySelector('#toggleTranscript').addEventListener('click',event=>{const open=transcript.hidden;transcript.hidden=!open;event.currentTarget.setAttribute('aria-expanded',String(open));event.currentTarget.textContent=open?'대사 닫기':'대사 모아보기';if(open)transcript.scrollIntoView({behavior:'smooth'});});
document.querySelector('#toTop').addEventListener('click',()=>window.scrollTo({top:0,behavior:'smooth'}));
document.querySelector('#readerMode').addEventListener('click',event=>{document.body.classList.toggle('focus');const on=document.body.classList.contains('focus');event.currentTarget.setAttribute('aria-label',on?'집중 모드 끄기':'집중 모드 켜기');event.currentTarget.title=on?'집중 모드 끄기':'집중 모드';if(on)document.querySelector('#episode').scrollIntoView();});
const panels=[...document.querySelectorAll('.panel')]; let ticking=false;
function updateProgress(){ticking=false;const top=document.querySelector('#episode').getBoundingClientRect().top+scrollY;const bottom=document.querySelector('.end-card').getBoundingClientRect().bottom+scrollY;document.body.classList.toggle('in-episode',scrollY+innerHeight*.45>=top);const progress=Math.max(0,Math.min(1,(scrollY+innerHeight*.45-top)/(bottom-top)));document.querySelector('#railFill').style.height=`${progress*100}%`;document.querySelector('#mobileProgressFill').style.width=`${progress*100}%`;let current=1;const target=innerHeight*.46;for(const [index,panel] of panels.entries()){if(panel.getBoundingClientRect().top<=target)current=index+1;else break;}document.querySelector('#panelCount').textContent=`${String(current).padStart(2,'0')} / ${panels.length}`;document.body.dataset.currentCut=String(current).padStart(2,'0');}
addEventListener('scroll',()=>{if(!ticking){ticking=true;requestAnimationFrame(updateProgress)}},{passive:true});addEventListener('resize',updateProgress);updateProgress();


