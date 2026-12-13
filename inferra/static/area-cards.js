// The areas a pane shows: the coloured overlay on the picture and, in the pane's card, a table of each class's
// share and, when a model's areas are compared with a set's, its Dice score and overlap. areas.js holds the logic.

const share = (value) => (value === null || value === undefined ? "–" : `${(100 * value).toFixed(value < 0.1 ? 1 : 0)}%`);

/** A set's areas for the open file as sources: where the map comes from, the picture pixels it covers, its classes. */
function setAreaSources(file, held, group, scores = {}) {
  const declared = Object.fromEntries((held.outputs || []).filter((o) => o.kind === "areas").map((o) => [o.name, o.classes]));
  return Object.entries(held.areas || {}).map(([name, found]) => ({
    name, group, classes: declared[name] || [], rect: [0, 0, found.extent[0], found.extent[1]], score: scores[name] || null,
    address: `/api/media/${encodeURIComponent(file.id)}/areas?set=${encodeURIComponent(held.id)}&output=${encodeURIComponent(name)}&v=${encodeURIComponent(file.version || "")}`,
  }));
}

/** A run's areas as sources; scores holds the chosen set's comparison of each, by output name. */
function runAreaSources(result, scores = {}) {
  return Object.entries(result.areas || {}).map(([name, found]) => ({
    name, group: "found", classes: found.classes, rect: found.region, score: scores[name] || null,
    address: `data:image/png;base64,${found.png}`, colors: result.modelInfo.colors,
  }));
}

/** One areas table: a box, the class and its share of the map; with a comparison, the reference's share, Dice and overlap. */
function areasTable(source, names, colors, found, hidden, onToggle) {
  const scored = source.score ? Object.fromEntries(source.score.rows.map((r) => [r.name, r])) : null;
  // A class only the reference has is listed too: it counts in the mean Dice, at 0
  const others = scored ? source.score.rows.map((r) => r.name).filter((name) => !names.includes(name)) : [];
  const rows = [...names, ...others].map((name, k) => {
    const row = make("tr");
    const compared = scored ? scored[name] : null;
    const drawn = names.includes(name);
    row.append(drawn ? toggleCell(name, hidden, onToggle) : make("td", "toggle"),
      labelCell(name, drawn ? colors[name] : classColor(source.group, name, source.colors || null)));
    if (scored) row.append(make("td", "num", share(compared ? compared.reference : 0)), make("td", "num", share(compared ? compared.answer : 0)),
      make("td", "num", ratio(compared ? compared.dice : null)), make("td", "num", ratio(compared ? compared.iou : null)));
    else row.append(make("td", "num", share(found[k])));
    return row;
  });
  const headings = scored ? [["num", "Reference"], ["num", "Found"], ["num", "Dice"], ["num", "Overlap"]] : [["num", "Share"]];
  return table([["toggle", ""], ["", `Areas: ${source.name}`], ...headings], rows);
}

/**
 * Put a pane's areas on its layer and return the parts they add to its card. Call it before the card draws the
 * layer. A map still loading gives a line that says so, and the pane is drawn again when it has arrived.
 */
function showAreas(pane, sources) {
  const parts = [], drawn = [];
  const toggle = (name, shown) => pane.toggleClass(name, shown);
  sources.forEach((source) => {
    const map = pictureAreas.load(source.address, () => pane.render());
    if (!map) { parts.push(make("p", "muted small", `Loading the areas "${source.name}"…`)); return; }
    if (map === "failed") { parts.push(make("p", "muted small", `The areas "${source.name}" could not be loaded.`)); return; }
    const names = pictureAreas.classNames(source.classes, map.values);
    const colors = Object.fromEntries(names.map((n) => [n, classColor(source.group, n, source.colors || null)]));
    drawn.push({ canvas: pictureAreas.canvasOf(source.address, map, names.map((n) => colors[n]), names.map((n) => !pane.hidden.has(n))), rect: source.rect });
    parts.push(areasTable(source, names, colors, pictureAreas.shares(map.values, names.length), pane.hidden, toggle));
    if (source.score && source.score.mean_dice !== null) parts.push(make("p", "muted small",
      `Mean Dice ${source.score.mean_dice.toFixed(2)} over the classes above. Dice is twice the shared area over the area of both; overlap is the shared area over the area of either.`));
  });
  pane.layer.setAreas(drawn, pane.hooks.options().areaStrength);
  return parts;
}
