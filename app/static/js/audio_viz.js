import { vocalColor } from './art.js';
import { pickLang } from './i18n.js';

function magmaColor(norm) {
  const t = Math.max(0, Math.min(1, norm));
  const stops = [
    [11, 16, 32],
    [49, 17, 102],
    [138, 42, 128],
    [227, 89, 89],
    [253, 212, 114]
  ];
  const scaled = t * (stops.length - 1);
  const idx = Math.min(stops.length - 2, Math.floor(scaled));
  const frac = scaled - idx;
  const a = stops[idx];
  const b = stops[idx + 1];
  const r = Math.round(a[0] + (b[0] - a[0]) * frac);
  const g = Math.round(a[1] + (b[1] - a[1]) * frac);
  const bl = Math.round(a[2] + (b[2] - a[2]) * frac);
  return `rgb(${r},${g},${bl})`;
}

export function renderAudioVisualizer(canvas, audioResp, { currentTime = 0, lang = 'bi' } = {}) {
  if (!canvas) return;
  const rect = canvas.getBoundingClientRect();
  const cssW = Math.max(320, Math.round(rect.width || canvas.clientWidth || 720));
  const cssH = 290;
  const dpr = Math.min(2, window.devicePixelRatio || 1);

  if (canvas.width !== Math.round(cssW * dpr) || canvas.height !== Math.round(cssH * dpr)) {
    canvas.width = Math.round(cssW * dpr);
    canvas.height = Math.round(cssH * dpr);
  }

  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

  ctx.fillStyle = '#0b1020';
  ctx.fillRect(0, 0, cssW, cssH);

  const padLeft = 46;
  const padRight = 14;
  const waveTop = 10;
  const waveH = 54;
  const specTop = waveTop + waveH + 14;
  const specH = 184;
  const plotW = cssW - padLeft - padRight;

  const duration = Math.max(0.1, Number(audioResp?.duration) || 1);
  const waveform = Array.isArray(audioResp?.waveform) ? audioResp.waveform : [];
  const spec = audioResp?.spectrogram || {};
  const times = Array.isArray(spec.times) ? spec.times : [];
  const freqs = Array.isArray(spec.freqs_hz) ? spec.freqs_hz : [];
  const dbMat = Array.isArray(spec.db_matrix) ? spec.db_matrix : [];
  const f0 = Array.isArray(audioResp?.f0_contour) ? audioResp.f0_contour : [];
  const segments = Array.isArray(audioResp?.segments) ? audioResp.segments : [];

  if (waveform.length === 0 && dbMat.length === 0) {
    ctx.fillStyle = '#94a3b8';
    ctx.font = '500 13px system-ui, -apple-system, sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    const msg =
      audioResp?.status === 'silent'
        ? pickLang('未检测到有效猫叫声能量（环境静音）', 'Silent / ambient audio — no spectrogram energy', lang)
        : pickLang('暂无可显示的频谱数据', 'No spectrogram data available', lang);
    ctx.fillText(msg, cssW / 2, cssH / 2);
    return;
  }

  // 1. Segment highlight bands on waveform
  for (const seg of segments) {
    const x1 = padLeft + (Math.max(0, seg.t_start) / duration) * plotW;
    const x2 = padLeft + (Math.min(duration, seg.t_end) / duration) * plotW;
    ctx.fillStyle = vocalColor(seg.vocalization_class);
    ctx.globalAlpha = 0.18;
    ctx.fillRect(x1, waveTop, Math.max(2, x2 - x1), waveH);
    ctx.globalAlpha = 1;
  }

  // 2. Waveform envelope
  if (waveform.length > 0) {
    const maxW = Math.max(0.05, ...waveform.map((v) => Math.abs(Number(v) || 0)));
    const bars = Math.min(plotW / 2.5, waveform.length);
    const step = waveform.length / bars;
    const barW = Math.max(1.5, plotW / bars - 0.8);
    const progress = Math.max(0, Math.min(1, currentTime / duration));

    for (let i = 0; i < bars; i += 1) {
      const idx = Math.min(waveform.length - 1, Math.floor(i * step));
      const amp = Math.abs(Number(waveform[idx]) || 0) / maxW;
      const bh = Math.max(2, amp * (waveH - 6));
      const x = padLeft + (i / bars) * plotW;
      const y = waveTop + (waveH - bh) / 2;
      ctx.fillStyle = i / bars <= progress ? '#38bdf8' : 'rgba(148, 163, 184, 0.45)';
      ctx.fillRect(x, y, barW, bh);
    }
  }

  // 3. Spectrogram heatmap
  // Support dbMat shaped as [n_freqs][n_times] OR [n_times][n_freqs]
  let maxFreqHz = freqs.length ? Math.max(...freqs) : 4000;
  if (maxFreqHz <= 0) maxFreqHz = 4000;

  if (dbMat.length > 0 && Array.isArray(dbMat[0]) && dbMat[0].length > 0) {
    const rowsAsFreqs =
      times.length === dbMat.length && freqs.length === dbMat[0].length
        ? false
        : times.length !== dbMat.length &&
          freqs.length === dbMat.length &&
          times.length === dbMat[0].length;
    const nFreq = rowsAsFreqs ? dbMat.length : dbMat[0].length;
    const nTime = rowsAsFreqs ? dbMat[0].length : dbMat.length;

    let minDb = Infinity;
    let maxDb = -Infinity;
    for (let r = 0; r < dbMat.length; r += 1) {
      for (let c = 0; c < dbMat[r].length; c += 1) {
        const val = Number(dbMat[r][c]);
        if (Number.isFinite(val)) {
          if (val < minDb) minDb = val;
          if (val > maxDb) maxDb = val;
        }
      }
    }
    if (!Number.isFinite(minDb) || !Number.isFinite(maxDb) || maxDb <= minDb) {
      minDb = -80;
      maxDb = 0;
    }
    const spanDb = Math.max(12, maxDb - minDb);
    const cellW = plotW / Math.max(1, nTime);
    const cellH = specH / Math.max(1, nFreq);

    for (let ti = 0; ti < nTime; ti += 1) {
      const x = padLeft + ti * cellW;
      for (let fi = 0; fi < nFreq; fi += 1) {
        const db = rowsAsFreqs ? Number(dbMat[fi][ti]) : Number(dbMat[ti][fi]);
        const norm = Number.isFinite(db) ? (db - minDb) / spanDb : 0;
        const y = specTop + specH - (fi + 1) * cellH;
        ctx.fillStyle = magmaColor(norm);
        ctx.fillRect(x, y, Math.ceil(cellW), Math.ceil(cellH));
      }
    }
  } else {
    ctx.fillStyle = '#1e293b';
    ctx.fillRect(padLeft, specTop, plotW, specH);
  }

  // 4. Overlaid F0 pitch contour
  if (f0.length > 0) {
    const f0MaxAxis = Math.min(maxFreqHz, 2000);
    ctx.save();
    ctx.strokeStyle = '#38bdf8';
    ctx.lineWidth = 2.2;
    ctx.shadowColor = 'rgba(56, 189, 248, 0.75)';
    ctx.shadowBlur = 6;
    ctx.beginPath();
    let penDown = false;
    for (const pt of f0) {
      const hz = Number(pt.hz);
      const t = Number(pt.t);
      if (!Number.isFinite(hz) || hz <= 0 || !Number.isFinite(t)) {
        penDown = false;
        continue;
      }
      const x = padLeft + Math.max(0, Math.min(1, t / duration)) * plotW;
      const clampedHz = Math.max(0, Math.min(f0MaxAxis, hz));
      const y = specTop + specH - (clampedHz / maxFreqHz) * specH;
      if (!penDown) {
        ctx.moveTo(x, y);
        penDown = true;
      } else {
        ctx.lineTo(x, y);
      }
    }
    ctx.stroke();
    ctx.restore();
  }

  // 5. Axes & labels
  ctx.strokeStyle = 'rgba(148, 163, 184, 0.35)';
  ctx.lineWidth = 1;
  ctx.strokeRect(padLeft, specTop, plotW, specH);

  ctx.fillStyle = '#94a3b8';
  ctx.font = '10px ui-monospace, SFMono-Regular, Menlo, monospace';
  ctx.textAlign = 'right';
  ctx.textBaseline = 'middle';
  [0, 0.25, 0.5, 0.75, 1].forEach((frac) => {
    const hz = Math.round(frac * maxFreqHz);
    const y = specTop + specH - frac * specH;
    ctx.fillText(hz >= 1000 ? `${(hz / 1000).toFixed(1)}k` : `${hz}`, padLeft - 6, y);
  });

  ctx.textAlign = 'center';
  ctx.textBaseline = 'top';
  const ticks = 5;
  for (let i = 0; i <= ticks; i += 1) {
    const t = (i / ticks) * duration;
    const x = padLeft + (i / ticks) * plotW;
    ctx.fillText(`${t.toFixed(1)}s`, x, specTop + specH + 6);
  }

  // Legend pill top-right
  ctx.textAlign = 'right';
  ctx.fillStyle = '#38bdf8';
  ctx.fillText('— F0 Pitch (Hz)', padLeft + plotW - 4, specTop + 6);

  // 6. Playhead cursor across both waveform & spectrogram
  const playX = padLeft + Math.max(0, Math.min(1, currentTime / duration)) * plotW;
  ctx.strokeStyle = '#fde047';
  ctx.lineWidth = 1.8;
  ctx.beginPath();
  ctx.moveTo(playX, waveTop);
  ctx.lineTo(playX, specTop + specH);
  ctx.stroke();
}

export function bindAudioVizSeek(canvas, getDuration, onSeek) {
  if (!canvas) return () => {};
  const handleClick = (e) => {
    const duration = Number(getDuration());
    if (!duration || duration <= 0) return;
    const rect = canvas.getBoundingClientRect();
    const padLeft = 46;
    const padRight = 14;
    const plotW = Math.max(1, rect.width - padLeft - padRight);
    const relX = Math.max(0, Math.min(plotW, e.clientX - rect.left - padLeft));
    const targetTime = (relX / plotW) * duration;
    if (typeof onSeek === 'function') onSeek(targetTime);
  };
  canvas.addEventListener('click', handleClick);
  return () => canvas.removeEventListener('click', handleClick);
}
