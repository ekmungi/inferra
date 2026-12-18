// The side panel and the menu of the project: the projects, the human annotation set to compare with, the legend that
// switches the marks, the display options, and the class colours, which are kept in this browser. choices.js lists the
// models and sets that fill the panes, and strip.js the pictures.

class Panel {
  /** @param hooks {onProject(id), onOptions(), onColors()} */
  constructor(hooks) {
    this.hooks = hooks;
    wireFolds();
    this.colorRows = $("color-rows");
    this.kinds = markKinds.read(localStorage.getItem(markKinds.STORE));
    this.switches = [...document.querySelectorAll("#marks [data-mark]")];
    this.switches.forEach((button) => button.addEventListener("click", () => this.switchKind(button.dataset.mark)));
    this.showKinds();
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
    [[this.mistakes, kept.onlyMistakes], [this.dim, kept.dim], [this.overlap, kept.byOverlap]].forEach(([box, checked]) => {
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
  }

  /** Show or hide one kind of marks, keep the choice, and redraw. */
  switchKind(kind) {
    this.kinds = markKinds.toggled(this.kinds, kind);
    localStorage.setItem(markKinds.STORE, markKinds.write(this.kinds));
    this.showKinds();
    this.hooks.onOptions();
  }

  showKinds() { this.switches.forEach((button) => button.setAttribute("aria-pressed", String(this.kinds[button.dataset.mark]))); }

  /** Offer the sliders of the maps the open project's models or sets give: areas and heat, each true or false. */
  showMaps({ areas, heat }) {
    $("maps").hidden = !areas && !heat;
    $("areas-row").hidden = !areas;
    document.querySelectorAll(".heat-row").forEach((row) => { row.hidden = !heat; });
  }

  /** Grey out the options about marks when the open file has none, and say why when a file is open.
   * file: the open file's details, or null when no file is open. */
  showMarksState(file) {
    const hasMarks = !!(file && file.sets && file.sets.length);
    [this.mistakes, this.dim, this.overlap, this.setPicker].forEach((box) => { box.disabled = !hasMarks; });
    // The distance is said at the ring, whose size it is: one distance for the set, or none when sets differ
    const distances = hasMarks ? unique(file.sets.map((s) => s.distance)) : [];
    $("ring-switch").querySelector("span").textContent = distances.length === 1 ? `${number(distances[0])} px around an annotation` : "Around an annotation";
    $("display-body").classList.toggle("no-marks", !hasMarks);
    $("no-marks-note").hidden = hasMarks || !file;
  }

  /**
   * The display options: whether the models' panes show human annotations at all, which kinds of marks, whether only mistakes, whether the correct
   * matches are dimmed, whether finds pair with annotations by the overlap of their shapes, how strongly areas
   * are drawn over the picture (0 to 1), how strongly heat maps are and the share of the strongest below which
   * nothing of them is drawn, and the set the models' panes use.
   */
  options() {
    return { marks: this.kinds.ring || this.kinds.missed, kinds: this.kinds, onlyMistakes: this.mistakes.checked, dim: this.dim.checked,
      byOverlap: this.overlap.checked, areaStrength: this.areas.value / 100,
      heat: { strength: this.heat.strength.value / 100, cut: this.heat.cut.value / 100 }, setId: this.setId };
  }

  /**
   * The picker of the human annotation set the models' panes use, shown when there is more than one. The set chosen
   * before for the project is taken again. project: the open project from /api/projects, or null.
   */
  showSets(project) {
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

  /** The projects in the menu behind the project's name, the open one marked. */
  showProjects(projects, active) {
    const open = projects.find((p) => p.id === active);
    $("project-name").textContent = open ? open.name : "No project";
    $("project-list").replaceChildren(...projects.map((project) => {
      const button = make("button", "project");
      button.type = "button";
      button.setAttribute("aria-pressed", String(project.id === active));
      const held = `${number(project.files)} ${project.files === 1 ? "file" : "files"}`;
      button.append(make("span", "choice-name", project.name), make("span", "small quiet num", held));
      button.addEventListener("click", () => { $("new-project").open = false; this.hooks.onProject(project.id); });
      return button;
    }));
  }

  /** One row per class with two colour pickers: the models' marks and the people's marks. */
  showColors(names) {
    this.colorNames = names;
    $("colours").hidden = names.length < 2; // one class is drawn white, so there is nothing to choose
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
