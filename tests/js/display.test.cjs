// Tests for static/display.js: the display options kept in this browser between visits. Run with `node --test`.

const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const display = require(path.join(__dirname, "..", "..", "inferra", "static", "display.js"));

test("display options read back, and damaged storage gives the defaults", () => {
  assert.deepEqual(display.read(null), { marks: true, onlyMistakes: false, dim: false, byOverlap: false });
  assert.deepEqual(display.read("not json"), { marks: true, onlyMistakes: false, dim: false, byOverlap: false });
  assert.deepEqual(display.read("[true]"), { marks: true, onlyMistakes: false, dim: false, byOverlap: false });
  assert.equal(display.STORE, "inferra.display");
});

test("each kept option is used, and a missing or strange one takes its default", () => {
  assert.deepEqual(display.read('{"marks": false, "onlyMistakes": true, "dim": true}'), { marks: false, onlyMistakes: true, dim: true, byOverlap: false });
  assert.deepEqual(display.read('{"dim": true}'), { marks: true, onlyMistakes: false, dim: true, byOverlap: false });
  assert.deepEqual(display.read('{"marks": "no", "dim": 1}'), { marks: true, onlyMistakes: false, dim: false, byOverlap: false });
});

test("options written are read back the same", () => {
  const options = { marks: false, onlyMistakes: false, dim: true, byOverlap: false };
  assert.deepEqual(display.read(display.write(options)), options);
  assert.deepEqual(display.read(display.write({ marks: true, onlyMistakes: true, dim: false, setId: "x" })),
    { marks: true, onlyMistakes: true, dim: false, byOverlap: false });
});

test("pairing by overlap is kept like the other options, and is off until it is chosen", () => {
  assert.equal(display.read(null).byOverlap, false);
  assert.equal(display.read(display.write({ marks: true, byOverlap: true })).byOverlap, true);
  assert.equal(display.read('{"byOverlap": "yes"}').byOverlap, false);
});
