// Tests for static/classes.js: a class has its own colour when the project has several, whatever the picture on screen holds,
// and a colour that a person chose always counts. Run with `node --test`.

const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const classes = require(path.join(__dirname, "..", "..", "inferra", "static", "classes.js"));

/** A browser's storage with these colours in it. */
const keep = (colors) => {
  const held = { "inferra.colors": JSON.stringify(colors) };
  global.localStorage = { getItem: (key) => held[key] ?? null, setItem: (key, text) => { held[key] = text; } };
};

test("the one class of a project is white", () => {
  keep({});
  classes.setProjectClasses(["dot"]);
  assert.deepEqual(classes.classColors("found", ["dot"]), { dot: "#ffffff" });
});

test("a colour that a person chose counts for a class that stands alone too", () => {
  keep({ marked: { dot: "#ff0000" } });
  classes.setProjectClasses(["dot"]);
  assert.deepEqual(classes.classColors("marked", ["dot"]), { dot: "#ff0000" });
  assert.deepEqual(classes.classColors("found", ["dot"]), { dot: "#ffffff" });
});

test("a class looks the same on a picture that holds it alone and on one with others", () => {
  keep({});
  classes.setProjectClasses(["ant", "bee"]);
  const alone = classes.classColors("marked", ["ant"]), beside = classes.classColors("marked", ["ant", "bee"]);
  assert.notEqual(alone.ant, "#ffffff");
  assert.equal(alone.ant, beside.ant);
});

test("a model's own colour is used, and a damaged store counts as no choice", () => {
  classes.setProjectClasses(["ant", "bee"]);
  global.localStorage = { getItem: () => "{", setItem: () => {} };
  assert.equal(classes.classColors("found", ["ant"], { ant: "#123456" }).ant, "#123456");
});
