from __future__ import annotations

import io
import json
import os
import subprocess
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image


def _assert_norm_point(pt: list[float] | None, name: str) -> None:
    if pt is None:
        return
    assert len(pt) == 3, f"{name} must be [x, y, conf]"
    x, y, conf = pt
    assert 0.0 <= x <= 1.0, f"{name}.x out of range: {x}"
    assert 0.0 <= y <= 1.0, f"{name}.y out of range: {y}"
    assert 0.0 <= conf <= 1.0, f"{name}.conf out of range: {conf}"


def _assert_valid_frame(frame: dict[str, Any], expected_species: str | None = None) -> None:
    bbox = frame["bbox"]
    assert len(bbox) == 4
    bx, by, bw, bh = bbox
    assert 0.0 <= bx <= 1.0 and 0.0 <= by <= 1.0
    assert 0.0 < bw <= 1.0 and 0.0 < bh <= 1.0

    pts = frame["points"]
    for key in ("eyeR", "eyeL", "nose", "earR", "baseR", "midR", "earL", "baseL", "midL", "mouth"):
        _assert_norm_point(pts.get(key), key)
    assert pts["eyeR"] is not None and pts["eyeL"] is not None and pts["nose"] is not None

    assert frame["mood"] and frame["mood"] != "unclear"
    assert len(frame["cues"]) >= 1
    assert -1.0 <= frame["valence"] <= 1.0
    assert 0.0 <= frame["arousal"] <= 1.0
    assert 0.0 < frame["confidence"] <= 1.0

    for base in ("title", "voice", "meaning", "reply", "reason"):
        assert isinstance(frame[f"{base}_zh"], str) and frame[f"{base}_zh"].strip()
        assert isinstance(frame[f"{base}_en"], str) and frame[f"{base}_en"].strip()

    if expected_species:
        assert frame["kind"] == expected_species


def test_health_and_samples(client: TestClient) -> None:
    resp = client.get("/api/health")
    assert resp.status_code == 200
    health = resp.json()
    assert health["status"] == "ok"
    assert health["ffmpeg_available"] is True
    assert health["storage_dir_c_clean"] is True

    s_resp = client.get("/api/samples")
    assert s_resp.status_code == 200
    samples = s_resp.json()
    assert isinstance(samples, list) and len(samples) >= 8
    media_types = {s["media_type"] for s in samples}
    assert {"image", "video", "audio"}.issubset(media_types)
    first = samples[0]
    for k in ("id", "kind", "media_type", "title_zh", "title_en", "url", "description_zh", "description_en"):
        assert first.get(k)
    asset_resp = client.get(first["url"])
    assert asset_resp.status_code == 200


@pytest.mark.parametrize(
    ("filename", "expected_species"),
    [
        ("cat_curious.jpg", "cat"),
        ("cat_relaxed.jpg", "cat"),
        ("dog_attentive.jpg", "dog"),
        ("dog_playful.jpg", "dog"),
    ],
)
def test_analyze_real_pet_photos(client: TestClient, fixtures_dir: Path, filename: str, expected_species: str) -> None:
    fpath = fixtures_dir / filename
    with fpath.open("rb") as fh:
        resp = client.post(
            "/api/analyze/media",
            files={"file": (filename, fh, "image/jpeg")},
            data={"species": "auto", "ai_mode": "local_only"},
        )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["media_type"] == "image"
    assert data["subject_detected"] is True
    assert data["ai_provider_used"] == "local_cv_dsp"
    assert len(data["frames"]) == 1
    assert data["species"] in {"cat", "dog"}
    assert 0.0 < data["species_confidence"] <= 1.0
    assert data["audio"] is None
    assert len(data["evidence"]["references"]) >= 1
    _assert_valid_frame(data["frames"][0])

    # Verify explicit species override works cleanly in both directions
    override = "dog" if expected_species == "cat" else "cat"
    with fpath.open("rb") as fh:
        ov_resp = client.post(
            "/api/analyze/media",
            files={"file": (filename, fh, "image/jpeg")},
            data={"species": override, "ai_mode": "local_only"},
        )
    assert ov_resp.status_code == 200
    ov_data = ov_resp.json()
    assert ov_data["species"] == override
    _assert_valid_frame(ov_data["frames"][0], expected_species=override)


def test_analyze_optional_avif_if_present(client: TestClient, fixtures_dir: Path) -> None:
    avif_path = fixtures_dir / "test_cat.avif"
    if not avif_path.exists():
        pytest.skip("Optional test_cat.avif fixture not present")
    with avif_path.open("rb") as fh:
        resp = client.post(
            "/api/analyze/media",
            files={"file": ("test_cat.avif", fh, "image/avif")},
            data={"species": "cat", "ai_mode": "local_only"},
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["media_type"] == "image"
    assert data["species"] == "cat"


def test_analyze_cat_video_with_meow_and_dog_silent_video(client: TestClient, fixtures_dir: Path) -> None:
    cat_vid = fixtures_dir / "cat_with_meow.mp4"
    with cat_vid.open("rb") as fh:
        resp = client.post(
            "/api/analyze/media",
            files={"file": ("cat_with_meow.mp4", fh, "video/mp4")},
            data={"species": "cat", "ai_mode": "local_only"},
        )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["media_type"] == "video"
    assert data["species"] == "cat"
    assert data["subject_detected"] is True
    assert data["duration"] > 1.0
    assert len(data["frames"]) >= 3
    assert len(data["keyframes"]) >= 1
    assert len(data["timeline_events"]) >= 1
    assert data["audio"] is not None
    assert data["audio"]["status"] == "ok"
    assert data["audio"]["source_type"] == "video_extracted"
    assert data["audio"]["vocalization_class"] == "meow_solicitation"

    dog_vid = fixtures_dir / "dog_silent.mp4"
    with dog_vid.open("rb") as fh:
        d_resp = client.post(
            "/api/analyze/media",
            files={"file": ("dog_silent.mp4", fh, "video/mp4")},
            data={"species": "dog", "ai_mode": "local_only"},
        )
    assert d_resp.status_code == 200, d_resp.text
    d_data = d_resp.json()
    assert d_data["media_type"] == "video"
    assert d_data["species"] == "dog"
    assert len(d_data["frames"]) >= 2
    assert d_data["audio"] is not None
    assert d_data["audio"]["status"] == "no_audio_track"
    assert d_data["audio"]["vocalization_class"] == "no_audio_track"


def test_dog_video_with_audio_gates_non_feline_track(
    client: TestClient, fixtures_dir: Path, tmp_d_dir: Path
) -> None:
    import shutil

    ffmpeg = os.getenv("PAWLENS_FFMPEG_BIN") or shutil.which("ffmpeg") or "ffmpeg"
    dog_with_audio = tmp_d_dir / "dog_with_audio.mp4"
    proc = subprocess.run(
        [
            ffmpeg,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(fixtures_dir / "dog_silent.mp4"),
            "-i",
            str(fixtures_dir / "meow_solicitation.wav"),
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-shortest",
            str(dog_with_audio),
        ],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert proc.returncode == 0 and dog_with_audio.exists(), proc.stderr

    with dog_with_audio.open("rb") as fh:
        resp = client.post(
            "/api/analyze/media",
            files={"file": ("dog_with_audio.mp4", fh, "video/mp4")},
            data={"species": "dog", "ai_mode": "local_only"},
        )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["species"] == "dog"
    assert data["audio"] is not None
    assert data["audio"]["status"] == "non_feline_track"
    assert data["audio"]["vocalization_class"] == "unclear_vocalization"
    assert len(data["audio"]["waveform"]) > 0
    assert len(data["audio"]["spectrogram"]["db_matrix"]) > 0


def test_blank_gray_image_degrades_to_unclear(client: TestClient, fixtures_dir: Path) -> None:
    with (fixtures_dir / "blank_gray.png").open("rb") as fh:
        resp = client.post(
            "/api/analyze/media",
            files={"file": ("blank_gray.png", fh, "image/png")},
            data={"species": "auto", "ai_mode": "local_only"},
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["subject_detected"] is False
    assert len(data["frames"]) == 1
    assert data["frames"][0]["mood"] == "unclear"


def test_context_interpret_and_report_export(client: TestClient, fixtures_dir: Path) -> None:
    with (fixtures_dir / "cat_curious.jpg").open("rb") as fh:
        media_resp = client.post(
            "/api/analyze/media",
            files={"file": ("cat_curious.jpg", fh, "image/jpeg")},
            data={"species": "cat", "ai_mode": "local_only"},
        )
    assert media_resp.status_code == 200
    media_json = media_resp.json()
    f0 = media_json["frames"][0]

    ctx_resp = client.post(
        "/api/interpret/context",
        json={
            "species": "cat",
            "context_key": "feeding",
            "frame": {
                "points": f0["points"],
                "info": f0["info"],
                "signals": f0["signals"],
                "mood": f0["mood"],
                "confidence": f0["confidence"],
                "valence": f0["valence"],
                "arousal": f0["arousal"],
            },
            "t": 0.0,
        },
    )
    assert ctx_resp.status_code == 200
    ctx_data = ctx_resp.json()
    assert ctx_data["source"] == "owner"
    assert ctx_data["title_zh"] and ctx_data["title_en"]
    assert ctx_data["reply_zh"] and ctx_data["reply_en"]

    # Export JSON
    exp_json_resp = client.post(
        "/api/export/report",
        json={"format": "json", "media_analysis": media_json, "audio_analysis": None, "lang": "bi"},
    )
    assert exp_json_resp.status_code == 200
    assert "application/json" in exp_json_resp.headers["content-type"]
    parsed = json.loads(exp_json_resp.text)
    assert parsed["media_analysis"]["analysis_id"] == media_json["analysis_id"]

    # Export Markdown
    exp_md_resp = client.post(
        "/api/export/report",
        json={"format": "md", "media_analysis": media_json, "audio_analysis": None, "lang": "bi"},
    )
    assert exp_md_resp.status_code == 200
    assert "text/markdown" in exp_md_resp.headers["content-type"]
    assert "# PawLens Studio Behavioral & Bioacoustic Report" in exp_md_resp.text
    assert media_json["analysis_id"] in exp_md_resp.text


def test_ai_provider_graceful_fallback(
    client: TestClient, fixtures_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PAWLENS_OPENAI_API_KEY", "")
    monkeypatch.setenv("PAWLENS_OLLAMA_URL", "http://127.0.0.1:59999")
    monkeypatch.setenv("PAWLENS_OLLAMA_HEALTH_TIMEOUT_S", "0.2")

    for requested_mode in ("openai_compatible", "ollama"):
        with (fixtures_dir / "cat_curious.jpg").open("rb") as fh:
            resp = client.post(
                "/api/analyze/media",
                files={"file": ("cat_curious.jpg", fh, "image/jpeg")},
                data={"species": "cat", "ai_mode": requested_mode},
            )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["ai_provider_used"] == "local_cv_dsp"
        assert isinstance(data["fallback_note"], str) and len(data["fallback_note"]) > 5


@pytest.mark.parametrize(
    ("filename", "content_type", "expected_status"),
    [
        ("empty.wav", "audio/wav", {400, 415}),
        ("tiny_16x16.png", "image/png", {422}),
        ("not_media.txt", "text/plain", {415}),
    ],
)
def test_negative_media_inputs_return_structured_json(
    client: TestClient, fixtures_dir: Path, filename: str, content_type: str, expected_status: set[int]
) -> None:
    with (fixtures_dir / filename).open("rb") as fh:
        resp = client.post(
            "/api/analyze/media",
            files={"file": (filename, fh, content_type)},
        )
    assert resp.status_code in expected_status
    assert resp.status_code != 500
    detail = resp.json()["detail"]
    assert detail["error_code"]
    assert detail["message_zh"] and detail["message_en"]
    assert isinstance(detail["supported_formats"], list)


def test_corrupt_image_bytes_and_invalid_species(client: TestClient) -> None:
    bad_img = client.post(
        "/api/analyze/media",
        files={"file": ("corrupt.jpg", b"NOT_A_REAL_JPEG_HEADER_0000", "image/jpeg")},
    )
    assert bad_img.status_code == 400
    assert bad_img.json()["detail"]["error_code"] == "CORRUPT_IMAGE"

    bad_vid = client.post(
        "/api/analyze/media",
        files={"file": ("corrupt.mp4", b"NOT_A_REAL_MP4_STREAM_0000", "video/mp4")},
    )
    assert bad_vid.status_code == 400
    assert bad_vid.json()["detail"]["error_code"] in {"CORRUPT_MEDIA", "CORRUPT_VIDEO", "NO_MEDIA_STREAMS"}

    bad_sp = client.post(
        "/api/analyze/media",
        files={"file": ("tiny.jpg", b"1234", "image/jpeg")},
        data={"species": "parrot"},
    )
    assert bad_sp.status_code == 422
    assert bad_sp.json()["detail"]["error_code"] == "INVALID_SPECIES"


def test_image_over_40m_pixels_rejected(client: TestClient) -> None:
    img = Image.new("RGB", (7000, 7000), color=(120, 140, 160))
    buf = io.BytesIO()
    img.save(buf, format="PNG", compress_level=1)
    buf.seek(0)

    resp = client.post(
        "/api/analyze/media",
        files={"file": ("huge_7000x7000.png", buf, "image/png")},
    )
    assert resp.status_code == 422, resp.text
    detail = resp.json()["detail"]
    assert detail["error_code"] == "IMAGE_TOO_MANY_PIXELS"


def test_checkerboard_degrades_to_unclear(client: TestClient) -> None:
    size = 512
    tile = 32
    yy, xx = np.indices((size, size))
    board = (((yy // tile) + (xx // tile)) % 2) * 200 + 28
    rgb = np.stack([board, board, board], axis=-1).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(rgb).save(buf, format="PNG")
    buf.seek(0)

    resp = client.post(
        "/api/analyze/media",
        files={"file": ("checkerboard.png", buf, "image/png")},
        data={"species": "auto", "ai_mode": "local_only"},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["subject_detected"] is False
    assert data["frames"][0]["mood"] == "unclear"


def test_incomplete_json_enrichment_sets_fallback_note(
    client: TestClient, fixtures_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.ai_providers as ai_providers
    from app.config import load_settings
    from app.schemas import AudioAnalysisResponse

    monkeypatch.setenv("PAWLENS_OPENAI_API_KEY", "sk-test-dummy")
    monkeypatch.setattr(ai_providers, "_call_openai_vision", lambda cfg, prompt, rgb: ({"title_zh": "only_one"}, None))

    with (fixtures_dir / "cat_curious.jpg").open("rb") as fh:
        resp = client.post(
            "/api/analyze/media",
            files={"file": ("cat_curious.jpg", fh, "image/jpeg")},
            data={"species": "cat", "ai_mode": "openai_compatible"},
        )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["ai_provider_used"] == "local_cv_dsp"
    assert isinstance(data["fallback_note"], str) and data["fallback_note"].strip()

    # Also verify maybe_enrich_audio_analysis in mode="auto" falls back from failed OpenAI to Ollama
    monkeypatch.setenv("PAWLENS_ENABLE_OLLAMA", "1")
    monkeypatch.setattr(ai_providers, "_call_openai_vision", lambda cfg, prompt, rgb: (None, "OpenAI failed"))
    monkeypatch.setattr(ai_providers, "probe_ollama_status", lambda cfg: (True, ["qwen3:30b-a3b"]))
    ollama_audio_payload = {
        "mood_zh": "期待互动（Ollama 接力）",
        "mood_en": "Expectant social (Ollama fallback)",
        "intent_zh": "希望你陪我玩或添粮",
        "intent_en": "Seeking play or meal attention",
        "reply_zh": "轻声回应并准备互动",
        "reply_en": "Respond softly and engage",
        "voice_zh": "喵呜，快来看我！",
        "voice_en": "Meow, look over here!",
    }
    monkeypatch.setattr(ai_providers, "_call_ollama_enrichment", lambda cfg, prompt, rgb: (ollama_audio_payload, None))

    base_audio = AudioAnalysisResponse(
        status="ok",
        duration=1.2,
        sample_rate=16000,
        source_type="audio",
        vocalization_class="meow_solicitation",
        label_zh="呼唤喵叫",
        label_en="Solicitation Meow",
        confidence=0.85,
        mood_zh="原始情绪",
        mood_en="Base mood",
        intent_zh="原始意图",
        intent_en="Base intent",
        reply_zh="原始建议",
        reply_en="Base reply",
        voice_zh="原始旁白",
        voice_en="Base voice",
        valence=0.5,
        arousal=0.6,
        message_zh="ok",
        message_en="ok",
    )
    enriched = ai_providers.maybe_enrich_audio_analysis(base_audio, "auto", load_settings())
    assert enriched.mood_en == "Expectant social (Ollama fallback)"
    assert enriched.voice_zh == "喵呜，快来看我！"
