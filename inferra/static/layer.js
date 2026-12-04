// Draws what a model found on a canvas laid over a pane's viewer: a dot per object, or its box when the
// box is large enough on screen to read, and a ring per mark a person made. The canvas is redrawn
// whenever the view moves, so the marks stay on their objects while zooming.

const MIN_BOX_PX = 10; // a box narrower than this on screen is drawn as a dot, which reads better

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
    const radius = Math.max(2.5, Math.min(7, 3 * Math.sqrt(scale)));
    const ring = Math.max(radius + 3, this.ringRadius * scale);
    const onScreen = (x, y, r) => x > -r && y > -r && x < width + r && y < height + r;

    // People's marks first, as rings, so the models' marks sit on top
    for (const mark of this.marks) {
      const x = origin.x + mark.x * scale, y = origin.y + mark.y * scale;
      if (!this.shows(mark) || !onScreen(x, y, ring)) continue;
      ctx.beginPath();
      ctx.arc(x, y, ring, 0, Math.PI * 2);
      ctx.lineWidth = 4.5;
      ctx.strokeStyle = "rgba(0,0,0,0.7)"; // a dark halo keeps a pale ring visible on a pale picture
      ctx.stroke();
      ctx.lineWidth = 2;
      ctx.strokeStyle = this.markColors[mark.cls] || "#ffffff";
      ctx.stroke();
    }

    // One path per class and kind: far faster than one path per object when there are thousands
    const dots = new Map(), boxes = new Map();
    for (const found of this.objects) {
      if (!this.shows(found)) continue;
      const x = origin.x + found.x * scale, y = origin.y + found.y * scale;
      const box = found.box;
      if (box && (box[2] - box[0]) * scale >= MIN_BOX_PX) {
        const left = origin.x + box[0] * scale, top = origin.y + box[1] * scale;
        const w = (box[2] - box[0]) * scale, h = (box[3] - box[1]) * scale;
        if (left > width || top > height || left + w < 0 || top + h < 0) continue;
        if (!boxes.has(found.cls)) boxes.set(found.cls, new Path2D());
        boxes.get(found.cls).rect(left, top, w, h);
      } else {
        if (!onScreen(x, y, radius)) continue;
        if (!dots.has(found.cls)) dots.set(found.cls, new Path2D());
        const path = dots.get(found.cls);
        path.moveTo(x + radius, y);
        path.arc(x, y, radius, 0, Math.PI * 2);
      }
    }
    for (const [cls, path] of boxes) {
      ctx.lineWidth = 4;
      ctx.strokeStyle = "rgba(0,0,0,0.6)";
      ctx.stroke(path);
      ctx.lineWidth = 2;
      ctx.strokeStyle = this.colors[cls] || "#ffffff";
      ctx.stroke(path);
    }
    ctx.lineWidth = 1;
    ctx.strokeStyle = "rgba(0,0,0,0.85)";
    for (const [cls, path] of dots) {
      ctx.fillStyle = this.colors[cls] || "#ffffff";
      ctx.fill(path);
      ctx.stroke(path);
    }
  }
}
