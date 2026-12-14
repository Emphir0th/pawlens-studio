from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import httpx
import numpy as np
from PIL import Image
from scipy.signal import butter, lfilter

REPO_ROOT = Path(__file__).resolve().parent.parent
SAMPLES_DIR = REPO_ROOT / "app" / "static" / "samples"
FIXTURES_DIR = REPO_ROOT / "tests" / "fixtures"
FFMPEG_BIN = os.getenv("PAWLENS_FFMPEG_BIN") or shutil.which("ffmpeg") or "ffmpeg"
SAMPLE_RATE = 16000

REAL_PHOTO_SOURCES: dict[str, list[str]] = {
    "cat_curious.jpg": [
        "https://thumb.wikimedia.org/wikipedia/commons/thumb/5/5e/Domestic_Cat_Face_Shot.jpg/960px-Domestic_Cat_Face_Shot.jpg",
        "https://thumb.wikimedia.org/wikipedia/commons/thumb/8/8e/Face_of_a_female_domestic_cat.jpg/960px-Face_of_a_female_domestic_cat.jpg",
    ],
    "cat_relaxed.jpg": [
        "https://thumb.wikimedia.org/wikipedia/commons/thumb/f/f0/Cat_face_portrait_resting.jpg/960px-Cat_face_portrait_resting.jpg",
        "https://thumb.wikimedia.org/wikipedia/commons/thumb/4/4a/Cat_Iran.jpg/960px-Cat_Iran.jpg",
    ],
    "dog_attentive.jpg": [
        "https://thumb.wikimedia.org/wikipedia/commons/thumb/7/7a/Beagle_Face.JPG/960px-Beagle_Face.JPG",
        "https://thumb.wikimedia.org/wikipedia/commons/thumb/b/b8/Australian_Shepherd_Portrait.jpg/960px-Australian_Shepherd_Portrait.jpg",
    ],
    "dog_playful.jpg": [
        "https://thumb.wikimedia.org/wikipedia/commons/thumb/e/ed/2008-08-21_White_German_Shepherd_portrait_1.jpg/960px-2008-08-21_White_German_Shepherd_portrait_1.jpg",
        "https://thumb.wikimedia.org/wikipedia/commons/thumb/a/a9/DSC_8677_Happy_pup_soaking_up_the_sun_with_a_big_smile_and_wagging_tail.jpg/960px-DSC_8677_Happy_pup_soaking_up_the_sun_with_a_big_smile_and_wagging_tail.jpg",
    ],
}


def _detect_proxy() -> str | None:
    for key in ("HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy"):
        val = os.getenv(key, "").strip()
        if val:
            return val
    return None


def download_real_photos() -> None:
    proxy_url = _detect_proxy()
    headers = {"User-Agent": "PawLensStudio/1.0 (local verification tool; mailto:dev@example.org)"}
    client_kwargs: dict = {"timeout": 25.0, "follow_redirects": True, "headers": headers}
    if proxy_url:
        client_kwargs["proxy"] = proxy_url

    with httpx.Client(**client_kwargs) as client:
        for filename, urls in REAL_PHOTO_SOURCES.items():
            target_sample = SAMPLES_DIR / filename
            target_fixture = FIXTURES_DIR / filename

            if target_sample.exists() and target_sample.stat().st_size > 15_000:
                try:
                    with Image.open(target_sample) as im:
                        im.verify()
                    shutil.copy2(target_sample, target_fixture)
                    print(f"[photo] cached valid {filename}")
                    continue
                except Exception:
                    pass

            downloaded = False
            last_err: Exception | None = None
            for url in urls:
                try:
                    resp = client.get(url)
                    if resp.status_code != 200 or len(resp.content) < 12_000:
                        raise RuntimeError(f"HTTP {resp.status_code}, size={len(resp.content)}")
                    target_sample.write_bytes(resp.content)
                    with Image.open(target_sample) as im:
                        im.load()
                        if min(im.size) < 128:
                            raise RuntimeError(f"Image too small: {im.size}")
                    shutil.copy2(target_sample, target_fixture)
                    print(f"[photo] downloaded {filename} ({target_sample.stat().st_size} bytes)")
                    downloaded = True
                    break
                except Exception as exc:
                    last_err = exc
                    continue

            if not downloaded:
                raise RuntimeError(f"Failed to download real photo fixture '{filename}': {last_err}")


def _write_wav_16k(path: Path, samples: np.ndarray) -> None:
    clipped = np.clip(samples, -0.98, 0.98)
    pcm = (clipped * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm.tobytes())


def _bandpass_formant(sig: np.ndarray, low_hz: float, high_hz: float, order: int = 3) -> np.ndarray:
    nyq = 0.5 * SAMPLE_RATE
    b, a = butter(order, [low_hz / nyq, min(0.95, high_hz / nyq)], btype="band")
    return lfilter(b, a, sig).astype(np.float32)


def _synth_harmonic_contour(f0_t: np.ndarray, n_harmonics: int = 6) -> np.ndarray:
    phase = np.cumsum(2.0 * np.pi * f0_t / SAMPLE_RATE)
    out = np.zeros_like(f0_t, dtype=np.float32)
    for k in range(1, n_harmonics + 1):
        out += (1.0 / (k ** 0.85)) * np.sin(k * phase)
    return out


def _ffmpeg_encode(src_wav: Path, dst_path: Path, extra_args: list[str]) -> None:
    if not Path(FFMPEG_BIN).exists():
        raise RuntimeError(f"FFmpeg missing at {FFMPEG_BIN}")
    cmd = [FFMPEG_BIN, "-y", "-hide_banner", "-loglevel", "error", "-i", str(src_wav), *extra_args, str(dst_path)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=45, check=False)
    if proc.returncode != 0 or not dst_path.exists() or dst_path.stat().st_size == 0:
        raise RuntimeError(f"FFmpeg failed encoding {dst_path.name}: {proc.stderr}")


def build_audio_fixtures(tmp_dir: Path) -> None:
    rng = np.random.default_rng(42)

    # 1. meow_solicitation.wav (F0 420 -> 650 -> 390 Hz, formant-shaped)
    dur = 1.15
    t = np.linspace(0.0, dur, int(SAMPLE_RATE * dur), endpoint=False, dtype=np.float32)
    f0 = np.interp(t, [0.0, 0.25, 0.55, 0.90, 1.15], [410.0, 620.0, 650.0, 440.0, 380.0])
    f0 += 14.0 * np.sin(2.0 * np.pi * 6.5 * t)
    src = _synth_harmonic_contour(f0, n_harmonics=7)
    meow = 0.55 * _bandpass_formant(src, 550, 1150) + 0.45 * _bandpass_formant(src, 1350, 2300) + 0.20 * src
    env = np.minimum(1.0, t / 0.12) * np.minimum(1.0, (dur - t) / 0.18)
    meow = meow * env
    meow = 0.48 * meow / (np.max(np.abs(meow)) + 1e-6)
    meow_wav = SAMPLES_DIR / "meow_solicitation.wav"
    _write_wav_16k(meow_wav, meow)
    shutil.copy2(meow_wav, FIXTURES_DIR / "meow_solicitation.wav")

    # 2. purr.mp3 (26-28 Hz amplitude modulation of low-pitched ~110 Hz chest pulse)
    dur_p = 2.4
    tp = np.linspace(0.0, dur_p, int(SAMPLE_RATE * dur_p), endpoint=False, dtype=np.float32)
    f0_p = 112.0 + 6.0 * np.sin(2.0 * np.pi * 0.7 * tp)
    carrier = _synth_harmonic_contour(f0_p, n_harmonics=4)
    carrier_lp = _bandpass_formant(carrier, 65.0, 520.0)
    mod_27hz = 0.55 + 0.45 * np.sin(2.0 * np.pi * 27.0 * tp)
    breath = 0.12 * _bandpass_formant(rng.normal(0, 1, len(tp)).astype(np.float32), 90.0, 450.0)
    purr_sig = (carrier_lp + breath) * mod_27hz
    env_p = np.minimum(1.0, tp / 0.15) * np.minimum(1.0, (dur_p - tp) / 0.15)
    purr_sig = 0.45 * (purr_sig * env_p) / (np.max(np.abs(purr_sig)) + 1e-6)
    purr_tmp = tmp_dir / "purr_raw.wav"
    _write_wav_16k(purr_tmp, purr_sig)
    purr_mp3 = SAMPLES_DIR / "purr.mp3"
    _ffmpeg_encode(purr_tmp, purr_mp3, ["-c:a", "libmp3lame", "-b:a", "128k"])
    shutil.copy2(purr_mp3, FIXTURES_DIR / "purr.mp3")

    # 3. trill.ogg (0.65s rising pitch 280 -> 640 Hz with soft trill flutter)
    dur_t = 0.68
    tt = np.linspace(0.0, dur_t, int(SAMPLE_RATE * dur_t), endpoint=False, dtype=np.float32)
    f0_t = 290.0 + (650.0 - 290.0) * (tt / dur_t) ** 1.15
    trill_src = _synth_harmonic_contour(f0_t, n_harmonics=6)
    trill_mod = 0.78 + 0.22 * np.sin(2.0 * np.pi * 24.0 * tt)
    trill_sig = _bandpass_formant(trill_src, 300.0, 2400.0) * trill_mod
    env_t = np.minimum(1.0, tt / 0.06) * np.minimum(1.0, (dur_t - tt) / 0.08)
    trill_sig = 0.45 * (trill_sig * env_t) / (np.max(np.abs(trill_sig)) + 1e-6)
    trill_tmp = tmp_dir / "trill_raw.wav"
    _write_wav_16k(trill_tmp, trill_sig)
    trill_ogg = SAMPLES_DIR / "trill.ogg"
    _ffmpeg_encode(trill_tmp, trill_ogg, ["-c:a", "libvorbis", "-q:a", "4"])
    shutil.copy2(trill_ogg, FIXTURES_DIR / "trill.ogg")

    # 4. chatter.wav (7 rapid staccato prey bursts in 1.6s)
    dur_c = 1.6
    n_c = int(SAMPLE_RATE * dur_c)
    chatter = np.zeros(n_c, dtype=np.float32)
    burst_starts = [0.10, 0.30, 0.50, 0.72, 0.94, 1.14, 1.36]
    burst_len = int(0.065 * SAMPLE_RATE)
    tb = np.linspace(0.0, 0.065, burst_len, endpoint=False, dtype=np.float32)
    b_env = np.hanning(burst_len).astype(np.float32)
    for idx, st_s in enumerate(burst_starts):
        s_i = int(st_s * SAMPLE_RATE)
        f0_b = np.full(burst_len, 460.0 + (idx % 3) * 45.0, dtype=np.float32)
        pulse = _synth_harmonic_contour(f0_b, n_harmonics=5) + 0.25 * rng.normal(0, 1, burst_len).astype(np.float32)
        pulse = _bandpass_formant(pulse, 700.0, 3200.0) * b_env
        chatter[s_i : s_i + burst_len] += 0.45 * pulse / (np.max(np.abs(pulse)) + 1e-6)
    chatter_wav = SAMPLES_DIR / "chatter.wav"
    _write_wav_16k(chatter_wav, chatter)
    shutil.copy2(chatter_wav, FIXTURES_DIR / "chatter.wav")

    # 5. hiss.wav (broadband high-frequency unvoiced air burst 2200-7200 Hz)
    dur_h = 1.1
    th = np.linspace(0.0, dur_h, int(SAMPLE_RATE * dur_h), endpoint=False, dtype=np.float32)
    noise = rng.normal(0, 1, len(th)).astype(np.float32)
    hiss_hp = _bandpass_formant(noise, 2100.0, 7400.0, order=4)
    env_h = np.minimum(1.0, th / 0.05) * np.minimum(1.0, (dur_h - th) / 0.14)
    hiss_sig = 0.42 * (hiss_hp * env_h) / (np.max(np.abs(hiss_hp)) + 1e-6)
    hiss_wav = SAMPLES_DIR / "hiss.wav"
    _write_wav_16k(hiss_wav, hiss_sig)
    shutil.copy2(hiss_wav, FIXTURES_DIR / "hiss.wav")

    # 6. silence.wav (below -66 dBFS ambient noise floor)
    dur_s = 1.2
    sil = rng.normal(0, 0.0003, int(SAMPLE_RATE * dur_s)).astype(np.float32)
    sil_wav = SAMPLES_DIR / "silence.wav"
    _write_wav_16k(sil_wav, sil)
    shutil.copy2(sil_wav, FIXTURES_DIR / "silence.wav")
    print("[audio] built meow_solicitation.wav, purr.mp3, trill.ogg, chatter.wav, hiss.wav, silence.wav")


def build_video_fixtures() -> None:
    if not Path(FFMPEG_BIN).exists():
        raise RuntimeError(f"FFmpeg missing at {FFMPEG_BIN}")

    cat_img = SAMPLES_DIR / "cat_curious.jpg"
    meow_wav = SAMPLES_DIR / "meow_solicitation.wav"
    cat_mp4 = SAMPLES_DIR / "cat_with_meow.mp4"

    # Real photo animated with gentle Ken Burns zoom + pan so inter-frame motion_energy is realistic
    cmd_cat = [
        FFMPEG_BIN,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(cat_img),
        "-i",
        str(meow_wav),
        "-filter_complex",
        "[0:v]scale=800:-2,zoompan=z='1+0.04*on/48':x='iw/2-(iw/zoom/2)+8*sin(on/8)':y='ih/2-(ih/zoom/2)':d=48:s=640x480:fps=20,format=yuv420p[v]",
        "-map",
        "[v]",
        "-map",
        "1:a",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-t",
        "2.4",
        str(cat_mp4),
    ]
    p1 = subprocess.run(cmd_cat, capture_output=True, text=True, timeout=45, check=False)
    if p1.returncode != 0 or not cat_mp4.exists():
        raise RuntimeError(f"Failed creating cat_with_meow.mp4: {p1.stderr}")
    shutil.copy2(cat_mp4, FIXTURES_DIR / "cat_with_meow.mp4")

    dog_img = SAMPLES_DIR / "dog_attentive.jpg"
    dog_mp4 = SAMPLES_DIR / "dog_silent.mp4"
    cmd_dog = [
        FFMPEG_BIN,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(dog_img),
        "-vf",
        "scale=800:-2,zoompan=z='1+0.03*on/40':x='iw/2-(iw/zoom/2)-6*sin(on/7)':y='ih/2-(ih/zoom/2)':d=40:s=640x480:fps=20,format=yuv420p",
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-t",
        "2.0",
        str(dog_mp4),
    ]
    p2 = subprocess.run(cmd_dog, capture_output=True, text=True, timeout=45, check=False)
    if p2.returncode != 0 or not dog_mp4.exists():
        raise RuntimeError(f"Failed creating dog_silent.mp4: {p2.stderr}")
    shutil.copy2(dog_mp4, FIXTURES_DIR / "dog_silent.mp4")
    print("[video] built cat_with_meow.mp4 and dog_silent.mp4")


def build_negative_fixtures() -> None:
    (FIXTURES_DIR / "corrupt.mp3").write_bytes(b"NOT_A_VALID_MP3_STREAM_0xDEADBEEF" * 16)
    (FIXTURES_DIR / "empty.wav").write_bytes(b"")
    (FIXTURES_DIR / "not_media.txt").write_text("Plain text file for unsupported format test.\n", encoding="utf-8")

    tiny = Image.new("RGB", (16, 16), color=(180, 120, 90))
    tiny.save(FIXTURES_DIR / "tiny_16x16.png")

    blank = Image.new("RGB", (320, 240), color=(140, 140, 140))
    blank.save(FIXTURES_DIR / "blank_gray.png")
    print("[negative] built corrupt.mp3, empty.wav, not_media.txt, tiny_16x16.png, blank_gray.png")


def build_avif_fixture() -> None:
    if not Path(FFMPEG_BIN).exists():
        raise RuntimeError(f"FFmpeg missing at {FFMPEG_BIN}")
    cat_img = SAMPLES_DIR / "cat_curious.jpg"
    avif_out = FIXTURES_DIR / "test_cat.avif"
    for encoder_args in (
        ["-c:v", "libaom-av1", "-still-picture", "1", "-crf", "28"],
        ["-c:v", "libsvtav1", "-still-picture", "1"],
    ):
        cmd = [
            FFMPEG_BIN,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(cat_img),
            "-frames:v",
            "1",
            *encoder_args,
            str(avif_out),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=45, check=False)
        if proc.returncode == 0 and avif_out.exists() and avif_out.stat().st_size > 0:
            print(f"[avif] built test_cat.avif ({avif_out.stat().st_size} bytes)")
            return
    raise RuntimeError(f"Failed building test_cat.avif with ffmpeg: {proc.stderr}")


def main() -> int:
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
    tmp_root = Path(os.getenv("PAWLENS_TMP_DIR") or tempfile.gettempdir()) / "pawlens_fixture_build"
    tmp_root.mkdir(parents=True, exist_ok=True)
    try:
        download_real_photos()
        build_avif_fixture()
        build_audio_fixtures(tmp_root)
        build_video_fixtures()
        build_negative_fixtures()
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)
    print("All real sample and test fixtures built successfully.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
