// Video frames: the words under the slider, and the small line chart of counts over a range of frames.
// Kept free of the page so it can be tested on its own in Node.

const frames = (() => {
  /** A time in seconds as m:ss.cc, such as 1:04.20. */
  function clock(seconds) {
    const minutes = Math.floor(seconds / 60);
    const rest = seconds - minutes * 60;
    return `${minutes}:${rest.toFixed(2).padStart(5, "0")}`;
  }

  /** The words under the slider: "Frame 13 of 150 · 0:00.48" (frames count from 1 for people, from 0 inside). */
  function frameText(frame, total, fps) {
    return `Frame ${frame + 1} of ${total} · ${clock(fps > 0 ? frame / fps : 0)}`;
  }

  /** A frame number kept inside the video. */
  function clampFrame(frame, total) {
    return Math.min(Math.max(0, Math.round(Number(frame) || 0)), Math.max(0, total - 1));
  }

  /**
   * The points of a line chart of counts over frames, in a box of width x height pixels.
   * counts is [{frame, n}] in frame order; the first frame sits at the left edge and the last at
   * the right, and the largest count at the top. Returns [] for no counts.
   */
  function sparkPoints(counts, width, height) {
    if (!counts.length) return [];
    const first = counts[0].frame, last = counts[counts.length - 1].frame;
    const top = Math.max(1, ...counts.map((c) => c.n));
    const span = Math.max(1, last - first);
    return counts.map((c) => ({
      x: +(((c.frame - first) / span) * width).toFixed(1),
      y: +(height - (c.n / top) * height).toFixed(1),
    }));
  }

  /** The frame a click at x pixels on a chart of width pixels points at, among the counted frames. */
  function frameAt(counts, x, width) {
    if (!counts.length) return 0;
    const first = counts[0].frame, last = counts[counts.length - 1].frame;
    const wanted = first + (Math.min(Math.max(x, 0), width) / Math.max(1, width)) * (last - first);
    return counts.reduce((best, c) => (Math.abs(c.frame - wanted) < Math.abs(best.frame - wanted) ? c : best)).frame;
  }

  return { clock, frameText, clampFrame, sparkPoints, frameAt };
})();

if (typeof module !== "undefined") module.exports = frames; // for the tests, which run in Node
