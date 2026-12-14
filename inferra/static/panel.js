// The side panel: the project picker, the project's files as thumbnails (one click opens a file), its
// human annotation sets, the display options with the set the models' panes use, and the class colours,
// which are kept in this browser. Each section below the picker folds away from its heading, and the
// browser remembers which ones are folded.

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
    this.dim = $("dim-correct");
    this.overlap = $("by-overlap");
    this.areas = $("areas-strength");
    this.areas.value = String(Math.round(100 * pictureAreas.readStrength(localStorage.getItem(pictureAreas.STORE))));
    this.areas.addEventListener("input", () => {
      localStorage.setItem(pictureAreas.STORE, String(this.areas.value / 100));
      hooks.onOptions();
    });
    this.heat = { strength: $("heat-strength"), cut: $("heat-cut") };
    Object.entries(pictureHeat.read(localStorage.getItem(pictureHeat.STORE))).forEach(([name, value]) => {
      this.heat[name].value = String(Math.round(100 * value));
      this.heat[name].addEventListener("input", () => {
        localStorage.setItem(pictureHeat.STORE, pictureHeat.write(this.options().heat));
        hooks.onOptions();
      });
    });
    // The boxes start as they were left at the last visit, and each change is kept for the next
    const kept = display.read(localStorage.getItem(display.STORE));
    [[this.marks, kept.marks], [this.mistakes, kept.onlyMistakes], [this.dim, kept.dim], [this.overlap, kept.byOverlap]].forEach(([box, checked]) => {
      box.checked = checked;
      box.addEventListener("change", () => {
        localStorage.setItem(display.STORE, display.write(this.options()));
        hooks.onOptions();
      });
    });
    this.setPicker = $("marks-set");
    this.setPicker.addEventListener("change", () => this.chooseSet(this.setPicker.value));
    this.project = null; // the open project's id, for which the chosen set is kept
    this.setId = null; // the set the models' panes show and score against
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
    const hasMarks = !!(file && file.sets && file.sets.length);
    [this.marks, this.mistakes, this.dim, this.overlap, this.setPicker].forEach((box) => { box.disabled = !hasMarks; });
    $("display-body").classList.toggle("no-marks", !hasMarks);
    $("no-marks-note").hidden = hasMarks || !file;
  }

  /**
   * The display options: whether the models' panes show the marks, whether only mistakes, whether the correct
   * matches are dimmed, whether finds pair with annotations by the overlap of their shapes, how strongly areas
   * are drawn over the picture (0 to 1), how strongly heat maps are and the share of the strongest below which
   * nothing of them is drawn, and the set the models' panes use.
   */
  options() {
    return { marks: this.marks.checked, onlyMistakes: this.mistakes.checked, dim: this.dim.checked,
      byOverlap: this.overlap.checked, areaStrength: this.areas.value / 100,
      heat: { strength: this.heat.strength.value / 100, cut: this.heat.cut.value / 100 }, setId: this.setId };
  }

  /**
   * The project's human annotation sets: the list, with each set's count on the open file, and the picker
   * for the models' panes, shown when there is more than one set. The set chosen before for the project is
   * taken again. project: the open project from /api/projects, or null; file: the open file's details, or null.
   */
  showSets(project, file) {
    const sets = (project && project.sets) || [];
    this.project = project && project.id ? project.id : null;
    this.setId = humanSets.chosenSet(this.project, sets, humanSets.readStore(localStorage.getItem(humanSets.STORE)));
    this.setPicker.replaceChildren(...sets.map((s) => {
      const option = make("option", "", s.label);
      option.value = s.id;
      return option;
    }));
    this.setPicker.value = this.setId || "";
    $("marks-set-row").hidden = sets.length < 2;
    $("set-count").textContent = number(sets.length);
    const counted = file && file.kind !== "video"; // a video has no annotation sets
    const items = sets.map((s) => {
      const held = counted ? file.sets.find((f) => f.id === s.id) : null;
      const item = make("li", "set");
      item.append(make("span", "set-name", s.label), make("span", "set-line small muted", humanSets.setLine(s, counted ? (held ? held.marks.length : 0) : null, held ? held.labels : null)));
      return item;
    });
    $("set-list").replaceChildren(...(items.length ? items
      : [make("li", "small muted", "This project has no human annotations yet. Add them in Project settings, part 2.")]));
  }

  /** Use another set on the models' panes, keep the choice for the project, and redraw. */
  chooseSet(id) {
    this.setId = id;
    if (this.project) {
      const kept = humanSets.remember(humanSets.readStore(localStorage.getItem(humanSets.STORE)), this.project, id);
      localStorage.setItem(humanSets.STORE, JSON.stringify(kept));
    }
    this.hooks.onOptions();
  }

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
      item.append(make("span", "model-name", modelLabel(m)));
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
