from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from app.config import (
    AUDIO_EXTENSIONS,
    IMAGE_EXTENSIONS,
    SUPPORTED_AUDIO_FORMATS,
    SUPPORTED_MEDIA_FORMATS,
    VIDEO_EXTENSIONS,
    Settings,
)

Image.MAX_IMAGE_PIXELS = 40_000_000


class MediaValidationError(Exception):
    def __init__(
        self,
        status_code: int,
        error_code: str,
        message_zh: str,
        message_en: str,
        supported_formats: list[str] | None = None,
    ) -> None:
        super().__init__(message_en)
        self.status_code = status_code
        self.error_code = error_code
        self.message_zh = message_zh
        self.message_en = message_en
        self.supported_formats = supported_formats or []

    def to_detail(self) -> dict[str, Any]:
        return {
            "error_code": self.error_code,
            "message_zh": self.message_zh,
            "message_en": self.message_en,
            "supported_formats": self.supported_formats,
        }


@dataclass
class SampledFrame:
    idx: int
    t: float
    rgb: np.ndarray


@dataclass
class DecodedVideo:
    orig_width: int
    orig_height: int
    duration: float
    fps_sampled: float
    frames: list[SampledFrame]
    has_audio: bool
    audio_wav_path: Path | None


@dataclass
class DecodedAudio:
    source_type: str  # "audio" | "video_extracted"
    duration: float
    has_audio: bool
    wav_path: Path | None


def cleanup_old_temp_dirs(tmp_dir: Path, max_age_seconds: int = 3600) -> int:
    tmp_dir.mkdir(parents=True, exist_ok=True)
    now = time.time()
    removed = 0
    for child in tmp_dir.iterdir():
        if not child.is_dir():
            continue
        if not child.name.startswith("req_"):
            continue
        try:
            age = now - child.stat().st_mtime
            if age > max_age_seconds:
                shutil.rmtree(child, ignore_errors=True)
                removed += 1
        except OSError:
            continue
    return removed


def create_request_workdir(tmp_dir: Path) -> Path:
    tmp_dir.mkdir(parents=True, exist_ok=True)
    workdir = tmp_dir / f"req_{uuid.uuid4().hex}"
    workdir.mkdir(parents=True, exist_ok=True)
    return workdir


def get_extension(filename: str | None) -> str:
    if not filename:
        return ""
    return Path(filename).suffix.lower().lstrip(".")


async def stream_upload_to_file(
    upload_file: Any,
    dest_path: Path,
    cfg: Settings,
    supported_formats: list[str],
) -> int:
    total = 0
    try:
        with dest_path.open("wb") as f:
            while True:
                chunk = await upload_file.read(cfg.upload_chunk_bytes)
                if not chunk:
                    break
                total += len(chunk)
                if total > cfg.max_upload_bytes:
                    raise MediaValidationError(
                        status_code=422,
                        error_code="FILE_TOO_LARGE",
                        message_zh=f"上传文件超过 {cfg.max_upload_bytes // (1024 * 1024)} MB 大小上限。",
                        message_en=f"Uploaded file exceeds the {cfg.max_upload_bytes // (1024 * 1024)} MB limit.",
                        supported_formats=supported_formats,
                    )
                f.write(chunk)
    except MediaValidationError:
        raise
    except Exception as exc:
        raise MediaValidationError(
            status_code=400,
            error_code="UPLOAD_READ_FAILED",
            message_zh=f"读取上传文件流失败：{exc}",
            message_en=f"Failed to read uploaded file stream: {exc}",
            supported_formats=supported_formats,
        ) from exc

    if total <= 0:
        raise MediaValidationError(
            status_code=400,
            error_code="EMPTY_FILE",
            message_zh="上传的文件为空（0 字节），请选择有效的宠物照片、视频或猫叫音频。",
            message_en="Uploaded file is empty (0 bytes). Please choose a valid media file.",
            supported_formats=supported_formats,
        )
    return total


def validate_media_extension(filename: str | None) -> tuple[str, str]:
    ext = get_extension(filename)
    if ext in IMAGE_EXTENSIONS:
        return ext, "image"
    if ext in VIDEO_EXTENSIONS:
        return ext, "video"
    raise MediaValidationError(
        status_code=415,
        error_code="UNSUPPORTED_MEDIA_FORMAT",
        message_zh=f"不支持的媒体文件格式（.{ext or '未知'}）。请上传图片或视频文件。",
        message_en=f"Unsupported media format (.{ext or 'unknown'}). Please upload a supported image or video.",
        supported_formats=SUPPORTED_MEDIA_FORMATS,
    )


def validate_audio_extension(filename: str | None) -> tuple[str, str]:
    ext = get_extension(filename)
    if ext in AUDIO_EXTENSIONS:
        return ext, "audio"
    if ext in VIDEO_EXTENSIONS:
        return ext, "video"
    raise MediaValidationError(
        status_code=415,
        error_code="UNSUPPORTED_AUDIO_FORMAT",
        message_zh=f"不支持的音频/视频格式（.{ext or '未知'}）。请上传猫叫音频或含音轨视频。",
        message_en=f"Unsupported audio/video format (.{ext or 'unknown'}). Please upload supported audio or video.",
        supported_formats=SUPPORTED_AUDIO_FORMATS,
    )


def _run_subprocess(cmd: list[str], timeout_s: float) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=timeout_s,
        check=False,
    )


def _downscale_rgb_pil(img: Image.Image, max_dim: int) -> np.ndarray:
    w, h = img.size
    if max(w, h) > max_dim:
        scale = max_dim / float(max(w, h))
        new_w = max(1, int(round(w * scale)))
        new_h = max(1, int(round(h * scale)))
        img = img.resize((new_w, new_h), Image.Resampling.LANCZOS)
    return np.asarray(img, dtype=np.uint8)


def load_image_frame(path: Path, workdir: Path, cfg: Settings) -> tuple[int, int, np.ndarray]:
    ext = path.suffix.lower().lstrip(".")
    pil_img: Image.Image | None = None
    try:
        with Image.open(path) as opened:
            if opened.size[0] * opened.size[1] > cfg.max_image_pixels:
                raise MediaValidationError(
                    status_code=422,
                    error_code="IMAGE_TOO_MANY_PIXELS",
                    message_zh="图片像素总数超过 4000 万安全上限，请压缩后再上传。",
                    message_en="Image exceeds the 40M pixel safety limit.",
                    supported_formats=SUPPORTED_MEDIA_FORMATS,
                )
            opened.load()
            pil_img = ImageOps.exif_transpose(opened).convert("RGB")
    except MediaValidationError:
        raise
    except Image.DecompressionBombError as exc:
        raise MediaValidationError(
            status_code=422,
            error_code="IMAGE_TOO_MANY_PIXELS",
            message_zh="图片像素总数超过 4000 万安全上限，请压缩后再上传。",
            message_en="Image exceeds the 40M pixel safety limit.",
            supported_formats=SUPPORTED_MEDIA_FORMATS,
        ) from exc
    except (UnidentifiedImageError, OSError, ValueError):
        pil_img = None

    if pil_img is None and ext in {"avif", "heic", "heif"}:
        fallback_png = workdir / "decoded_image.png"
        try:
            proc = _run_subprocess(
                [cfg.ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error", "-i", str(path), "-frames:v", "1", str(fallback_png)],
                timeout_s=cfg.ffmpeg_timeout_s,
            )
            if proc.returncode == 0 and fallback_png.exists() and fallback_png.stat().st_size > 0:
                with Image.open(fallback_png) as opened:
                    if opened.size[0] * opened.size[1] > cfg.max_image_pixels:
                        raise MediaValidationError(
                            status_code=422,
                            error_code="IMAGE_TOO_MANY_PIXELS",
                            message_zh="图片像素总数超过 4000 万安全上限，请压缩后再上传。",
                            message_en="Image exceeds the 40M pixel safety limit.",
                            supported_formats=SUPPORTED_MEDIA_FORMATS,
                        )
                    opened.load()
                    pil_img = ImageOps.exif_transpose(opened).convert("RGB")
        except MediaValidationError:
            raise
        except (subprocess.TimeoutExpired, OSError, UnidentifiedImageError, ValueError):
            pil_img = None

    if pil_img is None:
        raise MediaValidationError(
            status_code=400,
            error_code="CORRUPT_IMAGE",
            message_zh="无法解码该图片文件，文件头可能已损坏或内容与扩展名不匹配。",
            message_en="Could not decode image file; header may be corrupt or content does not match extension.",
            supported_formats=SUPPORTED_MEDIA_FORMATS,
        )

    orig_w, orig_h = pil_img.size
    if min(orig_w, orig_h) < cfg.min_image_dim:
        raise MediaValidationError(
            status_code=422,
            error_code="IMAGE_TOO_SMALL",
            message_zh=f"图片尺寸过小（{orig_w}×{orig_h}），最短边需不少于 {cfg.min_image_dim} 像素。",
            message_en=f"Image is too small ({orig_w}x{orig_h}); minimum side must be at least {cfg.min_image_dim} px.",
            supported_formats=SUPPORTED_MEDIA_FORMATS,
        )

    rgb = _downscale_rgb_pil(pil_img, cfg.working_max_dim)
    return orig_w, orig_h, rgb


def probe_media(path: Path, cfg: Settings, supported_formats: list[str]) -> dict[str, Any]:
    if not Path(cfg.ffprobe_bin).exists():
        raise MediaValidationError(
            status_code=500,
            error_code="FFPROBE_MISSING",
            message_zh=f"未找到 ffprobe 可执行文件：{cfg.ffprobe_bin}",
            message_en=f"ffprobe executable not found at {cfg.ffprobe_bin}",
            supported_formats=supported_formats,
        )
    try:
        proc = _run_subprocess(
            [
                cfg.ffprobe_bin,
                "-v",
                "error",
                "-print_format",
                "json",
                "-show_format",
                "-show_streams",
                str(path),
            ],
            timeout_s=cfg.ffprobe_timeout_s,
        )
    except subprocess.TimeoutExpired as exc:
        raise MediaValidationError(
            status_code=400,
            error_code="FFPROBE_TIMEOUT",
            message_zh="媒体文件探测超时，文件可能已损坏。",
            message_en="Media probing timed out; file may be malformed.",
            supported_formats=supported_formats,
        ) from exc

    if proc.returncode != 0:
        raise MediaValidationError(
            status_code=400,
            error_code="CORRUPT_MEDIA",
            message_zh="媒体容器或编码流已损坏，ffprobe 无法读取有效流信息。",
            message_en="Media file appears corrupt or unreadable by ffprobe.",
            supported_formats=supported_formats,
        )

    try:
        payload = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise MediaValidationError(
            status_code=400,
            error_code="CORRUPT_MEDIA",
            message_zh="无法解析媒体元数据。",
            message_en="Failed to parse media metadata.",
            supported_formats=supported_formats,
        ) from exc

    streams = payload.get("streams") or []
    if not streams:
        raise MediaValidationError(
            status_code=400,
            error_code="NO_MEDIA_STREAMS",
            message_zh="文件中未检测到任何有效视频或音频流。",
            message_en="No valid video or audio streams found in file.",
            supported_formats=supported_formats,
        )
    return payload


def _parse_duration(probe: dict[str, Any], stream: dict[str, Any] | None) -> float:
    candidates = [
        (probe.get("format") or {}).get("duration"),
        (stream or {}).get("duration"),
    ]
    for raw in candidates:
        if raw is None:
            continue
        try:
            val = float(raw)
            if val > 0:
                return val
        except (TypeError, ValueError):
            continue
    return 0.0


def extract_video_frames_and_audio(path: Path, workdir: Path, cfg: Settings) -> DecodedVideo:
    probe = probe_media(path, cfg, SUPPORTED_MEDIA_FORMATS)
    streams = probe.get("streams") or []
    video_streams = [s for s in streams if s.get("codec_type") == "video"]
    audio_streams = [s for s in streams if s.get("codec_type") == "audio"]

    if not video_streams:
        raise MediaValidationError(
            status_code=400,
            error_code="CORRUPT_VIDEO",
            message_zh="视频文件中未发现有效视频画面流。",
            message_en="No valid video stream found inside uploaded video.",
            supported_formats=SUPPORTED_MEDIA_FORMATS,
        )

    vstream = video_streams[0]
    orig_w = int(vstream.get("width") or 0)
    orig_h = int(vstream.get("height") or 0)
    if min(orig_w, orig_h) < cfg.min_image_dim:
        raise MediaValidationError(
            status_code=422,
            error_code="VIDEO_TOO_SMALL",
            message_zh=f"视频分辨率过小（{orig_w}×{orig_h}），最短边需不少于 {cfg.min_image_dim} 像素。",
            message_en=f"Video dimensions ({orig_w}x{orig_h}) are below the {cfg.min_image_dim} px minimum.",
            supported_formats=SUPPORTED_MEDIA_FORMATS,
        )

    duration = _parse_duration(probe, vstream)
    if duration <= 0:
        duration = 1.0
    if duration > cfg.max_video_duration_s:
        raise MediaValidationError(
            status_code=422,
            error_code="VIDEO_TOO_LONG",
            message_zh=f"视频时长为 {duration:.1f}s，超过 {cfg.max_video_duration_s:.0f}s 上限，请剪辑后上传。",
            message_en=f"Video duration ({duration:.1f}s) exceeds the {cfg.max_video_duration_s:.0f}s limit.",
            supported_formats=SUPPORTED_MEDIA_FORMATS,
        )

    sample_fps = min(cfg.video_sample_fps, float(cfg.video_max_frames) / max(duration, 0.5))
    sample_fps = max(0.5, sample_fps)
    frames_dir = workdir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    frame_pattern = str(frames_dir / "frame_%04d.png")

    vf = (
        f"fps={sample_fps:.4f},"
        f"scale='min({cfg.working_max_dim},iw)':'min({cfg.working_max_dim},ih)':force_original_aspect_ratio=decrease"
    )
    try:
        proc = _run_subprocess(
            [
                cfg.ffmpeg_bin,
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(path),
                "-vf",
                vf,
                "-frames:v",
                str(cfg.video_max_frames),
                frame_pattern,
            ],
            timeout_s=cfg.ffmpeg_timeout_s,
        )
    except subprocess.TimeoutExpired as exc:
        raise MediaValidationError(
            status_code=400,
            error_code="VIDEO_DECODE_TIMEOUT",
            message_zh="视频抽帧超时，请尝试上传更短或常规编码的 MP4 视频。",
            message_en="Video frame extraction timed out.",
            supported_formats=SUPPORTED_MEDIA_FORMATS,
        ) from exc

    frame_paths = sorted(frames_dir.glob("frame_*.png"))
    if proc.returncode != 0 or not frame_paths:
        # Single-frame fallback for ultra-short clips (< 0.2s)
        fallback_frame = frames_dir / "frame_0001.png"
        proc2 = _run_subprocess(
            [
                cfg.ffmpeg_bin,
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(path),
                "-frames:v",
                "1",
                str(fallback_frame),
            ],
            timeout_s=cfg.ffmpeg_timeout_s,
        )
        frame_paths = sorted(frames_dir.glob("frame_*.png"))
        if proc2.returncode != 0 or not frame_paths:
            raise MediaValidationError(
                status_code=400,
                error_code="CORRUPT_VIDEO",
                message_zh="无法从该视频中解码画面帧。",
                message_en="Could not decode frames from uploaded video.",
                supported_formats=SUPPORTED_MEDIA_FORMATS,
            )

    sampled_frames: list[SampledFrame] = []
    n_frames = len(frame_paths)
    for idx, fp in enumerate(frame_paths):
        with Image.open(fp) as opened:
            rgb = np.asarray(opened.convert("RGB"), dtype=np.uint8)
        t = min(duration, idx / sample_fps) if n_frames > 1 else 0.0
        sampled_frames.append(SampledFrame(idx=idx, t=round(t, 3), rgb=rgb))

    has_audio = len(audio_streams) > 0
    wav_path: Path | None = None
    if has_audio:
        candidate_wav = workdir / "extracted_audio.wav"
        try:
            aproc = _run_subprocess(
                [
                    cfg.ffmpeg_bin,
                    "-y",
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-i",
                    str(path),
                    "-vn",
                    "-ac",
                    "1",
                    "-ar",
                    "16000",
                    "-sample_fmt",
                    "s16",
                    str(candidate_wav),
                ],
                timeout_s=cfg.ffmpeg_timeout_s,
            )
            if aproc.returncode == 0 and candidate_wav.exists() and candidate_wav.stat().st_size > 44:
                wav_path = candidate_wav
            else:
                has_audio = False
        except subprocess.TimeoutExpired:
            has_audio = False

    return DecodedVideo(
        orig_width=orig_w,
        orig_height=orig_h,
        duration=round(duration, 3),
        fps_sampled=round(sample_fps, 3),
        frames=sampled_frames,
        has_audio=has_audio,
        audio_wav_path=wav_path,
    )


def extract_audio_to_wav(path: Path, source_kind: str, workdir: Path, cfg: Settings) -> DecodedAudio:
    probe = probe_media(path, cfg, SUPPORTED_AUDIO_FORMATS)
    streams = probe.get("streams") or []
    audio_streams = [s for s in streams if s.get("codec_type") == "audio"]
    video_streams = [s for s in streams if s.get("codec_type") == "video"]

    if not audio_streams:
        if source_kind == "video" and video_streams:
            duration = _parse_duration(probe, video_streams[0])
            return DecodedAudio(
                source_type="video_extracted",
                duration=round(duration, 3),
                has_audio=False,
                wav_path=None,
            )
        raise MediaValidationError(
            status_code=400,
            error_code="CORRUPT_AUDIO",
            message_zh="音频文件中未检测到有效音轨流。",
            message_en="No valid audio stream found in uploaded file.",
            supported_formats=SUPPORTED_AUDIO_FORMATS,
        )

    astream = audio_streams[0]
    duration = _parse_duration(probe, astream)
    if duration > cfg.max_audio_duration_s:
        raise MediaValidationError(
            status_code=422,
            error_code="AUDIO_TOO_LONG",
            message_zh=f"音频时长为 {duration:.1f}s，超过 {cfg.max_audio_duration_s:.0f}s 上限。",
            message_en=f"Audio duration ({duration:.1f}s) exceeds the {cfg.max_audio_duration_s:.0f}s limit.",
            supported_formats=SUPPORTED_AUDIO_FORMATS,
        )

    out_wav = workdir / "audio_16k_mono.wav"
    try:
        proc = _run_subprocess(
            [
                cfg.ffmpeg_bin,
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(path),
                "-vn",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-sample_fmt",
                "s16",
                str(out_wav),
            ],
            timeout_s=cfg.ffmpeg_timeout_s,
        )
    except subprocess.TimeoutExpired as exc:
        raise MediaValidationError(
            status_code=400,
            error_code="AUDIO_DECODE_TIMEOUT",
            message_zh="音频转码超时，请检查文件是否损坏。",
            message_en="Audio decoding timed out.",
            supported_formats=SUPPORTED_AUDIO_FORMATS,
        ) from exc

    if proc.returncode != 0 or not out_wav.exists() or out_wav.stat().st_size <= 44:
        raise MediaValidationError(
            status_code=400,
            error_code="CORRUPT_AUDIO",
            message_zh="音频解码失败，文件可能已损坏或内容为空。",
            message_en="Audio decoding failed; file may be corrupt or empty.",
            supported_formats=SUPPORTED_AUDIO_FORMATS,
        )

    actual_dur = max(duration, (out_wav.stat().st_size - 44) / (16000 * 2))
    return DecodedAudio(
        source_type="video_extracted" if source_kind == "video" else "audio",
        duration=round(actual_dur, 3),
        has_audio=True,
        wav_path=out_wav,
    )
