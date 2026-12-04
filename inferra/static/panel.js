// The side panel: one tab per use case, the use case's files as thumbnails (one click opens a file),
// the display options and the class colours, which are kept in this browser.

const KIND_TAG = { video: "Video", slide: "Slide" };

class Panel {
  /** @param hooks {onUseCase(id), onFile(id), onOptions(), onColors()} */
  constructor(hooks) {
    this.hooks = hooks;
    this.tabs = $("use-cases");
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

  showUseCases(useCases, active) {
    this.tabs.replaceChildren(...useCases.map((useCase) => {
      const tab = make("button", "tab", useCase.name);
      tab.type = "button";
      tab.setAttribute("role", "tab");
      tab.setAttribute("aria-selected", String(useCase.id === active));
      tab.title = `${number(useCase.files)} files, ${number(useCase.models)} models`;
      tab.addEventListener("click", () => this.hooks.onUseCase(useCase.id));
      return tab;
    }));
  }

  /** The use case's files as thumbnails, tagged when they are videos or slides, or carry marks. */
  showFiles(files, active) {
    $("file-count").textContent = files.length === 1 ? "1 file" : `${number(files.length)} files`;
    if (!files.length) {
      this.thumbs.replaceChildren(make("p", "muted small", "No files here yet. Press + to add a folder, pictures or videos."));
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
