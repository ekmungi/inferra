// Tests for the video frame helpers in static/frames.js: the words under the slider, keeping a frame
// inside the video, and the line chart of counts over a range of frames. Run with `node --test`.

const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const frames = require(path.join(__dirname, "..", "..", "inferra", "static", "frames.js"));

test("the clock shows minutes, seconds and hundredths", () => {
  assert.equal(frames.clock(0), "0:00.00");
  assert.equal(frames.clock(64.2), "1:04.20");
});

test("frames count from 1 for people and from 0 inside", () => {
  assert.equal(frames.frameText(0, 150, 25), "Frame 1 of 150 · 0:00.00");
  assert.equal(frames.frameText(49, 150, 25), "Frame 50 of 150 · 0:01.96");
  assert.equal(frames.frameText(3, 10, 0), "Frame 4 of 10 · 0:00.00"); // a video that gives no rate
});

test("a frame number stays inside the video", () => {
  assert.equal(frames.clampFrame(-5, 150), 0);
  assert.equal(frames.clampFrame(500, 150), 149);
  assert.equal(frames.clampFrame("12.6", 150), 13);
  assert.equal(frames.clampFrame("not a number", 150), 0);
});

test("the chart puts the first frame left, the last right and the largest count at the top", () => {
  const counts = [{ frame: 10, n: 0 }, { frame: 20, n: 5 }, { frame: 30, n: 10 }];
  assert.deepEqual(frames.sparkPoints(counts, 100, 20), [{ x: 0, y: 20 }, { x: 50, y: 10 }, { x: 100, y: 0 }]);
  assert.deepEqual(frames.sparkPoints([], 100, 20), []);
  assert.deepEqual(frames.sparkPoints([{ frame: 4, n: 0 }], 100, 20), [{ x: 0, y: 20 }]); // one frame, no counts
});

test("a click on the chart picks the nearest frame that was run", () => {
  const counts = [{ frame: 0, n: 1 }, { frame: 10, n: 1 }, { frame: 20, n: 1 }];
  assert.equal(frames.frameAt(counts, 0, 200), 0);
  assert.equal(frames.frameAt(counts, 90, 200), 10);
  assert.equal(frames.frameAt(counts, 160, 200), 20);
  assert.equal(frames.frameAt(counts, 999, 200), 20);
  assert.equal(frames.frameAt([], 50, 200), 0);
});
