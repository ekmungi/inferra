// Tests for static/shapes.js: which shape an object is drawn as at a given scale, and an outline's bounds.
// Run with `node --test`.

const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const shapes = require(path.join(__dirname, "..", "..", "inferra", "static", "shapes.js"));

test("an outline is drawn when large enough on screen, else its box, else a point", () => {
  const item = { x: 10, y: 10, box: [0, 0, 20, 20], outline: [[0, 0], [20, 0], [20, 20]] };
  assert.equal(shapes.shapeFor(item, 1), "outline");
  assert.equal(shapes.shapeFor({ ...item, outline: undefined }, 1), "box");
  assert.equal(shapes.shapeFor(item, 0.2), "point");
});

test("a shape's size is its larger side", () => {
  assert.equal(shapes.shapeFor({ x: 0, y: 0, box: [0, 0, 2, 30] }, 1), "box");
  assert.equal(shapes.shapeFor({ x: 0, y: 0, outline: [[0, 0], [2, 0], [1, 30]] }, 1), "outline");
});

test("an object with neither shape is a point, and the smallest size can be chosen", () => {
  assert.equal(shapes.shapeFor({ x: 5, y: 5 }, 100), "point");
  const item = { x: 5, y: 5, box: [0, 0, 10, 10] };
  assert.equal(shapes.shapeFor(item, 1), "box");
  assert.equal(shapes.shapeFor(item, 1, 11), "point");
  assert.equal(shapes.MIN_SHAPE_PX, 10);
});

test("an outline too small on screen still gives way to a box that is large enough", () => {
  const item = { x: 10, y: 10, box: [0, 0, 40, 40], outline: [[18, 18], [22, 18], [20, 22]] };
  assert.equal(shapes.shapeFor(item, 1), "box");
});

test("an outline's bounds hold every point, and the outline is not changed", () => {
  const outline = [[5, 7], [1, 9], [3, 2]];
  const copy = JSON.parse(JSON.stringify(outline));
  assert.deepEqual(shapes.outlineBox(outline), [1, 2, 5, 9]);
  assert.deepEqual(outline, copy);
});

test("an item's bounds are its outline's, else its box, else none", () => {
  assert.deepEqual(shapes.boundsOf({ x: 0, y: 0, box: [0, 0, 9, 9], outline: [[1, 1], [4, 1], [2, 3]] }), [1, 1, 4, 3]);
  assert.deepEqual(shapes.boundsOf({ x: 0, y: 0, box: [0, 0, 9, 9] }), [0, 0, 9, 9]);
  assert.equal(shapes.boundsOf({ x: 0, y: 0 }), null);
});

test("paired ones dim, unpaired stay at full strength, and only mistakes hides the paired", () => {
  assert.equal(shapes.strength({ paired: true }, { dim: true, onlyMistakes: false }), shapes.DIM);
  assert.equal(shapes.strength({ paired: false }, { dim: true, onlyMistakes: false }), 1);
  assert.equal(shapes.strength({ paired: true }, { dim: true, onlyMistakes: true }), 0);
  assert.equal(shapes.strength({ paired: true }, { dim: false, onlyMistakes: true }), 0);
  assert.equal(shapes.strength({ paired: true }, { dim: false, onlyMistakes: false }), 1);
  assert.equal(shapes.strength({}, { dim: true, onlyMistakes: true }), 1);
  assert.ok(shapes.DIM > 0.25 && shapes.DIM < 0.4);
});
