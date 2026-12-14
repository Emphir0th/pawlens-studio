from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field


class ErrorDetail(BaseModel):
    error_code: str
    message_zh: str
    message_en: str
    supported_formats: list[str] = Field(default_factory=list)


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    ffmpeg_available: bool
    ai_mode: str
    external_api_configured: bool
    ollama_reachable: bool
    storage_dir_c_clean: bool


class SampleItem(BaseModel):
    id: str
    kind: Literal["cat", "dog"]
    media_type: Literal["image", "video", "audio"]
    title_zh: str
    title_en: str
    url: str
    thumb_url: str
    description_zh: str
    description_en: str


class AcousticsTelemetry(BaseModel):
    f0_median_hz: float = 0.0
    f0_min_hz: float = 0.0
    f0_max_hz: float = 0.0
    f0_slope_hz_per_s: float = 0.0
    spectral_centroid_hz: float = 0.0
    spectral_flatness: float = 0.0
    hnr_db: float = 0.0
    zcr: float = 0.0
    purr_mod_ratio: float = 0.0
    burst_count: int = 0
    burst_rate_hz: float = 0.0
    mean_rms_dbfs: float = -96.0
    peak_dbfs: float = -96.0
    mfcc_summary: list[float] = Field(default_factory=list)


class AudioCue(BaseModel):
    name_zh: str
    name_en: str
    value_str: str
    explanation_zh: str
    explanation_en: str


class AudioSegment(BaseModel):
    t_start: float
    t_end: float
    vocalization_class: str
    label_zh: str
    label_en: str
    f0_hz: float
    rms_dbfs: float
    confidence: float


class PitchPoint(BaseModel):
    t: float
    hz: float


class SpectrogramData(BaseModel):
    times: list[float] = Field(default_factory=list)
    freqs_hz: list[float] = Field(default_factory=list)
    db_matrix: list[list[float]] = Field(default_factory=list)


VocalizationClass = Literal[
    "meow_solicitation",
    "purr",
    "trill_chirp",
    "chatter",
    "yowl_howl",
    "hiss_spit",
    "growl",
    "unclear_vocalization",
    "silence_ambient",
    "no_audio_track",
]


class AudioAnalysisResponse(BaseModel):
    status: Literal["ok", "silent", "no_audio_track", "non_feline_track"]
    duration: float
    sample_rate: int
    source_type: Literal["audio", "video_extracted"]
    vocalization_class: VocalizationClass
    label_zh: str
    label_en: str
    confidence: float
    mood_zh: str
    mood_en: str
    intent_zh: str
    intent_en: str
    reply_zh: str
    reply_en: str
    voice_zh: str
    voice_en: str
    valence: float
    arousal: float
    message_zh: str
    message_en: str
    acoustics: AcousticsTelemetry = Field(default_factory=AcousticsTelemetry)
    cues: list[AudioCue] = Field(default_factory=list)
    segments: list[AudioSegment] = Field(default_factory=list)
    waveform: list[float] = Field(default_factory=list)
    f0_contour: list[PitchPoint] = Field(default_factory=list)
    spectrogram: SpectrogramData = Field(default_factory=SpectrogramData)


class CueItem(BaseModel):
    icon: str
    label_zh: str
    label_en: str
    anchor: str
    weight: float
    detail_zh: str
    detail_en: str


class FrameInfo(BaseModel):
    tilt: float = 0.0
    turn: float = 0.0
    ears: list[float] = Field(default_factory=lambda: [0.0, 0.0])
    span: float = 0.0
    eye_aperture: float = 0.5
    mouth_open: float = 0.0
    motion_energy: float = 0.0
    scale_ratio: float = 0.0


class FramePoints(BaseModel):
    eyeR: list[float] | None = None
    eyeL: list[float] | None = None
    nose: list[float] | None = None
    earR: list[float] | None = None
    baseR: list[float] | None = None
    midR: list[float] | None = None
    earL: list[float] | None = None
    baseL: list[float] | None = None
    midL: list[float] | None = None
    mouth: list[float] | None = None


class FrameAnalysis(BaseModel):
    idx: int
    t: float
    cy: float
    kind: Literal["cat", "dog"]
    bbox: list[float]
    points: FramePoints
    info: FrameInfo
    signals: dict[str, Any] = Field(default_factory=dict)
    mood: str
    title_zh: str
    title_en: str
    voice_zh: str
    voice_en: str
    meaning_zh: str
    meaning_en: str
    reply_zh: str
    reply_en: str
    reason_zh: str
    reason_en: str
    confidence: float
    valence: float
    arousal: float
    cues: list[CueItem] = Field(default_factory=list)


class TimelineEvent(BaseModel):
    t_start: float
    t_end: float
    mood: str
    title_zh: str
    title_en: str
    peak_t: float
    summary_zh: str
    summary_en: str


class KeyframeMarker(BaseModel):
    t: float
    delta: float
    mood: str
    label_zh: str
    label_en: str


class EvidenceReference(BaseModel):
    id: str
    title: str
    url: str
    summary_zh: str
    summary_en: str


class EvidenceBundle(BaseModel):
    source: Literal["auto", "owner", "sample"]
    references: list[EvidenceReference] = Field(default_factory=list)
    disclaimer_zh: str
    disclaimer_en: str


class MediaAnalysisResponse(BaseModel):
    analysis_id: str
    media_type: Literal["image", "video"]
    species: Literal["cat", "dog"]
    species_confidence: float
    subject_detected: bool
    width: int
    height: int
    duration: float
    fps_sampled: float
    ai_provider_used: Literal["local_cv_dsp", "ollama_enriched", "openai_vision_enriched"]
    fallback_note: str | None = None
    frames: list[FrameAnalysis]
    timeline_events: list[TimelineEvent] = Field(default_factory=list)
    keyframes: list[KeyframeMarker] = Field(default_factory=list)
    audio: AudioAnalysisResponse | None = None
    evidence: EvidenceBundle


class ContextFrameInput(BaseModel):
    points: dict[str, Any] = Field(default_factory=dict)
    info: dict[str, Any] = Field(default_factory=dict)
    signals: dict[str, Any] = Field(default_factory=dict)
    mood: str = "curious_alert"
    confidence: float = 0.7
    valence: float = 0.0
    arousal: float = 0.5


class ContextInterpretRequest(BaseModel):
    species: Literal["cat", "dog"]
    context_key: str
    frame: ContextFrameInput
    t: float = 0.0


class ContextInterpretResponse(BaseModel):
    mood: str
    title_zh: str
    title_en: str
    voice_zh: str
    voice_en: str
    meaning_zh: str
    meaning_en: str
    reply_zh: str
    reply_en: str
    reason_zh: str
    reason_en: str
    source: Literal["owner", "auto"] = "owner"


class ReportExportRequest(BaseModel):
    format: Literal["json", "md"] = "md"
    media_analysis: MediaAnalysisResponse | None = None
    audio_analysis: AudioAnalysisResponse | None = None
    lang: Literal["bi", "zh", "en"] = "bi"
