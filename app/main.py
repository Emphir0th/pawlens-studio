from __future__ import annotations

import json
import shutil
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from app.ai_providers import (
    maybe_enrich_audio_analysis,
    maybe_enrich_media_analysis,
    probe_ollama_status,
)
from app.audio_analyzer import analyze_audio_wav
from app.config import (
    SUPPORTED_AUDIO_FORMATS,
    SUPPORTED_MEDIA_FORMATS,
    ensure_runtime_dirs,
    is_c_storage_clean,
    load_settings,
)
from app.knowledge_base import CAT_MOODS, CONTEXT_OVERRIDES, DOG_MOODS, SAMPLE_ITEMS
from app.media_io import (
    MediaValidationError,
    SampledFrame,
    cleanup_old_temp_dirs,
    create_request_workdir,
    extract_audio_to_wav,
    extract_video_frames_and_audio,
    load_image_frame,
    stream_upload_to_file,
    validate_audio_extension,
    validate_media_extension,
)
from app.schemas import (
    AudioAnalysisResponse,
    ContextInterpretRequest,
    ContextInterpretResponse,
    HealthResponse,
    MediaAnalysisResponse,
    ReportExportRequest,
    SampleItem,
)
from app.vision_analyzer import analyze_visual_frames

APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / "static"
SAMPLES_DIR = STATIC_DIR / "samples"
STATIC_DIR.mkdir(parents=True, exist_ok=True)
SAMPLES_DIR.mkdir(parents=True, exist_ok=True)


@asynccontextmanager
async def lifespan(_: FastAPI):
    cfg = load_settings()
    ensure_runtime_dirs(cfg)
    cleanup_old_temp_dirs(cfg.tmp_dir, max_age_seconds=3600)
    yield


app = FastAPI(
    title="PawLens Studio API",
    version="1.0.0",
    description="Pet expression, demeanor, and feline bioacoustic vocalization analysis API.",
    lifespan=lifespan,
)


@app.exception_handler(MediaValidationError)
async def media_validation_exception_handler(_: Request, exc: MediaValidationError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.to_detail()})


@app.get("/api/health", response_model=HealthResponse)
def get_health() -> HealthResponse:
    cfg = load_settings()
    ffmpeg_ok = bool(shutil.which(cfg.ffmpeg_bin) or Path(cfg.ffmpeg_bin).exists()) and bool(
        shutil.which(cfg.ffprobe_bin) or Path(cfg.ffprobe_bin).exists()
    )
    ollama_ok, _ = probe_ollama_status(cfg)
    return HealthResponse(
        status="ok",
        ffmpeg_available=ffmpeg_ok,
        ai_mode=cfg.ai_mode,
        external_api_configured=bool(cfg.openai_api_key),
        ollama_reachable=ollama_ok,
        storage_dir_c_clean=is_c_storage_clean(),
    )


@app.get("/api/samples", response_model=list[SampleItem])
def get_samples() -> list[SampleItem]:
    available = [s for s in SAMPLE_ITEMS if (SAMPLES_DIR / Path(s.url).name).exists()]
    return available if available else SAMPLE_ITEMS


@app.post("/api/analyze/media", response_model=MediaAnalysisResponse)
async def analyze_media(
    file: UploadFile = File(...),
    species: str = Form("auto"),
    ai_mode: str = Form("auto"),
    context_key: str | None = Form(None),
    context_time: float | None = Form(None),
) -> MediaAnalysisResponse:
    del context_time  # Reserved for client timeline marker alignment
    cfg = load_settings()
    ensure_runtime_dirs(cfg)

    sp_norm = (species or "auto").strip().lower()
    if sp_norm not in {"auto", "cat", "dog"}:
        raise MediaValidationError(
            status_code=422,
            error_code="INVALID_SPECIES",
            message_zh="species 参数仅支持 auto、cat 或 dog。",
            message_en="Invalid species parameter; expected 'auto', 'cat', or 'dog'.",
            supported_formats=SUPPORTED_MEDIA_FORMATS,
        )
    sp_literal: Literal["auto", "cat", "dog"] = sp_norm  # type: ignore[assignment]

    ext, media_kind = validate_media_extension(file.filename)
    workdir = create_request_workdir(cfg.tmp_dir)
    try:
        upload_path = workdir / f"upload.{ext}"
        await stream_upload_to_file(file, upload_path, cfg, SUPPORTED_MEDIA_FORMATS)

        if media_kind == "image":
            orig_w, orig_h, rgb = load_image_frame(upload_path, workdir, cfg)
            sampled = [SampledFrame(idx=0, t=0.0, rgb=rgb)]
            res = analyze_visual_frames(
                frames=sampled,
                orig_width=orig_w,
                orig_height=orig_h,
                media_type="image",
                duration=0.0,
                fps_sampled=0.0,
                species_override=sp_literal,
                context_key=context_key,
                audio_result=None,
            )
            keyframe_rgb = rgb
        else:
            decoded = extract_video_frames_and_audio(upload_path, workdir, cfg)
            res = analyze_visual_frames(
                frames=decoded.frames,
                orig_width=decoded.orig_width,
                orig_height=decoded.orig_height,
                media_type="video",
                duration=decoded.duration,
                fps_sampled=decoded.fps_sampled,
                species_override=sp_literal,
                context_key=context_key,
                audio_result=None,
            )
            if decoded.has_audio and decoded.audio_wav_path is not None:
                audio_res = analyze_audio_wav(
                    decoded.audio_wav_path,
                    duration=decoded.duration,
                    source_type="video_extracted",
                    species_hint=res.species,
                )
            else:
                audio_res = analyze_audio_wav(
                    None,
                    duration=decoded.duration,
                    source_type="video_extracted",
                    species_hint=res.species,
                )
            res.audio = audio_res
            keyframe_rgb = decoded.frames[0].rgb if decoded.frames else None

        res = maybe_enrich_media_analysis(res, keyframe_rgb, ai_mode, cfg)
        return res
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


@app.post("/api/analyze/audio", response_model=AudioAnalysisResponse)
async def analyze_audio(
    file: UploadFile = File(...),
    ai_mode: str = Form("auto"),
) -> AudioAnalysisResponse:
    cfg = load_settings()
    ensure_runtime_dirs(cfg)
    ext, source_kind = validate_audio_extension(file.filename)
    workdir = create_request_workdir(cfg.tmp_dir)
    try:
        upload_path = workdir / f"upload.{ext}"
        await stream_upload_to_file(file, upload_path, cfg, SUPPORTED_AUDIO_FORMATS)
        decoded = extract_audio_to_wav(upload_path, source_kind, workdir, cfg)
        res = analyze_audio_wav(
            decoded.wav_path,
            duration=decoded.duration,
            source_type=decoded.source_type,  # type: ignore[arg-type]
            species_hint="cat",
        )
        res = maybe_enrich_audio_analysis(res, ai_mode, cfg)
        return res
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


@app.post("/api/interpret/context", response_model=ContextInterpretResponse)
def interpret_context(req: ContextInterpretRequest) -> ContextInterpretResponse:
    del req.t
    ctx = (req.context_key or "auto").strip().lower()
    catalog = CAT_MOODS if req.species == "cat" else DOG_MOODS

    if ctx != "auto" and ctx in CONTEXT_OVERRIDES:
        ov = CONTEXT_OVERRIDES[ctx].get(req.species)
        if ov:
            return ContextInterpretResponse(
                mood=ov["mood"],
                title_zh=ov["title_zh"],
                title_en=ov["title_en"],
                voice_zh=ov["voice_zh"],
                voice_en=ov["voice_en"],
                meaning_zh=ov["meaning_zh"],
                meaning_en=ov["meaning_en"],
                reply_zh=ov["reply_zh"],
                reply_en=ov["reply_en"],
                reason_zh=ov["reason_zh"],
                reason_en=ov["reason_en"],
                source="owner",
            )

    base_mood = req.frame.mood if req.frame.mood in catalog else ("relaxed_content" if req.species == "cat" else "relaxed_happy")
    entry = catalog[base_mood]
    return ContextInterpretResponse(
        mood=base_mood,
        title_zh=entry["title_zh"],
        title_en=entry["title_en"],
        voice_zh=entry["voice_zh"],
        voice_en=entry["voice_en"],
        meaning_zh=entry["meaning_zh"],
        meaning_en=entry["meaning_en"],
        reply_zh=entry["reply_zh"],
        reply_en=entry["reply_en"],
        reason_zh=entry.get("reason_zh", entry["meaning_zh"]),
        reason_en=entry.get("reason_en", entry["meaning_en"]),
        source="auto",
    )


@app.post("/api/export/report")
def export_report(req: ReportExportRequest) -> Response:
    if req.format == "json":
        payload = {
            "media_analysis": req.media_analysis.model_dump() if req.media_analysis else None,
            "audio_analysis": req.audio_analysis.model_dump() if req.audio_analysis else None,
            "lang": req.lang,
        }
        return Response(
            content=json.dumps(payload, ensure_ascii=False, indent=2),
            media_type="application/json; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="pawlens_report.json"'},
        )

    lines: list[str] = ["# PawLens Studio Behavioral & Bioacoustic Report\n"]
    if req.media_analysis:
        ma = req.media_analysis
        f0 = ma.frames[0] if ma.frames else None
        lines.append("## Visual Expression & Demeanor / 视觉神态解读")
        lines.append(f"- **Analysis ID**: `{ma.analysis_id}`")
        lines.append(f"- **Media Type**: `{ma.media_type}` ({ma.width}x{ma.height}, duration={ma.duration}s)")
        lines.append(f"- **Species**: `{ma.species}` (confidence={ma.species_confidence:.2f}, subject_detected={ma.subject_detected})")
        lines.append(f"- **AI Provider**: `{ma.ai_provider_used}`")
        if f0:
            if req.lang in {"bi", "zh"}:
                lines.append(f"- **情绪结论 (ZH)**: {f0.title_zh} (`{f0.mood}`, 置信度 {f0.confidence:.2f})")
                lines.append(f"- **心声旁白 (ZH)**: {f0.voice_zh}")
                lines.append(f"- **行为解析 (ZH)**: {f0.meaning_zh}")
                lines.append(f"- **互动建议 (ZH)**: {f0.reply_zh}")
            if req.lang in {"bi", "en"}:
                lines.append(f"- **Mood (EN)**: {f0.title_en} (`{f0.mood}`, confidence {f0.confidence:.2f})")
                lines.append(f"- **Voiceover (EN)**: {f0.voice_en}")
                lines.append(f"- **Meaning (EN)**: {f0.meaning_en}")
                lines.append(f"- **Owner Reply (EN)**: {f0.reply_en}")
            lines.append(
                f"- **Metrics**: valence={f0.valence:+.2f}, arousal={f0.arousal:.2f}, "
                f"tilt={f0.info.tilt:+.1f}°, eye_aperture={f0.info.eye_aperture:.2f}, mouth_open={f0.info.mouth_open:.2f}"
            )
        lines.append("")

    aud = req.audio_analysis or (req.media_analysis.audio if req.media_analysis else None)
    if aud:
        lines.append("## Cat Vocalization Bioacoustics / 猫叫声学解读")
        lines.append(f"- **Status**: `{aud.status}` | **Class**: `{aud.vocalization_class}` (confidence={aud.confidence:.2f})")
        lines.append(f"- **Duration**: {aud.duration}s @ {aud.sample_rate} Hz (`{aud.source_type}`)")
        if req.lang in {"bi", "zh"}:
            lines.append(f"- **类别与情绪 (ZH)**: {aud.label_zh} — {aud.mood_zh}")
            lines.append(f"- **沟通意图 (ZH)**: {aud.intent_zh}")
            lines.append(f"- **铲屎官应对 (ZH)**: {aud.reply_zh}")
        if req.lang in {"bi", "en"}:
            lines.append(f"- **Class & Mood (EN)**: {aud.label_en} — {aud.mood_en}")
            lines.append(f"- **Intent (EN)**: {aud.intent_en}")
            lines.append(f"- **Suggested Reply (EN)**: {aud.reply_en}")
        ac = aud.acoustics
        lines.append(
            f"- **Acoustics**: F0_med={ac.f0_median_hz:.1f} Hz, Centroid={ac.spectral_centroid_hz:.1f} Hz, "
            f"HNR={ac.hnr_db:.1f} dB, PurrMod={ac.purr_mod_ratio:.2f}, Bursts={ac.burst_count}, RMS={ac.mean_rms_dbfs:.1f} dBFS"
        )
        lines.append("")

    md_text = "\n".join(lines)
    return Response(
        content=md_text,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="pawlens_report.md"'},
    )


app.mount("/samples", StaticFiles(directory=str(SAMPLES_DIR)), name="samples")
app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="static")
