// One pane: its own viewer, its own choice of model, what the model found, and a results card. All panes
// show the same file and the same video frame, move together and run on the same region.

const MARKS = "marks"; // the pane choice that shows people's marks instead of a model (inferra.plugins.RESERVED_ID)
const SMALL_PICTURE = 2048; // a picture no larger than this may be enlarged further than a slide
const SPARK = { width: 220, height: 34 };
const SEEN_TEXT = { "seen": "Seen in training", "not seen": "Not seen in training", "may have been seen": "May have been seen" };
const SEEN_TITLE = {
  "seen": "This model learned from this file, so its results here are not a fair test.",
  "not seen": "This model never trained on this file.",
  "may have been seen": "This model may have trained on this file; its training data is not fully known.",
};
const SEEN_CLASS = { "seen": "seen-yes", "not seen": "seen-no", "may have been seen": "seen-maybe" };
const ZOOM_STEP = 1.4; // one press of a zoom button, the same step as one turn of the scroll wheel
// The pane's own buttons, in its top right corner: [name, tooltip, icon drawn on a 24 x 24 grid].
const PANE_TOOLS = [
  ["zoom-in", "Zoom in (or scroll up over the picture)", '<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5 20 20M10.5 7.5v6M7.5 10.5h6"/>'],
  ["zoom-out", "Zoom out (or scroll down over the picture)", '<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5 20 20M7.5 10.5h6"/>'],
  ["fit", "Fit the whole picture in the pane", '<path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5"/>'],
  ["move", "Move: drag to pan the picture (this leaves Draw region)",
    '<path d="M12 3v18M3 12h18M9 6l3-3 3 3M9 18l3 3 3-3M6 9l-3 3 3 3M18 9l3 3-3 3"/>'],
];
const frameUrl = (file, frame) => `/api/media/${encodeURIComponent(file.id)}/frames/${frame}.jpg?v=${encodeURIComponent(file.version || "")}`;
const inside = (item, region) => !region
  || (item.x >= region.x && item.y >= region.y && item.x < region.x + region.w && item.y < region.y + region.h);
const areaText = (mm2) => `${mm2.toFixed(mm2 < 0.1 ? 3 : 2)} mm²`;

function fillSelect(select, options) {
  select.replaceChildren(...options.map((o) => {
    const option = make("option", "", o.text);
    option.value = o.value;
    option.disabled = !!o.disabled;
    if (o.title) option.title = o.title;
    return option;
  }));
}

class Pane {
  /**
   * @param index the pane's place, from 0
   * @param host the element the pane is added to
   * @param hooks {onModel(pane, id), options() -> {marks, onlyMistakes}, onFrame(frame), onMove()}
   */
  constructor(index, host, hooks) {
    this.index = index;
    this.hooks = hooks;
    this.wanted = null; // the choice made in this pane's list: a model id or MARKS
    this.shown = null; // what the pane shows: the choice, or a stand-in model when the file has no marks
    this.models = [];
    this.file = null; // the open file's details
    this.opened = null; // the id of the file open in this pane's viewer
    this.ready = null; // the id of the file once the viewer has opened it (app.js sets it)
    this.region = null; // the region the results belong to, in image pixels
    this.results = new Map(); // frame -> the model's result on the region (a picture has frame 0 only)
    this.range = null; // the last range of frames run: {start, end, step, counts: [{frame, n}]}
    this.result = null; // the result for the frame on screen
    this.frame = 0;
    this.frameSeq = 0;
    this.pending = false;
    this.expanded = false;
    this.hidden = new Set();
    this.build(host);
  }

  build(host) {
    this.el = make("section", "pane");
    const bar = make("header", "pane-bar");
    this.select = make("select");
    this.select.setAttribute("aria-label", `What pane ${this.index + 1} shows`);
    this.select.addEventListener("change", () => this.hooks.onModel(this, this.select.value));
    this.seen = make("span", "seen");
    this.seen.hidden = true;
    this.stateText = make("span", "pane-state");
    this.fill = make("div", "fill");
    this.track = make("div", "track");
    this.track.append(this.fill);
    this.track.hidden = true;
    bar.append(this.select, this.seen, this.stateText, this.track);
    this.view = make("div", "pane-view");
    const canvas = make("canvas", "marks-layer");
    this.card = make("div", "card");
    this.card.hidden = true;
    this.view.append(canvas, this.card, this.buildTools());
    this.el.append(bar, this.view);
    host.append(this.el);
    // A click never zooms: it is for drawing and editing the region. The scroll wheel zooms around the pointer.
    this.viewer = OpenSeadragon({
      element: this.view, showNavigationControl: false, showNavigator: this.index === 0,
      navigatorPosition: "BOTTOM_LEFT", maxZoomPixelRatio: 2, zoomPerScroll: ZOOM_STEP, imageLoaderLimit: 4,
      gestureSettingsMouse: { clickToZoom: false, dblClickToZoom: false },
      gestureSettingsPen: { clickToZoom: false, dblClickToZoom: false },
    });
    this.layer = new MarkLayer(this.viewer, canvas);
  }

  /** The pane's zoom in, zoom out, fit and move buttons. They sit beside the viewer, so it never sees their clicks. */
  buildTools() {
    const tools = make("div", "pane-tools");
    tools.setAttribute("role", "toolbar");
    tools.setAttribute("aria-label", `Pane ${this.index + 1}: zoom and move`);
    tools.append(...PANE_TOOLS.map(([name, title, icon]) => {
      const button = make("button", "pane-tool");
      button.type = "button";
      button.dataset.tool = name;
      button.title = title;
      button.setAttribute("aria-label", title.replace(/ \(.*\)$/, ""));
      if (name === "move") button.setAttribute("aria-pressed", "true");
      button.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${icon}</svg>`;
      button.addEventListener("click", () => this.useTool(name));
      return button;
    }));
    return tools;
  }

  /** Zoom by one step around the centre, show the whole picture, or leave Draw region. */
  useTool(name) {
    if (name === "move") { this.hooks.onMove(); return; }
    const viewport = this.viewer.viewport;
    if (!viewport || !this.viewer.world.getItemCount()) return;
    if (name === "fit") viewport.goHome();
    else viewport.zoomBy(name === "zoom-in" ? ZOOM_STEP : 1 / ZOOM_STEP);
    viewport.applyConstraints();
  }

  get model() { return this.models.find((m) => m.id === this.shown); }

  /** Fill the pane's list with the marks (usable when the file has some) and the project's models. */
  setChoices(models, marked, standIn) {
    this.models = models;
    fillSelect(this.select, [
      { value: MARKS, text: marked ? "Human annotations" : "Human annotations (none for this file)", disabled: !marked },
      ...models.map((m) => ({ value: m.id, text: m.available ? m.name : `${m.name} (cannot run)`, disabled: !m.available,
        title: m.available ? m.description : m.error })),
    ]);
    const usable = this.wanted === MARKS ? marked : models.some((m) => m.id === this.wanted && m.available);
    this.shown = usable ? this.wanted : standIn;
    this.select.value = this.shown;
  }

  /**
   * Show a file: forget the results and open it, unless it is open already. view {zoom, x, y} is where
   * to look once it is open (viewport coordinates, the same in every pane); null shows it whole.
   */
  open(file, view = null, frame = 0) {
    this.file = file;
    this.frame = frame;
    this.forget();
    if (this.opened === file.id) {
      if (view) this.showView(view);
      if (file.kind === "video") this.showFrame(frame);
      return;
    }
    this.opened = file.id;
    this.frameSeq++;
    this.viewer.viewport.maxZoomPixelRatio = Math.max(file.width, file.height) <= SMALL_PICTURE ? 8 : 2;
    // Only this file's opening takes the view, when files are switched quickly
    if (view) this.viewer.addOnceHandler("open", () => { if (this.opened === file.id) this.showView(view); });
    this.viewer.open(file.kind === "video"
      ? { type: "image", url: frameUrl(file, frame), buildPyramid: false }
      : `/dz/${encodeURIComponent(file.id)}.dzi`);
  }

  /** Show no file and no results, for a project that has no files yet. */
  close() {
    this.file = null;
    this.opened = null;
    this.ready = null;
    this.forget();
    this.seen.hidden = true;
    this.viewer.close();
  }

  showView(view) {
    this.viewer.viewport.zoomTo(view.zoom, null, true);
    this.viewer.viewport.panTo(new OpenSeadragon.Point(view.x, view.y), true);
  }

  /**
   * Show another frame of the open video. The new frame loads over the old one, which goes once the new
   * one is drawn, so the pane never flashes empty. Resolves when the frame is on screen (or replaced).
   */
  showFrame(frame) {
    this.frame = frame;
    this.result = this.results.get(frame) || null;
    this.render();
    if (!this.file || this.file.kind !== "video" || !this.viewer.world.getItemCount()) return Promise.resolve();
    const seq = ++this.frameSeq, viewer = this.viewer, opened = this.opened;
    return new Promise((resolve) => {
      viewer.addTiledImage({
        tileSource: { type: "image", url: frameUrl(this.file, frame), buildPyramid: false },
        success: (event) => {
          const added = event.item;
          let finished = false;
          const done = () => {
            if (finished) return;
            finished = true;
            if (seq !== this.frameSeq || this.opened !== opened) {
              if (viewer.world.getIndexOfItem(added) >= 0) viewer.world.removeItem(added); // a newer frame won
            } else {
              while (viewer.world.getItemCount() > 1 && viewer.world.getItemAt(0) !== added) viewer.world.removeItem(viewer.world.getItemAt(0));
              this.layer.draw();
            }
            resolve();
          };
          if (added.getFullyLoaded()) done();
          else { added.addOnceHandler("fully-loaded-change", done); setTimeout(done, 2000); }
        },
        error: () => resolve(),
      });
    });
  }

  /** Forget every result and the range, as for a new file, model or region. */
  forget() {
    this.results = new Map();
    this.range = null;
    this.result = null;
    this.region = null;
    this.token = null; // a run still going no longer lands here
    this.pending = false;
    this.hidden = new Set();
    this.setState("");
    this.render();
  }

  /** What this pane holds for the open file, so that going back to the file shows it again. */
  snapshot() {
    return { wanted: this.wanted, shown: this.shown, region: this.region, results: this.results, range: this.range,
      hidden: [...this.hidden], expanded: this.expanded, stopped: this.pending };
  }

  /** Show what snapshot() kept, unless the pane now shows another model, whose results these are not. */
  restore(saved) {
    if (!saved || saved.shown !== this.shown) return;
    this.region = saved.region;
    this.results = saved.results;
    this.range = saved.range;
    this.result = this.results.get(this.frame) || null;
    this.hidden = new Set(saved.hidden);
    this.expanded = saved.expanded;
    if (saved.stopped && !this.results.size) this.setState("Stopped when you left this file. Run runs it again.");
    this.render();
  }

  /** Show what the pane's run is doing: text; how far (0 to 1, or null when unknown); busy shows the bar. */
  setState(text, fraction = null, busy = false, failed = false) {
    this.stateText.textContent = text;
    this.stateText.title = text;
    this.stateText.classList.toggle("failed", failed);
    this.track.hidden = !busy;
    this.fill.classList.toggle("unknown", fraction === null);
    this.fill.style.width = fraction === null ? "" : `${Math.round(100 * fraction)}%`;
  }

  /** Draw the marks and fill the card for what the pane holds. */
  render() {
    if (!this.file) { this.layer.clear(); this.card.hidden = true; return; }
    const model = this.model;
    this.select.title = model ? model.description || model.name : "The human annotations of this file";
    this.showSeen();
    if (this.shown === MARKS) this.renderMarks();
    else if (this.result) this.renderResult();
    else if (this.range) this.renderNotRun();
    else { this.layer.clear(); this.card.hidden = true; }
  }

  /** The mark saying whether the pane's model saw this file in training, from its case file. */
  showSeen() {
    const said = this.shown === MARKS ? "" : ((this.file.case.seen || {})[this.shown] || "");
    this.seen.hidden = !said;
    this.seen.textContent = SEEN_TEXT[said] || "";
    this.seen.className = `seen ${SEEN_CLASS[said] || ""}`;
    this.seen.title = said ? `${SEEN_TITLE[said]} ${this.file.case.note || ""}`.trim() : "";
  }

  /** Where the results are, for the card's second line. */
  where() {
    const place = this.region ? "in the region" : "on the whole picture";
    return this.file.kind === "video" ? `${place}, frame ${this.frame + 1}` : place;
  }

  renderMarks() {
    const marks = this.file.marks.filter((m) => inside(m, this.region));
    const counts = {};
    marks.forEach((m) => { counts[m.cls] = (counts[m.cls] || 0) + 1; });
    const names = Object.keys(counts).sort((a, b) => counts[b] - counts[a]);
    const colors = Object.fromEntries(names.map((n) => [n, classColor("marked", n)]));
    const visible = new Set(names.filter((n) => !this.hidden.has(n)));
    this.layer.show([], colors, visible, { marks, ringRadius: this.file.marks_distance, markColors: colors });
    const toggle = (name, shown) => this.toggleClass(name, shown);
    this.fillCard(number(marks.length), marks.length === 1 ? "human annotation" : "human annotations", this.region ? "in the region" : "on the whole picture",
      [countTable(counts, names, colors, null, this.hidden, toggle), make("p", "note small", this.file.marks_note)]);
  }

  renderResult() {
    const r = this.result, model = r.modelInfo;
    const names = unique([...model.classes, ...Object.keys(r.counts)]);
    const colors = Object.fromEntries(names.map((n) => [n, classColor("found", n, model.colors)]));
    const toggle = (name, shown) => this.toggleClass(name, shown);
    if (r.score) {
      const options = this.hooks.options();
      const marked = unique(r.score.marks.map((m) => m.cls));
      const markColors = Object.fromEntries(marked.map((n) => [n, classColor("marked", n)]));
      const visible = new Set([...names, ...marked].filter((n) => !this.hidden.has(n)));
      this.layer.show(r.objects, colors, visible, {
        marks: options.marks ? r.score.marks : [], ringRadius: r.score.distance, onlyMistakes: options.onlyMistakes, markColors,
      });
      const all = r.score.rows.find((row) => row.name === ALL_ROW);
      const extra = all.found - all.paired;
      const rule = `A find pairs with a human annotation within ${number(r.score.distance)} pixels`
        + (r.score.by_class ? ", when both are the same class." : ", whatever its class.");
      this.fillCard(all.marked ? `${number(all.paired)} of ${number(all.marked)}` : "0", all.marked ? "human annotations found" : "human annotations here",
        extra === 1 ? "1 found that no one annotated" : `${number(extra)} found that no one annotated`,
        [scoreTable(r.score.rows, colors, this.hidden, toggle), make("p", "muted small", rule),
          make("p", "note small", this.file.marks_note), make("p", "muted small", model.description || "")]);
      return;
    }
    const visible = new Set(names.filter((n) => !this.hidden.has(n)));
    this.layer.show(r.objects, colors, visible);
    const total = model.target_classes.reduce((sum, c) => sum + (r.counts[c] || 0), 0);
    const label = model.count_label || (total === 1 ? "object" : "objects");
    const line = r.area_mm2 ? `${this.where()}: ${areaText(r.area_mm2)}, ${number(Math.round(total / r.area_mm2))} per mm²` : this.where();
    this.fillCard(number(total), label, line, [countTable(r.counts, names, colors, r.area_mm2, this.hidden, toggle),
      make("p", "muted small", `${number(r.objects.length)} found in all, in ${r.seconds.toFixed(2)} s.`),
      make("p", "muted small", model.description || "")]);
  }

  /** A video whose range of frames was run, on a frame the range did not take. */
  renderNotRun() {
    this.layer.clear();
    const r = this.range;
    this.fillCard("–", "not run on this frame", `The range ran on frames ${r.start + 1} to ${r.end + 1}${r.step > 1 ? `, every ${r.step}` : ""}.`, []);
  }

  /** Fill the card: a headline, one line under it, the chart of a range of frames, and details on a click. */
  fillCard(big, label, line, details) {
    const top = make("button", "card-top");
    top.type = "button";
    top.setAttribute("aria-expanded", String(this.expanded));
    top.title = details.length ? (this.expanded ? "Hide the details" : "Show the details per class") : "";
    top.disabled = !details.length;
    top.append(make("span", "big num", big), make("span", "card-label", label), make("span", "card-line", line));
    top.addEventListener("click", () => { this.expanded = !this.expanded; this.render(); });
    const body = make("div", "card-body");
    body.hidden = !this.expanded;
    body.append(...details);
    const parts = [top];
    if (this.range && this.shown !== MARKS && this.file.kind === "video") parts.push(this.sparkline());
    this.card.replaceChildren(...parts, body);
    this.card.hidden = false;
  }

  /** A line chart of the count on each frame of the range; a click moves to that frame. */
  sparkline() {
    const NS = "http://www.w3.org/2000/svg", { width, height } = SPARK, counts = this.range.counts;
    const svg = document.createElementNS(NS, "svg");
    svg.setAttribute("class", "spark");
    svg.setAttribute("width", width);
    svg.setAttribute("height", height + 4);
    svg.setAttribute("role", "img");
    const most = Math.max(0, ...counts.map((c) => c.n));
    svg.setAttribute("aria-label", `Count per frame over frames ${this.range.start + 1} to ${this.range.end + 1}, at most ${most}`);
    const title = document.createElementNS(NS, "title");
    title.textContent = `Count per frame (at most ${number(most)}). Click to go to a frame.`;
    const base = document.createElementNS(NS, "line");
    Object.entries({ class: "base", x1: 0, x2: width, y1: height + 1, y2: height + 1 }).forEach(([k, v]) => base.setAttribute(k, v));
    const line = document.createElementNS(NS, "polyline");
    line.setAttribute("class", "line");
    line.setAttribute("points", frames.sparkPoints(counts, width, height).map((p) => `${p.x},${p.y + 1}`).join(" "));
    svg.append(title, base, line);
    const first = counts[0].frame, last = counts[counts.length - 1].frame;
    if (this.frame >= first && this.frame <= last) {
      const x = ((this.frame - first) / Math.max(1, last - first)) * width;
      const now = document.createElementNS(NS, "line");
      Object.entries({ class: "now", x1: x, x2: x, y1: 0, y2: height + 2 }).forEach(([k, v]) => now.setAttribute(k, v));
      svg.append(now);
    }
    svg.addEventListener("click", (e) => {
      const box = svg.getBoundingClientRect();
      this.hooks.onFrame(frames.frameAt(counts, e.clientX - box.left, box.width));
    });
    return svg;
  }

  /** Show or hide one class in this pane. */
  toggleClass(name, shown) {
    this.hidden = new Set(shown ? [...this.hidden].filter((n) => n !== name) : [...this.hidden, name]);
    this.render();
  }
}
