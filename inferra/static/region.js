// The region: drawn on any pane and shown on all of them. Once drawn, it can be moved by dragging it and
// resized by dragging its edges or corners; an edit marks the results out of date. Run runs the models on
// the region while it is on screen, and on what is on screen otherwise (runs.js).

const HANDLE_PX = 8; // how near an edge or corner, in screen pixels, a press grabs it
const MIN_REGION_PX = 4; // a region thinner than this, in image pixels, is a slip of the mouse
const ON_SCREEN_SHARE = 0.9; // the share of a region on screen for Run to run on it, not on the view
const CURSORS = { n: "ns-resize", s: "ns-resize", e: "ew-resize", w: "ew-resize", nw: "nwse-resize", se: "nwse-resize", ne: "nesw-resize", sw: "nesw-resize", move: "move" };
const HINTS = {
  none: "Press Add pictures below to add a folder, pictures, videos or slides.",
  drawing: "Drag on any pane to draw the region. Press Esc to stop drawing.",
  region: "Drag the region to move it, or its edges to resize it. A run uses it while it is on screen; Delete removes it.",
  view: "The arrow in a pane's head runs its model on what is on screen; Run all runs every pane's. To run on a smaller area, draw a region.",
};

/** The rectangle shown on the panes: the region drawn, or else the area last run. */
const outline = () => state.selection || state.counted;

/** True when two regions in image pixels are the same rectangle. */
const sameRegion = (a, b) => !!a && !!b && a.x === b.x && a.y === b.y && a.w === b.w && a.h === b.h;

/** The outline's element on a pane, made once, with its eight handles for resizing. */
function outlineElement(pane) {
  if (!pane.outline) {
    pane.outline = make("div", "selection");
    ["nw", "n", "ne", "e", "se", "s", "sw", "w"].forEach((side) => pane.outline.append(make("span", `handle ${side}`)));
  }
  return pane.outline;
}

/** Show the outline on every pane where a file is open, or take it away when there is none. */
function drawOutline() {
  const rect = outline();
  panes.forEach((p) => {
    const element = outlineElement(p), placed = !!p.viewer.getOverlayById(element), item = itemOf(p.viewer);
    if (!rect || !item) { if (placed) p.viewer.removeOverlay(element); return; }
    const where = item.imageToViewportRectangle(rect.x, rect.y, rect.w, rect.h);
    if (placed) p.viewer.updateOverlay(element, where); else p.viewer.addOverlay(element, where);
  });
}

function clearSelection() {
  state.selection = null;
  drawOutline();
  updateHint();
}

/** Draw region on or off; each pane's move button shows as pressed while it is off. */
function setDrawing(on) {
  state.drawing = on;
  $("select").classList.toggle("active", on);
  $("select").setAttribute("aria-pressed", String(on));
  $("panes").classList.toggle("drawing", on);
  document.querySelectorAll('.pane-tool[data-tool="move"]').forEach((b) => b.setAttribute("aria-pressed", String(!on)));
  updateHint();
}

/** Mark the results as out of date (the region changed after they were made) or as current. */
function setStale(on) {
  state.stale = on;
  $("panes").classList.toggle("stale", on);
}

/** The hint under the panes says what to do next; it goes once the results on screen are current. */
function updateHint() {
  const hint = $("hint");
  hint.textContent = !state.file ? HINTS.none : state.drawing ? HINTS.drawing : state.selection ? HINTS.region : HINTS.view;
  const shown = state.running > 0 || panes.some((p) => p.result || (humanSets.isSetChoice(p.shown) && p.region) || pictureLabels.isAnswersChoice(p.shown));
  hint.hidden = !!state.file && !state.drawing && shown && !state.stale;
}

/** The outline's box in a pane's screen pixels. */
function boxOnScreen(item, rect) {
  const a = item.imageToViewerElementCoordinates(new OpenSeadragon.Point(rect.x, rect.y));
  const b = item.imageToViewerElementCoordinates(new OpenSeadragon.Point(rect.x + rect.w, rect.y + rect.h));
  return { left: a.x, top: a.y, right: b.x, bottom: b.y };
}

/** The part of the outline under a point in a pane, as geometry.partAt names it, or null. */
function grabbed(pane, point) {
  const rect = outline(), item = itemOf(pane.viewer);
  if (!rect || !state.file || !item) return null;
  const size = { width: pane.view.clientWidth, height: pane.view.clientHeight };
  return geometry.partAt(boxOnScreen(item, rect), point, size, HANDLE_PX);
}

/** After a region is drawn: its results start afresh. */
function regionDrawn() {
  if (state.selection.w < MIN_REGION_PX || state.selection.h < MIN_REGION_PX) { clearSelection(); return; }
  forgetRuns();
  clearCounts();
  drawOutline();
  setNotice("Region drawn. Press Run.");
}

/** After a region is moved or resized: the results stay on screen, marked out of date. */
function regionEdited() {
  forgetRuns();
  const results = panes.some((p) => p.result || p.region);
  setStale(results);
  setNotice(results ? "The region changed. Press Run to run on it again." : "Region changed. Press Run.");
  updateHint();
}

/** Let a pane draw a region (in drawing mode, or with Shift held) and move or resize the one shown. */
function wireRegion(pane) {
  const viewer = pane.viewer;
  let drag = null; // {part: "draw" or the part grabbed, from: image point, start: the region before, moved}
  const toImage = (position) => itemOf(viewer).viewerElementToImageCoordinates(position);
  viewer.addHandler("canvas-press", (e) => {
    if (!state.file || !itemOf(viewer)) { drag = null; return; }
    const from = toImage(e.position);
    if (state.drawing || e.originalEvent.shiftKey) { drag = { part: "draw", from }; return; }
    const part = grabbed(pane, e.position);
    drag = part ? { part, from, start: outline() } : null;
  });
  viewer.addHandler("canvas-drag", (e) => {
    if (!drag || !itemOf(viewer)) return;
    e.preventDefaultAction = true; // the viewer does not pan while a region is drawn or edited
    drag.moved = true;
    const now = toImage(e.position);
    state.selection = drag.part === "draw" ? geometry.spanned(drag.from, now)
      : geometry.edited(drag.start, drag.part, now.x - drag.from.x, now.y - drag.from.y, state.file);
    drawOutline();
  });
  viewer.addHandler("canvas-release", () => {
    if (!drag) return;
    const { part, start, moved } = drag;
    drag = null;
    if (part === "draw") setDrawing(false);
    if (!moved) return; // a press without a drag changes nothing
    if (part === "draw") regionDrawn();
    else if (!sameRegion(state.selection, start)) regionEdited();
  });
  viewer.addHandler("canvas-click", (e) => { if (state.drawing || e.originalEvent.shiftKey) e.preventDefaultAction = true; });
  // The pointer shows what a drag would do: resize at an edge or corner, move inside the region.
  pane.view.addEventListener("pointermove", (e) => {
    if (drag || state.drawing) return;
    const box = pane.view.getBoundingClientRect();
    const part = e.shiftKey ? null : grabbed(pane, { x: e.clientX - box.left, y: e.clientY - box.top });
    pane.view.style.cursor = CURSORS[part] || "";
  }, { passive: true });
}

/** Delete or Backspace removes the drawn region, unless the focus is in a list or a field. */
function removeRegionKey(e) {
  if ((e.key !== "Delete" && e.key !== "Backspace") || !state.selection) return false;
  if (typingIn(e)) return false;
  clearSelection();
  setStale(false); // the area last run is shown again, so its results are current again
  drawOutline();
  setNotice("");
  return true;
}

/** True when a key goes to a list or a field, which use it themselves. */
const typingIn = (e) => !!(e.target.closest && e.target.closest("input, select, textarea"));

/** The visible part of the file in the leading pane (or the first pane that has it open), in image pixels; null while none has. */
function visibleRegion() {
  const open = (p) => p.ready === state.file.id && itemOf(p.viewer);
  const lead = [leadPane(), ...shownPanes()].find(open);
  if (!lead) return null;
  const item = itemOf(lead.viewer);
  const bounds = item.viewportToImageRectangle(lead.viewer.viewport.getBounds(true));
  return { x: Math.round(bounds.x), y: Math.round(bounds.y), w: Math.round(bounds.width), h: Math.round(bounds.height) };
}

/** Keep the region inside the file so the server never gets negative coordinates. */
function clampToImage(r) {
  const x = Math.max(0, r.x), y = Math.max(0, r.y);
  return { x, y, w: Math.max(1, Math.min(r.w - (x - r.x), state.file.width - x)), h: Math.max(1, Math.min(r.h - (y - r.y), state.file.height - y)) };
}

/**
 * What Run runs on: the drawn region while most of it is on screen, otherwise what is on screen, so
 * zooming in on part of a region and pressing Run runs on what you see.
 */
function regionToRun() {
  const view = visibleRegion();
  if (!view) return null;
  if (state.selection && geometry.shareOnScreen(state.selection, view) >= ON_SCREEN_SHARE) return { region: clampToImage(state.selection), fromView: false };
  return { region: clampToImage(view), fromView: true, replaced: !!state.selection };
}
