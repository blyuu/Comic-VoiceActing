#!/usr/bin/env python3
"""
Stage 1: Multi-Panel Gemini Flash OCR, Speaker Attribution, Relationship Analysis,
Age Tier, Emotion Arc, Speech Style (narration vs dialogue) & Intensity (none/mild/strong).
Reads sequential panel images from --panels and saves structured JSON to <out>/phase_a/ocr_script.json.
Fully compatible with LoRA v3, v4, and v5.
"""
import argparse
import base64
import json
import os
import shutil
import time
import urllib.error
import urllib.request
from io import BytesIO
from pathlib import Path
from PIL import Image


PROMPT = """당신은 한국 웹툰 오디오 더빙용 정밀 OCR, 인물 관계 분석 및 연기 디렉션 추출 전문가입니다.
제공된 연속 웹툰 이미지들을 순서대로 읽고 다음을 정확히 추출하세요:

1. `characters`: 대사를 말하는 모든 등장인물(화자) 목록.
   - `character_id` (짧은 영문 ID, 예: char_1, char_2)
   - `display_name` (한국어 호칭/이름)
   - `gender` (`male` 또는 `female` — 전체 컷의 외형·복장·말투를 종합 판별)
   - `age_group` (`teen`, `20s`, `30s`, `40s`, `60s_plus` 중 가장 적합한 1개)
   - `visual_summary` (외형 특징 한국어 1문장)
   - `visible_panels` (얼굴/모습이 잘 보이는 패널 번호 리스트)
2. `relationships`: 등장인물 쌍 간의 관계 및 평상시 대화 분위기 (예: 가족·따뜻함, 같은 학교 친구·설렘, 적대·긴장 등).
3. `lines`: 첫 컷부터 마지막 컷까지 위→아래 읽기 순서로 모든 말풍선·속마음·내레이션 원문을 정확히 OCR 추출.
   - 효과음(SFX)은 제외하고 실제 대사만 추출하세요.
   - `line_id` (`p01-01` 형식), `panel`, `character_id`, `kind` (`speech` | `thought` | `narration`), `text` (원문 한글),
     `v5_style` (`narration`: 내레이션/속마음 독백일 때 | `dialogue`: 상대에게 건네는 대면 대화일 때),
     `scene_emotion` (영어 1~2단어), `lora_emotion` (`neutral` | `angry` | `sad` | `happy`),
     `lora_intensity` (`none`: `lora_emotion`이 `neutral`일 때 | `mild`: 가족·친구·연인 사이의 따뜻하고 자연스러운 일상 대화, 잔잔한 쓸쓸함·수줍음 등 | `strong`: 감정이 뚜렷하게 터지는 환호·외침·격노·오열 등).
   - 중요: 가족·연인·친한 사이에서 미소나 온기가 느껴지는 일상 대면 대화는 무조건 `neutral`로 뭉개지 말고, 장면 분위기와 인물 관계를 근거로 `happy + mild`처럼 적절한 감정과 강도를 스스로 판단하세요.

JSON으로만 응답하세요."""

SCHEMA = {
    "type": "object",
    "properties": {
        "scene_summary": {"type": "string"},
        "characters": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "character_id": {"type": "string"},
                    "display_name": {"type": "string"},
                    "gender": {"type": "string", "enum": ["male", "female"]},
                    "age_group": {"type": "string", "enum": ["teen", "20s", "30s", "40s", "60s_plus"]},
                    "visual_summary": {"type": "string"},
                    "visible_panels": {"type": "array", "items": {"type": "integer"}},
                },
                "required": ["character_id", "display_name", "gender", "age_group", "visual_summary", "visible_panels"],
            },
        },
        "relationships": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "char_a": {"type": "string"},
                    "char_b": {"type": "string"},
                    "relation": {"type": "string"},
                    "default_tone": {"type": "string"},
                },
                "required": ["char_a", "char_b", "relation", "default_tone"],
            },
        },
        "lines": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "line_id": {"type": "string"},
                    "panel": {"type": "integer"},
                    "character_id": {"type": "string"},
                    "kind": {"type": "string", "enum": ["speech", "thought", "narration"]},
                    "v5_style": {"type": "string", "enum": ["narration", "dialogue"]},
                    "text": {"type": "string"},
                    "scene_emotion": {"type": "string"},
                    "lora_emotion": {"type": "string", "enum": ["neutral", "angry", "sad", "happy"]},
                    "lora_intensity": {"type": "string", "enum": ["none", "mild", "strong"]},
                },
                "required": [
                    "line_id", "panel", "character_id", "kind", "v5_style",
                    "text", "scene_emotion", "lora_emotion", "lora_intensity",
                ],
            },
        },
    },
    "required": ["scene_summary", "characters", "relationships", "lines"],
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--panels", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("[ERROR] GEMINI_API_KEY environment variable is required for Stage 1.")

    src_dir = Path(args.panels)
    out_dir = Path(args.out)
    phase_a = out_dir / "phase_a"
    panel_dir = out_dir / "assets" / "panels"
    phase_a.mkdir(parents=True, exist_ok=True)
    panel_dir.mkdir(parents=True, exist_ok=True)

    exts = {".png", ".jpg", ".jpeg", ".webp"}
    src_files = sorted([p for p in src_dir.iterdir() if p.is_file() and p.suffix.lower() in exts])
    if not src_files:
        raise SystemExit(f"[ERROR] No panel images (.png/.jpg/.webp) found in {src_dir}")

    panel_records, parts = [], []
    for idx, p in enumerate(src_files, start=1):
        dst_name = f"panel_{idx:02d}{p.suffix.lower()}"
        shutil.copy2(p, panel_dir / dst_name)
        im = Image.open(p).convert("RGB")
        w, h = im.size
        thumb = im.copy()
        if max(w, h) > 1024:
            s = 1024.0 / max(w, h)
            thumb = thumb.resize((int(w * s), int(h * s)), Image.LANCZOS)
        buf = BytesIO()
        thumb.save(buf, format="JPEG", quality=90)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        panel_records.append({"panel": idx, "src_name": p.name, "rel": f"assets/panels/{dst_name}", "size": [w, h]})
        parts.append({"text": f"[Panel {idx:02d}]"})
        parts.append({"inline_data": {"mime_type": "image/jpeg", "data": b64}})

    body = json.dumps({
        "contents": [{"role": "user", "parts": [{"text": PROMPT}] + parts}],
        "generationConfig": {
            "temperature": 0.0,
            "responseMimeType": "application/json",
            "responseSchema": SCHEMA,
            "maxOutputTokens": 4096,
        },
    }).encode("utf-8")

    res, used_m = None, None
    t0 = time.perf_counter()
    for m in ["gemini-3-flash-preview", "gemini-3.5-flash-lite", "gemini-2.5-flash-lite"]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={api_key}"
        for att in range(3):
            req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=120) as r:
                    raw = json.load(r)
                txt = "".join(p.get("text", "") for p in raw["candidates"][0]["content"]["parts"])
                res = json.loads(txt)
                used_m = m
                break
            except urllib.error.HTTPError as e:
                if e.code in (429, 500, 502, 503, 504):
                    time.sleep(2.5 * (att + 1))
                    continue
                break
            except Exception:
                time.sleep(2.0)
        if res is not None:
            break

    if res is None:
        raise SystemExit("[ERROR] Gemini OCR failed across all fallback models.")

    sec = round(time.perf_counter() - t0, 2)
    out = {"ocr_model": used_m, "ocr_seconds": sec, "panels": panel_records, **res}
    out_path = phase_a / "ocr_script.json"
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[STAGE 1 OK] model={used_m} ({sec}s) | characters={len(res['characters'])} | lines={len(res['lines'])} -> {out_path}")


if __name__ == "__main__":
    main()
