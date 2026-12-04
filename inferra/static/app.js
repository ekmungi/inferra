// The page's layout and choices: projects and files, and one, two or four panes that move together.
// region.js draws and edits the region, video.js plays and steps a video, and runs.js runs the models
// and starts the page.

const REMEMBER = { project: "inferra.project", file: "inferra.file", layout: "inferra.layout" }; // kept between visits
const LAYOUTS = [1, 2, 4];
const MAX_CASES = 12; // files kept with their results while the page is open; the least recently used goes beyond this
const state = {
  projects: [], project: null, files: [], file: null, models: {}, layout: 1, layoutChosen: false,
  selection: null, drawing: false, stale: false, counted: null, frame: 0, leader: null,
  runSeq: 0, running: 0, group: null, cancelling: false, busyTimer: null, cancelSent: Promise.resolve(),
  cases: new Map(), // file id -> what the file showed when it was left
  projectSeq: 0, fileSeq: 0, // which click is the latest; an older click's answer is dropped
  lineUpFor: null, // the project whose starting layout the panes have taken; until then its first file takes it
};

function setNotice(text) { $("notice").textContent = text || ""; }
function setError(text) { $("error").textContent = text || ""; }
const fail = (error) => setError(error.message);

const panel = new Panel({
  onProject: (id) => openProject(id).catch(fail), onFile: (id) => openFile(id).catch(fail),
  onOptions: () => redrawAll(), onColors: () => redrawAll(),
});
const panes = [];
// The hooks call through arrows: the functions they name live in files that load after this one
const paneHooks = { onModel: (p, id) => modelChosen(p, id), options: () => panel.options(), onFrame: (f) => goToFrame(f),
  onMove: () => setDrawing(false) };
for (let i = 0; i < LAYOUTS[LAYOUTS.length - 1]; i++) panes.push(new Pane(i, $("panes"), paneHooks));
const shownPanes = () => panes.slice(0, state.layout);
/** The pane the others follow: the one the pointer was last on, or the first. */
const leadPane = () => (state.leader && !state.leader.el.hidden ? state.leader : panes[0]);

function redrawAll() { panes.forEach((p) => p.render()); }

// ---- Projects, files and the panes' models ---------------------------------------------------

function setModels(models) {
  state.models = Object.fromEntries(models.map((m) => [m.id, m]));
  setModelColors(models);
}

const currentProject = () => state.projects.find((u) => u.id === state.project) || {};
/** The models the open project offers, in the order its project file lists them. */
const projectModels = () => [].concat(currentProject().models || []).map((id) => state.models[id]).filter(Boolean);
const fileMarked = () => !!(state.file && state.file.marks.length);
const projectLayout = () => currentProject().layout || {};

/** A model for a pane whose choice cannot be shown: the first runnable model no other pane shows. */
function standIn(pane, models) {
  const taken = new Set(shownPanes().filter((p) => p !== pane).map((p) => p.wanted));
  return (models.find((m) => m.available && !taken.has(m.id)) || models.find((m) => m.available) || { id: "" }).id;
}

/** The line-up a file opens with: the project's layout.json, then the marks, then the runnable models. */
function lineUp() {
  const models = projectModels();
  const named = (projectLayout().line_up || []).filter((id) => id === MARKS || models.some((m) => m.id === id));
  return unique([...named, ...(fileMarked() ? [MARKS] : []), ...models.filter((m) => m.available).map((m) => m.id)]);
}

/** Give every pane its list and its shown choice for the open file. */
function fillPaneChoices() {
  const models = projectModels();
  panes.forEach((p) => p.setChoices(models, fileMarked(), standIn(p, models)));
}

/**
 * The project's starting layout, for the first file it opens: the line-up, and the number of panes that
 * layout.json sets, or else enough for the line-up unless you chose a number.
 */
function applyLayout() {
  const line = lineUp();
  panes.forEach((p, i) => { p.wanted = line[i] || line[line.length - 1] || null; });
  const fits = LAYOUTS.find((n) => n >= line.length) || LAYOUTS[LAYOUTS.length - 1]; // enough panes for every choice
  const fixed = projectLayout().panes;
  // A project's layout.json may name models that are not here; it never gets more panes than there are choices
  if (fixed) setLayout(Math.min(fixed, fits), false);
  else if (!state.layoutChosen) setLayout(fits, false);
}

/** Open a project: list its files and open the last one seen, or the first. Only the latest click counts. */
async function openProject(id) {
  const seq = ++state.projectSeq;
  panel.showProjects(state.projects, id);
  let files;
  try {
    files = await api(`/api/media?project=${encodeURIComponent(id)}`);
  } catch (error) {
    if (seq === state.projectSeq) panel.showProjects(state.projects, state.project);
    throw error;
  }
  if (seq !== state.projectSeq) return;
  state.project = id;
  state.lineUpFor = null; // the project's first file sets up the panes
  state.files = files;
  localStorage.setItem(REMEMBER.project, id);
  panel.showColors(unique(projectModels().flatMap((m) => m.classes)));
  panel.showModels(projectModels());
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
  const project = state.project;
  setNotice({ folder: "Choose a folder in the window that opened.", files: "Choose one or more files in the window that opened.",
    model: "Choose a model folder (it holds a model.json) in the window that opened." }[kind]);
  let result;
  try {
    result = await api("/api/add", { kind, project });
  } catch (error) {
    setNotice("");
    throw error;
  }
  if (result.cancelled) { setNotice(""); return; }
  const refused = result.refused.length ? ` Not added: ${result.refused.join("; ")}.` : "";
  if (kind === "model") {
    const [models, projects] = await Promise.all([api("/api/models"), api("/api/projects")]);
    setModels(models);
    state.projects = projects;
    panel.showProjects(projects, state.project);
    panel.showModels(projectModels());
    panel.showColors(unique(projectModels().flatMap((m) => m.classes)));
    fillPaneChoices();
    redrawAll();
    setNotice(result.added ? "Model added. Choose it in a pane's list." : refused.trim() || "That model folder was added before.");
    return;
  }
  const [files, projects] = await Promise.all([api(`/api/media?project=${encodeURIComponent(project)}`), api("/api/projects")]);
  state.projects = projects;
  if (project !== state.project) return; // another project was opened meanwhile
  state.files = files;
  panel.showFiles(files, state.file ? state.file.id : null);
  setNotice((result.added === 1 ? "1 file added." : `${number(result.added)} files added.`) + refused);
  if (!state.file && files.length) await openFile(files[0].id);
}

/** Make a new project (a folder in the data folder) and open it; a refused name is explained in the form. */
async function createProject(name) {
  $("project-error").textContent = "";
  let made;
  try {
    made = await api("/api/projects", { name });
  } catch (error) {
    $("project-error").textContent = error.message;
    $("project-name").focus();
    return;
  }
  $("new-project").open = false;
  $("project-name").value = "";
  state.projects = await api("/api/projects");
  await openProject(made.id);
  setNotice(`Project "${projectName(made.id)}" is ready. Add its pictures, videos or slides with the picture button.`);
}

/** Ask the server to open its folder dialog, and open the folder chosen as a project. */
async function openFolder() {
  $("new-project").open = false;
  setNotice("Choose a project folder in the window that opened.");
  let result;
  try {
    result = await api("/api/projects/open", {});
  } catch (error) {
    setNotice("");
    throw error;
  }
  if (result.cancelled) { setNotice(""); return; }
  state.projects = await api("/api/projects");
  await openProject(result.id);
  setNotice(`Project "${projectName(result.id)}" is open.`);
}

/** Close the open project: it leaves the picker, and the next project opens. Nothing on disk changes. */
async function closeProject() {
  $("new-project").open = false;
  const id = state.project;
  if (!id) return;
  const name = projectName(id);
  await api("/api/projects/close", { project: id });
  state.projects = await api("/api/projects");
  setNotice(`Project "${name}" is closed. Open it again with the folder button.`);
  if (state.projects.length) await openProject(state.projects[0].id);
  else showNoProject();
}

/** Show that no project is open, with how to open or make one. */
function showNoProject() {
  state.projectSeq++;
  state.project = null;
  state.files = [];
  localStorage.removeItem(REMEMBER.project);
  panel.showProjects([], null);
  panel.showFiles([], null);
  panel.showModels([]);
  panel.showColors([]);
  closeFile();
  setNotice("No project is open. Use the folder button to make a new project or open a project folder.");
}

/** How the page names a project, as the server does: "viral-plaques" becomes "Viral plaques". */
function projectName(id) {
  const found = state.projects.find((p) => p.id === id);
  return found ? found.name : id;
}

/** Show no file, for a project that has none yet; the file on screen is kept first. */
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
 * Open a file in the panes as they are: the number of panes and each pane's choice stay while you move
 * between files, and only a project's first file takes the project's starting layout. A file open before
 * gets back its frame, its region and the results of the panes that still show the same model. The file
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
  if (state.lineUpFor !== state.project) {
    applyLayout();
    state.lineUpFor = state.project;
  }
  fillPaneChoices();
  panes.forEach((p) => p.open(file, saved ? saved.view : carried, state.frame));
  if (saved) restoreCase(saved);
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

/** The open file's view: frame, region, each pane's model and results, zoom and centre. */
function caseView() {
  if (!state.file) return null;
  const lead = leadPane();
  const open = !!itemOf(lead.viewer) && lead.ready === state.file.id;
  const centre = open ? lead.viewer.viewport.getCenter() : null;
  return {
    file: state.file.id, frame: state.frame, selection: state.selection, counted: state.counted,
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
  ["pointerenter", "pointerdown", "wheel", "focusin"].forEach((e) => pane.view.addEventListener(e, () => { state.leader = pane; }, { passive: true }));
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
