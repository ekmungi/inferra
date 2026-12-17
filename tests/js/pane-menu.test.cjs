// Tests for static/pane-menu.js: the groups in a pane's list, the choices new panes take, how many panes there can be, and
// the rows they stand in, remembered by their number. Run with `node --test`.

const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const fromStatic = (name) => require(path.join(__dirname, "..", "..", "inferra", "static", name));

// the page's scripts share their names, so the module finds them as globals here too
global.humanSets = fromStatic("sets.js");
global.pictureLabels = fromStatic("labels.js");
global.modelLabel = (model) => model.name;
const paneMenu = fromStatic("pane-menu.js");

const MODELS = [{ id: "unet", name: "Counter", available: true, description: "Counts colonies" },
  { id: "broken", name: "Old counter", available: false, error: "onnxruntime is not installed" }];
const SETS = [{ id: "s1", label: "Ground truth" }];
const STORED = [{ id: "a1", model: "exp-001", label: "exp-001" }];

test("the list names the annotations, the stored answers and the models, in that order", () => {
  const groups = paneMenu.groups(MODELS, SETS, STORED);
  assert.deepEqual(groups.map((g) => g.label), ["Human annotations", "Stored answers", "Models"]);
  assert.deepEqual(groups.flatMap((g) => g.options.map((o) => o.value)), ["marks:s1", "answers:a1", "unet", "broken"]);
});

test("a model that cannot run stands in the list, cannot be chosen, and says why", () => {
  const [working, broken] = paneMenu.groups(MODELS, [], [])[0].options;
  assert.equal(working.disabled, false);
  assert.equal(broken.disabled, true);
  assert.equal(broken.title, "onnxruntime is not installed");
});

test("a kind with nothing in it has no group", () => {
  assert.deepEqual(paneMenu.groups([], SETS, []).map((g) => g.label), ["Human annotations"]);
  assert.deepEqual(paneMenu.groups([], [], []), []);
});

test("new panes take the first things that no pane shows", () => {
  assert.deepEqual(paneMenu.next(["a", "b", "c", "d"], ["b"], 2), ["a", "c"]);
  assert.deepEqual(paneMenu.next(["a"], ["a"], 2), []);
  assert.deepEqual(paneMenu.next(["a", "b"], ["a", "b"], -1), []);
});

test("there is a pane for each thing to show, at least one and at most the limit", () => {
  assert.equal(paneMenu.most([], [], 4), 1);
  assert.equal(paneMenu.most(["a", "b"], ["b", "c"], 4), 3);
  assert.equal(paneMenu.most(["a", "b", "c", "d", "e"], [], 4), 4);
});

test("four panes stand in two rows and fewer side by side until somebody chooses", () => {
  assert.deepEqual([1, 2, 3, 4].map((count) => paneMenu.rowsFor(null, count)), [1, 1, 1, 2]);
});

test("the rows are remembered for each number of panes", () => {
  const kept = paneMenu.withRows(paneMenu.withRows(null, 3, 2), 4, 1);
  assert.deepEqual([1, 2, 3, 4].map((count) => paneMenu.rowsFor(kept, count)), [1, 1, 2, 1]);
});

test("a kept text that is broken or odd counts as nothing kept", () => {
  for (const kept of ["{", "7", "[2,2,2,2,1]", '{"4": 9}', "null"]) assert.equal(paneMenu.rowsFor(kept, 4), 2, kept);
  assert.equal(paneMenu.withRows("{", 2, 2), '{"2":2}');
});
