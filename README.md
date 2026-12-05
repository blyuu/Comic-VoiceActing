<div align="center">

# Comic-VoiceActing

**Narrative-Aware Expressive Webtoon Dubbing Pipeline**  
웹툰 컷 이미지에서 캐릭터별 24kHz 보이스 캐스팅(Part A)과 서사 기반 감정 더빙(Part B), 오프라인 HTML5 인터랙티브 웹툰 리더까지 자동 생성하는 멀티모달 파이프라인

[![Live Demo](https://img.shields.io/badge/Live_Demo-blyuu.github.io-00C73C?style=for-the-badge)](https://blyuu.github.io/Comic-VoiceActing/)
[![Audio Evolution](https://img.shields.io/badge/Audio_Evolution-Gen_1_to_Gen_5-181B20?style=for-the-badge)](https://blyuu.github.io/Comic-VoiceActing/evolution/)
[![LoRA v4](https://img.shields.io/badge/LM--Only_LoRA_v4-28.2_MB-008F2B?style=for-the-badge)](./weights/lora_v4_step600)

<br>

| Interactive Webtoon Reader (3-Way Model Switch) | Progressive Audio Evolution (`Gen 1 → Gen 5`) |
| :---: | :---: |
| [<img src="./assets/preview_reader.png" width="420" alt="Interactive Webtoon Reader">](https://blyuu.github.io/Comic-VoiceActing/demo-female/) | [<img src="./assets/preview_evolution.png" width="420" alt="Audio Evolution Page">](https://blyuu.github.io/Comic-VoiceActing/evolution/) |

</div>

---

## Live Demos

별도 설치나 GPU 없이 브라우저에서 인터랙티브 데모를 바로 체험할 수 있습니다.

| 항목 | 설명 | 링크 |
|---|---|---|
| **Demo Hub** | 전체 웹 데모 통합 랜딩 페이지 | [blyuu.github.io/Comic-VoiceActing](https://blyuu.github.io/Comic-VoiceActing/) |
| **Audio Evolution** | `Gen 1`부터 `Gen 5`까지 동일 대사 오디오 진화 비교 | [blyuu.github.io/Comic-VoiceActing/evolution](https://blyuu.github.io/Comic-VoiceActing/evolution/) |
| **Original Male Demo** | 오리지널 IP 〈규격 외 각성자〉 남성판 (20대사) | [blyuu.github.io/Comic-VoiceActing/demo-male](https://blyuu.github.io/Comic-VoiceActing/demo-male/) |
| **Original Female Demo** | 오리지널 IP 〈규격 외 각성자〉 여성판 (15대사 · 3-Way 비교) | [blyuu.github.io/Comic-VoiceActing/demo-female](https://blyuu.github.io/Comic-VoiceActing/demo-female/) |

---

## Pipeline Overview

```text
cuts/*.png (웹툰 컷 이미지 폴더)
  │
  ├─ Stage 1 (src/stage1_vlm_ocr.py)
  │    Multi-Panel Gemini Flash (temp=0.0): 전 컷 동시 OCR · 화자 귀속 · 성별/연령(teen~60s+) · 4감정 추출
  │
  ├─ Stage 2 (src/stage2_phase_a_cast.py)
  │    영구 음색 프로필(e-structure-v1) 생성 + Qwen3-TTS-12Hz-1.7B-VoiceDesign 24kHz 기준 원음 생성
  │
  ├─ Stage 3 (src/stage3_expressive_dub.py)
  │    VoxCPM2 (2B, DiT/VAE 동결) + LM-Only LoRA v4 (28.2MB) + 상대 F0 / p90 Auto-QA Gate + -16 dBFS 마스터링
  │
  └─ Stage 4 (src/build_reader.py)
       오프라인 HTML5 인터랙티브 스크롤 웹툰 리더 (index.html) 및 V0/LoRA 비교표 (compare.html) 자동 생성
```

---

## Quick Start

### 1. Environment Setup

```bash
git clone https://github.com/blyuu/Comic-VoiceActing.git
cd Comic-VoiceActing

cp .env.example .env
# .env 파일에 GEMINI_API_KEY 설정 후 환경변수 로드

pip install -r requirements.txt
# Stage 2 (Qwen3-TTS): pip install qwen-tts
# Stage 3 (VoxCPM2):   git clone https://github.com/OpenBMB/VoxCPM && pip install -e VoxCPM
```

### 2. Run End-to-End Dubbing

1. [`cuts/`](./cuts/README.md) 폴더에 웹툰 컷 이미지(`01.png`, `02.png`, ...)를 순서대로 넣습니다.
2. 아래 명령어를 실행합니다 *(기본 입력 `./cuts`, 기본 출력 `./output`, 기본 어댑터 `LoRA v4`)*:

```bash
python dub_webtoon.py
```

- 동봉된 오리지널 샘플 5컷([`sample_panels/`](./sample_panels))으로 바로 테스트:
```bash
python dub_webtoon.py --panels ./sample_panels --out ./demo_output
```

- Stage 2(`qwen-tts`)와 Stage 3(`voxcpm`) 가상환경을 분리해 실행하는 경우:
```bash
python dub_webtoon.py \
  --panels ./cuts \
  --out ./output \
  --tts-python /path/to/tts-env/bin/python \
  --voxcpm-python /path/to/voxcpm-env/bin/python \
  --lora-version v4
```

실행 완료 후 `./output/index.html`을 브라우저로 열면 스크롤 자동 재생 더빙 웹툰을 확인할 수 있습니다.

---

## Included LoRA Checkpoints & Training Code

본 저장소에는 `OpenBMB/VoxCPM2 (2B)`의 `Local DiT`와 `AudioVAE`를 동결하고 LM Attention(`q/k/v/o_proj`, `7.37M params = 0.37%`)만 학습한 경량 LoRA 어댑터와 학습 코드가 포함되어 있습니다.

| Checkpoint | Path | Size | Training Set (NIA AI-Hub #71349 정제본) | Best Val Loss |
|---|---|---:|---|---:|
| **LoRA v4 (Default)** | [`weights/lora_v4_step600`](./weights/lora_v4_step600) | 28.2 MB | 31명 비애니 (20~60대 · 9,764클립 · F0 정제 -4,028) | `0.8042` (`@step 600`) |
| **LoRA v3 (Step 400)** | [`weights/lora_v3_step400`](./weights/lora_v3_step400) | 28.2 MB | 14명 비애니 (20~30대 · 4,945클립 · F0 정제 -1,489) | `0.8056` (`@step 400`) |
| **LoRA v3 (Step 600)** | [`weights/lora_v3_step600`](./weights/lora_v3_step600) | 28.2 MB | 14명 비애니 (20~30대 · 4,945클립 · F0 정제 -1,489) | `0.8020` (`@step 600`) |

- 데이터셋 정제·층화 분할 스크립트: [`training/build_71349_subset_v4.py`](./training/build_71349_subset_v4.py)
- Colab 학습 노트북 (`fp32 → bf16` 메모리 패치 포함): [`training/colab_voxcpm2_lora_v4_train.ipynb`](./training/colab_voxcpm2_lora_v4_train.ipynb)
- 학습 로그 및 통계: [`training/logs/`](./training/logs), [`training/v4_dataset_summary.json`](./training/v4_dataset_summary.json)

---

## Evaluation Summary

3개 학습 미사용(Unseen) 웹툰 벤치마크(총 47대사 · 121개 비교 트랙)에 대한 객관 지표 요약입니다. 전체 측정 로그는 [`evaluation/objective_benchmark.json`](./evaluation/objective_benchmark.json)에서 확인할 수 있습니다.

| Test Benchmark (Unseen) | Comparison | Whisper CER (↓) | Independent CAM++ SECS (↑) | p90 Spike Rate (↓) |
|---|---|---:|---:|---:|
| Original Male (20 lines) | `v4.2` → `LoRA v3` | `0.81%` → `0.81%` | `0.585` → `0.636` | `5.0%` → `0.0%` |
| Original Female (15 lines) | `Orig / QwenVL` → `Gemini 24kHz + v3` | `1.12%` → `0.56%` | `0.628` → `0.609` | `46.7%` → `20.0%` |
| Real Webtoon (12 lines) | `Base V0 / v3` → `LoRA v4 (+p90)` | `11.84%` → `9.21%` | `0.631` → `0.691` | `27.3%` → `8.3%` |
| **All Unseen (47 lines)** | **Baselines → Proposed Final** | **`3.28%` → `2.56%`** | **`std 0.114 → 0.095`** | **-** |

---

## Repository Structure

```text
Comic-VoiceActing/
├── dub_webtoon.py                        # E2E CLI entrypoint (default: ./cuts -> ./output)
├── cuts/                                 # Input panel directory (user images are gitignored)
│   └── README.md
├── src/
│   ├── stage1_vlm_ocr.py                 # Multi-panel VLM OCR, speaker attribution & emotion arc
│   ├── stage2_phase_a_cast.py            # e-structure-v1 voice profiling & 24kHz ref synthesis
│   ├── stage3_expressive_dub.py          # VoxCPM2 + LM-Only LoRA v4/v3 & Auto-QA gate
│   └── build_reader.py                   # Offline HTML5 interactive scroll reader generator
├── training/
│   ├── build_71349_subset_v4.py          # Dataset filtering, F0 outlier removal & stratified split
│   ├── colab_voxcpm2_lora_v4_train.ipynb # LoRA v4 training notebook
│   ├── v4_dataset_summary.json           # Curated dataset statistics
│   └── logs/                             # Training/validation convergence logs
├── weights/                              # Lightweight LoRA safetensors (28.2 MB each)
├── evaluation/                           # Objective benchmark JSON, RealWebtoon metrics & 31-paper index
├── sample_panels/                        # 5 IP-safe original sample panels
├── assets/                               # README preview screenshots
└── docs/                                 # GitHub Pages static site (hub, evolution, male/female demos)
```

---

## IP & Data Policy

- 공개 저장소 및 GitHub Pages에는 직접 제작한 오리지널 웹툰 〈규격 외 각성자〉 이미지·오디오만 포함했습니다.
- 외부 상업 웹툰 10컷 검증은 순수 추론(모델 학습 0%)으로만 수행했으며, 원고 이미지 및 오디오는 저장소에 포함하지 않았습니다.
- NIA AI-Hub #71349 원음 데이터는 라이선스 준수를 위해 저장소에 포함하지 않으며, 전처리 코드와 요약 통계만 제공합니다.
