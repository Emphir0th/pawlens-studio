# R1 Pre-Build Assessment Review — PawLens Complexity & Quota Model

**Review ID:** `R1-REVIEW-2026`  
**Reviewed Artifacts:**
- `docs/R1_PAWLENS_COMPLEXITY_AND_QUOTA_ASSESSMENT.md` (`R1-PAWLENS-2026`)
- `docs/quota_model.json` (`schema_version: 1.0.0`)
**Against:** `ORIGINAL_REQUEST.md` (R1–R4, Acceptance Criteria) & `SPEC.md` (Section 1 & Section 3.1)  
**Review Mode:** Independent cold-start verification (direct live HTTP spot-checks, workspace inspection, and Python recalculation of all formulas and projections)

---

## Verdict: `PASS`

All acceptance criteria for **Milestone 1 (R1)** are satisfied. The assessment accurately inventories the live PawLens reference site, accounts for all core visual/UI/WASM behaviors and added cat-vocalization (`R3`) + voiceover (`R2`/`R3`) + storage/backend (`R4`) assumptions, parameterizes its unit-cost and tier-projection math cleanly in `quota_model.json`, and confirms pre-build completion prior to `app/` implementation. Four minor non-blocking errata (detailed in Section 4) are documented for reference accuracy without blocking M2/M3 start.

---

## 1. R1 Verification Rubric & Scorecard

| # | Rubric Dimension | Weight | Score | Status | Key Verification Basis |
|---|---|---:|---:|---|---|
| 1 | **Core PawLens Reference Feature Completeness** (UI/themes/`IndexedDB`, media bounds/4 fps/`<32 MB` audio, 9-anchor overlay geometry & instruments, LiteRT WASM + 5 `.tflite` models & `meanings.js`/`evidence.js` audit) | 25% | **25 / 25** | Pass | Verified against `SPEC.md §1.1` & `§3.1.1`; live HTTP byte sizes and structural deficits (`handGap` dead code, `27/31` photo reachability gap, `45.83 MB` payload) independently confirmed. |
| 2 | **Added Cat Vocalization (`R3`) & Optional TTS (`R2`/`R3`) Coverage** (standalone audio + video track demux, Local DSP vs Cloud Audio tokens, non-feline/silent handling, Web Speech vs Cloud TTS) | 25% | **25 / 25** | Pass | Explicitly modeled in `§2.5`, `§3.4`, `§3.5`, Risk `R-05`, and `quota_model.json` (`tier_a_local_dsp` vs `tier_b_cloud_audio`, `non_feline_track`, `-52 dBFS` silence floor, `tts`). |
| 3 | **Mathematical Accuracy & Cross-Artifact Consistency** (`R1` Markdown ↔ `quota_model.json` inventory aggregates, unit costs, blended costs, 4 monthly tiers × 5 architectures) | 25% | **23 / 25** | Pass (minor errata) | 10/10 byte aggregates, 10/10 unit costs, 4/4 blended costs, `4,779.1` avg tok/req, and 20/20 tier cells match Python recalculation. Minor `1.5%` mismatch (`$0.1434` vs `$0.1413`) in one `4 fps` prose example and `37.65 MB` vs `37.47 MB` in `R-02` JSON text. |
| 4 | **Assumptions, Pricing Baselines & Risk Register** (`2026-Q4` pricing disclaimer, codec/cold-start/TPM/storage risks & mitigations) | 15% | **15 / 15** | Pass | Explicit `2026-Q4` baseline disclaimer in both files; all 6 required risks (`R-01`–`R-06`) quantified with actionable mitigations including configurable cache/temp pinning. |
| 5 | **Pre-Build Hygiene Gate** (R1 delivered before any `app/` implementation files exist) | 10% | **10 / 10** | Pass | Recursive directory listing confirms only `docs/R1_PAWLENS_COMPLEXITY_AND_QUOTA_ASSESSMENT.md` and `docs/quota_model.json` exist in `<project_root>`. |
| **Total** | | **100%** | **98 / 100** | **`PASS`** | **Ready to proceed to M2/M3.** |

---

## 2. Independent Cold-Start Verification Results

### 2.1 Live Reference Asset Spot-Check (`https://pawlens-pet-mood.smart-rhino-9828.chatgpt.site/`)
Direct HTTP `GET` requests (`Accept-Encoding: identity`) confirmed byte-for-byte accuracy of reported asset sizes and uncompressed `.tflite` delivery:

| Path | Reported Size (Assessment & JSON) | Measured Size (Live HTTP) | `Content-Encoding` | Match |
|---|---:|---:|---|---|
| `/` | `5,666 B` | `5,666 B` | `None` | Exact |
| `/app.js` | `14,959 B` | `14,959 B` | `None` | Exact |
| `/meanings.js` | `11,888 B` | `11,888 B` | `None` | Exact |
| `/instruments.js` | `5,611 B` | `5,611 B` | `None` | Exact |
| `/vision.js` | `8,178 B` | `8,178 B` | `None` | Exact |
| `/engine/kind.tflite` | `5,434,517 B` | `5,434,517 B` | `None` | Exact |

### 2.2 Programmatic Formula & JSON Verification (`python`)
All aggregates, unit formulas, blended request costs, and monthly tier projections in `quota_model.json` and `R1_PAWLENS_COMPLEXITY_AND_QUOTA_ASSESSMENT.md` were independently recomputed:

1. **Inventory Byte Aggregates (`10 / 10` exact match):**
   - `shell_total_bytes` = `101,160 B`
   - `notices_total_bytes` = `16,873 B`
   - `wasm_simd_runtime_bytes` = `11,511,652 B`
   - `cat_models_total_bytes` = `34,214,781 B`, `dog_models_total_bytes` = `34,251,889 B`, `all_5_models_total_bytes` = `63,032,153 B`
   - `first_visit_cat_uncompressed_bytes` = `45,827,593 B`, `first_visit_dog_uncompressed_bytes` = `45,864,701 B`
   - `both_species_engine_uncompressed_bytes` = `74,543,805 B`, `full_origin_static_bytes` = `85,889,728 B`
2. **Unit Costs (`10 / 10` exact match to 6 decimal places):**
   - Photos (`1280×960`, `765` vis tokens, `350` sys, `180` prompt, `280` out): GPT-4o High = `$0.0060375` (`$0.006037`), GPT-4o Low = `$0.0043375` (`$0.004337`), GPT-4o-mini High = `$0.00036225` (`$0.000362`), Gemini Flash 384 = `$0.0002862` (`$0.000286`).
   - Standalone Cat Audio (`8 s`, `476` in / `260` out): Local DSP = `$0.00`, Cloud Flash = `$0.0004892` (`$0.000489`), Cloud Flagship = `$0.003790`.
   - Video (`12 s`, `1 fps`, `13,870` vis+text in / `420` out + `0.70 × ($0.0001 + C_aud(12s))`): Flagship = `$0.041822`, Economy = `$0.002808`.
   - TTS (`140` chars): Web Speech = `$0.00`, Cloud Standard = `$0.002100`, Cloud HD = `$0.004200`.
3. **Blended Request Metrics (`exact match`):**
   - Avg cloud tokens/req = `0.60*(1575) + 0.25*(14900 + 0.70*864) + 0.15*(736) = 4,779.10` (matches `4779.1`).
   - Blended API cost/req: Cloud Flagship = `$0.0153815` (`0.015381`), Cloud Economy = `$0.0017276` (`0.001728`), Hybrid Local-Only = `$0.0`, Hybrid Balanced (`10% × 0.85 × $0.00036225`) = `$0.00003079` (`3.1e-05`).
   - Metered CDN egress (`r_cold=0.25`, `$0.085/GiB`, `37,472,484 B` wire): `$0.7416 / 1,000 req` (`$0.742`), and `$2.9664 / 1,000 req` at `r_cold=1.0` (`$2.966`).
4. **Monthly Tier Projections (`20 / 20` cells match to 2 decimal places):**
   - `hobbyist_50` (`238,955` tok): WASM `$0.04`, Flagship `$0.77`, Economy `$0.09`, Local `$0.00`, Balanced `$0.00` (unrounded `$0.0017`).
   - `household_500` (`2,389,550` tok): WASM `$0.37`, Flagship `$7.69`, Economy `$0.87` (`0.8638 + 0.0012 = 0.8650`), Local `$0.00`, Balanced `$0.02` (`0.0168`).
   - `shelter_10k` (`47,791,000` tok): WASM `$7.42`, Flagship `$153.84`, Economy `$17.30`, Local `$0.03`, Balanced `$0.34`.
   - `viral_100k` (`477,910,000` tok): WASM `$74.16`, Flagship `$1,538.39`, Economy `$173.00`, Local `$0.28`, Balanced `$3.36`.

### 2.3 Pre-Build Workspace Verification
Recursive directory inspection on `<project_root>` confirmed only `docs/R1_PAWLENS_COMPLEXITY_AND_QUOTA_ASSESSMENT.md` and `docs/quota_model.json` exist; no `app/`, `scripts/`, `tests/`, or dependency files have been written yet.

---

## 3. Coverage Check Against Requirements

- **Core PawLens Complexity (`SPEC.md §3.1.1`):** Thoroughly covers dual-axis themes (`Pro/Cute` × `Dark/Light`), 6 CSS breakpoints, `AbortController` single-flight state machine, `IndexedDB` (`pawlens`/`shots`), `150 MiB`/`60.05 s`/`4 fps` seek overhead, `<32 MiB` `OfflineAudioContext` RMS gate, 9 normalized landmark anchors + geometric sanity gates, Gaussian `cy` smoothing, callout anti-overlap, SVG head-tilt dial, top-5 keyframes, 3-stage LiteRT WASM pipeline, `meanings.js` 31-entry reachability breakdown (`4 + 3 + 2 + 10 + 12`), `handGap` dead code, and `evidence.js` (`13 + 2`) citations.
- **Cat Vocalization & Voiceover (`R2`, `R3`):** Explicitly separates Tier A Local DSP (`FFmpeg 9.1` `16 kHz` mono PCM, `STFT 1024/256`, F0 `75–1500 Hz`, HNR, `20–55 Hz` `purr_mod_ratio`, 13-band MFCC, VAD bursts, CPU ms & RAM envelope up to `120 s`) from Tier B Cloud Multimodal Audio (`32 tok/s`), includes `non_feline_track` and `-52 dBFS` `silent` guardrails (`R-05`), and models Web Speech API (`$0.00`) vs Cloud Neural TTS (`tts-1` / `tts-1-hd`).
- **Storage & Inference Flexibility (`R4`):** Explicitly addresses system-drive storage exhaustion risk (`R-06`), pinning venv, `PIP_CACHE_DIR`, `HF_HOME`, `OLLAMA_MODELS`, `PLAYWRIGHT_BROWSERS_PATH`, and `PAWLENS_TMP_DIR` to dedicated data storage, `1 MB` chunked streaming, `40 MP` pixel cap, and offline-guaranteed `local_cv_dsp` fallback.

---

## 4. Minor Non-Blocking Errata Found

1. **4 fps Flagship Video Prose Calculation (`R1_PAWLENS_COMPLEXITY_AND_QUOTA_ASSESSMENT.md` line 145):**  
   States `$0.1434 per 12s clip (Flagship) — 3.4×–3.9× cost explosion` for `F=48` (`53,650` input tokens). Direct evaluation of the Section 3.3 formula yields **`$0.141272`** with 70% audio track (`3.38×` vs `$0.041822`) or **`$0.138325`** vision-only (`3.56×` vs `$0.038875`), and **`$0.008775`** (`3.13×`) for Economy. This `~1.5%` illustration variance does not affect `quota_model.json` or any tier projections.
2. **Wire Size Typo in Risk `R-02` (`quota_model.json` line 412):**  
   `R-02.impact` reads `~37.65 MB wire (~45.83 MB uncompressed)`, whereas `reference_inventory.aggregates.first_visit_cat_wire_bytes` (`37,472,484 B`) and the Markdown report consistently state **`37.47 MB`** decimal (`35.74 MiB`).
3. **Implicit 1-Keyframe Formula for `hybrid_balanced_10pct_vlm`:**  
   `blended_req_hybrid_balanced` (`0.000031`, unrounded `0.00003079`) and the footnote (`$0.000513 / req`) reflect `0.10 × (0.60 + 0.25) × C_img` (escalating **1 representative keyframe** per escalated photo/video, consistent with `R-03`). Adding that explicit formula to `quota_model.json["formulas"]` and noting `"1 keyframe"` inline in Section 4 line 177 would improve self-documentation.
4. **Key Naming (`cdn_egress_gb` vs `GiB`):**  
   `quota_model.json` names keys `cdn_egress_gb` and `cdn_egress_usd_per_gb` while computing values with `/ 2^30` (`GiB`), which matches the `GiB` labels in the Markdown table (`0.436`, `4.362`, `87.247`, `872.474`).
