// What stands in the panes: the line-up a file opens with, the number of panes, and the choice in each. The ticks of the
// side panel, the list in a pane's head and the number buttons all change the same line of panes.

/** A model for a pane whose choice cannot be shown: the first runnable model no other pane shows, or none, because
 * the same model twice tells nothing. */
function standIn(pane, models) {
  const taken = new Set(shownPanes().filter((p) => p !== pane).map((p) => p.wanted));
  return (models.find((m) => m.available && !taken.has(m.id)) || { id: "" }).id;
}

/**
 * The line-up a file opens with: the project's layout.json, then the file's first human annotation set, then
 * the project's stored answers, then the runnable models. The human annotations a layout.json names are the
 * file's first set. A link asks for one run's stored answers beside the annotations, or for one model alone.
 */
function lineUp() {
  const models = projectModels();
  const first = fileSets()[0];
  const marks = first ? humanSets.choiceOf(first.id) : MARKS;
  if (state.asked) return [...(first && state.asked.beside ? [marks] : []), state.asked.choice];
  const named = (projectLayout().line_up || []).filter((id) => id === MARKS || models.some((m) => m.id === id))
    .map((id) => (id === MARKS ? marks : id));
  return unique([...named, ...(first ? [marks] : []), ...projectAnswers().map((a) => pictureLabels.choiceOf(a.id)),
    ...models.filter((m) => m.available).map((m) => m.id)]);
}

/** Give every pane its list and its shown choice for the open file. */
function fillPaneChoices() {
  const models = projectModels();
  panes.forEach((p) => p.setChoices(models, fileSets(), standIn(p, models), projectAnswers()));
  showChoices();
  showPaneCount();
}

/** Draw the ticks, and the strip's mistakes, for what the panes show now. */
function showChoices() {
  const shown = shownPanes().map((p) => p.shown), project = { ...currentProject(), answers: projectAnswers() };
  choices.show({ project, models: projectModels(), file: state.file, scores: state.scores, shown, onToggle: toggleChoice });
  const answers = projectAnswers().filter((a) => shown.includes(pictureLabels.choiceOf(a.id))).map((a) => a.id);
  strip.showMistakes(pictureList.mistakes(state.scores, answers), pictureList.judged(state.scores, currentProject()));
}

/** Let the hidden pane at this place show a choice: the hidden pane that holds its result still, or else a fresh one. */
function giveNextPane(id, at) {
  const kept = panes.findIndex((p, i) => i >= at && p.shown === id && p.results.size);
  if (kept >= 0) { panes.splice(at, 0, ...panes.splice(kept, 1)); return; }
  panes[at].wanted = id;
  panes[at].forget();
}

/** Tick or untick a choice: a new one takes the next pane, and one that goes leaves the others in their order. */
function toggleChoice(id) {
  const at = shownPanes().findIndex((p) => p.shown === id);
  if (at < 0 && state.layout === MAX_PANES) { setNotice(`${MAX_PANES} panes are shown. Untick one first.`); return; }
  if (at >= 0 && state.layout === 1) { setNotice("One pane always stays. Tick another one first."); return; }
  if (at >= 0) {
    panes.push(...panes.splice(at, 1)); // the freed pane waits at the end of the line
    setLayout(state.layout - 1);
    stopHiddenRuns();
    return;
  }
  giveNextPane(id, state.layout);
  setLayout(state.layout + 1);
  runNewPanes([panes[state.layout - 1]]);
}

/**
 * The project's starting layout, for the first file it opens: the line-up, and the number of panes that
 * layout.json sets, or else enough for the line-up.
 */
function applyLayout() {
  const line = lineUp();
  panes.forEach((p, i) => { p.wanted = line[i] || line[line.length - 1] || null; });
  const fits = Math.min(START_PANES, Math.max(1, line.length)); // a pane for every choice, as far as they fit
  const fixed = projectLayout().panes;
  // A project's layout.json may name models that are not here; it never gets more panes than there are choices
  // A link to one run wins over the project's layout
  setLayout(fixed && !state.asked ? Math.min(fixed, MAX_PANES, Math.max(1, line.length)) : fits);
}

/** Everything the panes can show for the open file, in the order new panes take it. */
const offeredChoices = () => unique([...lineUp(), ...fileSets().map((s) => humanSets.choiceOf(s.id))]).filter((id) => id !== MARKS);

/** Draw the number buttons: the number shown is pressed, and one with nothing left to show is off and says so. */
function showPaneCount() {
  const shown = shownPanes().map((p) => p.shown).filter(Boolean), most = paneMenu.most(offeredChoices(), shown, MAX_PANES);
  document.querySelectorAll("#pane-count button").forEach((b) => {
    const count = Number(b.dataset.count);
    b.setAttribute("aria-pressed", String(count === state.layout));
    b.disabled = !state.file || (count > most && count !== state.layout);
    b.title = state.file && count > most ? `There ${most === 1 ? "is one thing" : `are ${most} things`} to show for this file. Add a model for another pane.`
      : count === 1 ? "Show one pane" : `Show ${count} panes beside each other`;
  });
}

const ROWS_STORE = "inferra.rows"; // in how many rows the panes stand, by their number

/** Let the shown panes stand in the rows chosen for their number, and draw the two buttons. */
function showRows() {
  const rows = paneMenu.rowsFor(localStorage.getItem(ROWS_STORE), state.layout);
  $("panes").dataset.rows = String(rows);
  document.querySelectorAll("#pane-rows button").forEach((b) => {
    b.setAttribute("aria-pressed", String(Number(b.dataset.rows) === rows));
    b.disabled = state.layout < 2;
  });
}

/** Show this many panes: fewer drop the last ones, and more take the next things that no pane shows yet. */
function choosePaneCount(count) {
  if (!state.file || count === state.layout) return;
  const before = state.layout;
  const added = paneMenu.next(offeredChoices(), shownPanes().map((p) => p.shown), count - before);
  added.forEach((id, i) => giveNextPane(id, before + i));
  setLayout(count < before ? count : before + added.length);
  stopHiddenRuns();
  runNewPanes(panes.slice(before, before + added.length));
}

/** The list of a pane chose something: the pane shows it, on the region last run. When another pane shows it already, the
 * two panes change places, because the same thing twice tells nothing. */
function choosePane(pane, id) {
  const at = panes.indexOf(pane), other = shownPanes().findIndex((p) => p !== pane && p.shown === id);
  if (other >= 0) {
    [panes[at], panes[other]] = [panes[other], panes[at]];
    setLayout(state.layout);
    return;
  }
  stopRuns([pane]);
  pane.wanted = id;
  pane.forget();
  fillPaneChoices();
  runNewPanes([pane]);
}

document.querySelectorAll("#pane-count button").forEach((b) => b.addEventListener("click", () => choosePaneCount(Number(b.dataset.count))));
document.querySelectorAll("#pane-rows button").forEach((b) => b.addEventListener("click", () => {
  localStorage.setItem(ROWS_STORE, paneMenu.withRows(localStorage.getItem(ROWS_STORE), state.layout, Number(b.dataset.rows)));
  showRows();
}));
// An arrow key opens a pane's list: on a closed list the browser would choose, and so run, the next thing at every press
panes.forEach(({ title }) => title.addEventListener("keydown", (e) => {
  if (!["ArrowDown", "ArrowUp"].includes(e.key) || e.altKey || !title.showPicker) return;
  e.preventDefault();
  title.showPicker();
}));
