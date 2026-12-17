// Tests for static/metrics.js: the standard name, the formula and the conditions of every metric the page shows.
const test = require("node:test");
const assert = require("node:assert/strict");
const metrics = require("../../inferra/static/metrics.js");

test("every metric has a name, a formula, its conditions and one plain sentence", () => {
  for (const key of metrics.keys) {
    const { name, formula, how, plain } = metrics.of(key);
    for (const text of [name, formula, how, plain]) assert.ok(text && text.trim() === text, key);
  }
  assert.equal(metrics.of("nothing"), null);
});

test("the names are the standard ones", () => {
  assert.equal(metrics.of("iou").name, "IoU (Jaccard index)");
  assert.equal(metrics.of("mae").name, "Mean absolute error (MAE)");
  assert.equal(metrics.of("bias").name, "Mean error (bias)");
  assert.equal(metrics.of("mre").name, "Mean radial error (MRE)");
  assert.equal(metrics.of("sdr").name, "Success detection rate (SDR)");
});

test("the help says how finds are paired and which classes macro F1 leaves out", () => {
  for (const key of ["f1", "recall", "precision"]) assert.match(metrics.of(key).how, /closest pair is matched first/);
  assert.match(metrics.of("macro_f1").how, /without a true picture is left out/);
});

test("an interval is written with its share, and left out without one", () => {
  assert.equal(metrics.intervalText([0.91234, 0.99]), "95% interval 0.9123 to 0.9900");
  assert.equal(metrics.intervalText([1, 1]), "no interval, every draw gave 1");
  assert.equal(metrics.intervalText(null), "");
});

test("the words on the pairing name the rule that was really used", () => {
  const pictures = [{ marked: 3, found: 2 }, { marked: 1, found: 1 }, { marked: 0, found: 0 }];
  assert.equal(metrics.pairingText("distance", [2, 2], { pictures }), "matched within 2 px");
  assert.equal(metrics.pairingText("overlap", [2, 5], { pictures, by_distance: 0 }), "paired by overlap");
  assert.equal(metrics.pairingText("overlap", [2, 2], { pictures, by_distance: 1 }), "paired by overlap, and matched within 2 px on 1 picture");
  assert.equal(metrics.pairingText("overlap", [2, 2], { pictures, by_distance: 2 }), "matched within 2 px"); // the empty picture pairs nothing
});
