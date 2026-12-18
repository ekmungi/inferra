// Tests for static/picture-list.js: which pictures the strip shows, their mistakes, and the step to the next one.
const test = require("node:test");
const assert = require("node:assert/strict");
const pictureList = require("../../inferra/static/picture-list.js");

const FILES = ["a", "b", "c", "d"].map((id) => ({ id, name: `folder/Spot-${id}.png` }));
const SCORES = { answers: [
  { id: "one", pictures: [{ media: "a", marked: 3, found: 3, paired: 3, wrong_labels: 0 }, { media: "b", marked: 3, found: 2, paired: 2, wrong_labels: 0 }] },
  { id: "two", pictures: [{ media: "b", marked: 3, found: 4, paired: 3, wrong_labels: 0 }, { media: "c", marked: 0, found: 0, paired: 0, wrong_labels: 1 }] },
] };

test("mistakes are those of the shown models only, missed and false apart", () => {
  const both = pictureList.mistakes(SCORES, ["one", "two"]);
  assert.deepEqual([...both.keys()].sort(), ["b", "c"]);
  assert.deepEqual(both.get("b"), { missed: 1, wrong: 1, labels: 0 });
  assert.deepEqual(both.get("c"), { missed: 0, wrong: 0, labels: 1 });
  assert.deepEqual([...pictureList.mistakes(SCORES, ["one"]).keys()], ["b"]);
  assert.equal(pictureList.mistakes(null, ["one"]).size, 0);
});

test("a wrong label counts only where every object is right", () => {
  assert.deepEqual(pictureList.mistakesIn({ marked: 3, found: 2, paired: 2, wrong_labels: 1 }), { missed: 1, wrong: 0, labels: 0 });
  assert.deepEqual(pictureList.mistakesIn({ marked: 2, found: 2, paired: 2, wrong_labels: 1 }), { missed: 0, wrong: 0, labels: 1 });
});

test("the filter and the search leave the right pictures, in their order", () => {
  const wrong = pictureList.mistakes(SCORES, ["one", "two"]);
  const ids = (options) => pictureList.shown(FILES, wrong, options).map((f) => f.id);
  assert.deepEqual(ids({ only: false, find: "" }), ["a", "b", "c", "d"]);
  assert.deepEqual(ids({ only: true, find: "" }), ["b", "c"]);
  assert.deepEqual(ids({ only: false, find: " spot-D " }), ["d"]);
  assert.deepEqual(ids({ only: true, find: "a.png" }), []);
});

test("a step goes round at the ends, and starts at the first picture when the open one is not shown", () => {
  assert.equal(pictureList.next(FILES, "a", 1), "b");
  assert.equal(pictureList.next(FILES, "a", -1), "d");
  assert.equal(pictureList.next(FILES, "d", 1), "a");
  assert.equal(pictureList.next([FILES[1], FILES[2]], "a", 1), "b");
  assert.equal(pictureList.next([], "a", 1), null);
});

test("only objects and labels can be right or wrong", () => {
  const scores = (total) => ({ answers: [{ pictures: [{}], total }] }), label = { sets: [{ outputs: [{ kind: "label" }] }] };
  assert.equal(pictureList.judged(scores({ f1: 1 }), {}), true);
  assert.equal(pictureList.judged(scores(null), label), true);
  assert.equal(pictureList.judged(scores(null), { sets: [{ outputs: [{ kind: "landmarks" }] }] }), false);
  assert.equal(pictureList.judged(null, label), false);
});

test("a number above two models is the largest of one of them", () => {
  const one = { pictures: [{ media: "a", marked: 3, found: 2, paired: 2, wrong_labels: 0 }] };
  const found = pictureList.mistakes({ answers: [{ id: "x", ...one }, { id: "y", ...one }] }, ["x", "y"]);
  assert.deepEqual(found.get("a"), { missed: 1, wrong: 0, labels: 0 });
});
