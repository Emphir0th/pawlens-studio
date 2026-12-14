import { audioSampleSvg, cueIconSvg, moodColor, portrait, vocalColor } from './art.js';
import { bindAudioVizSeek, renderAudioVisualizer } from './audio_viz.js';
import {
  applyDomTranslations,
  getStoredLang,
  pickLang,
  pickVoiceLang,
  setStoredLang,
  t
} from './i18n.js';
import {
  renderCueBars,
  renderEyeEarCrops,
  renderTiltDial,
  renderTimelineWaveform,
  renderValenceArousal
} from './instruments.js';
import { exportAnnotatedSnapshot, renderMediaOverlay } from './overlay.js';
import {
  clearAllShots,
  deleteShot,
  getAllShots,
  getStoredLook,
  getStoredTheme,
  saveShot,
  setStoredLook,
  setStoredTheme
} from './storage.js';
import { isVoiceSpeaking, speakVoiceover, stopVoiceover } from './voiceover.js';

const AUDIO_EXTS = new Set(['wav', 'mp3', 'ogg', 'm4a', 'flac', 'aac', 'opus']);
const VIDEO_EXTS = new Set(['mp4', 'mov', 'webm', 'avi', 'mkv', 'm4v']);

const CONTEXT_OPTIONS = [
  { key: '', zh: '自动判定（无补充情境）', en: 'Auto (no witness override)' },
  { key: 'feeding', zh: '准备喂食 / 零食时间 (Feeding)', en: 'Feeding / treat anticipation' },
  { key: 'play', zh: '逗猫棒 / 抛球互动中 (Play)', en: 'Interactive play session' },
  { key: 'petting', zh: '温柔抚摸 / 亲昵互动 (Petting)', en: 'Gentle petting & affection' },
  { key: 'window_bird', zh: '望向窗外鸟虫动静 (Window)', en: 'Watching birds / window stimuli' },
  { key: 'stranger', zh: '遇到陌生人或新客人 (Stranger)', en: 'Meeting unfamiliar visitor' },
  { key: 'vet_carrier', zh: '航空箱 / 就医外出压力 (Vet/Carrier)', en: 'Carrier or veterinary stress' }
];

const state = {
  tab: 'expression', // 'expression' | 'audio' | 'saved'
  lang: getStoredLang(),
  look: getStoredLook(),
  theme: getStoredTheme(),
  showLabels: true,
  speciesOverride: 'auto',

  health: null,
  samples: [],

  // Expression state
  mediaFile: null,
  mediaObjectUrl: null,
  mediaResult: null,
  activeFrameIdx: 0,
  mediaAbort: null,

  // Cat audio state
  audioFile: null,
  audioObjectUrl: null,
  audioSourceIsVideo: false,
  audioResult: null,
  audioAbort: null,
  audioSyntheticPlaying: false,
  audioSyntheticTime: 0,
  audioRafId: null
};

const $ = (id) => document.getElementById(id);

function getExt(filename = '') {
  const parts = String(filename).toLowerCase().split('.');
  return parts.length > 1 ? parts.pop() : '';
}

function showToast(msg, variant = 'info') {
  const el = $('toast');
  if (!el) return;
  el.textContent = msg;
  el.className = `toast visible ${variant}`;
  clearTimeout(showToast._timer);
  showToast._timer = setTimeout(() => {
    el.className = 'toast';
  }, 3400);
}

function showErrorBanner(targetId, payload) {
  const el = $(targetId);
  if (!el) return;
  if (!payload) {
    el.hidden = true;
    el.innerHTML = '';
    return;
  }
  const level = payload.level || 'error';
  const title = payload.title || '';
  const body = payload.body || '';
  const extra = payload.extra || '';
  el.className = `alert-banner ${level}`;
  el.hidden = false;
  el.innerHTML = `
    <div class="alert-content">
      <strong>${escapeHtml(title)}</strong>
      <p>${escapeHtml(body)}</p>
      ${extra ? `<div class="alert-meta">${escapeHtml(extra)}</div>` : ''}
    </div>
    <button type="button" class="btn-ghost btn-sm alert-dismiss" aria-label="Dismiss">✕</button>
  `;
  const dismiss = el.querySelector('.alert-dismiss');
  if (dismiss) dismiss.onclick = () => { el.hidden = true; };
}

function escapeHtml(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function extractApiError(errData, statusCode) {
  const detail = errData?.detail;
  if (detail && typeof detail === 'object') {
    const msg = pickLang(detail.message_zh, detail.message_en, state.lang);
    const formats = Array.isArray(detail.supported_formats) && detail.supported_formats.length
      ? `${pickLang('支持格式', 'Supported', state.lang)}: ${detail.supported_formats.join(', ')}`
      : '';
    return {
      level: 'error',
      title: `${detail.error_code || `HTTP ${statusCode}`}`,
      body: msg || `Request failed (${statusCode})`,
      extra: formats
    };
  }
  return {
    level: 'error',
    title: `HTTP ${statusCode || 400}`,
    body: typeof detail === 'string' ? detail : pickLang('文件解析失败，请检查格式或大小', 'Failed to process file; check format or size.', state.lang),
    extra: ''
  };
}

function applyAppearance() {
  document.body.classList.toggle('cute', state.look === 'cute');
  document.body.classList.toggle('light', state.theme === 'light');

  const logoImg = $('brand-logo');
  if (logoImg) {
    logoImg.src = state.look === 'cute' ? '/cat.svg' : '/logo.svg';
  }

  const lookBtn = $('btn-look');
  if (lookBtn) {
    lookBtn.textContent = t(state.look === 'cute' ? 'look_cute' : 'look_pro', state.lang);
  }
  const themeBtn = $('btn-theme');
  if (themeBtn) {
    themeBtn.textContent = t(state.theme === 'light' ? 'theme_light' : 'theme_dark', state.lang);
  }

  document.querySelectorAll('.lang-btn').forEach((btn) => {
    btn.classList.toggle('active', btn.dataset.lang === state.lang);
  });

  applyDomTranslations(document, state.lang);
}

function switchTab(tab) {
  state.tab = tab;
  stopVoiceover();

  document.querySelectorAll('.nav-tab').forEach((btn) => {
    btn.classList.toggle('active', btn.dataset.tab === tab);
  });

  const startView = $('start');
  const exprView = $('workspace-expression');
  const audioView = $('workspace-audio');
  const savedView = $('workspace-saved');

  if (tab === 'expression') {
    if (state.mediaResult) {
      startView.hidden = true;
      exprView.hidden = false;
    } else {
      startView.hidden = false;
      exprView.hidden = true;
    }
    audioView.hidden = true;
    savedView.hidden = true;
    requestAnimationFrame(() => drawCurrentOverlay());
  } else if (tab === 'audio') {
    startView.hidden = true;
    exprView.hidden = true;
    audioView.hidden = false;
    savedView.hidden = true;
    requestAnimationFrame(() => drawAudioViz());
  } else if (tab === 'saved') {
    startView.hidden = true;
    exprView.hidden = true;
    audioView.hidden = true;
    savedView.hidden = false;
    renderSavedLibrary();
  }
}

async function fetchHealth() {
  const pill = $('ai-status-pill');
  try {
    const res = await fetch('/api/health');
    if (!res.ok) throw new Error('health non-200');
    const data = await res.json();
    state.health = data;
    if (pill) {
      const mode = String(data.ai_mode || 'auto');
      let label = t('ai_local', state.lang);
      if (data.external_api_configured && (mode === 'auto' || mode === 'openai_compatible')) {
        label = t('ai_openai', state.lang);
      } else if (data.ollama_reachable && (mode === 'auto' || mode === 'ollama')) {
        label = t('ai_ollama', state.lang);
      }
      pill.textContent = label;
      pill.classList.add('ready');
    }
  } catch {
    if (pill) pill.textContent = t('ai_local', state.lang);
  }
}

async function fetchSamples() {
  const grid = $('sample-gallery');
  const chips = $('audio-sample-chips');
  try {
    const res = await fetch('/api/samples');
    if (!res.ok) throw new Error('samples fetch failed');
    const raw = await res.json();
    const list = Array.isArray(raw) ? raw : Array.isArray(raw?.samples) ? raw.samples : [];
    state.samples = list;
  } catch {
    state.samples = [];
  }

  renderSampleGallery(grid);
  renderAudioSampleChips(chips);
}

function renderSampleGallery(grid) {
  if (!grid) return;
  if (!state.samples.length) {
    grid.innerHTML = `<div class="muted-note">${t('samples_empty', state.lang)}</div>`;
    return;
  }

  grid.innerHTML = state.samples
    .map((s) => {
      const title = pickLang(s.title_zh, s.title_en, state.lang);
      const desc = pickLang(s.description_zh, s.description_en, state.lang);
      const badge = s.media_type === 'audio' ? 'AUDIO' : s.media_type === 'video' ? 'VIDEO' : 'PHOTO';
      const thumbHtml = s.thumb_url && s.media_type !== 'audio'
        ? `<img src="${escapeHtml(s.thumb_url)}" alt="${escapeHtml(title)}" loading="lazy"/>`
        : audioSampleSvg(s.kind);

      return `
        <button type="button" class="sample-card" data-sample-id="${escapeHtml(s.id)}">
          <div class="sample-thumb">
            ${thumbHtml}
            <span class="sample-badge">${badge}</span>
          </div>
          <div class="sample-info">
            <div class="sample-title">${escapeHtml(title)}</div>
            <div class="sample-desc">${escapeHtml(desc)}</div>
          </div>
        </button>
      `;
    })
    .join('');

  grid.querySelectorAll('.sample-card').forEach((btn) => {
    btn.onclick = () => {
      const sample = state.samples.find((s) => String(s.id) === btn.dataset.sampleId);
      if (sample) runSample(sample);
    };
  });
}

function renderAudioSampleChips(container) {
  if (!container) return;
  const audioSamples = state.samples.filter((s) => s.media_type === 'audio' || s.media_type === 'video');
  if (!audioSamples.length) {
    container.innerHTML = '';
    return;
  }
  container.innerHTML = `
    <span class="chip-prefix">${t('audio_sample_chips', state.lang)}</span>
    ${audioSamples
      .map((s) => {
        const title = pickLang(s.title_zh, s.title_en, state.lang);
        return `<button type="button" class="sample-chip" data-sample-id="${escapeHtml(s.id)}">${escapeHtml(title)}</button>`;
      })
      .join('')}
  `;
  container.querySelectorAll('.sample-chip').forEach((btn) => {
    btn.onclick = () => {
      const sample = state.samples.find((s) => String(s.id) === btn.dataset.sampleId);
      if (sample) runSample(sample, { forceAudioTab: true });
    };
  });
}

async function runSample(sample, { forceAudioTab = false } = {}) {
  try {
    const res = await fetch(sample.url);
    if (!res.ok) throw new Error('Sample fetch failed');
    const blob = await res.blob();
    const fname = sample.url.split('/').pop() || `${sample.id}.${sample.media_type === 'audio' ? 'wav' : 'jpg'}`;
    const file = new File([blob], fname, { type: blob.type || 'application/octet-stream' });

    if (forceAudioTab || sample.media_type === 'audio') {
      await analyzeAudioFile(file);
    } else {
      await analyzeMediaFile(file, 'auto');
    }
  } catch {
    showToast(pickLang('示例加载失败', 'Failed to load sample', state.lang), 'error');
  }
}

async function handleIncomingFile(file, { preferAudio = false } = {}) {
  if (!file) return;
  const ext = getExt(file.name);
  if (preferAudio || AUDIO_EXTS.has(ext) || file.type.startsWith('audio/')) {
    await analyzeAudioFile(file);
    return;
  }
  await analyzeMediaFile(file, 'auto');
}

function setMediaLoading(loading) {
  const overlay = $('media-loading');
  if (overlay) overlay.hidden = !loading;
}

function setAudioLoading(loading) {
  const overlay = $('audio-loading');
  if (overlay) overlay.hidden = !loading;
}

async function analyzeMediaFile(file, species = 'auto') {
  if (!file) return;
  if (state.mediaAbort) state.mediaAbort.abort();
  state.mediaAbort = new AbortController();

  state.mediaFile = file;
  state.speciesOverride = species;
  const speciesSel = $('species-select');
  if (speciesSel) speciesSel.value = species;

  showErrorBanner('error-banner', null);
  setMediaLoading(true);

  // Switch to expression workspace view immediately so user sees progress
  $('start').hidden = true;
  $('workspace-expression').hidden = false;
  $('workspace-audio').hidden = true;
  $('workspace-saved').hidden = true;
  document.querySelectorAll('.nav-tab').forEach((btn) => btn.classList.toggle('active', btn.dataset.tab === 'expression'));
  state.tab = 'expression';

  const form = new FormData();
  form.append('file', file);
  form.append('species', species);
  form.append('ai_mode', 'auto');

  try {
    const res = await fetch('/api/analyze/media', {
      method: 'POST',
      body: form,
      signal: state.mediaAbort.signal
    });

    if (!res.ok) {
      let errBody = null;
      try { errBody = await res.json(); } catch { errBody = null; }
      const banner = extractApiError(errBody, res.status);
      showErrorBanner('error-banner', banner);
      if (!state.mediaResult) {
        $('start').hidden = false;
        $('workspace-expression').hidden = true;
      }
      setMediaLoading(false);
      return;
    }

    const data = await res.json();
    state.mediaResult = data;
    state.activeFrameIdx = 0;

    if (state.mediaObjectUrl) URL.revokeObjectURL(state.mediaObjectUrl);
    state.mediaObjectUrl = URL.createObjectURL(file);

    bindExpressionMediaElement(data);
    renderExpressionResult();
  } catch (err) {
    if (err?.name !== 'AbortError') {
      showErrorBanner('error-banner', {
        level: 'error',
        title: pickLang('网络或解析异常', 'Network / Analysis Error', state.lang),
        body: err?.message || 'Request failed'
      });
    }
  } finally {
    setMediaLoading(false);
  }
}

function bindExpressionMediaElement(data) {
  const img = $('preview-img');
  const vid = $('preview-video');
  const tl = $('timeline');

  if (data.media_type === 'video') {
    if (img) {
      img.hidden = true;
      img.removeAttribute('src');
    }
    if (vid) {
      vid.hidden = false;
      vid.src = state.mediaObjectUrl;
      vid.muted = false;
      vid.onloadeddata = () => {
        drawCurrentOverlay();
        renderEyeEarCropsForCurrentFrame();
      };
      vid.onerror = () => {
        // Guard against unsupported codecs in headless Chrome
      };
      vid.ontimeupdate = () => syncVideoFrameToTime(vid.currentTime);
      vid.onended = () => updateVideoPlayButton();
    }
    if (tl) tl.hidden = false;
  } else {
    if (vid) {
      vid.pause();
      vid.hidden = true;
      vid.removeAttribute('src');
      vid.load();
    }
    if (img) {
      img.hidden = false;
      img.src = state.mediaObjectUrl;
      img.onload = () => {
        drawCurrentOverlay();
        renderEyeEarCropsForCurrentFrame();
      };
      img.onerror = () => {
        // Guard broken image errors
      };
    }
    if (tl) tl.hidden = true;
  }
}

function getActiveMediaEl() {
  if (state.mediaResult?.media_type === 'video') return $('preview-video');
  return $('preview-img');
}

function getCurrentFrame() {
  const frames = state.mediaResult?.frames;
  if (!Array.isArray(frames) || !frames.length) return null;
  const idx = Math.max(0, Math.min(frames.length - 1, state.activeFrameIdx));
  return frames[idx];
}

function syncVideoFrameToTime(tSec) {
  const frames = state.mediaResult?.frames;
  if (!Array.isArray(frames) || !frames.length) return;
  let bestIdx = 0;
  let bestDist = Infinity;
  for (let i = 0; i < frames.length; i += 1) {
    const d = Math.abs((Number(frames[i].t) || 0) - tSec);
    if (d < bestDist) {
      bestDist = d;
      bestIdx = i;
    }
  }
  const seek = $('video-seek');
  const timeLbl = $('video-time-label');
  const dur = Number(state.mediaResult?.duration) || $('preview-video')?.duration || 0;
  if (seek && dur > 0) seek.value = String((tSec / dur) * 100);
  if (timeLbl) timeLbl.textContent = `${tSec.toFixed(1)}s / ${dur.toFixed(1)}s`;

  const waveCanvas = $('timeline-wave-canvas');
  if (waveCanvas && state.mediaResult?.audio?.waveform) {
    renderTimelineWaveform(waveCanvas, state.mediaResult.audio.waveform, tSec, dur);
  }

  if (bestIdx !== state.activeFrameIdx) {
    state.activeFrameIdx = bestIdx;
    renderExpressionPanel();
  }
  drawCurrentOverlay();
}

function drawCurrentOverlay() {
  const canvas = $('overlay-canvas');
  const mediaEl = getActiveMediaEl();
  const frame = getCurrentFrame();
  if (!canvas || !mediaEl) return;
  renderMediaOverlay(canvas, mediaEl, frame, {
    showLabels: state.showLabels,
    lang: state.lang,
    highlightSpeech: isVoiceSpeaking()
  });

  // Also update expanded modal canvas if open
  const expandModal = $('modal-expand');
  if (expandModal && expandModal.open) {
    const expCanvas = $('expand-canvas');
    const expMedia = state.mediaResult?.media_type === 'video' ? $('expand-video') : $('expand-img');
    if (expCanvas && expMedia) {
      renderMediaOverlay(expCanvas, expMedia, frame, {
        showLabels: state.showLabels,
        lang: state.lang,
        highlightSpeech: isVoiceSpeaking()
      });
    }
  }
}

function renderEyeEarCropsForCurrentFrame() {
  const mediaEl = getActiveMediaEl();
  const frame = getCurrentFrame();
  const slots = [$('crop-ear-r'), $('crop-eye-r'), $('crop-eye-l'), $('crop-ear-l')];
  renderEyeEarCrops(mediaEl, frame, slots, (label, roi) => {
    openCropModal(label, mediaEl, roi);
  });
}

function renderExpressionResult() {
  const data = state.mediaResult;
  if (!data) return;

  // Populate Context dropdown
  const ctxSel = $('context-select');
  if (ctxSel) {
    ctxSel.innerHTML = CONTEXT_OPTIONS.map(
      (opt) => `<option value="${opt.key}">${escapeHtml(pickLang(opt.zh, opt.en, state.lang))}</option>`
    ).join('');
  }

  renderExpressionPanel();
  renderTimelineSection();
  drawCurrentOverlay();
  renderEyeEarCropsForCurrentFrame();
}

function renderExpressionPanel() {
  const data = state.mediaResult;
  const frame = getCurrentFrame();
  if (!data || !frame) return;

  const unclearCard = $('unclear-card');
  const isUnclear = !data.subject_detected || frame.mood === 'unclear';
  if (unclearCard) {
    unclearCard.hidden = !isUnclear;
  }

  const moodIcon = $('mood-portrait');
  if (moodIcon) moodIcon.innerHTML = portrait(frame.mood, data.species);

  const moodTitle = $('mood-title');
  if (moodTitle) {
    moodTitle.textContent = pickLang(frame.title_zh, frame.title_en, state.lang);
    moodTitle.style.color = moodColor(frame.mood);
  }

  const speciesBadge = $('species-badge');
  if (speciesBadge) {
    const spLabel = data.species === 'dog' ? pickLang('犬 Dog', 'Dog', state.lang) : pickLang('猫 Cat', 'Cat', state.lang);
    const spPct = Math.round((Number(data.species_confidence) || 0.8) * 100);
    speciesBadge.textContent = `${spLabel} · ${spPct}%`;
  }

  const confBadge = $('confidence-badge');
  if (confBadge) {
    const pct = Math.round((Number(frame.confidence) || 0) * 100);
    confBadge.textContent = `${pickLang('置信度', 'Conf', state.lang)} ${pct}%`;
  }

  const providerBadge = $('provider-badge');
  if (providerBadge) {
    providerBadge.textContent = data.ai_provider_used || 'local_cv_dsp';
    providerBadge.title = data.fallback_note || '';
  }

  const voiceText = pickLang(frame.voice_zh, frame.voice_en, state.lang);
  const voiceQuote = $('voice-quote');
  if (voiceQuote) voiceQuote.textContent = voiceText ? `“${voiceText}”` : '—';

  const bubble = $('speech-bubble');
  if (bubble) {
    bubble.textContent = voiceText;
    bubble.hidden = !voiceText || !state.showLabels;
  }

  const reasonEl = $('expr-reason');
  if (reasonEl) reasonEl.textContent = pickLang(frame.reason_zh, frame.reason_en, state.lang);

  const meaningEl = $('expr-meaning');
  if (meaningEl) meaningEl.textContent = pickLang(frame.meaning_zh, frame.meaning_en, state.lang);

  const replyEl = $('expr-reply');
  if (replyEl) replyEl.textContent = pickLang(frame.reply_zh, frame.reply_en, state.lang);

  // Instruments
  renderTiltDial($('tilt-dial-svg'), frame.info?.tilt ?? 0);
  renderValenceArousal($('va-quad-svg'), frame.valence ?? 0, frame.arousal ?? 0.5, frame.mood, state.lang);
  renderCueBars($('cue-bars'), frame.cues || [], state.lang);
  renderEyeEarCropsForCurrentFrame();
}

function renderTimelineSection() {
  const data = state.mediaResult;
  if (!data || data.media_type !== 'video') return;

  const vid = $('preview-video');
  const dur = Number(data.duration) || 0;
  const timeLbl = $('video-time-label');
  if (timeLbl) timeLbl.textContent = `0.0s / ${dur.toFixed(1)}s`;

  const kfWrap = $('timeline-keyframes');
  if (kfWrap) {
    const kfs = Array.isArray(data.keyframes) ? data.keyframes : [];
    kfWrap.innerHTML = kfs.length
      ? kfs
          .map((kf) => {
            const lbl = pickLang(kf.label_zh, kf.label_en, state.lang);
            return `<button type="button" class="kf-chip" data-t="${Number(kf.t) || 0}">${(Number(kf.t) || 0).toFixed(1)}s · ${escapeHtml(lbl)}</button>`;
          })
          .join('')
      : `<span class="muted-note">—</span>`;

    kfWrap.querySelectorAll('.kf-chip').forEach((btn) => {
      btn.onclick = () => {
        const target = Number(btn.dataset.t) || 0;
        if (vid) vid.currentTime = target;
        syncVideoFrameToTime(target);
      };
    });
  }

  const evWrap = $('timeline-events');
  if (evWrap) {
    const evs = Array.isArray(data.timeline_events) ? data.timeline_events : [];
    evWrap.innerHTML = evs.length
      ? evs
          .map((ev) => {
            const title = pickLang(ev.title_zh, ev.title_en, state.lang);
            return `<button type="button" class="seg-chip" style="border-color:${moodColor(ev.mood)}" data-t="${Number(ev.peak_t ?? ev.t_start) || 0}">
              <span>${(Number(ev.t_start) || 0).toFixed(1)}–${(Number(ev.t_end) || 0).toFixed(1)}s</span>
              <strong>${escapeHtml(title)}</strong>
            </button>`;
          })
          .join('')
      : '';
    evWrap.querySelectorAll('.seg-chip').forEach((btn) => {
      btn.onclick = () => {
        const target = Number(btn.dataset.t) || 0;
        if (vid) vid.currentTime = target;
        syncVideoFrameToTime(target);
      };
    });
  }

  // Waveform & Embedded Cat Audio Summary Card
  const waveCanvas = $('timeline-wave-canvas');
  const aud = data.audio;
  renderTimelineWaveform(waveCanvas, aud?.waveform || [], 0, dur);

  const embCard = $('embedded-audio-card');
  if (embCard) {
    if (!aud || aud.status === 'no_audio_track') {
      embCard.hidden = false;
      embCard.className = 'embedded-audio-card notice';
      embCard.innerHTML = `<div class="emb-msg">${t('emb_no_audio', state.lang)}</div>`;
    } else if (aud.status === 'non_feline_track') {
      embCard.hidden = false;
      embCard.className = 'embedded-audio-card notice';
      embCard.innerHTML = `<div class="emb-msg">${t('emb_non_feline', state.lang)}</div>`;
    } else if (aud.status === 'silent') {
      embCard.hidden = false;
      embCard.className = 'embedded-audio-card notice';
      embCard.innerHTML = `<div class="emb-msg">${escapeHtml(pickLang(aud.message_zh, aud.message_en, state.lang))}</div>`;
    } else {
      embCard.hidden = false;
      embCard.className = 'embedded-audio-card active';
      const vLabel = pickLang(aud.label_zh, aud.label_en, state.lang);
      const conf = Math.round((Number(aud.confidence) || 0) * 100);
      const f0 = aud.acoustics?.f0_median_hz ? `${Math.round(aud.acoustics.f0_median_hz)} Hz` : '—';
      embCard.innerHTML = `
        <div class="emb-left">
          <span class="emb-tag">${t('emb_audio_title', state.lang)}</span>
          <div class="emb-main">
            <span class="pill" style="background:${vocalColor(aud.vocalization_class)};color:#0b1020">${escapeHtml(vLabel)}</span>
            <span class="muted-note">${conf}% · F0 ${f0}</span>
          </div>
        </div>
        <button type="button" class="btn-primary btn-sm" id="btn-jump-cat-audio">${t('emb_audio_btn', state.lang)}</button>
      `;
      const jumpBtn = $('btn-jump-cat-audio');
      if (jumpBtn) {
        jumpBtn.onclick = () => {
          openEmbeddedAudioInStudio(aud, state.mediaFile, state.mediaObjectUrl);
        };
      }
    }
  }
}

function updateVideoPlayButton() {
  const vid = $('preview-video');
  const btn = $('btn-video-play');
  if (!vid || !btn) return;
  btn.textContent = vid.paused ? '▶' : '⏸';
}

function openEmbeddedAudioInStudio(audioResp, sourceFile, sourceUrl) {
  state.audioResult = audioResp;
  state.audioFile = sourceFile || null;
  state.audioSourceIsVideo = true;
  if (state.audioObjectUrl && state.audioObjectUrl !== state.mediaObjectUrl) {
    URL.revokeObjectURL(state.audioObjectUrl);
  }
  state.audioObjectUrl = sourceUrl || (sourceFile ? URL.createObjectURL(sourceFile) : null);
  bindAudioPlayerElement(true);
  switchTab('audio');
  renderAudioResult();
}

async function analyzeAudioFile(file) {
  if (!file) return;
  if (state.audioAbort) state.audioAbort.abort();
  state.audioAbort = new AbortController();

  const ext = getExt(file.name);
  const isVideo = VIDEO_EXTS.has(ext) || file.type.startsWith('video/');
  state.audioFile = file;
  state.audioSourceIsVideo = isVideo;

  showErrorBanner('audio-alert', null);
  setAudioLoading(true);
  switchTab('audio');

  const form = new FormData();
  form.append('file', file);
  form.append('ai_mode', 'auto');

  try {
    const res = await fetch('/api/analyze/audio', {
      method: 'POST',
      body: form,
      signal: state.audioAbort.signal
    });

    if (!res.ok) {
      let errBody = null;
      try { errBody = await res.json(); } catch { errBody = null; }
      const banner = extractApiError(errBody, res.status);
      showErrorBanner('audio-alert', banner);
      setAudioLoading(false);
      return;
    }

    const data = await res.json();
    state.audioResult = data;

    if (state.audioObjectUrl && state.audioObjectUrl !== state.mediaObjectUrl) {
      URL.revokeObjectURL(state.audioObjectUrl);
    }
    state.audioObjectUrl = URL.createObjectURL(file);

    bindAudioPlayerElement(isVideo);
    renderAudioResult();
  } catch (err) {
    if (err?.name !== 'AbortError') {
      showErrorBanner('audio-alert', {
        level: 'error',
        title: pickLang('音频分析异常', 'Audio Analysis Error', state.lang),
        body: err?.message || 'Request failed'
      });
    }
  } finally {
    setAudioLoading(false);
  }
}

function getActiveAudioPlaybackEl() {
  return state.audioSourceIsVideo ? $('audio-video-player') : $('audio-player');
}

function bindAudioPlayerElement(isVideo) {
  const audEl = $('audio-player');
  const vidEl = $('audio-video-player');
  stopSyntheticAudioLoop();

  if (isVideo) {
    if (audEl) {
      audEl.pause();
      audEl.hidden = true;
      audEl.removeAttribute('src');
      audEl.load();
    }
    if (vidEl) {
      vidEl.hidden = false;
      if (state.audioObjectUrl) {
        vidEl.src = state.audioObjectUrl;
      } else {
        vidEl.removeAttribute('src');
        vidEl.load();
      }
      vidEl.onerror = () => {};
      vidEl.ontimeupdate = () => drawAudioViz();
      vidEl.onplay = () => startAudioVizLoop();
      vidEl.onpause = () => stopAudioVizLoop();
      vidEl.onended = () => stopAudioVizLoop();
    }
  } else {
    if (vidEl) {
      vidEl.pause();
      vidEl.hidden = true;
      vidEl.removeAttribute('src');
      vidEl.load();
    }
    if (audEl) {
      audEl.hidden = false;
      if (state.audioObjectUrl) {
        audEl.src = state.audioObjectUrl;
      } else {
        audEl.removeAttribute('src');
        audEl.load();
      }
      audEl.onerror = () => {};
      audEl.ontimeupdate = () => drawAudioViz();
      audEl.onplay = () => startAudioVizLoop();
      audEl.onpause = () => stopAudioVizLoop();
      audEl.onended = () => stopAudioVizLoop();
    }
  }
}

function startAudioVizLoop() {
  cancelAnimationFrame(state.audioRafId);
  const tick = () => {
    drawAudioViz();
    const el = getActiveAudioPlaybackEl();
    if (el && !el.paused && !el.ended) {
      state.audioRafId = requestAnimationFrame(tick);
    }
  };
  state.audioRafId = requestAnimationFrame(tick);
}

function stopAudioVizLoop() {
  cancelAnimationFrame(state.audioRafId);
  drawAudioViz();
}

function stopSyntheticAudioLoop() {
  state.audioSyntheticPlaying = false;
  cancelAnimationFrame(state.audioRafId);
}

function drawAudioViz() {
  const canvas = $('audio-viz-canvas');
  if (!canvas) return;
  const el = getActiveAudioPlaybackEl();
  const cur = state.audioSyntheticPlaying ? state.audioSyntheticTime : (el?.currentTime || 0);
  renderAudioVisualizer(canvas, state.audioResult, { currentTime: cur, lang: state.lang });
}

function renderAudioResult() {
  const data = state.audioResult;
  const stage = $('audio-results-stage');
  if (!data || !stage) return;

  stage.hidden = false;

  // Friendly status alert for silent / unclear / no_audio_track
  if (data.status === 'silent' || data.status === 'no_audio_track') {
    showErrorBanner('audio-alert', {
      level: 'warn',
      title: pickLang(data.label_zh, data.label_en, state.lang),
      body: pickLang(data.message_zh, data.message_en, state.lang)
    });
  } else if (data.vocalization_class === 'unclear_vocalization') {
    showErrorBanner('audio-alert', {
      level: 'warn',
      title: pickLang(data.label_zh, data.label_en, state.lang),
      body: pickLang(data.message_zh, data.message_en, state.lang)
    });
  } else {
    showErrorBanner('audio-alert', null);
  }

  const badge = $('audio-class-badge');
  if (badge) {
    badge.textContent = pickLang(data.label_zh, data.label_en, state.lang);
    badge.style.backgroundColor = vocalColor(data.vocalization_class);
    badge.style.color = '#0b1020';
  }

  const confEl = $('audio-conf-badge');
  if (confEl) {
    confEl.textContent = `${pickLang('置信度', 'Conf', state.lang)} ${Math.round((Number(data.confidence) || 0) * 100)}%`;
  }

  const srcBadge = $('audio-source-badge');
  if (srcBadge) {
    srcBadge.textContent =
      data.source_type === 'video_extracted'
        ? pickLang('视频抽音 Track', 'Video Extracted', state.lang)
        : pickLang('独立音频 Audio', 'Standalone Audio', state.lang);
  }

  const voiceQuote = $('audio-voice-quote');
  if (voiceQuote) {
    const vTxt = pickLang(data.voice_zh, data.voice_en, state.lang);
    voiceQuote.textContent = vTxt ? `“${vTxt}”` : '—';
  }

  const moodIntentEl = $('audio-mood-intent');
  if (moodIntentEl) {
    const mood = pickLang(data.mood_zh, data.mood_en, state.lang);
    const intent = pickLang(data.intent_zh, data.intent_en, state.lang);
    moodIntentEl.innerHTML = `<strong>${escapeHtml(mood)}</strong><p>${escapeHtml(intent)}</p>`;
  }

  const replyEl = $('audio-reply');
  if (replyEl) replyEl.textContent = pickLang(data.reply_zh, data.reply_en, state.lang);

  // Telemetry grid
  const tel = data.acoustics || {};
  const telGrid = $('audio-telemetry');
  if (telGrid) {
    const cards = [
      { k: pickLang('基频 F0 中位', 'F0 Median', state.lang), v: tel.f0_median_hz ? `${Math.round(tel.f0_median_hz)} Hz` : '—' },
      { k: pickLang('F0 范围', 'F0 Range', state.lang), v: tel.f0_max_hz ? `${Math.round(tel.f0_min_hz || 0)}–${Math.round(tel.f0_max_hz)} Hz` : '—' },
      { k: pickLang('频谱质心', 'Centroid', state.lang), v: tel.spectral_centroid_hz ? `${Math.round(tel.spectral_centroid_hz)} Hz` : '—' },
      { k: pickLang('谐噪比 HNR', 'HNR', state.lang), v: Number.isFinite(tel.hnr_db) ? `${tel.hnr_db.toFixed(1)} dB` : '—' },
      { k: pickLang('呼噜调制比', 'Purr Mod', state.lang), v: Number.isFinite(tel.purr_mod_ratio) ? `${(tel.purr_mod_ratio * 100).toFixed(0)}%` : '—' },
      { k: pickLang('脉冲节律', 'Bursts', state.lang), v: `${tel.burst_count || 0} (${(tel.burst_rate_hz || 0).toFixed(1)}/s)` },
      { k: pickLang('平均响度', 'Mean RMS', state.lang), v: Number.isFinite(tel.mean_rms_dbfs) ? `${tel.mean_rms_dbfs.toFixed(1)} dBFS` : '—' },
      { k: pickLang('时长', 'Duration', state.lang), v: `${(Number(data.duration) || 0).toFixed(2)}s` }
    ];
    telGrid.innerHTML = cards
      .map((c) => `<div class="tel-card"><span>${escapeHtml(c.k)}</span><strong>${escapeHtml(c.v)}</strong></div>`)
      .join('');
  }

  // Acoustic cues
  const cuesWrap = $('audio-cues');
  if (cuesWrap) {
    const cues = Array.isArray(data.cues) ? data.cues : [];
    cuesWrap.innerHTML = cues.length
      ? cues
          .map((c) => {
            const name = pickLang(c.name_zh, c.name_en, state.lang);
            const exp = pickLang(c.explanation_zh, c.explanation_en, state.lang);
            return `<div class="audio-cue-row">
              <div class="audio-cue-head"><span class="cue-ico">${cueIconSvg('wave')}</span><strong>${escapeHtml(name)}</strong><span class="pill-mini">${escapeHtml(c.value_str || '')}</span></div>
              <p>${escapeHtml(exp)}</p>
            </div>`;
          })
          .join('')
      : `<div class="muted-note">—</div>`;
  }

  // Segments
  const segWrap = $('audio-segments');
  if (segWrap) {
    const segs = Array.isArray(data.segments) ? data.segments : [];
    segWrap.innerHTML = segs.length
      ? segs
          .map((seg) => {
            const lbl = pickLang(seg.label_zh, seg.label_en, state.lang);
            const f0Str = seg.f0_hz ? ` · ${Math.round(seg.f0_hz)}Hz` : '';
            return `<button type="button" class="seg-chip" style="border-color:${vocalColor(seg.vocalization_class)}" data-t="${Number(seg.t_start) || 0}">
              <span>${(Number(seg.t_start) || 0).toFixed(2)}–${(Number(seg.t_end) || 0).toFixed(2)}s</span>
              <strong>${escapeHtml(lbl)}${f0Str}</strong>
            </button>`;
          })
          .join('')
      : `<span class="muted-note">${pickLang('未分段发声', 'No burst segments', state.lang)}</span>`;

    segWrap.querySelectorAll('.seg-chip').forEach((btn) => {
      btn.onclick = () => {
        const target = Number(btn.dataset.t) || 0;
        seekAudioStudio(target);
      };
    });
  }

  drawAudioViz();
}

function seekAudioStudio(targetSec) {
  const el = getActiveAudioPlaybackEl();
  if (el && el.readyState >= 1) {
    try {
      el.currentTime = targetSec;
      const p = el.play();
      if (p && typeof p.catch === 'function') p.catch(() => {});
    } catch {
      // ignore codec errors
    }
  }
  state.audioSyntheticTime = targetSec;
  drawAudioViz();
}

async function applyWitnessContext() {
  const frame = getCurrentFrame();
  const data = state.mediaResult;
  if (!frame || !data) return;
  const ctxKey = $('context-select')?.value || '';
  if (!ctxKey) return;

  try {
    const res = await fetch('/api/interpret/context', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        species: data.species,
        context_key: ctxKey,
        frame: {
          points: frame.points,
          info: frame.info,
          signals: frame.signals,
          mood: frame.mood,
          confidence: frame.confidence,
          valence: frame.valence,
          arousal: frame.arousal
        },
        t: frame.t || 0
      })
    });
    if (!res.ok) return;
    const upd = await res.json();
    Object.assign(frame, {
      mood: upd.mood ?? frame.mood,
      title_zh: upd.title_zh ?? frame.title_zh,
      title_en: upd.title_en ?? frame.title_en,
      voice_zh: upd.voice_zh ?? frame.voice_zh,
      voice_en: upd.voice_en ?? frame.voice_en,
      meaning_zh: upd.meaning_zh ?? frame.meaning_zh,
      meaning_en: upd.meaning_en ?? frame.meaning_en,
      reply_zh: upd.reply_zh ?? frame.reply_zh,
      reply_en: upd.reply_en ?? frame.reply_en,
      reason_zh: upd.reason_zh ?? frame.reason_zh,
      reason_en: upd.reason_en ?? frame.reason_en
    });
    renderExpressionPanel();
    drawCurrentOverlay();
    showToast(pickLang('已按现场情境重新推演', 'Re-interpreted with witness context', state.lang));
  } catch {
    showToast(pickLang('情境推演失败', 'Context update failed', state.lang), 'error');
  }
}

async function exportReport(format, { includeMedia = true, includeAudio = true } = {}) {
  const payload = {
    format,
    media_analysis: includeMedia ? state.mediaResult : null,
    audio_analysis: includeAudio ? (state.tab === 'audio' ? state.audioResult : state.mediaResult?.audio || null) : null,
    lang: state.lang
  };

  try {
    const res = await fetch('/api/export/report', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    if (!res.ok) throw new Error('export failed');
    const contentType = res.headers.get('content-type') || '';
    let textContent = '';
    let filename = `pawlens-report.${format}`;
    if (contentType.includes('application/json') && format === 'md') {
      const jsonObj = await res.json();
      textContent = jsonObj.content || JSON.stringify(jsonObj, null, 2);
      filename = jsonObj.filename || filename;
    } else {
      textContent = await res.text();
    }

    const blob = new Blob([textContent], { type: format === 'md' ? 'text/markdown;charset=utf-8' : 'application/json;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    showToast(t('toast_copied', state.lang), 'success');
  } catch {
    showToast(pickLang('报告导出失败', 'Export failed', state.lang), 'error');
  }
}

function downloadSnapshotJpeg() {
  const mediaEl = getActiveMediaEl();
  const frame = getCurrentFrame();
  const dataUrl = exportAnnotatedSnapshot(mediaEl, frame, { showLabels: state.showLabels, lang: state.lang });
  if (!dataUrl) {
    showToast(pickLang('无法生成截图（媒体尚未就绪）', 'Media not ready for snapshot', state.lang), 'error');
    return;
  }
  const a = document.createElement('a');
  a.href = dataUrl;
  a.download = `pawlens-${state.mediaResult?.species || 'pet'}-${frame?.mood || 'snapshot'}.jpg`;
  document.body.appendChild(a);
  a.click();
  a.remove();
}

async function saveCurrentExpression() {
  const data = state.mediaResult;
  const frame = getCurrentFrame();
  if (!data || !frame) return;
  const mediaEl = getActiveMediaEl();
  const thumbDataUrl = exportAnnotatedSnapshot(mediaEl, frame, { showLabels: state.showLabels, lang: state.lang }) || '';

  const res = await saveShot({
    kind: 'expression',
    species: data.species,
    mood: frame.mood,
    title_zh: frame.title_zh,
    title_en: frame.title_en,
    voice_zh: frame.voice_zh,
    voice_en: frame.voice_en,
    confidence: frame.confidence,
    thumbDataUrl,
    mediaResult: data
  });

  if (res.ok) {
    showToast(t('toast_saved', state.lang), 'success');
  } else if (res.quotaExceeded) {
    showToast(t('toast_quota', state.lang), 'error');
  } else {
    showToast(res.error || 'Save failed', 'error');
  }
}

async function saveCurrentAudio() {
  const aud = state.audioResult;
  if (!aud) return;
  const canvas = $('audio-viz-canvas');
  let thumbDataUrl = '';
  try {
    if (canvas) thumbDataUrl = canvas.toDataURL('image/jpeg', 0.85);
  } catch {
    thumbDataUrl = '';
  }

  const res = await saveShot({
    kind: 'audio',
    vocalization_class: aud.vocalization_class,
    title_zh: aud.label_zh,
    title_en: aud.label_en,
    voice_zh: aud.voice_zh,
    voice_en: aud.voice_en,
    confidence: aud.confidence,
    thumbDataUrl,
    audioResult: aud
  });

  if (res.ok) {
    showToast(t('toast_saved', state.lang), 'success');
  } else if (res.quotaExceeded) {
    showToast(t('toast_quota', state.lang), 'error');
  } else {
    showToast(res.error || 'Save failed', 'error');
  }
}

async function renderSavedLibrary() {
  const grid = $('saved-grid');
  if (!grid) return;
  const items = await getAllShots();
  if (!items.length) {
    grid.innerHTML = `<div class="empty-state">${t('saved_empty', state.lang)}</div>`;
    return;
  }

  grid.innerHTML = items
    .map((item) => {
      const title = pickLang(item.title_zh, item.title_en, state.lang);
      const voice = pickLang(item.voice_zh, item.voice_en, state.lang);
      const dateStr = new Date(item.createdAt || Date.now()).toLocaleString();
      const badge = item.kind === 'audio' ? 'AUDIO' : (item.species || 'PET').toUpperCase();
      const thumb = item.thumbDataUrl
        ? `<img src="${item.thumbDataUrl}" alt="${escapeHtml(title)}"/>`
        : audioSampleSvg(item.species || 'cat');

      return `
        <article class="saved-card" data-id="${escapeHtml(item.id)}">
          <div class="saved-thumb">
            ${thumb}
            <span class="sample-badge">${escapeHtml(badge)}</span>
          </div>
          <div class="saved-body">
            <h4>${escapeHtml(title)}</h4>
            <p>${escapeHtml(voice)}</p>
            <div class="saved-meta">${escapeHtml(dateStr)}</div>
            <div class="saved-actions">
              <button type="button" class="btn-secondary btn-sm btn-open-saved">${t('btn_reopen', state.lang)}</button>
              <button type="button" class="btn-ghost btn-sm btn-del-saved">${t('btn_delete', state.lang)}</button>
            </div>
          </div>
        </article>
      `;
    })
    .join('');

  grid.querySelectorAll('.saved-card').forEach((card) => {
    const id = card.dataset.id;
    const item = items.find((x) => x.id === id);
    if (!item) return;

    const delBtn = card.querySelector('.btn-del-saved');
    if (delBtn) {
      delBtn.onclick = async () => {
        await deleteShot(id);
        renderSavedLibrary();
      };
    }

    const openBtn = card.querySelector('.btn-open-saved');
    if (openBtn) {
      openBtn.onclick = () => {
        if (item.kind === 'audio' && item.audioResult) {
          state.audioResult = item.audioResult;
          switchTab('audio');
          renderAudioResult();
        } else if (item.mediaResult) {
          state.mediaResult = item.mediaResult;
          state.activeFrameIdx = 0;
          if (item.thumbDataUrl && item.mediaResult.media_type === 'image') {
            state.mediaObjectUrl = item.thumbDataUrl;
            const img = $('preview-img');
            const vid = $('preview-video');
            if (vid) vid.hidden = true;
            if (img) {
              img.hidden = false;
              img.src = item.thumbDataUrl;
              img.onload = () => drawCurrentOverlay();
            }
          }
          switchTab('expression');
          renderExpressionResult();
        }
      };
    }
  });
}

function openExpandModal() {
  const modal = $('modal-expand');
  const data = state.mediaResult;
  if (!modal || !data) return;

  const img = $('expand-img');
  const vid = $('expand-video');
  if (data.media_type === 'video') {
    if (img) img.hidden = true;
    if (vid) {
      vid.hidden = false;
      if (state.mediaObjectUrl) {
        vid.src = state.mediaObjectUrl;
        vid.currentTime = $('preview-video')?.currentTime || 0;
      } else {
        vid.removeAttribute('src');
        vid.load();
      }
      vid.onloadeddata = () => drawCurrentOverlay();
    }
  } else {
    if (vid) vid.hidden = true;
    if (img) {
      img.hidden = false;
      if (state.mediaObjectUrl) {
        img.src = state.mediaObjectUrl;
      } else {
        img.removeAttribute('src');
      }
      img.onload = () => drawCurrentOverlay();
    }
  }
  modal.showModal();
  requestAnimationFrame(() => drawCurrentOverlay());
}

function openCropModal(label, mediaEl, roi) {
  const modal = $('modal-crop');
  const canvas = $('crop-zoom-canvas');
  const title = $('crop-zoom-title');
  if (!modal || !canvas || !mediaEl) return;
  if (title) title.textContent = label;

  const ctx = canvas.getContext('2d');
  if (ctx) {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    try {
      ctx.drawImage(mediaEl, roi.sx, roi.sy, roi.sw, roi.sh, 0, 0, canvas.width, canvas.height);
    } catch {
      // ignore
    }
  }
  modal.showModal();
}

function openEvidenceModal() {
  const modal = $('modal-evidence');
  const body = $('evidence-body');
  const ev = state.mediaResult?.evidence;
  if (!modal || !body) return;

  const refs = Array.isArray(ev?.references) ? ev.references : [];
  const disclaimer = pickLang(ev?.disclaimer_zh, ev?.disclaimer_en, state.lang);

  body.innerHTML = `
    <div class="evidence-list">
      ${refs
        .map(
          (r) => `
          <div class="evidence-item">
            <a href="${escapeHtml(r.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(r.title)}</a>
            <p>${escapeHtml(pickLang(r.summary_zh, r.summary_en, state.lang))}</p>
          </div>
        `
        )
        .join('')}
    </div>
    ${disclaimer ? `<div class="evidence-disclaimer">${escapeHtml(disclaimer)}</div>` : ''}
  `;
  modal.showModal();
}

function wireVoiceoverButton(btnId, eqId, getTextPair) {
  const btn = $(btnId);
  const eq = $(eqId);
  if (!btn) return;
  btn.onclick = () => {
    if (isVoiceSpeaking()) {
      stopVoiceover();
      return;
    }
    const pair = getTextPair();
    if (!pair) return;
    const { text, bcp47 } = pickVoiceLang(pair.zh, pair.en, state.lang);
    speakVoiceover(text, bcp47, {
      onStart: () => {
        btn.textContent = t('btn_stop_voice', state.lang);
        btn.classList.add('speaking');
        if (eq) eq.classList.add('active');
        drawCurrentOverlay();
      },
      onEnd: () => {
        btn.textContent = t('btn_play_voice', state.lang);
        btn.classList.remove('speaking');
        if (eq) eq.classList.remove('active');
        drawCurrentOverlay();
      }
    });
  };
}

function bindEvents() {
  // Nav tabs
  document.querySelectorAll('.nav-tab').forEach((btn) => {
    btn.onclick = () => switchTab(btn.dataset.tab);
  });

  // Language switcher
  document.querySelectorAll('.lang-btn').forEach((btn) => {
    btn.onclick = () => {
      state.lang = btn.dataset.lang;
      setStoredLang(state.lang);
      applyAppearance();
      fetchHealth();
      renderSampleGallery($('sample-gallery'));
      renderAudioSampleChips($('audio-sample-chips'));
      if (state.mediaResult) renderExpressionResult();
      if (state.audioResult) renderAudioResult();
      if (state.tab === 'saved') renderSavedLibrary();
    };
  });

  // Look & Theme toggles
  const lookBtn = $('btn-look');
  if (lookBtn) {
    lookBtn.onclick = () => {
      state.look = state.look === 'pro' ? 'cute' : 'pro';
      setStoredLook(state.look);
      applyAppearance();
    };
  }
  const themeBtn = $('btn-theme');
  if (themeBtn) {
    themeBtn.onclick = () => {
      state.theme = state.theme === 'dark' ? 'light' : 'dark';
      setStoredTheme(state.theme);
      applyAppearance();
    };
  }

  // Help modal
  const helpBtn = $('btn-help');
  if (helpBtn) helpBtn.onclick = () => $('modal-help')?.showModal();

  // Global upload & dropzone inputs
  const fileInput = $('global-file-input');
  const audioInput = $('audio-file-input');

  $('btn-top-upload').onclick = () => fileInput?.click();
  $('btn-pick-media').onclick = () => fileInput?.click();
  $('btn-pick-audio').onclick = () => audioInput?.click();
  $('btn-audio-upload').onclick = () => audioInput?.click();

  if (fileInput) {
    fileInput.onchange = (e) => {
      const f = e.target.files?.[0];
      e.target.value = '';
      if (f) handleIncomingFile(f, { preferAudio: state.tab === 'audio' });
    };
  }
  if (audioInput) {
    audioInput.onchange = (e) => {
      const f = e.target.files?.[0];
      e.target.value = '';
      if (f) analyzeAudioFile(f);
    };
  }

  // Drag-and-drop wiring
  const wireDrop = (el, preferAudio) => {
    if (!el) return;
    el.addEventListener('dragover', (e) => {
      e.preventDefault();
      el.classList.add('dragover');
    });
    el.addEventListener('dragleave', () => el.classList.remove('dragover'));
    el.addEventListener('drop', (e) => {
      e.preventDefault();
      el.classList.remove('dragover');
      const f = e.dataTransfer?.files?.[0];
      if (f) handleIncomingFile(f, { preferAudio });
    });
  };
  wireDrop($('dropzone'), false);
  wireDrop($('audio-dropzone'), true);

  // Expression controls
  const lblToggle = $('toggle-labels');
  if (lblToggle) {
    lblToggle.onchange = () => {
      state.showLabels = lblToggle.checked;
      const bubble = $('speech-bubble');
      if (bubble) bubble.hidden = !state.showLabels || !bubble.textContent;
      drawCurrentOverlay();
    };
  }

  const spSel = $('species-select');
  if (spSel) {
    spSel.onchange = () => {
      const val = spSel.value || 'auto';
      state.speciesOverride = val;
      if (state.mediaFile) {
        analyzeMediaFile(state.mediaFile, val);
      }
    };
  }

  $('btn-expand').onclick = openExpandModal;
  $('btn-snapshot').onclick = downloadSnapshotJpeg;
  $('btn-save').onclick = saveCurrentExpression;
  $('btn-export-json').onclick = () => exportReport('json', { includeMedia: true, includeAudio: true });
  $('btn-export-md').onclick = () => exportReport('md', { includeMedia: true, includeAudio: true });
  $('btn-new-file').onclick = () => {
    stopVoiceover();
    const vid = $('preview-video');
    if (vid) vid.pause();
    state.mediaResult = null;
    state.mediaFile = null;
    state.speciesOverride = 'auto';
    if (spSel) spSel.value = 'auto';
    $('workspace-expression').hidden = true;
    $('start').hidden = false;
  };

  $('btn-apply-context').onclick = applyWitnessContext;
  $('btn-view-evidence').onclick = openEvidenceModal;

  // Voiceover buttons
  wireVoiceoverButton('btn-voiceover', 'voice-eq', () => {
    const f = getCurrentFrame();
    return f ? { zh: f.voice_zh, en: f.voice_en } : null;
  });
  wireVoiceoverButton('btn-audio-voiceover', 'audio-voice-eq', () => {
    const a = state.audioResult;
    return a ? { zh: a.voice_zh, en: a.voice_en } : null;
  });

  // Video timeline controls
  $('btn-video-play').onclick = () => {
    const vid = $('preview-video');
    if (!vid) return;
    if (vid.paused) {
      const p = vid.play();
      if (p && typeof p.catch === 'function') p.catch(() => {});
    } else {
      vid.pause();
    }
    updateVideoPlayButton();
  };
  $('btn-video-mute').onclick = () => {
    const vid = $('preview-video');
    if (!vid) return;
    vid.muted = !vid.muted;
    $('btn-video-mute').textContent = vid.muted ? '🔇' : '🔊';
  };
  $('video-seek').oninput = (e) => {
    const vid = $('preview-video');
    const dur = Number(state.mediaResult?.duration) || vid?.duration || 0;
    if (!dur) return;
    const tSec = (Number(e.target.value) / 100) * dur;
    if (vid) vid.currentTime = tSec;
    syncVideoFrameToTime(tSec);
  };

  // Cat audio studio controls
  bindAudioVizSeek(
    $('audio-viz-canvas'),
    () => state.audioResult?.duration || 0,
    (sec) => seekAudioStudio(sec)
  );
  $('btn-audio-save').onclick = saveCurrentAudio;
  $('btn-audio-export-json').onclick = () => exportReport('json', { includeMedia: false, includeAudio: true });
  $('btn-audio-export-md').onclick = () => exportReport('md', { includeMedia: false, includeAudio: true });

  // Saved library
  $('btn-clear-saved').onclick = async () => {
    await clearAllShots();
    renderSavedLibrary();
  };

  // Dialog close buttons
  document.querySelectorAll('dialog .modal-close').forEach((btn) => {
    btn.onclick = () => {
      const dlg = btn.closest('dialog');
      if (dlg?.id === 'modal-expand') {
        const ev = $('expand-video');
        if (ev) ev.pause();
      }
      dlg?.close();
    };
  });

  window.addEventListener('resize', () => {
    if (state.tab === 'expression' && state.mediaResult) drawCurrentOverlay();
    if (state.tab === 'audio' && state.audioResult) drawAudioViz();
  });
}

async function init() {
  applyAppearance();
  bindEvents();
  switchTab('expression');
  await Promise.all([fetchHealth(), fetchSamples()]);
}

init();
