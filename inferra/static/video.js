// Video controls: play and pause, one frame back or forward, the slider, and the range of frames that
// Run range runs on. Every pane shows the same frame. The server sends each frame as a picture, so the
// marks always belong to the frame on screen; playback is a preview and may run slower than the video.

const STEP_RUN_MS = 150; // after stepping, wait this long for another step before running the new frame
const video = { playing: false, playSeq: 0, stepTimer: null };

const isVideo = () => !!(state.file && state.file.kind === "video");

/** Show every shown pane the frame; resolves once all of them have it on screen. */
function setFrame(frame) {
  return Promise.all(shownPanes().map((p) => p.showFrame(frame)));
}

/** The slider and the words under it, for the frame on screen. */
function showFrameText() {
  if (!isVideo()) return;
  $("slider").value = String(state.frame);
  $("frame-text").textContent = frames.frameText(state.frame, state.file.frames, state.file.fps);
}

/** Go to a frame (counted from 0); resolves when the panes show it. */
function goToFrame(frame) {
  if (!isVideo()) return Promise.resolve();
  state.frame = frames.clampFrame(frame, state.file.frames);
  showFrameText();
  return setFrame(state.frame);
}

/** Show the video bar for a video and hide it otherwise; a new file stops the playback and resets the range. */
function showVideoBar() {
  stopPlaying();
  const bar = $("video-bar");
  bar.hidden = !isVideo();
  if (bar.hidden) return;
  const total = state.file.frames;
  $("slider").max = String(Math.max(0, total - 1));
  ["range-start", "range-end"].forEach((id) => { $(id).min = "1"; $(id).max = String(total); });
  const ran = panes.find((p) => p.range);
  $("range-start").value = String(ran ? ran.range.start + 1 : 1);
  $("range-end").value = String(ran ? ran.range.end + 1 : total);
  $("range-step").value = String(ran ? ran.range.step : 1);
  showFrameText();
}

/** The range of frames chosen under the slider, counted from 0 as the server counts them. */
function rangeChoice() {
  const total = state.file.frames;
  let start = frames.clampFrame(Number($("range-start").value) - 1, total);
  let end = frames.clampFrame(Number($("range-end").value) - 1, total);
  if (end < start) [start, end] = [end, start];
  const step = Math.max(1, Math.round(Number($("range-step").value) || 1));
  $("range-start").value = String(start + 1);
  $("range-end").value = String(end + 1);
  $("range-step").value = String(step);
  return { start, end, step };
}

function setPlayButton() {
  $("play").textContent = video.playing ? "❚❚" : "▶︎";
  $("play").setAttribute("aria-label", video.playing ? "Pause" : "Play");
}

function stopPlaying() {
  video.playing = false;
  video.playSeq++;
  setPlayButton();
}

/** Play from the frame on screen, at the video's own rate or slower when frames take longer to arrive. */
async function play() {
  if (!isVideo()) return;
  if (state.frame >= state.file.frames - 1) await goToFrame(0); // at the end, play from the start
  video.playing = true;
  const seq = ++video.playSeq, wait = 1000 / (state.file.fps || 25);
  setPlayButton();
  while (video.playing && seq === video.playSeq && state.frame < state.file.frames - 1) {
    const started = performance.now();
    await goToFrame(state.frame + 1);
    const left = wait - (performance.now() - started);
    if (left > 0) await sleep(left);
  }
  if (seq === video.playSeq) stopPlaying();
}

/**
 * Step one or more frames. When the panes hold results on the region, the new frame is run too once the
 * stepping stops, so stepping through a video shows what each model finds on each frame.
 */
function step(by) {
  if (!isVideo()) return;
  stopPlaying();
  goToFrame(state.frame + by);
  runAfterStep();
}

function runAfterStep() {
  clearTimeout(video.stepTimer);
  video.stepTimer = setTimeout(() => {
    if (!isVideo() || video.playing || state.running || !state.counted || state.stale) return;
    const missing = shownPanes().filter((p) => !pictureLabels.showsFile(p.shown) && p.region && !p.results.has(state.frame));
    if (!missing.length) return;
    state.group = newGroup();
    missing.forEach((p) => runPane(p, state.counted));
  }, STEP_RUN_MS);
}

// ---- Wiring -------------------------------------------------------------------------------------

$("back").addEventListener("click", () => step(-1));
$("forward").addEventListener("click", () => step(+1));
$("play").addEventListener("click", () => (video.playing ? stopPlaying() : play()));
$("slider").addEventListener("input", () => { stopPlaying(); goToFrame(Number($("slider").value)); });
$("slider").addEventListener("change", runAfterStep);
// Arrows step and space plays or pauses, unless the focus is in a field or on a button that uses the key
document.addEventListener("keydown", (e) => {
  if (!isVideo() || e.ctrlKey || e.metaKey || e.altKey || typingIn(e)) return;
  if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
    e.preventDefault();
    step((e.key === "ArrowLeft" ? -1 : 1) * (e.shiftKey ? 10 : 1));
  } else if (e.key === " " && !e.target.closest("button, summary")) { // a focused button takes space as a click
    e.preventDefault();
    if (video.playing) stopPlaying(); else play();
  }
});
