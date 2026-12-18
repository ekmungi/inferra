// Tests for static/overview-rows.js: the rows of the overviews of pictures and projects, their order, and the view kept.
const test = require("node:test");
const assert = require("node:assert/strict");
global.pictureList = require("../../inferra/static/picture-list.js"); // the page loads it before overview-rows.js
global.number = (n) => String(n); // util.js gives the page its own
const rows = require("../../inferra/static/overview-rows.js");

const FILES = [{ id: "a", name: "set/dot-2.png", kind: "picture" }, { id: "b", name: "dot-10.png", kind: "picture" },
  { id: "c", name: "dot-1.png", kind: "picture" }, { id: "d", name: "film.mp4", kind: "video" }];
const ANSWERS = { pictures: [{ media: "a", marked: 3, found: 3, paired: 3, wrong_labels: 0 },
  { media: "b", marked: 3, found: 2, paired: 1, wrong_labels: 1 }, { media: "c", marked: 1, found: 2, paired: 1, wrong_labels: 0 }] };

test("a picture's row holds the model's counts, and none where nothing was compared", () => {
  const [a, b, , d] = rows.pictures(FILES, ANSWERS);
  assert.deepEqual(a, { id: "a", name: "dot-2.png", kind: "picture", marked: 3, found: 3, missed: 0, wrong: 0, labels: 0 });
  assert.deepEqual([b.missed, b.wrong, b.labels], [2, 1, 0]);
  assert.equal(d.missed, null);
  assert.equal(rows.pictures(FILES, null)[0].found, null);
});

test("the worst pictures come first, and those without a comparison last", () => {
  const made = rows.pictures(FILES, ANSWERS);
  assert.deepEqual(rows.worstFirst(made).map((r) => r.id), ["b", "c", "a", "d"]);
  assert.equal(made[0].id, "a"); // the rows given stay as they were
});

test("a column sorts both ways, names by their numbers, and missing values stay last", () => {
  const made = rows.pictures(FILES, ANSWERS);
  assert.deepEqual(rows.sorted(made, "name", false).map((r) => r.name), ["dot-1.png", "dot-2.png", "dot-10.png", "film.mp4"]);
  assert.deepEqual(rows.sorted(made, "found", true).map((r) => r.id), ["a", "b", "c", "d"]);
  assert.equal(rows.sorted(made, "found", false).at(-1).id, "d");
});

test("the view is kept for each overview, and a damaged entry means cards", () => {
  const kept = rows.withEntry(null, "pictures", "list");
  assert.equal(rows.viewOf(kept, "pictures"), "list");
  assert.equal(rows.viewOf(kept, "projects"), "cards");
  assert.equal(rows.viewOf("{broken", "pictures"), "cards");
  assert.equal(rows.viewOf('{"pictures":"table"}', "pictures"), "cards");
  assert.equal(rows.viewOf(rows.withEntry(kept, "projects", "list"), "pictures"), "list");
});

test("a project says which files it holds", () => {
  assert.equal(rows.heldText({ kinds: { video: 1, picture: 2 } }), "2 pictures, 1 video");
  assert.equal(rows.heldText({}), "no pictures yet");
});

test("a project's row counts each model once and names the kinds of results", () => {
  const project = { id: "p", name: "Dots", files: 60, models: ["m1"], cover: "a", sets: [{ classes: ["dot"], outputs: [{ kind: "label" }] }],
    answers: [{ model: "m1", classes: ["dot"], outputs: [{ kind: "label" }] }, { model: "m2", classes: [], outputs: [{ kind: "number" }] }] };
  const [row] = rows.projects([project], '{"p":"2026-12-17T10:00:00Z"}');
  assert.deepEqual([row.models, row.kinds, row.opened, row.cover], [2, "Objects, Label, Number", "2026-12-17T10:00:00Z", "a"]);
  assert.deepEqual([rows.projects([{ id: "q", name: "New", files: 0 }], null)[0].kinds, rows.kindsOf({ sets: [{}] })], ["", "Objects"]);
});

test("a project of landmarks holds no objects, and an empty one may still get some", () => {
  assert.equal(rows.holdsObjects({ sets: [{ classes: [], outputs: [{ kind: "landmarks" }] }] }), false);
  assert.equal(rows.holdsObjects({ sets: [{ classes: ["dot"], outputs: [] }] }), true);
  assert.equal(rows.holdsObjects({}), true);
});
