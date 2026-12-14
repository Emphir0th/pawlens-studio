from __future__ import annotations

import wave
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient


def _assert_spectrogram_valid(spec: dict[str, Any]) -> None:
    times = spec["times"]
    freqs = spec["freqs_hz"]
    mat = spec["db_matrix"]
    assert 1 <= len(times) <= 96
    assert 1 <= len(freqs) <= 48
    assert len(mat) == len(times)
    assert all(len(row) == len(freqs) for row in mat)


@pytest.mark.parametrize(
    ("filename", "mime", "expected_class"),
    [
        ("meow_solicitation.wav", "audio/wav", "meow_solicitation"),
        ("purr.mp3", "audio/mpeg", "purr"),
        ("trill.ogg", "audio/ogg", "trill_chirp"),
        ("chatter.wav", "audio/wav", "chatter"),
        ("hiss.wav", "audio/wav", "hiss_spit"),
    ],
)
def test_analyze_feline_audio_classes(
    client: TestClient, fixtures_dir: Path, filename: str, mime: str, expected_class: str
) -> None:
    fpath = fixtures_dir / filename
    with fpath.open("rb") as fh:
        resp = client.post(
            "/api/analyze/audio",
            files={"file": (filename, fh, mime)},
            data={"ai_mode": "local_only"},
        )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["status"] == "ok"
    assert data["source_type"] == "audio"
    assert data["sample_rate"] == 16000
    assert data["duration"] > 0.3
    assert data["vocalization_class"] == expected_class
    assert 0.5 <= data["confidence"] <= 1.0

    for base in ("label", "mood", "intent", "reply", "voice", "message"):
        assert data[f"{base}_zh"].strip()
        assert data[f"{base}_en"].strip()

    ac = data["acoustics"]
    assert len(ac["mfcc_summary"]) == 13
    assert ac["mean_rms_dbfs"] > -52.0
    assert len(data["cues"]) >= 3
    assert len(data["segments"]) >= 1
    assert 0 < len(data["waveform"]) <= 480
    _assert_spectrogram_valid(data["spectrogram"])

    if expected_class == "purr":
        assert ac["purr_mod_ratio"] >= 0.24
    elif expected_class == "trill_chirp":
        assert ac["f0_slope_hz_per_s"] > 0.0
        assert len(data["f0_contour"]) > 0
    elif expected_class == "chatter":
        assert ac["burst_count"] >= 4
    elif expected_class == "hiss_spit":
        assert ac["spectral_centroid_hz"] >= 1800.0
    elif expected_class == "meow_solicitation":
        assert 220.0 <= ac["f0_median_hz"] <= 1150.0
        assert len(data["f0_contour"]) > 0


def test_analyze_video_audio_extraction_and_silent_video(client: TestClient, fixtures_dir: Path) -> None:
    with (fixtures_dir / "cat_with_meow.mp4").open("rb") as fh:
        resp = client.post(
            "/api/analyze/audio",
            files={"file": ("cat_with_meow.mp4", fh, "video/mp4")},
            data={"ai_mode": "local_only"},
        )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["status"] == "ok"
    assert data["source_type"] == "video_extracted"
    assert data["vocalization_class"] == "meow_solicitation"
    _assert_spectrogram_valid(data["spectrogram"])

    with (fixtures_dir / "dog_silent.mp4").open("rb") as fh:
        s_resp = client.post(
            "/api/analyze/audio",
            files={"file": ("dog_silent.mp4", fh, "video/mp4")},
            data={"ai_mode": "local_only"},
        )
    assert s_resp.status_code == 200, s_resp.text
    s_data = s_resp.json()
    assert s_data["status"] == "no_audio_track"
    assert s_data["source_type"] == "video_extracted"
    assert s_data["vocalization_class"] == "no_audio_track"


def test_analyze_silence_and_pure_sine_unclear(
    client: TestClient, fixtures_dir: Path, tmp_d_dir: Path
) -> None:
    with (fixtures_dir / "silence.wav").open("rb") as fh:
        sil_resp = client.post(
            "/api/analyze/audio",
            files={"file": ("silence.wav", fh, "audio/wav")},
        )
    assert sil_resp.status_code == 200
    sil_data = sil_resp.json()
    assert sil_data["status"] == "silent"
    assert sil_data["vocalization_class"] == "silence_ambient"
    assert sil_data["message_zh"] and sil_data["message_en"]

    pure_path = fixtures_dir / "pure_1850hz.wav"
    if not pure_path.exists():
        pure_path = tmp_d_dir / "pure_1850hz.wav"
        sr = 16000
        t = np.linspace(0.0, 1.0, sr, endpoint=False, dtype=np.float32)
        tone = (0.35 * np.sin(2.0 * np.pi * 1850.0 * t) * 32767.0).astype(np.int16)
        with wave.open(str(pure_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(tone.tobytes())

    with pure_path.open("rb") as fh:
        tone_resp = client.post(
            "/api/analyze/audio",
            files={"file": ("pure_1850hz.wav", fh, "audio/wav")},
        )
    assert tone_resp.status_code == 200
    tone_data = tone_resp.json()
    assert tone_data["status"] == "ok"
    assert tone_data["vocalization_class"] == "unclear_vocalization"
    assert tone_data["confidence"] <= 0.5


@pytest.mark.parametrize(
    ("filename", "mime", "expected_status"),
    [
        ("corrupt.mp3", "audio/mpeg", {400}),
        ("empty.wav", "audio/wav", {400}),
        ("not_media.txt", "text/plain", {415}),
    ],
)
def test_negative_audio_inputs_return_structured_errors(
    client: TestClient, fixtures_dir: Path, filename: str, mime: str, expected_status: set[int]
) -> None:
    with (fixtures_dir / filename).open("rb") as fh:
        resp = client.post(
            "/api/analyze/audio",
            files={"file": (filename, fh, mime)},
        )
    assert resp.status_code in expected_status
    assert resp.status_code != 500
    detail = resp.json()["detail"]
    assert detail["error_code"]
    assert detail["message_zh"] and detail["message_en"]
    assert isinstance(detail["supported_formats"], list)
