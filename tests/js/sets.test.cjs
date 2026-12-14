// Tests for static/sets.js: the human annotation sets in a pane's list, the set the models' panes use,
// remembered per project, the line that describes a set, and a result scored against a set. Run with `node --test`.

const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const humanSets = require(path.join(__dirname, "..", "..", "inferra", "static", "sets.js"));

const a = { id: "aaaa11112222", label: "VACVPlaque", shape: "outlines", note: "", distance: 10,
  marks: [{ x: 1, y: 1, cls: "plaque" }, { x: 50, y: 50, cls: "plaque", outline: [[45, 45], [55, 45], [50, 55]] }, { x: 90, y: 90, cls: "plaque" }] };
const b = { id: "bbbb33334444", label: "Recount", shape: "points", note: "", distance: 8, marks: [{ x: 2, y: 2, cls: "plaque" }] };

test("a set choice is named by its set, and model ids are never set choices", () => {
  assert.equal(humanSets.choiceOf(a.id), "marks:aaaa11112222");
  assert.equal(humanSets.isSetChoice("marks:aaaa11112222"), true);
  assert.equal(humanSets.isSetChoice("marks"), true);
  assert.equal(humanSets.isSetChoice("blob-finder"), false);
  assert.equal(humanSets.isSetChoice(null), false);
});

test("a choice finds its set among the file's, and the plain choice means the first", () => {
  assert.equal(humanSets.setOfChoice("marks:bbbb33334444", [a, b]), b);
  assert.equal(humanSets.setOfChoice("marks", [a, b]), a);
  assert.equal(humanSets.setOfChoice("marks:cccc", [a, b]), null);
  assert.equal(humanSets.setOfChoice("blob-finder", [a, b]), null);
  assert.equal(humanSets.setOfChoice("marks", []), null);
});

test("one set keeps today's wording, more add the label", () => {
  assert.deepEqual(humanSets.paneOptions([a]).map((o) => o.text), ["Human annotations"]);
  assert.deepEqual(humanSets.paneOptions([a, b]).map((o) => o.text), ["Human annotations: VACVPlaque", "Human annotations: Recount"]);
  assert.deepEqual(humanSets.paneOptions([a, b]).map((o) => o.value), ["marks:aaaa11112222", "marks:bbbb33334444"]);
  const none = humanSets.paneOptions([]);
  assert.equal(none.length, 1);
  assert.equal(none[0].text, "Human annotations (none for this file)");
  assert.equal(none[0].disabled, true);
});

test("the default set is named plainly beside other sets, whatever its capitals", () => {
  const human = { ...a, id: "cccc55556666", label: "Human annotations" };
  const shouted = { ...a, id: "dddd77778888", label: "HUMAN ANNOTATIONS" };
  assert.deepEqual(humanSets.paneOptions([human, b]).map((o) => o.text), ["Human annotations", "Human annotations: Recount"]);
  assert.deepEqual(humanSets.paneOptions([b, shouted]).map((o) => o.text), ["Human annotations: Recount", "Human annotations"]);
  assert.deepEqual(humanSets.paneOptions([{ ...b, label: "Human annotations 2" }, human]).map((o) => o.text),
    ["Human annotations: Human annotations 2", "Human annotations"]);
});

test("a pane keeps its set, else takes the file's first", () => {
  assert.equal(humanSets.usableChoice("marks:bbbb33334444", [a, b]), "marks:bbbb33334444");
  assert.equal(humanSets.usableChoice("marks:bbbb33334444", [a]), "marks:aaaa11112222");
  assert.equal(humanSets.usableChoice("marks", [b, a]), "marks:bbbb33334444");
  assert.equal(humanSets.usableChoice("marks:aaaa11112222", []), null);
  assert.equal(humanSets.usableChoice("blob-finder", [a]), null);
});

test("the set choice is remembered per project and defaults to the first", () => {
  const sets = [{ id: a.id }, { id: b.id }];
  assert.equal(humanSets.chosenSet("p1", sets, {}), a.id);
  assert.equal(humanSets.chosenSet("p1", sets, { p1: b.id }), b.id);
  assert.equal(humanSets.chosenSet("p1", sets, { p1: "gone" }), a.id);
  assert.equal(humanSets.chosenSet("p1", [], { p1: b.id }), null);
  const stored = { p0: a.id };
  const kept = humanSets.remember(stored, "p1", b.id);
  assert.deepEqual(kept, { p0: a.id, p1: b.id });
  assert.deepEqual(stored, { p0: a.id });
  assert.equal(humanSets.STORE, "inferra.sets");
});

test("what the browser kept reads back, and damaged storage gives nothing", () => {
  assert.deepEqual(humanSets.readStore('{"p1": "aaaa11112222"}'), { p1: "aaaa11112222" });
  assert.deepEqual(humanSets.readStore(null), {});
  assert.deepEqual(humanSets.readStore("not json"), {});
  assert.deepEqual(humanSets.readStore('["p1"]'), {});
  assert.deepEqual(humanSets.readStore('{"p1": 3, "p2": "b"}'), { p2: "b" });
});

test("the models' panes use the chosen set when the file has it, else the file's first", () => {
  assert.equal(humanSets.shownSet(b.id, [a, b]), b);
  assert.equal(humanSets.shownSet(b.id, [a]), a);
  assert.equal(humanSets.shownSet(null, [b, a]), b);
  assert.equal(humanSets.shownSet(a.id, []), null);
});

test("a set's line names its shape, where it came from and its count on the picture", () => {
  assert.equal(humanSets.setLine({ shape: "outlines", format: "masks" }, 16), "Outlines, made from instance masks · 16 on this picture");
  assert.equal(humanSets.setLine({ shape: "points", format: "marks" }, 15), "Points · 15 on this picture");
  assert.equal(humanSets.setLine({ shape: "boxes", format: "coco" }, 0), "Boxes, made from COCO · none on this picture");
  assert.equal(humanSets.setLine({ shape: "mixed", format: "geojson" }, null), "A mix of points, boxes and outlines, made from GeoJSON");
  assert.equal(humanSets.setLine({ shape: "points", format: "csv" }, 1), "Points, made from CSV · 1 on this picture");
});

test("a result is scored against the chosen set", () => {
  const result = {
    objects: [{ x: 50, y: 51, cls: "plaque" }, { x: 200, y: 200, cls: "plaque" }],
    scores: {
      [a.id]: { rows: [{ name: "all", marked: 2, found: 2, paired: 1 }], by_class: false, distance: 10,
        in_region: [1, 2], mark_paired: [true, false], paired: [true, false] },
    },
  };
  const scored = humanSets.scoreFor(result, a);
  assert.deepEqual(scored.score, { rows: result.scores[a.id].rows, by_class: false, distance: 10, rule: "distance", share: null,
    noOverlap: "" });
  assert.deepEqual(scored.objects.map((o) => o.paired), [true, false]);
  assert.deepEqual(scored.marks.map((m) => [m.x, m.paired]), [[50, true], [90, false]]);
  assert.equal(scored.marks[0].outline, a.marks[1].outline);
  assert.equal(result.objects[0].paired, undefined);
  assert.equal(a.marks[1].paired, undefined);
  assert.equal(humanSets.scoreFor(result, b), null);
  assert.equal(humanSets.scoreFor({ objects: [] }, a), null);
  assert.equal(humanSets.scoreFor(result, null), null);
});

test("a set that declares a label names it, with the open picture's label, and says nothing of objects it lacks", () => {
  const animal = { format: "marks", shape: "points", classes: [], outputs: [{ name: "animal", kind: "label", classes: ["dog", "cat"] }] };
  assert.equal(humanSets.setLine(animal, null), 'Label "animal"');
  assert.equal(humanSets.setLine(animal, 0, { animal: { cls: "cat" } }), 'Label "animal" · cat on this picture');
  assert.equal(humanSets.setLine(animal, 0, {}), 'Label "animal" · none on this picture');
  const both = { ...animal, classes: ["cell"], outputs: [...animal.outputs, { name: "grade", kind: "label", classes: ["1", "2"] }] };
  const hand = { shape: "points", format: "marks", classes: [], outputs: [{ name: "hand", kind: "landmarks" }, { name: "age", kind: "number" }] };
  assert.equal(humanSets.setLine(hand, 0, {}), 'Landmarks "hand"; Number "age"');
  assert.equal(humanSets.setLine(hand, 2, {}), 'Landmarks "hand"; Number "age"; Points · 2 on this picture');
  assert.equal(humanSets.setLine(both, 3, { animal: { cls: "cat" }, grade: { cls: "2" } }),
    "Labels animal, grade · animal: cat, grade: 2 on this picture; Points · 3 on this picture");
  assert.equal(humanSets.setLine({ format: "marks", shape: "points" }, 2), "Points · 2 on this picture"); // as before
});

test("a label called constructor is not read from the object's own machinery", () => {
  const odd = { format: "marks", shape: "points", classes: [], outputs: [{ name: "constructor", kind: "label", classes: ["a"] }] };
  assert.equal(humanSets.setLine(odd, 0, {}), 'Label "constructor" \u00b7 none on this picture');
});

test("a result is compared by overlap when that is asked for and was computed, else by distance", () => {
  const set = { id: "s1", marks: [{ x: 1, y: 1, cls: "a" }, { x: 9, y: 9, cls: "a" }] };
  const result = { objects: [{ x: 1, y: 1, cls: "a" }, { x: 9, y: 9, cls: "a" }], scores: { s1: {
    rows: [{ name: "all", paired: 2 }], by_class: false, distance: 10, in_region: [0, 1], mark_paired: [true, true], paired: [true, true],
    overlap: { rows: [{ name: "all", paired: 1, overlap: 0.8, pq: 0.4 }], by_class: false, share: 0.5, mark_paired: [true, false], paired: [false, true] } } } };
  const byDistance = humanSets.scoreFor(result, set);
  assert.deepEqual([byDistance.score.rule, byDistance.score.share, byDistance.score.noOverlap], ["distance", null, ""]);
  assert.deepEqual(byDistance.objects.map((o) => o.paired), [true, true]);
  const byOverlap = humanSets.scoreFor(result, set, true);
  assert.deepEqual([byOverlap.score.rule, byOverlap.score.share, byOverlap.score.rows[0].paired], ["overlap", 0.5, 1]);
  assert.deepEqual([byOverlap.objects.map((o) => o.paired), byOverlap.marks.map((m) => m.paired)], [[false, true], [true, false]]);
  const points = { ...result, scores: { s1: { ...result.scores.s1, overlap: null } } };
  const fallen = humanSets.scoreFor(points, set, true);
  assert.deepEqual([fallen.score.rule, fallen.score.noOverlap, fallen.score.rows[0].paired], ["distance", "shapes", 2]);
  const crowded = { ...result, scores: { s1: { ...result.scores.s1, overlap: null, no_overlap: "many" } } };
  assert.equal(humanSets.scoreFor(crowded, set, true).score.noOverlap, "many");
  assert.equal(humanSets.scoreFor(crowded, set, false).score.noOverlap, "");
});
