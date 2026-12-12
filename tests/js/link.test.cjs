// Tests for static/link.js: the address that opens the page on one project, /?project=<id>. Run with `node --test`.

const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const link = require(path.join(__dirname, "..", "..", "inferra", "static", "link.js"));

const PROJECTS = [{ id: "20261212a", name: "Plates" }, { id: "demo", name: "Demo" }];

test("the asked id is read from the address, and an empty or missing one is none", () => {
  assert.equal(link.asked("?project=20261212a"), "20261212a");
  assert.equal(link.asked("?layout=2&project=a%20b"), "a b");
  assert.equal(link.asked("?project="), null);
  assert.equal(link.asked(""), null);
  assert.equal(link.asked("?other=1"), null);
});

test("a listed asked project wins over the remembered one", () => {
  assert.equal(link.choose(PROJECTS, "demo", "20261212a"), "demo");
});

test("an unknown or missing id gives the remembered project, or else the first", () => {
  assert.equal(link.choose(PROJECTS, "gone", "demo"), "demo");
  assert.equal(link.choose(PROJECTS, null, "demo"), "demo");
  assert.equal(link.choose(PROJECTS, "gone", "also gone"), "20261212a");
  assert.equal(link.choose(PROJECTS, null, null), "20261212a");
  assert.equal(link.choose([], "demo", "demo"), null);
});

test("only an id no listed project has gives a message", () => {
  assert.equal(link.missing(PROJECTS, "demo"), "");
  assert.equal(link.missing(PROJECTS, null), "");
  assert.equal(link.missing(PROJECTS, "gone"),
    'Inferra has no project with the id "gone". It may be in another data folder, or it was closed.');
  assert.equal(link.missing([], "gone"),
    'Inferra has no project with the id "gone". It may be in another data folder, or it was closed.');
});

test("a long id is cut to 80 characters in the message, without splitting a character pair", () => {
  const long = "x".repeat(200);
  const said = link.missing(PROJECTS, long);
  const shown = said.match(/"(.*)"/)[1];
  assert.equal(Array.from(shown).length, link.ID_SHOWN);
  assert.ok(shown.endsWith("…"));
  const pairs = "😀".repeat(100);
  const cut = link.missing(PROJECTS, pairs).match(/"(.*)"/)[1];
  assert.equal(Array.from(cut).length, link.ID_SHOWN);
  assert.ok(!/[\uD800-\uDBFF](?![\uDC00-\uDFFF])/.test(cut), "no half of a pair is left at the cut");
});

test("markup in an id stays text: the message is plain text the page shows as text", () => {
  assert.ok(link.missing(PROJECTS, "<img src=x>").includes('"<img src=x>"'));
});

test("the tidied address drops only project and keeps the rest", () => {
  assert.equal(link.tidied("http://127.0.0.1:8800/?project=abc"), "/");
  assert.equal(link.tidied("http://127.0.0.1:8800/?a=1&project=abc&b=2#x"), "/?a=1&b=2#x");
  assert.equal(link.tidied("http://127.0.0.1:8800/?project="), "/");
  assert.equal(link.tidied("http://127.0.0.1:8800/static/?q=1"), "/static/?q=1");
});
