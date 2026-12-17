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

/** Each section's heading in the side panel folds the section away or opens it again; the browser remembers which. */
function wireFolds() {
  let folded = readFolded(localStorage.getItem(FOLD_STORE));
  document.querySelectorAll("[data-fold]").forEach((button) => {
    const name = button.dataset.fold, section = button.closest("section");
    const show = (open) => {
      button.setAttribute("aria-expanded", String(open));
      section.classList.toggle("folded", !open);
    };
    show(!folded.includes(name));
    button.addEventListener("click", () => {
      const open = button.getAttribute("aria-expanded") !== "true";
      show(open);
      folded = withFold(folded, name, !open);
      localStorage.setItem(FOLD_STORE, JSON.stringify(folded));
    });
  });
}

if (typeof module !== "undefined") module.exports = { readFolded, withFold, FOLDED_AT_FIRST }; // for the tests, which run in Node
