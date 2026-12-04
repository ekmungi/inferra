// The page's layout and choices: use cases and files, and one, two or four panes that move together.
// region.js draws and edits the region, video.js plays and steps a video, and runs.js runs the models
// and starts the page.

const REMEMBER = { useCase: "inferra.useCase", file: "inferra.file", layout: "inferra.layout" }; // kept between visits
const LAYOUTS = [1, 2, 4];
const MAX_CASES = 12; // files kept with their results while the page is open; the least recently used goes beyond this
const state = {
  useCases: [], useCase: null, files: [], file: null, models: {}, layout: 1, layoutChosen: false,
  selection: null, drawing: false, stale: false, counted: null, frame: 0, leader: null,
  runSeq: 0, running: 0, group: null, cancelling: false, busyTimer: null, cancelSent: Promise.resolve(),
  cases: new Map(), // file id -> what the file showed when it was left
  useCaseSeq: 0, fileSeq: 0, // which click is the latest; an older click's answer is dropped
};

function setNotice(text) { $("notice").textContent = text || ""; }
function setError(text) { $("error").textContent = text || ""; }
const fail = (error) => setError(error.message);

const panel = new Panel({
  onUseCase: (id) => openUseCase(id).catch(fail), onFile: (id) => openFile(id).catch(fail),
  onOptions: () => redrawAll(), onColors: () => redrawAll(),
});
const panes = [];
// The hooks call through arrows: the functions they name live in files that load after this one
const paneHooks = { onModel: (p, id) => modelChosen(p, id), options: () => panel.options(), onFrame: (f) => goToFrame(f) };
for (let i = 0; i < LAYOUTS[LAYOUTS.length - 1]; i++) panes.push(new Pane(i, $("panes"), paneHooks));
const shownPanes = () => panes.slice(0, state.layout);
/** The pane the others follow: the one the pointer was last on, or the first. */
const leadPane = () => (state.leader && !state.leader.el.hidden ? state.leader : panes[0]);

function redrawAll() { panes.forEach((p) => p.render()); }

// ---- Use cases, files and the panes' models ---------------------------------------------------

function setModels(models) {
  state.models = Object.fromEntries(models.map((m) => [m.id, m]));
  setModelColors(models);
}

/** The models the open use case offers: those that name it, and those that name no use case. */
const useCaseModels = () => Object.values(state.models)
  .filter((m) => !m.use_cases.length || m.use_cases.includes(String(state.useCase).toLowerCase()));
const fileMarked = () => !!(state.file && state.file.marks.length);
const useCaseLayout = () => (state.useCases.find((u) => u.id === state.useCase) || {}).layout || {};

/** A model for a pane whose choice cannot be shown: the first runnable model no other pane shows. */
function standIn(pane, models) {
  const taken = new Set(shownPanes().filter((p) => p !== pane).map((p) => p.wanted));
  return (models.find((m) => m.available && !taken.has(m.id)) || models.find((m) => m.available) || { id: "" }).id;
}

/** The line-up a file opens with: the use case's layout.json, then the marks, then the runnable models. */
function lineUp() {
  const models = useCaseModels();
  const named = (useCaseLayout().line_up || []).filter((id) => id === MARKS || models.some((m) => m.id === id));
  return unique([...named, ...(fileMarked() ? [MARKS] : []), ...models.filter((m) => m.available).map((m) => m.id)]);
}

/** Give every pane its list and its shown choice for the open file. */
function fillPaneChoices() {
  const models = useCaseModels();
  panes.forEach((p) => p.setChoices(models, fileMarked(), standIn(p, models)));
}

/** For a file opened for the first time: the line-up, and the number of panes unless you chose one. */
function applyLayout() {
  const line = lineUp();
  panes.forEach((p, i) => { p.wanted = line[i] || line[line.length - 1] || null; });
  const fixed = useCaseLayout().panes;
  if (fixed) setLayout(fixed, false);
  else if (!state.layoutChosen) setLayout(line.length >= 3 ? 4 : Math.max(1, line.length), false);
}

/** Open a use case: list its files and open the last one seen, or the first. Only the latest click counts. */
async function openUseCase(id) {
  const seq = ++state.useCaseSeq;
  panel.showUseCases(state.useCases, id);
  let files;
  try {
    files = await api(`/api/media?use_case=${encodeURIComponent(id)}`);
  } catch (error) {
    if (seq === state.useCaseSeq) panel.showUseCases(state.useCases, state.useCase);
    throw error;
  }
  if (seq !== state.useCaseSeq) return;
  state.useCase = id;
  state.files = files;
  localStorage.setItem(REMEMBER.useCase, id);
  panel.showColors(unique(useCaseModels().flatMap((m) => m.classes)));
  panel.showFiles(files, null);
  if (!files.length) { closeFile(); return; }
  const last = localStorage.getItem(REMEMBER.file);
  await openFile(files.some((f) => f.id === last) ? last : files[0].id);
}

/**
 * Ask the server to open its dialog for a folder, files or a model folder, and list what was added. The
 * dialog opens on the computer the server runs on; the page never sends a path.
 */
async function add(kind) {
  $("add").open = false;
  const useCase = state.useCase;
  setNotice({ folder: "Choose a folder in the window that opened.", files: "Choose one or more files in the window that opened.",
    model: "Choose a model folder (it holds a model.json) in the window that opened." }[kind]);
  let result;
  try {
    result = await api("/api/add", { kind, use_case: useCase });
  } catch (error) {
    setNotice("");
    throw error;
  }
  if (result.cancelled) { setNotice(""); return; }
  const refused = result.refused.length ? ` Not added: ${result.refused.join("; ")}.` : "";
  if (kind === "model") {
    const [models, useCases] = await Promise.all([api("/api/models"), api("/api/use-cases")]);
    setModels(models);
    state.useCases = useCases;
    panel.showUseCases(useCases, state.useCase);
    fillPaneChoices();
    redrawAll();
    setNotice(result.added ? "Model added. Choose it in a pane's list." : refused.trim() || "That model folder was added before.");
    return;
  }
  const [files, useCases] = await Promise.all([api(`/api/media?use_case=${encodeURIComponent(useCase)}`), api("/api/use-cases")]);
  state.useCases = useCases;
  if (useCase !== state.useCase) return; // another use case was opened meanwhile
  state.files = files;
  panel.showFiles(files, state.file ? state.file.id : null);
  setNotice((result.added === 1 ? "1 file added." : `${number(result.added)} files added.`) + refused);
  if (!state.file && files.length) await openFile(files[0].id);
}

/** Show no file, for a use case that has none yet; the file on screen is kept first. */
function closeFile() {
  keepCase();
  forgetRuns();
  clearSelection();
  setStale(false);
  state.counted = null;
  state.file = null;
  state.frame = 0;
  panes.forEach((p) => p.close());
  applyLayout();
  fillPaneChoices();
  showVideoBar();
  updateHint();
}

/**
 * Open a file: as it was left when it was open before, otherwise with the use case's line-up. The file
 * on screen stays until the new file's details arrive, and only the latest click counts.
 */
async function openFile(id) {
  const seq = ++state.fileSeq;
  const file = await api(`/api/media/${encodeURIComponent(id)}`);
  if (seq !== state.fileSeq) return;
  const carried = carriedView(file); // read before keepCase, while the file before is on screen
  keepCase();
  forgetRuns();
  clearSelection();
  setStale(false);
  setError("");
  setNotice("");
  state.counted = null;
  state.file = file;
  localStorage.setItem(REMEMBER.file, id);
  panel.markFile(id);
  const saved = state.cases.get(id);
  state.frame = saved ? saved.frame : 0;
  if (saved) panes.forEach((p, i) => { p.wanted = saved.panes[i].wanted; });
  else applyLayout();
  fillPaneChoices();
  panes.forEach((p) => p.open(file, saved ? saved.view : carried, state.frame));
  if (saved) {
    setLayout(saved.layout, false);
    restoreCase(saved);
  }
  showVideoBar();
  updateHint();
}

/** The view to open a new file at: the one on screen when both files are the same size, so a folder of like pictures keeps your place. */
function carriedView(file) {
  const before = state.file, current = caseView();
  if (!before || !current || !current.view) return null;
  return before.width === file.width && before.height === file.height ? current.view : null;
}

/** A pane's list changed: show the new choice on the region last run. */
function modelChosen(pane, id) {
  pane.wanted = id;
  pane.shown = id;
  pane.forget();
  pane.region = state.counted;
  if (id === MARKS) pane.render();
  else if (state.counted) runPane(pane, state.counted);
}

// ---- Each file keeps its view while the page is open ------------------------------------------

/** The open file's view: layout, frame, region, each pane's model and results, zoom and centre. */
function caseView() {
  if (!state.file) return null;
  const lead = leadPane();
  const open = !!itemOf(lead.viewer) && lead.ready === state.file.id;
  const centre = open ? lead.viewer.viewport.getCenter() : null;
  return {
    file: state.file.id, layout: state.layout, frame: state.frame, selection: state.selection, counted: state.counted,
    stale: state.stale, view: open ? { zoom: lead.viewer.viewport.getZoom(), x: centre.x, y: centre.y } : null,
    panes: panes.map((p) => p.snapshot()),
  };
}

function keepCase() {
  const current = caseView();
  if (!current) return;
  const before = state.cases.get(current.file);
  const kept = current.view || !before ? current : { ...current, view: before.view }; // left before it finished opening
  state.cases.delete(kept.file); // set again, so the Map's order is the order of use
  state.cases.set(kept.file, kept);
  while (state.cases.size > MAX_CASES) state.cases.delete(state.cases.keys().next().value);
}

function restoreCase(saved) {
  state.selection = saved.selection;
  state.counted = saved.counted;
  drawOutline();
  panes.forEach((p, i) => p.restore(saved.panes[i]));
  setStale(!!saved.stale);
  updateHint();
}

// ---- Split view: layout and linked pan and zoom -----------------------------------------------

/** Show count panes; chosen says the count came from your click, so later files keep it. */
function setLayout(count, chosen) {
  const before = state.layout;
  state.layout = count;
  if (chosen) {
    state.layoutChosen = true;
    localStorage.setItem(REMEMBER.layout, String(count));
  }
  $("panes").dataset.count = String(count);
  panes.forEach((p, i) => { p.el.hidden = i >= count; });
  document.querySelectorAll("#layout button").forEach((b) => b.setAttribute("aria-pressed", String(Number(b.dataset.count) === count)));
  fillPaneChoices();
  // A pane that comes into view shows the frame the others show
  if (state.file && state.file.kind === "video") panes.slice(before, count).forEach((p) => { if (p.frame !== state.frame) p.showFrame(state.frame); });
  redrawAll();
  requestAnimationFrame(() => follow(leadPane()));
}

let following = false; // set while the other panes copy the leader's view, so they do not lead in turn
let followPending = false;
/** Line the panes up with the leader at the next frame, once for any number of calls. */
function followSoon() {
  if (followPending) return;
  followPending = true;
  requestAnimationFrame(() => { followPending = false; follow(leadPane()); });
}

/**
 * Give every shown pane the leader's zoom and centre; all panes are the same size, so equal zoom is equal
 * scale. A pane still opening another file is left alone: it takes the view once it has opened.
 */
function follow(leader, immediately = true) {
  if (following || !itemOf(leader.viewer) || !leader.ready) return;
  following = true;
  const zoom = leader.viewer.viewport.getZoom(), centre = leader.viewer.viewport.getCenter();
  shownPanes().forEach((p) => {
    if (p === leader || !itemOf(p.viewer) || p.ready !== leader.ready) return;
    p.viewer.viewport.zoomTo(zoom, null, immediately);
    p.viewer.viewport.panTo(centre, immediately);
  });
  following = false;
}

/** Connect a pane's viewer: it leads the others while the pointer is on it, and it shows and edits the region. */
function wirePane(pane) {
  const viewer = pane.viewer;
  ["pointerenter", "pointerdown", "wheel"].forEach((e) => pane.view.addEventListener(e, () => { state.leader = pane; }, { passive: true }));
  const lead = (e) => { if (state.leader === pane) follow(pane, !!e.immediately); };
  viewer.addHandler("zoom", lead);
  viewer.addHandler("pan", lead);
  viewer.addHandler("resize", followSoon); // a pane resized after it took the view keeps the leader's scale
  viewer.addHandler("open", () => {
    pane.ready = pane.opened;
    drawOutline(); // opening a file removes the overlays, so the region is drawn again
    joinView(pane);
  });
  wireRegion(pane);
}

/** A pane that has just opened the file takes the leading pane's view, or leads when it is the first one open. */
function joinView(pane) {
  const lead = leadPane();
  if (lead === pane || lead.ready !== pane.ready || !itemOf(lead.viewer)) { follow(pane); return; }
  pane.viewer.viewport.zoomTo(lead.viewer.viewport.getZoom(), null, true);
  pane.viewer.viewport.panTo(lead.viewer.viewport.getCenter(), true);
}
