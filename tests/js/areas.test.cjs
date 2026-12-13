// Tests for static/areas.js: a map of class numbers painted in its classes' colours, each class's share, the
// classes of a map without declared ones, and the strength kept in the browser. Run with `node --test`.

const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const areas = require(path.join(__dirname, "..", "..", "inferra", "static", "areas.js"));

test("a colour is read from #rrggbb, and anything else is white", () => {
  assert.deepEqual(areas.rgb("#22d3ee"), [0x22, 0xd3, 0xee]);
  assert.deepEqual(areas.rgb("red"), [255, 255, 255]);
});

test("the class numbers are the red values of the decoded grey picture", () => {
  assert.deepEqual([...areas.numbers(Uint8ClampedArray.from([0, 0, 0, 255, 2, 2, 2, 255]))], [0, 2]);
});

test("a map is painted in its classes' colours, and no class, a hidden class and an unknown number stay clear", () => {
  const painted = areas.paint(Uint8Array.from([0, 1, 2, 2, 9]), ["#ff0000", "#00ff00"], [true, true]);
  assert.deepEqual([...painted], [0, 0, 0, 0, 255, 0, 0, 255, 0, 255, 0, 255, 0, 255, 0, 255, 0, 0, 0, 0]);
  const hidden = areas.paint(Uint8Array.from([1, 2]), ["#ff0000", "#00ff00"], [false, true]);
  assert.deepEqual([...hidden], [0, 0, 0, 0, 0, 255, 0, 255]);
});

test("each class's share is its part of all pixels, also of those without a class", () => {
  assert.deepEqual(areas.shares(Uint8Array.from([0, 1, 1, 2]), 3), [0.5, 0.25, 0]);
  assert.deepEqual(areas.shares(new Uint8Array(0), 2), [0, 0]);
});

test("a map without declared classes names them by their numbers", () => {
  assert.deepEqual(areas.classNames(["tumour", "stroma"], Uint8Array.from([5])), ["tumour", "stroma"]);
  assert.deepEqual(areas.classNames([], Uint8Array.from([0, 3, 1])), ["class 1", "class 2", "class 3"]);
  assert.deepEqual(areas.classNames(undefined, Uint8Array.from([0, 0])), []);
});

test("the strength kept in the browser is a number from 0 to 1, else the standard one", () => {
  assert.equal(areas.readStrength("0.8"), 0.8);
  assert.equal(areas.readStrength("0"), 0);
  for (const kept of [null, "", "much", "1.5", "-0.1"]) assert.equal(areas.readStrength(kept), areas.STRENGTH);
  assert.equal(areas.STORE, "inferra.areas");
});

test("everyone who asks for a map while it loads is told when the loading ends", () => {
  let made = 0, image = null;
  const makeImage = () => { made += 1; image = {}; return image; };
  const called = [];
  assert.equal(areas.load("x://one", () => called.push("first"), makeImage), null);
  assert.equal(areas.load("x://one", () => called.push("second"), makeImage), null);
  assert.equal(made, 1); // the second pane starts no second loading
  image.onerror();
  assert.deepEqual(called, ["first", "second"]);
  assert.equal(areas.load("x://one", () => called.push("late"), makeImage), "failed");
  assert.equal(made, 1);
});

test("more maps are kept than four panes can show, so a map on screen is never loaded again without end", () => {
  assert.ok(areas.KEPT >= 4 * 16);
  let made = 0;
  const images = [];
  const makeImage = () => { made += 1; const image = {}; images.push(image); return image; };
  const shown = Array.from({ length: 20 }, (_, n) => `x://map-${n}`);
  for (let round = 0; round < 5; round++) { // every drawing asks for every shown map again
    shown.forEach((address) => areas.load(address, () => {}, makeImage));
    images.splice(0).forEach((image) => image.onerror());
  }
  assert.equal(made, 20);
});
