// The strip of pictures: every file of the project in one line, a bar under each picture in which a shown model is wrong,
// the filter for those, and the steps to the next one. A thousand pictures stay quick, because each button is made once
// and a step changes only the two it touches.

const KIND_TAG = { video: "Video", slide: "Slide" };

class Strip {
  /** @param hooks {onFile(id), onDraw()}: a picture was chosen, and the strip shows other pictures or signs */
  constructor(hooks) {
    this.hooks = hooks;
    this.list = $("files");
    this.files = [];
    this.buttons = new Map(); // file id -> its button, in the strip or not
    this.wrong = new Map(); // file id -> {missed, wrong} of the shown models
    this.active = null;
    this.only = false;
    this.find = $("find");
    this.find.addEventListener("input", () => this.draw());
    $("all-files").addEventListener("click", () => this.filter(false));
    $("wrong-files").addEventListener("click", () => this.filter(true));
    $("file-before").addEventListener("click", () => this.step(-1));
    $("file-after").addEventListener("click", () => this.step(1));
    this.list.addEventListener("click", (event) => {
      const button = event.target.closest(".thumb");
      if (button) hooks.onFile(button.dataset.id);
    });
  }

  /** The files the filter and the search leave. */
  get shown() { return pictureList.shown(this.files, this.wrong, { only: this.only, find: this.find.value }); }

  filter(only) {
    this.only = only;
    this.draw();
  }

  /** Take a project's files, the open one active, or null. */
  show(files, active) {
    this.files = files;
    this.buttons = new Map(files.map((file) => [file.id, this.thumb(file)]));
    $("file-count").textContent = number(files.length);
    this.mark(active);
    this.draw();
  }

  /** Forget the filter and the search, for another project. */
  reset() {
    this.only = false;
    this.find.value = "";
    this.wrong = new Map();
  }

  thumb(file) {
    const button = make("button", "thumb");
    button.type = "button";
    button.dataset.id = file.id;
    const picture = make("img");
    picture.loading = "lazy"; // before src, so a thousand pictures are not asked for at once
    picture.decoding = "async";
    picture.alt = "";
    picture.src = `/api/media/${encodeURIComponent(file.id)}/thumbnail`;
    button.append(picture, make("span", "flags"));
    if (KIND_TAG[file.kind]) button.append(make("span", "thumb-tag", KIND_TAG[file.kind]));
    this.name(button, file);
    return button;
  }

  /** Say a file's name and its mistakes, for the pointer and for a screen reader. */
  name(button, file) {
    const wrong = this.wrong.get(file.id), parts = [file.name, file.marked ? "has human annotations" : ""];
    if (wrong) parts.push(wrong.missed ? `${number(wrong.missed)} missed` : "", wrong.wrong ? `${number(wrong.wrong)} false` : "", wrong.labels ? "wrong label" : "");
    const text = parts.filter(Boolean).join(", ");
    button.title = text;
    button.setAttribute("aria-label", text);
  }

  /** Take the mistakes of the shown models: Map(file id -> {missed, wrong, labels}); known says whether they were compared. */
  showMistakes(wrong, known) {
    this.wrong = wrong;
    this.files.forEach((file) => {
      const button = this.buttons.get(file.id), here = wrong.get(file.id);
      button.querySelector(".flags").replaceChildren(...(here && here.missed ? [make("i", "flag-missed")] : []), ...(here && (here.wrong || here.labels) ? [make("i", "flag-wrong")] : []));
      this.name(button, file);
    });
    $("wrong-count").textContent = known ? number(wrong.size) : "";
    $("wrong-files").hidden = !known;
    if (!known) this.only = false;
    this.draw();
  }

  /** Put the files that are shown into the strip, or say why there are none. */
  draw() {
    const shown = this.shown, at = this.list.scrollLeft;
    $("all-files").setAttribute("aria-pressed", String(!this.only));
    $("wrong-files").setAttribute("aria-pressed", String(this.only));
    const empty = !this.files.length ? "No files here yet. Use Add pictures to add a folder, pictures, videos or slides."
      : this.find.value.trim() ? "No picture has this name." : "No shown model is wrong in any picture.";
    this.list.replaceChildren(...(shown.length ? shown.map((file) => this.buttons.get(file.id)) : [make("p", "small strip-empty", empty)]));
    this.list.scrollLeft = at;
    [$("file-before"), $("file-after")].forEach((button) => { button.disabled = shown.length < 2; });
    this.reveal();
    this.hooks.onDraw();
  }

  /** Mark the open file in the strip and say its name. */
  mark(id) {
    const before = this.buttons.get(this.active), now = this.buttons.get(id);
    if (before) before.removeAttribute("aria-current");
    this.active = id;
    if (now) now.setAttribute("aria-current", "true");
    const file = this.files.find((f) => f.id === id);
    $("file-name").textContent = file ? file.name.replace(/^.*\//, "") : "";
    this.reveal();
  }

  /** Scroll the open picture into the strip when it is out of sight; nothing else moves. */
  reveal() {
    const now = this.buttons.get(this.active), list = this.list;
    if (!now || now.parentElement !== list) return;
    const left = now.offsetLeft, right = left + now.offsetWidth;
    if (left >= list.scrollLeft && right <= list.scrollLeft + list.clientWidth) return;
    list.scrollLeft = left - (list.clientWidth - now.offsetWidth) / 2;
  }

  /** Open the picture by steps further in the strip. */
  step(by) {
    const id = pictureList.next(this.shown, this.active, by);
    if (id && id !== this.active) { this.mark(id); this.hooks.onFile(id); } // marked at once, before the picture has come
  }
}
