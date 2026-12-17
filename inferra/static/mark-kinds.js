// The four kinds of marks on a picture: a found object, a missed one, a false find, and the ring around a human
// annotation. The legend in the side panel switches each kind on and off; layer.js draws them.

const markKinds = (() => {
  const STORE = "inferra.marks"; // {found, missed, wrong, ring}: the kinds shown, kept in this browser
  const ALL = Object.freeze({ found: true, missed: true, wrong: true, ring: true });

  /** The kind of a model's find, or of a human annotation when human is true. Only a comparison that failed makes a
   * mistake: an object that nothing was compared with has no "paired". */
  function kindOf(item, human) {
    if (human) return item.paired === false ? "missed" : "ring";
    return item.paired === false ? "wrong" : "found";
  }

  /** The kinds shown, from what the browser kept; anything that is no clear choice shows its kind. */
  function read(text) {
    let kept = null;
    try { kept = JSON.parse(text); } catch { kept = null; } // a damaged store counts as no choice
    const given = kept && typeof kept === "object" ? kept : {};
    return Object.fromEntries(Object.keys(ALL).map((kind) => [kind, given[kind] !== false]));
  }

  const write = (shown) => JSON.stringify(shown);
  const toggled = (shown, kind) => ({ ...shown, [kind]: !shown[kind] });

  return { STORE, kindOf, read, write, toggled };
})();

if (typeof module !== "undefined") module.exports = markKinds; // for the tests, which run in Node
