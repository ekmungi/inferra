// Tests for the page's own style sheets in static/: rules whose absence shows as a wrong pointer or a wide scroll
// bar, and no colour of the interface beside the shared look. The page tests run in Node without a browser, so these read the
// stylesheet as text. Run with `node --test`.

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const FILES = ["style.css", "panes.css", "results.css", "overview.css", "windows.css"];
const CSS = FILES.map((name) => fs.readFileSync(path.join(__dirname, "..", "..", "inferra", "static", name), "utf8")).join("\n")
  .replace(/\/\*[\s\S]*?\*\//g, ""); // comments could hold braces or rule-like text

// The marks over a small picture on the results screen: the same white and near-black as in the panes
const ALLOWED = new Set(["#fff", "#0c0d0f", "#dfe6f5"]);

/**
 * Every rule of the stylesheet, including rules inside an @media block, as { selectors, body }: the
 * selector list split at its commas, and the text between the braces.
 */
function allRules() {
  return CSS.split("}")
    .map((chunk) => {
      const open = chunk.lastIndexOf("{");
      if (open < 0) return null; // the closing brace of an @media block
      const head = chunk.slice(0, open).split("{").pop(); // drops an enclosing "@media (...) {"
      return { selectors: head.split(",").map((s) => s.trim()), body: chunk.slice(open + 1) };
    })
    .filter((rule) => rule !== null);
}

/** A rule body's declarations as [property, value] pairs, the value's spaces and case made uniform. */
function declarations(body) {
  return body.split(";")
    .map((d) => d.split(":"))
    .filter((parts) => parts.length >= 2)
    .map(([name, ...value]) => [name.trim(), value.join(":").trim().replace(/\s+/g, " ").toLowerCase()]);
}

/** Whether a selector styles an element of class `cls` itself, rather than something inside it. */
function styles(selector, cls) {
  const last = selector.split(/[\s>+~]+/).filter(Boolean).pop() || "";
  return new RegExp(`\\${cls}(?![\\w-])`).test(last);
}

test("the results card and the pane's tools set the normal pointer, and no rule gives them another", () => {
  // Both sit inside the picture area, which sets the region's move, resize and drawing pointers;
  // without a pointer of their own they would show those shapes, though a drag on them does nothing.
  for (const cls of [".card", ".pane-tools"]) {
    const cursors = allRules()
      .filter((rule) => rule.selectors.some((s) => styles(s, cls)))
      .flatMap((rule) => declarations(rule.body).filter(([name]) => name === "cursor").map(([, value]) => value));
    assert.ok(cursors.includes("default"), `${cls} sets no normal pointer`);
    assert.deepEqual(cursors.filter((value) => value !== "default"), [], `a rule gives ${cls} another pointer`);
  }
});

test("every scroll bar is thin and quiet on a transparent track, set by one rule that sets nothing else", () => {
  // Without it the browser draws its wide default, light even on a dark page. The rule names every
  // element, so another property in it would reach the whole page, and a second rule could undo it.
  const setters = allRules().filter((rule) => declarations(rule.body).some(([name]) => name.startsWith("scrollbar-")));
  assert.equal(setters.length, 1, "expected one rule, and only one, that sets the scroll bars");
  assert.deepEqual(setters[0].selectors, ["*"]);
  assert.deepEqual(Object.fromEntries(declarations(setters[0].body)),
    { "scrollbar-width": "thin", "scrollbar-color": "color-mix(in oklab, var(--quiet) 55%, transparent) transparent" });
});

test("the badge for an unknown set is grey, and the badge's tooltip has its own rule", () => {
  const rules = allRules();
  const unknown = rules.filter((r) => r.selectors.some((s) => styles(s, ".seen-unknown")));
  assert.ok(unknown.length, "no .seen-unknown rule");
  assert.ok(unknown.some((r) => declarations(r.body).some(([name, value]) => name === "color" && value === "var(--dark-quiet)")));
  assert.ok(rules.some((r) => r.selectors.some((s) => styles(s, ".badge-tip"))), "no .badge-tip rule");
});

test("the frame, the results and the windows take every colour from the shared look", () => {
  // The panes keep fixed darks, because a light ground changes how a picture looks. Elsewhere only black shadows may
  // be written out; any other colour would stand still when the theme changes.
  for (const name of ["style.css", "results.css", "overview.css", "windows.css"]) {
    const text = fs.readFileSync(path.join(__dirname, "..", "..", "inferra", "static", name), "utf8");
    const fixed = (text.match(/#[0-9a-f]{3,8}\b(?=[^{}]*;)/gi) || []);
    assert.deepEqual(fixed.filter((c) => !ALLOWED.has(c)), [], `${name} writes its own colours`);
  }
});
