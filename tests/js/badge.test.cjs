// Tests for static/badge.js: which badge a pane's bar shows for its model and the open file's case file.
// Run with `node --test`.

const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const badge = require(path.join(__dirname, "..", "..", "inferra", "static", "badge.js"));

const TIPS = {
  training: "This model learned from this file, so its results here are not a fair test.",
  seen: "This model learned from this file or was chosen on it, so its results here are not a fair test.",
  validation: "This file was used to choose when this model stopped training or which round was kept, so its results "
    + "here may be somewhat better than on new files.",
  test: "This model's run held this file out and used it only to measure the model.",
  heldOut: "This model did not learn from this file and was not chosen on it.",
  unknown: "The case file does not say how this model's run used this file, so whether its results here are a fair "
    + "test is unknown.",
};

/** The badge for model "unet" on a case, without its icon. */
function shown(caseData, modelId = "unet", showingSet = false) {
  const found = badge.choose(caseData, modelId, showingSet);
  return found && { text: found.text, tip: found.tip, cls: found.cls };
}

test("used_as training: red, Training set", () => {
  assert.deepEqual(shown({ seen: { unet: "seen" }, used_as: { unet: "training" } }),
    { text: "Training set", tip: TIPS.training, cls: "seen-yes" });
});

test("used_as training or validation, or seen \"seen\": red, Training or validation set", () => {
  const row = { text: "Training or validation set", tip: TIPS.seen, cls: "seen-yes" };
  assert.deepEqual(shown({ seen: { unet: "seen" }, used_as: { unet: "training or validation" } }), row);
  assert.deepEqual(shown({ seen: { unet: "seen" } }), row);
});

test("used_as validation: amber, Validation set", () => {
  assert.deepEqual(shown({ seen: { unet: "seen" }, used_as: { unet: "validation" } }),
    { text: "Validation set", tip: TIPS.validation, cls: "seen-maybe" });
});

test("used_as test with seen \"not seen\": green, Test set", () => {
  assert.deepEqual(shown({ seen: { unet: "not seen" }, used_as: { unet: "test" } }),
    { text: "Test set", tip: TIPS.test, cls: "seen-no" });
});

test("seen \"not seen\": green, Held out from this model", () => {
  assert.deepEqual(shown({ seen: { unet: "not seen" } }),
    { text: "Held out from this model", tip: TIPS.heldOut, cls: "seen-no" });
});

test("seen \"may have been seen\": grey, Set unknown", () => {
  assert.deepEqual(shown({ seen: { unet: "may have been seen" } }),
    { text: "Set unknown", tip: TIPS.unknown, cls: "seen-unknown" });
});

test("the case file's note follows the tooltip text after a blank line", () => {
  assert.equal(shown({ note: "From the plates study.", seen: { unet: "not seen" } }).tip,
    `${TIPS.heldOut}\n\nFrom the plates study.`);
});

test("used_as test is never green when seen disagrees or is missing", () => {
  assert.equal(shown({ seen: { unet: "seen" }, used_as: { unet: "test" } }).text, "Training or validation set");
  assert.equal(shown({ seen: { unet: "may have been seen" }, used_as: { unet: "test" } }).text, "Set unknown");
  const noSeen = shown({ used_as: { unet: "test" } });
  assert.ok(noSeen === null || noSeen.cls !== "seen-no");
  assert.equal(shown({ seen: { yolo: "not seen" }, used_as: { unet: "test" } }).text, "Set unknown");
});

test("a case naming only another model gives Set unknown", () => {
  assert.equal(shown({ seen: { yolo: "not seen" } }).text, "Set unknown");
  assert.equal(shown({ used_as: { yolo: "training" } }).text, "Set unknown");
});

test("a case that names no model, or no case, gives no badge", () => {
  for (const caseData of [{ note: "only a note" }, {}, null, undefined, { seen: {}, used_as: {} }]) {
    assert.equal(badge.choose(caseData, "unet", false), null);
  }
});

test("a human annotation set, or no model, gives no badge", () => {
  assert.equal(badge.choose({ seen: { unet: "seen" } }, "unet", true), null);
  assert.equal(badge.choose({ seen: { unet: "seen" } }, "", false), null);
});

test("an unknown used_as wording falls back to seen", () => {
  assert.equal(shown({ seen: { unet: "not seen" }, used_as: { unet: "tuning" } }).text, "Held out from this model");
  assert.equal(shown({ seen: { unet: "seen" }, used_as: { unet: 7 } }).text, "Training or validation set");
});

test("an unknown seen wording is not a wording Inferra keeps", () => {
  assert.equal(badge.choose({ seen: { unet: "perhaps" } }, "unet", false), null);
});

test("the model id is matched as given", () => {
  assert.equal(shown({ seen: { unet: "not seen" } }, "UNet").text, "Set unknown");
});

test("the four classes have four different icons, each an SVG drawing", () => {
  const icons = ["seen-yes", "seen-maybe", "seen-no", "seen-unknown"].map((cls) => badge.ICONS[cls]);
  assert.equal(new Set(icons).size, 4);
  for (const icon of icons) assert.match(icon, /^<(circle|path)/);
  assert.equal(badge.choose({ seen: { unet: "seen" } }, "unet", false).icon, badge.ICONS["seen-yes"]);
});
