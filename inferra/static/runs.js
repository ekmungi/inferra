// Runs: one press of Run runs every pane's model on the same region of the frame on screen, and Run
// range runs it on a range of a video's frames. The server runs one model at a time, so the panes queue
// and each fills in when its model finishes. This file also wires the buttons and starts the page.

const BUSY_DELAY_MS = 400; // a run shorter than this never shows the Cancel button, so the button does not flicker
const watcher = new RunWatcher(showProgress);

/** A new group id: the runs of one press, which queue behind each other on the server. */
const newGroup = () => `run-${Date.now().toString(36)}-${state.runSeq}`;

/** Count one more or one fewer run in flight; the Run button offers Cancel while any runs. */
function setRunning(change) {
  state.running = Math.max(0, state.running + change);
  clearTimeout(state.busyTimer);
  $("run-range").disabled = state.running > 0;
  if (state.running) {
    watcher.start();
    state.busyTimer = setTimeout(() => {
      if (!state.running) return;
      $("run-label").textContent = "Cancel";
      $("run").classList.add("cancel");
    }, BUSY_DELAY_MS);
  } else {
    $("run-label").textContent = "Run";
    $("run").classList.remove("cancel");
    if (state.cancelling) { state.cancelling = false; setNotice(""); }
  }
  updateHint();
}

/** Each waiting or running pane says what its model is doing, or that it waits for the model before it. */
function showProgress(status) {
  shownPanes().forEach((p) => {
    if (!p.pending) return;
    if (status.stage !== "idle" && status.model === p.shown) p.setState(stageText(status), stageFraction(status), true);
    else if ((status.waiting || []).includes(p.shown)) p.setState(WAITING_TEXT, null, true);
  });
  if (!state.running && status.stage === "idle") watcher.stop();
}

/**
 * Run one request for a pane; done(result) shows the result unless the run went stale meanwhile (a new
 * file, region or model). The server queues it with the other runs of the current group.
 */
async function paneRun(pane, path, body, done) {
  const seq = state.runSeq, token = Symbol("run"), model = state.models[body.model];
  const current = () => seq === state.runSeq && pane.token === token;
  let counted = true; // the run counts towards the Run button until it ends or its pane is hidden
  const release = () => { if (counted && seq === state.runSeq) setRunning(-1); counted = false; };
  pane.again = () => paneRun(pane, path, body, done); // the same run, sent again in the group current then
  pane.drop = () => { pane.token = null; pane.pending = false; pane.setState(""); release(); }; // its answer is ignored
  pane.token = token;
  pane.pending = true;
  pane.setState("Queued", null, true);
  setRunning(+1);
  try {
    await state.cancelSent; // a cancel sent just before must reach the server first, or it would stop this run
    if (!current()) return;
    const result = await api(path, { ...body, group: state.group });
    if (!current()) return;
    if (result.cancelled) { pane.setState("Cancelled"); return; }
    done(result, model);
  } catch (error) {
    if (current()) pane.setState(error.message, null, false, true);
  } finally {
    if (current()) pane.pending = false;
    release();
  }
}

/** Point a pane at a region; results on another region are forgotten, results on this one are kept. */
function aimPane(pane, region) {
  if (!sameRegion(pane.region, region)) {
    pane.results = new Map();
    pane.range = null;
  }
  pane.region = region;
}

/** Run a pane's model on a region of the frame on screen, and show what it found (and its scores on a marked file). */
function runPane(pane, region) {
  if (!state.models[pane.shown] || !state.file) return;
  aimPane(pane, region);
  const frame = state.frame;
  pane.result = null;
  pane.render();
  paneRun(pane, "/api/detect", { media: state.file.id, model: pane.shown, frame, ...region }, (result, model) => {
    const shown = { ...result, modelInfo: model };
    pane.results.set(result.frame, shown);
    if (pane.frame === result.frame) pane.result = shown;
    pane.setState(`Ran in ${result.seconds.toFixed(2)} s`);
    pane.render();
    updateHint();
  });
}

/** Run a pane's model on the same region of every frame in a range; the card draws the count per frame. */
function runPaneRange(pane, region, range) {
  if (!state.models[pane.shown] || !isVideo()) return;
  aimPane(pane, region);
  pane.range = null;
  pane.result = null;
  pane.render();
  paneRun(pane, "/api/detect-range", { media: state.file.id, model: pane.shown, ...region, ...range }, (result, model) => {
    const counts = result.frames.map((r) => {
      pane.results.set(r.frame, { ...r, modelInfo: model });
      return { frame: r.frame, n: model.target_classes.reduce((sum, c) => sum + (r.counts[c] || 0), 0) };
    });
    pane.range = { ...range, counts };
    pane.result = pane.results.get(pane.frame) || null;
    pane.setState(`Ran ${number(counts.length)} frames in ${result.seconds.toFixed(1)} s`);
    pane.render();
    updateHint();
  });
}

/**
 * Settle the region to run on: the drawn region while it is on screen, else what is on screen. Returns
 * it, or null when no file is open.
 */
function settleRegion() {
  const chosen = state.file ? regionToRun() : null;
  if (!chosen) return null; // no pane has the file open yet
  forgetRuns();
  setError("");
  const { region, fromView, replaced } = chosen;
  setNotice(replaced ? "Ran on what is on screen, because part of the region was off screen." : "");
  if (fromView) state.selection = null; // a region off screen gives way to the area run on
  state.counted = region;
  setStale(false);
  drawOutline();
  updateHint();
  state.group = newGroup();
  return region;
}

/** Run every shown pane on the region of the frame on screen, or cancel the runs going on. */
function runAll() {
  if (state.running) { cancelRuns(); return; }
  stopPlaying();
  const region = settleRegion();
  if (!region) return;
  shownPanes().forEach((p) => {
    if (pictureLabels.showsFile(p.shown)) { p.region = region; p.render(); } else runPane(p, region);
  });
}

/** Run every shown pane on the region of each frame in the range under the slider. */
function runRange() {
  if (state.running || !isVideo()) return;
  stopPlaying();
  const range = rangeChoice();
  const region = settleRegion();
  if (!region) return;
  shownPanes().forEach((p) => { if (!pictureLabels.showsFile(p.shown)) runPaneRange(p, region, range); });
}

/** Ask the server to stop every run; runs started later wait until it has answered. */
const sendCancel = () => { state.cancelSent = fetch("/api/cancel", { method: "POST" }).catch(() => {}); };

function cancelRuns() {
  sendCancel();
  state.cancelling = true;
  setNotice("Cancelling…");
}

/** Make every run in flight stale, so no result lands on a new file or region; the server stops them too. */
function forgetRuns() {
  state.runSeq++;
  if (state.running) sendCancel();
  state.running = 0;
  panes.forEach((p) => { if (p.pending) { p.pending = false; p.setState(""); } });
  setRunning(0);
}

/** Forget every pane's results, as when a new region is drawn. */
function clearCounts() {
  state.counted = null;
  setStale(false);
  panes.forEach((p) => p.forget());
  updateHint();
}

// ---- Wiring and start-up ------------------------------------------------------------------------

panes.forEach(wirePane);
/**
 * Panes that leave the view drop their runs at once, so Run comes back once the shown panes are done, and
 * the server stops them at its next check. It stops every run at a cancel or a new group, so a shown pane
 * still waiting is sent again in a new group.
 */
function stopHiddenRuns() {
  const hidden = panes.slice(state.layout).filter((p) => p.pending && p.drop);
  if (!hidden.length) return;
  hidden.forEach((p) => p.drop());
  const waiting = shownPanes().filter((p) => p.pending && p.again);
  if (!waiting.length) { sendCancel(); return; }
  state.group = newGroup();
  waiting.forEach((p) => p.again());
}

document.querySelectorAll("#layout button").forEach((b) => b.addEventListener("click", () => {
  const before = state.layout;
  setLayout(Number(b.dataset.count), true);
  if (state.layout < before) { stopHiddenRuns(); return; }
  // Panes that come into view run on the region the others ran on, so all panes stay comparable; a
  // pane that already holds a result for that region and frame keeps it instead of running again.
  if (!state.counted || state.stale || state.running) return;
  state.group = newGroup();
  panes.slice(before, state.layout).forEach((p) => {
    if (pictureLabels.showsFile(p.shown)) { p.region = state.counted; p.render(); }
    else if (!(sameRegion(p.region, state.counted) && p.results.has(state.frame))) runPane(p, state.counted);
  });
}));
$("select").addEventListener("click", () => setDrawing(!state.drawing));
$("run").addEventListener("click", runAll);
$("run-range").addEventListener("click", runRange);
document.querySelectorAll("#add [data-kind]").forEach((b) => b.addEventListener("click", () => add(b.dataset.kind).catch(fail)));
$("add-model").addEventListener("click", () => add("model").catch(fail));
$("new-project-button").addEventListener("click", () => openProjectWindow("new"));
$("settings-button").addEventListener("click", () => openProjectWindow("settings"));
$("open-project").addEventListener("click", () => openFolder().catch(fail));
$("close-project").addEventListener("click", () => closeProject().catch(fail));
$("new-project").addEventListener("toggle", () => {
  $("settings-button").disabled = !state.project;
  // A project in the data folder is always listed, so only an outside project can be closed
  $("close-project").hidden = !state.project || !!currentProject().inside_data;
});
// A pop-up menu closes on a click anywhere else, or on Esc, as a menu does.
const openMenus = () => [...document.querySelectorAll("details.pop[open]")];
document.addEventListener("click", (e) => openMenus().forEach((menu) => { if (!menu.contains(e.target)) menu.open = false; }));
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && openMenus().length) { openMenus().forEach((menu) => { menu.open = false; }); return; }
  if (removeRegionKey(e)) { e.preventDefault(); return; }
  if (e.key !== "Escape") return;
  if (state.drawing) setDrawing(false); else if (state.running) cancelRuns();
});

async function startPage() {
  // A link such as /?project=<id>&answers=<model id> chooses the project and the run whose stored answers show
  // first; both are then taken out of the address, so a reload opens the last project as usual (static/link.js)
  const asked = link.asked(location.search), askedAnswers = link.askedAnswers(location.search);
  if (new URLSearchParams(location.search).has("project")) history.replaceState(null, "", link.tidied(location.href));
  const [projects, models] = await Promise.all([api("/api/projects"), api("/api/models")]);
  setModels(models);
  state.projects = projects;
  const saved = Number(localStorage.getItem(REMEMBER.layout));
  if (LAYOUTS.includes(saved)) setLayout(saved, true);
  panel.showProjects(projects, null);
  updateHint();
  const unknown = link.missing(projects, asked);
  if (!projects.length) {
    showNoProject();
    if (unknown) setNotice(`${$("notice").textContent} ${unknown}`);
    return;
  }
  const chosen = link.choose(projects, asked, localStorage.getItem(REMEMBER.project));
  const stored = (projects.find((p) => p.id === chosen) || {}).answers;
  const found = unknown ? null : link.answersFor(stored, askedAnswers);
  await openProject(chosen, found && found.id);
  const missing = unknown || link.missingAnswers(stored, askedAnswers);
  if (missing) setNotice(missing); // said after the first file opens, because opening a file clears the notice
}

startPage().catch(fail);
