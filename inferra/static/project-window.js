// The New project and Project settings window: a name, a note, where the project is saved, its pictures,
// videos and slides, and its models. Paths are chosen in the server's own dialog; the page only keeps the
// ids the server gives each choice, and sends those ids when the project is created or saved.

const pw = { mode: "new", place: null, files: [], modelFolders: [], order: [], extra: [] };

/** Open the window to make a new project ("new") or to change the open one ("settings"). */
function openProjectWindow(mode) {
  $("new-project").open = false;
  const project = mode === "settings" ? currentProject() : null;
  if (mode === "settings" && !project.id) return;
  Object.assign(pw, { mode, place: null, files: [], modelFolders: [], extra: [],
    order: project ? [].concat(project.models || []) : [] });
  $("pw-title").textContent = project ? `Project settings: ${project.name}` : "New project";
  $("pw-save").textContent = project ? "Save" : "Create the project";
  $("pw-name").value = project ? project.name : "";
  $("pw-note").value = project ? project.note || "" : "";
  $("pw-mpp").value = project && project.mpp ? String(project.mpp) : "";
  $("pw-place-row").hidden = !!project;
  $("pw-place").textContent = "Inferra's data folder";
  $("pw-files-now").textContent = project ? `${number(project.files)} files in the project now. Add more below.` : "";
  $("pw-error").textContent = "";
  showChosenFiles();
  showModelTicks();
  $("project-window").showModal();
  $("pw-name").focus();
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
    label.append(box, make("span", "", model.available === false ? `${model.name} (cannot run)` : model.name));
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
  } else {
    pw.files = [...pw.files, result];
    showChosenFiles();
  }
}

/** Create the project, or save the open one's settings; a refusal keeps the window open with its reason. */
async function saveProjectWindow() {
  $("pw-error").textContent = "";
  const mpp = Number($("pw-mpp").value);
  const fromFolders = new Set(pw.extra.map((m) => m.id));
  const body = { name: $("pw-name").value, note: $("pw-note").value, mpp: mpp > 0 ? mpp : null,
    files: pw.files.map((c) => c.choice), models: pw.order.filter((id) => !fromFolders.has(id) || state.models[id]),
    model_folders: pw.modelFolders };
  let result;
  try {
    result = pw.mode === "new"
      ? await api("/api/projects", { ...body, place: pw.place })
      : await api("/api/projects/settings", { ...body, project: state.project });
  } catch (error) {
    $("pw-error").textContent = error.message;
    return;
  }
  $("project-window").close();
  const [projects, models] = await Promise.all([api("/api/projects"), api("/api/models")]);
  state.projects = projects;
  setModels(models);
  const refused = result.refused.length ? ` Not added: ${result.refused.join("; ")}.` : "";
  if (pw.mode === "new") {
    await openProject(result.id);
    setNotice(`Project "${projectName(result.id)}" is ready.${refused}`);
  } else {
    await refreshProject();
    setNotice(`Settings of "${projectName(state.project)}" saved.${refused}`);
  }
}

/** Show the open project's files, models and colours again after its settings changed. */
async function refreshProject() {
  const project = state.project;
  const files = await api(`/api/media?project=${encodeURIComponent(project)}`);
  if (project !== state.project) return;
  state.files = files;
  panel.showProjects(state.projects, project);
  panel.showFiles(files, state.file ? state.file.id : null);
  panel.showModels(projectModels());
  panel.showColors(unique(projectModels().flatMap((m) => m.classes)));
  fillPaneChoices();
  redrawAll();
  if (!state.file && files.length) await openFile(files[0].id);
}

document.querySelectorAll("[data-pw-kind]").forEach((b) => b.addEventListener("click", () => chooseForWindow(b.dataset.pwKind).catch(fail)));
$("pw-place-button").addEventListener("click", () => chooseForWindow("place").catch(fail));
$("pw-model-button").addEventListener("click", () => chooseForWindow("model").catch(fail));
$("pw-cancel").addEventListener("click", () => $("project-window").close());
$("pw-form").addEventListener("submit", (e) => { e.preventDefault(); saveProjectWindow().catch(fail); });
