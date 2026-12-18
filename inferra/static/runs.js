// Runs: Run all runs every pane's model on the same region of the frame on screen, a pane's own button runs its model
// alone, and Run range runs the models on a range of a video's frames. The server runs one model at a time, so the panes
// queue and each fills in when its model finishes. This file also wires the buttons and starts the page.

const BUSY_DELAY_MS = 400; // a run shorter than this never shows the Cancel button, so the button does not flicker
const watcher = new RunWatcher(showProgress);

let runsStarted = 0; // gives every run a name of its own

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
    $("run-label").textContent = "Run all";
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
  const run = `${Date.now().toString(36)}-${++runsStarted}`; // the name under which the server can stop it alone
  const current = () => seq === state.runSeq && pane.token === token;
  let counted = true; // the run counts towards the Run button until it ends or its pane is hidden
  const release = () => { if (counted && seq === state.runSeq) setRunning(-1); counted = false; };
  // The pane lets go of the run at once, the server stops it at its next check, and the other runs go on
  pane.drop = () => { fetch(`/api/cancel?run=${run}`, { method: "POST" }).catch(() => {}); pane.token = null; pane.pending = false; pane.setState(""); release(); };
  pane.token = token;
  pane.pending = true;
  pane.setState("Queued", null, true);
  setRunning(+1);
  try {
    await state.cancelSent; // a cancel sent just before must reach the server first, or it would stop this run
    if (!current()) return;
    const result = await api(path, { ...body, group: state.group, run });
    if (!current()) return;
    if (result.cancelled) { pane.setState("Cancelled"); showHeld(pane); return; }
    done(result, model);
  } catch (error) {
    if (!current()) return;
    pane.setState(error.message, null, false, true);
    showHeld(pane);
  } finally {
    if (current()) { pane.pending = false; pane.showRun(); }
    release();
  }
}

/** Show the result a pane still holds for the frame on screen, after a new run of it was stopped or failed. */
function showHeld(pane) {
  pane.result = pane.results.get(pane.frame) || null;
  pane.render();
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
  aimPane(pane, region); // the counts of an earlier range on this region stay until the new ones are there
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

/**
 * Run one pane's model, or stop it while it runs. The panes stay comparable: results on another region go, and while other
 * models run on the same region, this one waits behind them.
 */
function runOne(pane) {
  if (pane.pending) { stopRuns([pane]); return; }
  if (state.cancelling) return; // the others are still stopping
  stopPlaying();
  const before = state.counted, chosen = state.file ? regionToRun() : null;
  if (!chosen) return; // no pane has the file open yet
  const same = sameRegion(before, chosen.region);
  if (!(state.running && same)) settleRegion();
  if (!same) panes.forEach((p) => { if (pictureLabels.showsFile(p.shown)) { p.region = state.counted; p.render(); } else if (p !== pane) p.forget(); });
  runPane(pane, state.counted);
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
/** Panes that leave the view drop their runs at once, so Run all comes back once the shown panes are done. */
const stopHiddenRuns = () => stopRuns(panes.slice(state.layout));

/** Stop the runs of these panes alone; what the panes held before stands again. */
function stopRuns(which) {
  which.filter((p) => p.pending && p.drop).forEach((p) => { p.drop(); showHeld(p); });
}

/** Panes that show something new run on the region the others ran on, so all panes stay comparable. While other models
 * run, they wait behind them. A pane that holds the result for that region already runs nothing. */
function runNewPanes(which) {
  which.filter((p) => pictureLabels.showsFile(p.shown)).forEach((p) => { p.region = state.counted; p.render(); });
  const held = (p) => sameRegion(p.region, state.counted) && p.results.has(state.frame);
  which.filter(held).forEach(showHeld);
  const models = which.filter((p) => state.models[p.shown] && !held(p));
  if (!models.length || !state.counted || state.stale || state.cancelling) return;
  if (!state.running) state.group = newGroup();
  models.forEach((p) => runPane(p, state.counted));
}

document.querySelectorAll("#views [data-view]").forEach((b) => b.addEventListener("click", () => showView(b.dataset.view)));
$("select").addEventListener("click", () => setDrawing(!state.drawing));
$("run").addEventListener("click", runAll);
$("run-range").addEventListener("click", runRange);
document.querySelectorAll("#add [data-kind]").forEach((b) => b.addEventListener("click", () => add(b.dataset.kind).catch(fail)));
$("add-model").addEventListener("click", () => add("model").catch(fail));
$("overview-button").addEventListener("click", () => showView("all"));
$("all-projects").addEventListener("click", () => { $("new-project").open = false; showView("projects"); });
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
  if (e.key === "Escape" && openMenus().length) {
    openMenus().forEach((menu) => {
      const within = menu.contains(document.activeElement);
      menu.open = false;
      if (within) menu.querySelector("summary").focus(); // a closed menu takes the focus with it, and the keyboard its place
    });
    return;
  }
  if (document.body.dataset.view !== "pictures" || document.querySelector("dialog[open]")) return;
  if (removeRegionKey(e)) { e.preventDefault(); return; }
  // In a video the arrows step through its frames (video.js); anywhere else they go to the next picture
  if ((e.key === "ArrowLeft" || e.key === "ArrowRight") && !isVideo() && !typingIn(e) && !e.ctrlKey && !e.metaKey && !e.altKey) {
    e.preventDefault();
    strip.step(e.key === "ArrowLeft" ? -1 : 1);
    return;
  }
  if (e.key !== "Escape") return;
  if (state.drawing) setDrawing(false); else if (state.running) cancelRuns();
});

async function startPage() {
  // A link such as /?project=<id>&answers=<model id> chooses the project and the run whose stored answers show
  // first, or with &model= the model to try; they are then taken out of the address, so a reload opens the last
  // project as usual (static/link.js)
  const asked = link.asked(location.search), askedAnswers = link.askedAnswers(location.search), askedModel = link.askedModel(location.search);
  if (new URLSearchParams(location.search).has("project")) history.replaceState(null, "", link.tidied(location.href));
  const [projects, models] = await Promise.all([api("/api/projects"), api("/api/models")]);
  setModels(models);
  state.projects = projects;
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
  if (askedModel && !unknown) { await openWithModel(chosen, askedModel); return; }
  await openProject(chosen, found && { choice: pictureLabels.choiceOf(found.id), beside: true });
  const missing = unknown || link.missingAnswers(stored, askedAnswers);
  if (missing) setNotice(missing); // said after the first file opens, because opening a file clears the notice
}

/** Open a project with one model in the only pane, and the menu for adding a picture open; or say why it cannot be. */
async function openWithModel(project, id) {
  const offered = (state.projects.find((p) => p.id === project) || {}).models || [];
  const { ready, text } = link.modelState(offered.map((model) => state.models[model]).filter(Boolean), id);
  await openProject(project, ready ? { choice: id, beside: false } : null);
  setNotice(text); // said after the first file opens, because opening a file clears the notice
  if (ready) $("add").open = true;
}

startPage().catch(fail);
