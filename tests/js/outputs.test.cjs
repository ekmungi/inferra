// Tests of how a model's declared output and a human set's of the same name become one.
const test = require("node:test");
const assert = require("node:assert/strict");
const shared = require("../../inferra/static/outputs.js");

const HAND = { name: "hand", kind: "landmarks", points: ["wrist"], within: 10, lines: [] };

test("the set's declaration holds and the model's fills what it leaves out", () => {
  const theirs = { name: "hand", kind: "landmarks", points: ["thumb", "index"], within: 2, lines: [["thumb", "index"]] };
  const [found] = shared.merged([HAND], [theirs]);
  assert.deepEqual([found.points, found.within, found.lines], [["thumb", "index", "wrist"], 2, [["thumb", "index"]]]);
  assert.equal(shared.merged([HAND], [{ ...theirs, within: undefined }])[0].within, 10);
});

test("an output that the set does not declare, or declares as another kind, stays the model's", () => {
  assert.deepEqual(shared.merged([HAND], null), [HAND]);
  assert.deepEqual(shared.merged([HAND], [{ name: "hand", kind: "label" }, { name: "foot", kind: "landmarks", points: ["heel"] }]), [HAND]);
});

test("another unit is told, and a unit that one side leaves out is no other unit", () => {
  const age = (unit) => [{ name: "age", kind: "number", unit }];
  assert.equal(shared.otherUnit(age("months"), age("years"), "age"), "years");
  assert.equal(shared.otherUnit(age("years"), age("years"), "age"), "");
  assert.equal(shared.otherUnit(age(""), age("years"), "age"), "");
  assert.equal(shared.otherUnit(age("years"), null, "age"), "");
});
