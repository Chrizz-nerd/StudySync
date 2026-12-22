/* ==========================================================================
   StudySync MASTER INTERACTIVE ENGINE (FASTAPI BACKEND INTEGRATION)
   ========================================================================== */

// Global State
const state = {
  slidesList: [],
  currentSlideId: 1,
  chatHistory: [],
  activePersona: 'Intermediate', // default persona select
  isPollingProgress: false,
  quizHistory: new Map()
};

document.addEventListener('DOMContentLoaded', () => {
  const uploadState = document.getElementById('upload-state');
  if (uploadState) {
    initWorkspace();
  }
});

/* ==========================================================================
   1. Initial Workspace Scanner & URL Router
   ========================================================================== */
function initWorkspace() {
  // Some browsers send hard-refresh shortcuts to the page before reloading.
  window.addEventListener('keydown', event => {
    if (event.shiftKey && !event.altKey &&
        (event.key === 'F5' || ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'r'))) {
      event.preventDefault();
      location.replace('/');
    }
  });
  const urlParams = new URLSearchParams(window.location.search);
  const skipUpload = urlParams.get('skipUpload') === 'true';
  setupUploadArea(skipUpload);
  setupProgressLink();
  if (skipUpload) {
    showProgressPanel();
    pollGenerationProgress(undefined, urlParams.get('view') === 'progress');
  }
  
  setupDoubtSolver();
  setupQuizModal();
  setupSidebarActions();
  setupWorkspaceLayout();
  setupNotesPanel();
  setupResourcesDropdown();
  setupPlayerControls();
  setupWorkspaceSettings();
  
  // Sidebar reset button
  const resetBtn = document.getElementById('sidebar-reset-btn');
  if (resetBtn) {
    resetBtn.addEventListener('click', () => {
      location.href = '/static/workspace.html';
    });
  }
}

function setupWorkspaceSettings() {
  const video = media();
  const volume = document.getElementById('lesson-volume');
  const mute = document.getElementById('mute-lesson');
  const level = document.getElementById('volume-level');
  function remember(key, value) {
    try { localStorage.setItem('studysync.' + key, value); } catch { /* Session only. */ }
  }
  for (const option of document.querySelectorAll('#workspace-settings input[name="theme"]')) {
    option.checked = document.documentElement.classList.contains(option.value);
    option.onchange = () => {
      document.documentElement.className = option.value;
      remember('theme', option.value);
    };
  }
  let lastVolume = 100;
  let muted = false;
  try {
    const saved = Number(localStorage.getItem('studysync.volume'));
    if (saved > 0 && saved <= 100) lastVolume = saved;
    muted = localStorage.getItem('studysync.muted') === 'true';
  } catch { /* Keep defaults. */ }
  function applyVolume() {
    video.volume = lastVolume / 100;
    video.muted = muted;
    volume.value = muted ? 0 : lastVolume;
    level.value = volume.value + '%';
    volume.setAttribute('aria-valuetext', level.value);
    mute.setAttribute('aria-label', muted ? 'Unmute lesson' : 'Mute lesson');
    mute.querySelector('use').setAttribute('href', '/static/workspace-icons.svg?v=prefs1#' + (muted ? 'muted' : 'volume'));
  }
  volume.oninput = () => {
    muted = volume.valueAsNumber === 0;
    if (!muted) lastVolume = volume.valueAsNumber;
    remember('volume', lastVolume);
    remember('muted', muted);
    applyVolume();
  };
  mute.onclick = () => {
    muted = !muted;
    remember('muted', muted);
    applyVolume();
  };
  applyVolume();
}

function setupProgressLink() {
  const link = document.getElementById('progress-link');
  const upload = document.getElementById('upload-state');
  const player = document.getElementById('active-session');
  link.addEventListener('click', event => {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    // Never navigate away from a pending upload or duplicate its status poll.
    if (document.getElementById('drop-zone').hasAttribute('aria-busy')) {
      event.preventDefault();
      document.getElementById('upload-progress-container').focus();
    } else if (!player.classList.contains('hidden')) {
      // Reuse the prepared lesson and keep the playback position and chat.
      event.preventDefault();
      media().pause();
      togglePanel('notes-panel', 'notes-card', false);
      history.replaceState(null, '', link.href);
      player.classList.add('hidden');
      upload.classList.remove('hidden');
      upload.style.opacity = '';
      upload.style.transform = '';
      showProgressPanel();
      showFinishedProgress(state.slidesList.length, () => {
        history.replaceState(null, '', '/static/workspace.html?skipUpload=true');
        resetUploadPrompt();
        upload.classList.add('hidden');
        player.classList.remove('hidden');
        document.getElementById('play-pause-btn').focus();
      });
    }
  });
}

function showProgressPanel() {
  const zone = document.getElementById('drop-zone');
  zone.setAttribute('aria-busy','true');
  zone.classList.add('hidden');
  document.getElementById('progress-link').setAttribute('aria-current', 'page');
  document.getElementById('resume-deck').classList.add('hidden');
  document.getElementById('retry-deck').hidden = true;
  document.getElementById('upload-progress-container').classList.remove('hidden');
  document.getElementById('load-bar-1').style.width = '100%';
  document.getElementById('load-val-1').textContent = '100%';
}

function showFinishedProgress(total, openLesson) {
  const label = document.getElementById('upload-status-label');
  label.parentElement.classList.remove('animate-pulse');
  label.textContent = 'Your lesson is ready';
  document.getElementById('upload-eta').textContent = total === 1 ? '1 slide processed.' : 'All ' + total + ' slides processed.';
  const open = document.getElementById('open-lesson');
  open.hidden = false;
  open.onclick = openLesson;
  open.focus();
}

/* ==========================================================================
   2. Toast Notification System
   ========================================================================== */
function showToastNotification(message, iconName = 'info') {
  const container = document.getElementById('toast-container');
  if (!container) return;
  
  const toast = document.createElement('div');
  toast.className = 'toast-notification px-6 py-3 rounded-full flex items-center gap-3 border border-primary/20 shadow-xl pointer-events-auto transition-all duration-300';
  toast.innerHTML = `
    <svg class="ui-icon text-primary text-sm" aria-hidden="true"><use href="/static/workspace-icons.svg?v=prefs1#${iconName}"></use></svg>
    <span class="text-label-sm font-semibold text-on-surface text-[12px]">${message}</span>
  `;
  container.appendChild(toast);
  
  // Remove after 3 seconds
  setTimeout(() => {
    toast.style.transform = 'translateY(-20px)';
    toast.style.opacity = '0';
    setTimeout(() => {
      toast.remove();
    }, 300);
  }, 3000);
}

/* ==========================================================================
   3. File Upload & Generation Progress Polling
   ========================================================================== */
function setupUploadArea(skipUpload) {
  const dropZone = document.getElementById('drop-zone');
  const fileUploader = document.getElementById('file-uploader');
  
  if (!dropZone) return;
  const resume = document.getElementById('resume-deck');
  document.getElementById('retry-deck').onclick = retrySavedLesson;
  if (!skipUpload) {
    fetch('/slides').then(res => res.json()).then(data => {
      if (dropZone.hasAttribute('aria-busy')) return;
      if (!Array.isArray(data.timeline)) {
        showUploadError('The server is still running the previous player. Restart StudySync and refresh before uploading.');
        return;
      }
      if (['ready', 'processing'].includes(data.status)) resume?.classList.remove('hidden');
      if (data.status === 'failed') showRecovery(data);
    }).catch(() => {});
  }
  
  dropZone.addEventListener('keydown', event => {
    if (event.target === dropZone && (event.key === 'Enter' || event.key === ' ')) {
      event.preventDefault();
      dropZone.click();
    }
  });

  dropZone.addEventListener('click', (event) => {
    if (event.target !== fileUploader && !dropZone.hasAttribute('aria-busy')) fileUploader.click();
  });
  
  fileUploader.addEventListener('change', (e) => {
    const selected = e.target.files[0];
    e.target.value = '';
    if (selected) handleFileUpload(selected);
  });
  
  dropZone.addEventListener('dragover', (e) => {
    e.preventDefault();
    dropZone.classList.add('drag-over');
  });
  
  dropZone.addEventListener('dragleave', () => {
    dropZone.classList.remove('drag-over');
  });
  
  dropZone.addEventListener('drop', (e) => {
    e.preventDefault();
    dropZone.classList.remove('drag-over');
    if (!dropZone.hasAttribute('aria-busy') && e.dataTransfer.files.length > 0) {
      handleFileUpload(e.dataTransfer.files[0]);
    }
  });
}

function errorNotice(message, onDismiss) {
  const banner = document.getElementById('error-notice').content.firstElementChild.cloneNode(true);
  banner.querySelector('[role="alert"]').textContent = message;
  banner.querySelector('button').onclick = () => {
    banner.remove();
    onDismiss?.();
  };
  return banner;
}

function showUploadError(message) {
  const slot = document.getElementById('upload-error');
  slot.replaceChildren();
  if (message) slot.append(errorNotice(message, () => {
    const retry = document.getElementById('retry-deck');
    (retry.hidden ? document.getElementById('drop-zone') : retry).focus({preventScroll:true});
  }));
}

function showRecovery(data) {
  const retry = document.getElementById('retry-deck');
  retry.hidden = !data.can_resume;
  retry.textContent = data.retry_slide ? 'Resume from slide ' + data.retry_slide : 'Rebuild from saved chapters';
  const details = data.can_resume ? ' Completed work will be reused. Missing lessons may use your configured AI provider.' : '';
  showUploadError((data.error || 'The lecture could not be generated. Please retry.') + details);
}

async function retrySavedLesson() {
  const retry = document.getElementById('retry-deck');
  const zone = document.getElementById('drop-zone');
  if (retry.disabled || zone.hasAttribute('aria-busy')) return;
  retry.disabled = true;
  zone.setAttribute('aria-busy', 'true');
  showUploadError('');
  try {
    const response = await fetch('/resume', {method:'POST'});
    const data = await response.json();
    if (!response.ok || data.status !== 'success') {
      resetUploadPrompt();
      showUploadError(data.detail || 'Could not resume this lesson. Refresh and try again.');
      return;
    }
    history.replaceState(null, '', '/static/workspace.html?skipUpload=true');
    document.getElementById('upload-status-label').textContent = 'Checking saved chapters…';
    showProgressPanel();
    pollGenerationProgress(data.slide_count);
  } catch {
    resetUploadPrompt();
    showUploadError('Could not reach StudySync. Refresh to check the saved lesson.');
  } finally {
    retry.disabled = false;
  }
}

function handleJobFailure(data) {
  state.isPollingProgress = false;
  resetUploadPrompt();
  history.replaceState(null, '', '/static/workspace.html');
  if (data.status === 'empty') {
    showUploadError('Upload a presentation to see its progress.');
    return;
  }
  showRecovery(data);
}

async function handleFileUpload(file) {
  showUploadError('');
  const fileExt = file.name.substring(file.name.lastIndexOf('.')).toLowerCase();
  const allowed = ['.pptx', '.ppt', '.pdf'];
  if (!allowed.includes(fileExt)) {
    showUploadError('Choose a PowerPoint (.pptx, .ppt) or PDF (.pdf) presentation.');
    return;
  }
  
  const statusLabel = document.getElementById('upload-status-label');
  
  document.getElementById('drop-zone')?.setAttribute('aria-busy', 'true');
  try {
    const check = await fetch('/slides', {cache:'no-store'});
    if (!check.ok) throw Error();
    if (!Array.isArray((await check.json()).timeline)) {
      resetUploadPrompt();
      showUploadError('Restart StudySync and refresh to enable MP4 generation.');
      return;
    }
  } catch {
    resetUploadPrompt();
    showUploadError('Could not connect to StudySync. Check that the server is running.');
    return;
  }
  showProgressPanel();
  if (statusLabel) {
    statusLabel.textContent = `Preparing "${file.name}"...`;
  }
  
  // Set initial bar glows
  const bar1 = document.getElementById('load-bar-1');
  const val1 = document.getElementById('load-val-1');
  if (bar1 && val1) {
    bar1.style.width = '0%';
    val1.textContent = 'Uploading…';
  }
  document.getElementById('upload-eta').textContent = 'Preparing one complete narrated video.';
  
  const formData = new FormData();
  formData.append('file', file);
  
  state.chatHistory = [];
  state.quizHistory.clear();
  
  fetch('/upload', {
    method: 'POST',
    body: formData
  })
  .then(res => res.json())
  .then(data => {
    if (data.status === 'success') {
      document.getElementById('retry-deck').hidden = true;
      if (bar1 && val1) {
        bar1.style.width = '100%';
        val1.textContent = '100%';
      }
      
      history.replaceState(null, '', '/static/workspace.html?skipUpload=true');
      pollGenerationProgress(data.slide_count);
    } else {
      resetUploadPrompt();
      showUploadError(data.message || data.detail || 'Unable to upload your presentation.');
    }
  })
  .catch(() => {
    resetUploadPrompt();
    showUploadError('The upload was interrupted. Check your connection and try again.');
  });
}

function resetUploadPrompt() {
  const zone = document.getElementById('drop-zone');
  zone.removeAttribute('aria-busy');
  zone.classList.remove('hidden');
  document.getElementById('progress-link').removeAttribute('aria-current');
  document.getElementById('upload-progress-container').classList.add('hidden');
  document.getElementById('open-lesson').hidden = true;
  document.getElementById('open-lesson').onclick = null;
}

function pollGenerationProgress(totalSlides, inspectProgress = false) {
  if (state.isPollingProgress) return;
  state.isPollingProgress = true;
  const label = document.getElementById('upload-status-label');
  const eta = document.getElementById('upload-eta');
  const update = async () => {
    try {
      const response = await fetch('/slides', {cache:'no-store'});
      if (!response.ok) throw Error();
      const data = await response.json();
      if (!Array.isArray(data.timeline)) return handleJobFailure({error:'Restart StudySync to enable finished video playback.'});
      if (data.status === 'failed' || data.status === 'empty') return handleJobFailure(data);
      const ready = data.status === 'ready';
      const total = data.slides.length || totalSlides;
      const scripts = data.notes_ready || 0, audio = data.audio_ready || 0;
      for (const [id, count] of [[2, ready ? total : scripts], [3, ready ? total : audio]]) {
        document.getElementById('load-bar-' + id).style.width = (100 * count / total) + '%';
        document.getElementById('load-val-' + id).textContent = count + ' / ' + total;
      }
      if (ready) {
        state.isPollingProgress = false;
        if (!data.timeline?.length) return handleJobFailure({error:'Restart StudySync to enable finished video playback.'});
        if (inspectProgress) showFinishedProgress(total, () => transitionToActiveSession(data));
        else transitionToActiveSession(data);
        return;
      }
      inspectProgress = false;
      label.textContent = audio === total ? 'Encoding your final video…' :
        scripts === total ? 'Recording the remaining narration…' : 'Preparing scripts and narration…';
      eta.textContent = formatTime(data.elapsed_seconds) + ' elapsed · The player opens when the full MP4 is ready.';
    } catch {
      eta.textContent = 'Reconnecting to StudySync…';
    }
    if (state.isPollingProgress) setTimeout(update, 2000);
  };
  update();
}

const media = () => document.getElementById('activeSlideVideo');
let timeline = [], chapterStarts = [], currentStep = -1, dragging = false;

function formatTime(seconds) {
  const n = Math.floor(seconds || 0);
  return Math.floor(n / 60) + ':' + String(n % 60).padStart(2, '0');
}

function loadSlidesWorkspace(data) {
  state.slidesList = data.slides;
  state.notesReady = data.notes_ready;
  timeline = data.timeline;
  currentStep = -1;
  state.currentSlideId = 0;
  chapterStarts = data.slides.map((_, i) => timeline.find(step => step.slide === i + 1).start);
  const strip = document.getElementById('thumbnailBar');
  if (strip) {
    strip.replaceChildren();
    data.slides.forEach((file, i) => {
      const thumb = document.createElement('button');
      thumb.className = 'slide-thumb';
      thumb.id = 'thumb-' + (i + 1);
      thumb.innerHTML = '<img alt="Chapter ' + (i + 1) + '" src="/slides/' + file + '"><span class="thumb-number">' + (i + 1) + '</span>';
      thumb.onclick = () => selectSlide(i + 1);
      strip.appendChild(thumb);
    });
  }
  media().src = '/videos/lesson.mp4';
  media().load();
  updateTimeline();
}

function selectSlide(slide) {
  if (slide < 1 || slide > chapterStarts.length) return;
  media().currentTime = chapterStarts[slide - 1];
  updateTimeline();
}

function labelPosition(time) {
  const label = formatTime(time) + ' / ' + formatTime(media().duration);
  document.getElementById('seek-label').textContent = label;
  document.getElementById('lesson-seek').setAttribute('aria-valuetext', label);
}

function updateTimeline() {
  if (!timeline.length) return;
  const video = media();
  const time = video.currentTime;
  if (!dragging && Number.isFinite(video.duration)) {
    const bar = document.getElementById('lesson-seek');
    bar.max = video.duration;
    bar.value = time;
    bar.disabled = false;
    labelPosition(time);
  }
  let i = 0;
  while (i + 1 < timeline.length && timeline[i + 1].start <= time + 0.001) i++;
  if (currentStep === i) return;
  currentStep = i;
  const step = timeline[i];
  if (step.slide !== state.currentSlideId) {
    document.getElementById('thumb-' + state.currentSlideId)?.classList.remove('active');
    state.currentSlideId = step.slide;
    const thumb = document.getElementById('thumb-' + step.slide);
    thumb?.classList.add('active');
    thumb?.scrollIntoView({block:'nearest', inline:'center'});
    document.getElementById('slide-number-badge').textContent = 'Chapter ' + step.slide + ' of ' + chapterStarts.length;
    tuneChatToSlide(step.slide);
    loadSlideSuggestions(step.slide);
  }
  document.getElementById('transcript-heading').textContent = 'Step ' + (step.step + 1) + ' · ' + step.heading;
  const text = document.getElementById('live-transcript');
  text.textContent = step.text;
  text.parentElement.scrollTop = 0;
}

function setupPlayerControls() {
  const video = media();
  const bar = document.getElementById('lesson-seek');
  const play = document.getElementById('play-pause-btn');
  const status = document.getElementById('speech-status');
  const errors = document.getElementById('playback-error');
  function playbackError(message) {
    status.textContent = '';
    errors.replaceChildren(errorNotice(message, () => {
      if (!play.disabled) play.focus({preventScroll:true});
    }));
  }
  const syncButton = () => {
    play.setAttribute('aria-label', video.paused ? 'Play' : 'Pause');
    document.getElementById('play-icon').style.display = video.paused ? 'block' : 'none';
    document.getElementById('pause-icon').style.display = video.paused ? 'none' : 'block';
    status.textContent = video.ended ? 'Lesson complete' : video.paused ? 'Paused' : 'Playing';
  };
  video.onloadedmetadata = () => {
    errors.replaceChildren();
    play.disabled = false;
    video.playbackRate = Number(document.getElementById('lesson-speed').value);
    status.textContent = 'Ready to play';
    document.getElementById('hero-loader').style.display = 'none';
    updateTimeline();
  };
  video.onerror = () => {
    document.getElementById('hero-loader').style.display = 'none';
    playbackError('Video unavailable. Refresh to retry.');
  };
  video.onplay = () => {
    errors.replaceChildren();
    syncButton();
  };
  video.onpause = video.onended = syncButton;
  video.ontimeupdate = video.onseeked = updateTimeline;
  play.onclick = () => {
    if (video.paused) video.play().catch(err => {
      if (err.name !== 'AbortError' && !video.error) playbackError('Playback stopped. Press Play to try again.');
    });
    else video.pause();
  };
  video.onclick = play.onclick;
  document.getElementById('prev-btn').onclick = () => selectSlide(state.currentSlideId - 1);
  document.getElementById('next-btn').onclick = () => selectSlide(state.currentSlideId + 1);
  for (const [id, delta] of [['replay-btn', -1], ['forward-btn', 1]]) {
    document.getElementById(id).onclick = () => {
      const step = timeline[Math.max(0, currentStep + delta)];
      if (step) video.currentTime = step.start;
      updateTimeline();
    };
  }
  bar.oninput = () => { dragging = true; labelPosition(Number(bar.value)); };
  bar.onchange = () => {
    dragging = false;
    video.currentTime = Number(bar.value);
    updateTimeline();
  };
  bar.onpointercancel = () => { dragging = false; updateTimeline(); };
  document.getElementById('lesson-speed').onchange = event => {
    video.playbackRate = Number(event.target.value);
  };
}

function setupWorkspaceLayout() {
  const desktop = matchMedia('(min-width: 941px)');
  const nav = document.getElementById('workspace-nav');
  const toggle = document.getElementById('sidebar-toggle');
  const panel = document.getElementById('solver-sidebar-card');
  const handle = document.getElementById('solver-resize');
  let compact = false;
  let preferred = 0;
  try {
    compact = localStorage.getItem('studysync.compact') === 'true';
    preferred = Number(localStorage.getItem('studysync.solverWidth')) || 0;
  } catch {}
  function remember(key, value) {
    try { localStorage.setItem('studysync.' + key, value); } catch {}
  }
  for (const button of nav.querySelectorAll('button[id^="nav-"], #sidebar-reset-btn')) {
    button.title = button.textContent.trim();
    button.setAttribute('aria-label', button.title);
  }

  function resize(width, save = false) {
    const available = panel.parentElement.clientWidth;
    const max = Math.max(280, Math.floor(Math.min(520, available * .4, available - nav.offsetWidth - 420)));
    const current = Math.round(Math.min(max, Math.max(280, width || Math.min(365, available * .23))));
    panel.style.setProperty('--solver-width', current + 'px');
    handle.setAttribute('aria-valuemin', '280');
    handle.setAttribute('aria-valuemax', max);
    handle.setAttribute('aria-valuenow', current);
    handle.setAttribute('aria-valuetext', current + ' pixels');
    if (save) {
      preferred = current;
      remember('solverWidth', current);
    }
  }
  function layout() {
    nav.classList.toggle('compact', compact && desktop.matches);
    toggle.setAttribute('aria-expanded', String(!compact));
    toggle.title = compact ? 'Expand sidebar' : 'Collapse sidebar';
    toggle.setAttribute('aria-label', toggle.title);
    resize(preferred);
  }
  toggle.addEventListener('click', () => {
    compact = !compact;
    remember('compact', compact);
    layout();
  });
  window.addEventListener('resize', layout);
  new ResizeObserver(() => resize(preferred)).observe(nav);
  layout();

  handle.addEventListener('pointerdown', event => {
    if (event.button !== 0 || !event.isPrimary) return;
    handle.setPointerCapture(event.pointerId);
    handle.classList.add('dragging');
  });
  handle.addEventListener('pointermove', event => {
    if (handle.hasPointerCapture(event.pointerId)) {
      resize(panel.getBoundingClientRect().right - event.clientX, true);
    }
  });
  handle.addEventListener('lostpointercapture', () => handle.classList.remove('dragging'));
  handle.addEventListener('dblclick', () => {
    preferred = 0;
    remember('solverWidth', 0);
    resize(0);
  });
  handle.addEventListener('keydown', event => {
    const width = panel.offsetWidth;
    const sizes = {ArrowLeft: width + 16, ArrowRight: width - 16, Home: 280, End: 520};
    if (Object.hasOwn(sizes, event.key)) {
      event.preventDefault();
      resize(sizes[event.key], true);
    }
  });
}

function setupDoubtSolver() {
  const panel = document.getElementById('solver-sidebar-card');
  const toggle = document.getElementById('nav-solver');
  const close = document.getElementById('close-solver-btn');
  const chatInput = document.getElementById('chat-input');
  const chatSendBtn = document.getElementById('chat-send-btn');
  const suggestions = document.getElementById('slide-suggestions');

  function setSolverOpen(open) {
    // Keep the existing chat and draft mounted, including while a reply streams.
    panel.hidden = !open;
    toggle.setAttribute('aria-expanded', String(open));
    if (open) {
      togglePanel('notes-panel', 'notes-card', false);
      panel.scrollIntoView({block: 'nearest'});
      (chatInput.disabled ? close : chatInput).focus();
    } else {
      toggle.focus();
    }
  }
  toggle.addEventListener('click', () => setSolverOpen(panel.hidden));
  close.addEventListener('click', () => setSolverOpen(false));
  panel.addEventListener('keydown', event => {
    if (event.key === 'Escape') setSolverOpen(false);
  });
  
  if (chatSendBtn && chatInput) {
    chatSendBtn.addEventListener('click', () => submitUserChat(chatInput.value));
    chatInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        submitUserChat(chatInput.value);
      }
    });
  }
  
  suggestions?.addEventListener('click', (event) => {
    const button = event.target.closest('button');
    if (button && !chatSendBtn?.disabled) submitUserChat(button.textContent);
  });
}

function tuneChatToSlide(slideNum) {
  const chatMessages = document.getElementById('chat-messages');
  if (!chatMessages) return;
  
  // Add a nice system tuning notice
  if (state.chatHistory.length > 0) {
    const notice = document.createElement('div');
    notice.className = 'text-center text-primary text-[10px] uppercase font-bold tracking-wider my-3';
    notice.textContent = `— Tuned to Slide ${slideNum} —`;
    chatMessages.appendChild(notice);
    chatMessages.scrollTop = chatMessages.scrollHeight;
  }
}

async function loadSlideSuggestions(slideNum) {
  const container = document.getElementById('slide-suggestions');
  if (!container) return;
  container.replaceChildren();
  let questions = ['Summarize this slide', 'Explain the key terms'];
  try {
    const response = await fetch('/suggestions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ slide_id: slideNum })
    });
    const data = await response.json();
    if (Array.isArray(data.suggestions)) questions = data.suggestions;
  } catch {
    // Keep the general questions available.
  }
  if (state.currentSlideId !== slideNum) return;
  for (const question of questions) {
    const button = document.createElement('button');
    button.className = 'text-[11px] text-left text-on-surface-variant border border-ink/10 px-2 py-1 rounded-md hover:bg-ink/5 transition-colors';
    button.textContent = question;
    container.appendChild(button);
  }
}

async function submitUserChat(text) {
  if (!text || text.trim() === '') return;
  text = text.trim();
  
  const chatMessages = document.getElementById('chat-messages');
  const chatInput = document.getElementById('chat-input');
  const chatSendBtn = document.getElementById('chat-send-btn');
  
  // Disable fields during streaming
  if (chatInput?.disabled) return;
  if (chatInput) chatInput.disabled = true;
  if (chatSendBtn) chatSendBtn.disabled = true;
  
  // 1. Append User bubble
  const userBubble = document.createElement('div');
  userBubble.className = "flex flex-col gap-2 items-end bubble-in";
  userBubble.innerHTML = `
    <div class="flex items-center gap-2">
      <span class="font-label-sm text-[11px] text-on-surface-variant">You</span>
    </div>
    <div class="bg-primary/20 border border-primary/20 p-4 rounded-2xl rounded-tr-none">
      <p class="text-on-surface text-body-md">${escapeText(text)}</p>
    </div>
  `;
  chatMessages.appendChild(userBubble);
  
  if (chatInput) {
    chatInput.value = '';
    chatInput.style.height = 'auto';
  }
  chatMessages.scrollTop = chatMessages.scrollHeight;
  
  // 2. Append AI Loading card
  const aiLoadingBubble = document.createElement('div');
  aiLoadingBubble.id = "ai-loading";
  aiLoadingBubble.className = "flex flex-col gap-2 bubble-in";
  aiLoadingBubble.innerHTML = `
    <div class="flex items-center gap-2">
      <div class="w-6 h-6 rounded-md bg-secondary/20 flex items-center justify-center">
        <svg class="ui-icon text-secondary text-[14px]" aria-hidden="true"><use href="/static/workspace-icons.svg?v=prefs1#psychology"></use></svg>
      </div>
      <span class="font-label-sm text-[11px] text-on-surface-variant">StudySync Tutor</span>
    </div>
    <div class="glass-panel p-4 rounded-2xl rounded-tl-none ai-shimmer">
      <p class="text-on-surface text-body-md italic text-secondary">Analyzing slide visuals...</p>
    </div>
  `;
  chatMessages.appendChild(aiLoadingBubble);
  chatMessages.scrollTop = chatMessages.scrollHeight;
  
  try {
    const response = await fetch('/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        slide_id: state.currentSlideId,
        message: text,
        persona: state.activePersona,
        history: state.chatHistory.slice(-10)
      })
    });
    
    const loader = document.getElementById('ai-loading');
    if (loader) loader.remove();
    
    if (!response.ok) {
      const failure = await response.json().catch(() => ({}));
      throw new Error(typeof failure.detail === 'string' ? failure.detail : "Chat connection failed.");
    }
    
    // 3. Create stream bubble
    const aiBubble = document.createElement('div');
    aiBubble.className = "flex flex-col gap-2 bubble-in";
    aiBubble.innerHTML = `
      <div class="flex items-center gap-2">
        <div class="w-6 h-6 rounded-md bg-secondary/20 flex items-center justify-center">
          <svg class="ui-icon text-secondary text-[14px]" aria-hidden="true"><use href="/static/workspace-icons.svg?v=prefs1#psychology"></use></svg>
        </div>
        <span class="font-label-sm text-[11px] text-on-surface-variant">StudySync Tutor</span>
      </div>
      <div class="glass-panel p-4 rounded-2xl rounded-tl-none leading-relaxed" id="stream-target"></div>
    `;
    chatMessages.appendChild(aiBubble);
    
    const target = aiBubble.querySelector('#stream-target');
    
    const reader = response.body.getReader();
    const decoder = new TextDecoder('utf-8');
    let aiResponseText = '';
    
    let pending = '';
    while (true) {
      const { done, value } = await reader.read();
      pending += decoder.decode(value, { stream: !done });
      const lines = pending.split('\n');
      pending = done ? '' : lines.pop();
      for (const line of lines) {
        if (!line.startsWith('data: ')) continue;
        const data = JSON.parse(line.slice(6));
        if (data.error) {
          if (!aiResponseText) aiBubble.remove();
          throw new Error(data.error);
        }
        if (data.token) {
          aiResponseText += data.token;
          target.innerHTML = parseMarkdown(aiResponseText);
          chatMessages.scrollTop = chatMessages.scrollHeight;
        }
      }
      if (done) break;
    }
    if (!aiResponseText) {
      aiBubble.remove();
      throw new Error('The tutor returned no text.');
    }

    // Append to active chat history
    state.chatHistory.push({ role: 'user', content: text });
    state.chatHistory.push({ role: 'assistant', content: aiResponseText });
    state.chatHistory = state.chatHistory.slice(-10);
    
  } catch (err) {
    const loader = document.getElementById('ai-loading');
    if (loader) loader.remove();
    
    chatMessages.append(errorNotice(err.message, () => chatInput.focus({preventScroll:true})));
    chatMessages.scrollTop = chatMessages.scrollHeight;
  } finally {
    if (chatInput) chatInput.disabled = false;
    if (chatSendBtn) chatSendBtn.disabled = false;
    if (chatInput && !document.getElementById('solver-sidebar-card').hidden) chatInput.focus();
  }
}

// Markdown parser utility
function escapeText(text) {
  const span = document.createElement('span');
  span.textContent = String(text);
  return span.innerHTML;
}

function readableMath(text) {
  const symbols = {times:'×', cdot:'·', div:'÷', pm:'±', leq:'≤', geq:'≥', neq:'≠',
    approx:'≈', pi:'π', theta:'θ', alpha:'α', beta:'β', Delta:'Δ', sum:'∑', infty:'∞',
    rightarrow:'→', to:'→', degree:'°'};
  return text
    .replace(/\\[()[\]]/g, '')
    .replace(/\${1,2}([^$\n]+?)\${1,2}/g, (all, math) => /\s$/.test(math) ? all : math)
    .replace(/\$(?=[a-zA-Z(\\])/g, '')
    .replace(/\\(?:left|right)(?=[()[\]{}])/g, '')
    .replace(/\\(?:text|mathrm|mathbf|boxed)\{([^{}]*)\}/g, '$1')
    .replace(/\\(?:d?frac)\{([^{}]*)\}\{([^{}]*)\}/g, '($1)/($2)')
    .replace(/\\sqrt\{([^{}]*)\}/g, '√($1)')
    .replace(/\\([a-z]+)\b/gi, (all, name) => Object.hasOwn(symbols, name) ? symbols[name] : all)
    .replace(/\^(?:\{(-?\d+)\}|(-?\d+))/g, (_, a, b) =>
      [...(a || b)].map(c => c === '-' ? '⁻' : '⁰¹²³⁴⁵⁶⁷⁸⁹'[Number(c)]).join(''))
    .replace(/_(?:\{(\d+)\}|(\d+))/g, (_, a, b) =>
      [...(a || b)].map(c => '₀₁₂₃₄₅₆₇₈₉'[Number(c)]).join(''))
    .replace(/\\n(?=\\n|\s|[A-Z]|$)/g, '\n')
    .replace(/^#{1,6}\s+/gm, '')
    .replace(/^\s*[-*]\s+/gm, '• ');
}

function parseMarkdown(text) {
  // Escape every segment before adding the few HTML elements used in the chat.
  return text.split(/(```[\s\S]*?(?:```|$)|`[^`\n]*(?:`|$))/g).map((part, i) => {
    if (i % 2) {
      if (part.startsWith('```')) {
        const code = part.replace(/^```[\w+#.-]*\n?/, '').replace(/```$/, '');
        return '<pre><code>' + escapeText(code) + '</code></pre>';
      }
      return '<code>' + escapeText(part.replace(/^`|`$/g, '')) + '</code>';
    }
    return escapeText(readableMath(part))
      .replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>')
      .replace(/(^|\s)\*([^*\n]+)\*(?=\s|[.,!?]|$)/g, '$1<em>$2</em>')
      .replace(/\n/g, '<br>');
  }).join('');
}

/* ==========================================================================
   9. Interactive Quiz Scoreboard (AI-Generated Quiz Integration)
   ========================================================================= */
function setupQuizModal() {
  const quizBtn = document.getElementById('nav-quiz');
  const quizModal = document.getElementById('quiz-modal');
  const closeModalBtn = document.getElementById('close-modal-btn');
  const quizCard = document.getElementById('quiz-modal-card');
  const retryBtn = document.getElementById('quiz-retry-btn');
  
  if (quizBtn && quizModal) {
    quizBtn.addEventListener('click', () => {
      // Toggle visibility
      quizModal.classList.remove('opacity-0', 'pointer-events-none');
      quizModal.classList.add('opacity-100', 'pointer-events-auto');
      if (quizCard) quizCard.classList.remove('scale-95');
      
      // Update sidebar nav active
      const navWorkspace = document.getElementById('nav-workspace');
      if (navWorkspace) {
        navWorkspace.classList.remove('text-on-primary-container', 'bg-primary-container');
        navWorkspace.classList.add('text-on-surface-variant');
      }
      quizBtn.classList.add('text-on-primary-container', 'bg-primary-container');
      quizBtn.classList.remove('text-on-surface-variant');
      
      document.getElementById("activeSlideVideo")?.pause();
      state.quizSlide = state.currentSlideId;
      fetchQuizFromBackend();
    });
  }
  
  if (closeModalBtn && quizModal) {
    closeModalBtn.addEventListener('click', () => {
      quizModal.classList.add('opacity-0', 'pointer-events-none');
      quizModal.classList.remove('opacity-100', 'pointer-events-auto');
      if (quizCard) quizCard.classList.add('scale-95');
      
      // Reset sidebar nav
      const navWorkspace = document.getElementById('nav-workspace');
      if (navWorkspace) {
        navWorkspace.classList.add('text-on-primary-container', 'bg-primary-container');
        navWorkspace.classList.remove('text-on-surface-variant');
      }
      if (quizBtn) {
        quizBtn.classList.remove('text-on-primary-container', 'bg-primary-container');
        quizBtn.classList.add('text-on-surface-variant');
      }
    });
  }
  
  if (retryBtn) {
    retryBtn.addEventListener('click', () => {
      fetchQuizFromBackend();
    });
  }
}

let quizRequest = 0;
function fetchQuizFromBackend() {
  const requestId = ++quizRequest;
  const slide = state.quizSlide;
  const questionView = document.getElementById('quiz-question-view');
  const resultView = document.getElementById('quiz-result-view');
  const qNum = document.getElementById('quiz-question-num');
  const qText = document.getElementById('quiz-question-text');
  const optionsList = document.getElementById('quiz-options-list');
  
  if (!questionView || !resultView || !optionsList) return;
  
  questionView.classList.remove('hidden');
  resultView.classList.add('hidden');
  
  if (qNum) qNum.textContent = "Slide quiz";
  if (qText) qText.textContent = "Loading questions...";
  optionsList.replaceChildren();
  
  fetch('/quiz', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ slide_id: slide, previous: state.quizHistory.get(slide) || [] })
  })
  .then(res => res.json())
  .then(data => {
    if (requestId !== quizRequest) return;
    if (data.status === 'success' && data.quiz?.length === 5) {
      state.quizQuestions = data.quiz;
      state.quizHistory.set(slide, data.quiz.map(q => q.question));
      state.currentQuizQuestionIdx = 0;
      state.quizScore = 0;
      
      renderQuizQuestion(state.currentQuizQuestionIdx);
    } else {
      qText.textContent = data.detail || "Quiz unavailable. Please try again.";
      optionsList.innerHTML = '';
    }
  })
  .catch(err => {
    if (requestId !== quizRequest) return;
    qText.textContent = "Connection failed: " + err.message;
    optionsList.innerHTML = '';
  });
}

function renderQuizQuestion(idx) {
  const qNum = document.getElementById('quiz-question-num');
  const qText = document.getElementById('quiz-question-text');
  const optionsList = document.getElementById('quiz-options-list');
  if (!qNum || !qText || !optionsList) return;
  
  const question = state.quizQuestions[idx];
  if (!question) return;
  
  qNum.textContent = `Slide ${state.quizSlide} / Question ${idx + 1} of ${state.quizQuestions.length}`;
  document.getElementById('quiz-modal-card').scrollTop = 0;
  qText.textContent = question.question;
  optionsList.innerHTML = '';
  
  question.options.forEach((option, index) => {
    const btn = document.createElement('button');
    btn.className = "quiz-option w-full text-left p-3 rounded-lg border border-ink/10 hover:bg-primary/10 transition-all text-body-md";
    btn.textContent = option;
    btn.addEventListener('click', () => handleQuizSelect(btn, index, question.correct_index));
    optionsList.appendChild(btn);
  });
}

function handleQuizSelect(btn, selectedIndex, correctIndex) {
  if (btn.disabled) return;
  const options = document.querySelectorAll('.quiz-option');
  options.forEach(o => { o.disabled = true; });
  const correct = (selectedIndex === correctIndex);
  
  if (correct) {
    btn.style.borderColor = '#10b981';
    btn.style.backgroundColor = 'rgba(16, 185, 129, 0.1)';
    state.quizScore++;
  } else {
    btn.style.borderColor = '#ef4444';
    btn.style.backgroundColor = 'rgba(239, 68, 68, 0.1)';
    if (options[correctIndex]) {
      options[correctIndex].style.borderColor = '#10b981';
      options[correctIndex].style.backgroundColor = 'rgba(16, 185, 129, 0.05)';
    }
  }
  
  // Highlight correct answer and explanation text if provided
  const activeQuestion = state.quizQuestions[state.currentQuizQuestionIdx];
  if (activeQuestion && activeQuestion.explanation) {
    const expDiv = document.createElement('div');
    expDiv.className = "w-full p-3 rounded-lg bg-ink/5 text-[12px] text-ink/80 italic mt-3 border border-ink/10";
    expDiv.setAttribute('role', 'status');
    expDiv.textContent = (correct ? "Correct! " : "Correct answer: " + activeQuestion.correct_answer + ". ") + activeQuestion.explanation;
    const optionsList = document.getElementById('quiz-options-list');
    if (optionsList) optionsList.appendChild(expDiv);
  }
  
  appendNextQuizButton();
}

function appendNextQuizButton() {
  const optionsList = document.getElementById('quiz-options-list');
  if (!optionsList) return;
  
  const isLast = (state.currentQuizQuestionIdx === state.quizQuestions.length - 1);
  
  const nextBtn = document.createElement('button');
  nextBtn.className = "w-full mt-4 bg-primary text-on-primary py-3 rounded-xl font-bold hover:brightness-110 active:scale-95 transition-all flex items-center justify-center gap-2";
  nextBtn.innerHTML = isLast ? 'View Scorecard' : 'Next Question <svg class="ui-icon" aria-hidden="true"><use href="/static/workspace-icons.svg?v=prefs1#arrow_forward"></use></svg>';
  
  nextBtn.addEventListener('click', () => {
    if (isLast) {
      showQuizScorecard();
    } else {
      state.currentQuizQuestionIdx++;
      renderQuizQuestion(state.currentQuizQuestionIdx);
    }
  });
  
  optionsList.appendChild(nextBtn);
  nextBtn.scrollIntoView({ block: 'nearest' });
}

function showQuizScorecard() {
  document.getElementById('quiz-modal-card').scrollTop = 0;
  const questionView = document.getElementById('quiz-question-view');
  const resultView = document.getElementById('quiz-result-view');
  const scoreGauge = document.getElementById('quiz-score-gauge');
  const headline = document.getElementById('quiz-headline');
  const comment = document.getElementById('quiz-comment');
  
  if (questionView) questionView.classList.add('hidden');
  if (resultView) resultView.classList.remove('hidden');
  
  const total = state.quizQuestions.length;
  const score = state.quizScore;
  
  if (scoreGauge) scoreGauge.textContent = `${score}/${total}`;
  
  if (headline) {
    if (score === total) {
      headline.textContent = "Perfect Score!";
    } else if (score > 0) {
      headline.textContent = "Good Job!";
    } else {
      headline.textContent = "Keep Learning!";
    }
  }
  
  if (comment) {
    if (score === total) {
      comment.textContent = "You got all five right. Try another round for more practice.";
    } else if (score > 0) {
      comment.textContent = "Good progress. Review the slide notes or discuss details with the Doubt Solver to get a perfect score next time.";
    } else {
      comment.textContent = "Don't worry, you can always retry. Review Study Notes or ask the Doubt Solver for help.";
    }
  }
}

/* ==========================================================================
   11. AI STUDY NOTES COMPILER LOGIC (Real slide vision analysis integration)
   ========================================================================== */
function setupNotesPanel() {
  const navNotes = document.getElementById('nav-notes');
  const closeNotesBtn = document.getElementById('close-notes-btn');
  const download = document.getElementById('download-notes-btn');
  const errors = document.getElementById('notes-error');
  let request = 0;

  navNotes?.addEventListener('click', async () => {
    const id = ++request;
    const slide = state.currentSlideId;
    const content = document.getElementById('notes-parchment-content');
    document.getElementById('activeSlideVideo')?.pause();
    errors.replaceChildren();
    download.disabled = true;
    document.getElementById('notes-title').textContent = 'Study notes';
    document.getElementById('notes-card').classList.remove('hidden');
    togglePanel('notes-panel', 'notes-card', true);
    content.textContent = 'Loading notes...';
    content.scrollTop = 0;
    try {
      const res = await fetch('/slides/' + slide + '/analysis');
      const data = await res.json();
      if (id !== request) return;
      if (!res.ok || !data.analysis) throw new Error(data.detail || 'Notes unavailable.');
      renderAnalysisNotes(data.analysis);
      download.disabled = false;
      download.onclick = () => saveNotesPdf(slide, download, errors);
    } catch (err) {
      if (id === request) content.textContent = err.message;
    }
  });

  if (closeNotesBtn) {
    closeNotesBtn.addEventListener('click', () => {
      togglePanel('notes-panel', 'notes-card', false);
      const navWorkspace = document.getElementById('nav-workspace');
      const navNotes = document.getElementById('nav-notes');
      if (navWorkspace) {
        navWorkspace.classList.add('text-on-primary-container', 'bg-primary-container');
        if (navNotes) navNotes.classList.remove('text-on-primary-container', 'bg-primary-container');
      }
    });
  }
  
}

async function saveNotesPdf(slide, button, errors) {
  button.disabled = true;
  errors?.replaceChildren();
  try {
    const response = await fetch('/resources/notes.pdf' + (slide ? '?slide_id=' + slide : ''));
    if (!response.ok || !response.headers.get('content-type')?.includes('application/pdf')) {
      const data = await response.json().catch(() => ({}));
      throw new Error(data.detail || 'Could not prepare the PDF. Please try again.');
    }
    const link = document.createElement('a');
    link.href = URL.createObjectURL(await response.blob());
    link.download = slide ? 'StudySync-Slide-' + slide + '.pdf' : 'Study_Guide.pdf';
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(link.href), 60000);
  } catch (err) {
    if (errors) errors.append(errorNotice(err.message, () => button.focus()));
    else showToastNotification(err.message, 'info');
  } finally {
    button.disabled = false;
  }
}

function renderAnalysisNotes(analysis) {
  const title = document.getElementById('notes-title');
  const content = document.getElementById('notes-parchment-content');
  if (!content) return;
  
  if (title) title.textContent = analysis.title || 'Study notes';
  
  // Robust Fallback mapping (old summary field maps to definition)
  const definition = (analysis && analysis.definition) ? analysis.definition : 
                     ((analysis && analysis.summary) ? analysis.summary : "No definition recorded for this slide.");
                     
  let keyPoints = [];
  if (analysis && analysis.key_points && Array.isArray(analysis.key_points)) {
    keyPoints = analysis.key_points;
  } else if (analysis && analysis.summary) {
    // Fallback: Generate key points by splitting sentences if key_points array is missing
    keyPoints = analysis.summary.split(/[.!?]\s+/).filter(s => s.trim().length > 10).map(s => s.trim() + '.');
  }
  
  if (keyPoints.length === 0) {
    keyPoints = [
      "No key takeaways recorded.",
      "Ask the Doubt Solver for help detailing the slide text."
    ];
  }
  
  let html = `
    <div class="notes-heading">Definition</div>
    <div class="notes-bullet">${escapeText(definition)}</div>
    
    <div class="notes-heading" style="margin-top: 24px;">Key Points</div>
  `;
  
  keyPoints.forEach(point => {
    html += `<div class="notes-bullet">${escapeText(point)}</div>`;
  });
  
  (analysis.steps || []).forEach((step, index) => {
    html += `<div class="notes-heading">${index + 1}. ${escapeText(step.heading)}</div>
      <p>${escapeText(step.note)}</p>
      <pre style="white-space:pre-wrap;overflow-wrap:anywhere;background:var(--color-primary-container);color:var(--color-on-surface);padding:12px;border-radius:10px;">${step.values?.length ? escapeText(step.values.join('  ')) + '\n' : ''}${escapeText(step.board)}</pre>
      <p>${escapeText(step.narration)}</p>`;
  });

  for (const [field, label] of [['equation_text', 'Equation'], ['table_data', 'Table'], ['chart_description', 'Chart'], ['diagram_description', 'Diagram']]) {
    if (analysis[field]) html += '<div class="notes-heading">' + label + '</div><p style="white-space:pre-wrap">' + escapeText(analysis[field]) + '</p>';
  }

  if (analysis.image_reading) {
    html += `<details style="margin: 20px 0;">
      <summary style="cursor:pointer;font-weight:600;">What the AI read from the image</summary>
      <p style="white-space:pre-wrap;overflow-wrap:anywhere;">${escapeText(analysis.image_reading)}</p>
      <small>Check small labels and formulas against the original page.</small>
    </details>`;
  }

  // If code exists, append to notes
  if (analysis && analysis.has_code && analysis.code_snippet) {
    html += `
      <div class="notes-heading" style="margin-top: 24px;">Extracted Code Block</div>
      <pre style="background: var(--color-surface-container); padding: 12px; border-radius: 12px; font-family: monospace; font-size: 0.85rem; overflow-x: auto; margin: 12px 0; border: 1px solid var(--line);"><code class="text-ink">${escapeText(analysis.code_snippet)}</code></pre>
    `;
  }
  
  content.innerHTML = html;
}

/* ==========================================================================
   12. FILE DOWNLOAD dropdown popup
   ========================================================================== */
function setupResourcesDropdown() {
  const navResources = document.getElementById('nav-resources');
  const dropdown = document.getElementById('resources-dropdown');
  
  if (navResources && dropdown) {
    navResources.addEventListener('click', (e) => {
      e.stopPropagation();
      dropdown.classList.toggle('opacity-0');
      dropdown.classList.toggle('pointer-events-none');
      dropdown.classList.toggle('translate-y-2');
      dropdown.classList.toggle('translate-y-0');
    });
    
    document.addEventListener('click', () => {
      dropdown.classList.add('opacity-0', 'pointer-events-none');
      dropdown.classList.add('translate-y-2');
      dropdown.classList.remove('translate-y-0');
    });
  }
  
  const downloadBtns = document.querySelectorAll('.resource-download-btn');
  downloadBtns.forEach(btn => {
    btn.addEventListener('click', async (e) => {
      e.stopPropagation();
      const kind = btn.dataset.resource;

      if (!state.slidesList.length) {
        showToastNotification('Upload a presentation to open its resources.', 'info');
        return;
      }
      if (kind === 'notes' && state.notesReady < state.slidesList.length) {
        showToastNotification('The study guide will be ready after all notes are written.', 'schedule');
        return;
      }
      if (kind === 'notes') {
        dropdown?.classList.add('opacity-0', 'pointer-events-none', 'translate-y-2');
        dropdown?.classList.remove('translate-y-0');
        return saveNotesPdf(null, btn);
      }
      const link = document.createElement('a');
      link.href = '/resources/' + kind;
      link.download = kind === 'lesson' ? 'StudySync-Lesson.mp4' : '';
      document.body.appendChild(link);
      link.click();
      link.remove();
      dropdown?.classList.add('opacity-0', 'pointer-events-none', 'translate-y-2');
      dropdown?.classList.remove('translate-y-0');
    });
  });
}

function setupSidebarActions() {
  const navWorkspace = document.getElementById('nav-workspace');
  const navNotes = document.getElementById('nav-notes');
  const navQuiz = document.getElementById('nav-quiz');
  
  const menuItems = [navWorkspace, navNotes, navQuiz];
  
  function setSidebarActive(activeItem) {
    menuItems.forEach(item => {
      if (item) {
        item.classList.remove('text-on-primary-container', 'bg-primary-container');
        item.classList.add('text-on-surface-variant');
      }
    });
    if (activeItem) {
      activeItem.classList.remove('text-on-surface-variant');
      activeItem.classList.add('text-on-primary-container', 'bg-primary-container');
    }
  }
  
  if (navWorkspace) {
    navWorkspace.addEventListener('click', () => {
      setSidebarActive(navWorkspace);
      togglePanel('notes-panel', 'notes-card', false);
      showToastNotification("Learning workspace active.", "edit_note");
    });
  }
}

function togglePanel(panelId, cardId, show) {
  const panel = document.getElementById(panelId);
  const card = document.getElementById(cardId);
  if (!panel) return;
  
  if (show) {
    panel.classList.remove('opacity-0', 'pointer-events-none');
    panel.classList.add('opacity-100', 'pointer-events-auto');
    if (card) {
      card.classList.remove('scale-95');
      card.classList.add('scale-100');
    }
  } else {
    panel.classList.add('opacity-0', 'pointer-events-none');
    panel.classList.remove('opacity-100', 'pointer-events-auto');
    if (card) {
      card.classList.remove('scale-100');
      card.classList.add('scale-95');
    }
  }
}

function transitionToActiveSession(data) {
  history.replaceState(null, '', '/static/workspace.html?skipUpload=true');
  const uploadState = document.getElementById('upload-state');
  const activeSession = document.getElementById('active-session');
  
  if (!uploadState || !activeSession) return;
  
  uploadState.style.opacity = '0';
  uploadState.style.transform = 'scale(0.95)';
  
  setTimeout(() => {
    uploadState.classList.add('hidden');
    resetUploadPrompt();
    activeSession.classList.remove('hidden');
    
    setTimeout(() => {
      activeSession.style.opacity = '1';
      activeSession.style.transform = 'translateY(0)';
      loadSlidesWorkspace(data);
    }, 50);
  }, 400);
}
