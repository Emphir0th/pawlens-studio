export const MOOD_COLORS = {
  relaxed_content: '#4ade80',
  relaxed_happy: '#4ade80',
  slow_blink_affection: '#a78bfa',
  affectionate_soft: '#f472b6',
  curious_alert: '#38bdf8',
  head_tilt_puzzled: '#60a5fa',
  curious_head_tilt: '#60a5fa',
  playful_stalking: '#fbbf24',
  playful_panting: '#fbbf24',
  attentive_listening: '#22d3ee',
  attentive_engaged: '#38bdf8',
  excited_social: '#34d399',
  anxious_vigilant: '#f97316',
  anxious_appeasing: '#fb923c',
  alert_guarding: '#f59e0b',
  irritated_defensive: '#ef4444',
  sleepy_calm: '#8b5cf6',
  unclear: '#94a3b8'
};

export const VOCAL_COLORS = {
  meow_solicitation: '#38bdf8',
  purr: '#34d399',
  trill_chirp: '#a78bfa',
  chatter: '#fbbf24',
  yowl_howl: '#f97316',
  hiss_spit: '#ef4444',
  growl: '#f43f5e',
  unclear_vocalization: '#94a3b8',
  silence_ambient: '#64748b',
  no_audio_track: '#64748b'
};

export function moodColor(mood) {
  return MOOD_COLORS[String(mood || '').toLowerCase()] || '#38bdf8';
}

export function vocalColor(cls) {
  return VOCAL_COLORS[String(cls || '').toLowerCase()] || '#38bdf8';
}

export function cueIconSvg(iconName = 'spark') {
  const map = {
    ear: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 19c0-5 2-14 6-14 3.5 0 6 4 6 9 0 3.2-1.8 5-4.5 5-2 0-3-1.2-3-2.6 0-1.6 1.2-2.9 2.7-2.9"/></svg>',
    eye: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6-10-6-10-6z"/><circle cx="12" cy="12" r="2.8"/></svg>',
    tilt: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v3m0 12v3M4.5 7.5l15 9"/><circle cx="12" cy="12" r="7"/></svg>',
    mouth: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 13c2.5 3.5 11.5 3.5 14 0"/><path d="M8 10h8"/></svg>',
    motion: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 12h4l3-7 4 14 3-7h4"/></svg>',
    wave: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 12v0m4-4v8m4-12v16m4-12v8m4-4v0"/></svg>',
    spark: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l2.2 5.8L20 11l-5.8 2.2L12 19l-2.2-5.8L4 11l5.8-2.2z"/></svg>'
  };
  return map[iconName] || map.spark;
}

export function audioSampleSvg(kind = 'cat') {
  const accent = kind === 'dog' ? '#fb923c' : '#38bdf8';
  return `<svg viewBox="0 0 160 100" fill="none" xmlns="http://www.w3.org/2000/svg" class="sample-svg-art">
    <rect width="160" height="100" rx="12" fill="rgba(15,23,42,0.55)"/>
    <g stroke="${accent}" stroke-width="3" stroke-linecap="round">
      <line x1="20" y1="50" x2="20" y2="50"/>
      <line x1="30" y1="36" x2="30" y2="64"/>
      <line x1="40" y1="24" x2="40" y2="76"/>
      <line x1="50" y1="32" x2="50" y2="68"/>
      <line x1="60" y1="18" x2="60" y2="82"/>
      <line x1="70" y1="28" x2="70" y2="72"/>
      <line x1="80" y1="14" x2="80" y2="86"/>
      <line x1="90" y1="26" x2="90" y2="74"/>
      <line x1="100" y1="20" x2="100" y2="80"/>
      <line x1="110" y1="34" x2="110" y2="66"/>
      <line x1="120" y1="25" x2="120" y2="75"/>
      <line x1="130" y1="38" x2="130" y2="62"/>
      <line x1="140" y1="45" x2="140" y2="55"/>
    </g>
  </svg>`;
}

export function portrait(mood = 'interest', species = 'cat') {
  const color = moodColor(mood);
  const isDog = species === 'dog';
  const m = String(mood || '').toLowerCase();
  const relaxed = ['relaxed_content', 'relaxed_happy', 'slow_blink_affection', 'affectionate_soft', 'sleepy_calm'].includes(m);
  const alert = ['anxious_vigilant', 'anxious_appeasing', 'alert_guarding', 'irritated_defensive', 'hiss_spit'].includes(m);

  const eyeSvg = relaxed
    ? `<path d="M23 36q3.5 3 7 0" stroke="#0f172a" stroke-width="2.4" stroke-linecap="round"/>
       <path d="M34 36q3.5 3 7 0" stroke="#0f172a" stroke-width="2.4" stroke-linecap="round"/>`
    : alert
      ? `<circle cx="26.5" cy="35" r="3.6" fill="#0f172a"/><circle cx="27.4" cy="34" r="1.2" fill="#fff"/>
         <circle cx="37.5" cy="35" r="3.6" fill="#0f172a"/><circle cx="38.4" cy="34" r="1.2" fill="#fff"/>`
      : `<circle cx="26.5" cy="35.5" r="2.9" fill="#0f172a"/><circle cx="27.3" cy="34.6" r="1" fill="#fff"/>
         <circle cx="37.5" cy="35.5" r="2.9" fill="#0f172a"/><circle cx="38.3" cy="34.6" r="1" fill="#fff"/>`;

  const earsSvg = isDog
    ? `<path d="M16 25c-4 2-6 11-3 15 2 2 5 0 6-4l1-9z" fill="${color}" opacity="0.88"/>
       <path d="M48 25c4 2 6 11 3 15-2 2-5 0-6-4l-1-9z" fill="${color}" opacity="0.88"/>`
    : `<path d="M17 15l4 13 9-6z" fill="${color}" opacity="0.9"/>
       <path d="M47 15l-4 13-9-6z" fill="${color}" opacity="0.9"/>`;

  const mouthSvg = alert
    ? `<ellipse cx="32" cy="45" rx="3.2" ry="2.2" fill="#0f172a"/>`
    : `<path d="M27.5 43.5c1.5 1.8 3.2 1.8 4.5 0 1.3 1.8 3 1.8 4.5 0" stroke="#0f172a" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>`;

  return `<svg viewBox="0 0 64 64" fill="none" xmlns="http://www.w3.org/2000/svg" class="mood-portrait-svg">
    <circle cx="32" cy="32" r="29" fill="${color}" fill-opacity="0.16" stroke="${color}" stroke-width="2"/>
    ${earsSvg}
    <ellipse cx="32" cy="37" rx="16.5" ry="14.5" fill="#f8fafc"/>
    ${eyeSvg}
    <ellipse cx="32" cy="40.5" rx="2.4" ry="1.7" fill="#fb7185"/>
    ${mouthSvg}
  </svg>`;
}
