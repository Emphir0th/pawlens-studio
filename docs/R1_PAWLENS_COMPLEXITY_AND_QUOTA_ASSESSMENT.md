# R1 Pre-Build Complexity & API/Compute Quota Assessment — PawLens Reference vs. PawLens Studio

**Assessment ID:** `R1-PAWLENS-2026`  
**Reference Site Inspected:** `https://pawlens-pet-mood.smart-rhino-9828.chatgpt.site/` (verified via live HTTP/HTTPS inspection)  
**Machine-Readable Parameterization:** [`docs/quota_model.json`](./quota_model.json)  
**External Pricing Baseline Note:** All third-party cloud API unit rates below reflect explicitly stated 2025–2026 published list baselines (`2026-Q4` assessment assumptions, not live metered quotes) and are fully parameterized in `quota_model.json`.

---

## 1. Executive Summary & Ground-Truth Reference Inventory

### 1.1 Key Conclusions
1. **Reference Architecture (`PawLens`):** The live reference site is a static Astro/ES-module web application executing Google `LiteRT.js 2.6.0` (WASM) + 5 quantized/floating `.tflite` vision models strictly inside the browser tab. It incurs **$0.00 external inference API cost**, but shifts heavy runtime work and **`45,827,593 B` (`45.83 MB` decimal / `43.70 MiB`)** of uncompressed cold-start assets (**`37,472,484 B` / `35.74 MiB` compressed wire transfer**) onto the user's device and origin CDN.
2. **Verified Capability Gaps:** Direct code inspection of `/vision.js`, `/analysis.js`, `/instruments.js`, `/meanings.js`, `/evidence.js`, and `/app.js` confirms five structural deficits that our target system (**PawLens Studio**) must outperform:
   - **Zero cat vocalization interpretation:** `readAudio()` in `instruments.js` only renders a 960-bin RMS waveform for video files `< 32 MB` (`33,554,432 B`); standalone audio is rejected, and no F0 pitch, spectrogram, HNR, or feline acoustic classification exists.
   - **No playable AI voiceover:** `meanings.js` contains `voice` (CN) and `line` (EN) text strings, but `speechSynthesis` and audio TTS playback are completely absent.
   - **27 of 31 mood definitions unreachable on static photos:** `vision.js` never populates `frame.hand` (making `handGap` in `analysis.js` dead code for `aware` and `unsure`), temporal deltas collapse on single photos (`scaleRatio = 1`, `local.length = 1`), `10` moods require manual owner context override (`scenarios`), and `12` entries in `meanings.js` are completely orphaned from automatic analysis and context selectors.
   - **Fatal single-point failure on occluded faces:** `vision.js` line 163 throws a hard error if `nose` is absent across all frames, and emits no confidence score, valence/arousal metrics, or multi-segment behavioral timeline.
   - **Heavy cold start & browser codec fragility:** `.tflite` weights are served uncompressed (`Content-Encoding: null`), while browser-side decoding fails on Windows Chrome/Firefox for iPhone `HEIC`/`HEIF` or `H.265 MOV` inputs.
3. **Recommended Target Architecture (Hybrid Local-First):** Running **FastAPI + FFmpeg + NumPy/SciPy/Pillow** locally with a thin **`~140 KB` gzipped UI shell**, browser **Web Speech API** TTS, and **local-first CV+DSP** (`$0.00` default API cost, optional `Ollama` text-telemetry enrichment or selective `10%` Cloud VLM escalation) eliminates the `~37.5 MB` CDN cold-start tax, unlocks full cat vocalization DSP, and reduces monthly operating cost at `100,000 req/mo` from **`$1,538.39`** (Cloud Flagship) or **`$74.16`** (Reference WASM CDN egress) down to **`$0.28`** (Local-Only) or **`$3.36`** (Hybrid 10% Economy VLM).

### 1.2 Live Ground-Truth Asset Inventory (`https://pawlens-pet-mood.smart-rhino-9828.chatgpt.site/`)

All byte counts below were directly measured via HTTP `GET` (`Accept-Encoding: identity` for exact payload size and `gzip, br` for wire transfer verification):

| Asset Category | Path | Measured Uncompressed Size | Wire / Compression Notes | Role in Reference System |
|---|---|---:|---|---|
| **UI Shell** | `/` (`index.html`) | `5,666 B` | `text/html` (81 lines) | Landing view, workspace shell, `<dialog>` modal, hidden file input |
| **UI Shell** | `/style.css` | `22,625 B` | `6,230 B` gzip (`27.5%`) | `Pro/Cute` × `Dark/Light` themes, 6 responsive breakpoints (`374` lines) |
| **UI Shell** | `/app.js` | `14,959 B` | `6,687 B` gzip (`44.7%`) | State machine, `IndexedDB` (`pawlens`/`shots`), upload/abort flow |
| **UI Shell** | `/meanings.js` | `11,888 B` | `text/javascript` | `31` bilingual mood dictionary entries (`title/name/voice/line/meaning/reply`) |
| **UI Shell** | `/analysis.js` | `9,405 B` | `text/javascript` | Geometry math (`tilt/turn/ears`), `±0.52s` window, `fromSignals()`, `scenarios` |
| **UI Shell** | `/vision.js` | `8,178 B` | `text/javascript` | LiteRT.js loader, `4 fps` seek loop, EfficientNet + face localizer + landmarks |
| **UI Shell** | `/draw.js` | `8,116 B` | `text/javascript` | Canvas overlay, corner brackets, anti-overlap callout pills, JPEG `snapshot()` |
| **UI Shell** | `/instruments.js` | `5,611 B` | `text/javascript` | SVG head-tilt dial, Eye/Ear live crop zooms, top-5 keyframes, `<32 MB` RMS wave |
| **UI Shell** | `/evidence.js` | `5,342 B` | `text/javascript` | `13` peer-reviewed ethology papers + `2` AnimalFACS links + witness context modal |
| **UI Shell** | `/art.js` | `4,458 B` | `text/javascript` | `27` inline SVG icons + parameterized `portrait(mood, dog)` mascot |
| **UI Shell** | `/credits.html` | `3,409 B` | `text/html` | License & model attributions (Hugo Cornellier 4.2.0, Tech4Animals, Google) |
| **UI Shell** | `/en.js` | `418 B` | `text/javascript` | `14` short feature-tag CN→EN translations |
| **UI Shell** | `/logo.svg` + `/cat.svg` | `1,085 B` (`589 + 496`) | `image/svg+xml` | Brand & Cute-mode header icons |
| **Notices** | `/notices/{Apache-2.0,cat,dog}.txt` | `16,873 B` | `text/plain` | Apache 2.0 & CatFLW/DogFLW dataset notices |
| **WASM Core** | `/engine/core.js` + `utils.js` | `101,692 B` (`100,158 + 1,534`) | `text/javascript` | LiteRT.js 2.6.0 JS loader (local imports, source maps stripped) |
| **WASM SIMD** | `/engine/litert_wasm_internal.{js,wasm}` | `11,409,960 B` (`278,825 + 11,131,135`) | `.wasm` = **`3,107,130 B` gzip** (`27.9%`) | Default SIMD WebAssembly TFLite execution runtime |
| **WASM Compat** | `/engine/litert_wasm_compat_internal.{js,wasm}` | `11,227,890 B` (`279,036 + 10,948,854`) | Fallback only | Non-SIMD compatibility WASM fallback |
| **Model 1** | `/engine/kind.tflite` | `5,434,517 B` (`5.18 MiB`) | **`5,434,517 B` wire** (`Content-Encoding: null`) | EfficientNet-Lite0 int8 (`224×224×3` uint8) ImageNet-1000 classifier |
| **Model 2** | `/engine/cat_face_localizer.tflite` | `17,230,756 B` (`16.43 MiB`) | Uncompressed `octet-stream` | Cat face bounding-box detector (`224×224×3` float32 letterboxed) |
| **Model 3** | `/engine/dog_face_localizer.tflite` | `17,268,364 B` (`16.47 MiB`) | Uncompressed `octet-stream` | Dog face bounding-box detector (`224×224×3` float32 letterboxed) |
| **Model 4** | `/engine/cat_face_landmarks_full.tflite` | `11,549,508 B` (`11.01 MiB`) | Uncompressed `octet-stream` | Cat facial landmarks (`384×384×3` float32 ROI crop → 44 landmarks) |
| **Model 5** | `/engine/dog_face_landmarks_full.tflite` | `11,549,008 B` (`11.01 MiB`) | Uncompressed `octet-stream` | Dog facial landmarks (`384×384×3` float32 ROI crop → 32 landmarks) |

**Aggregate Reference Payload Totals:**
- **UI Shell (excl. notices):** `101,160 B` (`98.79 KiB`)
- **First-Visit Single-Species Payload (Cat):** `45,827,593 B` (`45.83 MB` / `43.70 MiB` uncompressed); **`37,472,484 B` (`37.47 MB` / `35.74 MiB`) over the wire** (matches the UI prompt `"首次使用需加载约 45 MB 模型 / First use loads about 45 MB"`).
- **First-Visit Single-Species Payload (Dog):** `45,864,701 B` (`45.86 MB` / `43.74 MiB` uncompressed).
- **Dual-Species Session (All 5 `.tflite` + SIMD WASM):** `74,543,805 B` (`74.54 MB` / `71.09 MiB` uncompressed).
- **Full Origin Static Footprint (incl. Compat WASM + Notices):** `85,889,728 B` (`85.89 MB` / `81.91 MiB`).

---

## 2. Itemized Functional & Engineering Complexity Breakdown

### 2.1 UI & State Machine (`app.js`, `style.css`, `art.js`)
- **Dual-Axis Theme Engine:** `Pro` vs `Cute` look modes combined with `Dark` vs `Light` color palettes via CSS custom properties and `body.cute` / `body.light` toggles, persisted in `localStorage`. `style.css` implements 6 responsive media breakpoints (`1120`, `935`, `760`, `600`, `470`, `375 px`), changing DOM order on mobile (`#timeline` before `aside`).
- **Asynchronous Upload & Cancellation State Machine:** Single-flight `processing` lock with `AbortController` cancellation propagating through image/video load, model downloads, `seeked` event promises (`18,000 ms` timeout), and per-frame TFLite inference.
- **Persistence & Export:** `IndexedDB` (`pawlens`, store `shots`) saves full composite high-DPI JPEG data URLs (`snapshot()` at up to `3×` scale / `1600 px` width + footer bilingual caption). Lacks JSON/Markdown structured export and language-filter switching.

### 2.2 Media Constraints & Browser Decoding (`vision.js`, `instruments.js`)
- **Upload Bounds:** `150 MiB` (`157,286,400 B`) max file size; `60.05 s` max video duration; `>= 64 px` min dimension; image accept list `jpg/jpeg/png/webp/avif/heic/heif`; video accept list `mp4/mov/webm/avi/m4v`.
- **Sequential Seek Loop:** Videos are sampled at `n = ceil(duration * 4)` timestamps (`4 fps`) via sequential `el.currentTime = t` + awaiting `seeked` events interleaved with `setTimeout(0)` yields. On a `60 s` clip (`240` frames), browser software seek latency (`~20–80 ms/seek`) adds `5–19 s` of pure decode overhead on top of WASM inference.
- **Audio Extraction Cap:** `readAudio(file, info)` allocates a full `await blob.arrayBuffer()` in JS heap and runs `OfflineAudioContext(1, 1, 8000).decodeAudioData(...)` solely to compute a 960-bin RMS envelope, **hard-gated to `< 32 MiB` (`33,554,432 B`)** to avoid tab OOM crashes.

### 2.3 Visual Annotation Geometry & Instruments (`draw.js`, `analysis.js`, `instruments.js`)
- **Landmark Extraction & Geometric Gates:**
  - Cat landmarks (`[4,36,37,38]` right eye, `[8,39,40,41]` left eye, `[42,43]` nose, `[22..26]` & `[27..31]` ears); Dog landmarks (`[16,18,20,22]` & `[17,19,21,23]` eyes, `[24..31]` nose, even/odd `0..13` ears).
  - Reduced to **9 normalized anchors** (`eyeR`, `eyeL`, `nose`, `earR`, `baseR`, `midR`, `earL`, `baseL`, `midL`) gated by pixel span `d >= max(7, rw * 0.093)`, `d <= rw * 0.77`, depth `0.025..2.6`, and ear length `> 0.16 * d`.
- **Kinematic Signals (`frameInfo`):** Computes head roll `tilt` (`atan2(dy, dx)` in degrees), yaw/pitch proxy `turn`, and ear projection ratio `ears` normalized by inter-ocular `span`.
- **Rendering & Anti-Overlap Layout:**
  - Gaussian temporal smoothing (`exp(-dt^2 / 0.27)`) on `cy` stabilizes portrait panning.
  - Callout pills (`occupied[]` collision loop) shift vertically (`±(bh+12)`) when bounding boxes collide; fallback top-left pill renders when `nose` is off-screen.
  - Pro instruments: 51-tick `±120°` SVG head-tilt dial, Eye/Ear live crop zoom canvases, and up to 5 keyframe jump markers ranked by nose displacement `hypot(dx, dy) >= 0.002` spaced `> 0.135 * duration` apart.

### 2.4 WASM Inference & Behavioral Rule Engine (`vision.js`, `analysis.js`, `meanings.js`, `evidence.js`)
- **3-Stage TFLite Pipeline:**
  1. `kind.tflite` (`EfficientNet-Lite0` int8) sums ImageNet cat (`281..286`) vs dog (`151..269`) logits with asymmetric weighting (`catPeak + 0.16 * catSum` vs `dogPeak + 0.05 * dogSum`), scanning up to `4` timestamps × `2` zoom crops (`1.0`, `0.75`) on video.
  2. `*_face_localizer.tflite` outputs normalized `[a,b,c,d]` box; expanded by `±15%` margin (`bw/bh` sanity `[0.35, 2.7]`).
  3. `*_face_landmarks_full.tflite` regresses facial points inside the `384×384` crop.
- **Reachability Deficit in `meanings.js` (31 Entries):**
  - **4** auto-photo reachable (`interest` [cat], `listening` [dog], `alert` [cat], `watch` [fallback]).
  - **3** video-only auto reachable (`engaged`, `focused`, plus `unclear` on partially occluded frames).
  - **2** dead `handGap` paths (`aware`, `unsure` — `frame.hand` is never populated).
  - **10** owner-context-only via `scenarios` (`more`, `space`, `help`, `blink`, `call`, `play`, `meet`, `word`, `reward`, `blocked`).
  - **12** orphaned entries (`curious`, `attentive`, `approach`, `focus`, `calm`, `sleepy`, `sleep`, `touch`, `stretch`, `explore`, `return`, `pause`) unreachable via upload.
- **Evidence Corpus (`evidence.js`):** Links `15` external URLs (`13` peer-reviewed ethology papers + `CatFACS`/`DogFACS`).

### 2.5 Added Engineering Scope for PawLens Studio (R2 + R3 + R4)
| Capability Area | Reference (`PawLens`) | Target (`PawLens Studio`) Added Engineering Scope |
|---|---|---|
| **Media Decode & Codec Parity** | Browser `<img>`/`<video>` only; fails on Windows `HEIC`/`MOV` | Chunked `1 MB` streaming to `PAWLENS_TMP_DIR`, `40 MP` bomb guard, `FFprobe`/`FFmpeg` transcode + frame extraction (`max_dim=960`, `<=36` frames) |
| **Visual Analysis Depth** | `9` landmarks, no confidence/valence/arousal, fatal on missing nose | `10` landmarks (adding `mouth`), `eye_aperture` (slow-blink/squint), `mouth_open`, `motion_energy`, `valence` (`-1..+1`), `arousal` (`0..1`), segment timeline, graceful `unclear` fallback |
| **Cat Vocalization DSP (`R3`)** | **Absent** (only `<32 MB` RMS bars) | `FFmpeg` `16 kHz` mono PCM demux (`<=120 s`), STFT (`n_fft=1024, hop=256`), autocorrelation F0 (`75–1500 Hz`), HNR, spectral centroid/flatness, `20–55 Hz` `purr_mod_ratio`, 13-band MFCC, VAD bursts, 9-class feline classifier + `non_feline_track` dog guard + `silent` (`<-52 dBFS`) guard |
| **Voiceover (`R2`/`R3`)** | Text-only `voice`/`line` strings | `voiceover.js` Web Speech API (`window.speechSynthesis`) with headless-safe guard + visual caption highlight fallback |
| **Hybrid AI Resiliency (`R4`)** | Pure WASM (`45.8 MB` cold download) | `openai_compatible` (`15 s` timeout) → `ollama` (`/api/show` vision probe, `"think": false`, `20 s` timeout) → `local_cv_dsp` guaranteed offline fallback; configurable off-system-drive storage hygiene |

---

## 3. Explicit Unit-Cost & Compute/API Quota Formulas

### 3.1 Pipeline 1 — Reference Client-Side WASM / CDN Baseline
- **Cold-Start Payload ($B_{\text{init}}$):**
  $$B_{\text{init,raw}} = B_{\text{shell}} + B_{\text{wasm\_rt}} + B_{\text{kind}} + B_{\text{loc}} + B_{\text{lmk}} = 45{,}827{,}593\text{ B}\ (\text{cat})\ /\ 45{,}864{,}701\text{ B}\ (\text{dog})$$
  $$B_{\text{init,wire}} = B_{\text{shell,gz}} + B_{\text{rt\_js,gz}} + B_{\text{wasm,gz}} + B_{\text{models,raw}} = 37{,}472{,}484\text{ B}\ (\approx 35.74\text{ MiB})$$
- **Repeat-Visit Payload ($B_{\text{repeat}}$):** Browser cache hits reduce transfer to conditional `304`/HTML revalidation ($\approx 6\text{ KB}$).
- **Per-Image Inference Ops ($O_{\text{img}}$):**
  $$O_{\text{img}} = (1\text{ to }2)\times \text{classify}_{224} + 1\times \text{localizer}_{224} + 1\times \text{landmarks}_{384}$$
- **Per-Video Inference Ops ($O_{\text{vid}}(T)$) at `4 fps`:**
  $$O_{\text{vid}}(T) = (1\text{ to }8)\times \text{classify}_{224} + \lceil 4T \rceil \times \left(\text{classify}_{224} + \text{localizer}_{224} + \text{landmarks}_{384}\right)$$
  *(For a `15 s` clip: `60` frames = `181–188` TFLite invocations; for `60 s`: `240` frames = `721–728` invocations.)*
- **Metered CDN Egress Cost ($C_{\text{cdn}}$):**
  $$C_{\text{cdn}} = \frac{N_{\text{req}} \cdot r_{\text{cold}} \cdot B_{\text{wire}}}{2^{30}} \cdot P_{\text{cdn}}$$
  Using standard metered CDN egress $P_{\text{cdn}} = \$0.085/\text{GiB}$ and cold-visit ratio $r_{\text{cold}} = 0.25$ (1 cold visitor per 4 requests): **$0.742 per 1,000 requests** (rising to **$2.966 / 1,000 req** if $r_{\text{cold}} = 1.0$, e.g. viral single-visit traffic). *(Note: Zero-egress edge hosts such as Cloudflare Pages/R2 yield $\$0.00$ CDN egress.)*

### 3.2 Pipeline 2 — Cloud Multimodal Vision API (Per Image)
For an input photo of resolution $(W, H)$, OpenAI-style high-detail tiling scales the image to fit within $2048\times 2048$, then scales the shortest side to $\le 768\text{ px}$ to yield $(W_{\text{scaled}}, H_{\text{scaled}})$:
$$N_{\text{vis,tile}}(W, H) = 85 + 170 \cdot \left\lceil \frac{W_{\text{scaled}}}{512} \right\rceil \cdot \left\lceil \frac{H_{\text{scaled}}}{512} \right\rceil$$
Total per-image API cost:
$$C_{\text{img}} = \frac{N_{\text{vis}}(W, H) + N_{\text{sys}} + N_{\text{prompt}}}{10^6} P_{\text{in}} + \frac{N_{\text{out}}}{10^6} P_{\text{out}}$$

Evaluating with representative photo $1280\times 960$ (scales to $1024\times 768 \Rightarrow 2\times 2 = 4$ tiles $\Rightarrow N_{\text{vis}} = 765$ tokens), $N_{\text{sys}} = 350$, $N_{\text{prompt}} = 180$, $N_{\text{out}} = 280$:

| Cloud Vision Tier *(Stated Reference Baseline)* | $N_{\text{vis}}$ | Total In / Out Tok | $P_{\text{in}} / P_{\text{out}}$ ($/1M) | Cost per Photo ($C_{\text{img}}$) |
|---|---:|---:|---:|---:|
| **GPT-4o (High Detail)** | `765` | `1,295 / 280` | `$2.50 / $10.00` | **`$0.006037`** |
| **GPT-4o (Low Detail)** | `85` | `615 / 280` | `$2.50 / $10.00` | **`$0.004337`** |
| **GPT-4o-mini (High Detail)** | `765` | `1,295 / 280` | `$0.15 / $0.60` | **`$0.000362`** |
| **Gemini 2.5 Flash-class ($\le 384\text{ px}$ / 1 tile)** | `258` | `788 / 280` | `$0.15 / $0.60` | **`$0.000286`** |

### 3.3 Pipeline 3 — Cloud Video Pipeline (Per Clip)
For a video of duration $T$ seconds sampled at $r$ fps with cloud frame cap $F_{\max}$:
$$F(T, r, F_{\max}) = \min\left(F_{\max},\ \max(1,\ \lceil r \cdot T \rceil)\right)$$
$$C_{\text{vid}} = \frac{F \cdot N_{\text{vis,frame}} + N_{\text{sys}} + N_{\text{vid\_prompt}}}{10^6} P_{\text{in}} + \frac{N_{\text{vid\_out}}}{10^6} P_{\text{out}} + p_{\text{aud}} \cdot \left(C_{\text{demux}} + C_{\text{aud}}(T)\right)$$

**Cloud `1 fps` vs. PawLens Local `4 fps` Comparison** (1080p frame $\rightarrow 1365\times 768 \Rightarrow 3\times 2 = 6$ tiles $\Rightarrow N_{\text{vis,frame}} = 1{,}105$ tokens; $N_{\text{sys}}=350$, $N_{\text{vid\_prompt}}=260$, $N_{\text{vid\_out}}=420$; audio presence $p_{\text{aud}} = 0.70$, demux $C_{\text{demux}} = \$0.0001$):
- **Typical `12 s` Clip:**
  - Cloud at `1 fps` ($F = 12$): `13,870` vision+text input tokens (`+420` output) + `70%` audio track $\Rightarrow$ **`$0.041822`** (Flagship) or **`$0.002808`** (Economy).
  - If sent to Cloud at PawLens's local **`4 fps`** ($F = 48$, uncapped): `53,650` input tokens $\Rightarrow$ **`$0.1434`** per 12s clip (Flagship) — **3.4×–3.9× cost explosion** and severe TPM burst risk.
- **Max `60 s` Clip:** Cloud capped at $F_{\max} = 30$ (`0.5 fps` effective) still consumes `33,760` input tokens before audio, whereas PawLens local `4 fps` (`240` frames) and PawLens Studio local `3–4 fps` (`<=36` frames) execute at **`$0.00`** marginal API cost.

### 3.4 Pipeline 4 — Cat Vocalization / Audio Pipeline
- **Tier A — Local DSP (`FFmpeg 9.1` + `NumPy/SciPy`, Default in PawLens Studio):**
  - **External API Cost:** **`$0.00 / clip`**
  - **Compute & Memory Budget:**
    $$T_{\text{cpu}}(D) = t_{\text{ffmpeg}} + k_{\text{dsp}} \cdot D \approx 85\text{ ms} + 18\text{ ms/s} \cdot D$$
    - Typical `8 s` clip: `~229 ms` total CPU time; `256 KB` PCM buffer (`32,000 B/s` at `16 kHz` mono int16); `< 42 MB` peak worker RSS.
    - Max `120 s` clip: `~2.25 s` total CPU time; `3.84 MB` PCM buffer; `< 65 MB` peak worker RSS.
- **Tier B — Cloud Multimodal Audio API:**
  $$C_{\text{aud}}(T) = \frac{\lceil T \rceil \cdot \tau_{\text{aud}} + N_{\text{aud\_prompt}}}{10^6} P_{\text{aud\_in}} + \frac{N_{\text{aud\_out}}}{10^6} P_{\text{aud\_out}}$$
  With $\tau_{\text{aud}} = 32\text{ tok/s}$, $N_{\text{aud\_prompt}} = 220$, $N_{\text{aud\_out}} = 260$, typical `T = 8 s` (`476` in / `260` out):
  - **Flash-class Audio Baseline** (`$0.70 / 1M in`, `$0.60 / 1M out`): **`$0.000489 / clip`**
  - **Flagship Multimodal Audio Baseline** (`$2.50 / 1M in`, `$10.00 / 1M out`): **`$0.003790 / clip`**

### 3.5 Pipeline 5 — Optional AI Voiceover / TTS
- **Tier A — Browser Web Speech API (`window.speechSynthesis`, Default):** **`$0.00`**, `0` network bytes, zero latency to external TTS APIs (guarded against empty voice lists in headless environments).
- **Tier B — Cloud Neural TTS:**
  $$C_{\text{tts}} = \frac{L_{\text{chars}}}{10^6} P_{\text{tts}}$$
  For an average `140`-character bilingual voiceover summary:
  - **Standard TTS** (`OpenAI tts-1` baseline, `$15.00 / 1M chars`): **`$0.002100 / voiceover`**
  - **HD TTS** (`OpenAI tts-1-hd` baseline, `$30.00 / 1M chars`): **`$0.004200 / voiceover`**

---

## 4. Monthly Usage-Tier Cost & Quota Projections

**Workload Mix Assumptions (parameterized in `quota_model.json`):**
- `60%` Photo analysis (`1280×960`), `25%` Video analysis (avg `12 s`, `70%` containing audio), `15%` Standalone Cat Audio (avg `8 s`).
- `35%` Voiceover TTS activation rate (`140` chars).
- Cold-visit CDN ratio $r_{\text{cold}} = 0.25$; metered CDN egress $P_{\text{cdn}} = \$0.085/\text{GiB}$.
- **Blended Cloud API Cost / Req:** Flagship = **`$0.015381`** | Economy = **`$0.001728`** | Hybrid Balanced (10% Economy VLM escalation on photo/video) = **`$0.000031`** | Hybrid Local-Only = **`$0.000000`**.

| Monthly Tier | Requests / Mo | Cloud Tokens / Mo *(Avg 4,779.1 tok/req)* | Reference Static WASM *(CDN Only; No Cat Audio/TTS)* | Cloud-Only Flagship *(API + CDN)* | Cloud-Only Economy *(API + CDN)* | Hybrid Local-Only *(Our Default; API + CDN)* | Hybrid Balanced *(10% Econ VLM + CDN)* |
|---|---:|---:|---:|---:|---:|---:|---:|
| **1. Hobbyist** | `50` | `238,955` | **`$0.04`** *(0.436 GiB)* | **`$0.77`** | **`$0.09`** | **`$0.00`** *(0.0016 GiB)* | **`$0.00`** |
| **2. Active Household / Creator** | `500` | `2,389,550` | **`$0.37`** *(4.362 GiB)* | **`$7.69`** | **`$0.87`** | **`$0.00`** *(0.0163 GiB)* | **`$0.02`** |
| **3. Shelter / Vet Clinic** | `10,000` | `47,791,000` | **`$7.42`** *(87.247 GiB)* | **`$153.84`** | **`$17.30`** | **`$0.03`** *(0.326 GiB)* | **`$0.34`** |
| **4. Viral Showcase** | `100,000` | `477,910,000` | **`$74.16`** *(872.474 GiB)* | **`$1,538.39`** | **`$173.00`** | **`$0.28`** *(3.260 GiB)* | **`$3.36`** |

*(Note: If Hybrid Balanced escalates `10%` of photo/video requests to **Flagship GPT-4o** instead of Economy VLM, API cost adds `$0.000513 / req` = `$51.31` at `100,000 req/mo`, still **96.7% cheaper** than Cloud-Only Flagship.)*

---

## 5. Explicit Assumptions & Risk Register

| ID | Risk & Trigger Condition | Severity | Quantitative / Operational Impact | Architectural Mitigation in PawLens Studio |
|---|---|---|---|---|
| **R-01** | **Browser Codec Fragmentation (`HEIC`/`HEIF`/`MOV`/`AVIF`)**: Windows Chrome/Edge/Firefox fail to decode Apple iPhone `HEIC` photos or `HEVC` `.mov` clips via `<img>`/`<video>`. | High | Immediate decode failure (`until()` error) on real user mobile uploads. | Server-side `FFprobe`/`FFmpeg 9.1` transcode + frame extraction pipeline with Pillow fallback; browser receives standardized JPEG/MP4/PNG data. |
| **R-02** | **45 MB Cold-Start Abandonment**: Reference site ships `37.47 MB` wire (`45.83 MB` raw) before first inference. | High | `>15–30 s` mobile 4G wait before first result; `$74–$297/mo` CDN egress at `100k` reqs. | Thin `<150 KB` frontend shell; zero `.tflite`/WASM model weights sent over the wire. |
| **R-03** | **API `429` RPM/TPM Burst Exhaustion**: Uploading a `30 s` video at `1–4 fps` demands `33k–135k` vision tokens in a single burst. | High | Trips Tier-1/Tier-2 OpenAI/Gemini TPM limits (`30k–250k TPM`), causing HTTP `429` failures. | Local `3–4 fps` CV runs offline; cloud VLM escalation (if enabled) sends at most `1–3` keyframes + compact JSON telemetry with `15 s` timeout and `local_cv_dsp` fallback. |
| **R-04** | **Single-Frame Ambiguity & Anthropomorphism**: Static photos collapse `27/31` PawLens mood rules; breed anatomy (Scottish Fold, lop ears) or camera zoom mimics behavioral motion. | Medium | Overconfident false mood labels or misleading pet-owner advice. | Separate `valence` / `arousal` / `confidence` telemetry, explicit `unclear` abstain state, user species override, and ethological uncertainty disclaimers. |
| **R-05** | **Dog/Noise Audio False Positives & Overlapping Vocalizations**: `50/60 Hz` HVAC/mains hum mimics `20–55 Hz` purr; dog barks or background speech mimic meows. | Medium | Dog video audio or noisy room clips mislabeled as cat vocalizations. | Species-aware `non_feline_track` gating for dog videos, `-52 dBFS` silence floor (`silent` class), HNR + F0 plausibility bounds, and `unclear_vocalization` fallback. |
| **R-06** | **System Drive Storage Bloat & Memory Exhaustion**: Unpinned `pip`/`HF`/`Ollama`/`Playwright` caches or buffering `150 MB` uploads in RAM exhaust system disk space or crash workers. | High | Host disk exhaustion or OOM kills during concurrent `150 MB` video uploads. | Pin venv, `PIP_CACHE_DIR`, `HF_HOME`, `OLLAMA_MODELS`, `PLAYWRIGHT_BROWSERS_PATH`, and `PAWLENS_TMP_DIR` to dedicated data storage via env vars; stream uploads in `1 MB` chunks; enforce `40 MP` image pixel cap and `1 h` orphan temp cleanup. |
