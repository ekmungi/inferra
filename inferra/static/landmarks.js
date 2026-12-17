// Landmarks on the page: the places of named points, how far a model's lie from the reference's, and the words for it.
// A point is {name, at: its number in the list, from 1, reference, found: [x, y] or null, state, distance}.

const pictureLandmarks = (() => {
  const own = (held, name) => (held && Object.prototype.hasOwnProperty.call(held, name) ? held[name] : null);
  const MICROMETRES = 1000; // in one millimetre

  /** A distance in pixels, with its length when the picture's micrometres to a pixel are known. */
  function distanceText(pixels, mpp) {
    const text = `${pixels.toFixed(1)} px`;
    if (!mpp) return text;
    const length = pixels * mpp;
    return `${text} (${length < MICROMETRES / 10 ? `${length.toFixed(1)} µm` : `${(length / MICROMETRES).toFixed(2)} mm`})`;
  }

  const inside = (place, region) => !region
    || (place[0] >= region.x && place[1] >= region.y && place[0] < region.x + region.w && place[1] < region.y + region.h);

  /**
   * The points of one output in its declared order. found holds the model's places, or null for a human set alone;
   * reference the set's, or null without one; region is the part of the picture a model ran on, null for all of it.
   * state: "compared", "missed" (marked and not found), "outside" (marked outside the region, so not compared),
   * "unmarked" (found and not marked), "marked" (nothing to compare with) or "absent" (neither has it).
   */
  function points(output, found, reference, region = null) {
    return output.points.map((name, n) => {
      const marked = own(reference, name), given = own(found, name);
      const state = !marked ? (given ? "unmarked" : "absent") : !found ? "marked"
        : !inside(marked, region) ? "outside" : given ? "compared" : "missed";
      const distance = state === "compared" ? Math.hypot(given[0] - marked[0], given[1] - marked[1]) : null;
      return { name, at: n + 1, reference: marked, found: given, state, distance };
    });
  }

  /** {marked, compared, missed, mean, largest, worst, right} of points; right counts those within the distance. */
  function summary(list, within) {
    const compared = list.filter((p) => p.state === "compared"), missed = list.filter((p) => p.state === "missed").length;
    const worst = compared.reduce((most, p) => (!most || p.distance > most.distance ? p : most), null);
    return { marked: compared.length + missed, compared: compared.length, missed, worst: worst && worst.name, largest: worst && worst.distance,
      mean: compared.length ? compared.reduce((sum, p) => sum + p.distance, 0) / compared.length : null,
      right: within ? compared.filter((p) => p.distance <= within).length : null };
  }

  const pointsText = (count) => `${count} ${count === 1 ? "point" : "points"}`;

  /** The headline {big, label, line} of one output of a model's answer. */
  function answerHead(output, list, setLabel, mpp) {
    const s = summary(list, output.within), given = list.filter((p) => p.found).length;
    if (!s.marked) {
      return { big: `${given} of ${output.points.length}`, label: `points found · ${output.name}`,
        line: setLabel ? `${setLabel} marks none of them here` : "No human annotations to compare with" };
    }
    const missed = s.missed ? `${s.missed} of ${pointsText(s.marked)} not found` : "";
    if (!s.compared) return { big: "–", label: `mean radial error · ${output.name}`, line: missed };
    const largest = s.compared > 1 ? `largest ${distanceText(s.largest, mpp)} at ${s.worst}` : `at ${s.worst}`;
    return { big: distanceText(s.mean, mpp), label: `mean radial error · ${output.name}`, line: [largest, missed].filter(Boolean).join("; ") };
  }

  /** The headline of one output of a human set. */
  function referenceHead(output, list) {
    const marked = list.filter((p) => p.reference).length;
    return { big: `${marked} of ${output.points.length}`, label: `points · ${output.name}`, line: "marked on the whole picture" };
  }

  /** What the list says of one point. */
  function pointText(point, mpp) {
    if (point.state === "compared") return distanceText(point.distance, mpp);
    return { missed: "not found", outside: "outside the region", unmarked: "found, not marked", marked: "marked", absent: "–" }[point.state];
  }

  /** How many points lie within the output's distance; "" when it declares none or nothing was compared. */
  function rightText(output, list, mpp) {
    const s = summary(list, output.within);
    return s.right === null || !s.marked ? "" : `${s.right} of ${s.marked} within ${distanceText(output.within, mpp)}`;
  }

  /** A share as a percentage that says 100% or 0% only when it is exactly that. */
  function shareText(share) {
    const percent = 100 * share, whole = Math.round(percent);
    if (percent > 0 && whole === 0) return `${Math.max(0.1, percent).toFixed(1)}%`;
    return percent < 100 && whole === 100 ? `${Math.min(99.9, percent).toFixed(1)}%` : `${whole}%`;
  }

  /** The results window's headline. Distances across pictures stay in pixels: each may have its own resolution. */
  const headline = (table) => (table.mean === null ? "Nothing to compare" : `Mean radial error (MRE) ${distanceText(table.mean)}`);

  /** How many points were compared, the largest distance, the share within the distance and the points not found. */
  function detail(table) {
    if (!table.marked) return "";
    const pictures = `${table.with_both} ${table.with_both === 1 ? "picture" : "pictures"}`;
    const parts = [`${table.compared} of ${pointsText(table.marked)} in ${pictures} compared`];
    if (table.largest !== null) parts.push(`largest ${distanceText(table.largest)}`);
    if (table.share !== null) parts.push(`Success detection rate (SDR) ${shareText(table.share)} within ${distanceText(table.within)}`);
    if (table.missed) parts.push(`${table.missed} not found, and not in the mean`);
    return `${parts.join("; ")}.`;
  }

  /** One listed picture's mean and worst point. */
  function pictureLine(row) {
    const missed = row.missed ? `${row.missed} not found` : "";
    if (row.mean === null) return missed || "no point marked";
    return [`mean ${distanceText(row.mean)}, largest ${distanceText(row.largest)} at ${row.worst}`, missed].filter(Boolean).join("; ");
  }

  return { distanceText, points, summary, answerHead, referenceHead, pointText, rightText, shareText, headline, detail, pictureLine };
})();

if (typeof module !== "undefined") module.exports = pictureLandmarks; // for the tests, which run in Node
