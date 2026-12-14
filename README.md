# PawLens Studio

**Local-first Pet Expression, Demeanor & Cat Vocalization Interpretation Studio**  
**本地优先的宠物表情神态与猫咪叫声解读工作台**

[![License: MIT](https://img.shields.io/badge/License-MIT-orange.svg)](./LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](#quick-start--快速启动)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI%20%2B%20FFmpeg-009688.svg)](#architecture--技术架构)

PawLens Studio is a fast, privacy-friendly web studio for interpreting **cat & dog facial expressions, body-language cues, and feline vocalizations ("猫猫叫声解读")** from photos, videos, and audio clips — with zero mandatory cloud API fees and a ~143 KB frontend shell (no 45 MB browser WASM cold-start wait).

PawLens Studio 是一个轻量、本地优先的宠物行为与猫叫声解读 Web 应用：支持上传猫咪/狗狗的照片、视频及独立猫叫音频，自动标注面部关键点与行为线索、推断情绪与社交含义、给出主人回应建议，并支持从猫咪视频中自动抽取音轨做专业声学解读。默认纯本地运行（API 成本为 \$0），同时支持按需接入本地 Ollama 或 OpenAI 兼容多模态大模型增强。

---

## Key Features / 核心功能

### 1. Pet Expression & Demeanor Studio / 宠物表情与神态解读
- **Photo & Video Analysis**: Supports `JPG / PNG / WebP / BMP / AVIF / HEIC / HEIF` photos and `MP4 / MOV / WebM / AVI / MKV / M4V` videos (`<= 60.5s`, `<= 150 MB`), with server-side FFmpeg decoding so mobile uploads work smoothly across desktop browsers.
- **10-Point Visual Annotations**: Renders facial landmarks (eyes, ears, nose, mouth), corner brackets, anti-overlap bilingual callout pills, and a `Labels` toggle.
- **Explainable Behavioral Telemetry**:
  - Confidence score (`0–100%`) and **Valence × Arousal** quadrant plot
  - Quantified per-cue weight bars (Eye Aperture, Ear Carriage, Head Tilt & Yaw, Mouth Aperture, Motion Energy)
  - SVG `±120°` Head-Tilt dial + live Eye/Ear crop zoom lenses
  - Video behavioral timeline segments & Top-5 ranked keyframes
  - Graceful `unclear` degradation on blank/occluded/non-pet frames (never crashes)
- **Interactive Owner Controls**: Species correction (`Auto / Cat / Dog`), Witness Context override, ethology & CatFACS/DogFACS literature citations, playable **Web Speech Voiceover**, `Pro / Cute × Dark / Light` themes, `Bi / 中文 / English` 3-way language switcher, `IndexedDB` saved gallery, annotated JPEG snapshot, and **JSON / Markdown** report export.

### 2. Cat Vocalization Studio / 猫猫叫声解读
- **Standalone Audio + Video Audio-Track Extraction**: Upload `WAV / MP3 / OGG / M4A / WebM / FLAC / AAC` directly, or upload a cat video and jump straight from the expression timeline into the acoustic studio.
- **Bioacoustic DSP Pipeline**: `16 kHz` mono PCM demux, STFT spectrogram, autocorrelation F0 pitch (`75–1500 Hz`), Harmonic-to-Noise Ratio (HNR), spectral centroid/flatness, `20–55 Hz` purr envelope modulation, 13-band MFCC, and VAD burst segmentation.
- **Interactive Acoustic Canvas**: Synchronized Waveform + Magma Spectrogram + glowing F0 pitch contour overlay.
- **9 Vocalization Classes + Safety Guards**: Classifies `meow_solicitation`, `purr`, `trill_chirp`, `chatter`, `yowl_howl`, `hiss_spit`, `growl`, `unclear_vocalization`, and `silence_ambient`, with `non_feline_track` gating on dog videos and clear bilingual errors for silent/corrupt/unsupported inputs.

### 3. Hybrid AI Inference Flexibility / 混合推理引擎与零成本降级
- Configurable precedence: `openai_compatible` → `ollama` (local) → `local_cv_dsp` (offline baseline).
- Works **100% offline out of the box** without any API keys or large model downloads; automatically falls back with an explicit status note if an external provider is unconfigured or unreachable.

---

## Benchmark & Cost Assessment / 复杂度与成本评估

Before building PawLens Studio, we conducted an engineering complexity and API/compute quota assessment against the static WASM reference site (`PawLens`), plus an independent multi-dimension comparison audit:

- [Pre-Build Complexity & Quota Assessment](docs/R1_PAWLENS_COMPLEXITY_AND_QUOTA_ASSESSMENT.md) + [Machine-Readable Quota Model](docs/quota_model.json)
- [Independent Reference Comparison Rubric (94/100 vs. 57/100)](docs/JUDGE_COMPARISON_RUBRIC.md)

| Metric | Reference Static WASM Site | PawLens Studio (Default Local-First) |
|---|---|---|
| Cold-start wire payload | ~37.5 MB (45.8 MB raw `.tflite` + WASM) | **~143 KB** (~260× smaller) |
| Cold photo latency | ~12.2 s | **~0.18 – 0.44 s** |
| Cat vocalization interpretation | None (RMS waveform bar only) | **Full DSP + Spectrogram + 9-class classifier + video demux** |
| Playable voiceover | Text-only | **Web Speech API with EQ visual feedback** |
| Default external API cost | \$0.00 | **\$0.00** (optional Ollama / OpenAI-compatible VLM) |

---

## Quick Start / 快速启动

### Prerequisites / 环境要求
- **Python 3.10+**
- **FFmpeg & FFprobe** installed and available on `PATH` (or configured via `PAWLENS_FFMPEG_BIN` / `PAWLENS_FFPROBE_BIN`)

### 1. Clone & Install Dependencies / 克隆与安装依赖

```bash
git clone https://github.com/Emphir0th/pawlens-studio.git
cd pawlens-studio

python -m venv .venv
# Linux / macOS:
source .venv/bin/activate
# Windows (PowerShell):
# .\.venv\Scripts\Activate.ps1

pip install -r requirements.txt
```

### 2. Run the Server / 启动服务

```bash
uvicorn app.main:app --host 127.0.0.1 --port 8765
```

Or on Windows PowerShell (automatically loads optional `.env`):

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

Then open **http://127.0.0.1:8765** in your browser. Click any of the 12 built-in sample cards on the landing page to test photo, video, and cat vocalization analysis immediately.

### 3. Run the Test Suite / 运行自动化测试

```bash
pytest -v
```

Or on Windows PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File .\run_tests.ps1 -v
```

> Note: End-to-end Playwright browser tests (`tests/test_e2e_playwright.py`) automatically detect system Chrome/Chromium and skip gracefully if no browser executable is installed.

---

## Configuration / 环境变量配置

Copy `.env.example` to `.env` and adjust as needed:

```dotenv
PAWLENS_HOST=127.0.0.1
PAWLENS_PORT=8765

# AI inference mode: auto | local_only | ollama | openai_compatible
PAWLENS_AI_MODE=auto
PAWLENS_ENABLE_OLLAMA=1
PAWLENS_OLLAMA_URL=http://127.0.0.1:11434
PAWLENS_OLLAMA_MODEL=qwen3:30b-a3b

# Optional external OpenAI-compatible VLM endpoint
PAWLENS_OPENAI_API_KEY=
PAWLENS_OPENAI_BASE_URL=https://api.openai.com/v1
PAWLENS_OPENAI_MODEL=gpt-4o-mini
```

See [`.env.example`](.env.example) for FFmpeg binary overrides and custom temp/cache directory options.

---

## Architecture / 技术架构

```text
pawlens-studio/
├── app/
│   ├── main.py              # FastAPI endpoints (/api/health, /api/analyze/media, /api/analyze/audio, ...)
│   ├── config.py            # Cross-platform runtime settings & storage hygiene checks
│   ├── media_io.py          # Chunked upload streaming, 40MP guard, FFmpeg frame/audio extraction
│   ├── vision_analyzer.py   # Facial landmark detection, eye/ear/mouth cues, Valence×Arousal scoring
│   ├── audio_analyzer.py    # 16kHz PCM DSP (STFT, F0, HNR, 20-55Hz purr modulation, MFCC, 9 classes)
│   ├── ai_providers.py      # Configurable OpenAI-compatible / Ollama / local fallback chain
│   ├── knowledge_base.py    # Bilingual ethology dictionary, context overrides & literature citations
│   ├── schemas.py           # Pydantic v2 API contracts
│   └── static/              # ~143KB vanilla ES-module UI, Canvas overlays, Spectrogram, Web Speech
├── docs/                    # R1 complexity & quota assessment, quota_model.json, comparison rubric
├── scripts/                 # Sample & test fixture generator (build_fixtures.py)
└── tests/                   # 36 automated API, audio, storage hygiene & Playwright E2E tests
```

---

## Known Limitations / 已知局限

- **Classical Local CV Sensitivity**: The zero-dependency local visual engine relies on OpenCV Haar cascades and geometric/luminance heuristics for sub-second offline speed; under extreme lighting or tight crops, it is less invariant than dedicated neural animal-landmark models. Enabling an external VLM or local Ollama vision model improves semantic nuance.
- **Bioacoustic Field Calibration**: Built-in cat audio test fixtures are bioacoustic-parameter synthesized waveforms; noisy multi-cat household recordings may benefit from future field-data calibration.

---

## Credits & Disclaimer / 致谢与免责声明

- **Ethology & Bioacoustics**: Informed by CatFACS/DogFACS (Caeiro et al.), feline vocal repertoire research (Schötz et al.), purr mechanics (Remmers & Gautier; Frazer Sissom et al.), and cat slow-blinking studies (Humphrey et al., 2020).
- **Built-in Sample Photos**: Sample cat and dog photographs under `app/static/samples/` are sourced from [Wikimedia Commons](https://commons.wikimedia.org/) (see `scripts/build_fixtures.py` for exact source URLs) and redistributed under their respective Wikimedia Commons licenses; audio clips are synthetically generated by `scripts/build_fixtures.py`.
- **Veterinary Disclaimer**: PawLens Studio provides ethology-informed cues for enrichment and owner understanding only. It is **not** a veterinary diagnostic tool—consult a licensed veterinarian for sudden behavioral or vocalization changes or signs of pain.

## License

Released under the [MIT License](./LICENSE).
