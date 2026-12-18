// Tests for static/labels.js: the pane choice of a model's stored answers, a picture's labels as the card's rows,
// and the lists the results window shows. Run with `node --test`.

const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const labels = require(path.join(__dirname, "..", "..", "inferra", "static", "labels.js"));

const STORED = [{ id: "aaa111", model: "exp-001-run-001", label: "exp-001-run-001 (stored answers)" }];

test("a stored-answers choice is told from a model and from a human set", () => {
  const choice = labels.choiceOf("aaa111");
  assert.equal(choice, "answers:aaa111");
  assert.equal(labels.isAnswersChoice(choice), true);
  assert.equal(labels.isAnswersChoice("marks:aaa111"), false);
  assert.equal(labels.isAnswersChoice("unet"), false);
  assert.equal(labels.isAnswersChoice(null), false);
  assert.deepEqual(labels.answersOf(choice, STORED), STORED[0]);
  assert.equal(labels.answersOf("answers:zzz", STORED), null);
  assert.equal(labels.answersOf("unet", STORED), null);
});

test("a choice that shows what is on file runs nothing", () => {
  assert.equal(labels.showsFile("marks"), true);
  assert.equal(labels.showsFile("marks:abc"), true);
  assert.equal(labels.showsFile("answers:abc"), true);
  assert.equal(labels.showsFile("unet"), false);
});

test("a confidence reads as a whole percentage, and nothing when there is none", () => {
  assert.equal(labels.percent(0.974), "97%");
  assert.equal(labels.percent(1), "100%");
  assert.equal(labels.percent(0.004), "under 1%");
  assert.equal(labels.percent(0.9996), "over 99%");
  assert.equal(labels.percent(undefined), "");
});

test("the card's rows pair each label with the reference of the same name", () => {
  const rows = labels.rows({ animal: { cls: "dog", score: 0.89, scores: { dog: 0.89, cat: 0.11 } }, coat: { cls: "long" } },
    { animal: { cls: "cat" } });
  assert.deepEqual(rows, [
    { name: "animal", cls: "dog", score: 0.89, scores: [["dog", 0.89], ["cat", 0.11]], reference: "cat", correct: false },
    { name: "coat", cls: "long", score: null, scores: [], reference: null, correct: null },
  ]);
  assert.deepEqual(labels.rows(undefined, undefined), []);
});

test("a live run's rows take the server's verdicts, and none for a run on a part of the picture", () => {
  const result = { labels: { animal: { cls: "cat", score: 0.7 } }, whole: true,
    scores: { s1: { labels: { animal: { reference: "cat", correct: true } } } } };
  assert.deepEqual(labels.resultRows(result, { id: "s1" })[0], { name: "animal", cls: "cat", score: 0.7, scores: [],
    reference: "cat", correct: true });
  assert.equal(labels.resultRows({ ...result, whole: false, scores: { s1: { labels: {} } } }, { id: "s1" })[0].correct, null);
  assert.equal(labels.resultRows(result, null)[0].reference, null);
  assert.deepEqual(labels.resultRows({ objects: [] }, null), []);
});

test("the verdict line says right, wrong, or why there is none", () => {
  const row = { name: "animal", cls: "dog", reference: "cat", correct: false };
  assert.equal(labels.verdictText(row, "Reference standard"), "Wrong: Reference standard says cat");
  assert.equal(labels.verdictText({ ...row, cls: "cat", correct: true }, "Reference standard"), "Correct, as Reference standard says");
  assert.equal(labels.verdictText({ ...row, reference: null, correct: null }, "Reference standard"), "Reference standard has no label for this picture");
  assert.equal(labels.verdictText({ ...row, reference: null, correct: null }, null), "No human annotations to compare with");
  assert.equal(labels.verdictText({ ...row, reference: null, correct: null }, "Reference standard", false),
    "For the drawn region, so not compared with the picture's label");
});

const TABLE = {
  pictures: 5, with_reference: 4, with_answer: 5, compared: 4, correct: 3, accuracy: 0.75, interval: [0.3006, 0.9544],
  macro_f1: 0.7333, classes: ["dog", "cat"], counts: [[2, 0], [1, 1]],
  rows: [
    { media: "m2", name: "p2.png", reference: "cat", answer: "dog", score: 0.89, correct: false },
    { media: "m1", name: "p1.png", reference: "cat", answer: "cat", score: 0.9, correct: true },
    { media: "m3", name: "p3.png", reference: "dog", answer: "dog", score: 0.88, correct: true },
    { media: "m4", name: "p4.png", reference: "dog", answer: "dog", score: 0.87, correct: true },
    { media: "m5", name: "p5.png", reference: null, answer: "dog", score: 0.5, correct: null },
  ],
};

test("the window's headline gives the accuracy with its interval and says what it covers", () => {
  assert.equal(labels.headline(TABLE), "3 of 4 correct");
  assert.equal(labels.accuracyText(TABLE), "Accuracy 0.750 (95% interval 0.301 to 0.954), macro F1 0.733");
  assert.equal(labels.coverText(TABLE), "4 of this project's 5 pictures have a reference label and an answer. 1 has no reference label.");
  const none = { ...TABLE, compared: 0, correct: 0, accuracy: null, interval: null, macro_f1: null, with_reference: 0, with_answer: 0, pictures: 2 };
  assert.equal(labels.headline(none), "Nothing to compare");
  assert.equal(labels.accuracyText(none), "");
  assert.equal(labels.coverText(none), "None of this project's 2 pictures has both a reference label and an answer. 2 have no reference label. 2 have no stored answer.");
});

test("the window lists the mistakes, or the pictures of one cell", () => {
  assert.deepEqual(labels.pictures(TABLE, null).map((r) => r.media), ["m2"]);
  assert.deepEqual(labels.pictures(TABLE, { reference: "dog", answer: "dog" }).map((r) => r.media), ["m3", "m4"]);
  assert.equal(labels.listTitle(TABLE, null), "1 wrong answer, the most confident first");
  assert.equal(labels.listTitle(TABLE, { reference: "dog", answer: "dog" }), "2 pictures: the reference says dog, the model answered dog");
  assert.equal(labels.pictureLine(TABLE.rows[0]), "answered dog (89%), reference cat");
  assert.equal(labels.pictureLine({ ...TABLE.rows[0], score: null }), "answered dog, reference cat");
});

test("a grid is drawn only for a number of classes a person can read", () => {
  assert.equal(labels.drawsGrid(TABLE), true);
  assert.equal(labels.drawsGrid({ ...TABLE, classes: Array.from({ length: 31 }, (_, i) => `c${i}`) }), false);
  assert.equal(labels.drawsGrid({ ...TABLE, classes: [] }), false);
});

test("a label called constructor or toString is a name like any other", () => {
  const rows = labels.rows({ constructor: { cls: "a" }, toString: { cls: "b" } }, {});
  assert.deepEqual(rows.map((r) => [r.name, r.reference, r.correct]), [["constructor", null, null], ["toString", null, null]]);
  assert.equal(labels.verdictText(rows[0], "Reference standard"), "Reference standard has no label for this picture");
  const live = labels.resultRows({ labels: { constructor: { cls: "a" } }, scores: { s1: { labels: {} } } }, { id: "s1" });
  assert.deepEqual([live[0].reference, live[0].correct], [null, null]);
});

test("a label whose classes are in order says how many answers are a step off", () => {
  const ordered = { within_one: 0.8, one_off: 1, further: 2, kappa: 0.5123 };
  assert.equal(labels.stepsText({ ordered }), "80% right or one step off (1 one step, 2 further), weighted kappa 0.512");
  assert.equal(labels.stepsText({ ordered: { ...ordered, kappa: null } }), "80% right or one step off (1 one step, 2 further)");
  assert.equal(labels.stepsText({ ordered: null }), "");
});

test("the head says what people called the picture when the label is wrong", () => {
  assert.deepEqual(labels.verdictSign({ correct: false, reference: "middle" }), { text: "annotated middle", cls: "wrong-mark" });
  assert.deepEqual(labels.verdictSign({ correct: true, reference: "high" }), { text: "right", cls: "right-mark" });
});

test("a label that was not compared has no sign", () => {
  assert.equal(labels.verdictSign({ correct: null, reference: null }), null);
  assert.equal(labels.verdictSign({ correct: false, reference: "middle" }, false), null);
});
