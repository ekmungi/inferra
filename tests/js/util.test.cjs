// Tests for static/util.js: how a model's name reads in the page's model menus. Run with `node --test`.

const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const { modelLabel } = require(path.join(__dirname, "..", "..", "inferra", "static", "util.js"));

test("a model that can run and was checked reads as its name", () => {
  assert.equal(modelLabel({ name: "UNet", available: true }), "UNet");
  assert.equal(modelLabel({ name: "UNet" }), "UNet");
});

test("a model that cannot run says so", () => {
  assert.equal(modelLabel({ name: "UNet", available: false }), "UNet (cannot run)");
});

test("a model the exporter did not check says so", () => {
  assert.equal(modelLabel({ name: "UNet", available: true, unchecked: true }), "UNet (not checked by the exporter)");
});

test("both marks come in that order", () => {
  assert.equal(modelLabel({ name: "UNet", available: false, unchecked: true }),
    "UNet (cannot run) (not checked by the exporter)");
});
