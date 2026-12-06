// The display options, kept in this browser between visits: whether the models' panes show the human
// annotations, whether only mistakes are shown, and whether the correct matches are dimmed. Kept free of
// the page so it can be tested on its own in Node.

const display = (() => {
  const STORE = "inferra.display";
  const DEFAULTS = { marks: true, onlyMistakes: false, dim: false }; // a first visit shows everything at full strength

  /** The options from what the browser kept: each kept true or false is used, anything else takes its default. */
  function read(text) {
    let kept = null;
    try {
      kept = JSON.parse(text);
    } catch {
      kept = null; // a damaged entry falls back to the defaults
    }
    if (!kept || typeof kept !== "object" || Array.isArray(kept)) return { ...DEFAULTS };
    return Object.fromEntries(Object.entries(DEFAULTS).map(([key, value]) => [key, typeof kept[key] === "boolean" ? kept[key] : value]));
  }

  /** The text to keep for the options; anything besides the three options is left out. */
  const write = (options) => JSON.stringify({ marks: !!options.marks, onlyMistakes: !!options.onlyMistakes, dim: !!options.dim });

  return { STORE, read, write };
})();

if (typeof module !== "undefined") module.exports = display; // for the tests, which run in Node
