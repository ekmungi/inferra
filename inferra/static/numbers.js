// Numbers for the whole picture on the page: how a value and a difference are written, a picture's numbers as the
// rows of a results card, and the texts and the agreement plot of the results window across a project's pictures.
// Kept free of the page so it can be tested on its own in Node.

const pictureNumbers = ((sharedOutputs) => {
  const DIGITS = 4; // significant digits a value that is not whole keeps; a whole number is written out
  const MEAN_DIGITS = 3; // the same for a mean over pictures, whose fourth digit a few pictures cannot support
  const NOISE = 1e-12; // share of two values below which their difference is rounding in the computer
  const TICKS = 5; // about how many marks an axis gets
  const PAD = 0.06; // share of the values' span left free around the points
  const own = (object, name) => (object && Object.prototype.hasOwnProperty.call(object, name) ? object[name] : undefined);

  /** A value as text: 3,431 and 41.5 and 0.00012; a value too large or too small to write out gets a power of ten. */
  function plain(value, digits = DIGITS) {
    const size = Math.abs(value);
    if (size >= 1e12 || (size > 0 && size < 1e-5)) return value.toExponential(2).replace("-", "−").replace("e−", "e-");
    const places = size === 0 || Number.isInteger(value) ? 0 : Math.min(12, Math.max(0, digits - 1 - Math.floor(Math.log10(size))));
    const text = value.toLocaleString("en-GB", { maximumFractionDigits: places });
    return text === "-0" ? "0" : text.replace("-", "−");
  }

  /** A text with its unit: "41.5 years", "12%". */
  const withUnit = (text, unit) => (!unit ? text : unit === "%" ? `${text}%` : `${text} ${unit}`);

  /** A value with its unit. */
  const valueText = (value, unit, digits) => withUnit(plain(value, digits), unit);

  /** A difference with its sign and its unit: "+3 years", "−1.5 years", "0 years". */
  function differenceText(off, unit, digits) {
    const text = plain(off, digits);
    return withUnit(off > 0 && text !== "0" ? `+${text}` : text, unit);
  }

  /** The value minus the reference; 0 for what only rounding in the computer left, as the server has it. */
  function difference(reference, value) {
    const off = value - reference;
    return Math.abs(off) <= NOISE * Math.max(Math.abs(reference), Math.abs(value)) ? 0 : off;
  }

  /** The unit an output was declared with, among the outputs of a model or a set. */
  const unitOf = (outputs, name) => ((outputs || []).find((o) => o.kind === "number" && o.name === name) || {}).unit || "";

  /**
   * Numbers as card rows {name, value, low, high, unit, reference, difference}, each with the reference number of
   * the same name when the set has one. outputs: what the model or the set declares, for the units; theirs: what the
   * reference's set declares. Values in different units have no difference, and otherUnit is the reference's.
   */
  function rows(numbers, reference, outputs, theirs = null) {
    return Object.entries(numbers || {}).map(([name, found]) => {
      const truth = own(reference, name) ? own(reference, name).value : null;
      const otherUnit = sharedOutputs.otherUnit(outputs, theirs, name);
      return { name, otherUnit, value: found.value, low: found.low === undefined ? null : found.low, high: found.high === undefined ? null : found.high,
        unit: unitOf(outputs, name), reference: truth, difference: truth === null || otherUnit ? null : difference(truth, found.value) };
    });
  }

  /** The range a model gave with its value; "" when it gave none. */
  function rangeText(row) {
    if (row.low !== null && row.high !== null) return `the model's range is ${plain(row.low)} to ${valueText(row.high, row.unit)}`;
    if (row.low !== null) return `the model says at least ${valueText(row.low, row.unit)}`;
    return row.high !== null ? `the model says at most ${valueText(row.high, row.unit)}` : "";
  }

  /** What a row says about its value against a set's number; whole is false for a run on a part of the picture. */
  function verdictText(row, setLabel, whole = true) {
    if (!whole) return "For the drawn region, so not compared with the picture's number";
    if (!setLabel) return "No human annotations to compare with";
    if (row.reference === null) return `${setLabel} has no number for this picture`;
    if (row.otherUnit) return `Not compared: ${setLabel} says ${valueText(row.reference, row.otherUnit)}, in another unit`;
    if (row.difference === 0) return `The same as ${setLabel} says`;
    return `${differenceText(row.difference, row.unit)} against ${setLabel}, which says ${valueText(row.reference, row.unit)}`;
  }

  /** The sign beside a number in a pane's head, {text, cls}: how far it lies from the reference; null when nothing was compared. */
  function verdictSign(row, whole = true) {
    if (!whole || row.reference === null || row.otherUnit) return null;
    if (row.difference === 0) return { text: "exact", cls: "right-mark" };
    return { text: `${valueText(Math.abs(row.difference), row.unit)} too ${row.difference > 0 ? "high" : "low"}`, cls: "off-mark" };
  }

  /** The results screen's headline. */
  const headline = (table) => (table.mean_error === null ? "Nothing to compare" : `Mean absolute error (MAE) ${valueText(table.mean_error, table.unit, MEAN_DIGITS)}`);

  /** Whether the model is too high or too low as a rule, and between which differences about 95% of the pictures lie. */
  function biasText(table) {
    if (table.bias === null) return "";
    const way = table.bias === 0 ? "neither too high nor too low on average" : `too ${table.bias > 0 ? "high" : "low"} on average`;
    const limits = table.limits ? ` 95% limits of agreement: ${differenceText(table.limits[0], "", MEAN_DIGITS)} to ${
      differenceText(table.limits[1], table.unit, MEAN_DIGITS)}.` : "";
    return `Mean error (bias) ${differenceText(table.bias, table.unit, MEAN_DIGITS)}: the model is ${way}.${limits}`;
  }

  /** One listed picture's value, reference and difference, the two values with enough digits to differ when they do. */
  function pictureLine(r, unit) {
    let digits = DIGITS;
    while (r.difference && digits < 15 && plain(r.answer, digits) === plain(r.reference, digits)) digits += 1;
    return `${differenceText(r.difference, unit)}: answered ${plain(r.answer, digits)}, reference ${plain(r.reference, digits)}`;
  }

  /** Round values from low to high for an axis, a step of 1, 2 or 5 times a power of ten apart. */
  function ticks(low, high, about = TICKS) {
    const raw = (high - low) / about, power = 10 ** Math.floor(Math.log10(raw));
    const step = [1, 2, 5, 10].map((n) => n * power).find((s) => s >= raw * 0.999);
    const first = Math.ceil(low / step - 1e-9), last = Math.floor(high / step + 1e-9);
    return Array.from({ length: Math.max(0, last - first + 1) }, (_, n) => (first + n) * step);
  }

  /**
   * The agreement plot on a square of side pixels: the reference to the right and the model's value upward, on one
   * scale, so that a point on the diagonal is a right answer. Returns {points: [{x, y, row}], ticks: [{text, at}],
   * across: the same for the upward axis}, or null when nothing was compared.
   */
  function plot(table, side) {
    const compared = table.rows.filter((r) => r.difference !== null);
    if (!compared.length) return null;
    const values = compared.flatMap((r) => [r.reference, r.answer]);
    const least = Math.min(...values), most = Math.max(...values);
    const span = most - least || Math.abs(most) || 1;
    if (!Number.isFinite(span)) return null;
    const low = least - span * PAD, high = most + span * PAD;
    const at = (value) => ((value - low) / (high - low)) * side;
    return { points: compared.map((row) => ({ x: at(row.reference), y: side - at(row.answer), row })),
      ticks: ticks(low, high).map((value) => ({ text: plain(Math.abs(value) < span * 1e-9 ? 0 : value), x: at(value), y: side - at(value) })) };
  }

  return { plain, valueText, differenceText, rows, rangeText, verdictText, verdictSign, headline, biasText, pictureLine, ticks, plot };
})(typeof module === "undefined" ? sharedOutputs : require("./outputs.js"));

if (typeof module !== "undefined") module.exports = pictureNumbers; // for the tests, which run in Node
