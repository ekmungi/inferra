// Tests for static/folds.js: which side-panel sections stay folded between visits. Run with `node --test`.

const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const { readFolded, withFold, FOLDED_AT_FIRST } = require(path.join(__dirname, "..", "..", "inferra", "static", "folds.js"));

test("a first visit folds only the class colours", () => {
  assert.deepEqual(readFolded(null), FOLDED_AT_FIRST);
  assert.deepEqual(FOLDED_AT_FIRST, ["colours"]);
});

test("what the browser kept is used, and nothing kept means nothing folded", () => {
  assert.deepEqual(readFolded('["files","models"]'), ["files", "models"]);
  assert.deepEqual(readFolded("[]"), []);
});

test("a broken or strange kept value falls back to the first-time list", () => {
  assert.deepEqual(readFolded("not json"), FOLDED_AT_FIRST);
  assert.deepEqual(readFolded('{"files": true}'), FOLDED_AT_FIRST);
  assert.deepEqual(readFolded('["files", 3, null]'), ["files"]);
});

test("folding adds a section once and opening removes it", () => {
  assert.deepEqual(withFold(["colours"], "files", true), ["colours", "files"]);
  assert.deepEqual(withFold(["colours", "files"], "files", true), ["colours", "files"]);
  assert.deepEqual(withFold(["colours", "files"], "colours", false), ["files"]);
  assert.deepEqual(withFold([], "models", false), []);
});
