from __future__ import annotations

import base64
import io
import json
import re
from typing import Any, Literal

import httpx
import numpy as np
from PIL import Image

from app.config import Settings
from app.schemas import AudioAnalysisResponse, MediaAnalysisResponse

_OLLAMA_VISION_CACHE: dict[str, bool] = {}
_THINK_RE = re.compile(r"<think>.*?</think>", flags=re.DOTALL | re.IGNORECASE)


def _strip_think_and_extract_json(raw_text: str) -> dict[str, Any] | None:
    cleaned = _THINK_RE.sub("", raw_text or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        obj = json.loads(cleaned[start : end + 1])
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        return None


def probe_ollama_status(cfg: Settings) -> tuple[bool, list[str]]:
    if not cfg.enable_ollama:
        return False, []
    try:
        timeout = httpx.Timeout(cfg.ollama_health_timeout_s, connect=min(0.8, cfg.ollama_health_timeout_s))
        with httpx.Client(timeout=timeout, trust_env=False) as client:
            resp = client.get(f"{cfg.ollama_url}/api/tags")
            if resp.status_code != 200:
                return False, []
            data = resp.json()
            models = [m.get("name", "") for m in (data.get("models") or []) if m.get("name")]
            return True, models
    except Exception:
        return False, []


def _ollama_supports_vision(cfg: Settings, model_name: str) -> bool:
    if model_name in _OLLAMA_VISION_CACHE:
        return _OLLAMA_VISION_CACHE[model_name]
    has_vision = False
    try:
        with httpx.Client(timeout=cfg.ollama_health_timeout_s, trust_env=False) as client:
            resp = client.post(f"{cfg.ollama_url}/api/show", json={"model": model_name})
            if resp.status_code == 200:
                data = resp.json()
                caps = [str(c).lower() for c in (data.get("capabilities") or [])]
                has_vision = "vision" in caps
    except Exception:
        has_vision = False
    _OLLAMA_VISION_CACHE[model_name] = has_vision
    return has_vision


def _encode_jpeg_b64(rgb: np.ndarray, max_dim: int = 512) -> str:
    img = Image.fromarray(rgb)
    w, h = img.size
    if max(w, h) > max_dim:
        scale = max_dim / float(max(w, h))
        img = img.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=82)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _build_media_telemetry_prompt(res: MediaAnalysisResponse) -> str:
    f0 = res.frames[0] if res.frames else None
    summary = {
        "species": res.species,
        "subject_detected": res.subject_detected,
        "media_type": res.media_type,
        "duration_s": res.duration,
        "primary_mood": f0.mood if f0 else "unclear",
        "confidence": f0.confidence if f0 else 0.0,
        "valence": f0.valence if f0 else 0.0,
        "arousal": f0.arousal if f0 else 0.0,
        "metrics": f0.info.model_dump() if f0 else {},
        "audio_vocalization": res.audio.vocalization_class if res.audio else None,
    }
    return (
        "You are an animal behavior specialist. Given this quantitative CV/DSP telemetry JSON, "
        "return ONLY a compact JSON object with keys: title_zh, title_en, voice_zh, voice_en, "
        "meaning_zh, meaning_en, reply_zh, reply_en. Keep each field concise (<= 45 words), accurate, "
        "non-medical, and consistent with the telemetry.\nTelemetry:\n"
        + json.dumps(summary, ensure_ascii=False)
    )


def _apply_media_enrichment(res: MediaAnalysisResponse, data: dict[str, Any]) -> bool:
    required = ("title_zh", "title_en", "voice_zh", "voice_en", "meaning_zh", "meaning_en", "reply_zh", "reply_en")
    if not all(isinstance(data.get(k), str) and data[k].strip() for k in required):
        return False
    if res.frames:
        f0 = res.frames[0]
        f0.title_zh = data["title_zh"].strip()
        f0.title_en = data["title_en"].strip()
        f0.voice_zh = data["voice_zh"].strip()
        f0.voice_en = data["voice_en"].strip()
        f0.meaning_zh = data["meaning_zh"].strip()
        f0.meaning_en = data["meaning_en"].strip()
        f0.reply_zh = data["reply_zh"].strip()
        f0.reply_en = data["reply_en"].strip()
    return True


def _call_openai_vision(
    cfg: Settings,
    prompt: str,
    keyframe_rgb: np.ndarray | None,
) -> tuple[dict[str, Any] | None, str | None]:
    if not cfg.openai_api_key:
        return None, "OpenAI-compatible API key is not configured; fell back to local CV+DSP."
    content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
    if keyframe_rgb is not None:
        b64 = _encode_jpeg_b64(keyframe_rgb)
        content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})

    payload = {
        "model": cfg.openai_model,
        "messages": [{"role": "user", "content": content}],
        "temperature": 0.2,
        "max_tokens": 450,
    }
    headers = {"Authorization": f"Bearer {cfg.openai_api_key}", "Content-Type": "application/json"}
    try:
        with httpx.Client(timeout=cfg.openai_timeout_s) as client:
            resp = client.post(f"{cfg.openai_base_url}/chat/completions", headers=headers, json=payload)
            if resp.status_code != 200:
                return None, f"External VLM HTTP {resp.status_code}; fell back to local CV+DSP."
            body = resp.json()
            text = (((body.get("choices") or [{}])[0]).get("message") or {}).get("content", "")
            parsed = _strip_think_and_extract_json(text)
            if not parsed:
                return None, "External VLM returned non-JSON output; fell back to local CV+DSP."
            return parsed, None
    except Exception as exc:
        return None, f"External VLM request failed ({type(exc).__name__}); fell back to local CV+DSP."


def _call_ollama_enrichment(
    cfg: Settings,
    prompt: str,
    keyframe_rgb: np.ndarray | None,
) -> tuple[dict[str, Any] | None, str | None]:
    reachable, models = probe_ollama_status(cfg)
    if not reachable:
        return None, "Local Ollama server is offline or disabled; fell back to local CV+DSP."

    chosen_model = cfg.ollama_model
    if models and chosen_model not in models:
        # Pick first non-embedding model if configured model tag differs
        non_embed = [m for m in models if "bge" not in m.lower() and "embed" not in m.lower()]
        if non_embed:
            chosen_model = non_embed[0]

    msg: dict[str, Any] = {"role": "user", "content": prompt}
    if keyframe_rgb is not None and _ollama_supports_vision(cfg, chosen_model):
        msg["images"] = [_encode_jpeg_b64(keyframe_rgb)]

    payload = {
        "model": chosen_model,
        "messages": [msg],
        "stream": False,
        "think": False,
        "format": "json",
        "options": {"temperature": 0.2},
    }
    try:
        with httpx.Client(timeout=cfg.ollama_chat_timeout_s, trust_env=False) as client:
            resp = client.post(f"{cfg.ollama_url}/api/chat", json=payload)
            if resp.status_code != 200:
                return None, f"Ollama HTTP {resp.status_code}; fell back to local CV+DSP."
            body = resp.json()
            text = (body.get("message") or {}).get("content", "")
            parsed = _strip_think_and_extract_json(text)
            if not parsed:
                return None, "Ollama returned non-JSON output; fell back to local CV+DSP."
            return parsed, None
    except Exception as exc:
        return None, f"Ollama request failed ({type(exc).__name__}); fell back to local CV+DSP."


def maybe_enrich_media_analysis(
    res: MediaAnalysisResponse,
    keyframe_rgb: np.ndarray | None,
    requested_ai_mode: str | None,
    cfg: Settings,
) -> MediaAnalysisResponse:
    mode = (requested_ai_mode or cfg.ai_mode or "auto").strip().lower()
    if mode == "local_only" or not res.subject_detected:
        res.ai_provider_used = "local_cv_dsp"
        return res

    prompt = _build_media_telemetry_prompt(res)

    if mode == "openai_compatible":
        data, note = _call_openai_vision(cfg, prompt, keyframe_rgb)
        if data and _apply_media_enrichment(res, data):
            res.ai_provider_used = "openai_vision_enriched"
            res.fallback_note = None
        else:
            res.ai_provider_used = "local_cv_dsp"
            res.fallback_note = note or "AI provider returned incomplete JSON fields; fell back to local CV+DSP."
        return res

    if mode == "ollama":
        data, note = _call_ollama_enrichment(cfg, prompt, keyframe_rgb)
        if data and _apply_media_enrichment(res, data):
            res.ai_provider_used = "ollama_enriched"
            res.fallback_note = None
        else:
            res.ai_provider_used = "local_cv_dsp"
            res.fallback_note = note or "AI provider returned incomplete JSON fields; fell back to local CV+DSP."
        return res

    # mode == "auto": openai_compatible (if key) -> ollama (if reachable) -> local_cv_dsp
    if cfg.openai_api_key:
        data, note = _call_openai_vision(cfg, prompt, keyframe_rgb)
        if data and _apply_media_enrichment(res, data):
            res.ai_provider_used = "openai_vision_enriched"
            res.fallback_note = None
            return res
        res.fallback_note = note or "AI provider returned incomplete JSON fields; fell back to local CV+DSP."

    if cfg.enable_ollama:
        reachable, _ = probe_ollama_status(cfg)
        if reachable:
            data, note = _call_ollama_enrichment(cfg, prompt, keyframe_rgb)
            if data and _apply_media_enrichment(res, data):
                res.ai_provider_used = "ollama_enriched"
                res.fallback_note = None
                return res
            if not res.fallback_note:
                res.fallback_note = note or "AI provider returned incomplete JSON fields; fell back to local CV+DSP."

    res.ai_provider_used = "local_cv_dsp"
    return res


def maybe_enrich_audio_analysis(
    res: AudioAnalysisResponse,
    requested_ai_mode: str | None,
    cfg: Settings,
) -> AudioAnalysisResponse:
    mode = (requested_ai_mode or cfg.ai_mode or "auto").strip().lower()
    if mode == "local_only" or res.status != "ok" or res.vocalization_class == "unclear_vocalization":
        return res

    summary = {
        "vocalization_class": res.vocalization_class,
        "confidence": res.confidence,
        "duration_s": res.duration,
        "acoustics": res.acoustics.model_dump(exclude={"mfcc_summary"}),
    }
    prompt = (
        "You are a feline bioacoustics specialist. Given this cat vocalization telemetry JSON, "
        "return ONLY a compact JSON object with keys: mood_zh, mood_en, intent_zh, intent_en, "
        "reply_zh, reply_en, voice_zh, voice_en. Keep each concise and accurate.\nTelemetry:\n"
        + json.dumps(summary, ensure_ascii=False)
    )

    data: dict[str, Any] | None = None
    required = ("mood_zh", "mood_en", "intent_zh", "intent_en", "reply_zh", "reply_en", "voice_zh", "voice_en")

    def _is_valid_audio_enrichment(obj: dict[str, Any] | None) -> bool:
        return bool(obj) and all(isinstance(obj.get(k), str) and obj[k].strip() for k in required)

    if mode == "openai_compatible" or (mode == "auto" and cfg.openai_api_key):
        cand, _ = _call_openai_vision(cfg, prompt, None)
        if _is_valid_audio_enrichment(cand):
            data = cand

    if data is None and (mode == "ollama" or (mode == "auto" and cfg.enable_ollama and probe_ollama_status(cfg)[0])):
        cand, _ = _call_ollama_enrichment(cfg, prompt, None)
        if _is_valid_audio_enrichment(cand):
            data = cand

    if data:
        res.mood_zh = data["mood_zh"].strip()
        res.mood_en = data["mood_en"].strip()
        res.intent_zh = data["intent_zh"].strip()
        res.intent_en = data["intent_en"].strip()
        res.reply_zh = data["reply_zh"].strip()
        res.reply_en = data["reply_en"].strip()
        res.voice_zh = data["voice_zh"].strip()
        res.voice_en = data["voice_en"].strip()
    return res
