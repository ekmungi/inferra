// Tests for static/numbers.js: how numbers are written, the card's rows, and the agreement plot. Run with `node --test`.

const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const numbers = require(path.join(__dirname, "..", "..", "inferra", "static", "numbers.js"));

const AGE = [{ name: "age", kind: "number", unit: "years" }, { name: "share", kind: "number", unit: "%" }];

test("a value is written out, whole numbers in full and others with four digits", () => {
  const texts = { 7: "7", 3431: "3,431", 12345.6: "12,346", 41.53: "41.53", 0.001234: "0.001234", 0: "0", "-2.5": "−2.5" };
  Object.entries(texts).forEach(([value, text]) => assert.equal(numbers.plain(Number(value)), text));
  assert.equal(numbers.plain(2.5e15), "2.50e+15");
  assert.equal(numbers.plain(-1.5e-8), "−1.50e-8");
  assert.equal(numbers.valueText(12, "%"), "12%");
  assert.equal(numbers.valueText(12, "years"), "12 years");
  assert.equal(numbers.valueText(12, ""), "12");
});

test("a difference carries its sign", () => {
  assert.equal(numbers.differenceText(3, "years"), "+3 years");
  assert.equal(numbers.differenceText(-1.5, "years"), "−1.5 years");
  assert.equal(numbers.differenceText(0, "years"), "0 years");
});

test("a picture's numbers become rows with the reference of the same name", () => {
  const [age, share] = numbers.rows({ age: { value: 43, low: 38, high: 48 }, share: { value: 5 } }, { age: { value: 40 } }, AGE);
  assert.deepEqual(age, { name: "age", otherUnit: "", value: 43, low: 38, high: 48, unit: "years", reference: 40, difference: 3 });
  assert.equal(share.reference, null);
  assert.equal(numbers.rangeText(age), "the model's range is 38 to 48 years");
  assert.equal(numbers.rangeText(share), "");
  assert.equal(numbers.verdictText(age, "Reference standard"), "+3 years against Reference standard, which says 40 years");
  assert.equal(numbers.verdictText(share, "Reference standard"), "Reference standard has no number for this picture");
  assert.equal(numbers.verdictText(age, null), "No human annotations to compare with");
  assert.match(numbers.verdictText(age, "Reference standard", false), /drawn region/);
  assert.equal(numbers.rows({ constructor: { value: 1 } }, {}, [])[0].reference, null);
});

const TABLE = { unit: "years", mean_error: 2, bias: 1, limits: [-3.2, 5.2], rows: [
  { media: "a", reference: 40, answer: 43, difference: 3 }, { media: "b", reference: 50, answer: 49, difference: -1 },
  { media: "c", reference: null, answer: 5, difference: null }] };

test("the window's texts say how far off the model is and which way", () => {
  assert.equal(numbers.headline(TABLE), "Mean absolute error (MAE) 2 years");
  assert.equal(numbers.biasText(TABLE), "Mean error (bias) +1 years: the model is too high on average. "
    + "95% limits of agreement: −3.2 to +5.2 years.");
  assert.equal(numbers.headline({ mean_error: null }), "Nothing to compare");
  assert.equal(numbers.biasText({ bias: null }), "");
  assert.equal(numbers.pictureLine(TABLE.rows[0], "years"), "+3 years: answered 43, reference 40");
});

test("the plot puts a right answer on the diagonal and one too high above it", () => {
  const drawn = numbers.plot(TABLE, 300);
  assert.equal(drawn.points.length, 2);
  const [high, low] = drawn.points;
  assert.ok(high.y < 300 - high.x && low.y > 300 - low.x);
  drawn.ticks.forEach((t) => assert.ok(Math.abs(t.x + t.y - 300) < 1e-9 && t.x >= 0 && t.x <= 300));
  assert.ok(drawn.ticks.length >= 3);
  assert.equal(numbers.plot({ rows: [TABLE.rows[2]] }, 300), null);
  const one = numbers.plot({ rows: [{ reference: 5, answer: 5, difference: 0 }] }, 300); // no span between the values
  assert.deepEqual([Math.round(one.points[0].x), Math.round(one.points[0].y)], [150, 150]);
});

test("the axis marks are round values", () => {
  assert.deepEqual(numbers.ticks(38, 52), [40, 45, 50]);
  assert.deepEqual(numbers.ticks(0, 1).map((v) => numbers.plain(v)), ["0", "0.2", "0.4", "0.6", "0.8", "1"]);
});

test("numbers in two units are shown and not compared", () => {
  const declared = (unit) => [{ name: "age", kind: "number", unit }];
  const [row] = numbers.rows({ age: { value: 48 } }, { age: { value: 4 } }, declared("months"), declared("years"));
  assert.equal(row.difference, null);
  assert.equal(numbers.verdictText(row, "Reference"), "Not compared: Reference says 4 years, in another unit");
});

test("what only rounding left is no difference, and two listed values differ when they do", () => {
  assert.equal(numbers.rows({ a: { value: 0.1 + 0.2 } }, { a: { value: 0.3 } }, [])[0].difference, 0);
  assert.equal(numbers.pictureLine({ difference: 0.4, answer: 12345.4, reference: 12345 }, "cells"), "+0.4 cells: answered 12,345.4, reference 12,345");
});

test("the head says how far a number lies from the reference, and in which direction", () => {
  const row = { value: 96, reference: 93, difference: 3, unit: "months", otherUnit: null };
  assert.deepEqual(numbers.verdictSign(row), { text: "3 months too high", cls: "off-mark" });
  assert.deepEqual(numbers.verdictSign({ ...row, difference: -3 }), { text: "3 months too low", cls: "off-mark" });
  assert.deepEqual(numbers.verdictSign({ ...row, difference: 0 }), { text: "exact", cls: "right-mark" });
});

test("a number without a reference, in another unit or of a region has no sign", () => {
  const row = { value: 96, reference: 93, difference: 3, unit: "months", otherUnit: null };
  assert.equal(numbers.verdictSign({ ...row, reference: null }), null);
  assert.equal(numbers.verdictSign({ ...row, otherUnit: "years" }), null);
  assert.equal(numbers.verdictSign(row, false), null);
});
