// The page's state and choices: projects and files, and up to four panes that move together. choices.js lists what the
// panes can show, strip.js the pictures, results-screen.js the results, status.js fills the status bar, split.js shows and links the panes, region.js draws and edits the region,
// video.js plays and steps a video, and runs.js runs the models and starts the page.

const REMEMBER = { project: "inferra.project", file: "inferra.file" }; // kept between visits
const MAX_PANES = 4; // panes that fit beside each other in one line
const START_PANES = 3; // how many a project opens with, so that each head fits on one line; a tick adds one
const MAX_CASES = 12; // files kept with their results while the page is open; the least recently used goes beyond this
const state = {
  projects: [], project: null, files: [], file: null, models: {}, layout: 1,
  selection: null, drawing: false, stale: false, counted: null, frame: 0, leader: null,
  runSeq: 0, running: 0, group: null, cancelling: false, busyTimer: null, cancelSent: Promise.resolve(),
  cases: new Map(), // file id -> what the file showed when it was left
  projectSeq: 0, fileSeq: 0, // which click is the latest; an older click's answer is dropped
  asked: null, // {choice, beside}: what a link asked the panes to show, alone or beside the annotations, until the first file has it
  whole: true, // whether the panes show the whole picture, which they then keep when their size changes
  scores: null, scoresSeq: 0, // the stored models' objects over all pictures (object-scores), and the latest request
  lineUpFor: null, // the project whose starting layout the panes have taken; until then its first file takes it
};

function setNotice(text) { $("notice").textContent = text || ""; }
function setError(text) { $("error").textContent = text || ""; }
const fail = (error) => setError(error.message);

const panel = new Panel({
  onProject: (id) => openProject(id).catch(fail), onOptions: () => { redrawAll(); loadScores().catch(fail); }, onColors: () => redrawAll(),
});
const strip = new Strip({ onFile: (id) => openFile(id).catch(fail), onDraw: () => overview.refresh() });
const panes = [];
// The hooks call through arrows: the functions they name live in files that load after this one
const paneHooks = { onChoose: (p, id) => choosePane(p, id), onRun: (p) => runOne(p), options: () => panel.options(), onFrame: (f) => goToFrame(f),
  onMove: () => setDrawing(false),
  onResults: (answersId, output) => resultsScreen.open(answersId, output) };
for (let i = 0; i < MAX_PANES; i++) panes.push(new Pane(i, $("panes"), paneHooks));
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
/** The models the open project offers, in the order its project file lists them; a model the exporter did not
 * check is a copy marked unchecked, for this project only. */
const projectModels = () => {
  const unchecked = new Set(currentProject().unchecked || []);
  return [].concat(currentProject().models || []).map((id) => state.models[id]).filter(Boolean)
    .map((m) => (unchecked.has(m.id) ? { ...m, unchecked: true } : m));
};
/** The open file's human annotation sets, in the project's order: none for a video or when no file is open. */
const fileSets = () => (state.file ? state.file.sets : []);
/** The open project's sets of stored answers: what each model's own run saved for the pictures. */
const projectAnswers = () => pictureLabels.named(currentProject().answers || [], projectModels().length > 0);
const projectLayout = () => currentProject().layout || {};

/** Ask for the scores of every stored model over the project's pictures, for the set and the rule chosen in the panel.
 * The same question is not asked twice, and only the latest answer counts. */
async function loadScores() {
  const { setId, byOverlap } = panel.options(), asked = `${state.project}|${setId}|${byOverlap}`;
  if (state.scoresFor === asked) return;
  state.scoresFor = asked;
  const seq = ++state.scoresSeq;
  state.scores = null;
  if (state.project && projectAnswers().length && setId) {
    const query = new URLSearchParams({ reference: setId, overlap: String(byOverlap) });
    const scores = await api(`/api/projects/${encodeURIComponent(state.project)}/object-scores?${query}`).catch((error) => {
      if (seq === state.scoresSeq) state.scoresFor = null; // so that the next drawing asks again
      throw error;
    });
    if (seq !== state.scoresSeq) return;
    state.scores = { ...scores, answers: pictureLabels.named(scores.answers, projectModels().length > 0) };
  }
  showChoices();
  resultsScreen.refresh();
}

/** What the open project offers beside its pictures: the Run buttons, the sliders of maps and the class colours. */
function showProjectTools() {
  const models = projectModels(), project = currentProject();
  $("run-tools").hidden = !models.some((m) => m.available);
  const kinds = new Set([...models, ...projectAnswers(), ...(project.sets || [])].flatMap((held) => held.outputs || []).map((o) => o.kind));
  // Without a model to run, a project of other results holds no marks to explain
  $("display-body").hidden = !models.length && !overviewRows.holdsObjects(project);
  panel.showMaps({ areas: kinds.has("areas"), heat: kinds.has("heat") });
  const classes = unique([...models, ...projectAnswers(), ...(project.sets || [])].flatMap((held) => held.classes || []));
  setProjectClasses(classes);
  panel.showColors(classes);
}

/** Open a project: list its files and open the last one seen, or the first. Only the latest click counts. asked is
 * what a link asks the panes to show ({choice, beside}), which the project's first file then takes. */
async function openProject(id, asked = null) {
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
  state.asked = asked;
  state.lineUpFor = null; // the project's first file sets up the panes
  showStatus(currentProject());
  state.files = files;
  localStorage.setItem(REMEMBER.project, id);
  overview.remember(id);
  panel.showProjects(state.projects, id);
  panel.showSets(currentProject());
  state.scores = null;
  state.scoresFor = null;
  showProjectTools();
  strip.reset();
  strip.show(files, null);
  resultsScreen.forget();
  if (!files.length) { closeFile(); return; }
  const last = localStorage.getItem(REMEMBER.file);
  await openFile(files.some((f) => f.id === last) ? last : files[0].id);
  await loadScores(); // after the picture, which is what the reader waits for
}

/**
 * Ask the server to open its dialog for a folder, files or a model folder, and list what was added. The
 * dialog opens on the computer the server runs on; the page never sends a path.
 */
async function add(kind) {
  if (kind !== "model") $("add").open = false;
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
    showStatus(currentProject());
    panel.showProjects(projects, state.project);
    panel.showSets(currentProject());
    showProjectTools();
    fillPaneChoices();
    redrawAll();
    setNotice(result.added ? "Model added. Tick it to show it in a pane." : refused.trim() || "That model folder was added before.");
    return;
  }
  const [files, projects] = await Promise.all([api(`/api/media?project=${encodeURIComponent(project)}`), api("/api/projects")]);
  state.projects = projects;
  showStatus(currentProject());
  if (project !== state.project) return; // another project was opened meanwhile
  const before = new Set(state.files.map((f) => f.id)), added = files.find((f) => !before.has(f.id));
  state.files = files;
  strip.show(files, state.file ? state.file.id : null);
  state.scoresFor = null; // a new picture may have annotations and answers
  loadScores().catch(fail);
  if (added) await openFile(added.id); // the new picture is what the reader wants to see, not a search for it
  setNotice((result.added === 1 ? "1 file added." : `${number(result.added)} files added.`) + refused);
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

/** Close the open project, which is outside the data folder: it leaves the picker, and the next project opens.
 * Nothing on disk changes. A project in the data folder is always listed, so the menu does not offer this. */
async function closeProject() {
  $("new-project").open = false;
  const id = state.project;
  if (!id) return;
  const name = projectName(id);
  await api("/api/projects/close", { project: id });
  state.projects = await api("/api/projects");
  if (state.projects.length) await openProject(state.projects[0].id);
  else showNoProject();
  // Said after the next project opens, because opening its file clears the notice
  setNotice(`Project "${name}" is no longer listed. Its folder is unchanged; open the folder again to list it.`);
}

/** Show that no project is open, with how to open or make one. */
function showNoProject() {
  state.projectSeq++;
  state.project = null;
  state.files = [];
  localStorage.removeItem(REMEMBER.project);
  panel.showProjects([], null);
  strip.show([], null);
  panel.showSets(null);
  showProjectTools();
  state.scores = null;
  resultsScreen.forget();
  showStatus(null);
  closeFile();
  setNotice("No project is open. Open the menu at the top left to make a new project or open a project folder.");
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
  panel.showMarksState(null);
  strip.mark(null);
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
  panel.showMarksState(file);
  localStorage.setItem(REMEMBER.file, id);
  strip.mark(id);
  const saved = state.cases.get(id);
  state.frame = saved ? saved.frame : 0;
  if (state.lineUpFor !== state.project) {
    applyLayout();
    state.asked = null;
    state.lineUpFor = state.project;
  }
  fillPaneChoices();
  state.whole = !(saved ? saved.view : carried);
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

/** Show the panes ("pictures"), the "results", "all" pictures or the "projects". The panes keep what they show, so coming back moves nothing. */
function showView(view) {
  document.body.dataset.view = view;
  document.querySelectorAll("#views [data-view]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.view === (view === "all" ? "pictures" : view))));
  if (view === "results") resultsScreen.refresh();
  overview.refresh();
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
    stale: state.stale, view: open && !state.whole ? { zoom: lead.viewer.viewport.getZoom(), x: centre.x, y: centre.y } : null,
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
  // By what a pane shows, not by its place: ticks may have moved the panes since
  panes.forEach((p) => p.restore(saved.panes.find((kept) => kept.shown === p.shown)));
  setStale(!!saved.stale);
  updateHint();
}
