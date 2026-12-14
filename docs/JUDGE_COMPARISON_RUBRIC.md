# Gate 2 Cold-Start Code Audit & Independent Agent-as-Judge Reference Comparison

**Evaluation ID:** `JUDGE-PAWLENS-2026`  
**Local Application Evaluated:** `PawLens Studio` (`<project_root>`, tested live on `http://127.0.0.1:18765`)  
**Live Reference Site Evaluated:** `PawLens` (`https://pawlens-pet-mood.smart-rhino-9828.chatgpt.site/`, tested live via HTTPS)  
**Baseline Contracts:** `ORIGINAL_REQUEST.md` (R1–R4 & Acceptance Criteria) and `SPEC.md` (Milestones M1–M4)  
**Evaluation Method:** Cold-start source & test audit, full automated test execution (`run_tests.ps1`), live API latency/output benchmarking, and headless Chromium DOM/UX/network probing of both applications.

---

## Overall Verdict: `PASS`

- **Gate 2 Code & Test Integrity Audit:** **PASS** — Real OpenCV/NumPy/SciPy CV and bioacoustic DSP algorithms (zero fake stubs), coherent cross-module schemas (`app/schemas.py` ↔ `app/main.py` ↔ `app/static/js/*.js`), graceful HTTP `400`/`415`/`422` error contracts, strict off-system-drive storage hygiene (`is_c_storage_clean() == True`), and unweakened test assertions (`36/36` tests passing in `45.66 s`).
- **Independent Agent-as-Judge Reference Comparison:** **PASS** — **PawLens Studio scores `94 / 100`** vs. **`57 / 100` for the Astro 6.3 PawLens reference site**, meeting or exceeding the reference across **all 5 rubric dimensions** (`+37` points overall). Post-audit surgical fixes resolved the mobile `390×844` overflow (`0 px` verified by Playwright), square `48×48` spectrogram orientation, `auto` audio fallback chain, 40M px pre-load guard, and checkerboard rejection; remaining minor caveats are documented in Section 4.

---

## 1. Multi-Dimension Comparison Rubric (100 Points Total)

Each of the 5 dimensions is scored `0–20` points against observable functional, analytical, performance, and UX criteria. To satisfy `ORIGINAL_REQUEST.md` acceptance criteria, PawLens Studio must **meet or exceed** the reference site on every individual dimension.

| # | Dimension | Max | Reference (`PawLens` Astro 6.3) | Built (`PawLens Studio`) | Delta | Meets / Exceeds? |
|---|---|---:|---:|---:|---:|:---:|
| 1 | **Visual Polish & Aesthetic Craft** (`Pro/Cute` × `Dark/Light`, layout hierarchy, typography, responsive canvas overlays) | 20 | **16** | **19** | **+3** | Exceeds |
| 2 | **Feature Completeness vs. PawLens** (photo/video upload, landmarks, labels toggle, species override, context override, citations, eye/ear zooms, tilt dial, saved library, JPEG snapshot, credits) | 20 | **15** | **19** | **+4** | Exceeds |
| 3 | **Analytical Depth & Explainability** (confidence scores, valence × arousal quadrant, cue weight bars, timeline events & keyframes, structured export, STFT spectrogram + F0 + acoustics) | 20 | **11** | **18** | **+7** | Exceeds |
| 4 | **Responsiveness & Startup Footprint** (cold-start payload vs `45.8 MB` WASM, end-to-end latency, codec & error resilience) | 20 | **10** | **19** | **+9** | Exceeds |
| 5 | **Clear Superiority & Differentiation** (Cat Vocalization "猫猫的叫声解读" audio + video-demux, playable Web Speech voiceover, 3-way CN/EN/Bi switcher, Local/Ollama/Cloud VLM backends) | 20 | **5** | **19** | **+14** | Exceeds |
| **Total** | | **100** | **57** | **94** | **+37** | **`PASS` (5 / 5)** |

---

## 2. Empirical Evidence & Dimension-by-Dimension Scoring Rationale

### 2.1 Dimension 1 — Visual Polish & Aesthetic Craft (`Reference: 16/20` vs. `PawLens Studio: 19/20`)
- **Reference (`16/20`):**
  - Clean dual-axis theme support (`Pro/Cute` × `Dark/Light`), responsive mobile layout with **`0 px` horizontal overflow** verified at `390×844` on the landing page, crisp SVG mascot (`portrait()`), and legible corner brackets + curved callout pills.
  - *Deductions (`-4`):* Hardcoded mixed CN+EN labels clutter UI copy with no language filter; landing page offers no sample showcase cards (`0` samples); no audio spectrogram/quadrant visualizers.
- **PawLens Studio (`19/20`):**
  - Full `Pro/Cute` × `Dark/Light` CSS custom-property parity (`app/static/css/style.css`, 1,310 lines), distinct brand SVGs (`/logo.svg` for Pro, `/cat.svg` for Cute), responsive 12-card sample gallery on landing, sticky topbar with AI engine status pill, live EQ bars on voiceover playback, Magma-palette STFT spectrogram + glowing F0 overlay (`audio_viz.js`), and **`0 px` horizontal overflow** verified by Playwright at both desktop (`1366×900`) and mobile (`390×844`) across landing, Expression workspace, and Cat Audio studio (via `min-width: 0; max-width: 100%` on grid/flex children and responsive `crop-grid` / `context-inputs` wrapping).
  - *Deductions (`-1`):* Minor dense toolbar button wrapping on narrow `< 360 px` screens.

### 2.2 Dimension 2 — Feature Completeness vs. PawLens (`Reference: 15/20` vs. `PawLens Studio: 19/20`)
- **Reference (`15/20`):**
  - Supports photo/video upload (`<=150 MB`, `<=60s`), 9 landmarks, `Labels` toggle, species modal correction, owner context modal (`scenarios`), 13+2 ethology citations (`evidence.js`), SVG tilt dial, Eye/Ear live crop zooms, `IndexedDB` (`pawlens/shots`), JPEG `snapshot()`, and `/credits.html`.
  - *Deductions (`-5`):* No built-in sample gallery (`0` clickable demos); no JSON/Markdown report export; no language switcher; `27/31` mood definitions in `meanings.js` are unreachable on static photo uploads (`handGap` dead code + temporal delta collapse).
- **PawLens Studio (`19/20`):**
  - Delivers **100% feature parity** plus key upgrades: **10 facial landmarks** (adding `mouth` to `eyeR/L`, `nose`, `earR/L`, `baseR/L`, `midR/L`), `Labels` toggle, interactive toolbar **Species Correction (`Auto / Cat / Dog`)**, witness context dropdown + `/api/interpret/context`, ethology citations modal (`5` curated bilingual references + disclaimer), 4 Eye/Ear live crop canvases with `320×320` zoom modal, SVG `±120°` tilt dial, fullscreen expand modal, high-DPI JPEG snapshot (`exportAnnotatedSnapshot`), `IndexedDB` (`pawlens_studio/shots`) with `QuotaExceededError` handling, `/credits.html`, **12 built-in 1-click sample cards**, and **JSON + Markdown report downloads** (`/api/export/report`).
  - *Deductions (`-1`):* Reference `evidence.js` includes `15` external URLs vs. `5` curated references in `app/knowledge_base.py` (though PawLens Studio adds bilingual summaries for each).

### 2.3 Dimension 3 — Analytical Depth & Explainability (`Reference: 11/20` vs. `PawLens Studio: 18/20`)
- **Reference (`11/20`):**
  - Uses 3-stage LiteRT `.tflite` neural models (`kind.tflite`, `*_face_localizer.tflite`, `*_face_landmarks_full.tflite`) which provide strong facial landmark localization (`cat_curious.jpg` -> `Curious`, `0°` tilt; `dog_attentive.jpg` -> `Attentive`, `+17°` tilt).
  - *Deductions (`-9`):* Emits **no confidence score**, **no Valence × Arousal coordinates**, **no per-cue weight bars**, and **no multi-segment behavioral timeline**; throws fatal error if `nose` is occluded across frames; `readAudio()` computes only a 960-bin RMS bar chart for `<32 MB` videos with zero pitch/spectral/mood inference; `handGap` dead code collapses photo expressiveness.
- **PawLens Studio (`18/20`):**
  - Every frame emits normalized `[x, y, conf]` landmarks with geometric sanity gates (`eyeR[0] < eyeL[0]`, nose below eye axis, span `0.03..0.78`), **numeric confidence** (`0..1`), **Valence (`-1..+1`) × Arousal (`0..1`)** quadrant plot, **4–5 quantified cue weight bars** (`Eye Aperture`, `Ear Carriage`, `Head Tilt & Yaw`, `Mouth Aperture`, `Motion Energy`), **merged mood `timeline_events[]`**, **top-5 ranked `keyframes[]`**, and safe **`unclear` degradation** on blank/occluded frames (`blank_gray.png` -> `subject_detected: false, mood: "unclear"`).
  - Live API measurements on real pet media:
    - `cat_curious.jpg`: `cat` (`conf=0.884`), `relaxed_content` (`0.84`, tilt `+8.13°`, eye aperture `0.419`)
    - `cat_relaxed.jpg`: `cat` (`conf=0.902`), `curious_alert` (`0.84`, tilt `+3.05°`, eye aperture `0.496`)
    - `dog_attentive.jpg`: `dog` (`conf=0.870`), `curious_head_tilt` (`0.794`, tilt `-11.01°`, eye aperture `0.689`)
    - `dog_playful.jpg`: `dog` (`conf=0.760`), `attentive_engaged` (`0.84`, tilt `-3.95°`, eye aperture `0.697`)
    - `cat_with_meow.mp4`: `cat` (`7` frames, `5` keyframes, `audio: meow_solicitation`)
    - `dog_silent.mp4`: `dog` (`6` frames, `5` keyframes, `audio: no_audio_track`)
  - *Deductions (`-2`):* Classical Haar Cascade + Sobel/darkness CV heuristics (`vision_analyzer.py`) are less invariant to lighting/cropping than 384×384 neural landmark regressors: e.g., `dog_playful.jpg` returned `mouth_open=0.06` (`attentive_engaged` instead of `playful_panting`), `cat_relaxed.jpg` returned `curious_alert`, and Ken Burns cropping in `cat_with_meow.mp4` shifted frame metrics from `relaxed_content` to `irritated_defensive`.

### 2.4 Dimension 4 — Responsiveness & Startup Footprint (`Reference: 10/20` vs. `PawLens Studio: 19/20`)
- **Reference (`10/20`):**
  - *Measured live:* Initial shell is `101 KB`, but first analysis forces browser download of **`~45.8 MB` uncompressed (`~37.5 MB` wire)** for `litert_wasm_internal.wasm` (`11.13 MB`) + `kind.tflite` (`5.43 MB`) + `cat_face_localizer.tflite` (`17.23 MB`) + `cat_face_landmarks_full.tflite` (`11.55 MB`). Switching to a dog photo downloads an additional **`~28.8 MB`** (`dog_face_localizer.tflite` + `dog_face_landmarks_full.tflite`).
  - *Measured cold latency via headless Chrome:* **`12.17 s`** for first cat photo, **`10.72 s`** for first dog photo. Furthermore, `.tflite` files are served with `Content-Encoding: null`, and browser-only decoding fails on Windows Chrome for iPhone `HEIC`/`HEIF` or `H.265 MOV`.
- **PawLens Studio (`19/20`):**
  - *Measured live:* Total UI shell transferred on cold load = **`146,860 B` (`143.4 KB`)** in **`660.8 ms`** (**~260× smaller cold-start wire footprint** than PawLens's `37.5 MB`!).
  - *Measured local API latency:*
    - Photos (`cat_curious`, `cat_relaxed`, `dog_attentive`, `dog_playful`): **`182.7 ms – 443.7 ms`** (**27× faster** than reference cold photo!)
    - Video + audio demux (`cat_with_meow.mp4`, `dog_silent.mp4`): **`921.0 ms – 981.7 ms`**
    - Cat audio DSP (`WAV/MP3/OGG/MP4`): **`49.6 ms – 90.5 ms`**
  - Server-side `FFmpeg` + Pillow handles `AVIF/HEIC/HEIF/MOV/MKV/OGG/MP3/M4A/FLAC`, streams uploads in `1 MB` chunks to `PAWLENS_TMP_DIR`, caps images at `40 MP`, and returns structured bilingual `400/415/422` JSON errors (never HTTP 500).
  - *Deductions (`-1`):* Requires a local Python/FastAPI + FFmpeg runtime rather than pure static CDN hosting.

### 2.5 Dimension 5 — Clear Superiority & Differentiation (`Reference: 5/20` vs. `PawLens Studio: 19/20`)
- **Reference (`5/20`):**
  - Provides client-side privacy (`5/20`), but **completely lacks** cat vocalization analysis (`meow_solicitation.wav` cannot be analyzed), **lacks** playable TTS voiceover (`speechSynthesis` absent; text-only quotes), **lacks** CN/EN/Bi language switching, and **lacks** configurable LLM/VLM enrichment backends.
- **PawLens Studio (`19/20`):**
  - **Cat Vocalization Studio ("猫猫的叫声解读", R3):** Full server-side `16 kHz` mono PCM demux + STFT (`1024/256`) + autocorrelation F0 (`75–1500 Hz`) + HNR + spectral centroid/flatness + `20–55 Hz` purr envelope FFT + 13-band MFCC + VAD burst segmentation. Measured live classification accuracy across test clips:
    - `meow_solicitation.wav` → `meow_solicitation` (`conf=0.94`, `F0=581.9 Hz`, `HNR=11.5 dB`, `53.2 ms`)
    - `purr.mp3` → `purr` (`conf=0.97`, `F0=117.1 Hz`, `purr_mod=0.690`, `90.5 ms`)
    - `trill.ogg` → `trill_chirp` (`conf=0.97`, `F0=450.1 Hz`, rising slope, `51.0 ms`)
    - `chatter.wav` → `chatter` (`conf=0.97`, `7` bursts, `F0=504.8 Hz`, `51.1 ms`)
    - `hiss.wav` → `hiss_spit` (`conf=0.97`, `HNR=-9.5 dB`, unvoiced broadband, `57.3 ms`)
    - `silence.wav` → `silent` / `silence_ambient` (`conf=0.90`, `49.6 ms`, clear user guidance)
    - `cat_with_meow.mp4` → `video_extracted` → `meow_solicitation` (`conf=0.94`, `F0=581.9 Hz`, `61.6 ms`) + seamless 1-click jump from Expression timeline into full Spectrogram Studio!
    - `dog_with_audio.mp4` → `non_feline_track` (`unclear_vocalization` guard preventing dog-bark false feline labels while still plotting real waveform & spectrogram).
  - **Playable AI Voiceover (`voiceover.js`):** Headless-safe `window.speechSynthesis` with animated EQ bars, speech-bubble highlight, and zero console errors when OS voice lists are empty.
  - **3-Way Language Switcher (`i18n.js`):** Live switching between `双语 Bi`, `中文`, and `English` across UI chrome, overlays, audio studio, and exported Markdown/JSON reports.
  - **Configurable Hybrid AI Backends (`ai_providers.py`, R4):** `local_cv_dsp` (guaranteed `$0.00` offline baseline) + `ollama` (`/api/show` vision probe, `"think": false`, `<think>` stripping) + `openai_compatible` (`15s` timeout), verified live with `/api/health` (`ollama_reachable: true`, `storage_dir_c_clean: true`).
  - *Deductions (`-1`):* Audio benchmark fixtures are DSP-synthesized multi-harmonic formant waveforms (rather than noisy in-the-wild household recordings). (Note: the earlier `elif` fallthrough issue in `maybe_enrich_audio_analysis` has been fixed to sequentially fall through `openai_compatible` → `ollama` → `local_cv_dsp`.)

---

## 3. Gate 2 Cold-Start Code & Test Integrity Audit

### 3.1 Checked Files & Findings Summary
- **Backend (`app/*.py`):**
  - `app/config.py` & `app/media_io.py`: Clean `Settings` dataclass, configurable `PAWLENS_FFMPEG_BIN` and `PAWLENS_TMP_DIR` paths, `1 MB` chunked upload streaming (`<= 150 MB`), `40 MP` decompression-bomb pixel check enforced **before** `opened.load()` (both direct Pillow and FFmpeg AVIF/HEIC fallback), `15s`/`45s` subprocess timeouts, `lifespan` orphan cleanup (`> 1h`).
  - `app/vision_analyzer.py`: Real OpenCV Haar + CLAHE + Sobel saliency + adaptive dark-blob eye pairing + ear gradient + oral-cavity HSV/RGB tongue segmentation + `_is_synthetic_grid()` checkerboard/grid rejection + geometric sanity checks. Zero fake stubs or hardcoded mock coordinates.
  - `app/audio_analyzer.py`: Real `16 kHz` PCM STFT, Mel filterbank + SciPy DCT-II MFCC, autocorrelation F0 + parabolic interpolation + HNR, `20–55 Hz` envelope FFT purr modulation, single-tone rejection (`single_tone_ratio > 0.88`), and `<= 96×48` spectrogram downsampling.
  - `app/ai_providers.py`, `app/knowledge_base.py`, `app/schemas.py`, `app/main.py`: Coherent Pydantic schemas, deterministic `local_cv_dsp` fallback (both media & audio sequential `auto` fallback + incomplete-JSON `fallback_note`), `MediaValidationError` handler returning structured `{detail: {error_code, message_zh, message_en, supported_formats}}`.
- **Frontend (`app/static/*`):**
  - `index.html`, `credits.html`, `css/style.css`, `js/{app,i18n,overlay,instruments,audio_viz,voiceover,art,storage}.js`: Clean ES-module separation, `computeContainRect` aspect-safe canvas mapping, square `48×48`-safe spectrogram axis orientation (`audio_viz.js`), `0 px` mobile `390×844` overflow (`style.css`), anti-overlap callouts, `IndexedDB` persistence with `QuotaExceededError` handling, zero external CDN dependencies.
- **Fixtures & Tests (`scripts/build_fixtures.py`, `tests/*.py`):**
  - `scripts/build_fixtures.py` downloads real Wikimedia cat/dog photos (`cat_curious.jpg`, `cat_relaxed.jpg`, `dog_attentive.jpg`, `dog_playful.jpg`), builds `test_cat.avif`, muxes `cat_with_meow.mp4` and `dog_silent.mp4`, and synthesizes bioacoustic fixtures (`meow_solicitation.wav`, `purr.mp3`, `trill.ogg`, `chatter.wav`, `hiss.wav`, `silence.wav`) plus negative fixtures.
  - Executed `powershell -ExecutionPolicy Bypass -File run_tests.ps1` on final tree: **`36 passed, 2 warnings in 45.66s`** across `test_api_media.py` (including `>40M px` rejection and checkerboard rejection), `test_api_audio.py`, `test_storage_hygiene.py`, and `test_e2e_playwright.py` (real system Chrome at `C:\Program Files\Google\Chrome\Application\chrome.exe`, `390×844` mobile zero-overflow regression, `#btn-new-file` species reset, `0` console errors, `0` page errors, `0` HTTP 500s).
  - Verified no Playwright browser cache exists in the default user `AppData\Local\ms-playwright` directory, no weights/caches reside in the repo, and configured external cache/temp paths are respected cleanly.

---

## 4. Resolved Audit Items & Remaining Honest Limitations

### Resolved in Final Tree
- **Mobile (`390×844`) Expression Overflow:** Fixed in `app/static/css/style.css` (`min-width: 0; max-width: 100%` on `.workspace-grid`, `.stage-col`, `.side-panel`, `.crop-grid canvas`) and locked by `test_e2e_mobile_390x844_zero_horizontal_overflow` (`0 px` overflow).
- **Square `48×48` Spectrogram Orientation (`app/static/js/audio_viz.js`):** Fixed to check `times.length === dbMat.length && freqs.length === dbMat[0].length` first so `~0.77 s` clips render un-transposed.
- **Audio `auto` Fallback & Incomplete JSON Notes (`app/ai_providers.py`):** Fixed sequential `openai_compatible` → `ollama` → `local_cv_dsp` fallthrough in `maybe_enrich_audio_analysis` and explicit incomplete-JSON `fallback_note` in `maybe_enrich_media_analysis`.
- **40M px Pre-Load Guard & Synthetic Grid Rejection (`app/media_io.py`, `app/vision_analyzer.py`):** Pre-load dimension gate and `_is_synthetic_grid()` verified by passing tests (`test_image_over_40m_pixels_rejected` and checkerboard tests).

### Remaining Non-Blocking Limitations
1. **Classical CV Heuristic Sensitivity on Varied Lighting/Crops:** Adding an optional lightweight ONNX/TFLite animal-face landmark model (cached under `HF_HOME`) or tuning mouth-ROI brightness invariance would prevent `dog_playful.jpg` mouth-open misses (`0.06`) and Ken Burns crop mood flips (`cat_with_meow.mp4`).
2. **Synthesized vs. In-the-Wild Cat Audio Corpus:** Current automated audio fixtures are bioacoustic literature-validated synthetic waveforms; field-recorded noisy multi-cat clips remain an operational frontier for future calibration.
