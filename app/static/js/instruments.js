import { cueIconSvg, moodColor } from './art.js';
import { pickLang } from './i18n.js';

export function renderTiltDial(svgEl, tiltDeg = 0) {
  if (!svgEl) return;
  const clamped = Math.max(-120, Math.min(120, Number(tiltDeg) || 0));
  const cx = 110;
  const cy = 96;
  const rOuter = 74;

  const ticks = [];
  for (let i = 0; i <= 50; i += 1) {
    const deg = -120 + (240 * i) / 50;
    const rad = ((deg - 90) * Math.PI) / 180;
    const major = i % 5 === 0;
    const r1 = major ? rOuter - 10 : rOuter - 5;
    const x1 = cx + Math.cos(rad) * r1;
    const y1 = cy + Math.sin(rad) * r1;
    const x2 = cx + Math.cos(rad) * rOuter;
    const y2 = cy + Math.sin(rad) * rOuter;
    ticks.push(
      `<line x1="${x1.toFixed(1)}" y1="${y1.toFixed(1)}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}" stroke="${
        major ? 'var(--text-muted)' : 'var(--border)'
      }" stroke-width="${major ? 1.8 : 1}"/>`
    );
  }

  const needleRad = ((clamped - 90) * Math.PI) / 180;
  const nx = cx + Math.cos(needleRad) * (rOuter - 14);
  const ny = cy + Math.sin(needleRad) * (rOuter - 14);
  const absTilt = Math.abs(clamped);
  const color = absTilt >= 12 ? '#fbbf24' : '#38bdf8';

  svgEl.innerHTML = `
    <g>
      <path d="M ${cx - 64} ${cy + 37} A 74 74 0 1 1 ${cx + 64} ${cy + 37}" fill="none" stroke="var(--border)" stroke-width="2"/>
      ${ticks.join('')}
      <line x1="${cx}" y1="${cy}" x2="${nx.toFixed(1)}" y2="${ny.toFixed(1)}" stroke="${color}" stroke-width="3" stroke-linecap="round"/>
      <circle cx="${cx}" cy="${cy}" r="5.5" fill="${color}"/>
      <text x="${cx}" y="${cy + 30}" text-anchor="middle" fill="var(--text)" font-size="16" font-weight="700">${clamped.toFixed(1)}°</text>
      <text x="34" y="128" fill="var(--text-muted)" font-size="10">-120°</text>
      <text x="${cx}" y="14" text-anchor="middle" fill="var(--text-muted)" font-size="10">0°</text>
      <text x="186" y="128" text-anchor="end" fill="var(--text-muted)" font-size="10">+120°</text>
    </g>
  `;
}

export function renderValenceArousal(svgEl, valence = 0, arousal = 0.5, mood = 'interest', lang = 'bi') {
  if (!svgEl) return;
  const v = Math.max(-1, Math.min(1, Number(valence) || 0));
  const a = Math.max(0, Math.min(1, Number(arousal) ?? 0.5));
  const w = 220;
  const h = 150;
  const pad = 22;
  const plotW = w - pad * 2;
  const plotH = h - pad * 2;

  const px = pad + ((v + 1) / 2) * plotW;
  const py = pad + (1 - a) * plotH;
  const color = moodColor(mood);

  const qTL = lang === 'en' ? 'Alert' : lang === 'zh' ? '警觉/紧张' : '警觉 Alert';
  const qTR = lang === 'en' ? 'Play/Excited' : lang === 'zh' ? '兴奋/互动' : '兴奋 Play';
  const qBL = lang === 'en' ? 'Withdrawn' : lang === 'zh' ? '退缩/低落' : '退缩 Low';
  const qBR = lang === 'en' ? 'Calm/Safe' : lang === 'zh' ? '放松/安心' : '放松 Calm';

  svgEl.innerHTML = `
    <rect x="${pad}" y="${pad}" width="${plotW}" height="${plotH}" rx="8" fill="rgba(148,163,184,0.06)" stroke="var(--border)"/>
    <line x1="${pad + plotW / 2}" y1="${pad}" x2="${pad + plotW / 2}" y2="${pad + plotH}" stroke="var(--border)" stroke-dasharray="3 3"/>
    <line x1="${pad}" y1="${pad + plotH / 2}" x2="${pad + plotW}" y2="${pad + plotH / 2}" stroke="var(--border)" stroke-dasharray="3 3"/>
    <text x="${pad + 6}" y="${pad + 13}" fill="var(--text-muted)" font-size="9.5">${qTL}</text>
    <text x="${pad + plotW - 6}" y="${pad + 13}" text-anchor="end" fill="var(--text-muted)" font-size="9.5">${qTR}</text>
    <text x="${pad + 6}" y="${pad + plotH - 6}" fill="var(--text-muted)" font-size="9.5">${qBL}</text>
    <text x="${pad + plotW - 6}" y="${pad + plotH - 6}" text-anchor="end" fill="var(--text-muted)" font-size="9.5">${qBR}</text>
    <circle cx="${px.toFixed(1)}" cy="${py.toFixed(1)}" r="9" fill="${color}" fill-opacity="0.25"/>
    <circle cx="${px.toFixed(1)}" cy="${py.toFixed(1)}" r="4.5" fill="${color}" stroke="#fff" stroke-width="1.5"/>
    <text x="${w / 2}" y="${h - 4}" text-anchor="middle" fill="var(--text-muted)" font-size="10">V ${v >= 0 ? '+' : ''}${v.toFixed(2)} · A ${(a * 100).toFixed(0)}%</text>
  `;
}

export function renderCueBars(container, cues = [], lang = 'bi') {
  if (!container) return;
  if (!Array.isArray(cues) || cues.length === 0) {
    container.innerHTML = `<div class="muted-note">${pickLang('暂无线索权重数据', 'No cue weights available', lang)}</div>`;
    return;
  }
  container.innerHTML = cues
    .map((cue) => {
      const pct = Math.max(6, Math.min(100, Math.round((Number(cue.weight) || 0.2) * 100)));
      const label = pickLang(cue.label_zh, cue.label_en, lang);
      const detail = pickLang(cue.detail_zh, cue.detail_en, lang);
      return `
        <div class="cue-bar-item" title="${detail.replace(/"/g, '&quot;')}">
          <div class="cue-bar-head">
            <span class="cue-bar-label"><span class="cue-ico">${cueIconSvg(cue.icon)}</span>${label}</span>
            <span class="cue-bar-pct">${pct}%</span>
          </div>
          <div class="cue-bar-track"><div class="cue-bar-fill" style="width:${pct}%"></div></div>
          ${detail ? `<div class="cue-bar-detail">${detail}</div>` : ''}
        </div>
      `;
    })
    .join('');
}

export function renderEyeEarCrops(mediaEl, frame, slots, onZoom) {
  const natW = mediaEl?.tagName === 'VIDEO' ? mediaEl.videoWidth : mediaEl?.naturalWidth;
  const natH = mediaEl?.tagName === 'VIDEO' ? mediaEl.videoHeight : mediaEl?.naturalHeight;

  const pts = frame?.points || {};
  const span = Math.max(0.06, Number(frame?.info?.span) || 0.14);

  const defs = [
    { key: 'earR', pt: pts.earR || pts.midR || pts.baseR, radius: span * 0.85, label: 'R Ear' },
    { key: 'eyeR', pt: pts.eyeR, radius: span * 0.55, label: 'R Eye' },
    { key: 'eyeL', pt: pts.eyeL, radius: span * 0.55, label: 'L Eye' },
    { key: 'earL', pt: pts.earL || pts.midL || pts.baseL, radius: span * 0.85, label: 'L Ear' }
  ];

  defs.forEach((def, i) => {
    const canvas = slots[i];
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.fillStyle = 'rgba(15, 23, 42, 0.7)';
    ctx.fillRect(0, 0, canvas.width, canvas.height);

    if (!natW || !natH || !Array.isArray(def.pt) || def.pt.length < 2) {
      ctx.fillStyle = '#94a3b8';
      ctx.font = '11px system-ui, sans-serif';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText('N/A', canvas.width / 2, canvas.height / 2);
      canvas.onclick = null;
      return;
    }

    const cx = def.pt[0] * natW;
    const cy = def.pt[1] * natH;
    const half = Math.max(20, def.radius * Math.max(natW, natH));
    const sx = Math.max(0, Math.min(natW - 8, cx - half));
    const sy = Math.max(0, Math.min(natH - 8, cy - half));
    const sw = Math.min(natW - sx, half * 2);
    const sh = Math.min(natH - sy, half * 2);

    try {
      ctx.drawImage(mediaEl, sx, sy, sw, sh, 0, 0, canvas.width, canvas.height);
    } catch {
      return;
    }

    canvas.onclick = () => {
      if (typeof onZoom === 'function') {
        onZoom(def.label, { sx, sy, sw, sh });
      }
    };
  });
}

export function renderTimelineWaveform(canvas, waveform = [], currentTime = 0, duration = 1) {
  if (!canvas) return;
  const rect = canvas.getBoundingClientRect();
  const w = Math.max(240, Math.round(rect.width || canvas.clientWidth || 480));
  const h = Math.max(40, Math.round(rect.height || canvas.clientHeight || 48));
  if (canvas.width !== w || canvas.height !== h) {
    canvas.width = w;
    canvas.height = h;
  }

  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  ctx.clearRect(0, 0, w, h);

  if (!Array.isArray(waveform) || waveform.length === 0) {
    ctx.fillStyle = 'rgba(148,163,184,0.22)';
    ctx.fillRect(0, h / 2 - 1, w, 2);
    return;
  }

  const progress = duration > 0 ? Math.max(0, Math.min(1, currentTime / duration)) : 0;
  const maxVal = Math.max(0.05, ...waveform.map((v) => Math.abs(Number(v) || 0)));
  const bars = Math.min(w / 3, waveform.length);
  const step = waveform.length / bars;
  const barW = Math.max(1.5, w / bars - 1);

  for (let i = 0; i < bars; i += 1) {
    const idx = Math.min(waveform.length - 1, Math.floor(i * step));
    const norm = Math.abs(Number(waveform[idx]) || 0) / maxVal;
    const bh = Math.max(3, norm * (h - 8));
    const x = (i / bars) * w;
    const y = (h - bh) / 2;
    const played = i / bars <= progress;
    ctx.fillStyle = played ? '#38bdf8' : 'rgba(148, 163, 184, 0.35)';
    ctx.fillRect(x, y, barW, bh);
  }

  // Playhead line
  const px = progress * w;
  ctx.fillStyle = '#fbbf24';
  ctx.fillRect(px - 1, 0, 2, h);
}
