// The New project and Project settings window: a name, a note, where the project is saved, its pictures,
// videos and slides, and its models. Paths are chosen in the server's own dialog; the page only keeps the
// ids the server gives each choice, and sends those ids when the project is created or saved.

// shown holds the models ticked when the window opened, so the server applies only the person's changes
const pw = { mode: "new", place: null, files: [], modelFolders: [], order: [], shown: [], unchecked: [], extra: [],
  annotations: [], preview: null };
const DEFAULT_SET_LABEL = "Human annotations"; // the set imported annotations go into unless another is named

/** Open the window to make a new project ("new") or to change the open one ("settings"). */
function openProjectWindow(mode) {
  $("new-project").open = false;
  const project = mode === "settings" ? currentProject() : null;
  if (mode === "settings" && !project.id) return;
  Object.assign(pw, { mode, place: null, files: [], modelFolders: [], extra: [], annotations: [], preview: null,
    order: project ? [].concat(project.models || []) : [], shown: project ? [].concat(project.models || []) : [],
    unchecked: project ? [].concat(project.unchecked || []) : [] });
  $("pw-title").textContent = project ? `Project settings: ${project.name}` : "New project";
  $("pw-save").textContent = project ? "Save" : "Create the project";
  $("pw-name").value = project ? project.name : "";
  $("pw-note").value = project ? project.note || "" : "";
  $("pw-mpp").value = project && project.mpp ? String(project.mpp) : "";
  $("pw-place-row").hidden = !!project;
  $("pw-place").textContent = "Inferra's data folder";
  $("pw-files-now").textContent = project ? `${number(project.files)} files in the project now. Add more below.` : "";
  $("pw-error").textContent = "";
  $("pw-distance").value = "10";
  showSetLabels(project);
  showChosenFiles();
  showAnnotations();
  showModelTicks();
  $("project-window").showModal();
  $("pw-name").focus();
}

/** The set label field, set to the standard label, offering the labels of the sets the project has. */
function showSetLabels(project) {
  $("pw-set-label").value = DEFAULT_SET_LABEL;
  const labels = project ? (project.sets || []).filter((s) => s.section === "internal").map((s) => s.label) : [];
  $("pw-set-labels").replaceChildren(...unique(labels).map((label) => {
    const option = make("option", "");
    option.value = label;
    return option;
  }));
}

/** The set label as typed, trimmed; the standard label when nothing is typed. */
function setLabel() {
  return $("pw-set-label").value.trim() || DEFAULT_SET_LABEL;
}

/** The chosen folders and files, each with how many pictures, videos or slides it holds. */
function showChosenFiles() {
  $("pw-files").replaceChildren(...pw.files.flatMap((choice) => choice.items.map((item) => {
    const row = make("li", "");
    row.append(make("span", "", item.name), make("span", "muted small", item.files ? `${number(item.files)} files` : "no pictures, videos or slides"));
    return row;
  })));
}

/** Every model as a tick box; ticked ones keep the order in which they were ticked. */
function showModelTicks() {
  const known = [...Object.values(state.models), ...pw.extra.filter((m) => !state.models[m.id])];
  known.sort((a, b) => a.name.localeCompare(b.name));
  $("pw-models").replaceChildren(...known.map((model) => {
    const row = make("li", ""), label = make("label", model.available === false ? "cannot" : "");
    const box = make("input", "");
    box.type = "checkbox";
    box.checked = pw.order.includes(model.id);
    box.addEventListener("change", () => {
      pw.order = box.checked ? [...pw.order, model.id] : pw.order.filter((id) => id !== model.id);
    });
    label.title = model.available === false ? model.error : model.description || model.name;
    label.append(box, make("span", "", modelLabel({ ...model, unchecked: pw.unchecked.includes(model.id) })));
    row.append(label);
    return row;
  }));
}

/** Ask the server's dialog for a folder or files, a model folder, or the place for the project. */
async function chooseForWindow(kind) {
  $("pw-error").textContent = "";
  const result = await api("/api/choose", { kind });
  if (result.cancelled) return;
  if (kind === "place") {
    pw.place = result.choice;
    $("pw-place").textContent = result.items[0].name;
  } else if (kind === "model") {
    const item = result.items[0];
    if (item.error) { $("pw-error").textContent = item.error; return; }
    pw.modelFolders = [...pw.modelFolders, result.choice];
    pw.extra = [...pw.extra, { id: item.id, name: item.name }];
    if (!pw.order.includes(item.id)) pw.order = [...pw.order, item.id];
    showModelTicks();
  } else if (kind.startsWith("annotation")) {
    pw.annotations = [...pw.annotations, result];
    await previewAnnotations(true);
  } else {
    pw.files = [...pw.files, result];
    showChosenFiles();
    if (pw.annotations.length) await previewAnnotations(false);
  }
}

/** How the preview names the shape of the objects read: "as outlines", or "as a mix of points, boxes and outlines". */
function shapeText(shape) {
  return shape === "mixed" ? "as a mix of points, boxes and outlines" : `as ${shape || "points"}`;
}

/** The chosen annotation files and folders, and what reading them found. */
function showAnnotations() {
  $("pw-annotations").replaceChildren(...pw.annotations.flatMap((choice) => choice.items.map((item) => make("li", "", item.name))));
  const seen = pw.preview;
  $("pw-replace-row").hidden = !(seen && seen.have_marks);
  $("pw-replace").checked = false;
  if (!seen) { $("pw-preview").textContent = ""; return; }
  const classes = Object.entries(seen.classes).map(([cls, n]) => `${cls} ${number(n)}`).join(", ");
  const parts = [`${number(seen.objects)} objects on ${number(seen.pictures)} pictures (${classes || "no classes"}), ${shapeText(seen.shape)}.`];
  if (seen.without) parts.push(`${number(seen.without)} pictures have no annotations.`);
  if (seen.unmatched) parts.push(`${number(seen.unmatched)} annotated names fit no picture, such as ${seen.unmatched_sample.join(", ")}.`);
  parts.push(...seen.warnings);
  $("pw-preview").textContent = parts.join(" ");
  $("pw-replace-text").textContent = `Replace the annotations of ${number(seen.have_marks)} pictures that have some in this set already`;
}

/** Read the chosen annotations against the pictures on the server; large masks take a few seconds.
 * dropLast: the read follows a new annotation choice, which is taken back when it cannot be read. */
async function previewAnnotations(dropLast) {
  pw.preview = null;
  showAnnotations();
  $("pw-preview").textContent = "Reading the annotations…";
  try {
    pw.preview = await api("/api/annotations/preview", { annotations: pw.annotations.map((c) => c.choice),
      files: pw.files.map((c) => c.choice), project: pw.mode === "settings" ? state.project : null,
      distance: Number($("pw-distance").value) || 10, set_label: setLabel() });
  } catch (error) {
    if (dropLast) pw.annotations = pw.annotations.slice(0, -1);
    showAnnotations();
    $("pw-error").textContent = error.message;
    return;
  }
  showAnnotations();
}

/** Create the project, or save the open one's settings; a refusal keeps the window open with its reason. */
async function saveProjectWindow() {
  $("pw-error").textContent = "";
  const mpp = Number($("pw-mpp").value);
  const fromFolders = new Set(pw.extra.map((m) => m.id));
  const body = { name: $("pw-name").value, note: $("pw-note").value, mpp: mpp > 0 ? mpp : null,
    files: pw.files.map((c) => c.choice), models: pw.order.filter((id) => !fromFolders.has(id) || state.models[id]),
    model_folders: pw.modelFolders, imports: pw.preview ? [pw.preview.import] : [],
    distance: Number($("pw-distance").value) || 10, replace_marks: $("pw-replace").checked, set_label: setLabel() };
  let result;
  try {
    result = pw.mode === "new"
      ? await api("/api/projects", { ...body, place: pw.place })
      : await api("/api/projects/settings", { ...body, project: state.project, shown_models: pw.shown });
  } catch (error) {
    $("pw-error").textContent = error.message;
    return;
  }
  $("project-window").close();
  const [projects, models] = await Promise.all([api("/api/projects"), api("/api/models")]);
  state.projects = projects;
  setModels(models);
  const marks = result.marks && (result.marks.written || result.marks.skipped)
    ? ` Annotations saved in the set "${body.set_label}" for ${number(result.marks.written)} pictures${result.marks.skipped ? `, ${number(result.marks.skipped)} kept as they were` : ""}.` : "";
  const refused = (result.refused.length ? ` Not added: ${result.refused.join("; ")}.` : "") + marks;
  if (pw.mode === "new") {
    await openProject(result.id);
    setNotice(`Project "${projectName(result.id)}" is ready.${refused}`);
  } else {
    await refreshProject();
    if (state.file && result.marks && result.marks.written) await openFile(state.file.id); // show the new marks
    setNotice(`Settings of "${projectName(state.project)}" saved.${refused}`);
  }
}

/** Show the open project's files, models and colours again after its settings changed. */
async function refreshProject() {
  const project = state.project;
  const files = await api(`/api/media?project=${encodeURIComponent(project)}`);
  if (project !== state.project) return;
  state.files = files;
  showStatus(currentProject());
  panel.showProjects(state.projects, project);
  panel.showFiles(files, state.file ? state.file.id : null);
  panel.showSets(currentProject(), state.file);
  panel.showModels(projectModels());
  panel.showColors(unique(projectModels().flatMap((m) => m.classes)));
  fillPaneChoices();
  redrawAll();
  if (!state.file && files.length) await openFile(files[0].id);
}

document.querySelectorAll("[data-pw-kind]").forEach((b) => b.addEventListener("click", () => chooseForWindow(b.dataset.pwKind).catch(fail)));
$("pw-place-button").addEventListener("click", () => chooseForWindow("place").catch(fail));
$("pw-model-button").addEventListener("click", () => chooseForWindow("model").catch(fail));
$("pw-set-label").addEventListener("change", () => { if (pw.annotations.length) previewAnnotations(false).catch(fail); });
$("pw-cancel").addEventListener("click", () => $("project-window").close());
$("pw-form").addEventListener("submit", (e) => { e.preventDefault(); saveProjectWindow().catch(fail); });
