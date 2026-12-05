#!/usr/bin/env python3
"""
Stage 2 (Phase A): Multi-Panel Gemini Persistent Voice Profiling (e-structure-v1)
+ 24kHz Qwen3-TTS-12Hz-1.7B-VoiceDesign Reference Synthesis + Spectral Centroid Audit.
"""
import argparse
import base64
import hashlib
import json
import os
import random
import time
import urllib.error
import urllib.request
from io import BytesIO
from pathlib import Path
from PIL import Image
import numpy as np
import soundfile as sf
import librosa
import torch


FRAGMENT_ORDER = [
    "voice_type", "pitch_range", "timbre", "vocal_characteristics",
    "vocal_weight", "baseline_pace", "intonation_and_manner", "language_and_pronunciation",
]


def build_e_structure_v1(fragments: dict) -> str:
    """Assemble concise English e-structure-v1 VoiceDesign prompt from 8 structured fragments."""
    parts = [str(fragments.get(k, "")).strip().rstrip(".") for k in FRAGMENT_ORDER]
    return ". ".join([p for p in parts if p]) + "."


def load_b64(img_path: Path) -> str:
    im = Image.open(img_path).convert("RGB")
    im.thumbnail((512, 768), Image.LANCZOS)
    buf = BytesIO()
    im.save(buf, format="JPEG", quality=82)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def call_gemini_voice_profile(api_key: str, char_info: dict, utts: list[dict], panels_by_id: dict) -> tuple[dict, str, float]:
    age_label = {
        "teen": "teenage",
        "20s": "young adult in their 20s",
        "30s": "adult in their 30s",
        "40s": "middle-aged adult in their 40s",
        "60s_plus": "elderly senior in their 60s",
    }.get(char_info["age_group"], char_info["age_group"])
    intro = (
        f"The target character is '{char_info['display_name']}', a {age_label} {char_info['gender']} character "
        f"({char_info['visual_summary']})."
    )
    prompt = (
        "Analyze this Korean webtoon character using the supplied panel images and dialogue. "
        f"{intro} "
        "Infer a fictional persistent voice profile, not actual voice. "
        "Separate observations, inference, uncertainty; do not equate scene emotions with personality. "
        "Return JSON object {observation,inference,uncertainty,fragments:{voice_type,pitch_range,timbre,vocal_characteristics,vocal_weight,baseline_pace,intonation_and_manner,language_and_pronunciation},conflicts:[]}. "
        "Eight fragments must be concise English suitable for VoiceDesign, explicitly stating gender and age in voice_type. "
        "Avoid exaggerated scene acting; choose age-appropriate natural Korean speech. "
        "Dialogue: " + json.dumps(utts, ensure_ascii=False)
    )
    parts = [{"text": prompt}]
    for pid in char_info.get("visible_panels", [])[:5]:
        if pid in panels_by_id:
            parts.append({"inline_data": {"mime_type": "image/jpeg", "data": load_b64(panels_by_id[pid])}})

    body = json.dumps({
        "contents": [{"parts": parts}],
        "generationConfig": {"temperature": 0, "responseMimeType": "application/json", "maxOutputTokens": 1800},
    }).encode("utf-8")

    t0 = time.perf_counter()
    for m in ["gemini-3.5-flash-lite", "gemini-3-flash-preview", "gemini-2.5-flash-lite"]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={api_key}"
        for att in range(3):
            req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=90) as r:
                    raw = json.load(r)
                txt = "".join(p.get("text", "") for p in raw["candidates"][0]["content"]["parts"])
                return json.loads(txt), m, round(time.perf_counter() - t0, 2)
            except urllib.error.HTTPError as e:
                if e.code in (429, 500, 502, 503, 504):
                    time.sleep(2.5 * (att + 1))
                    continue
                break
            except Exception:
                time.sleep(2.0)
    raise RuntimeError("Gemini voice profiling failed.")


def pick_ref_text(ocr: dict, cid: str) -> str:
    c_lines = [l for l in ocr["lines"] if l["character_id"] == cid]
    for pref in [
        lambda l: l["lora_emotion"] == "neutral" and l["kind"] == "speech" and len(l["text"]) >= 12,
        lambda l: l["kind"] == "speech" and len(l["text"]) >= 12,
        lambda l: True,
    ]:
        cands = [l for l in c_lines if pref(l)]
        if cands:
            cands.sort(key=lambda l: abs(len(l["text"]) - 22))
            return cands[0]["text"]
    return c_lines[0]["text"]


def measure_ref_acoustics(wav: np.ndarray, sr: int) -> tuple[float | None, float, float]:
    dur = round(len(wav) / sr, 2)
    y16 = librosa.resample(wav, orig_sr=sr, target_sr=16000) if sr != 16000 else wav
    f0, vf, _ = librosa.pyin(y16, fmin=55.0, fmax=500.0, sr=16000)
    voiced = f0[vf & np.isfinite(f0)] if (f0 is not None and vf is not None) else np.array([])
    f0_med = round(float(np.median(voiced)), 1) if len(voiced) >= 3 else None
    spec = np.abs(np.fft.rfft(wav))
    freqs = np.fft.rfftfreq(len(wav), 1.0 / sr)
    cent = round(float(np.sum(freqs * spec) / (np.sum(spec) + 1e-9)), 0)
    return f0_med, dur, cent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--qwen-model", default="Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign")
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--seed", type=int, default=17)
    args = ap.parse_args()

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("[ERROR] GEMINI_API_KEY environment variable is required for Stage 2.")

    out_dir = Path(args.out)
    phase_a = out_dir / "phase_a"
    ref_dir = out_dir / "assets" / "refs"
    ref_dir.mkdir(parents=True, exist_ok=True)

    ocr = json.loads((phase_a / "ocr_script.json").read_text(encoding="utf-8"))
    panels_by_id = {p["panel"]: out_dir / p["rel"] for p in ocr["panels"]}

    analyses = {}
    for c in ocr["characters"]:
        cid = c["character_id"]
        utts = [{"id": l["line_id"], "text": l["text"]} for l in ocr["lines"] if l["character_id"] == cid]
        res, used_m, sec = call_gemini_voice_profile(api_key, c, utts, panels_by_id)
        prompt_str = build_e_structure_v1(res.get("fragments", {}))
        analyses[cid] = {
            "char": c, "model": used_m, "seconds": sec,
            "gemini_result": res, "prompt": prompt_str, "ref_text": pick_ref_text(ocr, cid),
        }

    from qwen_tts import Qwen3TTSModel
    dtype = torch.float16 if args.device.startswith("cuda") else torch.float32
    qmodel = Qwen3TTSModel.from_pretrained(args.qwen_model, device_map=args.device, dtype=dtype, attn_implementation="sdpa")

    cast_out = {}
    for cid, info in analyses.items():
        c = info["char"]
        random.seed(args.seed); np.random.seed(args.seed); torch.manual_seed(args.seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(args.seed)
        t0 = time.perf_counter()
        wav, sr = qmodel.generate_voice_design(
            text=info["ref_text"], language="Korean", instruct=info["prompt"], max_new_tokens=1024,
        )
        y = wav[0].astype(np.float32)
        dst = ref_dir / f"{cid}_ref.wav"
        sf.write(str(dst), y, sr)
        f0_med, dur, cent = measure_ref_acoustics(y, sr)
        cast_out[cid] = {
            **c,
            "gemini_model": info["model"], "prompt": info["prompt"], "ref_text": info["ref_text"],
            "ref_wav": str(dst), "ref_rel": f"assets/refs/{cid}_ref.wav",
            "seed": args.seed, "sr": int(sr), "gen_seconds": round(time.perf_counter() - t0, 2),
            "ref_f0": f0_med, "ref_dur": dur, "centroid_hz": cent,
            "sha256": hashlib.sha256(dst.read_bytes()).hexdigest(),
        }
        print(f"[STAGE 2 OK] {cid} ({c['display_name']}) | F0={f0_med}Hz | dur={dur}s | Centroid={cent}Hz")

    (phase_a / "casting.json").write_text(json.dumps(cast_out, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
