// The logic of landmarks on the page: which points are compared, their distances and the words of the card.
const test = require("node:test");
const assert = require("node:assert/strict");
const marks = require("../../inferra/static/landmarks.js");

const HAND = { name: "hand", kind: "landmarks", points: ["wrist", "thumb", "index"], lines: [], within: 2 };
const TRUTH = { wrist: [0, 0], thumb: [10, 10], index: [50, 50] };

test("a point is compared when both have a place, and not found when the model gives none", () => {
  const list = marks.points(HAND, { wrist: [3, 4] }, TRUTH);
  assert.deepEqual(list.map((p) => [p.at, p.state, p.distance]), [[1, "compared", 5], [2, "missed", null], [3, "missed", null]]);
  assert.deepEqual(marks.summary(list, 2), { marked: 3, compared: 1, missed: 2, worst: "wrist", largest: 5, mean: 5, right: 0 });
});

test("a point marked outside the region that was run is not held against the model", () => {
  const list = marks.points(HAND, { wrist: [0, 1] }, TRUTH, { x: 0, y: 0, w: 5, h: 5 });
  assert.deepEqual(list.map((p) => p.state), ["compared", "outside", "outside"]);
});

test("without a reference the points found are counted, and a human set's points are marked", () => {
  assert.deepEqual(marks.points(HAND, { wrist: [0, 1] }, null).map((p) => p.state), ["unmarked", "absent", "absent"]);
  assert.deepEqual(marks.points(HAND, null, { wrist: [0, 1] }).map((p) => p.state), ["marked", "absent", "absent"]);
});

test("a distance is given in pixels, and as a length when the picture's resolution is known", () => {
  assert.equal(marks.distanceText(3.25, null), "3.3 px");
  assert.equal(marks.distanceText(4, 250), "4.0 px (1.00 mm)");
  assert.equal(marks.distanceText(4, 0.5), "4.0 px (2.0 µm)");
});

test("the headline says the mean, the largest and what was not found", () => {
  const list = marks.points(HAND, { wrist: [3, 4], thumb: [10, 11] }, TRUTH);
  assert.deepEqual(marks.answerHead(HAND, list, "Reference", null),
    { big: "3.0 px", label: "mean radial error · hand", line: "largest 5.0 px at wrist; 1 of 3 points not found" });
  assert.equal(marks.answerHead(HAND, marks.points(HAND, {}, TRUTH), "Reference", null).big, "–");
  assert.equal(marks.answerHead(HAND, marks.points(HAND, { wrist: [0, 0] }, null), null, null).big, "1 of 3");
  assert.equal(marks.referenceHead(HAND, marks.points(HAND, null, TRUTH)).big, "3 of 3");
  assert.equal(marks.rightText(HAND, list, null), "1 of 3 within 2.0 px");
  assert.equal(marks.rightText({ ...HAND, within: undefined }, list, null), "");
});

test("the table's texts keep the points not found beside the mean", () => {
  const table = { marked: 5, compared: 4, missed: 1, mean: 2.5, largest: 5, share: 0.4, within: 2, with_both: 2, mpp: null };
  assert.equal(marks.headline(table), "Mean radial error (MRE) 2.5 px");
  assert.equal(marks.detail(table), "4 of 5 points in 2 pictures compared; largest 5.0 px; Success detection rate (SDR) 40% within 2.0 px; 1 not found, and not in the mean.");
  assert.equal(marks.headline({ ...table, mean: null }), "Nothing to compare");
  assert.equal(marks.detail({ ...table, marked: 0 }), "");
  assert.equal(marks.pictureLine({ mean: 2, largest: 3, worst: "wrist", missed: 1 }, null), "mean 2.0 px, largest 3.0 px at wrist; 1 not found");
  assert.equal(marks.pictureLine({ mean: null, missed: 0 }, null), "no point marked");
});

test("the coverage of a table of points counts pictures, not points", () => {
  global.number = (n) => String(n);
  const labels = require("../../inferra/static/labels.js");
  const table = { pictures: 3, with_reference: 2, with_answer: 3, with_both: 2, compared: 9 };
  assert.match(labels.coverText(table, "landmark"), /^2 of this project's 3 pictures/);
});

test("a share says all or none only when it is exactly that", () => {
  assert.deepEqual([1, 0, 0.5, 0.999, 0.99999, 0.0001, 0.994].map(marks.shareText), ["100%", "0%", "50%", "99.9%", "99.9%", "0.1%", "99%"]);
});
