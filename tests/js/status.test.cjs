// Tests for the status bar in static/status.js: the line saying what the project holds, the warning about
// missing items and other problems, each item of its list, and filling the bar. Run with `node --test`.

const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const statusBar = require(path.join(__dirname, "..", "..", "inferra", "static", "status.js"));

const missing = { section: "external", kind: "images", path: "D:/plates" };
const missingModel = { section: "models", kind: "model", path: "C:/m/x" };
const other = { section: "project", kind: "problem", path: "C:/p", message: "The project file cannot be read." };

/** A stand-in for the few parts of the page's document the bar uses. */
function fakeDocument() {
  const made = (tag) => ({ tag, className: "", textContent: "", hidden: false, open: false, title: "", children: [],
    append(...items) { this.children.push(...items); }, replaceChildren(...items) { this.children = items; } });
  const parts = Object.fromEntries(["status-text", "status-warning", "status-count", "status-detail", "status-list"]
    .map((id) => [id, made("div")]));
  return { parts, getElementById: (id) => parts[id] || null, createElement: made };
}

test("the bar says what the project holds", () => {
  assert.equal(statusBar.summary({ name: "Viral plaques", kinds: { picture: 21 }, sets: [{}], models: ["a", "b"] }),
    "Viral plaques: 21 pictures, 1 annotation set, 2 models");
  assert.equal(statusBar.summary({ name: "Demo", kinds: { picture: 1, video: 1 }, sets: [{}], models: ["b"] }),
    "Demo: 1 picture, 1 video, 1 annotation set, 1 model");
  assert.equal(statusBar.summary({ name: "Slides", kinds: { video: 2, slide: 1, picture: 1200 }, sets: [], models: [] }),
    "Slides: 1,200 pictures, 1 slide, 2 videos, no annotation sets, no models");
  assert.equal(statusBar.summary({ name: "Empty", kinds: {}, sets: [], models: [] }),
    "Empty: no files, no annotation sets, no models");
  const stored = { name: "Dots", kinds: { picture: 60 }, sets: [{}], answers: [{}, {}] };
  assert.equal(statusBar.summary({ ...stored, models: [] }), "Dots: 60 pictures, 1 annotation set, stored answers of 2 models");
  assert.equal(statusBar.summary({ ...stored, models: ["a"] }),
    "Dots: 60 pictures, 1 annotation set, 1 model, stored answers of 2 models");
  // a model the project names but Inferra cannot find is not counted, as missing pictures are not
  assert.equal(statusBar.summary({ name: "Plates", kinds: { picture: 1 }, sets: [], models: ["a", "x"],
    problems: [missing, missingModel] }), "Plates: 1 picture, no annotation sets, 1 model");
});

test("the warning counts missing items and other problems", () => {
  assert.equal(statusBar.warning([]), "");
  assert.equal(statusBar.warning([missing]), "1 item is missing.");
  assert.equal(statusBar.warning([missing, missingModel]), "2 items are missing.");
  assert.equal(statusBar.warning([missing, missing, other]), "2 items are missing, and there is 1 other problem.");
  assert.equal(statusBar.warning([other]), "There is 1 problem.");
  assert.equal(statusBar.warning([other, other]), "There are 2 problems.");
});

test("each item names its section and the full path", () => {
  assert.equal(statusBar.itemText({ section: "external", kind: "images", path: "D:/plates" }), "External images: D:/plates");
  assert.equal(statusBar.itemText({ section: "internal", kind: "annotations", path: "C:/p/annotations/human" }),
    "Internal annotations: C:/p/annotations/human");
  assert.equal(statusBar.itemText({ section: "internal", kind: "other", path: "C:/p/notes.txt" }),
    "Other internal files: C:/p/notes.txt");
  assert.equal(statusBar.itemText({ section: "models", kind: "model", path: "C:/m/x" }), "Model: C:/m/x");
  assert.equal(statusBar.itemText({ section: "project", kind: "problem", path: "" }), "Project");
});

test("the message beside the warning names the first missing item, or the first problem", () => {
  assert.equal(statusBar.detail([]), "");
  assert.equal(statusBar.detail([missing]), "Inferra could not find the external images at D:/plates.");
  assert.equal(statusBar.detail([other, missingModel]),
    "Inferra could not find the model at C:/m/x. Open the list to see both.");
  assert.equal(statusBar.detail([missing, missingModel, other]),
    "Inferra could not find the external images at D:/plates. Open the list to see all 3.");
  assert.equal(statusBar.detail([other]), "The project file cannot be read.");
});

test("the bar is filled for the project in view, and the warning shows only when there are problems", () => {
  const doc = fakeDocument();
  statusBar.showStatus({ id: "20261206a", name: "Demo", kinds: { picture: 1 }, sets: [], models: [], problems: [missing, other] }, doc);
  assert.equal(doc.parts["status-text"].textContent, "Demo: 1 picture, no annotation sets, no models");
  assert.equal(doc.parts["status-warning"].hidden, false);
  assert.equal(doc.parts["status-count"].textContent, "1 item is missing, and there is 1 other problem.");
  const [first, second] = doc.parts["status-list"].children;
  assert.equal(first.children[0].textContent, "External images: D:/plates");
  assert.equal(first.children.length, 1);
  assert.equal(second.children[1].textContent, "The project file cannot be read.");
  doc.parts["status-warning"].open = true;
  statusBar.showStatus({ id: "20261206a", name: "Demo", kinds: {}, sets: [], models: [], problems: [] }, doc);
  assert.equal(doc.parts["status-warning"].hidden, true);
  assert.equal(doc.parts["status-warning"].open, false);
  assert.deepEqual(doc.parts["status-list"].children, []);
  statusBar.showStatus(null, doc);
  assert.equal(doc.parts["status-text"].textContent, "No project is open.");
});

test("a data-folder folder waiting for the next start shows its one problem, as a project shown with an error does", () => {
  const doc = fakeDocument();
  const message = "Inferra will prepare this folder the next time it starts.";
  const waiting = { id: "folder-0123456789ab", name: "Copied in", files: 0, kinds: {}, sets: [], models: [],
    error: message, inside_data: true, problems: [{ section: "project", kind: "problem", path: "C:/data/copied-in", message }] };
  statusBar.showStatus(waiting, doc);
  assert.equal(doc.parts["status-text"].textContent, "Copied in: no files, no annotation sets, no models");
  assert.equal(doc.parts["status-count"].textContent, "There is 1 problem.");
  assert.equal(doc.parts["status-detail"].textContent, message);
  assert.equal(doc.parts["status-warning"].hidden, false);
});
