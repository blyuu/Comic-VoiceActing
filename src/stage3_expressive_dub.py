#!/usr/bin/env python3
"""
Stage 3 (Phase B): VoxCPM2 (2B, DiT 100% Frozen) + LM-Only LoRA (v4 / v3)
+ Universal Relative-F0 & p90 Spike Auto-QA Gate + -16 dBFS Mastering.
Calls src/build_reader.py at the end to generate offline interactive index.html + compare.html.
"""
import argparse
import json
import random
import sys
import time
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_reader import build_interactive_pages

SEEDS = [17, 101, 202, 303, 404, 505, 606, 707]


def set_lora_scale(tts_model, scale: float):
    for mod in tts_model._iter_lora_modules():
        base = float(getattr(mod, "_base_scaling", 1.0))
        if isinstance(mod.scaling, torch.Tensor):
            mod.scaling.fill_(base * scale)
        else:
            mod.scaling = base * scale


def trim_and_normalize(wav: np.ndarray, sr: int, target_dbfs: float = -16.0) -> np.ndarray:
    y = wav.astype(np.float32)
    trimmed, _ = librosa.effects.trim(y, top_db=34)
    if len(trimmed) > int(0.15 * sr):
        y = trimmed
    fade = min(int(0.01 * sr), len(y) // 4)
    if fade > 0:
        y[:fade] *= np.linspace(0.0, 1.0, fade, dtype=np.float32)
        y[-fade:] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)
    rms = float(np.sqrt(np.mean(y ** 2) + 1e-12))
    target_rms = 10.0 ** (target_dbfs / 20.0)
    y = y * (target_rms / rms)
    peak = float(np.max(np.abs(y)))
    if peak > 0.92:
        y = y * (0.92 / peak)
    return y


def measure_f0(wav: np.ndarray, sr: int) -> dict:
    dur = round(len(wav) / sr, 2)
    y16 = librosa.resample(wav, orig_sr=sr, target_sr=16000) if sr != 16000 else wav
    f0, vf, _ = librosa.pyin(y16, fmin=55.0, fmax=520.0, sr=16000)
    voiced = f0[vf & np.isfinite(f0)] if (f0 is not None and vf is not None) else np.array([])
    if len(voiced) < 3:
        return {"duration_sec": dur, "f0_p50_hz": None, "f0_p90_hz": None, "f0_max_hz": None}
    return {
        "duration_sec": dur,
        "f0_p50_hz": round(float(np.median(voiced)), 1),
        "f0_p90_hz": round(float(np.percentile(voiced, 90)), 1),
        "f0_max_hz": round(float(np.max(voiced)), 1),
    }


def pick_age_tier(char_info: dict) -> str:
    name = char_info.get("display_name", "")
    age = str(char_info.get("age_group", "")).lower()
    if any(k in name for k in ("할아버지", "할머니", "노인")) or "60" in age or "50" in age or "senior" in age:
        return "senior"
    if "40" in age or "middle" in age:
        return "middle"
    return "young"


def pick_recipe(gender: str, age_tier: str, emo: str) -> tuple[float, float, float, float]:
    """Return (scale, r_min, r_max, p90_max)."""
    p90_max = 330.0 if gender == "female" else 230.0
    if age_tier == "senior" and gender == "male":
        if emo == "happy":
            return (0.70, 0.78, 1.32, 200.0)
        if emo == "angry":
            return (0.75, 0.80, 1.45, 220.0)
        return (0.75, 0.75, 1.25, 200.0)
    if emo == "happy":
        return (0.55 if gender == "female" else 0.70, 0.82, 1.48, p90_max)
    if emo == "angry":
        return (0.75, 0.84, 1.45 if gender == "female" else 1.65, p90_max)
    if emo == "sad":
        return (0.75, 0.75, 1.35, p90_max)
    return (0.80, 0.76, 1.30, p90_max)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--lora-version", choices=["v5", "v4", "v3"], default="v4")
    ap.add_argument("--lora-ckpt", required=True)
    ap.add_argument("--voxcpm-model", default="openbmb/VoxCPM2")
    ap.add_argument("--voxcpm-src", default="")
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--no-v0", action="store_true")
    args = ap.parse_args()

    if args.voxcpm_src:
        sys.path.insert(0, args.voxcpm_src)

    from voxcpm import VoxCPM
    from voxcpm.model.voxcpm2 import LoRAConfig as LoRAConfigV2

    out_dir = Path(args.out)
    phase_a = out_dir / "phase_a"
    dub_dir = out_dir / "assets" / "audio_dub"
    v0_dir = out_dir / "assets" / "audio_v0"
    dub_dir.mkdir(parents=True, exist_ok=True)
    v0_dir.mkdir(parents=True, exist_ok=True)

    ocr = json.loads((phase_a / "ocr_script.json").read_text(encoding="utf-8"))
    cast = json.loads((phase_a / "casting.json").read_text(encoding="utf-8"))

    lora_cfg_data = json.loads((Path(args.lora_ckpt) / "lora_config.json").read_text(encoding="utf-8"))["lora_config"]
    lora_cfg = LoRAConfigV2(**lora_cfg_data)
    local_only = Path(args.voxcpm_model).exists()
    model = VoxCPM.from_pretrained(
        args.voxcpm_model, load_denoiser=False, optimize=False, device=args.device,
        local_files_only=local_only, lora_config=lora_cfg, lora_weights_path=args.lora_ckpt,
    )
    sr = model.tts_model.sample_rate
    t0 = time.time()

    # Optional Baseline V0 (LoRA OFF) — reuse already generated WAVs if resuming
    v0_res = {}
    if not args.no_v0:
        model.tts_model.set_lora_enabled(False)
        for l in ocr["lines"]:
            lid = l["line_id"]
            v0_path = v0_dir / f"{lid}.wav"
            if v0_path.exists():
                wav, wav_sr = sf.read(v0_path)
                v0_res[lid] = measure_f0(wav.astype(np.float32), wav_sr)
                continue
            c = cast[l["character_id"]]
            random.seed(101); np.random.seed(101); torch.manual_seed(101)
            wav = model.generate(
                text=l["text"], reference_wav_path=c["ref_wav"],
                cfg_value=2.0, inference_timesteps=10, max_len=512,
                retry_badcase=True, retry_badcase_max_times=2, seed=101,
            )
            wav = trim_and_normalize(wav, sr, -16.0)
            sf.write(v0_path, wav, sr, subtype="PCM_16")
            v0_res[lid] = measure_f0(wav, sr)

    # Expressive Synthesis with LM-Only LoRA + Universal p90 Auto-QA Gate
    model.tts_model.set_lora_enabled(True)
    rows = []
    for l in ocr["lines"]:
        lid = l["line_id"]
        c = cast[l["character_id"]]
        gender = c["gender"]
        age_tier = pick_age_tier(c)
        emo = l["lora_emotion"]
        ref_f0 = float(c["ref_f0"] or (215.0 if gender == "female" else 115.0))
        scale, r_min, r_max, p90_max = pick_recipe(gender, age_tier, emo)
        set_lora_scale(model.tts_model, scale)

        abs_min = 155.0 if gender == "female" else 72.0
        abs_max = 330.0 if gender == "female" else (145.0 if age_tier == "senior" else 195.0)
        f0_min = max(abs_min, ref_f0 * r_min)
        f0_max = min(abs_max, ref_f0 * r_max)
        f0_target = (f0_min + f0_max) / 2.0
        n_chars = len([ch for ch in l["text"] if not ch.isspace()])
        dur_min = max(0.65, n_chars * 0.065)
        dur_max = max(2.8, n_chars * 0.38 + 1.0)
        if args.lora_version == "v5":
            style = l.get("v5_style") or ("narration" if l.get("kind") in ("narration", "thought") else "dialogue")
            intensity = l.get("lora_intensity") or ("none" if emo == "neutral" else "mild")
            if style == "narration" or emo == "neutral":
                tag = f"({gender}, {age_tier}, {style}, {emo})"
            else:
                inten = "mild" if intensity == "mild" else "strong"
                tag = f"({gender}, {age_tier}, dialogue, {emo}, {inten})"
        elif args.lora_version == "v4":
            tag = f"({gender}, {age_tier}, {emo})"
        else:
            tag = f"({gender}, {emo})"

        best = None
        for idx, seed in enumerate(SEEDS, start=1):
            random.seed(seed); np.random.seed(seed); torch.manual_seed(seed)
            wav = model.generate(
                text=f"{tag} {l['text']}", reference_wav_path=c["ref_wav"],
                cfg_value=2.0, inference_timesteps=10, max_len=512,
                retry_badcase=True, retry_badcase_max_times=2, seed=seed,
            )
            wav = trim_and_normalize(wav, sr, -16.0)
            ac = measure_f0(wav, sr)
            p50, p90, dur = ac["f0_p50_hz"], ac["f0_p90_hz"], ac["duration_sec"]
            ok_p50 = (p50 is not None and f0_min <= p50 <= f0_max)
            ok_p90 = (p90 is not None and p90 <= p90_max)
            ok_dur = (dur_min <= dur <= dur_max)
            ok = ok_p50 and ok_p90 and ok_dur
            penalty = 0 if ok else (1 if (ok_p50 and ok_p90) else (2 if ok_p90 else 3))
            rank = (penalty, max(0.0, (p90 or 999.0) - p90_max), abs((p50 or 999.0) - f0_target))
            if best is None or rank < best["rank"]:
                best = {"rank": rank, "wav": wav, "ac": ac, "seed": seed, "ok": ok, "tries": idx}
            if ok:
                break

        sf.write(dub_dir / f"{lid}.wav", best["wav"], sr, subtype="PCM_16")
        rows.append({
            "line_id": lid, "panel": l["panel"], "speaker": c["display_name"],
            "gender": gender, "age_tier": age_tier, "kind": l["kind"],
            "scene_emotion": l["scene_emotion"], "lora_emotion": emo, "tag": tag,
            "ref_f0": ref_f0, "text": l["text"],
            "v0_p50_hz": v0_res.get(lid, {}).get("f0_p50_hz"),
            "dub_p50_hz": best["ac"]["f0_p50_hz"], "dub_p90_hz": best["ac"]["f0_p90_hz"],
            "dub_dur": best["ac"]["duration_sec"], "tries": best["tries"], "pass": best["ok"],
        })
        print(f"  [{'PASS' if best['ok'] else 'BEST'}] {lid} ({c['display_name']} | {tag}) p50={best['ac']['f0_p50_hz']}Hz p90={best['ac']['f0_p90_hz']}Hz tries={best['tries']}")

    build_interactive_pages(out_dir, ocr, cast, rows, lora_version=args.lora_version, has_v0=not args.no_v0)
    n_pass = sum(1 for r in rows if r["pass"])
    (out_dir / "generation_report.json").write_text(json.dumps({
        "lora_version": args.lora_version, "lora_ckpt": args.lora_ckpt,
        "elapsed_sec": round(time.time() - t0, 1),
        "gate_passed": n_pass, "total": len(rows), "lines": rows,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[STAGE 3 OK] {n_pass}/{len(rows)} Auto-QA PASS in {round(time.time()-t0, 1)}s -> {out_dir}")


if __name__ == "__main__":
    main()
