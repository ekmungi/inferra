// Tests that every script of the page can be read, and that each small drawing the page names exists.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const STATIC = path.join(__dirname, "..", "..", "inferra", "static");
const read = (name) => fs.readFileSync(path.join(STATIC, name), "utf8");
const SCRIPTS = fs.readdirSync(STATIC).filter((name) => name.endsWith(".js"));

test("every script of the page can be read", () => {
  for (const name of SCRIPTS) assert.doesNotThrow(() => new vm.Script(read(name), { filename: name }));
});

test("every script of the page is named in it once", () => {
  const page = read("index.html");
  for (const name of SCRIPTS) assert.equal(page.split(`/static/${name}"`).length, 2, `${name} in index.html`);
});

test("every drawing the page asks for exists", () => {
  const icons = vm.runInNewContext(`${read("icons.js")}; icons`, { document: { addEventListener() {}, querySelectorAll: () => [] } });
  const asked = [...read("index.html").matchAll(/data-icon="([a-z]+)"/g)].map((found) => found[1]);
  for (const name of new Set([...asked, "cards", "list"])) assert.ok(icons.markup(name).startsWith("<svg"), name);
});
