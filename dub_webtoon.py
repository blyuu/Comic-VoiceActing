#!/usr/bin/env python3
"""
Narrative-Aware Expressive Webtoon Dubbing — Unified E2E CLI Pipeline
Usage:
    python dub_webtoon.py --panels ./sample_panels --out ./demo_output
    python dub_webtoon.py --panels ./my_webtoon --out ./my_out --lora-version v4 --device cuda

Stages:
    Stage 1 (VLM OCR)      : Multi-Panel Gemini Flash -> Korean OCR, speaker ID, age tier, emotion arc
    Stage 2 (Phase A Cast) : Multi-Panel Gemini e-structure-v1 -> Qwen3 VoiceDesign 24kHz reference WAVs
    Stage 3 (Phase B Dub)  : VoxCPM2 (2B, DiT Frozen) + LM-Only LoRA v4/v3 + Relative-F0/p90 Auto-QA
    Stage 4 (Web Reader)   : Self-contained offline HTML5 interactive scroll-sync webtoon reader + A/B table
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"


def run_step(py_exe: str, script: Path, args: list[str], title: str):
    cmd = [py_exe, str(script)] + args
    print(f"\n{'='*72}\n[RUN] {title}\n      {' '.join(cmd)}\n{'='*72}", flush=True)
    res = subprocess.run(cmd, env=os.environ.copy())
    if res.returncode != 0:
        raise SystemExit(f"[ERROR] {title} exited with code {res.returncode}")


def main():
    ap = argparse.ArgumentParser(description="End-to-End Automated Webtoon Dubbing CLI (Part A + Part B)")
    ap.add_argument("--panels", default="./cuts", help="Directory containing sequential webtoon panel images (default: ./cuts)")
    ap.add_argument("--out", default="./output", help="Output directory for dubbed audio & interactive index.html (default: ./output)")
    ap.add_argument("--lora-version", choices=["v5", "v4", "v3"], default="v4", help="LoRA adapter version (default: v4 full-age 20s-60s; v5 adds style x intensity)")
    ap.add_argument("--lora-ckpt", default="", help="Optional custom LoRA checkpoint folder path")
    ap.add_argument("--qwen-model", default="Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign", help="HuggingFace ID or local snapshot dir for Qwen3 VoiceDesign")
    ap.add_argument("--voxcpm-model", default="openbmb/VoxCPM2", help="HuggingFace ID or local snapshot dir for VoxCPM2 (2B)")
    ap.add_argument("--voxcpm-src", default="", help="Optional local VoxCPM/src directory to prepend to PYTHONPATH")
    ap.add_argument("--tts-python", default=sys.executable, help="Python executable for Stage 2 (Qwen3-TTS environment)")
    ap.add_argument("--voxcpm-python", default=sys.executable, help="Python executable for Stage 3 (VoxCPM2 environment)")
    ap.add_argument("--device", default="cuda", help="Inference device (cuda / cpu)")
    ap.add_argument("--skip-ocr", action="store_true", help="Skip Stage 1 if phase_a/ocr_script.json already exists")
    ap.add_argument("--skip-cast", action="store_true", help="Skip Stage 2 if phase_a/casting.json already exists")
    ap.add_argument("--no-v0", action="store_true", help="Skip generating Baseline V0 (LoRA OFF) comparison tracks")
    args = ap.parse_args()

    panels_dir = Path(args.panels).resolve()
    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    if not panels_dir.exists():
        raise SystemExit(f"[ERROR] Panels directory not found: {panels_dir}")

    ckpt_map = {"v5": "lora_v5_step600", "v4": "lora_v4_step600", "v3": "lora_v3_step400"}
    default_ckpt = ROOT / "weights" / ckpt_map[args.lora_version]
    lora_ckpt = Path(args.lora_ckpt).resolve() if args.lora_ckpt else default_ckpt

    # Stage 1: Multi-Panel VLM OCR & Narrative Arc
    if not args.skip_ocr:
        run_step(
            sys.executable,
            SRC / "stage1_vlm_ocr.py",
            ["--panels", str(panels_dir), "--out", str(out_dir)],
            "Stage 1 — Multi-Panel VLM OCR & Emotion Arc",
        )

    # Stage 2: Phase A 24kHz VoiceDesign Casting
    if not args.skip_cast:
        run_step(
            args.tts_python,
            SRC / "stage2_phase_a_cast.py",
            ["--out", str(out_dir), "--qwen-model", args.qwen_model, "--device", args.device],
            "Stage 2 — Phase A Multi-Panel Casting (24kHz VoiceDesign)",
        )

    # Stage 3: Phase B Expressive Synthesis + Auto-QA + Reader Build
    s3_args = [
        "--out", str(out_dir),
        "--lora-version", args.lora_version,
        "--lora-ckpt", str(lora_ckpt),
        "--voxcpm-model", args.voxcpm_model,
        "--device", args.device,
    ]
    if args.voxcpm_src:
        s3_args += ["--voxcpm-src", args.voxcpm_src]
    if args.no_v0:
        s3_args += ["--no-v0"]

    run_step(
        args.voxcpm_python,
        SRC / "stage3_expressive_dub.py",
        s3_args,
        f"Stage 3 — Phase B Expressive Dubbing (LM-Only LoRA {args.lora_version} + Auto-QA)",
    )

    print(f"\n[ALL DONE] Open interactive webtoon reader: {out_dir / 'index.html'}")
    print(f"           Open A/B comparison table     : {out_dir / 'compare.html'}")


if __name__ == "__main__":
    main()
