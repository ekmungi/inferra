// Which sections of the side panel are folded away, kept in this browser as a list of section names.

const FOLD_STORE = "inferra.folded";
const FOLDED_AT_FIRST = ["colours"]; // the class colours stay folded until someone opens them

/** The folded sections from what the browser kept; the first-time list when nothing usable is kept. */
function readFolded(kept) {
  if (kept == null) return [...FOLDED_AT_FIRST];
  try {
    const names = JSON.parse(kept);
    return Array.isArray(names) ? names.filter((n) => typeof n === "string") : [...FOLDED_AT_FIRST];
  } catch {
    return [...FOLDED_AT_FIRST];
  }
}

/** The list with one section folded or opened, each name in it once. */
function withFold(names, name, folded) {
  const rest = names.filter((n) => n !== name);
  return folded ? [...rest, name] : rest;
}

if (typeof module !== "undefined") module.exports = { readFolded, withFold, FOLDED_AT_FIRST }; // for the tests, which run in Node
