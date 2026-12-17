// One pane: its own viewer, what it shows, what the model found, and the details that its head opens. All panes
// show the same file and the same video frame, move together and run on the same region. cards.js fills its card.

const MARKS = "marks"; // the choice a layout.json names for the human annotations (inferra.plugins.RESERVED_ID); sets.js names each set
const SMALL_PICTURE = 2048; // a picture no larger than this may be enlarged further than a slide
const ZOOM_STEP = 1.4; // one press of a zoom button, the same step as one turn of the scroll wheel
// The pane's own buttons, in its top right corner: [name, tooltip, icon drawn on a 24 x 24 grid].
const PANE_TOOLS = [
  ["zoom-in", "Zoom in (or scroll up over the picture)", '<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5 20 20M10.5 7.5v6M7.5 10.5h6"/>'],
  ["zoom-out", "Zoom out (or scroll down over the picture)", '<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5 20 20M7.5 10.5h6"/>'],
  ["fit", "Fit the whole picture in the pane", '<path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5"/>'],
  ["move", "Move: drag to pan the picture (this leaves Draw region)",
    '<path d="M12 3v18M3 12h18M9 6l3-3 3 3M9 18l3 3 3-3M6 9l-3 3 3 3M18 9l3 3-3 3"/>'],
];
const MAP_MARKS = 3000; // marks looked at to choose the overview map's corner; more would not change the choice
const MAP_SHARE = 0.25; // the share of the pane's width and height that a corner takes
/** The corner with the fewest points, of those the zoom buttons leave free; now wins a tie, so the map stays put. */
function emptiestCorner(points, width, height, now) {
  const inCorner = {
    BOTTOM_LEFT: (p) => p.x < width * MAP_SHARE && p.y > height * (1 - MAP_SHARE),
    BOTTOM_RIGHT: (p) => p.x > width * (1 - MAP_SHARE) && p.y > height * (1 - MAP_SHARE),
    TOP_LEFT: (p) => p.x < width * MAP_SHARE && p.y < height * MAP_SHARE,
  };
  const count = (corner) => points.filter((p) => p.x >= 0 && p.y >= 0 && p.x <= width && p.y <= height && inCorner[corner](p)).length;
  return Object.keys(inCorner).reduce((best, corner) => (count(corner) < count(best) ? corner : best), now);
}
const frameUrl = (file, frame) => `/api/media/${encodeURIComponent(file.id)}/frames/${frame}.jpg?v=${encodeURIComponent(file.version || "")}`;

class Pane {
  /**
   * @param index the pane's place, from 0
   * @param host the element the pane is added to
   * @param hooks {onChoose(pane, choice), onRun(pane), options() -> {marks, kinds, onlyMistakes, dim, byOverlap, areaStrength, heat, setId}, onFrame(frame), onMove(),
   *   onResults(answers set id, {name, kind} of the output)}
   */
  constructor(index, host, hooks) {
    this.index = index;
    this.hooks = hooks;
    this.wanted = null; // the choice made in this pane's list: a model id, a set's choice (sets.js) or a model's stored answers (labels.js)
    this.shown = null; // what the pane shows: the choice, the file's first set, or a stand-in model
    this.models = [];
    this.stored = []; // the project's sets of stored answers: {id, model, label}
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
    this.heatShown = undefined; // the heat map chosen in the card, "" for none; undefined until one is chosen
    this.build(host);
  }

  build(host) {
    this.el = make("section", "pane");
    const bar = make("header", "pane-bar");
    this.buildPick();
    this.buildBadge();
    this.stateText = make("span", "pane-state");
    this.fill = make("div", "fill");
    this.track = make("div", "track");
    this.track.append(this.fill);
    this.track.hidden = true;
    this.said = make("div", "said"); // how many were found, and the button that opens the details (cards.js)
    bar.append(this.pick, this.runButton, this.seen, this.stateText, this.said, this.track, this.tip);
    this.view = make("div", "pane-view");
    const canvas = make("canvas", "marks-layer");
    this.card = make("div", "card");
    this.card.hidden = true;
    this.view.append(canvas, this.card, this.buildTools());
    this.el.append(bar, this.view);
    host.append(this.el);
    // A click never zooms: it is for drawing and editing the region. The scroll wheel zooms around the pointer.
    this.viewer = OpenSeadragon({
      element: this.view, showNavigationControl: false, showNavigator: true, navigatorAutoFade: false,
      navigatorPosition: "BOTTOM_LEFT", navigatorSizeRatio: 0.16, maxZoomPixelRatio: 2, zoomPerScroll: ZOOM_STEP, imageLoaderLimit: 4,
      gestureSettingsMouse: { clickToZoom: false, dblClickToZoom: false },
      gestureSettingsPen: { clickToZoom: false, dblClickToZoom: false },
    });
    this.layer = new MarkLayer(this.viewer, canvas);
    this.corner = "BOTTOM_LEFT"; // where the overview map stands
    ["zoom", "open", "animation-finish"].forEach((e) => this.viewer.addHandler(e, () => this.placeMap()));
    this.showMap(false);
  }

  /** The list that says and chooses what the pane shows, and the button that runs its model. */
  buildPick() {
    this.pick = make("label", "pane-pick");
    this.title = make("select", "pane-title");
    this.title.setAttribute("aria-label", "What this pane shows");
    this.title.addEventListener("change", () => this.hooks.onChoose(this, this.title.value));
    const arrow = make("i", "i down");
    arrow.innerHTML = icons.markup("right"); // one of the page's own fixed drawings
    this.name = make("span", "pane-name");
    this.name.setAttribute("aria-hidden", "true"); // the list says the same
    this.pick.append(this.name, arrow, this.title);
    this.runButton = make("button", "pane-run");
    this.runButton.type = "button";
    this.runButton.addEventListener("click", () => this.hooks.onRun(this));
  }

  /** The run button stands only beside a model that can run; while it runs, the button stops it. */
  showRun() {
    const model = this.model, name = this.pending ? "stop" : "run";
    this.runButton.hidden = !this.file || !model || !model.available;
    if (this.runButton.dataset.does === name) return;
    this.runButton.dataset.does = name;
    this.runButton.innerHTML = icons.markup(name); // one of the page's own fixed drawings
    this.runButton.title = this.pending ? "Stop this model" : "Run this model on the region, or on what is on screen";
    this.runButton.setAttribute("aria-label", this.pending ? "Stop this model" : "Run this model");
  }

  /** Show or hide the small overview map. */
  showMap(on) { this.viewer.navigator.element.style.visibility = on ? "visible" : "hidden"; }

  /** The overview map shows only while the picture is enlarged, in the corner with the fewest marks on screen. */
  placeMap() {
    const item = itemOf(this.viewer), viewport = this.viewer.viewport;
    const enlarged = !!item && viewport.getZoom(true) > viewport.getHomeZoom() * 1.05;
    this.showMap(enlarged);
    if (!enlarged) return;
    const size = this.viewer.container, marks = [...this.layer.marks, ...this.layer.objects];
    const points = marks.slice(0, MAP_MARKS).map((m) => item.imageToViewerElementCoordinates(new OpenSeadragon.Point(m.x, m.y)));
    const corner = emptiestCorner(points, size.clientWidth, size.clientHeight, this.corner);
    if (corner === this.corner) return;
    this.corner = corner;
    const map = this.viewer.navigator.element;
    this.viewer.removeControl(map);
    this.viewer.addControl(map, { anchor: OpenSeadragon.ControlAnchor[corner], autoFade: false });
  }

  /** Whether the viewer shows the whole picture, or is about to. */
  whole() { return this.viewer.viewport.getZoom() <= this.viewer.viewport.getHomeZoom() * 1.01; }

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

  /**
   * Take the file's human annotation sets, the project's stored answers and its models as what the pane can show. A
   * pane that wants a set the file lacks shows the file's first set; one whose choice cannot be shown at all
   * shows standIn.
   */
  setChoices(models, fileSets, standIn, stored = []) {
    this.models = models;
    this.stored = stored;
    const usable = humanSets.isSetChoice(this.wanted) ? humanSets.usableChoice(this.wanted, fileSets)
      : pictureLabels.isAnswersChoice(this.wanted) ? (pictureLabels.answersOf(this.wanted, stored) ? this.wanted : null)
      : models.some((m) => m.id === this.wanted && m.available) ? this.wanted : null;
    this.shown = usable || standIn;
    const groups = paneMenu.groups(models, fileSets, stored);
    this.title.replaceChildren(...groups.map(({ label, options }) => {
      const group = make("optgroup");
      group.label = label;
      group.append(...options.map((o) => Object.assign(make("option", "", o.text), { value: o.value, title: o.title, disabled: o.disabled })));
      return group;
    }));
    if (!groups.some((g) => g.options.some((o) => o.value === this.shown))) {
      const none = make("option", "", humanSets.isSetChoice(this.wanted) ? "No human annotations here" : "Nothing to show here");
      this.title.prepend(Object.assign(none, { value: this.shown || "", disabled: true }));
    }
    this.title.value = this.shown || "";
    this.name.textContent = this.title.selectedOptions[0].textContent;
    this.showRun();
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
    this.tip.hidden = true;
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
    if (saved.stopped && !this.results.size) this.setState("Stopped when you left this file. Run it again with the arrow.");
    this.render();
  }

  /** Show what the pane's run is doing: text; how far (0 to 1, or null when unknown); busy shows the bar. */
  setState(text, fraction = null, busy = false, failed = false) {
    this.stateText.textContent = text;
    this.stateText.title = text;
    this.stateText.classList.toggle("failed", failed);
    this.stateText.classList.toggle("ran", /^Ran /.test(text)); // how long it took, which a narrow pane leaves out (panes.css)
    this.track.hidden = !busy;
    this.fill.classList.toggle("unknown", fraction === null);
    this.fill.style.width = fraction === null ? "" : `${Math.round(100 * fraction)}%`;
    this.showRun();
  }

  /** Draw the marks and fill the card for what the pane holds. */
  render() {
    this.layer.setAreas([], this.hooks.options().areaStrength); // a card that shows areas sets them again
    this.layer.setLandmarks([]);
    this.said.replaceChildren();
    this.showRun();
    if (!this.file) { this.layer.clear(); this.card.hidden = true; return; }
    const model = this.model;
    const stored = pictureLabels.answersOf(this.shown, this.stored);
    this.pick.title = model ? model.description || model.name
      : stored ? `What the run of ${stored.model} saved for this file` : "The human annotations of this file";
    this.showSeen();
    const marks = humanSets.setOfChoice(this.shown, this.file.sets);
    if (stored) {
      // The answer is compared with the set chosen in the panel, so the set can change without anything running
      answersCard(this, pictureLabels.answersOf(this.shown, this.file.answers),
        humanSets.shownSet(this.hooks.options().setId, this.file.sets));
    } else if (marks) marksCard(this, marks);
    else if (this.result) {
      // Every set was scored, so the set chosen in the panel can change without running again
      const set = humanSets.shownSet(this.hooks.options().setId, this.file.sets);
      resultCard(this, this.result, humanSets.scoreFor(this.result, set, this.hooks.options().byOverlap), set);
    } else if (this.range) notRunCard(this);
    else {
      this.layer.clear();
      this.card.hidden = true;
      if (model && model.available) this.said.append(make("span", "not-run", "Not run yet")); // an empty pane must not read as "found nothing"
    }
  }

  /**
   * The badge naming the set the open file belongs to for the pane's model, and its tooltip, which shows at once
   * when the pointer or the keyboard reaches the badge, in place of the browser's slower light tooltip.
   */
  buildBadge() {
    this.seen = make("span", "seen");
    this.seen.hidden = true;
    this.seen.tabIndex = 0;
    this.tip = make("div", "badge-tip");
    this.tip.setAttribute("role", "tooltip");
    this.tip.hidden = true;
    const show = () => {
      if (this.seen.hidden) return;
      this.tip.style.left = `${this.seen.offsetLeft}px`;
      this.tip.hidden = false;
    };
    const hide = () => { this.tip.hidden = true; };
    this.seen.addEventListener("mouseenter", show);
    this.seen.addEventListener("focus", show);
    this.seen.addEventListener("mouseleave", hide);
    this.seen.addEventListener("blur", hide);
    this.seen.addEventListener("keydown", (event) => { if (event.key === "Escape") hide(); });
  }

  /** The badge for the pane's model and the open file, from the file's case file (badge.js chooses it). Stored
   * answers get the badge of the model whose run saved them. */
  showSeen() {
    const stored = pictureLabels.answersOf(this.shown, this.stored);
    const shown = badge.choose(this.file.case, stored ? stored.model : this.shown, humanSets.isSetChoice(this.shown));
    this.tip.hidden = true;
    this.seen.hidden = !shown;
    if (!shown) return;
    this.seen.className = `seen ${shown.cls}`;
    // The icon is badge.js's own drawing; the text is set as text, never as HTML
    this.seen.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${shown.icon}</svg>`;
    this.seen.append(make("span", "seen-text", shown.text)); // a narrow pane shows the icon alone (panes.css)
    this.seen.setAttribute("aria-label", `${shown.text}. ${shown.tip}`);
    this.tip.textContent = shown.tip;
  }

  /** Where the results are, for the card's second line. */
  where() {
    const place = this.region ? "in the region" : "on the whole picture";
    return this.file.kind === "video" ? `${place}, frame ${this.frame + 1}` : place;
  }

  /** Show or hide one class in this pane. */
  toggleClass(name, shown) {
    this.hidden = new Set(shown ? [...this.hidden].filter((n) => n !== name) : [...this.hidden, name]);
    this.render();
  }
}
