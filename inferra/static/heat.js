// Heat maps on the page: a strength from 0 to 255 for each pixel, sent as a small grey picture. One colour is drawn
// more solid where the strength is higher, so the picture stays visible where little is, and nothing is drawn below a
// cut-off. This script holds the colour, the two sliders' values and the words; areas.js loads the picture.

const pictureHeat = (() => {
  const STORE = "inferra.heat"; // {strength, cut} as the sliders were left in this browser
  const STANDARD = { strength: 0.8, cut: 0.1 }; // a first visit leaves out the weakest tenth, which is mostly background
  const COLOR = [255, 90, 31]; // a warm colour that stands out on grey, blue and pink pictures alike
  const STRONGEST = 255;
  const NOTE = "A heat map shows where, not whether an answer is right, so nothing scores it.";

  const share = (value, standard) => (typeof value === "number" && value >= 0 && value <= 1 ? value : standard);

  /** The sliders' values kept in the browser, each from 0 to 1; the standard one where text holds none. */
  function read(text) {
    let kept = null;
    try { kept = JSON.parse(text); } catch { kept = null; } // not written by this page: start afresh
    const held = kept && typeof kept === "object" ? kept : {};
    return { strength: share(held.strength, STANDARD.strength), cut: share(held.cut, STANDARD.cut) };
  }

  /** What to keep in the browser for the sliders' values. */
  const write = ({ strength, cut }) => JSON.stringify({ strength, cut });

  /** The red, green, blue and alpha values of a map: the one colour, as solid as the pixel is strong, and clear where
   * the strength is 0 or below cut, a share of the strongest. */
  function paint(values, cut) {
    const out = new Uint8ClampedArray(values.length * 4), least = Math.max(1, cut * STRONGEST);
    for (let i = 0; i < values.length; i++) {
      if (values[i] < least) continue;
      out.set(COLOR, 4 * i);
      out[4 * i + 3] = values[i];
    }
    return out;
  }

  /** The value a share of the strongest stands for, with its unit, on the output's own scale; a percentage when the
   * output declares none. */
  function valueText(output, at) {
    if (!output || typeof output.low !== "number" || typeof output.high !== "number") return `${Math.round(100 * at)}%`;
    return pictureNumbers.valueText(output.low + at * (output.high - output.low), output.unit);
  }

  /** Which of the maps called names is drawn: the one chosen before when it is there, "" for none by choice, else the first. */
  function chosen(names, wanted) {
    if (wanted === "" || !names.length) return "";
    return names.includes(wanted) ? wanted : names[0];
  }

  /** The legend's colours as a CSS background, from the weakest on the left to the strongest, clear below the cut-off. */
  function gradient(cut) {
    const color = (alpha) => `rgba(${COLOR.join(", ")}, ${alpha})`, at = `${Math.round(100 * cut)}%`;
    return `linear-gradient(90deg, transparent ${at}, ${color(cut)} ${at}, ${color(1)} 100%)`;
  }

  return { STORE, STANDARD, NOTE, read, write, paint, valueText, chosen, gradient };
})();

if (typeof module !== "undefined") module.exports = pictureHeat; // for the tests, which run in Node
