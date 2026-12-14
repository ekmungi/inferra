// The logic of heat maps on the page: the colours, the cut-off, the legend's words and the choice of the map.
const test = require("node:test");
const assert = require("node:assert/strict");
global.pictureNumbers = require("../../inferra/static/numbers.js");
const heat = require("../../inferra/static/heat.js");

test("a stronger pixel is more solid, in one colour, and the weakest is clear", () => {
  const painted = heat.paint([0, 1, 128, 255], 0);
  assert.deepEqual([...painted].filter((_, i) => i % 4 === 3), [0, 1, 128, 255]);
  assert.deepEqual([...painted.slice(4, 7)], [...painted.slice(12, 15)]);
});

test("nothing is drawn below the cut-off", () => {
  assert.deepEqual([...heat.paint([127, 128], 0.5)].filter((_, i) => i % 4 === 3), [0, 128]);
});

test("the legend gives the values of the output's scale, or a percentage without one", () => {
  const dose = { name: "dose", kind: "heat", unit: "Gy", low: 0, high: 20 };
  assert.equal(heat.valueText(dose, 0.5), global.pictureNumbers.valueText(10, "Gy"));
  assert.equal(heat.valueText({ name: "attention", kind: "heat" }, 0.1), "10%");
  assert.equal(heat.valueText(undefined, 1), "100%");
});

test("the map drawn is the one chosen, the first one, or none by choice", () => {
  assert.equal(heat.chosen(["a", "b"], "b"), "b");
  assert.equal(heat.chosen(["a", "b"], undefined), "a");
  assert.equal(heat.chosen(["a", "b"], "gone"), "a");
  assert.equal(heat.chosen(["a", "b"], ""), "");
  assert.equal(heat.chosen([], "a"), "");
});

test("the sliders start as they were left, and as standard when nothing readable was kept", () => {
  assert.deepEqual(heat.read(heat.write({ strength: 0.3, cut: 0 })), { strength: 0.3, cut: 0 });
  [null, "", "{", "3", '{"strength": 7, "cut": "x"}'].forEach((text) => assert.deepEqual(heat.read(text), heat.STANDARD));
});

test("the legend is clear up to the cut-off", () => {
  assert.match(heat.gradient(0.25), /transparent 25%, rgba\(255, 90, 31, 0\.25\) 25%/);
});
