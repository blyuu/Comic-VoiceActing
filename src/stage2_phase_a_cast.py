#!/usr/bin/env python3
"""
Stage 2 (Phase A): Multi-Panel Gemini Persistent Voice Profiling (e-structure-v1)
+ 24kHz Qwen3-TTS-12Hz-1.7B-VoiceDesign Reference Synthesis
+ Zero-Hardcoding Acoustic Quality Audit & Autonomous Gemini Self-Revision Loop.

If a generated 24kHz reference WAV lands outside natural vocal register or shows
metallic/unvoiced artifacts (e.g. >325Hz screech or flatness > 0.09):
  1. First retries different random seeds with Gemini's original prompt & webtoon dialogue.
  2. If all initial seeds fail, sends ONLY the measured acoustic metrics back to Gemini so
     Gemini itself revises its own 8-fragment wording (ZERO hardcoded fallback prompts/text).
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

ROUND1_SEEDS = [17, 101, 202]
ROUND2_SEEDS = [303, 404, 505]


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


def _call_gemini_json(api_key: str, parts: list, max_tokens: int = 1800) -> tuple[dict, str, float]:
    body = json.dumps({
        "contents": [{"parts": parts}],
        "generationConfig": {"temperature": 0, "responseMimeType": "application/json", "maxOutputTokens": max_tokens},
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
    return _call_gemini_json(api_key, parts)


def call_gemini_self_revise(
    api_key: str,
    char_info: dict,
    prev_fragments: dict,
    utts: list[dict],
    best_ac: dict,
    f0_min: float,
    f0_max: float,
    p90_max: float,
) -> tuple[dict, str]:
    """Autonomous closed-loop acoustic feedback: Gemini revises ONLY its own fragments using real measurements."""
    feedback_prompt = (
        "Your previous VoiceDesign profile was synthesized with Qwen3-TTS, and the acoustic check flagged an issue.\n"
        f"Character: '{char_info['display_name']}' ({char_info['gender']}, age_group={char_info['age_group']}).\n"
        f"Measured acoustics of previous output: median F0={best_ac['f0_med']}Hz, p90 F0={best_ac['f0_p90']}Hz, "
        f"voiced_ratio={best_ac['voiced_ratio']}, spectral_flatness={best_ac['flatness']}.\n"
        f"Target natural Korean vocal range for this character: median F0 between {int(f0_min)}-{int(f0_max)}Hz, "
        f"p90 <= {int(p90_max)}Hz, voiced_ratio >= 0.55, flatness <= 0.09.\n"
        "Revise ONLY the pitch/timbre/breathiness wording in your 8 English fragments so TTS lands naturally inside "
        "the target range without metallic/shrill distortion or overly deep booming pitch, while preserving the "
        "character's authentic Korean personality and conversational naturalness (do NOT make it sound like a stiff news announcer).\n"
        "Also choose the single cleanest line_id from the character's dialogue below as `ref_line_id` (preferring natural "
        "statements over sharp exclamations if available).\n"
        "Previous fragments: " + json.dumps(prev_fragments, ensure_ascii=False) + "\n"
        "Character dialogue: " + json.dumps(utts, ensure_ascii=False) + "\n"
        "Return JSON object: {fragments:{voice_type,pitch_range,timbre,vocal_characteristics,vocal_weight,baseline_pace,intonation_and_manner,language_and_pronunciation}, ref_line_id: string}."
    )
    res, used_m, _ = _call_gemini_json(api_key, [{"text": feedback_prompt}])
    return res, used_m


def pick_ref_text(ocr: dict, cid: str) -> str:
    """Select the cleanest webtoon dialogue line belonging to this character (ZERO external text)."""
    c_lines = [l for l in ocr["lines"] if l["character_id"] == cid]
    no_punct = lambda t: not any(ch in t for ch in ("?", "!", "…", "..."))
    for pref in [
        lambda l: l["lora_emotion"] == "neutral" and l["kind"] == "speech" and len(l["text"]) >= 12 and no_punct(l["text"]),
        lambda l: l["kind"] == "speech" and len(l["text"]) >= 12 and no_punct(l["text"]),
        lambda l: l["lora_emotion"] == "neutral" and len(l["text"]) >= 12 and no_punct(l["text"]),
        lambda l: l["lora_emotion"] == "neutral" and l["kind"] == "speech" and len(l["text"]) >= 12,
        lambda l: l["kind"] == "speech" and len(l["text"]) >= 12,
        lambda l: True,
    ]:
        cands = [l for l in c_lines if pref(l)]
        if cands:
            cands.sort(key=lambda l: abs(len(l["text"]) - 22))
            return cands[0]["text"]
    return c_lines[0]["text"]


def ref_register_bounds(gender: str, age_group: str) -> tuple[float, float, float]:
    """Universal natural Korean vocal register bounds (f0_min, f0_max, p90_max)."""
    ag = (age_group or "").lower()
    if gender == "female":
        if "40" in ag or "60" in ag or "senior" in ag:
            return (160.0, 240.0, 300.0)
        return (185.0, 270.0, 325.0)
    if "60" in ag or "50" in ag or "senior" in ag:
        return (75.0, 130.0, 185.0)
    if "30" in ag or "40" in ag or "middle" in ag:
        return (90.0, 150.0, 200.0)
    return (110.0, 170.0, 220.0)


def measure_ref_acoustics(wav: np.ndarray, sr: int) -> dict:
    dur = round(len(wav) / sr, 2)
    y16 = librosa.resample(wav, orig_sr=sr, target_sr=16000) if sr != 16000 else wav
    f0, vf, _ = librosa.pyin(y16, fmin=55.0, fmax=520.0, sr=16000)
    voiced = f0[vf & np.isfinite(f0)] if (f0 is not None and vf is not None) else np.array([])
    voiced_ratio = round(float(len(voiced) / max(1, len(f0))), 3) if f0 is not None else 0.0
    f0_med = round(float(np.median(voiced)), 1) if len(voiced) >= 3 else None
    f0_p90 = round(float(np.percentile(voiced, 90)), 1) if len(voiced) >= 3 else None
    flat = round(float(np.mean(librosa.feature.spectral_flatness(y=y16))), 4)
    spec = np.abs(np.fft.rfft(wav))
    freqs = np.fft.rfftfreq(len(wav), 1.0 / sr)
    cent = round(float(np.sum(freqs * spec) / (np.sum(spec) + 1e-9)), 0)
    return {
        "f0_med": f0_med, "f0_p90": f0_p90, "dur": dur,
        "voiced_ratio": voiced_ratio, "flatness": flat, "centroid_hz": cent,
    }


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
            "char": c, "utts": utts, "model": used_m, "seconds": sec,
            "gemini_result": res, "prompt": prompt_str, "ref_text": pick_ref_text(ocr, cid),
        }

    from qwen_tts import Qwen3TTSModel
    dtype = torch.float16 if args.device.startswith("cuda") else torch.float32
    qmodel = Qwen3TTSModel.from_pretrained(args.qwen_model, device_map=args.device, dtype=dtype, attn_implementation="sdpa")

    r1_seeds = [args.seed] + [s for s in ROUND1_SEEDS if s != args.seed]
    cast_out = {}
    for cid, info in analyses.items():
        c = info["char"]
        f0_min, f0_max, p90_max = ref_register_bounds(c["gender"], c["age_group"])
        f0_target = (f0_min + f0_max) / 2.0
        best = None
        revised = False
        t0 = time.perf_counter()

        def try_seeds(seed_list, prompt_text, ref_text, tag_prefix):
            nonlocal best
            for idx, seed in enumerate(seed_list, start=1):
                random.seed(seed); np.random.seed(seed); torch.manual_seed(seed)
                if torch.cuda.is_available():
                    torch.cuda.manual_seed_all(seed)
                wav, sr = qmodel.generate_voice_design(
                    text=ref_text, language="Korean", instruct=prompt_text, max_new_tokens=1024,
                )
                y = wav[0].astype(np.float32)
                ac = measure_ref_acoustics(y, sr)
                f0m, p90 = ac["f0_med"], ac["f0_p90"]
                ok_f0 = (f0m is not None and f0_min <= f0m <= f0_max)
                ok_p90 = (p90 is not None and p90 <= p90_max)
                ok_clean = (ac["voiced_ratio"] >= 0.55 and ac["flatness"] <= 0.09 and ac["centroid_hz"] >= 2000.0 and ac["dur"] >= 1.5)
                ok = ok_f0 and ok_p90 and ok_clean
                penalty = (0 if ok else (1 if (ok_f0 and ok_p90) else (2 if ok_clean else 3)))
                rank = (penalty, max(0.0, (p90 or 999.0) - p90_max), abs((f0m or 999.0) - f0_target), ac["flatness"])
                print(
                    f"  [{tag_prefix} {idx} {'PASS' if ok else 'RETRY'}] {cid} ({c['display_name']}) seed={seed} "
                    f"F0={f0m}Hz p90={p90}Hz voiced={ac['voiced_ratio']*100:.0f}% flat={ac['flatness']} cent={ac['centroid_hz']}Hz",
                    flush=True,
                )
                if best is None or rank < best["rank"]:
                    best = {
                        "rank": rank, "y": y, "sr": sr, "ac": ac, "seed": seed,
                        "ok": ok, "prompt": prompt_text, "text": ref_text, "revised": revised,
                    }
                if ok:
                    return True
            return False

        # Round 1: Pure Gemini original prompt + webtoon dialogue across seeds
        passed = try_seeds(r1_seeds, info["prompt"], info["ref_text"], "R1")

        # Round 2: Autonomous Gemini Self-Revision (ONLY if all Round 1 seeds failed; 0% hardcoding)
        if not passed:
            print(f"  [FEEDBACK] {cid} ({c['display_name']}) R1 failed acoustic check -> asking Gemini to self-revise profile...", flush=True)
            try:
                rev_res, _ = call_gemini_self_revise(
                    api_key, c, info["gemini_result"].get("fragments", {}),
                    info["utts"], best["ac"], f0_min, f0_max, p90_max,
                )
                rev_prompt = build_e_structure_v1(rev_res.get("fragments", {}))
                rev_line_id = rev_res.get("ref_line_id", "")
                utt_map = {u["id"]: u["text"] for u in info["utts"]}
                rev_text = utt_map.get(rev_line_id, info["ref_text"])
                revised = True
                try_seeds(ROUND2_SEEDS, rev_prompt, rev_text, "R2")
            except Exception as e:
                print(f"  [WARN] Gemini self-revision skipped ({e}); keeping best R1 candidate.", flush=True)

        dst = ref_dir / f"{cid}_ref.wav"
        sf.write(str(dst), best["y"], best["sr"])
        ac = best["ac"]
        cast_out[cid] = {
            **c,
            "gemini_model": info["model"], "prompt": best["prompt"], "ref_text": best["text"],
            "ref_wav": str(dst), "ref_rel": f"assets/refs/{cid}_ref.wav",
            "seed": best["seed"], "ref_gate_pass": best["ok"], "gemini_self_revised": best["revised"],
            "sr": int(best["sr"]), "gen_seconds": round(time.perf_counter() - t0, 2),
            "ref_f0": ac["f0_med"], "ref_p90": ac["f0_p90"], "ref_dur": ac["dur"],
            "voiced_ratio": ac["voiced_ratio"], "flatness": ac["flatness"], "centroid_hz": ac["centroid_hz"],
            "sha256": hashlib.sha256(dst.read_bytes()).hexdigest(),
        }
        print(
            f"[STAGE 2 {'PASS' if best['ok'] else 'BEST'}] {cid} ({c['display_name']}) | "
            f"F0={ac['f0_med']}Hz | p90={ac['f0_p90']}Hz | voiced={ac['voiced_ratio']*100:.0f}% | "
            f"flat={ac['flatness']} | dur={ac['dur']}s | Centroid={ac['centroid_hz']}Hz | self_revised={best['revised']}",
            flush=True,
        )

    (phase_a / "casting.json").write_text(json.dumps(cast_out, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
