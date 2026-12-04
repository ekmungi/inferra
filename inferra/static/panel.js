// The side panel: the project picker, the project's files as thumbnails (one click opens a file),
// the display options and the class colours, which are kept in this browser.

const KIND_TAG = { video: "Video", slide: "Slide" };

class Panel {
  /** @param hooks {onProject(id), onFile(id), onOptions(), onColors()} */
  constructor(hooks) {
    this.hooks = hooks;
    this.picker = $("projects");
    this.picker.addEventListener("change", () => hooks.onProject(this.picker.value));
    this.thumbs = $("files");
    this.colorRows = $("color-rows");
    this.marks = $("show-marks");
    this.mistakes = $("only-mistakes");
    [this.marks, this.mistakes].forEach((box) => box.addEventListener("change", () => hooks.onOptions()));
    $("reset-colors").addEventListener("click", () => {
      resetColors();
      this.showColors(this.colorNames);
      hooks.onColors();
    });
    this.colorNames = [];
  }

  /** The display options: whether the models' panes show the marks, and whether only mistakes. */
  options() { return { marks: this.marks.checked, onlyMistakes: this.mistakes.checked }; }

  /** The projects in the picker, the open one chosen. A picker holds any number of names of any length in one line. */
  showProjects(projects, active) {
    this.picker.replaceChildren(...projects.map((project) => {
      const option = make("option", "", project.name);
      option.value = project.id;
      option.title = `${number(project.files)} files, ${number(project.models)} models`;
      return option;
    }));
    this.picker.value = active || "";
    const open = projects.find((p) => p.id === active);
    this.picker.title = open ? `${open.name}: ${number(open.files)} files, ${number(open.models)} models` : "";
  }

  /** The project's files as thumbnails, tagged when they are videos or slides, or carry marks. */
  showFiles(files, active) {
    $("file-count").textContent = files.length === 1 ? "1 file" : `${number(files.length)} files`;
    if (!files.length) {
      this.thumbs.replaceChildren(make("p", "muted small", "No files here yet. Use the picture button above to add a folder, pictures, videos or slides."));
      return;
    }
    this.thumbs.replaceChildren(...files.map((file) => {
      const button = make("button", "thumb");
      button.type = "button";
      button.dataset.id = file.id;
      button.title = file.name;
      const picture = make("img");
      picture.src = `/api/media/${encodeURIComponent(file.id)}/thumbnail`;
      picture.alt = "";
      picture.loading = "lazy";
      const name = make("span", "thumb-name", file.name.replace(/^.*\//, "").replace(/\.[^.]+$/, ""));
      button.append(picture, name);
      const tag = [KIND_TAG[file.kind] || "", file.marked ? "marked" : ""].filter(Boolean).join(", ");
      if (tag) button.append(make("span", "thumb-tag", classLabel(tag)));
      button.addEventListener("click", () => this.hooks.onFile(file.id));
      return button;
    }));
    this.markFile(active);
  }

  /** The project's models by name; one that cannot run is greyed, with the reason on hover. */
  showModels(models) {
    $("model-count").textContent = models.length === 1 ? "1 model" : `${number(models.length)} models`;
    $("model-list").replaceChildren(...models.map((m) => {
      const item = make("li", m.available ? "" : "off", m.available ? m.name : `${m.name} (cannot run)`);
      item.title = m.available ? m.description || m.name : m.error;
      return item;
    }));
  }

  markFile(id) {
    this.thumbs.querySelectorAll(".thumb").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.id === id)));
  }

  /** One row per class with two colour pickers: the models' marks and the people's marks. */
  showColors(names) {
    this.colorNames = names;
    this.colorRows.replaceChildren(...names.map((name) => {
      const row = make("tr");
      row.append(make("td", "label", classLabel(name)));
      ["found", "marked"].forEach((kind) => {
        const picker = make("input");
        picker.type = "color";
        picker.value = classColor(kind, name);
        picker.setAttribute("aria-label", `${classLabel(name)}: colour of the ${kind === "found" ? "models' marks" : "people's marks"}`);
        picker.addEventListener("input", () => { saveColor(kind, name, picker.value); this.hooks.onColors(); });
        const cell = make("td", "pick");
        cell.append(picker);
        row.append(cell);
      });
      return row;
    }));
  }
}
