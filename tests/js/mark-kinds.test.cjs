// Tests for static/mark-kinds.js: what kind of mark an object is, and which kinds the legend shows.
const test = require("node:test");
const assert = require("node:assert/strict");
const markKinds = require("../../inferra/static/mark-kinds.js");

test("an object's kind follows from its side and from whether it found a partner", () => {
  assert.equal(markKinds.kindOf({ paired: true }, false), "found");
  assert.equal(markKinds.kindOf({ paired: false }, false), "wrong");
  assert.equal(markKinds.kindOf({}, false), "found"); // nothing to compare with, so it is no mistake
  assert.equal(markKinds.kindOf({ paired: true }, true), "ring");
  assert.equal(markKinds.kindOf({ paired: false }, true), "missed");
  assert.equal(markKinds.kindOf({}, true), "ring");
});

test("the legend's choice survives a visit, and a damaged one shows everything", () => {
  const all = { found: true, missed: true, wrong: true, ring: true };
  assert.deepEqual(markKinds.read(null), all);
  assert.deepEqual(markKinds.read("{broken"), all);
  assert.deepEqual(markKinds.read('{"ring": false, "found": 3}'), { ...all, ring: false });
  assert.deepEqual(markKinds.read(markKinds.write(markKinds.toggled(all, "missed"))), { ...all, missed: false });
  assert.deepEqual(all, { found: true, missed: true, wrong: true, ring: true }); // toggled changes nothing in place
});

/** The hue of a colour "#rrggbb" in degrees, or null for a grey. */
function hueOf(color) {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(color.slice(i, i + 2), 16));
  const high = Math.max(r, g, b), span = high - Math.min(r, g, b);
  if (span < 20) return null;
  const sixth = high === r ? (g - b) / span : high === g ? 2 + (b - r) / span : 4 + (r - g) / span;
  return (60 * sixth + 360) % 360;
}

test("no standard class colour can be taken for the amber or the pink of a mistake", () => {
  const read = (...parts) => require("node:fs").readFileSync(require("node:path").join(__dirname, "..", "..", "inferra", ...parts), "utf8");
  const spare = read("static", "classes.js").match(/SPARE_COLORS = \[(.*)\]/)[1].match(/#[0-9a-f]{6}/g);
  const example = Object.values(JSON.parse(read("examples", "blob-finder", "model.json")).colors);
  for (const color of [...spare, ...example]) {
    const hue = hueOf(color);
    assert.ok(hue === null || (hue > 65 && hue < 290), `${color} is near amber or pink`);
  }
});
