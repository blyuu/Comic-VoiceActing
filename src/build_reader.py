#!/usr/bin/env python3
"""
Build comic.naver.com-style offline HTML5 interactive webtoon reader (index.html),
A/B comparison table (compare.html), and optional single-file portable HTML (--standalone)
with all images and audio embedded for direct sharing (e.g. Google Drive).
"""
import argparse
import base64
import html as html_lib
import json
import mimetypes
from io import BytesIO
from pathlib import Path


def _encode_image_data_uri(img_path: Path, max_w: int = 860, quality: int = 86) -> str:
    try:
        from PIL import Image
        im = Image.open(img_path).convert("RGB")
        if im.width > max_w:
            h = int(round(im.height * (max_w / im.width)))
            im = im.resize((max_w, h), Image.LANCZOS)
        buf = BytesIO()
        im.save(buf, format="JPEG", quality=quality, optimize=True)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        return f"data:image/jpeg;base64,{b64}"
    except Exception:
        mime = mimetypes.guess_type(str(img_path))[0] or "image/png"
        b64 = base64.b64encode(img_path.read_bytes()).decode("ascii")
        return f"data:{mime};base64,{b64}"


def _encode_audio_data_uri(audio_path: Path) -> str:
    b64 = base64.b64encode(audio_path.read_bytes()).decode("ascii")
    return f"data:audio/wav;base64,{b64}"


def _esc(text: str) -> str:
    return html_lib.escape(str(text or ""), quote=True)


def _render_reader_html(
    out_dir: Path,
    ocr: dict,
    cast: dict,
    rows: list,
    lora_version: str = "v4",
    has_v0: bool = True,
    inline_assets: bool = False,
    title: str = "",
) -> str:
    panels = ocr.get("panels", [])
    n_cuts = len(panels)
    n_lines = len(rows)
    ep_title = title.strip() or f"AI 자동 더빙 웹툰 ({lora_version.upper()})"
    scene_summary = ocr.get("scene_summary", "")

    dub_label = f"LM-Only LoRA {lora_version.upper()} (최종)"
    v0_label = "Baseline V0 (LoRA OFF)"

    dub_map, v0_map = {}, {}
    for r in rows:
        lid = r["line_id"]
        dub_wav = out_dir / "assets" / "audio_dub" / f"{lid}.wav"
        dub_url = _encode_audio_data_uri(dub_wav) if (inline_assets and dub_wav.exists()) else f"./assets/audio_dub/{lid}.wav"
        dub_map[lid] = {
            "url": dub_url,
            "speaker": r["speaker"],
            "panel": r["panel"],
            "tag": r["tag"],
            "p50": r.get("dub_p50_hz"),
            "p90": r.get("dub_p90_hz"),
            "dur": r.get("dub_dur"),
            "pass": r.get("pass"),
            "text": r["text"],
        }
        if has_v0:
            v0_wav = out_dir / "assets" / "audio_v0" / f"{lid}.wav"
            v0_url = _encode_audio_data_uri(v0_wav) if (inline_assets and v0_wav.exists()) else f"./assets/audio_v0/{lid}.wav"
            v0_map[lid] = {
                "url": v0_url,
                "speaker": r["speaker"],
                "panel": r["panel"],
                "tag": v0_label,
                "p50": r.get("v0_p50_hz"),
                "p90": "-",
                "dur": "-",
                "pass": True,
                "text": r["text"],
            }

    data_json = json.dumps(
        {
            "dub": dub_map,
            "v0": v0_map,
            "order": [r["line_id"] for r in rows],
            "hasV0": bool(has_v0),
            "dubLabel": dub_label,
            "v0Label": v0_label,
        },
        ensure_ascii=False,
    )

    lines_by_panel = {}
    for r in rows:
        lines_by_panel.setdefault(r["panel"], []).append(r)

    thumb_src = ""
    panels_html = []
    for idx, p in enumerate(panels):
        pid = p["panel"]
        p_path = out_dir / p["rel"]
        img_src = _encode_image_data_uri(p_path) if (inline_assets and p_path.exists()) else f"./{p['rel']}"
        if idx == 0:
            thumb_src = img_src

        pills = []
        for r in lines_by_panel.get(pid, []):
            lid = r["line_id"]
            kind = r.get("kind", "speech")
            kind_cls = " is-narr" if kind in ("narration", "thought") else ""
            kind_lbl = " · 내레이션" if kind == "narration" else (" · 독백" if kind == "thought" else "")
            pills.append(
                f'<button type="button" class="nv-line-pill{kind_cls}" data-line-id="{_esc(lid)}" title="클릭하여 AI 음성 재생">'
                f'  <span class="nv-pill-head">'
                f'    <span class="nv-pill-left"><b>{_esc(r["speaker"])}{kind_lbl}</b><code>{_esc(r["tag"])}</code></span>'
                f'    <span class="audio-pill-icon" aria-hidden="true"><i></i><i></i><i></i></span>'
                f'  </span>'
                f'  <span class="nv-pill-text">"{_esc(r["text"])}"</span>'
                f'</button>'
            )
        tray = f'<div class="nv-line-tray">{"".join(pills)}</div>' if pills else ""
        panels_html.append(
            f'<section class="panel" id="cut-{pid:02d}" data-cut="{pid}">'
            f'  <span class="panel-cut-tag">CUT {pid:02d}</span>'
            f'  <img src="{img_src}" alt="CUT {pid:02d}" loading="{"eager" if idx < 3 else "lazy"}" decoding="async" />'
            f'  {tray}'
            f'</section>'
        )
        if idx < n_cuts - 1:
            panels_html.append('<div class="panel-gap"></div>')

    transcript_items = []
    for r in rows:
        lid = r["line_id"]
        transcript_items.append(
            f'<li class="nv-transcript-item" data-line-id="{_esc(lid)}">'
            f'  <span><b>[{_esc(lid)}] {_esc(r["speaker"])}</b>{_esc(r["text"])}</span>'
            f'  <span class="nv-transcript-tag">{_esc(r["tag"])} · {r.get("dub_p50_hz")}Hz</span>'
            f'</li>'
        )

    char_pills = []
    for cid, c in cast.items():
        char_pills.append(
            f'<span class="nv-char-chip"><b>{_esc(c.get("display_name", cid))}</b> '
            f'{_esc(c.get("gender", ""))} · F0 {c.get("ref_f0")}Hz</span>'
        )

    ver_opts_html = f'<option value="dub" selected>{_esc(dub_label)}</option>'
    ab_chips_html = f'<button type="button" class="nv-ab-chip active" data-ver="dub">{_esc(dub_label)}</button>'
    if has_v0:
        ver_opts_html += f'<option value="v0">{_esc(v0_label)}</option>'
        ab_chips_html += f'<button type="button" class="nv-ab-chip" data-ver="v0">{_esc(v0_label)}</button>'

    compare_btn_html = "" if inline_assets else '<a class="nv-btn-outline" href="./compare.html" target="_blank">A/B 비교표 ↗</a>'
    pass_cnt = sum(1 for r in rows if r.get("pass"))
    summary_note = _esc(scene_summary) if scene_summary else (
        f"총 {n_cuts}컷 · {n_lines}대사에 대해 24kHz 멀티모달 캐릭터 보이스 캐스팅과 "
        f"LM-Only LoRA {lora_version.upper()} 감정 음성 합성을 자동 적용한 결과입니다."
    )

    return f"""<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{_esc(ep_title)} — Webtoon AI 더빙 뷰어</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=DM+Sans:wght@500;700;800&family=JetBrains+Mono:wght@400;500;600&family=Noto+Sans+KR:wght@400;500;600;700;800;900&display=swap" rel="stylesheet" />
  <style>
    :root {{
      --naver-green: #00dc64;
      --naver-green-dark: #00b853;
      --naver-green-soft: #e9fbf0;
      --naver-green-border: #a9ebc3;
      --bg-page: #f5f6f8;
      --bg-white: #ffffff;
      --border: #ebebeb;
      --border-strong: #dadde2;
      --ink: #111111;
      --ink-2: #444444;
      --muted: #767676;
      --comic-w: 690px;
      --header-h: 56px;
      --font-sans: 'Noto Sans KR', -apple-system, BlinkMacSystemFont, 'Malgun Gothic', sans-serif;
      --font-en: 'DM Sans', 'Noto Sans KR', sans-serif;
      --font-mono: 'JetBrains Mono', ui-monospace, Consolas, monospace;
    }}
    * {{ box-sizing: border-box; }}
    html {{ scroll-behavior: smooth; }}
    body {{
      margin: 0; font-family: var(--font-sans); background: var(--bg-page); color: var(--ink);
      -webkit-font-smoothing: antialiased; padding-top: var(--header-h); padding-bottom: 96px; min-width: 320px;
    }}
    a {{ color: inherit; text-decoration: none; }}
    button, select {{ font: inherit; }}
    button {{ cursor: pointer; }}

    /* 1. STICKY COMIC.NAVER.COM TOP BAR */
    .nv-header {{
      position: fixed; top: 0; left: 0; right: 0; height: var(--header-h);
      background: rgba(255, 255, 255, 0.98); border-bottom: 1px solid var(--border);
      z-index: 60; transition: transform 0.22s ease;
    }}
    body.focus-mode .nv-header {{ transform: translateY(-100%); }}
    body.focus-mode .nv-header:hover {{ transform: translateY(0); }}
    .nv-header-inner {{
      max-width: 1200px; height: 100%; margin: 0 auto; padding: 0 18px;
      display: flex; align-items: center; justify-content: space-between; gap: 12px;
    }}
    .nv-left {{ display: flex; align-items: center; gap: 10px; min-width: 0; }}
    .nv-logo {{ display: inline-flex; align-items: center; gap: 6px; flex-shrink: 0; }}
    .nv-logo-mark {{
      display: inline-flex; align-items: center; justify-content: center; height: 26px; padding: 0 8px;
      border-radius: 5px; background: var(--naver-green); color: #fff;
      font-family: var(--font-en); font-weight: 800; font-size: 12px; letter-spacing: 0.02em;
    }}
    .nv-logo-sub {{ font-size: 13px; font-weight: 800; color: var(--ink); letter-spacing: -0.03em; }}
    .nv-sep {{ width: 1px; height: 15px; background: #dedede; flex-shrink: 0; }}
    .nv-ep-crumb {{ display: flex; align-items: baseline; gap: 6px; min-width: 0; overflow: hidden; }}
    .nv-series-name {{ font-size: 14px; font-weight: 800; color: var(--ink); white-space: nowrap; letter-spacing: -0.03em; }}
    .nv-ep-sub {{ font-size: 12.5px; font-weight: 500; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
    .nv-right {{ display: flex; align-items: center; gap: 8px; flex-shrink: 0; }}
    .nv-model-select {{
      height: 32px; padding: 0 10px; border: 1px solid var(--border-strong); border-radius: 6px;
      background: #fff; color: var(--ink); font-size: 12px; font-weight: 600; max-width: 230px; cursor: pointer;
    }}
    .nv-dub-toggle {{
      display: inline-flex; align-items: center; gap: 6px; height: 32px; padding: 0 12px;
      border-radius: 6px; border: 1px solid var(--naver-green-border); background: var(--naver-green-soft);
      color: #047a38; font-size: 12px; font-weight: 800; white-space: nowrap;
    }}
    .nv-dub-toggle[aria-pressed="true"] {{ background: var(--naver-green); border-color: var(--naver-green); color: #fff; }}
    .nv-dub-dot {{ width: 7px; height: 7px; border-radius: 50%; background: #047a38; }}
    .nv-dub-toggle[aria-pressed="true"] .nv-dub-dot {{ background: #fff; box-shadow: 0 0 0 3px rgba(255,255,255,0.35); }}
    .nv-progress-line {{ position: absolute; left: 0; right: 0; bottom: -1px; height: 2.5px; pointer-events: none; }}
    .nv-progress-fill {{ height: 100%; width: 0%; background: var(--naver-green); transition: width 0.08s linear; }}

    /* 2. EPISODE BANNER */
    .nv-ep-banner-wrap {{ background: var(--bg-white); border-bottom: 1px solid var(--border); }}
    .nv-ep-banner {{
      max-width: var(--comic-w); margin: 0 auto; padding: 20px 18px 16px;
      display: flex; align-items: center; gap: 16px;
    }}
    .nv-thumb {{ width: 74px; height: 74px; border-radius: 6px; overflow: hidden; border: 1px solid var(--border); flex-shrink: 0; background: #111; }}
    .nv-thumb img {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
    .nv-ep-meta {{ flex: 1; min-width: 0; }}
    .nv-ep-title-row {{ display: flex; align-items: center; gap: 7px; flex-wrap: wrap; margin-bottom: 4px; }}
    .nv-ep-title-row h1 {{ margin: 0; font-size: 19px; font-weight: 800; letter-spacing: -0.04em; }}
    .nv-badge-green {{
      display: inline-flex; align-items: center; font-size: 10.5px; font-weight: 800; padding: 2px 7px;
      border-radius: 4px; background: var(--naver-green-soft); color: #05823d; border: 1px solid var(--naver-green-border);
    }}
    .nv-ep-subline {{ font-size: 12.5px; color: var(--muted); margin: 0 0 6px; }}
    .nv-ep-hint {{ margin: 0; font-size: 12px; color: #555; line-height: 1.5; }}
    .nv-banner-cta {{ display: flex; flex-direction: column; gap: 6px; flex-shrink: 0; }}
    .nv-play-all-btn {{
      display: inline-flex; align-items: center; justify-content: center; gap: 6px; padding: 9px 14px;
      border: 0; border-radius: 6px; background: var(--naver-green); color: #fff; font-size: 12.5px; font-weight: 800;
      white-space: nowrap; box-shadow: 0 2px 8px rgba(0,220,100,0.26);
    }}
    .nv-play-all-btn:hover {{ background: var(--naver-green-dark); }}
    .nv-secondary-btn {{
      display: inline-flex; align-items: center; justify-content: center; padding: 6px 12px;
      border: 1px solid var(--border-strong); border-radius: 6px; background: #fff; color: var(--ink-2);
      font-size: 11.5px; font-weight: 600; white-space: nowrap;
    }}
    .nv-tip-strip {{ max-width: var(--comic-w); margin: 0 auto; padding: 0 18px 14px; }}
    .nv-tip-box {{
      display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 9px 12px;
      border-radius: 6px; background: #f8faf9; border: 1px solid #e3ebe6; font-size: 12px; color: #365243; flex-wrap: wrap;
    }}
    .nv-tip-box b {{ color: #05823d; }}
    .nv-ab-quick {{ display: inline-flex; align-items: center; gap: 6px; flex-wrap: wrap; }}
    .nv-ab-chip {{
      border: 1px solid #cfe0d6; background: #fff; color: #1c3a2b; border-radius: 4px;
      padding: 3px 8px; font-size: 11px; font-weight: 700;
    }}
    .nv-ab-chip.active {{ background: #0f2419; color: #7dffb4; border-color: #0f2419; }}

    /* 3. CENTERED 690PX COMIC CANVAS */
    .nv-viewer-stage {{ padding: 18px 0 28px; }}
    .nv-comic-col {{
      width: min(var(--comic-w), 100%); margin: 0 auto; background: #ffffff;
      box-shadow: 0 2px 18px rgba(0, 0, 0, 0.07); border-left: 1px solid #e2e5e9; border-right: 1px solid #e2e5e9;
    }}
    .panel {{ position: relative; width: 100%; margin: 0; overflow: hidden; background: #14171f; }}
    .panel img {{ width: 100%; height: auto; display: block; }}
    .panel-cut-tag {{
      position: absolute; top: 10px; left: 10px; z-index: 4;
      font-family: var(--font-mono); font-size: 10px; font-weight: 600; padding: 2px 7px;
      border-radius: 4px; background: rgba(15, 20, 28, 0.65); color: rgba(255, 255, 255, 0.88);
    }}
    .panel-gap {{ height: 22px; background: #f2f4f7; border-top: 1px solid #e9ecf0; border-bottom: 1px solid #e9ecf0; }}

    /* Clickable Dialogue Pill Tray beneath each cut */
    .nv-line-tray {{
      background: #ffffff; padding: 10px 14px 12px; display: flex; flex-direction: column; gap: 7px;
      border-top: 1px solid #eceff3;
    }}
    .nv-line-pill {{
      width: 100%; text-align: left; padding: 10px 13px; border-radius: 8px;
      border: 1.5px solid #e3e7ed; background: #fafbfc; color: var(--ink);
      display: flex; flex-direction: column; gap: 4px; transition: border-color 0.14s, background 0.14s, box-shadow 0.14s;
    }}
    .nv-line-pill.is-narr {{ background: #f5f7fb; border-color: #dce3ee; }}
    .nv-line-pill:hover {{ border-color: var(--naver-green); background: #f6fff9; }}
    .nv-line-pill.is-speaking {{
      border-color: var(--naver-green); background: var(--naver-green-soft);
      box-shadow: 0 0 0 3px rgba(0, 220, 100, 0.18);
    }}
    .nv-pill-head {{ display: flex; align-items: center; justify-content: space-between; gap: 8px; }}
    .nv-pill-left {{ display: flex; align-items: center; gap: 7px; flex-wrap: wrap; }}
    .nv-pill-left b {{ font-size: 11.5px; font-weight: 800; color: #058a48; }}
    .nv-line-pill.is-narr .nv-pill-left b {{ color: #2b5485; }}
    .nv-pill-left code {{
      font-family: var(--font-mono); font-size: 10.5px; color: #475569;
      background: #eef1f5; padding: 1px 6px; border-radius: 4px;
    }}
    .nv-pill-text {{ font-size: 14px; font-weight: 700; color: var(--ink); line-height: 1.5; word-break: keep-all; }}

    .audio-pill-icon {{ display: inline-flex; align-items: flex-end; gap: 2px; height: 11px; flex-shrink: 0; }}
    .audio-pill-icon i {{ display: block; width: 2.5px; border-radius: 2px; background: var(--naver-green); opacity: 0.5; }}
    .audio-pill-icon i:nth-child(1) {{ height: 4px; }} .audio-pill-icon i:nth-child(2) {{ height: 9px; }} .audio-pill-icon i:nth-child(3) {{ height: 6px; }}
    .nv-line-pill.is-speaking .audio-pill-icon i {{ opacity: 1; animation: nvEq 0.72s ease-in-out infinite alternate; }}
    .nv-line-pill.is-speaking .audio-pill-icon i:nth-child(2) {{ animation-delay: 0.18s; }}
    .nv-line-pill.is-speaking .audio-pill-icon i:nth-child(3) {{ animation-delay: 0.34s; }}
    @keyframes nvEq {{ 0% {{ height: 3px; }} 100% {{ height: 11px; }} }}

    .end-card {{ text-align: center; padding: 56px 20px; background: #ffffff; border-top: 1px solid var(--border); }}
    .end-flare {{ color: var(--naver-green); font-size: 22px; }}
    .end-card p {{ font-family: var(--font-en); font-size: 10.5px; font-weight: 700; letter-spacing: 0.24em; color: var(--muted); margin: 12px 0 4px; }}
    .end-card h2 {{ font-size: 24px; margin: 0 0 6px; letter-spacing: 0.08em; }}
    .end-card span {{ font-family: var(--font-en); font-size: 11px; font-weight: 700; letter-spacing: 0.18em; color: #05823d; }}

    /* 4. POST-EPISODE SECTION */
    .nv-post-section {{ width: min(var(--comic-w), 100%); margin: 16px auto 0; display: flex; flex-direction: column; gap: 12px; }}
    .nv-card {{ background: var(--bg-white); border: 1px solid var(--border); border-radius: 6px; padding: 18px 20px; }}
    .nv-action-bar {{ display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }}
    .nv-rating-box {{ display: flex; align-items: center; gap: 8px; font-size: 13px; color: var(--ink-2); }}
    .nv-star {{ color: #ff4242; font-size: 16px; font-weight: 900; }}
    .nv-action-btns {{ display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }}
    .nv-btn-outline {{
      display: inline-flex; align-items: center; gap: 5px; padding: 7px 12px;
      border: 1px solid var(--border-strong); border-radius: 5px; background: #fff; color: var(--ink-2);
      font-size: 12.5px; font-weight: 700;
    }}
    .nv-btn-outline:hover {{ border-color: var(--naver-green); color: #05823d; }}
    .nv-author-head {{ display: flex; align-items: center; gap: 10px; margin-bottom: 10px; }}
    .nv-author-avatar {{
      width: 34px; height: 34px; border-radius: 50%; background: var(--naver-green-soft);
      border: 1px solid var(--naver-green-border); color: #05823d; display: inline-flex;
      align-items: center; justify-content: center; font-weight: 900; font-size: 12px;
    }}
    .nv-author-head strong {{ font-size: 13.5px; display: block; }}
    .nv-author-head span {{ font-size: 11.5px; color: var(--muted); }}
    .nv-author-text {{ margin: 0 0 10px; font-size: 13px; line-height: 1.7; color: var(--ink-2); word-break: keep-all; }}
    .nv-char-row {{ display: flex; gap: 6px; flex-wrap: wrap; }}
    .nv-char-chip {{
      font-size: 11.5px; background: #f4f6f8; border: 1px solid #e2e6ec; border-radius: 999px;
      padding: 3px 10px; color: var(--ink-2); font-family: var(--font-mono);
    }}
    .nv-char-chip b {{ font-family: var(--font-sans); color: var(--ink); }}

    .nv-transcript[hidden] {{ display: none; }}
    .nv-transcript h3 {{ margin: 0 0 12px; font-size: 14px; font-weight: 800; }}
    .nv-transcript-list {{ list-style: none; margin: 0; padding: 0; display: grid; gap: 6px; }}
    .nv-transcript-item {{
      display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 8px 10px;
      border-radius: 5px; background: #f8f9fa; border: 1px solid #eceff2; font-size: 12.5px; cursor: pointer;
    }}
    .nv-transcript-item:hover {{ border-color: var(--naver-green); background: var(--naver-green-soft); }}
    .nv-transcript-item b {{ color: #05823d; margin-right: 6px; font-family: var(--font-mono); font-size: 11.5px; }}
    .nv-transcript-tag {{ font-family: var(--font-mono); font-size: 10.5px; color: var(--muted); white-space: nowrap; flex-shrink: 0; }}

    /* 5. FLOATING BOTTOM HUD DOCK & RIGHT RAIL */
    .nv-dock {{
      position: fixed; left: 50%; bottom: 14px; transform: translateX(-50%); z-index: 55;
      width: min(690px, calc(100vw - 20px)); background: rgba(255,255,255,0.96); backdrop-filter: blur(12px);
      border: 1px solid #dfe3e8; border-radius: 12px; box-shadow: 0 8px 28px rgba(15,23,42,0.14);
      padding: 8px 12px; display: flex; align-items: center; justify-content: space-between; gap: 10px;
    }}
    .nv-dock-left {{ display: flex; align-items: center; gap: 6px; flex-shrink: 0; }}
    .nv-dock-btn {{
      display: inline-flex; align-items: center; justify-content: center; height: 32px; min-width: 32px;
      padding: 0 9px; border-radius: 7px; border: 1px solid var(--border-strong); background: #fff;
      color: var(--ink); font-size: 12px; font-weight: 700;
    }}
    .nv-dock-btn.primary {{ background: var(--naver-green); border-color: var(--naver-green); color: #fff; padding: 0 12px; }}
    .nv-dock-btn.is-on {{ background: var(--naver-green-soft); border-color: var(--naver-green); color: #047a38; }}
    .nv-dock-status {{ flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 1px; }}
    .nv-dock-line {{ font-size: 12px; font-weight: 700; color: var(--ink); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
    .nv-dock-meta {{ font-family: var(--font-mono); font-size: 10.5px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
    .nv-dock-right {{ display: flex; align-items: center; gap: 8px; flex-shrink: 0; }}
    .nv-cut-counter {{ font-family: var(--font-mono); font-size: 11px; font-weight: 600; color: var(--ink-2); background: #f2f4f7; padding: 4px 8px; border-radius: 6px; }}
    .nv-vol {{ width: 58px; accent-color: var(--naver-green); }}

    .nv-side-rail {{
      position: fixed; right: max(14px, calc((100vw - var(--comic-w)) / 2 - 64px)); bottom: 92px;
      z-index: 40; display: flex; flex-direction: column; gap: 6px;
    }}
    .nv-rail-btn {{
      width: 40px; height: 40px; border-radius: 50%; border: 1px solid var(--border-strong); background: #fff;
      color: var(--ink-2); font-size: 12px; font-weight: 800; box-shadow: 0 2px 8px rgba(0,0,0,0.08);
      display: inline-flex; align-items: center; justify-content: center;
    }}
    .nv-rail-btn:hover {{ border-color: var(--naver-green); color: #05823d; }}
    .nv-rail-btn.active {{ background: var(--naver-green); border-color: var(--naver-green); color: #fff; }}

    @media (max-width: 960px) {{ .nv-ep-crumb, .nv-side-rail {{ display: none; }} }}
    @media (max-width: 720px) {{
      .nv-header-inner {{ padding: 0 10px; gap: 6px; }}
      .nv-logo-sub, .nv-sep {{ display: none; }}
      .nv-model-select {{ max-width: 145px; font-size: 11px; }}
      .nv-ep-banner {{ flex-direction: column; align-items: flex-start; padding: 14px; }}
      .nv-banner-cta {{ flex-direction: row; width: 100%; }}
      .nv-play-all-btn {{ flex: 1; }}
      .nv-vol, .nv-cut-counter {{ display: none; }}
    }}
  </style>
</head>
<body>
  <header class="nv-header">
    <div class="nv-header-inner">
      <div class="nv-left">
        <a class="nv-logo" href="#top">
          <span class="nv-logo-mark">WEBTOON</span>
          <span class="nv-logo-sub">AI 더빙</span>
        </a>
        <span class="nv-sep" aria-hidden="true"></span>
        <div class="nv-ep-crumb">
          <span class="nv-series-name">{_esc(ep_title)}</span>
          <span class="nv-ep-sub">{n_cuts}컷 · {n_lines}대사</span>
        </div>
      </div>
      <div class="nv-right">
        <select id="modelSelect" class="nv-model-select" aria-label="더빙 모델 선택">{ver_opts_html}</select>
        <button type="button" id="autoDubBtn" class="nv-dub-toggle" aria-pressed="false">
          <span class="nv-dub-dot" aria-hidden="true"></span>
          <span id="autoDubLabel">자동 더빙 OFF</span>
        </button>
      </div>
    </div>
    <div class="nv-progress-line"><div class="nv-progress-fill" id="progressFill"></div></div>
  </header>

  <section class="nv-ep-banner-wrap" id="top">
    <div class="nv-ep-banner">
      <div class="nv-thumb"><img src="{thumb_src}" alt="썸네일" /></div>
      <div class="nv-ep-meta">
        <div class="nv-ep-title-row">
          <h1>{_esc(ep_title)}</h1>
          <span class="nv-badge-green">AI 자동 더빙 · {lora_version.upper()}</span>
        </div>
        <p class="nv-ep-subline">총 {n_cuts}컷 · {n_lines}대사 · Auto-QA PASS {pass_cnt}/{n_lines}</p>
        <p class="nv-ep-hint">각 컷 아래 대사 카드를 클릭하면 AI 음성이 즉시 재생되며, 상단에서 <b>LoRA {lora_version.upper()}</b>와 베이스라인을 실시간 비교할 수 있습니다.</p>
      </div>
      <div class="nv-banner-cta">
        <button type="button" class="nv-play-all-btn" id="playFromStartBtn">▶ 처음부터 더빙 감상</button>
        <button type="button" class="nv-secondary-btn" id="openTranscriptTop">대사 모아보기</button>
      </div>
    </div>
    <div class="nv-tip-strip">
      <div class="nv-tip-box">
        <span><b>A/B 빠른 전환</b> — 재생 중 모델을 바꾸면 같은 대사를 바로 비교할 수 있습니다.</span>
        <div class="nv-ab-quick">{ab_chips_html}</div>
      </div>
    </div>
  </section>

  <main class="nv-viewer-stage">
    <article class="nv-comic-col" id="comicCanvas">
      {"".join(panels_html)}
      <div class="end-card">
        <div class="end-flare">✦</div>
        <p>EPISODE END</p>
        <h2>{_esc(ep_title)}</h2>
        <span>EMOTION-AWARE WEBTOON VOICE SYNTHESIS</span>
      </div>
    </article>

    <section class="nv-post-section">
      <div class="nv-card nv-action-bar">
        <div class="nv-rating-box">
          <span class="nv-star">★</span>
          <strong>Emotion-Aware AI Voice Acting</strong>
          <span>{n_cuts}컷 · {n_lines}대사 · 48kHz WAV</span>
        </div>
        <div class="nv-action-btns">
          <button type="button" class="nv-btn-outline" id="toggleTranscriptBtn">대사 모아보기</button>
          {compare_btn_html}
        </div>
      </div>

      <div class="nv-card nv-transcript" id="transcriptBox" hidden>
        <h3>전체 대사 목록 (클릭하여 해당 컷으로 이동·재생)</h3>
        <ul class="nv-transcript-list">{"".join(transcript_items)}</ul>
      </div>

      <div class="nv-card">
        <div class="nv-author-head">
          <span class="nv-author-avatar">AI</span>
          <div>
            <strong>AI 더빙 파이프라인 요약</strong>
            <span>24kHz Multimodal Casting · LM-Only LoRA {lora_version.upper()} + Auto-QA Gate</span>
          </div>
        </div>
        <p class="nv-author-text">{summary_note}</p>
        <div class="nv-char-row">{"".join(char_pills)}</div>
      </div>
    </section>
  </main>

  <aside class="nv-side-rail" aria-label="빠른 도구">
    <button type="button" class="nv-rail-btn" id="railTop" title="맨 위로">↑</button>
    <button type="button" class="nv-rail-btn" id="railFocus" title="집중 모드">집중</button>
    <button type="button" class="nv-rail-btn" id="railBottom" title="하단으로">↓</button>
  </aside>

  <div class="nv-dock" role="region" aria-label="AI 더빙 재생 컨트롤">
    <div class="nv-dock-left">
      <button type="button" class="nv-dock-btn" id="prevLineBtn" title="이전 대사">◀</button>
      <button type="button" class="nv-dock-btn primary" id="playPauseBtn" title="재생 / 정지">▶ 재생</button>
      <button type="button" class="nv-dock-btn" id="nextLineBtn" title="다음 대사">▶</button>
      <button type="button" class="nv-dock-btn" id="continuousBtn" aria-pressed="false" title="자동 스크롤 연속 재생">연속</button>
    </div>
    <div class="nv-dock-status">
      <div class="nv-dock-line" id="dockLineText">대사 카드를 클릭하거나 ▶ 재생을 눌러 감상하세요</div>
      <div class="nv-dock-meta" id="dockLineMeta">READY · {_esc(dub_label)}</div>
    </div>
    <div class="nv-dock-right">
      <span class="nv-cut-counter" id="cutCounter">01 / {n_cuts}</span>
      <input type="range" class="nv-vol" id="volumeSlider" min="0" max="1" step="0.05" value="0.95" aria-label="음량" />
    </div>
  </div>

  <script>
    (() => {{
      const DATA = {data_json};
      const ORDER = DATA.order;
      let ver = 'dub', activeIdx = -1, curAudio = null, token = 0, autoDub = false, continuous = false;
      const visited = new Set();

      const modelSelect = document.getElementById('modelSelect');
      const autoDubBtn = document.getElementById('autoDubBtn');
      const autoDubLabel = document.getElementById('autoDubLabel');
      const playPauseBtn = document.getElementById('playPauseBtn');
      const continuousBtn = document.getElementById('continuousBtn');
      const dockLineText = document.getElementById('dockLineText');
      const dockLineMeta = document.getElementById('dockLineMeta');
      const progressFill = document.getElementById('progressFill');
      const cutCounter = document.getElementById('cutCounter');
      const volumeSlider = document.getElementById('volumeSlider');
      const transcriptBox = document.getElementById('transcriptBox');
      const toggleTranscriptBtn = document.getElementById('toggleTranscriptBtn');

      function verLabel(v) {{ return v === 'dub' ? DATA.dubLabel : DATA.v0Label; }}
      function stopAudio() {{
        token++;
        if (curAudio) {{ curAudio.pause(); curAudio.src = ''; curAudio = null; }}
        document.querySelectorAll('.nv-line-pill.is-speaking').forEach(el => el.classList.remove('is-speaking'));
        playPauseBtn.textContent = '▶ 재생';
      }}

      function playIdx(idx, {{ scroll = false, advance = continuous }} = {{}}) {{
        if (idx < 0 || idx >= ORDER.length) return;
        stopAudio();
        const run = token;
        activeIdx = idx;
        const lid = ORDER[idx];
        const entry = DATA[ver]?.[lid];
        if (!entry) return;
        const pill = document.querySelector(`.nv-line-pill[data-line-id="${{lid}}"]`);
        const panelEl = pill?.closest('.panel');
        if (scroll && pill) pill.scrollIntoView({{ behavior: 'smooth', block: 'center' }});
        if (panelEl) visited.add(panelEl.dataset.cut);

        dockLineText.textContent = `${{entry.speaker}}: "${{entry.text}}"`;
        dockLineMeta.textContent = `${{verLabel(ver)}} · ${{entry.tag}} · p50 ${{entry.p50}}Hz`;

        const a = new Audio(entry.url);
        a.volume = Number(volumeSlider.value);
        curAudio = a;
        a.onended = () => {{
          if (run !== token) return;
          pill?.classList.remove('is-speaking');
          curAudio = null;
          const nextLid = ORDER[idx + 1];
          const nextPill = nextLid ? document.querySelector(`.nv-line-pill[data-line-id="${{nextLid}}"]`) : null;
          const samePanel = nextPill && panelEl && nextPill.closest('.panel') === panelEl;
          if (samePanel) {{
            setTimeout(() => {{ if (run === token) playIdx(idx + 1, {{ scroll: false, advance }}); }}, 220);
          }} else if (advance && nextLid) {{
            setTimeout(() => {{ if (run === token) playIdx(idx + 1, {{ scroll: true, advance: true }}); }}, 420);
          }} else {{
            playPauseBtn.textContent = '▶ 재생';
          }}
        }};
        a.play().then(() => {{
          if (run !== token) {{ a.pause(); return; }}
          pill?.classList.add('is-speaking');
          playPauseBtn.textContent = '⏸ 정지';
        }}).catch(() => {{}});
      }}

      function setVer(newVer) {{
        if (newVer === ver || (!DATA.hasV0 && newVer === 'v0')) return;
        const wasPlaying = Boolean(curAudio && !curAudio.paused);
        ver = newVer;
        modelSelect.value = ver;
        document.querySelectorAll('.nv-ab-chip').forEach(b => b.classList.toggle('active', b.dataset.ver === ver));
        if (wasPlaying && activeIdx >= 0) playIdx(activeIdx, {{ scroll: false, advance: continuous }});
        else dockLineMeta.textContent = `READY · ${{verLabel(ver)}}`;
      }}

      modelSelect.addEventListener('change', () => setVer(modelSelect.value));
      document.querySelectorAll('.nv-ab-chip').forEach(b => b.addEventListener('click', () => setVer(b.dataset.ver)));
      document.querySelectorAll('.nv-line-pill').forEach(p => {{
        p.addEventListener('click', () => playIdx(ORDER.indexOf(p.dataset.lineId), {{ scroll: false, advance: continuous }}));
      }});
      document.querySelectorAll('.nv-transcript-item').forEach(li => {{
        li.addEventListener('click', () => playIdx(ORDER.indexOf(li.dataset.lineId), {{ scroll: true, advance: continuous }}));
      }});

      document.getElementById('playFromStartBtn').addEventListener('click', () => {{
        continuous = true;
        continuousBtn.setAttribute('aria-pressed', 'true');
        continuousBtn.classList.add('is-on');
        continuousBtn.textContent = '연속 ON';
        playIdx(0, {{ scroll: true, advance: true }});
      }});
      playPauseBtn.addEventListener('click', () => {{
        if (curAudio) {{
          if (curAudio.paused) {{ curAudio.play(); playPauseBtn.textContent = '⏸ 정지'; }}
          else {{ curAudio.pause(); playPauseBtn.textContent = '▶ 재생'; }}
        }} else {{
          playIdx(activeIdx >= 0 ? activeIdx : 0, {{ scroll: true, advance: continuous }});
        }}
      }});
      document.getElementById('prevLineBtn').addEventListener('click', () => playIdx(Math.max(0, activeIdx - 1), {{ scroll: true, advance: continuous }}));
      document.getElementById('nextLineBtn').addEventListener('click', () => playIdx((activeIdx + 1) % ORDER.length, {{ scroll: true, advance: continuous }}));
      continuousBtn.addEventListener('click', () => {{
        continuous = !continuous;
        continuousBtn.setAttribute('aria-pressed', String(continuous));
        continuousBtn.classList.toggle('is-on', continuous);
        continuousBtn.textContent = continuous ? '연속 ON' : '연속';
      }});
      volumeSlider.addEventListener('input', () => {{ if (curAudio) curAudio.volume = Number(volumeSlider.value); }});

      let scrollTimer = null;
      autoDubBtn.addEventListener('click', () => {{
        autoDub = !autoDub;
        autoDubBtn.setAttribute('aria-pressed', String(autoDub));
        autoDubLabel.textContent = autoDub ? '자동 더빙 ON' : '자동 더빙 OFF';
        if (autoDub) visited.clear(); else stopAudio();
      }});

      const panels = [...document.querySelectorAll('.panel')];
      function updateScroll() {{
        const canvas = document.getElementById('comicCanvas');
        const total = Math.max(1, canvas.offsetHeight - window.innerHeight * 0.45);
        const pct = Math.max(0, Math.min(1, window.scrollY / total));
        progressFill.style.width = `${{(pct * 100).toFixed(1)}}%`;
        let cur = 1;
        for (let i = 0; i < panels.length; i++) {{
          if (panels[i].getBoundingClientRect().top <= window.innerHeight * 0.45) cur = i + 1;
          else break;
        }}
        cutCounter.textContent = `${{String(cur).padStart(2, '0')}} / ${{panels.length}}`;
        if (autoDub && !continuous) {{
          clearTimeout(scrollTimer);
          scrollTimer = setTimeout(() => {{
            const pEl = panels[cur - 1];
            if (!pEl || visited.has(pEl.dataset.cut)) return;
            const firstPill = pEl.querySelector('.nv-line-pill');
            if (firstPill) playIdx(ORDER.indexOf(firstPill.dataset.lineId), {{ scroll: false, advance: false }});
          }}, 280);
        }}
      }}
      window.addEventListener('scroll', updateScroll, {{ passive: true }});
      window.addEventListener('resize', updateScroll);
      updateScroll();

      function toggleTranscript(scrollInto) {{
        const open = transcriptBox.hidden;
        transcriptBox.hidden = !open;
        toggleTranscriptBtn.textContent = open ? '대사 닫기' : '대사 모아보기';
        if (open && scrollInto) transcriptBox.scrollIntoView({{ behavior: 'smooth', block: 'start' }});
      }}
      toggleTranscriptBtn.addEventListener('click', () => toggleTranscript(false));
      document.getElementById('openTranscriptTop').addEventListener('click', () => toggleTranscript(true));
      document.getElementById('railTop').addEventListener('click', () => window.scrollTo({{ top: 0, behavior: 'smooth' }}));
      document.getElementById('railBottom').addEventListener('click', () => window.scrollTo({{ top: document.body.scrollHeight, behavior: 'smooth' }}));
      document.getElementById('railFocus').addEventListener('click', (e) => {{
        const on = document.body.classList.toggle('focus-mode');
        e.currentTarget.classList.toggle('active', on);
      }});
    }})();
  </script>
</body>
</html>"""


def build_interactive_pages(out_dir: Path, ocr: dict, cast: dict, rows: list, lora_version: str = "v4", has_v0: bool = True, title: str = ""):
    out_dir = Path(out_dir)
    reader = _render_reader_html(out_dir, ocr, cast, rows, lora_version=lora_version, has_v0=has_v0, inline_assets=False, title=title)
    (out_dir / "index.html").write_text(reader, encoding="utf-8")

    trs = []
    for r in rows:
        b = '<span class="ok">PASS</span>' if r.get("pass") else '<span class="warn">BEST</span>'
        v0_td = (
            f'<td><audio controls preload="metadata" src="./assets/audio_v0/{r["line_id"]}.wav"></audio>'
            f'<div class="sub">F0: {r.get("v0_p50_hz")}Hz</div></td>'
            if has_v0 else ""
        )
        trs.append(
            f'<tr><td><b>{_esc(r["line_id"])}</b><br><span class="sub">CUT {r["panel"]:02d} · {_esc(r["speaker"])}</span></td>'
            f'<td class="txt">"{_esc(r["text"])}"<br><span class="sub"><code>{_esc(r["tag"])}</code></span></td>{v0_td}'
            f'<td class="hi"><audio controls preload="metadata" src="./assets/audio_dub/{r["line_id"]}.wav"></audio>'
            f'<div class="sub">p50: <b>{r.get("dub_p50_hz")}Hz</b> · p90: <b>{r.get("dub_p90_hz")}Hz</b> · {r.get("tries")}회 · {b}</div></td></tr>'
        )
    v0_th = "<th>Baseline V0 (LoRA OFF)</th>" if has_v0 else ""
    comp = f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>A/B 비교표 ({lora_version.upper()}) — Webtoon AI 더빙</title>
<style>
  body {{ font-family:'Noto Sans KR','Malgun Gothic',sans-serif; max-width:1280px; margin:24px auto; padding:0 16px; background:#f5f6f8; color:#111; }}
  .head {{ display:flex; align-items:center; justify-content:space-between; gap:12px; margin-bottom:16px; flex-wrap:wrap; }}
  .head h1 {{ margin:0; font-size:20px; display:flex; align-items:center; gap:8px; }}
  .badge {{ background:#00dc64; color:#fff; font-size:11px; font-weight:800; padding:3px 8px; border-radius:5px; }}
  .back {{ border:1px solid #d5d9e0; background:#fff; color:#333; padding:7px 12px; border-radius:6px; font-size:12.5px; font-weight:700; text-decoration:none; }}
  .back:hover {{ border-color:#00dc64; color:#05823d; }}
  table {{ width:100%; border-collapse:collapse; background:#fff; border:1px solid #e3e6ec; border-radius:8px; overflow:hidden; }}
  th, td {{ border-bottom:1px solid #edf0f4; padding:10px 12px; text-align:left; font-size:13px; vertical-align:middle; }}
  th {{ background:#f8f9fb; color:#475569; font-size:12px; }}
  td.hi {{ background:#f6fff9; }}
  .txt {{ font-weight:700; max-width:300px; }}
  .sub {{ color:#64748b; font-size:11px; margin-top:4px; font-family:Consolas,monospace; }}
  code {{ background:#eef1f5; color:#0f172a; padding:2px 5px; border-radius:4px; font-size:11px; }}
  audio {{ width:250px; height:32px; display:block; }}
  .ok {{ background:#dcfce7; color:#166534; padding:1px 6px; border-radius:4px; font-weight:700; }}
  .warn {{ background:#fef3c7; color:#92400e; padding:1px 6px; border-radius:4px; font-weight:700; }}
</style></head><body>
<div class="head">
  <h1><span class="badge">WEBTOON</span> AI 더빙 A/B 비교표 ({lora_version.upper()})</h1>
  <a class="back" href="./index.html">← 웹툰 뷰어로 돌아가기</a>
</div>
<table><thead><tr><th>컷·화자</th><th>대사 &amp; 태그</th>{v0_th}<th>LM-Only LoRA {lora_version.upper()} (+ Auto-QA)</th></tr></thead>
<tbody>{"".join(trs)}</tbody></table></body></html>"""
    (out_dir / "compare.html").write_text(comp, encoding="utf-8")


def build_standalone_html(out_dir: Path, dst_html: Path, title: str = "", include_v0: bool = True) -> Path:
    """Package an existing dub_webtoon.py output directory into a single portable comic.naver.com-style HTML file."""
    out_dir = Path(out_dir)
    ocr = json.loads((out_dir / "phase_a" / "ocr_script.json").read_text(encoding="utf-8"))
    cast = json.loads((out_dir / "phase_a" / "casting.json").read_text(encoding="utf-8"))
    rep = json.loads((out_dir / "generation_report.json").read_text(encoding="utf-8"))
    has_v0 = include_v0 and (out_dir / "assets" / "audio_v0").exists() and any((out_dir / "assets" / "audio_v0").glob("*.wav"))
    html_str = _render_reader_html(
        out_dir, ocr, cast, rep["lines"],
        lora_version=rep.get("lora_version", "v4"),
        has_v0=has_v0,
        inline_assets=True,
        title=title,
    )
    dst_html = Path(dst_html)
    dst_html.parent.mkdir(parents=True, exist_ok=True)
    dst_html.write_text(html_str, encoding="utf-8")
    return dst_html


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Rebuild comic.naver.com-style reader or export single-file standalone HTML.")
    ap.add_argument("--out", required=True, help="Existing dub_webtoon.py output directory")
    ap.add_argument("--title", default="", help="Optional webtoon episode title")
    ap.add_argument("--standalone", default="", help="Optional path to export a single self-contained HTML file")
    ap.add_argument("--no-v0", action="store_true", help="Exclude Baseline V0 audio from standalone HTML to keep size smaller")
    args = ap.parse_args()

    out_dir = Path(args.out).resolve()
    ocr = json.loads((out_dir / "phase_a" / "ocr_script.json").read_text(encoding="utf-8"))
    cast = json.loads((out_dir / "phase_a" / "casting.json").read_text(encoding="utf-8"))
    rep = json.loads((out_dir / "generation_report.json").read_text(encoding="utf-8"))
    has_v0 = (not args.no_v0) and (out_dir / "assets" / "audio_v0").exists() and any((out_dir / "assets" / "audio_v0").glob("*.wav"))

    build_interactive_pages(out_dir, ocr, cast, rep["lines"], lora_version=rep.get("lora_version", "v4"), has_v0=has_v0, title=args.title)
    print(f"[OK] Rebuilt {out_dir / 'index.html'} & {out_dir / 'compare.html'}")

    if args.standalone:
        dst = build_standalone_html(out_dir, Path(args.standalone).resolve(), title=args.title, include_v0=not args.no_v0)
        mb = dst.stat().st_size / (1024 * 1024)
        print(f"[OK] Exported standalone open HTML -> {dst} ({mb:.2f} MB)")
