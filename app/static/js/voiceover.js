let activeTimer = null;
let isSpeakingFlag = false;
let currentOnEnd = null;

export function isVoiceSpeaking() {
  return isSpeakingFlag;
}

export function stopVoiceover() {
  if (activeTimer) {
    clearTimeout(activeTimer);
    activeTimer = null;
  }
  isSpeakingFlag = false;
  try {
    if (typeof window !== 'undefined' && 'speechSynthesis' in window && window.speechSynthesis) {
      window.speechSynthesis.cancel();
    }
  } catch {
    // Ignore headless Chrome synthesis errors
  }
  if (typeof currentOnEnd === 'function') {
    const cb = currentOnEnd;
    currentOnEnd = null;
    cb();
  }
}

export function speakVoiceover(text, bcp47 = 'zh-CN', { onStart, onEnd } = {}) {
  stopVoiceover();

  const clean = String(text || '').trim();
  if (!clean) {
    if (typeof onEnd === 'function') onEnd();
    return { mode: 'empty' };
  }

  isSpeakingFlag = true;
  currentOnEnd = onEnd || null;
  if (typeof onStart === 'function') onStart();

  const fallbackDurationMs = Math.min(6000, Math.max(1800, clean.length * 110));

  const finish = () => {
    if (!isSpeakingFlag) return;
    isSpeakingFlag = false;
    if (activeTimer) {
      clearTimeout(activeTimer);
      activeTimer = null;
    }
    const cb = currentOnEnd;
    currentOnEnd = null;
    if (typeof cb === 'function') cb();
  };

  // Guarded Web Speech API invocation: headless browsers often have empty getVoices()
  // or fire synthesis-failed / audio-hardware errors without throwing synchronously.
  try {
    const synth = typeof window !== 'undefined' ? window.speechSynthesis : null;
    const Utterance = typeof window !== 'undefined' ? window.SpeechSynthesisUtterance : null;
    if (synth && Utterance) {
      const voices = typeof synth.getVoices === 'function' ? synth.getVoices() : [];
      if (Array.isArray(voices) && voices.length > 0) {
        const utter = new Utterance(clean);
        utter.lang = bcp47;
        utter.rate = 1.0;
        utter.pitch = 1.08;
        const matched = voices.find((v) => v.lang && v.lang.toLowerCase().startsWith(bcp47.slice(0, 2).toLowerCase()));
        if (matched) utter.voice = matched;

        utter.onend = () => finish();
        utter.onerror = () => {
          // Silently degrade to timed visual caption animation
        };
        synth.cancel();
        synth.speak(utter);
        activeTimer = setTimeout(finish, fallbackDurationMs + 2500);
        return { mode: 'speechSynthesis' };
      }
    }
  } catch {
    // Fallback cleanly to timed visual animation
  }

  activeTimer = setTimeout(finish, fallbackDurationMs);
  return { mode: 'visual_fallback' };
}
