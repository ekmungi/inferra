// Draws what a model found and what people annotated on a canvas laid over a pane's viewer. Each object is
// drawn as its outline, else its box, when that is large enough on screen to read (shapes.js), else as a dot
// for a model's find and a ring for a person's annotation. The canvas is redrawn whenever the view moves, so
// the marks stay on their objects while zooming, and only what is on screen is drawn.

const HALO = "rgba(0,0,0,0.7)"; // a dark halo keeps a pale line visible on a pale picture
const FOUND_HALO = "rgba(0,0,0,0.6)";
const DOT_EDGE = "rgba(0,0,0,0.85)";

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

/** Add an item's shape, in screen pixels, to a path: its outline, its box, or a circle of radius r. */
function traceShape(path, item, shape, view, r) {
  const { ox, oy, scale } = view;
  if (shape === "outline") {
    const points = item.outline;
    path.moveTo(ox + points[0][0] * scale, oy + points[0][1] * scale);
    for (let i = 1; i < points.length; i++) path.lineTo(ox + points[i][0] * scale, oy + points[i][1] * scale);
    path.closePath();
  } else if (shape === "box") {
    const [x0, y0, x1, y1] = item.box;
    path.rect(ox + x0 * scale, oy + y0 * scale, (x1 - x0) * scale, (y1 - y0) * scale);
  } else {
    const x = ox + item.x * scale, y = oy + item.y * scale;
    path.moveTo(x + r, y);
    path.arc(x, y, r, 0, Math.PI * 2);
  }
}

/** Stroke a path twice: a wide dark halo, then the colour on top. */
function strokeWithHalo(ctx, path, halo, haloWidth, color) {
  ctx.lineWidth = haloWidth;
  ctx.strokeStyle = halo;
  ctx.stroke(path);
  ctx.lineWidth = 2;
  ctx.strokeStyle = color;
  ctx.stroke(path);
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
    this.onlyMistakes = false;
    const redraw = () => this.draw();
    ["animation", "update-viewport", "resize", "open", "add-item"].forEach((e) => viewer.addHandler(e, redraw));
  }

  /**
   * Replace what is drawn. colors maps class to colour; visible is the set of classes to show.
   * extra: marks, the people's marks; ringRadius, the pairing distance in image pixels, which is the
   * ring's size; onlyMistakes, which hides every mark and object that found a partner; markColors.
   */
  show(objects, colors, visible, extra = {}) {
    this.objects = objects;
    this.colors = colors;
    this.visible = visible;
    this.marks = extra.marks || [];
    this.ringRadius = extra.ringRadius || 8;
    this.onlyMistakes = !!extra.onlyMistakes;
    this.markColors = extra.markColors || colors;
    this.draw();
  }

  clear() { this.show([], {}, new Set()); }

  /** Whether an object or a mark is drawn: its class is shown, and it is a mistake when only mistakes are shown. */
  shows(item) {
    return this.visible.has(item.cls) && !(this.onlyMistakes && item.paired);
  }

  /**
   * One path per class and shape for the items on screen: far faster than one path per item when there
   * are thousands. r is a point's radius in screen pixels. Returns [{cls, shape, path}].
   */
  batches(items, view, r) {
    const out = new Map();
    for (const item of items) {
      if (!this.shows(item)) continue;
      const shape = shapes.shapeFor(item, view.scale);
      if (!shapeOnScreen(item, shape, view, r)) continue;
      const key = `${shape}\n${item.cls}`;
      if (!out.has(key)) out.set(key, { cls: item.cls, shape, path: new Path2D() });
      traceShape(out.get(key).path, item, shape, view, r);
    }
    return [...out.values()];
  }

  draw() {
    const canvas = this.canvas;
    const ratio = window.devicePixelRatio || 1;
    const width = canvas.clientWidth, height = canvas.clientHeight;
    if (canvas.width !== Math.round(width * ratio) || canvas.height !== Math.round(height * ratio)) {
      canvas.width = Math.round(width * ratio);
      canvas.height = Math.round(height * ratio);
    }
    const ctx = canvas.getContext("2d");
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.clearRect(0, 0, width, height);
    const item = itemOf(this.viewer);
    if ((!this.objects.length && !this.marks.length) || !item) return;

    // One affine transform from image pixels to screen pixels (the viewer never rotates here)
    const origin = item.imageToViewerElementCoordinates(new OpenSeadragon.Point(0, 0));
    const unit = item.imageToViewerElementCoordinates(new OpenSeadragon.Point(1000, 0));
    const scale = (unit.x - origin.x) / 1000;
    const view = { ox: origin.x, oy: origin.y, scale, width, height };
    const radius = Math.max(2.5, Math.min(7, 3 * Math.sqrt(scale)));
    const ring = Math.max(radius + 3, this.ringRadius * scale);

    // People's marks first, as outlines, boxes or rings, so the models' marks sit on top
    for (const batch of this.batches(this.marks, view, ring)) {
      strokeWithHalo(ctx, batch.path, HALO, 4.5, this.markColors[batch.cls] || "#ffffff");
    }
    // Outlines and boxes before dots, so a small find's dot is never hidden under a large one's line
    const found = this.batches(this.objects, view, radius).sort((a, b) => (a.shape === "point") - (b.shape === "point"));
    for (const batch of found) {
      const color = this.colors[batch.cls] || "#ffffff";
      if (batch.shape !== "point") { strokeWithHalo(ctx, batch.path, FOUND_HALO, 4, color); continue; }
      ctx.lineWidth = 1;
      ctx.strokeStyle = DOT_EDGE;
      ctx.fillStyle = color;
      ctx.fill(batch.path);
      ctx.stroke(batch.path);
    }
  }
}
