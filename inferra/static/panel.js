// The side panel: the project picker, the project's files as thumbnails (one click opens a file),
// the display options and the class colours, which are kept in this browser. Each section below the
// picker folds away from its heading, and the browser remembers which ones are folded.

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
    this.wireSections();
  }

  /** Each section's heading folds it away or opens it again; the browser remembers which are folded. */
  wireSections() {
    let folded = readFolded(localStorage.getItem(FOLD_STORE));
    document.querySelectorAll(".block-toggle").forEach((button) => {
      const block = button.closest(".block");
      const body = $(button.getAttribute("aria-controls"));
      const show = (open) => {
        button.setAttribute("aria-expanded", String(open));
        block.classList.toggle("folded", !open);
        body.hidden = !open;
      };
      show(!folded.includes(block.dataset.block));
      button.addEventListener("click", () => {
        const open = button.getAttribute("aria-expanded") !== "true";
        show(open);
        folded = withFold(folded, block.dataset.block, !open);
        localStorage.setItem(FOLD_STORE, JSON.stringify(folded));
      });
    });
  }

  /** Grey out the options about marks when the open file has none, and say why when a file is open.
   * file: the open file's details, or null when no file is open. */
  showMarksState(file) {
    const hasMarks = !!(file && file.marks && file.marks.length);
    [this.marks, this.mistakes].forEach((box) => { box.disabled = !hasMarks; });
    $("display-body").classList.toggle("no-marks", !hasMarks);
    $("no-marks-note").hidden = hasMarks || !file;
  }

  /** The display options: whether the models' panes show the marks, and whether only mistakes. */
  options() { return { marks: this.marks.checked, onlyMistakes: this.mistakes.checked }; }

  /** The projects in the picker, the open one chosen. A picker holds any number of names of any length in one line. */
  showProjects(projects, active) {
    this.picker.replaceChildren(...projects.map((project) => {
      const option = make("option", "", project.name);
      option.value = project.id;
      option.title = `${number(project.files)} files, ${number((project.models || []).length)} models`;
      return option;
    }));
    this.picker.value = active || "";
    const open = projects.find((p) => p.id === active);
    this.picker.title = open ? `${open.name}: ${number(open.files)} files, ${number((open.models || []).length)} models` : "";
  }

  /** The project's files as thumbnails: tagged when they are videos or slides, with a ring when they carry marks. */
  showFiles(files, active) {
    $("file-count").textContent = number(files.length);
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
      if (KIND_TAG[file.kind]) button.append(make("span", "thumb-tag", KIND_TAG[file.kind]));
      if (file.marked) {
        button.append(make("span", "thumb-marked"));
        button.title = `${file.name} (has human annotations)`;
      }
      button.addEventListener("click", () => this.hooks.onFile(file.id));
      return button;
    }));
    this.markFile(active);
  }

  /** The project's models by name; one that cannot run is greyed, with the reason on hover. */
  showModels(models) {
    $("model-count").textContent = number(models.length);
    $("model-list").replaceChildren(...models.map((m) => {
      const item = make("li", m.available ? "" : "off");
      item.append(make("span", "model-name", m.available ? m.name : `${m.name} (cannot run)`));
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
        picker.setAttribute("aria-label", `${classLabel(name)}: colour of the ${kind === "found" ? "models' finds" : "human annotations"}`);
        picker.addEventListener("input", () => { saveColor(kind, name, picker.value); this.hooks.onColors(); });
        const cell = make("td", "pick");
        cell.append(picker);
        row.append(cell);
      });
      return row;
    }));
  }
}
