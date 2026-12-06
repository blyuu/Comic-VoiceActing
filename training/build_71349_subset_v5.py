r"""Build LoRA v5 Dataset (Style + Intensity Disentangled Korean Emotion Corpus):
  - Uses all 44 non-anime AI-Hub #71349 zips locally available (28 대화체 + 16 독백체, 29 speakers 20s-60s)
  - 15 PAIRED speakers (recorded in BOTH 대화체 and 독백체) share ONE unified cross-style neutral ref pool
    (enforcing ref_audio != target_audio) so the LM learns pure style disentanglement from a single ref_wav!
  - Control tag schema:
      Narration: (gender, age_tier, narration, neutral|happy|sad|angry)
      Dialogue : (gender, age_tier, dialogue, neutral)
                 (gender, age_tier, dialogue, happy|sad|angry, mild|strong)
        where mild = AI-Hub intensity 1, strong = AI-Hub intensity 2 or 3.
  - Preserves proven v4 symmetric F0 outlier filters (Male <205Hz / Female <330Hz) and reuses v4 16kHz WAV cache.
  - Outputs strictly to D:\Naver-Webtoon\lora-v5\ (zero edits to existing folders).
"""
import io
import json
import math
import os
import re
import random
import shutil
import time
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

TRAIN_ROOT = Path(r"D:\Naver-Webtoon\Data\133.감성 및 발화 스타일 동시 고려 음성합성 데이터\01-1.정식개방데이터\Training")
TS_DIR = TRAIN_ROOT / "01.원천데이터"
TL_DIR = TRAIN_ROOT / "02.라벨링데이터"

V4_WAV_CACHE = Path(r"D:\Naver-Webtoon\rebuild-exp004\webtoon_emotion_subset_v4\wavs")
V3_WAV_CACHE = Path(r"D:\Naver-Webtoon\rebuild-exp004\webtoon_emotion_subset_v3\wavs")

V5_ROOT = Path(r"D:\Naver-Webtoon\lora-v5")
OUT_DIR = V5_ROOT / "webtoon_emotion_subset_v5"
WAV_DIR = OUT_DIR / "wavs"
ZIP_OUT = V5_ROOT / "webtoon_emotion_subset_v5.zip"

TARGET_SR = 16000
MIN_DUR = 1.5
MAX_DUR = 9.5
REF_MIN_DUR = 2.5
REF_MAX_DUR = 5.5
REF_PER_STYLE = 5          # 5 neutral refs per style zip -> 10 unified cross-style refs for paired speakers
VAL_PER_ZIP_EMO = 5

MALE_F0_MAX_HZ = 205.0
MALE_REF_F0_MAX_HZ = 190.0
FEMALE_F0_MAX_HZ = 330.0
FEMALE_REF_F0_MAX_HZ = 290.0
SEED = 42

EMO_MAP = {"무감정": "neutral", "분노": "angry", "슬픔": "sad", "기쁨": "happy"}
STYLE_MAP = {"대화체": "dialogue", "독백체": "narration"}


def age_to_tier(age: int) -> str:
    if age <= 30:
        return "young"
    if age <= 40:
        return "middle"
    return "senior"


def resample_to_16k(audio: np.ndarray, sr: int) -> np.ndarray:
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    audio = audio.astype(np.float32)
    if sr != TARGET_SR:
        g = math.gcd(TARGET_SR, sr)
        audio = resample_poly(audio, TARGET_SR // g, sr // g).astype(np.float32)
    return np.clip(audio, -0.99, 0.99)


def fast_median_f0(y16: np.ndarray, sr: int = 16000):
    """Fast autocorrelation pitch estimator matching build_71349_subset_v4.py."""
    frame_len = 640   # 40ms
    hop = 320         # 20ms
    min_lag = int(sr / 500.0)
    max_lag = int(sr / 60.0)
    f0s = []
    n = len(y16)
    for start in range(0, n - frame_len, hop):
        fr = y16[start:start + frame_len]
        rms = float(np.sqrt(np.mean(fr * fr)))
        if rms < 0.015:
            continue
        fr = fr - np.mean(fr)
        ac = np.correlate(fr, fr, mode="full")[frame_len - 1:]
        if ac[0] <= 1e-8:
            continue
        ac_norm = ac / ac[0]
        seg = ac_norm[min_lag:max_lag]
        if len(seg) == 0:
            continue
        k = int(np.argmax(seg))
        if seg[k] >= 0.45:
            lag = min_lag + k
            f0s.append(sr / float(lag))
    if len(f0s) < 3:
        return None
    return float(np.median(f0s))


def load_tl_records(tl_zip_path: Path, style_kr: str, spk_num: str):
    records = []
    with zipfile.ZipFile(tl_zip_path) as zf:
        for jn in zf.namelist():
            if not jn.endswith(".json"):
                continue
            try:
                data = json.loads(zf.read(jn).decode("utf-8", errors="replace"))
            except Exception:
                continue
            for it in (data if isinstance(data, list) else [data]):
                rec = it.get("reciter", {})
                gender = rec.get("gender", "UNKNOWN")
                age = int(rec.get("age", 20))
                for s in it.get("sentences", []):
                    st = s.get("style", {})
                    emo_kr = st.get("emotion")
                    if emo_kr not in EMO_MAP:
                        continue
                    vp = s.get("voice_piece", {})
                    wav_name = vp.get("filename")
                    dur = float(vp.get("duration") or vp.get("file_duration") or 0.0)
                    text = (s.get("origin_text") or vp.get("tr") or "").strip()
                    if not wav_name or len(text) < 4 or not (MIN_DUR <= dur <= MAX_DUR):
                        continue
                    votes = s.get("votes") or []
                    vals = [v.get("likert_scale") for v in votes if isinstance(v.get("likert_scale"), (int, float))]
                    likert = float(sum(vals) / len(vals)) if vals else 4.0
                    inten = int(st.get("intensity") or 0)
                    records.append({
                        "wav_name": os.path.basename(wav_name),
                        "text": text,
                        "emotion": EMO_MAP[emo_kr],
                        "intensity": inten,
                        "intensity_tier": "none" if EMO_MAP[emo_kr] == "neutral" else ("mild" if inten == 1 else "strong"),
                        "style_kr": style_kr,
                        "style_en": STYLE_MAP[style_kr],
                        "speaker": f"spk{spk_num}",
                        "spk_num": spk_num,
                        "gender": gender,
                        "age": age,
                        "age_tier": age_to_tier(age),
                        "likert": round(likert, 3),
                        "meta_dur": dur,
                    })
    return records


def make_control_tag(gender: str, age_tier: str, style_en: str, emo: str, inten_tier: str) -> str:
    g_tag = "male" if gender == "MALE" else "female"
    if style_en == "narration" or emo == "neutral":
        return f"({g_tag}, {age_tier}, {style_en}, {emo})"
    return f"({g_tag}, {age_tier}, {style_en}, {emo}, {inten_tier})"


def main():
    t0 = time.time()
    ts_zips = sorted(p for p in TS_DIR.glob("TS_*.zip") if "애니체" not in p.name)
    valid_zips = []
    for zp in ts_zips:
        m = re.match(r"TS_([^_]+)_(\d+)\.zip", zp.name)
        if not m:
            continue
        style_kr, spk_num = m.group(1), m.group(2)
        if style_kr not in STYLE_MAP:
            continue
        tlp = TL_DIR / f"TL_{style_kr}_{spk_num}.zip"
        if tlp.exists():
            valid_zips.append((zp, tlp, style_kr, spk_num))

    assert valid_zips, "No valid non-anime TS/TL zips found!"
    print(f"[PRE-FLIGHT OK] Found {len(valid_zips)} non-anime TS+TL zips.", flush=True)

    rng = random.Random(SEED)
    if OUT_DIR.exists():
        shutil.rmtree(OUT_DIR)
    WAV_DIR.mkdir(parents=True, exist_ok=True)

    # Pass 1: Extract & filter neutral refs + target clips per zip, building unified speaker ref pools!
    speaker_ref_pool = defaultdict(list)  # spk_num -> list of (rel_ref, ref_dur, wav_key)
    zip_selected = []                     # list of (style_kr, spk_num, gender, age, age_tier, emo_chosen_dict)
    extracted_info = {}                   # unique_key -> (rel_audio, exact_dur, f0_val)
    f0_rejected_total = 0
    zip_stats = {}

    for ts_path, tl_path, style_kr, spk_num in valid_zips:
        t_z = time.time()
        recs = load_tl_records(tl_path, style_kr, spk_num)
        if not recs:
            continue
        gender = recs[0]["gender"]
        age = recs[0]["age"]
        age_tier = recs[0]["age_tier"]
        is_male = (gender == "MALE")
        f0_cap = MALE_F0_MAX_HZ if is_male else FEMALE_F0_MAX_HZ
        ref_f0_cap = MALE_REF_F0_MAX_HZ if is_male else FEMALE_REF_F0_MAX_HZ

        # Balanced per-emotion quota:
        #   dialogue (28 zips): 55 / emo
        #   narration male (13 zips): 65 / emo
        #   narration female (3 zips): 95 / emo (boosts female narration representation cleanly)
        if style_kr == "대화체":
            per_emo_cap = 55
        else:
            per_emo_cap = 65 if is_male else 95

        with zipfile.ZipFile(ts_path) as ts_zf:
            wav_member_map = {os.path.basename(n): n for n in ts_zf.namelist() if n.lower().endswith(".wav")}
            recs = [r for r in recs if r["wav_name"] in wav_member_map]
            by_emo = defaultdict(list)
            for r in recs:
                by_emo[r["emotion"]].append(r)

            def get_or_extract_16k(r):
                out_name = f"{style_kr}_{spk_num}_{r['wav_name']}"
                out_path = WAV_DIR / out_name
                if out_path.exists():
                    y, sr = sf.read(out_path, dtype="float32")
                    return out_path, f"wavs/{out_name}", len(y) / float(sr), y
                for cache_dir in (V4_WAV_CACHE, V3_WAV_CACHE):
                    cached = cache_dir / out_name
                    if cached.exists():
                        y, sr = sf.read(cached, dtype="float32")
                        if sr == TARGET_SR:
                            return cached, f"wavs/{out_name}", len(y) / float(sr), y
                raw = ts_zf.read(wav_member_map[r["wav_name"]])
                y_raw, sr_raw = sf.read(io.BytesIO(raw), dtype="float32")
                y16 = resample_to_16k(y_raw, sr_raw)
                return None, f"wavs/{out_name}", len(y16) / float(TARGET_SR), y16

            # 1) Build neutral ref pool contribution for this speaker
            neu_cands = [r for r in by_emo["neutral"] if REF_MIN_DUR <= r["meta_dur"] <= REF_MAX_DUR]
            if len(neu_cands) < REF_PER_STYLE:
                neu_cands = list(by_emo["neutral"])
            rng.shuffle(neu_cands)
            neu_cands.sort(key=lambda r: r["likert"], reverse=True)

            local_refs = []
            for r in neu_cands:
                if len(local_refs) >= REF_PER_STYLE:
                    break
                try:
                    cached_p, rel, dur, y16 = get_or_extract_16k(r)
                except Exception:
                    continue
                if float(np.sqrt(np.mean(y16 ** 2))) < 1e-4:
                    continue
                f0 = fast_median_f0(y16)
                if f0 is not None and f0 > ref_f0_cap:
                    f0_rejected_total += 1
                    continue
                out_path = WAV_DIR / Path(rel).name
                if cached_p is not None and cached_p != out_path:
                    shutil.copy2(cached_p, out_path)
                elif not out_path.exists():
                    sf.write(out_path, y16, TARGET_SR, subtype="PCM_16")
                ukey = f"{style_kr}_{spk_num}_{r['wav_name']}"
                extracted_info[ukey] = (rel, round(dur, 4), round(f0, 1) if f0 else None)
                speaker_ref_pool[spk_num].append((rel, round(dur, 4), ukey))
                local_refs.append(ukey)

            assert len(local_refs) >= 2, f"Not enough refs in {ts_path.name}"

            # 2) Select clips per emotion (preserving BOTH mild & strong for dialogue!)
            z_rej = 0
            emo_chosen = {}
            for emo in ["neutral", "angry", "sad", "happy"]:
                cands = list(by_emo[emo])
                rng.shuffle(cands)
                if emo == "neutral":
                    cands.sort(key=lambda r: r["likert"], reverse=True)
                elif style_kr == "대화체":
                    # Interleave mild (intensity=1) and strong (intensity=2,3) equally if both exist
                    milds = sorted([r for r in cands if r["intensity"] == 1], key=lambda r: r["likert"], reverse=True)
                    strongs = sorted([r for r in cands if r["intensity"] in (2, 3)], key=lambda r: r["likert"], reverse=True)
                    others = [r for r in cands if r["intensity"] not in (1, 2, 3)]
                    interleaved = []
                    for i in range(max(len(milds), len(strongs))):
                        if i < len(milds):
                            interleaved.append(milds[i])
                        if i < len(strongs):
                            interleaved.append(strongs[i])
                    cands = interleaved + others
                else:
                    cands.sort(key=lambda r: r["likert"], reverse=True)

                chosen = []
                for r in cands:
                    if len(chosen) >= per_emo_cap:
                        break
                    ukey = f"{style_kr}_{spk_num}_{r['wav_name']}"
                    if ukey in extracted_info:
                        chosen.append((r, ukey))
                        continue
                    try:
                        cached_p, rel, dur, y16 = get_or_extract_16k(r)
                    except Exception:
                        continue
                    if float(np.sqrt(np.mean(y16 ** 2))) < 1e-4 or not (MIN_DUR <= dur <= MAX_DUR + 0.5):
                        continue
                    f0 = fast_median_f0(y16)
                    if f0 is not None and f0 > f0_cap:
                        f0_rejected_total += 1
                        z_rej += 1
                        continue
                    out_path = WAV_DIR / Path(rel).name
                    if cached_p is not None and cached_p != out_path:
                        shutil.copy2(cached_p, out_path)
                    elif not out_path.exists():
                        sf.write(out_path, y16, TARGET_SR, subtype="PCM_16")
                    extracted_info[ukey] = (rel, round(dur, 4), round(f0, 1) if f0 else None)
                    chosen.append((r, ukey))
                emo_chosen[emo] = chosen

            zip_selected.append((ts_path.name, style_kr, spk_num, gender, age, age_tier, emo_chosen, z_rej))
            tot_z = sum(len(v) for v in emo_chosen.values())
            print(f"  [PASS1] {ts_path.name:18s} ({gender:6s}, {age}대/{age_tier:6s}, {style_kr}) clips={tot_z:3d} f0_rej={z_rej:3d} ({time.time()-t_z:.1f}s)", flush=True)

    # Pass 2: Pair every selected clip with the unified speaker_ref_pool (cross-style for paired speakers!)
    all_train, all_val, all_meta = [], [], []
    emo_cnt, gen_cnt, tier_cnt, style_cnt, inten_cnt, tag_cnt = Counter(), Counter(), Counter(), Counter(), Counter(), Counter()
    cross_style_ref_pairs = 0

    for spk_num, pool in speaker_ref_pool.items():
        rng.shuffle(pool)

    for zname, style_kr, spk_num, gender, age, age_tier, emo_chosen, z_rej in zip_selected:
        pool = speaker_ref_pool[spk_num]
        z_train, z_val = 0, 0
        z_emo = Counter()
        for emo, chosen in emo_chosen.items():
            rng.shuffle(chosen)
            val_items = chosen[:VAL_PER_ZIP_EMO]
            train_items = chosen[VAL_PER_ZIP_EMO:]
            for split_name, split_list in [("train", train_items), ("val", val_items)]:
                for idx, (r, ukey) in enumerate(split_list):
                    rel_audio, exact_dur, f0_val = extracted_info[ukey]
                    # Pick ref from unified speaker pool (never identical to target!)
                    ref_rel, ref_dur, ref_ukey = pool[idx % len(pool)]
                    if ref_ukey == ukey:
                        ref_rel, ref_dur, ref_ukey = pool[(idx + 1) % len(pool)]
                    if not ref_ukey.startswith(style_kr):
                        cross_style_ref_pairs += 1

                    tag = make_control_tag(gender, age_tier, r["style_en"], emo, r["intensity_tier"])
                    row = {
                        "audio": rel_audio,
                        "text": f"{tag} {r['text']}",
                        "duration": exact_dur,
                        "ref_audio": ref_rel,
                        "ref_duration": ref_dur,
                    }
                    mrow = {
                        **row,
                        "raw_text": r["text"],
                        "control_tag": tag,
                        "style": r["style_en"],
                        "style_kr": style_kr,
                        "emotion": emo,
                        "intensity": r["intensity"],
                        "intensity_tier": r["intensity_tier"],
                        "speaker": r["speaker"],
                        "gender": gender,
                        "age": age,
                        "age_tier": age_tier,
                        "likert": r["likert"],
                        "f0_median_hz": f0_val,
                        "cross_style_ref": (not ref_ukey.startswith(style_kr)),
                        "split": split_name,
                    }
                    all_meta.append(mrow)
                    if split_name == "train":
                        all_train.append(row); z_train += 1
                    else:
                        all_val.append(row); z_val += 1
                    z_emo[emo] += 1
                    emo_cnt[emo] += 1
                    gen_cnt[gender] += 1
                    tier_cnt[f"{'male' if gender=='MALE' else 'female'}_{age_tier}"] += 1
                    style_cnt[r["style_en"]] += 1
                    inten_cnt[f"{r['style_en']}_{r['intensity_tier']}"] += 1
                    tag_cnt[tag] += 1

        zip_stats[zname] = {
            "gender": gender, "age": age, "age_tier": age_tier, "style": style_kr,
            "train": z_train, "val": z_val, "f0_rejected": z_rej, "emo": dict(z_emo),
        }

    rng.shuffle(all_train)
    rng.shuffle(all_val)

    (OUT_DIR / "train.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in all_train) + "\n", encoding="utf-8")
    (OUT_DIR / "val.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in all_val) + "\n", encoding="utf-8")
    (OUT_DIR / "metadata.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in all_meta) + "\n", encoding="utf-8")

    paired_spks = sorted(k for k, v in speaker_ref_pool.items() if len(v) > REF_PER_STYLE)
    summary = {
        "version": "v5_style_intensity_disentangled_29spk_44zips",
        "male_f0_max_hz": MALE_F0_MAX_HZ,
        "female_f0_max_hz": FEMALE_F0_MAX_HZ,
        "f0_rejected_total": f0_rejected_total,
        "zips_total": len(zip_selected),
        "unique_speakers": len(speaker_ref_pool),
        "paired_style_speakers": len(paired_spks),
        "cross_style_ref_pairs": cross_style_ref_pairs,
        "total_clips": len(all_meta),
        "train_clips": len(all_train),
        "val_clips": len(all_val),
        "total_hours": round(sum(r["duration"] for r in all_meta) / 3600.0, 2),
        "genders": dict(gen_cnt),
        "age_tiers": dict(sorted(tier_cnt.items())),
        "styles": dict(style_cnt),
        "emotions": dict(emo_cnt),
        "style_intensity": dict(sorted(inten_cnt.items())),
        "unique_tags": len(tag_cnt),
        "tags": dict(sorted(tag_cnt.items())),
        "zips": zip_stats,
    }
    (OUT_DIR / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\nPackaging {ZIP_OUT} ...", flush=True)
    with zipfile.ZipFile(ZIP_OUT, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=1) as zf:
        for root_dir, _, files in os.walk(OUT_DIR):
            for fname in sorted(files):
                fpath = Path(root_dir) / fname
                arcname = fpath.relative_to(OUT_DIR.parent)
                zf.write(fpath, arcname=str(arcname).replace("\\", "/"))
    zip_mb = ZIP_OUT.stat().st_size / (1024 * 1024)
    print(f"[DONE] {ZIP_OUT.name}: {zip_mb:.1f} MB in {time.time()-t0:.1f}s!", flush=True)
    print(json.dumps({k: v for k, v in summary.items() if k not in ("zips", "tags")}, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
