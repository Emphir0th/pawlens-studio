from __future__ import annotations

import wave
from pathlib import Path
from typing import Literal

import numpy as np
from scipy.fft import dct

from app.knowledge_base import VOCALIZATION_PROFILES
from app.schemas import (
    AcousticsTelemetry,
    AudioAnalysisResponse,
    AudioCue,
    AudioSegment,
    PitchPoint,
    SpectrogramData,
)

SAMPLE_RATE = 16000
N_FFT = 1024
HOP_LENGTH = 256
SILENCE_RMS_DBFS = -52.0


def _read_wav_mono_16k(wav_path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate()
        n_channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        raw = wf.readframes(wf.getnframes())

    if not raw or sampwidth != 2:
        return np.zeros(0, dtype=np.float32), sr or SAMPLE_RATE

    data = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if n_channels > 1:
        data = data.reshape(-1, n_channels).mean(axis=1)
    return data, sr


def _build_mel_filterbank(sr: int, n_fft: int, n_mels: int = 26, fmin: float = 60.0, fmax: float = 7600.0) -> np.ndarray:
    def hz_to_mel(hz: float) -> float:
        return 2595.0 * np.log10(1.0 + hz / 700.0)

    def mel_to_hz(mel: float) -> float:
        return 700.0 * (10.0 ** (mel / 2595.0) - 1.0)

    mel_points = np.linspace(hz_to_mel(fmin), hz_to_mel(fmax), n_mels + 2)
    hz_points = mel_to_hz(mel_points)
    bins = np.floor((n_fft + 1) * hz_points / sr).astype(int)
    n_freqs = n_fft // 2 + 1
    fb = np.zeros((n_mels, n_freqs), dtype=np.float32)

    for m in range(1, n_mels + 1):
        left, center, right = bins[m - 1], bins[m], bins[m + 1]
        if center > left:
            for k in range(max(0, left), min(n_freqs, center)):
                fb[m - 1, k] = (k - left) / float(center - left)
        if right > center:
            for k in range(max(0, center), min(n_freqs, right)):
                fb[m - 1, k] = (right - k) / float(right - center)
    return fb


_MEL_FB = _build_mel_filterbank(SAMPLE_RATE, N_FFT)


def _estimate_f0_hnr(frame: np.ndarray, sr: int, fmin: float = 75.0, fmax: float = 1500.0) -> tuple[float, float]:
    centered = frame - np.mean(frame)
    energy = float(np.dot(centered, centered))
    if energy <= 1e-9:
        return 0.0, -10.0

    n = len(centered)
    acf_full = np.correlate(centered, centered, mode="full")
    acf = acf_full[n - 1 :] / energy

    lag_min = max(4, int(sr / fmax))
    lag_max = min(n - 2, int(sr / fmin))
    if lag_max <= lag_min + 2:
        return 0.0, -10.0

    search = acf[lag_min : lag_max + 1]
    global_peak = float(np.max(search))
    if global_peak < 0.25:
        hnr_db = float(np.clip(10.0 * np.log10(max(global_peak, 1e-4) / max(1.0 - global_peak, 1e-4)), -10.0, 35.0))
        return 0.0, hnr_db

    # First-major-peak selection reduces sub-harmonic octave-halving errors
    threshold = max(0.32, 0.86 * global_peak)
    chosen_idx = int(np.argmax(search))
    for i in range(1, len(search) - 1):
        if search[i] >= threshold and search[i] >= search[i - 1] and search[i] >= search[i + 1]:
            chosen_idx = i
            break

    peak_val = float(search[chosen_idx])
    lag = lag_min + chosen_idx
    # Parabolic interpolation around lag
    if 0 < chosen_idx < len(search) - 1:
        y0, y1, y2 = search[chosen_idx - 1], search[chosen_idx], search[chosen_idx + 1]
        denom = y0 - 2.0 * y1 + y2
        if abs(denom) > 1e-9:
            shift = 0.5 * (y0 - y2) / denom
            lag = lag + float(np.clip(shift, -0.5, 0.5))

    f0 = float(sr / max(lag, 1.0))
    hnr_db = float(np.clip(10.0 * np.log10(max(peak_val, 1e-4) / max(1.0 - peak_val, 1e-4)), -10.0, 35.0))
    return f0, hnr_db


def _compute_purr_modulation_ratio(samples: np.ndarray, sr: int) -> float:
    hop_env = 64  # 250 Hz envelope sample rate at 16 kHz
    if len(samples) < hop_env * 16:
        return 0.0
    n_env = len(samples) // hop_env
    trimmed = samples[: n_env * hop_env].reshape(n_env, hop_env)
    env = np.sqrt(np.mean(trimmed ** 2, axis=1) + 1e-12)
    env = env - np.mean(env)
    if np.sum(env ** 2) < 1e-10:
        return 0.0

    win = np.hanning(len(env))
    spec = np.abs(np.fft.rfft(env * win)) ** 2
    freqs = np.fft.rfftfreq(len(env), d=hop_env / float(sr))

    band_total = (freqs >= 4.0) & (freqs <= 120.0)
    band_purr = (freqs >= 20.0) & (freqs <= 55.0)
    total_e = float(np.sum(spec[band_total]))
    if total_e <= 1e-12:
        return 0.0
    purr_e = float(np.sum(spec[band_purr]))
    return float(np.clip(purr_e / total_e, 0.0, 1.0))


def _downsample_waveform(samples: np.ndarray, target_points: int = 400) -> list[float]:
    if len(samples) == 0:
        return []
    n_pts = min(target_points, max(24, len(samples) // 64))
    chunk = max(1, len(samples) // n_pts)
    usable = samples[: n_pts * chunk].reshape(n_pts, chunk)
    rms = np.sqrt(np.mean(usable ** 2, axis=1))
    peak = float(np.max(rms))
    if peak <= 1e-7:
        return [0.0] * n_pts
    return [round(float(v / peak), 4) for v in rms]


def _downsample_spectrogram(
    power_spec: np.ndarray,
    frame_times: np.ndarray,
    freqs: np.ndarray,
    max_t: int = 96,
    max_f: int = 48,
) -> SpectrogramData:
    n_t, n_f = power_spec.shape
    if n_t == 0 or n_f == 0:
        return SpectrogramData()

    db = 10.0 * np.log10(np.maximum(power_spec, 1e-10))
    db = np.clip(db, -90.0, 0.0)

    # Bin frequency axis from 513 -> max_f
    f_edges = np.linspace(0, n_f, max_f + 1, dtype=int)
    freq_binned = np.zeros((n_t, max_f), dtype=np.float32)
    freqs_out: list[float] = []
    for i in range(max_f):
        s, e = f_edges[i], max(f_edges[i] + 1, f_edges[i + 1])
        freq_binned[:, i] = np.mean(db[:, s:e], axis=1)
        freqs_out.append(round(float(np.mean(freqs[s:e])), 1))

    # Bin time axis -> <= max_t
    out_t = min(max_t, n_t)
    t_edges = np.linspace(0, n_t, out_t + 1, dtype=int)
    mat_out: list[list[float]] = []
    times_out: list[float] = []
    for j in range(out_t):
        s, e = t_edges[j], max(t_edges[j] + 1, t_edges[j + 1])
        row = np.mean(freq_binned[s:e, :], axis=0)
        mat_out.append([round(float(v), 2) for v in row])
        times_out.append(round(float(np.mean(frame_times[s:e])), 3))

    return SpectrogramData(times=times_out, freqs_hz=freqs_out, db_matrix=mat_out)


def _make_empty_audio_response(
    status: Literal["silent", "no_audio_track"],
    vocalization_class: Literal["silence_ambient", "no_audio_track"],
    duration: float,
    source_type: Literal["audio", "video_extracted"],
    mean_rms_dbfs: float = -96.0,
    peak_dbfs: float = -96.0,
) -> AudioAnalysisResponse:
    prof = VOCALIZATION_PROFILES[vocalization_class]
    return AudioAnalysisResponse(
        status=status,
        duration=round(duration, 3),
        sample_rate=SAMPLE_RATE,
        source_type=source_type,
        vocalization_class=vocalization_class,
        label_zh=prof["label_zh"],
        label_en=prof["label_en"],
        confidence=0.95 if status == "no_audio_track" else 0.9,
        mood_zh=prof["mood_zh"],
        mood_en=prof["mood_en"],
        intent_zh=prof["intent_zh"],
        intent_en=prof["intent_en"],
        reply_zh=prof["reply_zh"],
        reply_en=prof["reply_en"],
        voice_zh=prof["voice_zh"],
        voice_en=prof["voice_en"],
        valence=prof["valence"],
        arousal=prof["arousal"],
        message_zh=prof["intent_zh"],
        message_en=prof["intent_en"],
        acoustics=AcousticsTelemetry(
            mean_rms_dbfs=round(mean_rms_dbfs, 2),
            peak_dbfs=round(peak_dbfs, 2),
        ),
        cues=[],
        segments=[],
        waveform=[],
        f0_contour=[],
        spectrogram=SpectrogramData(),
    )


def analyze_audio_wav(
    wav_path: Path | None,
    duration: float,
    source_type: Literal["audio", "video_extracted"],
    species_hint: str = "cat",
) -> AudioAnalysisResponse:
    if wav_path is None or not wav_path.exists():
        return _make_empty_audio_response("no_audio_track", "no_audio_track", duration, source_type)

    samples, sr = _read_wav_mono_16k(wav_path)
    if len(samples) < N_FFT:
        return _make_empty_audio_response("silent", "silence_ambient", duration, source_type)

    actual_duration = max(duration, len(samples) / float(sr))
    mean_rms = float(np.sqrt(np.mean(samples ** 2) + 1e-12))
    peak_amp = float(np.max(np.abs(samples)) + 1e-12)
    mean_rms_dbfs = float(20.0 * np.log10(mean_rms))
    peak_dbfs = float(20.0 * np.log10(peak_amp))

    if mean_rms_dbfs < SILENCE_RMS_DBFS and peak_dbfs < -42.0:
        return _make_empty_audio_response(
            "silent",
            "silence_ambient",
            actual_duration,
            source_type,
            mean_rms_dbfs=mean_rms_dbfs,
            peak_dbfs=peak_dbfs,
        )

    # Frame matrix via stride tricks / list comprehension
    n_frames = 1 + (len(samples) - N_FFT) // HOP_LENGTH
    if n_frames <= 0:
        return _make_empty_audio_response(
            "silent", "silence_ambient", actual_duration, source_type, mean_rms_dbfs, peak_dbfs
        )

    indices = np.arange(N_FFT)[None, :] + np.arange(n_frames)[:, None] * HOP_LENGTH
    frames = samples[indices]
    frame_times = (np.arange(n_frames) * HOP_LENGTH + N_FFT * 0.5) / float(sr)

    frame_rms = np.sqrt(np.mean(frames ** 2, axis=1) + 1e-12)
    frame_rms_dbfs = 20.0 * np.log10(frame_rms)

    noise_floor = float(np.percentile(frame_rms_dbfs, 20))
    vad_thresh = max(SILENCE_RMS_DBFS, min(-22.0, noise_floor + 8.0))
    active_mask = frame_rms_dbfs > vad_thresh
    if int(np.sum(active_mask)) < 2:
        return _make_empty_audio_response(
            "silent",
            "silence_ambient",
            actual_duration,
            source_type,
            mean_rms_dbfs=mean_rms_dbfs,
            peak_dbfs=peak_dbfs,
        )

    win = np.hanning(N_FFT).astype(np.float32)
    spec = np.fft.rfft(frames * win[None, :], axis=1)
    power_spec = (np.abs(spec) ** 2) / float(np.sum(win ** 2))
    freqs = np.fft.rfftfreq(N_FFT, d=1.0 / sr)

    active_power = power_spec[active_mask]
    active_frames = frames[active_mask]
    active_times = frame_times[active_mask]

    # ZCR on active frames
    signs = active_frames >= 0.0
    zcr_vals = np.mean(np.abs(np.diff(signs.astype(np.int8), axis=1)), axis=1)
    mean_zcr = float(np.mean(zcr_vals))

    # Spectral centroid & flatness (100 Hz - 7500 Hz)
    band = (freqs >= 100.0) & (freqs <= 7500.0)
    band_power = np.maximum(active_power[:, band], 1e-12)
    band_freqs = freqs[band]
    power_sums = np.sum(band_power, axis=1)
    centroids = np.sum(band_power * band_freqs[None, :], axis=1) / np.maximum(power_sums, 1e-12)
    mean_centroid = float(np.mean(centroids))

    geo_mean = np.exp(np.mean(np.log(band_power), axis=1))
    arith_mean = np.mean(band_power, axis=1)
    flatness_vals = geo_mean / np.maximum(arith_mean, 1e-12)
    mean_flatness = float(np.mean(flatness_vals))

    # High-band (1800-7200 Hz) energy share & flatness so high-passed turbulent hiss is not distorted by quiet low bins
    high_band = (freqs >= 1800.0) & (freqs <= 7200.0)
    high_power = np.maximum(active_power[:, high_band], 1e-12)
    high_energy_ratio = float(np.mean(np.sum(high_power, axis=1) / np.maximum(power_sums, 1e-12)))
    high_flatness = float(np.mean(np.exp(np.mean(np.log(high_power), axis=1)) / np.maximum(np.mean(high_power, axis=1), 1e-12)))
    eff_flatness = high_flatness if (high_energy_ratio >= 0.65 and mean_centroid >= 1900.0) else mean_flatness

    # Single-bin spectral concentration check (pure synthetic beeps/sines lack biological harmonics)
    mean_spec = np.mean(band_power, axis=0)
    peak_bin = int(np.argmax(mean_spec))
    lo_b = max(0, peak_bin - 2)
    hi_b = min(len(mean_spec), peak_bin + 3)
    single_tone_ratio = float(np.sum(mean_spec[lo_b:hi_b]) / max(float(np.sum(mean_spec)), 1e-12))

    # 13-band MFCC summary
    mel_energies = np.maximum(active_power @ _MEL_FB.T, 1e-9)
    log_mel = np.log(mel_energies)
    mfccs = dct(log_mel, type=2, axis=1, norm="ortho")[:, :13]
    mfcc_summary = [round(float(v), 3) for v in np.mean(mfccs, axis=0)]

    # F0 & HNR per active frame
    f0_vals: list[float] = []
    f0_times: list[float] = []
    hnr_vals: list[float] = []
    frame_f0_all = np.zeros(n_frames, dtype=np.float32)

    active_indices = np.where(active_mask)[0]
    for idx in active_indices:
        f0, hnr = _estimate_f0_hnr(frames[idx], sr)
        hnr_vals.append(hnr)
        if f0 > 0.0 and hnr >= 1.0:
            f0_vals.append(f0)
            f0_times.append(float(frame_times[idx]))
            frame_f0_all[idx] = f0

    mean_hnr = float(np.mean(hnr_vals)) if hnr_vals else -5.0
    if len(f0_vals) >= 2:
        f0_arr = np.array(f0_vals, dtype=np.float32)
        t_arr = np.array(f0_times, dtype=np.float32)
        f0_median = float(np.median(f0_arr))
        f0_min = float(np.percentile(f0_arr, 10))
        f0_max = float(np.percentile(f0_arr, 90))
        t_span = float(t_arr[-1] - t_arr[0])
        if t_span > 0.05:
            slope = float(np.polyfit(t_arr - t_arr[0], f0_arr, 1)[0])
        else:
            slope = 0.0
    elif len(f0_vals) == 1:
        f0_median = f0_min = f0_max = float(f0_vals[0])
        slope = 0.0
    else:
        f0_median = f0_min = f0_max = slope = 0.0

    # Purr modulation ratio (20-55 Hz envelope modulation)
    purr_mod_ratio = _compute_purr_modulation_ratio(samples, sr)

    # Burst segmentation (VAD)
    frame_dt = HOP_LENGTH / float(sr)
    gap_frames = max(1, int(round(0.065 / frame_dt)))
    min_burst_frames = max(2, int(round(0.035 / frame_dt)))
    smoothed_mask = active_mask.copy()
    # Bridge short gaps
    false_runs_start = None
    for i in range(n_frames):
        if not smoothed_mask[i]:
            if false_runs_start is None:
                false_runs_start = i
        else:
            if false_runs_start is not None and (i - false_runs_start) <= gap_frames and false_runs_start > 0:
                smoothed_mask[false_runs_start:i] = True
            false_runs_start = None

    raw_segments: list[tuple[int, int]] = []
    seg_start: int | None = None
    for i, val in enumerate(smoothed_mask):
        if val and seg_start is None:
            seg_start = i
        elif not val and seg_start is not None:
            if (i - seg_start) >= min_burst_frames:
                raw_segments.append((seg_start, i - 1))
            seg_start = None
    if seg_start is not None and (n_frames - seg_start) >= min_burst_frames:
        raw_segments.append((seg_start, n_frames - 1))

    burst_count = len(raw_segments)
    burst_durations = [(e - s + 1) * frame_dt for s, e in raw_segments]
    total_active_dur = float(sum(burst_durations)) if burst_durations else float(len(active_indices) * frame_dt)
    median_burst_dur = float(np.median(burst_durations)) if burst_durations else total_active_dur
    burst_rate_hz = burst_count / max(actual_duration, 0.25)

    # Bioacoustic scoring across the 7 active feline vocalization classes
    voiced_ratio = len(f0_vals) / max(1, len(active_indices))
    scores: dict[str, float] = {
        "purr": 0.0,
        "hiss_spit": 0.0,
        "chatter": 0.0,
        "growl": 0.0,
        "trill_chirp": 0.0,
        "yowl_howl": 0.0,
        "meow_solicitation": 0.0,
    }

    # 1. Purr: 20-55 Hz chest modulation + low spectral centroid + NOT high-pitched/broadband hiss
    if purr_mod_ratio >= 0.26 and mean_centroid < 1300.0 and eff_flatness < 0.35:
        scores["purr"] += 0.55 + 0.45 * min(1.0, (purr_mod_ratio - 0.26) / 0.35)
    if mean_centroid < 1050.0 and eff_flatness < 0.35:
        scores["purr"] += 0.22
    if 0.0 < f0_median < 220.0:
        scores["purr"] += 0.15
    if f0_median >= 220.0 and voiced_ratio >= 0.35:
        scores["purr"] -= 0.70
    if burst_rate_hz >= 3.2 or mean_centroid >= 1600.0:
        scores["purr"] -= 0.50

    # 2. Hiss / Spit: high flatness broadband unvoiced turbulence + high centroid + high ZCR
    if eff_flatness >= 0.28:
        scores["hiss_spit"] += 0.44 + 0.26 * min(1.0, (eff_flatness - 0.28) / 0.35)
    if mean_zcr >= 0.14:
        scores["hiss_spit"] += 0.24
    if mean_centroid >= 1900.0:
        scores["hiss_spit"] += 0.24
    if mean_hnr < 4.5 and voiced_ratio < 0.40:
        scores["hiss_spit"] += 0.18

    # 3. Chatter: staccato bursts (>= 4 bursts, high rate, short burst durations)
    if burst_count >= 4 and burst_rate_hz >= 2.0:
        scores["chatter"] += 0.48 + 0.25 * min(1.0, (burst_rate_hz - 2.0) / 4.0)
    if median_burst_dur <= 0.22 and burst_count >= 3:
        scores["chatter"] += 0.32
    if purr_mod_ratio < 0.24 and eff_flatness < 0.38:
        scores["chatter"] += 0.12

    # 4. Growl: low F0 (75..215 Hz), low centroid, sustained without high 25-50 Hz purr modulation
    if 75.0 <= f0_median <= 215.0 and voiced_ratio >= 0.3:
        scores["growl"] += 0.48
    if mean_centroid < 1100.0 and purr_mod_ratio < 0.24:
        scores["growl"] += 0.28
    if total_active_dur >= 0.35:
        scores["growl"] += 0.16

    # 5. Trill / Chirp: tonal rising pitch contour (positive F0 slope)
    if 210.0 <= f0_median <= 950.0 and mean_hnr >= 3.5:
        if slope >= 80.0:
            scores["trill_chirp"] += 0.54 + 0.26 * min(1.0, (slope - 80.0) / 220.0)
        elif slope >= 45.0 and total_active_dur <= 0.85:
            scores["trill_chirp"] += 0.36
        if (f0_max - f0_min) >= 65.0 and slope > 35.0:
            scores["trill_chirp"] += 0.22
        if burst_count <= 2:
            scores["trill_chirp"] += 0.10

    # 6. Yowl / Howl: prolonged tonal vocalization (>= 1.35s active, few bursts)
    if 230.0 <= f0_median <= 1050.0 and mean_hnr >= 3.5:
        if total_active_dur >= 1.35 and burst_count <= 2:
            scores["yowl_howl"] += 0.55 + 0.20 * min(1.0, (total_active_dur - 1.35) / 1.5)
        if median_burst_dur >= 1.15:
            scores["yowl_howl"] += 0.22

    # 7. Meow solicitation: tonal feline vocalization (240..1150 Hz)
    if 240.0 <= f0_median <= 1150.0 and voiced_ratio >= 0.35:
        scores["meow_solicitation"] += 0.46
    if mean_hnr >= 3.5:
        scores["meow_solicitation"] += 0.22
    if eff_flatness < 0.30 and 500.0 <= mean_centroid <= 3200.0:
        scores["meow_solicitation"] += 0.18
    if slope < 80.0:
        scores["meow_solicitation"] += 0.08

    best_cls, best_score = max(scores.items(), key=lambda kv: kv[1])

    # Plausibility gate: avoid hallucinating cat class on non-feline/ambiguous noise or pure synthetic tones
    status: Literal["ok", "non_feline_track"] = "ok"
    if species_hint == "dog":
        status = "non_feline_track"
        chosen_class: str = "unclear_vocalization"
        confidence = 0.45
    elif single_tone_ratio > 0.88 or best_score < 0.52:
        chosen_class = "unclear_vocalization"
        confidence = round(float(max(0.25, min(0.48, best_score * 0.55))), 3)
    else:
        chosen_class = best_cls
        confidence = round(float(np.clip(best_score, 0.55, 0.97)), 3)

    prof = VOCALIZATION_PROFILES[chosen_class]

    # Build top acoustic cues
    cues: list[AudioCue] = [
        AudioCue(
            name_zh="基频中位数 (F0)",
            name_en="Median Pitch (F0)",
            value_str=f"{f0_median:.1f} Hz" if f0_median > 0 else "Unvoiced / 无明显基频",
            explanation_zh="家猫喵叫多位于 300–900 Hz，低吼常低于 210 Hz，哈气呈无明显周期基频的宽频气声。",
            explanation_en="Cat meows typically sit around 300–900 Hz; growls stay < 210 Hz while hisses are unvoiced.",
        ),
        AudioCue(
            name_zh="20–55 Hz 呼噜调制比",
            name_en="20–55 Hz Purr Mod Ratio",
            value_str=f"{purr_mod_ratio * 100:.1f}%",
            explanation_zh="测量振幅包络在 20–55 Hz 猫呼噜典型节律带的能量占比。",
            explanation_en="Proportion of amplitude-envelope energy concentrated in the 20–55 Hz feline purr rhythm band.",
        ),
        AudioCue(
            name_zh="谐噪比 (HNR) & 谱平坦度",
            name_en="HNR & Spectral Flatness",
            value_str=f"{mean_hnr:.1f} dB / {eff_flatness:.2f}",
            explanation_zh="高谐噪比与低平坦度代表清晰谐波元音（喵/颤音），高平坦度对应摩擦气声（哈气）。",
            explanation_en="High HNR and low flatness indicate harmonic tonal calls; high flatness reflects turbulent noise (hiss).",
        ),
        AudioCue(
            name_zh="语音爆发节律 (VAD)",
            name_en="Vocal Burst Cadence",
            value_str=f"{burst_count} bursts ({burst_rate_hz:.2f}/s)",
            explanation_zh="统计有效发声段个数与触发频率，高爆发频率提示观鸟碎嘴咔哒音。",
            explanation_en="Active burst count and rate; rapid staccato bursts distinguish prey chatter from sustained calls.",
        ),
    ]

    # Build segment breakdown
    segments_out: list[AudioSegment] = []
    for s_idx, e_idx in raw_segments[:24]:
        seg_f0s = frame_f0_all[s_idx : e_idx + 1]
        valid_seg_f0 = seg_f0s[seg_f0s > 0]
        seg_f0 = float(np.median(valid_seg_f0)) if len(valid_seg_f0) > 0 else 0.0
        seg_rms = float(np.mean(frame_rms_dbfs[s_idx : e_idx + 1]))
        segments_out.append(
            AudioSegment(
                t_start=round(float(frame_times[s_idx]), 3),
                t_end=round(float(frame_times[e_idx]), 3),
                vocalization_class=chosen_class,
                label_zh=prof["label_zh"],
                label_en=prof["label_en"],
                f0_hz=round(seg_f0, 1),
                rms_dbfs=round(seg_rms, 2),
                confidence=confidence,
            )
        )

    # Downsampled F0 contour (<= 240 points)
    f0_contour: list[PitchPoint] = []
    if f0_times:
        step = max(1, len(f0_times) // 240)
        for t_v, hz_v in zip(f0_times[::step], f0_vals[::step]):
            f0_contour.append(PitchPoint(t=round(t_v, 3), hz=round(hz_v, 1)))

    waveform = _downsample_waveform(samples, target_points=400)
    spectrogram = _downsample_spectrogram(power_spec, frame_times, freqs, max_t=96, max_f=48)

    if status == "non_feline_track":
        msg_zh = "检测到该视频主体为犬只，音轨已提取真实声学频谱，但未强行套用猫叫分类。"
        msg_en = "Subject detected as dog; acoustic telemetry and spectrogram were extracted without forcing a feline meow label."
    else:
        msg_zh = prof["intent_zh"]
        msg_en = prof["intent_en"]

    return AudioAnalysisResponse(
        status=status,
        duration=round(actual_duration, 3),
        sample_rate=sr,
        source_type=source_type,
        vocalization_class=chosen_class,  # type: ignore[arg-type]
        label_zh=prof["label_zh"],
        label_en=prof["label_en"],
        confidence=confidence,
        mood_zh=prof["mood_zh"],
        mood_en=prof["mood_en"],
        intent_zh=prof["intent_zh"],
        intent_en=prof["intent_en"],
        reply_zh=prof["reply_zh"],
        reply_en=prof["reply_en"],
        voice_zh=prof["voice_zh"],
        voice_en=prof["voice_en"],
        valence=float(prof["valence"]),
        arousal=float(prof["arousal"]),
        message_zh=msg_zh,
        message_en=msg_en,
        acoustics=AcousticsTelemetry(
            f0_median_hz=round(f0_median, 2),
            f0_min_hz=round(f0_min, 2),
            f0_max_hz=round(f0_max, 2),
            f0_slope_hz_per_s=round(slope, 2),
            spectral_centroid_hz=round(mean_centroid, 2),
            spectral_flatness=round(eff_flatness, 4),
            hnr_db=round(mean_hnr, 2),
            zcr=round(mean_zcr, 4),
            purr_mod_ratio=round(purr_mod_ratio, 4),
            burst_count=burst_count,
            burst_rate_hz=round(burst_rate_hz, 3),
            mean_rms_dbfs=round(mean_rms_dbfs, 2),
            peak_dbfs=round(peak_dbfs, 2),
            mfcc_summary=mfcc_summary,
        ),
        cues=cues,
        segments=segments_out,
        waveform=waveform,
        f0_contour=f0_contour,
        spectrogram=spectrogram,
    )
