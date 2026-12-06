// Which shape an object is drawn as: its outline when it is large enough on screen to read, else its box
// under the same rule, else a point (a model's dot or a person's ring). Kept free of the page so it can be
// tested on its own in Node; layer.js draws what these choose.

const shapes = (() => {
  const MIN_SHAPE_PX = 10; // a shape smaller than this on screen reads better as a point
  const bounds = new WeakMap(); // outline -> its bounds, so thousands of outlines are measured once, not on every redraw

  /** The bounds [x0, y0, x1, y1] of an outline [[x, y], ...]; the outline is not changed. */
  function outlineBox(outline) {
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const [x, y] of outline) {
      if (x < x0) x0 = x;
      if (y < y0) y0 = y;
      if (x > x1) x1 = x;
      if (y > y1) y1 = y;
    }
    return [x0, y0, x1, y1];
  }

  /** An outline's bounds, measured once per outline. */
  function measured(outline) {
    let box = bounds.get(outline);
    if (!box) {
      box = outlineBox(outline);
      bounds.set(outline, box);
    }
    return box;
  }

  /** An item's bounds in image pixels: its outline's, else its box, else null for a plain point. */
  function boundsOf(item) {
    if (item.outline && item.outline.length) return measured(item.outline);
    return item.box || null;
  }

  /** The larger side of a box, in image pixels. */
  const side = (box) => Math.max(box[2] - box[0], box[3] - box[1]);

  /**
   * The shape to draw an item as at scale (screen pixels per image pixel): "outline", "box" or "point".
   * An outline or a box is drawn only when its larger side is at least minPx on screen.
   */
  function shapeFor(item, scale, minPx = MIN_SHAPE_PX) {
    if (item.outline && item.outline.length && side(measured(item.outline)) * scale >= minPx) return "outline";
    if (item.box && side(item.box) * scale >= minPx) return "box";
    return "point";
  }

  const DIM = 0.33; // a correct match drawn at about a third of its strength still shows where it is

  /**
   * How strongly an item is drawn: 1 at full strength, DIM for a correct match (paired) when dim is on, and 0,
   * hidden, for a correct match when onlyMistakes is on, whatever dim says. Missed and extra ones stay at 1.
   */
  function strength(item, { dim, onlyMistakes }) {
    if (!item.paired) return 1;
    if (onlyMistakes) return 0;
    return dim ? DIM : 1;
  }

  return { MIN_SHAPE_PX, DIM, outlineBox, boundsOf, shapeFor, strength };
})();

if (typeof module !== "undefined") module.exports = shapes; // for the tests, which run in Node
