// Draws landmarks on a pane's canvas: the reference's places as rings, the model's as dots, a thin line from each ring
// to its dot, the joined points of the output, and each point's number in its list.

const landmarkLayer = (() => {
  const RING = 6, DOT = 3.5; // screen pixels, so a point stays as large at every zoom
  const NUMBERS_MAX = 40; // points of one output above which the numbers would cover the picture
  const DASHES = [5, 4]; // screen pixels drawn and left out
  const DARK = "rgba(0, 0, 0, 0.75)";

  /** Stroke one path twice, so that it shows on light and on dark pictures. */
  function stroke(ctx, path, color, width) {
    ctx.lineWidth = width + 2;
    ctx.strokeStyle = DARK;
    ctx.stroke(path);
    ctx.lineWidth = width;
    ctx.strokeStyle = color;
    ctx.stroke(path);
  }

  /** The lines that join an output's points, for the places under key, "reference" or "found". */
  function joined(set, key, at) {
    const path = new Path2D(), places = new Map(set.points.filter((p) => p[key]).map((p) => [p.name, at(p[key])]));
    set.lines.filter(([from, to]) => places.has(from) && places.has(to)).forEach(([from, to]) => {
      path.moveTo(...places.get(from));
      path.lineTo(...places.get(to));
    });
    return path;
  }

  /** Draw the landmarks of sets, [{points, lines, color, markColor}]; at gives a picture place's [x, y] on the canvas. */
  function draw(ctx, sets, at) {
    ctx.save();
    for (const set of sets) {
      ctx.globalAlpha = 0.6;
      ctx.setLineDash(DASHES); // the reference's joins are dashed and the model's whole, because both may have one colour
      stroke(ctx, joined(set, "reference", at), set.markColor, 1);
      ctx.setLineDash([]);
      stroke(ctx, joined(set, "found", at), set.color, 1);
      ctx.globalAlpha = 1;
      const offs = new Path2D(), rings = new Path2D();
      for (const { reference, found, state } of set.points) {
        if (reference && found && state === "compared") { offs.moveTo(...at(reference)); offs.lineTo(...at(found)); }
        if (reference) { const [x, y] = at(reference); rings.moveTo(x + RING, y); rings.arc(x, y, RING, 0, 2 * Math.PI); }
      }
      stroke(ctx, offs, "#ffffff", 1);
      stroke(ctx, rings, set.markColor, 2);
      for (const point of set.points.filter((p) => p.found)) {
        ctx.beginPath();
        ctx.arc(...at(point.found), DOT, 0, 2 * Math.PI);
        ctx.fillStyle = set.color;
        ctx.strokeStyle = DARK;
        ctx.lineWidth = 1;
        ctx.fill();
        ctx.stroke();
      }
      if (set.points.length <= NUMBERS_MAX) numbers(ctx, set, at);
    }
    ctx.restore();
  }

  /** Each point's number in the list, beside its ring, or beside its dot when the reference has none. */
  function numbers(ctx, set, at) {
    ctx.font = "600 11px system-ui, sans-serif";
    ctx.textBaseline = "middle";
    ctx.lineWidth = 3;
    ctx.strokeStyle = DARK;
    ctx.fillStyle = "#ffffff";
    for (const point of set.points.filter((p) => p.reference || p.found)) {
      const [x, y] = at(point.reference || point.found);
      ctx.strokeText(String(point.at), x + RING + 4, y - RING);
      ctx.fillText(String(point.at), x + RING + 4, y - RING);
    }
  }

  return { draw };
})();
