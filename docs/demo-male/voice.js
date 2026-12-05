/* v3 Expressive vs v4.2 Baseline interactive A/B webtoon voice player (file:/// & HTTP compatible) */
(() => {
  const INLINE_MANIFESTS = {"v3": {"version": "EXPRESSIVE-1-LM-ONLY-LORA-V3-AUTOQA", "label": "Expressive 1 (LM-Only LoRA v3 + Auto-QA)", "lines": {"n01": {"status": "ready", "url": "./assets/audio_v3/n01.wav", "speaker": "한서진", "scene_emotion": "narration", "lora_tag": "(male, neutral)", "f0_hz": 115.7, "ckpt": "V3_S400", "scale": 0.85}, "n05": {"status": "ready", "url": "./assets/audio_v3/n05.wav", "speaker": "한서진", "scene_emotion": "narration", "lora_tag": "(male, neutral)", "f0_hz": 110.3, "ckpt": "V3_S400", "scale": 0.85}, "01-01": {"status": "ready", "url": "./assets/audio_v3/01-01.wav", "speaker": "한서진", "scene_emotion": "confused", "lora_tag": "(male, sad)", "f0_hz": 116.2, "ckpt": "V3_S400", "scale": 0.75}, "n02": {"status": "ready", "url": "./assets/audio_v3/n02.wav", "speaker": "한서진", "scene_emotion": "narration", "lora_tag": "(male, neutral)", "f0_hz": 125.2, "ckpt": "V3_S400", "scale": 0.85}, "02-01": {"status": "ready", "url": "./assets/audio_v3/02-01.wav", "speaker": "한서진", "scene_emotion": "surprised", "lora_tag": "(male, sad)", "f0_hz": 115.7, "ckpt": "V3_S400", "scale": 0.7}, "04-01": {"status": "ready", "url": "./assets/audio_v3/04-01.wav", "speaker": "백도현", "scene_emotion": "confident", "lora_tag": "(male, neutral)", "f0_hz": 107.1, "ckpt": "V3_S600", "scale": 0.7}, "05-01": {"status": "ready", "url": "./assets/audio_v3/05-01.wav", "speaker": "한서진", "scene_emotion": "wary", "lora_tag": "(male, neutral)", "f0_hz": 151.9, "ckpt": "V3_S400", "scale": 0.75}, "06-01": {"status": "ready", "url": "./assets/audio_v3/06-01.wav", "speaker": "백도현", "scene_emotion": "controlled", "lora_tag": "(male, neutral)", "f0_hz": 88.1, "ckpt": "V3_S600", "scale": 0.7}, "07-01": {"status": "ready", "url": "./assets/audio_v3/07-01.wav", "speaker": "백도현", "scene_emotion": "persuasive", "lora_tag": "(male, neutral)", "f0_hz": 110.6, "ckpt": "V3_S600", "scale": 0.7}, "08-01": {"status": "ready", "url": "./assets/audio_v3/08-01.wav", "speaker": "한서진", "scene_emotion": "indifferent", "lora_tag": "(male, neutral)", "f0_hz": 144.1, "ckpt": "V3_S400", "scale": 0.8}, "09-01": {"status": "ready", "url": "./assets/audio_v3/09-01.wav", "speaker": "백도현", "scene_emotion": "threatening", "lora_tag": "(male, angry)", "f0_hz": 130.1, "ckpt": "V3_S600", "scale": 0.7}, "10-01": {"status": "ready", "url": "./assets/audio_v3/10-01.wav", "speaker": "백도현", "scene_emotion": "shocked", "lora_tag": "(male, angry)", "f0_hz": 125.3, "ckpt": "V3_S600", "scale": 0.7}, "11-01": {"status": "ready", "url": "./assets/audio_v3/11-01.wav", "speaker": "한서진", "scene_emotion": "discovery", "lora_tag": "(male, happy)", "f0_hz": 131.9, "ckpt": "V3_S600", "scale": 0.5}, "n03": {"status": "ready", "url": "./assets/audio_v3/n03.wav", "speaker": "한서진", "scene_emotion": "narration", "lora_tag": "(male, neutral)", "f0_hz": 105.7, "ckpt": "V3_S400", "scale": 0.85}, "12-01": {"status": "ready", "url": "./assets/audio_v3/12-01.wav", "speaker": "한서진", "scene_emotion": "curious", "lora_tag": "(male, happy)", "f0_hz": 137.9, "ckpt": "V3_S600", "scale": 0.5}, "13-01": {"status": "ready", "url": "./assets/audio_v3/13-01.wav", "speaker": "백도현", "scene_emotion": "panicked", "lora_tag": "(male, angry)", "f0_hz": 158.4, "ckpt": "V3_S600", "scale": 0.7}, "14-01": {"status": "ready", "url": "./assets/audio_v3/14-01.wav", "speaker": "한서진", "scene_emotion": "cold", "lora_tag": "(male, angry)", "f0_hz": 125.5, "ckpt": "V3_S400", "scale": 0.8}, "n04": {"status": "ready", "url": "./assets/audio_v3/n04.wav", "speaker": "한서진", "scene_emotion": "narration", "lora_tag": "(male, neutral)", "f0_hz": 112.1, "ckpt": "V3_S400", "scale": 0.85}, "15-01": {"status": "ready", "url": "./assets/audio_v3/15-01.wav", "speaker": "한서진", "scene_emotion": "ominous", "lora_tag": "(male, neutral)", "f0_hz": 105.0, "ckpt": "V3_S400", "scale": 0.8}, "15-02": {"status": "ready", "url": "./assets/audio_v3/15-02.wav", "speaker": "한서진", "scene_emotion": "ominous", "lora_tag": "(male, angry)", "f0_hz": 113.7, "ckpt": "V3_S400", "scale": 0.5}}}, "v42": {"version": "EXP-V42-COMBINED-001", "label": "v4.2 Baseline (기존 버전)", "lines": {"n01": {"status": "ready", "url": "./assets/audio_v42/n01.wav", "speaker": "한서진", "scene_emotion": "narration"}, "n05": {"status": "ready", "url": "./assets/audio_v42/n05.wav", "speaker": "한서진", "scene_emotion": "narration"}, "01-01": {"status": "ready", "url": "./assets/audio_v42/01-01.wav", "speaker": "한서진", "scene_emotion": "confused"}, "n02": {"status": "ready", "url": "./assets/audio_v42/n02.wav", "speaker": "한서진", "scene_emotion": "narration"}, "02-01": {"status": "ready", "url": "./assets/audio_v42/02-01.wav", "speaker": "한서진", "scene_emotion": "surprised"}, "04-01": {"status": "ready", "url": "./assets/audio_v42/04-01.wav", "speaker": "백도현", "scene_emotion": "confident"}, "05-01": {"status": "ready", "url": "./assets/audio_v42/05-01.wav", "speaker": "한서진", "scene_emotion": "wary"}, "06-01": {"status": "ready", "url": "./assets/audio_v42/06-01.wav", "speaker": "백도현", "scene_emotion": "controlled"}, "07-01": {"status": "ready", "url": "./assets/audio_v42/07-01.wav", "speaker": "백도현", "scene_emotion": "persuasive"}, "08-01": {"status": "ready", "url": "./assets/audio_v42/08-01.wav", "speaker": "한서진", "scene_emotion": "indifferent"}, "09-01": {"status": "ready", "url": "./assets/audio_v42/09-01.wav", "speaker": "백도현", "scene_emotion": "threatening"}, "10-01": {"status": "ready", "url": "./assets/audio_v42/10-01.wav", "speaker": "백도현", "scene_emotion": "shocked"}, "11-01": {"status": "ready", "url": "./assets/audio_v42/11-01.wav", "speaker": "한서진", "scene_emotion": "discovery"}, "n03": {"status": "ready", "url": "./assets/audio_v42/n03.wav", "speaker": "한서진", "scene_emotion": "narration"}, "12-01": {"status": "ready", "url": "./assets/audio_v42/12-01.wav", "speaker": "한서진", "scene_emotion": "curious"}, "13-01": {"status": "ready", "url": "./assets/audio_v42/13-01.wav", "speaker": "백도현", "scene_emotion": "panicked"}, "14-01": {"status": "ready", "url": "./assets/audio_v42/14-01.wav", "speaker": "한서진", "scene_emotion": "cold"}, "n04": {"status": "ready", "url": "./assets/audio_v42/n04.wav", "speaker": "한서진", "scene_emotion": "narration"}, "15-01": {"status": "ready", "url": "./assets/audio_v42/15-01.wav", "speaker": "한서진", "scene_emotion": "ominous"}, "15-02": {"status": "ready", "url": "./assets/audio_v42/15-02.wav", "speaker": "한서진", "scene_emotion": "ominous"}}}};
  const toggle=document.querySelector('#voiceToggle'),bar=document.querySelector('#voiceControls'),pause=document.querySelector('#voicePause'),replay=document.querySelector('#voiceReplay'),volume=document.querySelector('#voiceVolume'),status=document.querySelector('#voiceStatus'),version=document.querySelector('#voiceVersion');
  const panels=[...document.querySelectorAll('.panel')], episode=window.webtoonEpisode, visited=new Set();
  let assets=null, enabled=false, currentPanel=null, activeLine=null, currentAudio=null, token=0, timer=null, noticeTimer=null, paused=false;
  const lineMap=new Map(episode.flatMap(p=>p.lines.map(l=>[l.id,l])));

  function announce(msg,delay=3500){clearTimeout(noticeTimer);status.textContent=msg;status.hidden=false;if(delay)noticeTimer=setTimeout(()=>status.hidden=true,delay)}
  function stop(){token++;if(currentAudio){currentAudio.pause();currentAudio=null}document.querySelectorAll('.dialogue.is-speaking').forEach(e=>e.classList.remove('is-speaking'));paused=false;pause.textContent='일시정지';}
  function pickPanel(){let best=null,bestScore=Infinity;const center=innerHeight*.52;for(const el of panels){const r=el.getBoundingClientRect();if(r.bottom<innerHeight*.22||r.top>innerHeight*.78)continue;const score=Math.abs(Math.min(Math.max(center,r.top),r.bottom)-center);if(score<bestScore){best=el;bestScore=score}}return best}
  function panelData(el){return episode.find(p=>String(p.id)===String(el?.dataset.cut))}

  function playLine(id,run,queue,idx){
    if(!enabled||run!==token)return;
    const entry=assets?.lines?.[id],line=lineMap.get(id);
    activeLine=id;
    if(!entry||entry.status!=='ready'||!entry.url){
      announce(`${line?.speaker||''} 대사 음성이 준비되지 않았습니다.`);
      if(idx+1<queue.length)playLine(queue[idx+1],run,queue,idx+1);
      return;
    }
    const a=new Audio(entry.url);currentAudio=a;a.volume=Number(volume.value);
    const bubble=document.querySelector(`[data-line-id="${id}"]`);
    const tagInfo = entry.lora_tag ? ` · ${entry.scene_emotion} → ${entry.lora_tag} (${entry.f0_hz}Hz)` : ` · ${entry.scene_emotion || ''}`;
    const verLabel = version.value === 'v3' ? 'Expressive 1' : 'v4.2 Baseline';
    a.onended=()=>{
      if(run!==token)return;
      bubble?.classList.remove('is-speaking');currentAudio=null;
      if(idx+1<queue.length)playLine(queue[idx+1],run,queue,idx+1);
      else{paused=false;pause.textContent='재생'}
    };
    a.onerror=()=>{
      if(run!==token)return;
      bubble?.classList.remove('is-speaking');currentAudio=null;
      announce('음성 파일을 불러오지 못했습니다.');
      if(idx+1<queue.length)playLine(queue[idx+1],run,queue,idx+1);
    };
    a.play().then(()=>{
      if(run!==token){a.pause();return}
      bubble?.classList.add('is-speaking');paused=false;pause.textContent='일시정지';
      announce(`[${verLabel}] ${line?.speaker||''}${tagInfo}`, 3000);
    }).catch(()=>{
      if(run!==token)return;
      currentAudio=null;paused=true;pause.textContent='재생';
      announce('브라우저 자동재생이 차단되었습니다. 말풍선이나 재생 버튼을 눌러주세요.',0);
    });
  }

  function startPanel(el,manual=false,startLineId=null){
    const panel=panelData(el);if(!panel||!panel.lines.length)return;
    stop();currentPanel=el;const ids=panel.lines.map(l=>l.id);
    let start=0;
    if(startLineId && ids.includes(startLineId)) start=ids.indexOf(startLineId);
    else if(manual && activeLine && ids.includes(activeLine)) start=ids.indexOf(activeLine);
    visited.add(panel.id);
    playLine(ids[start],token,startLineId?[ids[start]]:(manual?[ids[start]]:ids),0);
  }

  function sync(){
    if(!enabled||!assets)return;
    const target=pickPanel();
    if(target!==currentPanel){
      stop();currentPanel=target;activeLine=null;
      if(target){const p=panelData(target);if(p?.lines.length&&!visited.has(p.id))startPanel(target)}
    }
  }
  function onScroll(){if(!enabled)return;const target=pickPanel();if(target!==currentPanel&&currentAudio)stop();clearTimeout(timer);timer=setTimeout(sync,320)}

  // Allow direct click on any speech bubble for instant A/B auditioning!
  document.querySelectorAll('.dialogue').forEach(bubble => {
    bubble.title = '클릭하여 이 대사 재생';
    bubble.addEventListener('click', () => {
      if(!enabled){
        enabled=true;toggle.setAttribute('aria-pressed','true');toggle.textContent='AI 더빙 끄기';bar.hidden=false;
      }
      const panelEl = bubble.closest('.panel');
      startPanel(panelEl, true, bubble.dataset.lineId);
    });
  });

  toggle.addEventListener('click',()=>{
    enabled=!enabled;toggle.setAttribute('aria-pressed',String(enabled));
    toggle.textContent=enabled?'AI 더빙 끄기':'AI 더빙 켜기';bar.hidden=!enabled;
    if(!enabled){clearTimeout(timer);stop();currentPanel=null;announce('AI 더빙을 껐습니다.');return}
    announce(`AI 더빙 켜짐 (${version.options[version.selectedIndex].text})`);
    sync();
  });
  document.querySelector('#voiceOff').addEventListener('click',()=>toggle.click());
  pause.addEventListener('click',()=>{
    if(!enabled)return;
    if(currentAudio){
      if(currentAudio.paused){currentAudio.play().then(()=>{paused=false;pause.textContent='일시정지'}).catch(()=>announce('재생을 시작하지 못했습니다.'))}
      else{currentAudio.pause();paused=true;pause.textContent='재생'}
    }else if(currentPanel){startPanel(currentPanel,true)}
    else announce('먼저 대사가 있는 컷으로 이동하거나 말풍선을 클릭해 주세요.');
  });
  replay.addEventListener('click',()=>{if(!enabled)return;const target=pickPanel()||currentPanel;if(target)startPanel(target,true);else announce('먼저 대사가 있는 컷으로 이동해 주세요.')});
  volume.addEventListener('input',()=>{if(currentAudio)currentAudio.volume=Number(volume.value)});
  addEventListener('scroll',onScroll,{passive:true});addEventListener('resize',onScroll);
  document.addEventListener('visibilitychange',()=>{if(document.hidden&&enabled){stop();announce('화면을 떠나 음성을 멈췄습니다. 다시 듣기를 눌러 주세요.')}});
  addEventListener('pagehide',stop);

  function loadAssets(isUserSwitch=false){
    const ver = version.value || 'v3';
    const prevPanel = currentPanel;
    const prevLine = activeLine;
    stop();visited.clear();
    assets = INLINE_MANIFESTS[ver] || INLINE_MANIFESTS.v3;
    if(isUserSwitch){
      announce(`더빙 버전 전환: ${assets.label}`);
      if(enabled && prevPanel){ startPanel(prevPanel, true, prevLine); }
      else if(enabled){ sync(); }
    }
  }
  version.addEventListener('change',()=>loadAssets(true));
  loadAssets(false);
})();
