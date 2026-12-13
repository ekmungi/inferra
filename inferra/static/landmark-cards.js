// The landmarks a pane shows: each point on the picture, the reference as a ring and the model's as a dot with a thin
// line between the two, and the list of points in the pane's card. landmarks.js holds the logic, layer.js draws.

/** The list of one output's points with their numbers on the picture and their distances. */
function pointTable(list, mpp, compared) {
  const rows = list.map((point) => {
    const row = make("tr");
    row.append(make("td", "num muted", String(point.at)), make("td", "label", point.name), make("td", "num", pictureLandmarks.pointText(point, mpp)));
    return row;
  });
  return table([["num", "No."], ["", "Point"], ["num", compared ? "Distance" : ""]], rows);
}

/**
 * Draw the landmarks of a set or of a model's answer and return what they add to the card, {blocks, heads}. Call it
 * before the card draws the layer. found: the model's places by output, null for a human set alone; reference: the
 * set's, null without one; outputs: what the model or the set declares; region: the part of the picture that a model
 * ran on, null for all of it; colors: the model's own colours; drawn: whether the picture shows the set's places too,
 * which the list compares with either way.
 */
function showLandmarks(pane, { found, reference, outputs, region = null, setLabel = null, colors = null, drawn = true }) {
  const held = found || reference || {}, mpp = pane.file.mpp;
  const shown = (outputs || []).filter((o) => o.kind === "landmarks" && Object.prototype.hasOwnProperty.call(held, o.name))
    .map((output) => ({ output, list: pictureLandmarks.points(output, found && found[output.name], reference && reference[output.name], region) }));
  pane.layer.setLandmarks(shown.map(({ output, list }) => ({ points: drawn ? list : list.map((p) => ({ ...p, reference: null })), lines: output.lines || [],
    markColor: classColor("marked", output.name), color: classColor("found", output.name, colors) })));
  return {
    heads: shown.map(({ output, list }) => (found ? pictureLandmarks.answerHead(output, list, setLabel, mpp) : pictureLandmarks.referenceHead(output, list))),
    blocks: shown.map(({ output, list }) => {
      const block = make("div", "label-block"), right = found ? pictureLandmarks.rightText(output, list, mpp) : "";
      if (shown.length > 1) block.append(make("div", "label-name", output.name));
      block.append(pointTable(list, mpp, !!found && !!reference));
      if (right) block.append(make("p", "small num", right));
      return block;
    }),
  };
}
