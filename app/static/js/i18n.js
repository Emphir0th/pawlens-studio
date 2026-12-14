const LANG_KEY = 'pawlens_lang';

export const DICT = {
  brand_title: { zh: 'PawLens Studio', en: 'PawLens Studio', bi: 'PawLens Studio' },
  brand_sub: {
    zh: '多模态宠物表情与猫叫声解析工作台',
    en: 'Pet Expression & Feline Bioacoustic Studio',
    bi: '宠物神态 · 猫语声学工作台'
  },
  tab_expression: { zh: '表情解读', en: 'Expression', bi: '表情解读 · Expression' },
  tab_audio: { zh: '猫叫声解读', en: 'Cat Audio', bi: '猫叫声解读 · Cat Audio' },
  tab_saved: { zh: '我的收藏', en: 'Saved', bi: '我的收藏 · Saved' },
  lang_bi: { zh: '双语', en: 'Bi', bi: '双语 Bi' },
  lang_zh: { zh: '中文', en: '中文', bi: '中文' },
  lang_en: { zh: 'EN', en: 'English', bi: 'English' },
  look_pro: { zh: '专业 Pro', en: 'Pro', bi: '专业 Pro' },
  look_cute: { zh: '可爱 Cute', en: 'Cute', bi: '可爱 Cute' },
  theme_dark: { zh: '深色 Dark', en: 'Dark', bi: '深色 Dark' },
  theme_light: { zh: '浅色 Light', en: 'Light', bi: '浅色 Light' },
  btn_upload: { zh: '上传媒体', en: 'Upload', bi: '上传 · Upload' },
  btn_help: { zh: '使用说明', en: 'Help', bi: '说明 · Help' },
  btn_credits: { zh: '技术致谢', en: 'Credits', bi: '致谢 · Credits' },
  ai_checking: { zh: '引擎检测中...', en: 'Checking AI...', bi: '引擎检测中 · Checking...' },
  ai_local: { zh: '本地 CV+DSP', en: 'Local CV+DSP', bi: '本地 CV+DSP' },
  ai_ollama: { zh: 'Ollama 本地大模型', en: 'Ollama Local LLM', bi: 'Ollama 协同' },
  ai_openai: { zh: 'Cloud VLM', en: 'Cloud VLM', bi: 'Cloud VLM' },

  hero_badge: {
    zh: '零冷启动 · 本地优先 CV + 生物声学 DSP',
    en: 'Zero Cold-Start · Local-First CV + Bioacoustic DSP',
    bi: '零冷启动 · Local-First CV + Feline Bioacoustics'
  },
  hero_title: {
    zh: '读懂毛孩子的微表情与每一声猫叫',
    en: 'Decode Pet Micro-Expressions & Every Cat Vocalization',
    bi: '读懂微表情与每一声猫叫 · Decode Every Look & Meow'
  },
  hero_desc: {
    zh: '支持猫狗照片与视频的 10 关键点神态解析、情绪效价象限、实时猫叫声频谱与基频 F0 声学分类，以及可播放 AI 拟声配音。',
    en: '10-landmark facial geometry, valence-arousal telemetry, STFT spectrogram & F0 feline vocalization decoding, plus playable AI voiceover.',
    bi: '10 关键点神态分析 · Valence×Arousal 象限 · STFT 语谱与 F0 猫语解析 · Web Speech AI 拟声配音。'
  },
  drop_title: {
    zh: '拖放猫狗照片、视频或猫叫声文件到此处',
    en: 'Drop pet photo, video, or cat audio here',
    bi: '拖放照片 / 视频 / 猫叫声到此处 · Drop media here'
  },
  drop_sub: {
    zh: '照片 JPG/PNG/WebP/AVIF/HEIC · 视频 MP4/MOV/WebM/AVI/MKV (≤60s) · 音频 WAV/MP3/OGG/M4A/FLAC (≤120s)',
    en: 'Photos JPG/PNG/WebP/AVIF/HEIC · Video MP4/MOV/WebM/AVI/MKV (≤60s) · Audio WAV/MP3/OGG/M4A/FLAC (≤120s)',
    bi: 'Photo JPG/PNG/WebP/HEIC · Video ≤60s · Audio WAV/MP3/OGG/M4A/FLAC ≤120s'
  },
  drop_pick_media: { zh: '选择照片 / 视频', en: 'Choose Photo / Video', bi: '选择照片/视频 · Photo/Video' },
  drop_pick_audio: { zh: '选择猫叫声 / 视频提音', en: 'Choose Cat Audio / Video', bi: '选择猫叫声 · Cat Audio' },

  samples_title: { zh: '内置精选示例 · 一键体验', en: 'Built-in Sample Gallery · 1-Click Demo', bi: '一键演示示例 · 1-Click Sample Gallery' },
  samples_sub: {
    zh: '无需自备素材，点击任意猫狗照片、带音轨视频或独立猫叫声立即测试完整管线。',
    en: 'Click any cat/dog photo, muxed video, or feline vocalization clip to inspect the full pipeline instantly.',
    bi: '点击任意示例立即运行完整 CV / 生物声学管线 · Click any sample to run immediately.'
  },
  samples_loading: { zh: '正在加载内置示例...', en: 'Loading built-in samples...', bi: '加载示例中 · Loading samples...' },
  samples_empty: { zh: '暂无示例素材，请直接上传文件。', en: 'No samples returned; upload any file above.', bi: '暂无示例，请上传文件 · Upload a file above.' },

  // Expression controls
  lbl_labels: { zh: '标注图层', en: 'Labels', bi: '标注 · Labels' },
  lbl_species: { zh: '物种校准', en: 'Species', bi: '物种 · Species' },
  species_auto: { zh: '自动识别', en: 'Auto', bi: '自动 Auto' },
  species_cat: { zh: '猫 Cat', en: 'Cat', bi: '猫 Cat' },
  species_dog: { zh: '狗 Dog', en: 'Dog', bi: '狗 Dog' },
  btn_expand: { zh: '放大查看', en: 'Expand', bi: '放大 · Expand' },
  btn_snapshot: { zh: '导出标注图', en: 'Download JPEG', bi: '导出图 · JPEG' },
  btn_save: { zh: '收藏结果', en: 'Save', bi: '收藏 · Save' },
  btn_export_json: { zh: '导出 JSON', en: 'Export JSON', bi: 'JSON 报告' },
  btn_export_md: { zh: '导出 Markdown', en: 'Export MD', bi: 'MD 报告' },
  btn_back_home: { zh: '换个文件', en: 'New File', bi: '换文件 · New' },

  // Panel sections
  sec_voiceover: { zh: 'AI 拟声配音', en: 'AI Voiceover', bi: 'AI 配音 · Voiceover' },
  btn_play_voice: { zh: '播放拟声', en: 'Play Voice', bi: '播放 · Speak' },
  btn_stop_voice: { zh: '停止播放', en: 'Stop', bi: '停止 · Stop' },
  sec_observations: { zh: '视觉观察依据', en: 'Visual Observations', bi: '观察依据 · Observations' },
  sec_meaning: { zh: '社交语义解读', en: 'Social Meaning', bi: '社交语义 · Meaning' },
  sec_reply: { zh: '建议主人回应', en: 'Suggested Owner Response', bi: '建议回应 · Owner Reply' },
  sec_context: { zh: '场景校准与行为学证据', en: 'Witness Context & Ethology', bi: '场景校准与文献 · Context & Evidence' },
  ctx_label: { zh: '补充现场情境：', en: 'Witness Context:', bi: '现场情境 · Context:' },
  btn_apply_ctx: { zh: '重新推演', en: 'Apply Context', bi: '校准推演 · Apply' },
  btn_view_evidence: { zh: '查看行为学文献', en: 'Ethology References', bi: '行为学依据 · Citations' },
  sec_instruments: { zh: '专业姿态与情绪仪表盘', en: 'Pro Kinematics & Affect Instruments', bi: '专业仪表盘 · Pro Instruments' },
  inst_tilt: { zh: '头部倾角 Head Tilt', en: 'Head Tilt Dial', bi: '头倾角 · Head Tilt' },
  inst_va: { zh: '效价 × 唤醒度象限', en: 'Valence × Arousal', bi: '效价×唤醒度 · V×A' },
  inst_cues: { zh: '线索权重分布', en: 'Cue Weights', bi: '线索权重 · Cues' },
  inst_crops: { zh: '眼耳局部特写 (点击放大)', en: 'Eye & Ear Live Crops (Click to zoom)', bi: '眼耳特写 · Crops' },

  // Timeline & embedded cat audio
  tl_keyframes: { zh: '关键帧切换点', en: 'Keyframes', bi: '关键帧 · Keyframes' },
  tl_events: { zh: '情绪阶段时间线', en: 'Mood Segments', bi: '情绪阶段 · Segments' },
  tl_wave: { zh: '音轨 RMS 能量包络', en: 'Audio RMS Envelope', bi: '音轨包络 · RMS' },
  emb_audio_title: { zh: '检测到视频伴随猫叫声轨', en: 'Cat Vocalization Track Detected in Video', bi: '视频伴随猫叫声轨 · Cat Audio Track' },
  emb_audio_btn: { zh: '在猫叫声工作台打开完整语谱图 →', en: 'Open Full Spectrogram in Cat Audio →', bi: '查看完整语谱与 F0 →' },
  emb_no_audio: { zh: '该视频无音轨（静默视频）', en: 'No audio stream detected in this video', bi: '无音轨 · No Audio Track' },
  emb_non_feline: { zh: '检测到非猫科伴音（如犬吠/环境音），已跳过猫语误判', en: 'Non-feline audio stream detected; feline classifier guarded', bi: '非猫科伴音 · Non-Feline Guard' },

  // Cat Audio Studio
  audio_hero_title: { zh: '猫猫的叫声解读 · 生物声学分析室', en: 'Cat Vocalization Studio · Bioacoustic Analyzer', bi: '猫叫声解读 · Cat Vocalization Studio' },
  audio_hero_sub: {
    zh: '上传独立猫叫音频，或直接拖入猫咪视频自动提取音轨。计算 STFT 语谱图、基频 F0 轮廓、谐噪比 HNR 与 20-55Hz 呼噜调制能量。',
    en: 'Upload standalone cat audio or drop a cat video for server-side track extraction, STFT spectrogram, F0 contour, HNR & purr modulation DSP.',
    bi: '支持独立音频与视频自动抽音 · STFT 语谱 · F0 基频 · HNR · 20-55Hz 呼噜调制解析'
  },
  audio_viz_title: { zh: '交互式声学可视化 (波形 + STFT 语谱热图 + F0 音高线)', en: 'Interactive Waveform + STFT Spectrogram + F0 Pitch Contour', bi: '波形 · STFT 语谱热图 · F0 轮廓' },
  audio_segments_title: { zh: '检测到的发声片段 (点击跳转)', en: 'Detected Vocal Bursts (Click to seek)', bi: '发声片段 · Vocal Bursts' },
  audio_telemetry_title: { zh: '声学遥测指标', en: 'Acoustic Telemetry', bi: '声学遥测 · Telemetry' },
  audio_cues_title: { zh: '声学与行为学线索', en: 'Supporting Acoustic & Behavioral Cues', bi: '声学线索 · Acoustic Cues' },
  audio_intent_title: { zh: '推断情绪与诉求意图', en: 'Inferred Mood & Intent', bi: '情绪与意图 · Mood & Intent' },
  audio_sample_chips: { zh: '快速猫声样本：', en: 'Quick Cat Audio Samples:', bi: '快速样本 · Samples:' },

  // Saved library
  saved_title: { zh: '我的收藏快照与声学卡片', en: 'Saved Expression Snapshots & Audio Cards', bi: '我的收藏 · Saved Library' },
  saved_clear: { zh: '清空全部', en: 'Clear All', bi: '清空 · Clear' },
  saved_empty: {
    zh: '还没有收藏记录。在表情解读或猫叫声页面点击「收藏」即可离线保存于浏览器 IndexedDB。',
    en: 'No saved items yet. Click Save in Expression or Cat Audio studio to store locally in IndexedDB.',
    bi: '暂无收藏，点击「收藏」即可保存至本地 IndexedDB · Empty library.'
  },
  btn_reopen: { zh: '重新打开', en: 'Re-open', bi: '查看 · Open' },
  btn_delete: { zh: '删除', en: 'Delete', bi: '删除' },

  // Degradation & states
  unclear_title: { zh: '画面主体不清晰或面朝侧方', en: 'Subject Unclear or Face Occluded', bi: '主体不清晰 · Subject Unclear' },
  analyzing_media: { zh: '正在抽帧解析神态与音轨...', en: 'Analyzing expression landmarks & audio...', bi: '解析中 · Analyzing media...' },
  analyzing_audio: { zh: '正在通过 FFmpeg 抽取并分析猫叫声频谱...', en: 'Extracting PCM & analyzing feline acoustics...', bi: '声学解析中 · Analyzing audio...' },
  toast_saved: { zh: '已保存到本地收藏库', en: 'Saved to IndexedDB library', bi: '已收藏 · Saved' },
  toast_quota: { zh: '浏览器存储空间已满，请删除旧收藏后再试', en: 'Browser storage quota exceeded; delete old items first', bi: '存储空间已满 · Quota Exceeded' },
  toast_copied: { zh: '报告已生成下载', en: 'Report downloaded', bi: '报告已下载 · Downloaded' },
  modal_close: { zh: '关闭', en: 'Close', bi: '关闭 · Close' }
};

export function getStoredLang() {
  try {
    const v = localStorage.getItem(LANG_KEY);
    if (v === 'bi' || v === 'zh' || v === 'en') return v;
  } catch {
    // ignore storage errors
  }
  return 'bi';
}

export function setStoredLang(lang) {
  try {
    localStorage.setItem(LANG_KEY, lang);
  } catch {
    // ignore storage errors
  }
}

export function t(key, lang = 'bi') {
  const entry = DICT[key];
  if (!entry) return key;
  return entry[lang] || entry.bi || entry.zh || entry.en || key;
}

export function pickLang(zh, en, lang = 'bi') {
  const z = (zh || '').trim();
  const e = (en || '').trim();
  if (lang === 'zh') return z || e;
  if (lang === 'en') return e || z;
  if (z && e && z !== e) return `${z} · ${e}`;
  return z || e;
}

export function pickVoiceLang(zh, en, lang = 'bi') {
  const z = (zh || '').trim();
  const e = (en || '').trim();
  if (lang === 'en') return { text: e || z, bcp47: 'en-US' };
  return { text: z || e, bcp47: 'zh-CN' };
}

export function applyDomTranslations(root = document, lang = 'bi') {
  const els = root.querySelectorAll('[data-i18n]');
  for (const el of els) {
    const key = el.getAttribute('data-i18n');
    if (key) {
      el.textContent = t(key, lang);
    }
  }
  const titles = root.querySelectorAll('[data-i18n-title]');
  for (const el of titles) {
    const key = el.getAttribute('data-i18n-title');
    if (key) {
      el.setAttribute('title', t(key, lang));
    }
  }
}
