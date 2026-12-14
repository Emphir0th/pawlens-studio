import { moodColor } from './art.js';
import { pickLang } from './i18n.js';

function getMediaNaturalSize(mediaEl) {
  if (!mediaEl) return { w: 0, h: 0 };
  if (mediaEl.tagName === 'VIDEO') {
    return { w: mediaEl.videoWidth || 0, h: mediaEl.videoHeight || 0 };
  }
  return { w: mediaEl.naturalWidth || 0, h: mediaEl.naturalHeight || 0 };
}

export function computeContainRect(containerW, containerH, mediaW, mediaH) {
  if (!containerW || !containerH || !mediaW || !mediaH) {
    return { x: 0, y: 0, w: containerW || 0, h: containerH || 0 };
  }
  const scale = Math.min(containerW / mediaW, containerH / mediaH);
  const w = mediaW * scale;
  const h = mediaH * scale;
  return {
    x: (containerW - w) / 2,
    y: (containerH - h) / 2,
    w,
    h
  };
}

function drawRoundedRect(ctx, x, y, w, h, r) {
  const radius = Math.min(r, w / 2, h / 2);
  ctx.beginPath();
  ctx.moveTo(x + radius, y);
  ctx.lineTo(x + w - radius, y);
  ctx.quadraticCurveTo(x + w, y, x + w, y + radius);
  ctx.lineTo(x + w, y + h - radius);
  ctx.quadraticCurveTo(x + w, y + h, x + w - radius, y + h);
  ctx.lineTo(x + radius, y + h);
  ctx.quadraticCurveTo(x, y + h, x, y + h - radius);
  ctx.lineTo(x, y + radius);
  ctx.quadraticCurveTo(x, y, x + radius, y);
  ctx.closePath();
}

function drawCornerBrackets(ctx, rect, color, lineWidth = 2.5) {
  const { x, y, w, h } = rect;
  const len = Math.max(12, Math.min(w, h) * 0.18);
  ctx.save();
  ctx.strokeStyle = color;
  ctx.lineWidth = lineWidth;
  ctx.lineCap = 'round';
  ctx.shadowColor = 'rgba(0,0,0,0.45)';
  ctx.shadowBlur = 6;

  ctx.beginPath();
  // Top-left
  ctx.moveTo(x, y + len); ctx.lineTo(x, y); ctx.lineTo(x + len, y);
  // Top-right
  ctx.moveTo(x + w - len, y); ctx.lineTo(x + w, y); ctx.lineTo(x + w, y + len);
  // Bottom-right
  ctx.moveTo(x + w, y + h - len); ctx.lineTo(x + w, y + h); ctx.lineTo(x + w - len, y + h);
  // Bottom-left
  ctx.moveTo(x + len, y + h); ctx.lineTo(x, y + h); ctx.lineTo(x, y + h - len);
  ctx.stroke();
  ctx.restore();
}

function resolveAnchorPx(frame, anchorKey, box) {
  const pts = frame?.points || {};
  const mapNorm = (pt) => {
    if (!Array.isArray(pt) || pt.length < 2) return null;
    return {
      x: box.x + pt[0] * box.w,
      y: box.y + pt[1] * box.h,
      conf: pt[2] ?? 1
    };
  };

  if (anchorKey === 'ear' || anchorKey === 'ears') {
    return mapNorm(pts.earL) || mapNorm(pts.earR) || mapNorm(pts.baseL);
  }
  if (anchorKey === 'eye' || anchorKey === 'eyes') {
    return mapNorm(pts.eyeL) || mapNorm(pts.eyeR);
  }
  if (anchorKey === 'tilt' || anchorKey === 'head') {
    const eR = mapNorm(pts.eyeR);
    const eL = mapNorm(pts.eyeL);
    if (eR && eL) return { x: (eR.x + eL.x) / 2, y: (eR.y + eL.y) / 2, conf: 1 };
    return mapNorm(pts.nose);
  }
  if (anchorKey && pts[anchorKey]) {
    return mapNorm(pts[anchorKey]);
  }
  const b = frame?.bbox;
  if (Array.isArray(b) && b.length === 4) {
    return { x: box.x + (b[0] + b[2] * 0.5) * box.w, y: box.y + (b[1] + b[3] * 0.22) * box.h, conf: 1 };
  }
  return { x: box.x + box.w * 0.5, y: box.y + box.h * 0.25, conf: 1 };
}

export function drawFrameOverlay(ctx, box, frame, options = {}) {
  const {
    showLabels = true,
    lang = 'bi',
    scale = 1,
    highlightSpeech = false
  } = options;

  if (!frame || box.w <= 0 || box.h <= 0) return;

  const accent = moodColor(frame.mood);
  const pts = frame.points || {};

  // 1. Bounding box corner brackets
  if (Array.isArray(frame.bbox) && frame.bbox.length === 4) {
    const [bx, by, bw, bh] = frame.bbox;
    if (bw > 0 && bh > 0) {
      drawCornerBrackets(
        ctx,
        {
          x: box.x + bx * box.w,
          y: box.y + by * box.h,
          w: bw * box.w,
          h: bh * box.h
        },
        accent,
        2.5 * scale
      );
    }
  }

  if (!showLabels) return;

  const toPx = (pt) => {
    if (!Array.isArray(pt) || pt.length < 2) return null;
    return {
      x: box.x + pt[0] * box.w,
      y: box.y + pt[1] * box.h,
      conf: pt[2] ?? 1
    };
  };

  // 2. Ear & Eye geometric vectors
  const eyeR = toPx(pts.eyeR);
  const eyeL = toPx(pts.eyeL);
  const nose = toPx(pts.nose);
  const mouth = toPx(pts.mouth);
  const earR = toPx(pts.earR);
  const midR = toPx(pts.midR);
  const baseR = toPx(pts.baseR);
  const earL = toPx(pts.earL);
  const midL = toPx(pts.midL);
  const baseL = toPx(pts.baseL);

  ctx.save();
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';

  // Eye axis
  if (eyeR && eyeL) {
    ctx.strokeStyle = 'rgba(56, 189, 248, 0.8)';
    ctx.lineWidth = 1.8 * scale;
    ctx.setLineDash([4 * scale, 4 * scale]);
    ctx.beginPath();
    ctx.moveTo(eyeR.x, eyeR.y);
    ctx.lineTo(eyeL.x, eyeL.y);
    ctx.stroke();
    ctx.setLineDash([]);
  }

  // Ear vectors
  const drawPoly = (arr, color) => {
    const valid = arr.filter(Boolean);
    if (valid.length < 2) return;
    ctx.strokeStyle = color;
    ctx.lineWidth = 2 * scale;
    ctx.beginPath();
    ctx.moveTo(valid[0].x, valid[0].y);
    for (let i = 1; i < valid.length; i += 1) {
      ctx.lineTo(valid[i].x, valid[i].y);
    }
    ctx.stroke();
  };
  drawPoly([baseR, midR, earR], 'rgba(251, 191, 36, 0.85)');
  drawPoly([baseL, midL, earL], 'rgba(251, 191, 36, 0.85)');
  drawPoly([nose, mouth], 'rgba(244, 114, 182, 0.85)');

  // 3. Draw 10 facial landmarks
  const landmarkMeta = [
    ['eyeR', eyeR, '#38bdf8'],
    ['eyeL', eyeL, '#38bdf8'],
    ['nose', nose, '#fb7185'],
    ['mouth', mouth, '#f472b6'],
    ['earR', earR, '#fbbf24'],
    ['midR', midR, '#f59e0b'],
    ['baseR', baseR, '#f59e0b'],
    ['earL', earL, '#fbbf24'],
    ['midL', midL, '#f59e0b'],
    ['baseL', baseL, '#f59e0b']
  ];

  for (const [, p, color] of landmarkMeta) {
    if (!p) continue;
    ctx.fillStyle = color;
    ctx.strokeStyle = 'rgba(15, 23, 42, 0.9)';
    ctx.lineWidth = 1.5 * scale;
    ctx.beginPath();
    ctx.arc(p.x, p.y, 4 * scale, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
  }

  // 4. Anti-overlap curved callout pills
  const cues = Array.isArray(frame.cues) ? frame.cues.slice(0, 4) : [];
  const occupied = [];
  const fontSize = Math.round(12 * scale);
  ctx.font = `600 ${fontSize}px system-ui, -apple-system, "Segoe UI", sans-serif`;

  const overlaps = (r) =>
    occupied.some(
      (o) => r.x < o.x + o.w + 6 * scale && r.x + r.w + 6 * scale > o.x && r.y < o.y + o.h + 6 * scale && r.y + r.h + 6 * scale > o.y
    );

  cues.forEach((cue, idx) => {
    const anchor = resolveAnchorPx(frame, cue.anchor, box);
    if (!anchor) return;
    const text = pickLang(cue.label_zh, cue.label_en, lang);
    if (!text) return;

    const padX = 10 * scale;
    const pillH = 24 * scale;
    const textW = ctx.measureText(text).width;
    const pillW = Math.min(box.w * 0.48, textW + padX * 2);

    const onRight = anchor.x < box.x + box.w * 0.52;
    const offsetX = onRight ? 28 * scale : -pillW - 28 * scale;
    let px = Math.max(box.x + 8 * scale, Math.min(box.x + box.w - pillW - 8 * scale, anchor.x + offsetX));
    let py = Math.max(box.y + 8 * scale, Math.min(box.y + box.h - pillH - 8 * scale, anchor.y - pillH / 2 + (idx % 2 === 0 ? -14 : 14) * scale));

    let candidate = { x: px, y: py, w: pillW, h: pillH };
    let tries = 0;
    while (overlaps(candidate) && tries < 10) {
      const dir = tries % 2 === 0 ? 1 : -1;
      const step = Math.ceil((tries + 1) / 2) * (pillH + 8 * scale);
      candidate.y = Math.max(box.y + 8 * scale, Math.min(box.y + box.h - pillH - 8 * scale, py + dir * step));
      tries += 1;
    }
    occupied.push(candidate);

    // Curved leader line
    const targetX = candidate.x + (onRight ? 0 : candidate.w);
    const targetY = candidate.y + candidate.h / 2;
    const ctrlX = (anchor.x + targetX) / 2;
    const ctrlY = anchor.y;

    ctx.strokeStyle = accent;
    ctx.lineWidth = 1.6 * scale;
    ctx.beginPath();
    ctx.moveTo(anchor.x, anchor.y);
    ctx.quadraticCurveTo(ctrlX, ctrlY, targetX, targetY);
    ctx.stroke();

    // Pill background
    ctx.fillStyle = highlightSpeech ? 'rgba(15, 23, 42, 0.92)' : 'rgba(15, 23, 42, 0.82)';
    drawRoundedRect(ctx, candidate.x, candidate.y, candidate.w, candidate.h, 12 * scale);
    ctx.fill();
    ctx.strokeStyle = accent;
    ctx.lineWidth = 1.2 * scale;
    ctx.stroke();

    // Text
    ctx.fillStyle = '#f8fafc';
    ctx.textBaseline = 'middle';
    ctx.fillText(text, candidate.x + padX, candidate.y + candidate.h / 2, candidate.w - padX * 2);
  });

  ctx.restore();
}

export function renderMediaOverlay(canvas, mediaEl, frame, options = {}) {
  if (!canvas) return;
  const rect = canvas.getBoundingClientRect();
  const cssW = Math.max(1, Math.round(rect.width || canvas.clientWidth || 640));
  const cssH = Math.max(1, Math.round(rect.height || canvas.clientHeight || 420));
  const dpr = Math.min(2, window.devicePixelRatio || 1);

  if (canvas.width !== Math.round(cssW * dpr) || canvas.height !== Math.round(cssH * dpr)) {
    canvas.width = Math.round(cssW * dpr);
    canvas.height = Math.round(cssH * dpr);
  }

  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, cssW, cssH);

  const nat = getMediaNaturalSize(mediaEl);
  if (!nat.w || !nat.h || !frame) return;

  const box = computeContainRect(cssW, cssH, nat.w, nat.h);
  drawFrameOverlay(ctx, box, frame, { ...options, scale: 1 });
}

export function exportAnnotatedSnapshot(mediaEl, frame, { showLabels = true, lang = 'bi' } = {}) {
  const nat = getMediaNaturalSize(mediaEl);
  if (!nat.w || !nat.h) return null;

  const targetW = Math.min(1600, Math.max(800, nat.w));
  const scale = targetW / nat.w;
  const targetH = Math.round(nat.h * scale);
  const footerH = 74;

  const out = document.createElement('canvas');
  out.width = targetW;
  out.height = targetH + footerH;

  const ctx = out.getContext('2d');
  if (!ctx) return null;

  ctx.fillStyle = '#0b1020';
  ctx.fillRect(0, 0, out.width, out.height);

  try {
    ctx.drawImage(mediaEl, 0, 0, targetW, targetH);
  } catch {
    return null;
  }

  if (frame) {
    drawFrameOverlay(ctx, { x: 0, y: 0, w: targetW, h: targetH }, frame, {
      showLabels,
      lang,
      scale: Math.max(1, targetW / 720)
    });
  }

  // Footer caption bar
  ctx.fillStyle = '#0f172a';
  ctx.fillRect(0, targetH, targetW, footerH);

  const title = frame ? pickLang(frame.title_zh, frame.title_en, lang) : 'PawLens Studio';
  const voice = frame ? pickLang(frame.voice_zh, frame.voice_en, lang) : '';
  const conf = frame && typeof frame.confidence === 'number' ? `${Math.round(frame.confidence * 100)}%` : '';

  ctx.fillStyle = moodColor(frame?.mood);
  ctx.font = '700 20px system-ui, -apple-system, "Segoe UI", sans-serif';
  ctx.textBaseline = 'top';
  ctx.fillText(`PawLens Studio · ${title}${conf ? ` (${conf})` : ''}`, 20, targetH + 12);

  ctx.fillStyle = '#cbd5e1';
  ctx.font = '500 15px system-ui, -apple-system, "Segoe UI", sans-serif';
  ctx.fillText(voice || 'Multi-modal Pet Expression & Bioacoustic Interpretation', 20, targetH + 42, targetW - 40);

  try {
    return out.toDataURL('image/jpeg', 0.92);
  } catch {
    return null;
  }
}
