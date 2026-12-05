#!/usr/bin/env python3
"""
REBUILD-EXP-007 (LoRA v4) Dataset Builder — Full-Age & Gender-Balanced LM-Only LoRA:
  - 31 DISTINCT NON-ANIME SPEAKERS across 20s-60s (16 MALE + 15 FEMALE, ZERO 애니체!)
      * young  (20s-30s): 10M + 7F
      * middle (40s)    :  2M + 3F
      * senior (50s-60s):  4M + 5F
  - Identical proven v3 pipeline (LM-Only LoRA, same-speaker neutral ref_audio != audio,
    balanced intensity 2 & 3, 16kHz PCM_16, male F0 < 205Hz)
  - 2 targeted v4 upgrades ONLY:
      1) Age-tier control tag: ({gender}, {age_tier}, {emotion})
         e.g. (male, senior, happy), (female, young, angry)
      2) Female extreme-spike filter: female F0 < 330Hz (ref < 290Hz)
"""

import os, re, io, json, math, time, shutil, random, zipfile
from pathlib import Path
from collections import Counter, defaultdict

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

TRAIN_ROOT = Path(r"D:\Naver-Webtoon\data\133.감성 및 발화 스타일 동시 고려 음성합성 데이터\01-1.정식개방데이터\Training")
TS_DIR = TRAIN_ROOT / "01.원천데이터"
TL_DIR = TRAIN_ROOT / "02.라벨링데이터"
V3_WAV_CACHE = Path(r"D:\Naver-Webtoon\rebuild-exp004\webtoon_emotion_subset_v3\wavs")
V1_WAV_CACHE = Path(r"D:\Naver-Webtoon\rebuild-exp004\webtoon_emotion_subset\wavs")

OUT_DIR = Path(r"D:\Naver-Webtoon\rebuild-exp004\webtoon_emotion_subset_v4")
WAV_DIR = OUT_DIR / "wavs"
ZIP_OUT = Path(r"D:\Naver-Webtoon\rebuild-exp004\webtoon_emotion_subset_v4.zip")

TARGET_SR = 16000
MIN_DUR = 1.5
MAX_DUR = 9.5
REF_MIN_DUR = 2.5
REF_MAX_DUR = 5.5
REF_POOL_SIZE = 10

PER_SPK_EMO_TOTAL = 80   # 75 train + 5 val per speaker x emotion (~9,300 train + 620 val)
VAL_PER_SPK_EMO = 5
MALE_F0_MAX_HZ = 205.0
MALE_REF_F0_MAX_HZ = 190.0
FEMALE_F0_MAX_HZ = 330.0
FEMALE_REF_F0_MAX_HZ = 290.0
SEED = 42

TARGET_ZIPS = [
    # --- Existing 14 non-anime speakers (20s-30s: 10M + 4F) ---
    "TS_대화체_001.zip",  # MALE   20s
    "TS_대화체_002.zip",  # MALE   20s
    "TS_대화체_003.zip",  # MALE   20s
    "TS_대화체_005.zip",  # MALE   20s
    "TS_대화체_056.zip",  # MALE   20s
    "TS_독백체_004.zip",  # MALE   20s
    "TS_대화체_011.zip",  # MALE   30s
    "TS_대화체_013.zip",  # MALE   30s
    "TS_대화체_014.zip",  # MALE   30s
    "TS_대화체_062.zip",  # MALE   30s
    "TS_대화체_007.zip",  # FEMALE 20s
    "TS_대화체_055.zip",  # FEMALE 20s
    "TS_독백체_008.zip",  # FEMALE 20s
    "TS_독백체_016.zip",  # FEMALE 30s
    # --- NEW 6 MALE speakers (40s-60s) ---
    "TS_대화체_021.zip",  # MALE   40s
    "TS_대화체_022.zip",  # MALE   40s
    "TS_대화체_031.zip",  # MALE   50s
    "TS_대화체_032.zip",  # MALE   50s
    "TS_대화체_041.zip",  # MALE   60s
    "TS_대화체_042.zip",  # MALE   60s
    # --- NEW 11 FEMALE speakers (20s-60s) ---
    "TS_대화체_008.zip",  # FEMALE 20s
    "TS_대화체_016.zip",  # FEMALE 30s
    "TS_대화체_017.zip",  # FEMALE 30s
    "TS_대화체_026.zip",  # FEMALE 40s
    "TS_대화체_027.zip",  # FEMALE 40s
    "TS_대화체_029.zip",  # FEMALE 40s
    "TS_대화체_039.zip",  # FEMALE 50s
    "TS_대화체_040.zip",  # FEMALE 50s
    "TS_대화체_046.zip",  # FEMALE 60s
    "TS_대화체_048.zip",  # FEMALE 60s
    "TS_대화체_049.zip",  # FEMALE 60s
]

EMO_MAP = {"무감정": "neutral", "분노": "angry", "슬픔": "sad", "기쁨": "happy"}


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


def fast_median_f0(y16k: np.ndarray) -> float | None:
    sr = TARGET_SR
    rms = float(np.sqrt(np.mean(y16k ** 2) + 1e-12))
    if rms < 1e-4:
        return None
    frame_len = 512
    hop = 400
    min_lag = int(sr / 450.0)
    max_lag = int(sr / 65.0)
    f0s = []
    thr = max(0.01, rms * 0.25)
    for st in range(0, max(0, len(y16k) - frame_len), hop):
        fr = y16k[st:st + frame_len]
        if float(np.sqrt(np.mean(fr ** 2))) < thr:
            continue
        fr = fr - float(np.mean(fr))
        ac = np.correlate(fr, fr, mode="full")[frame_len - 1:]
        if ac[0] <= 1e-9:
            continue
        seg = ac[min_lag:max_lag]
        idx = int(np.argmax(seg))
        if seg[idx] / ac[0] > 0.45:
            f0s.append(sr / float(min_lag + idx))
    return float(np.median(f0s)) if len(f0s) >= 3 else None


def load_tl_records(tl_zip_path: Path, style_dir: str, spk_num: str):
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
                    records.append({
                        "wav_name": os.path.basename(wav_name),
                        "text": text,
                        "emotion": EMO_MAP[emo_kr],
                        "emotion_kr": emo_kr,
                        "intensity": int(st.get("intensity") or 0),
                        "style": style_dir,
                        "speaker": f"spk{spk_num}",
                        "spk_num": spk_num,
                        "gender": gender,
                        "age": age,
                        "age_tier": age_to_tier(age),
                        "likert": round(likert, 3),
                        "meta_dur": dur,
                    })
    return records


def main():
    t0 = time.time()
    # Pre-flight check: verify all 31 TS & TL zips are present before starting
    missing = []
    for zname in TARGET_ZIPS:
        m = re.match(r"TS_([^_]+)_(\d+)\.zip", zname)
        style_dir, spk_num = m.group(1), m.group(2)
        if not (TS_DIR / zname).exists():
            missing.append(zname)
        if not (TL_DIR / f"TL_{style_dir}_{spk_num}.zip").exists():
            missing.append(f"TL_{style_dir}_{spk_num}.zip")
    if missing:
        print(f"[MISSING {len(missing)} FILES] Please finish downloading into {TS_DIR}:")
        for x in missing:
            print(f"  - {x}")
        raise SystemExit(1)

    print(f"[PRE-FLIGHT OK] All {len(TARGET_ZIPS)} TS & TL zips verified!", flush=True)
    rng = random.Random(SEED)
    if OUT_DIR.exists():
        shutil.rmtree(OUT_DIR)
    WAV_DIR.mkdir(parents=True, exist_ok=True)

    all_train, all_val, all_meta = [], [], []
    emo_cnt, gen_cnt, tier_cnt, style_cnt, tag_cnt = Counter(), Counter(), Counter(), Counter(), Counter()
    f0_rejected_total = 0
    zip_stats = {}

    for zname in TARGET_ZIPS:
        ts_path = TS_DIR / zname
        m = re.match(r"TS_([^_]+)_(\d+)\.zip", zname)
        style_dir, spk_num = m.group(1), m.group(2)
        tl_path = TL_DIR / f"TL_{style_dir}_{spk_num}.zip"

        t_z = time.time()
        recs = load_tl_records(tl_path, style_dir, spk_num)
        gender = recs[0]["gender"]
        age = recs[0]["age"]
        age_tier = recs[0]["age_tier"]
        is_male = (gender == "MALE")
        f0_cap = MALE_F0_MAX_HZ if is_male else FEMALE_F0_MAX_HZ
        ref_f0_cap = MALE_REF_F0_MAX_HZ if is_male else FEMALE_REF_F0_MAX_HZ

        with zipfile.ZipFile(ts_path) as ts_zf:
            wav_member_map = {os.path.basename(n): n for n in ts_zf.namelist() if n.lower().endswith(".wav")}
            recs = [r for r in recs if r["wav_name"] in wav_member_map]
            by_emo = defaultdict(list)
            for r in recs:
                by_emo[r["emotion"]].append(r)

            def get_or_extract_16k(r):
                out_name = f"{style_dir}_{spk_num}_{r['wav_name']}"
                out_path = WAV_DIR / out_name
                if out_path.exists():
                    y, sr = sf.read(out_path, dtype="float32")
                    return out_path, f"wavs/{out_name}", len(y) / float(sr), y
                for cache_dir in (V3_WAV_CACHE, V1_WAV_CACHE):
                    cached = cache_dir / out_name
                    if cached.exists():
                        y, sr = sf.read(cached, dtype="float32")
                        if sr == TARGET_SR:
                            return cached, f"wavs/{out_name}", len(y) / float(sr), y
                raw = ts_zf.read(wav_member_map[r["wav_name"]])
                y_raw, sr_raw = sf.read(io.BytesIO(raw), dtype="float32")
                y16 = resample_to_16k(y_raw, sr_raw)
                return None, f"wavs/{out_name}", len(y16) / float(TARGET_SR), y16

            # 1) Build neutral ref pool
            neu_cands = [r for r in by_emo["neutral"] if REF_MIN_DUR <= r["meta_dur"] <= REF_MAX_DUR]
            if len(neu_cands) < REF_POOL_SIZE:
                neu_cands = list(by_emo["neutral"])
            rng.shuffle(neu_cands)
            neu_cands.sort(key=lambda r: r["likert"], reverse=True)

            valid_refs = []
            extracted = {}
            for r in neu_cands:
                if len(valid_refs) >= REF_POOL_SIZE:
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
                extracted[r["wav_name"]] = (rel, round(dur, 4), round(f0, 1) if f0 else None)
                valid_refs.append(r)

            assert len(valid_refs) >= 2, f"Not enough refs in {zname}"
            ref_names = {r["wav_name"] for r in valid_refs}

            # 2) Select PER_SPK_EMO_TOTAL clips per emotion with symmetric F0 outlier filter
            z_train, z_val, z_rej = 0, 0, 0
            z_emo = Counter()
            for emo in ["neutral", "angry", "sad", "happy"]:
                cands = list(by_emo[emo])
                rng.shuffle(cands)
                if emo == "neutral":
                    cands.sort(key=lambda r: (r["wav_name"] in ref_names, r["likert"]), reverse=True)
                else:
                    cands.sort(key=lambda r: (r["intensity"] in (2, 3), r["likert"]), reverse=True)

                chosen = []
                for r in cands:
                    if len(chosen) >= PER_SPK_EMO_TOTAL:
                        break
                    if r["wav_name"] in extracted:
                        chosen.append(r)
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
                    extracted[r["wav_name"]] = (rel, round(dur, 4), round(f0, 1) if f0 else None)
                    chosen.append(r)

                rng.shuffle(chosen)
                val_items = chosen[:VAL_PER_SPK_EMO]
                train_items = chosen[VAL_PER_SPK_EMO:]
                g_tag = "male" if is_male else "female"
                tag = f"({g_tag}, {age_tier}, {emo})"

                for split_name, split_list in [("train", train_items), ("val", val_items)]:
                    for idx, r in enumerate(split_list):
                        rel_audio, exact_dur, f0_val = extracted[r["wav_name"]]
                        ref_c = valid_refs[idx % len(valid_refs)]
                        if ref_c["wav_name"] == r["wav_name"]:
                            ref_c = valid_refs[(idx + 1) % len(valid_refs)]
                        rel_ref, ref_dur, _ = extracted[ref_c["wav_name"]]

                        row = {
                            "audio": rel_audio,
                            "text": f"{tag} {r['text']}",
                            "duration": exact_dur,
                            "ref_audio": rel_ref,
                            "ref_duration": ref_dur,
                        }
                        mrow = {
                            **row, "raw_text": r["text"], "control_tag": tag,
                            "emotion": emo, "intensity": r["intensity"], "style": style_dir,
                            "speaker": r["speaker"], "gender": gender, "age": age, "age_tier": age_tier,
                            "likert": r["likert"], "f0_median_hz": f0_val, "split": split_name,
                        }
                        all_meta.append(mrow)
                        if split_name == "train":
                            all_train.append(row); z_train += 1
                        else:
                            all_val.append(row); z_val += 1
                        z_emo[emo] += 1; emo_cnt[emo] += 1; gen_cnt[gender] += 1
                        tier_cnt[f"{g_tag}_{age_tier}"] += 1
                        style_cnt[style_dir] += 1; tag_cnt[tag] += 1

        zip_stats[zname] = {
            "gender": gender, "age": age, "age_tier": age_tier,
            "train": z_train, "val": z_val, "f0_rejected": z_rej, "emo": dict(z_emo),
        }
        print(f"  [OK] {zname:18s} ({gender:6s}, {age}대/{age_tier:6s}) tr={z_train} va={z_val} f0_rej={z_rej:3d} ({time.time()-t_z:.1f}s)", flush=True)

    rng.shuffle(all_train)
    rng.shuffle(all_val)

    (OUT_DIR / "train.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in all_train) + "\n", encoding="utf-8")
    (OUT_DIR / "val.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in all_val) + "\n", encoding="utf-8")
    (OUT_DIR / "metadata.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in all_meta) + "\n", encoding="utf-8")

    summary = {
        "version": "v4_lm_only_16male_15female_20s_to_60s_age_tagged",
        "male_f0_max_hz": MALE_F0_MAX_HZ,
        "female_f0_max_hz": FEMALE_F0_MAX_HZ,
        "f0_rejected_total": f0_rejected_total,
        "speakers_total": len(TARGET_ZIPS),
        "total_clips": len(all_meta),
        "train_clips": len(all_train),
        "val_clips": len(all_val),
        "total_hours": round(sum(r["duration"] for r in all_meta) / 3600.0, 2),
        "genders": dict(gen_cnt),
        "age_tiers": dict(sorted(tier_cnt.items())),
        "emotions": dict(emo_cnt),
        "styles": dict(style_cnt),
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
    print(json.dumps({k: v for k, v in summary.items() if k != "zips"}, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
