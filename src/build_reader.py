"""Build self-contained offline HTML5 interactive webtoon reader (index.html) & A/B table (compare.html)."""
import json
from pathlib import Path


def build_interactive_pages(out_dir: Path, ocr: dict, cast: dict, rows: list, lora_version: str = "v4", has_v0: bool = True):
    dub_map, v0_map = {}, {}
    for r in rows:
        lid = r["line_id"]
        dub_map[lid] = {
            "url": f"./assets/audio_dub/{lid}.wav", "speaker": r["speaker"], "tag": r["tag"],
            "p50": r["dub_p50_hz"], "p90": r["dub_p90_hz"], "text": r["text"],
        }
        if has_v0:
            v0_map[lid] = {
                "url": f"./assets/audio_v0/{lid}.wav", "speaker": r["speaker"], "tag": "Baseline V0 (LoRA OFF)",
                "p50": r["v0_p50_hz"], "p90": "-", "text": r["text"],
            }
    data_json = json.dumps({"dub": dub_map, "v0": v0_map, "order": [r["line_id"] for r in rows]}, ensure_ascii=False)

    lines_by_panel = {}
    for r in rows:
        lines_by_panel.setdefault(r["panel"], []).append(r)

    panels_html = []
    for p in ocr["panels"]:
        pid = p["panel"]
        pills = [
            f'<button type="button" class="line-pill" data-id="{r["line_id"]}">'
            f'<span class="lp-meta"><b>{r["speaker"]}</b> · <code>{r["tag"]}</code></span>'
            f'<span class="lp-text">"{r["text"]}"</span></button>'
            for r in lines_by_panel.get(pid, [])
        ]
        tray = f'<div class="line-tray">{"".join(pills)}</div>' if pills else ""
        panels_html.append(f'<section class="panel-block"><div class="panel-tag">CUT {pid:02d}</div><img src="./{p["rel"]}" loading="{"eager" if pid<=3 else "lazy"}">{tray}</section>')

    ver_opts = f'<option value="dub" selected>Expressive ({lora_version.upper()} + Auto-QA)</option>'
    if has_v0:
        ver_opts += '<option value="v0">Baseline V0 (LoRA OFF)</option>'

    reader = f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Expressive Webtoon Dubbing Reader ({lora_version.upper()})</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;color:#e5e7eb;background:#0b0c0e;font-family:'Noto Sans KR','Malgun Gothic',sans-serif}}
header{{height:62px;position:sticky;top:0;z-index:20;background:#12141aeb;border-bottom:1px solid #ffffff16;backdrop-filter:blur(12px)}}
.bar{{max-width:1080px;height:100%;margin:auto;padding:0 18px;display:flex;align-items:center;justify-content:space-between;gap:12px}}
.logo{{font-weight:900;font-size:16px}}.logo span{{color:#00d564}}
.controls{{display:flex;align-items:center;gap:10px}}
.ver-sel{{background:#1b1e28;color:#f3f4f6;border:1px solid #353a4a;border-radius:6px;padding:6px 10px;font:700 12px inherit}}
.dub-btn{{background:#00d564;color:#052e16;border:none;border-radius:6px;padding:7px 14px;font:800 12px inherit;cursor:pointer}}
.dub-btn[aria-pressed="true"]{{background:#ef4444;color:#fff}}
.cmp-link{{border:1px solid #353a4a;color:#cbd5e1;border-radius:6px;padding:6px 10px;font-size:12px;font-weight:700;text-decoration:none}}
.comic{{max-width:740px;margin:24px auto 60px;padding:0 12px;display:flex;flex-direction:column;gap:14px}}
.panel-block{{background:#14161e;border:1px solid #242836;border-radius:10px;overflow:hidden;position:relative}}
.panel-tag{{position:absolute;top:10px;left:10px;background:#0b0c0ecc;color:#9ca3af;font-size:10px;font-weight:800;padding:3px 8px;border-radius:99px}}
.panel-block img{{width:100%;height:auto;display:block}}
.line-tray{{padding:10px 12px;display:flex;flex-direction:column;gap:8px;background:#10121a}}
.line-pill{{width:100%;text-align:left;background:#181c28;color:#f3f4f6;border:1px solid #2c3246;border-radius:8px;padding:10px 14px;cursor:pointer;display:flex;flex-direction:column;gap:4px}}
.line-pill:hover,.line-pill.is-speaking{{border-color:#00d564;background:#0f291e}}
.lp-meta{{font-size:11px;color:#9ca3af}}.lp-meta b{{color:#fbbf24}}.lp-meta code{{color:#6ee7b7;background:#0b0c0e;padding:1px 5px;border-radius:4px}}
.lp-text{{font-size:14px;font-weight:700}}
.toast{{position:fixed;left:50%;bottom:20px;transform:translateX(-50%);background:#0f291ef2;color:#ecfdf5;padding:10px 18px;border-radius:8px;font-size:12px;z-index:30}}
.toast[hidden]{{display:none}}
</style></head><body>
<header><div class="bar">
  <div class="logo">WEBTOON DUBBING <span>{lora_version.upper()}</span></div>
  <div class="controls">
    <a class="cmp-link" href="./compare.html" target="_blank">A/B 비교표 ↗</a>
    <select id="verSel" class="ver-sel">{ver_opts}</select>
    <button id="playAll" class="dub-btn" type="button" aria-pressed="false">▶ 전체 연속 재생</button>
  </div>
</div></header>
<article class="comic">{''.join(panels_html)}</article>
<div id="toast" class="toast" hidden></div>
<script>
const DATA={data_json}, ORDER=DATA.order;
const verSel=document.querySelector('#verSel'), playAllBtn=document.querySelector('#playAll'), toast=document.querySelector('#toast');
let curAudio=null, curTimer=null, tok=0, seq=false, lastId=null;
function showToast(m){{clearTimeout(curTimer);toast.textContent=m;toast.hidden=false;curTimer=setTimeout(()=>toast.hidden=true,3600);}}
function stopAll(){{tok++;seq=false;playAllBtn.setAttribute('aria-pressed','false');playAllBtn.textContent='▶ 전체 연속 재생';if(curAudio){{curAudio.pause();curAudio=null;}}document.querySelectorAll('.line-pill.is-speaking').forEach(e=>e.classList.remove('is-speaking'));}}
function playOne(id,onEnd){{const t=++tok;if(curAudio){{curAudio.pause();curAudio=null;}}document.querySelectorAll('.line-pill.is-speaking').forEach(e=>e.classList.remove('is-speaking'));const v=verSel.value,e=DATA[v][id];lastId=id;const el=document.querySelector(`.line-pill[data-id="${{id}}"]`);const a=new Audio(e.url);curAudio=a;el?.classList.add('is-speaking');showToast(`[${{v.toUpperCase()}}] ${{e.speaker}} · ${{e.tag}} (p50 ${{e.p50}}Hz / p90 ${{e.p90}}Hz)`);a.onended=()=>{{if(t!==tok)return;el?.classList.remove('is-speaking');curAudio=null;if(onEnd)onEnd();}};a.play().catch(()=>{{}});}}
document.querySelectorAll('.line-pill').forEach(el=>el.addEventListener('click',()=>{{seq=false;playAllBtn.setAttribute('aria-pressed','false');playAllBtn.textContent='▶ 전체 연속 재생';playOne(el.dataset.id,null);}}));
playAllBtn.addEventListener('click',()=>{{if(seq){{stopAll();return;}}seq=true;playAllBtn.setAttribute('aria-pressed','true');playAllBtn.textContent='⏹ 멈춤';let i=0;function nxt(){{if(!seq||i>=ORDER.length){{stopAll();return;}}const id=ORDER[i++];document.querySelector(`.line-pill[data-id="${{id}}"]`)?.scrollIntoView({{behavior:'smooth',block:'center'}});playOne(id,()=>setTimeout(nxt,450));}}nxt();}});
verSel.addEventListener('change',()=>{{if(lastId)playOne(lastId,null);}});
</script></body></html>"""
    (out_dir / "index.html").write_text(reader, encoding="utf-8")

    trs = []
    for r in rows:
        b = '<span class="ok">PASS</span>' if r["pass"] else '<span class="warn">BEST</span>'
        v0_td = f'<td><audio controls src="./assets/audio_v0/{r["line_id"]}.wav"></audio><div class="sub">F0: {r["v0_p50_hz"]}Hz</div></td>' if has_v0 else ""
        trs.append(
            f'<tr><td><b>{r["line_id"]}</b><br><span class="sub">CUT {r["panel"]:02d} · {r["speaker"]}</span></td>'
            f'<td>"{r["text"]}"<br><span class="sub"><code>{r["tag"]}</code></span></td>{v0_td}'
            f'<td><audio controls src="./assets/audio_dub/{r["line_id"]}.wav"></audio>'
            f'<div class="sub">p50: <b>{r["dub_p50_hz"]}Hz</b> · p90: <b>{r["dub_p90_hz"]}Hz</b> · {r["tries"]}회 · {b}</div></td></tr>'
        )
    v0_th = "<th>Baseline V0 (LoRA OFF)</th>" if has_v0 else ""
    comp = f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>A/B Comparison ({lora_version.upper()})</title>
<style>body{{font-family:'Noto Sans KR','Malgun Gothic',sans-serif;max-width:1320px;margin:24px auto;padding:0 16px;background:#0b0c0e;color:#e5e7eb}}
h1{{color:#00d564}}table{{width:100%;border-collapse:collapse;background:#14161e}}th,td{{border-bottom:1px solid #262936;padding:10px;text-align:left;font-size:13px}}
th{{background:#090a0d;color:#9ca3af}}.sub{{color:#9ca3af;font-size:11px;margin-top:4px}}code{{background:#0b0c0e;color:#6ee7b7;padding:2px 5px;border-radius:4px}}
audio{{width:240px;height:32px}}.ok{{background:#14532d;color:#86efac;padding:2px 6px;border-radius:4px;font-weight:700}}.warn{{background:#78350f;color:#fde68a;padding:2px 6px;border-radius:4px;font-weight:700}}
</style></head><body><h1>Webtoon Dubbing Comparison ({lora_version.upper()})</h1>
<table><thead><tr><th>컷·화자</th><th>대사 &amp; 태그</th>{v0_th}<th>Expressive ({lora_version.upper()} + p90 Auto-QA)</th></tr></thead>
<tbody>{''.join(trs)}</tbody></table></body></html>"""
    (out_dir / "compare.html").write_text(comp, encoding="utf-8")
