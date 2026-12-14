// Draws what a model found and what people annotated on a canvas laid over a pane's viewer. Each object is
// drawn as its outline, else its box, when that is large enough on screen to read (shapes.js), else as a dot
// for a model's find and a ring for a person's annotation. Correct matches may be dimmed or hidden. The canvas
// is redrawn whenever the view moves, so the marks stay on their objects while zooming, and only what is on
// screen is drawn.

const HALO = "rgba(0,0,0,0.7)"; // a dark halo keeps a pale line visible on a pale picture
const FOUND_HALO = "rgba(0,0,0,0.6)";
const DOT_EDGE = "rgba(0,0,0,0.85)";
// A path takes this many points before a new one starts. Building one huge path slows down much faster than its
// size grows: 5,000 outlines of 60 points took over a second as one path and about 8 ms as paths of 500 points
const PATH_POINTS = 500;
// An outline's point closer than this to the last one drawn, in screen pixels, is skipped: a zoomed-out view of
// thousands of outlines then draws far fewer segments, and the line looks the same
const POINT_GAP = 2;

/** Whether an item drawn as shape lies at least partly on screen; r is a point's radius in screen pixels. */
function shapeOnScreen(item, shape, view, r) {
  if (shape === "point") {
    const x = view.ox + item.x * view.scale, y = view.oy + item.y * view.scale;
    return x > -r && y > -r && x < view.width + r && y < view.height + r;
  }
  const [x0, y0, x1, y1] = shapes.boundsOf(item);
  return view.ox + x1 * view.scale >= 0 && view.oy + y1 * view.scale >= 0
    && view.ox + x0 * view.scale <= view.width && view.oy + y0 * view.scale <= view.height;
}

/**
 * Add an item's shape, in screen pixels, to a path: its outline, its box, or a circle of radius r. Returns
 * about how many points it added.
 */
function traceShape(path, item, shape, view, r) {
  const { ox, oy, scale } = view;
  if (shape === "outline") {
    const points = item.outline;
    let lastX = ox + points[0][0] * scale, lastY = oy + points[0][1] * scale, added = 1;
    path.moveTo(lastX, lastY);
    for (let i = 1; i < points.length; i++) {
      const x = ox + points[i][0] * scale, y = oy + points[i][1] * scale;
      if (Math.abs(x - lastX) + Math.abs(y - lastY) < POINT_GAP) continue; // too close on screen to change the line
      path.lineTo(x, y);
      lastX = x;
      lastY = y;
      added++;
    }
    path.closePath();
    return added;
  }
  if (shape === "box") {
    const [x0, y0, x1, y1] = item.box;
    path.rect(ox + x0 * scale, oy + y0 * scale, (x1 - x0) * scale, (y1 - y0) * scale);
    return 4;
  }
  const x = ox + item.x * scale, y = oy + item.y * scale;
  path.moveTo(x + r, y);
  path.arc(x, y, r, 0, Math.PI * 2);
  return 4;
}

/** Stroke paths twice: every wide dark halo first, then the colour on top, so no halo covers a line. */
function strokeWithHalo(ctx, paths, halo, haloWidth, color) {
  ctx.lineWidth = haloWidth;
  ctx.strokeStyle = halo;
  paths.forEach((path) => ctx.stroke(path));
  ctx.lineWidth = 2;
  ctx.strokeStyle = color;
  paths.forEach((path) => ctx.stroke(path));
}

class MarkLayer {
  /** @param viewer the pane's OpenSeadragon viewer; @param canvas the canvas covering it */
  constructor(viewer, canvas) {
    this.viewer = viewer;
    this.canvas = canvas;
    this.objects = [];
    this.marks = [];
    this.colors = {};
    this.markColors = {};
    this.visible = new Set();
    this.ringRadius = 8;
    this.strengths = { dim: false, onlyMistakes: false };
    this.areas = []; // the areas drawn under the marks: [{canvas, rect: [x, y, width, height] in image pixels, strength}]
    this.areaStrength = 0.45;
    this.landmarks = []; // the landmarks drawn over everything else (landmark-layer.js)
    this.drawn = null; // where the view was at the last drawing (viewKey)
    // While the view moves the viewer reports each frame twice, as an animation and as an update: draw it once
    ["animation", "update-viewport"].forEach((e) => viewer.addHandler(e, () => this.drawIfMoved()));
    ["resize", "open", "add-item"].forEach((e) => viewer.addHandler(e, () => this.draw()));
  }

  /** Where the picture sits on screen and how large the canvas is, as one text; null when nothing is open. */
  viewKey() {
    const item = itemOf(this.viewer);
    if (!item) return null;
    const origin = item.imageToViewerElementCoordinates(new OpenSeadragon.Point(0, 0));
    const unit = item.imageToViewerElementCoordinates(new OpenSeadragon.Point(1000, 0));
    return [origin.x, origin.y, unit.x, this.canvas.clientWidth, this.canvas.clientHeight, window.devicePixelRatio].join(",");
  }

  /** Draw again only when the view has moved since the last drawing. */
  drawIfMoved() {
    if (this.viewKey() !== this.drawn) this.draw();
  }

  /**
   * Replace what is drawn. colors maps class to colour; visible is the set of classes to show.
   * extra: marks, the people's marks; ringRadius, the pairing distance in image pixels, which is the
   * ring's size; onlyMistakes, which hides every mark and object that found a partner; dim, which draws them
   * faint instead; markColors.
   */
  show(objects, colors, visible, extra = {}) {
    this.objects = objects;
    this.colors = colors;
    this.visible = visible;
    this.marks = extra.marks || [];
    this.ringRadius = extra.ringRadius || 8;
    this.strengths = { dim: !!extra.dim, onlyMistakes: !!extra.onlyMistakes };
    this.markColors = extra.markColors || colors;
    this.draw();
  }

  clear() { this.show([], {}, new Set()); }

  /** The areas to draw under the marks at the next drawing, and how strongly, from 0 to 1. It draws nothing itself. */
  setAreas(areas, strength) {
    this.areas = areas;
    this.areaStrength = strength;
  }

  /** The landmarks to draw over the marks at the next drawing: [{points, lines, color, markColor}]. */
  setLandmarks(landmarks) { this.landmarks = landmarks; }

  /** One more map to draw over the areas and under the marks, {canvas, rect, strength}, at the next drawing. */
  addMap(map) { this.areas = [...this.areas, map]; }

  /**
   * One batch per class, shape and strength for the items on screen, each a few paths of up to PATH_POINTS
   * points: far faster than one path per item when there are thousands. Items of a hidden class, and correct
   * matches hidden by onlyMistakes, are left out. r is a point's radius in screen pixels.
   * Returns [{cls, shape, strength, paths}].
   */
  batches(items, view, r) {
    const out = new Map();
    for (const item of items) {
      if (!this.visible.has(item.cls)) continue;
      const strength = shapes.strength(item, this.strengths);
      if (!strength) continue;
      const shape = shapes.shapeFor(item, view.scale);
      if (!shapeOnScreen(item, shape, view, r)) continue;
      const key = `${shape}\n${strength}\n${item.cls}`;
      if (!out.has(key)) out.set(key, { cls: item.cls, shape, strength, paths: [new Path2D()], size: 0 });
      const batch = out.get(key);
      if (batch.size >= PATH_POINTS) {
        batch.paths.push(new Path2D());
        batch.size = 0;
      }
      batch.size += traceShape(batch.paths[batch.paths.length - 1], item, shape, view, r);
    }
    return [...out.values()];
  }

  /** Draw what is shown for the view as it is now. */
  draw() {
    this.drawn = this.viewKey();
    const canvas = this.canvas;
    const ratio = window.devicePixelRatio || 1;
    const width = canvas.clientWidth, height = canvas.clientHeight;
    if (canvas.width !== Math.round(width * ratio) || canvas.height !== Math.round(height * ratio)) {
      canvas.width = Math.round(width * ratio);
      canvas.height = Math.round(height * ratio);
    }
    const ctx = canvas.getContext("2d");
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.globalAlpha = 1;
    ctx.clearRect(0, 0, width, height);
    const item = itemOf(this.viewer);
    if (!item || ![this.objects, this.marks, this.areas, this.landmarks].some((held) => held.length)) return;

    // One affine transform from image pixels to screen pixels (the viewer never rotates here)
    const origin = item.imageToViewerElementCoordinates(new OpenSeadragon.Point(0, 0));
    const unit = item.imageToViewerElementCoordinates(new OpenSeadragon.Point(1000, 0));
    const scale = (unit.x - origin.x) / 1000;
    const view = { ox: origin.x, oy: origin.y, scale, width, height };
    const radius = Math.max(2.5, Math.min(7, 3 * Math.sqrt(scale)));
    const ring = Math.max(radius + 3, this.ringRadius * scale);

    // Areas lie under everything else: each map is stretched over the picture pixels it covers, its pixels kept
    // sharp, so a class never blurs into its neighbour
    ctx.imageSmoothingEnabled = false;
    for (const { canvas: map, rect, strength = this.areaStrength } of this.areas) {
      ctx.globalAlpha = strength;
      ctx.drawImage(map, origin.x + rect[0] * scale, origin.y + rect[1] * scale, rect[2] * scale, rect[3] * scale);
    }
    ctx.globalAlpha = 1;

    // People's marks first, as outlines, boxes or rings, so the models' marks sit on top
    for (const batch of this.batches(this.marks, view, ring)) {
      ctx.globalAlpha = batch.strength;
      strokeWithHalo(ctx, batch.paths, HALO, 4.5, this.markColors[batch.cls] || "#ffffff");
    }
    // Outlines and boxes before dots, so a small find's dot is never hidden under a large one's line
    const found = this.batches(this.objects, view, radius).sort((a, b) => (a.shape === "point") - (b.shape === "point"));
    for (const batch of found) {
      ctx.globalAlpha = batch.strength;
      const color = this.colors[batch.cls] || "#ffffff";
      if (batch.shape !== "point") { strokeWithHalo(ctx, batch.paths, FOUND_HALO, 4, color); continue; }
      ctx.lineWidth = 1;
      ctx.strokeStyle = DOT_EDGE;
      ctx.fillStyle = color;
      batch.paths.forEach((path) => { ctx.fill(path); ctx.stroke(path); });
    }
    ctx.globalAlpha = 1;
    landmarkLayer.draw(ctx, this.landmarks, ([x, y]) => [origin.x + x * scale, origin.y + y * scale]);
  }
}
