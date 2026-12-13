// The heat maps a pane shows: one at a time on the picture, over the areas and under the marks, with a choice and a
// legend in the pane's card. heat.js holds the logic; areas.js loads the maps.

/** The maps of one kind, "areas" or "heat", of a set for the open file: [{name, address, rect}]. */
function setMapSources(file, held, kind) {
  return Object.entries(held[kind] || {}).map(([name, found]) => ({
    name, rect: [0, 0, found.extent[0], found.extent[1]],
    address: `/api/media/${encodeURIComponent(file.id)}/${kind}?set=${encodeURIComponent(held.id)}&output=${encodeURIComponent(name)}&v=${encodeURIComponent(file.version || "")}`,
  }));
}

/** The heat maps of a run: [{name, address, rect}]. */
function runHeatSources(result) {
  return Object.entries(result.heat || {}).map(([name, found]) => ({ name, rect: found.region, address: `data:image/png;base64,${found.png}` }));
}

/** The list that chooses which heat map the pane draws, or none. */
function heatChoice(pane, names, chosen) {
  const label = make("label", "heat-choice small", "Heat map"), select = make("select");
  [...names, ""].forEach((name) => {
    const option = make("option", "", name || "None");
    option.value = name;
    option.selected = name === chosen;
    select.append(option);
  });
  select.addEventListener("change", () => { pane.heatShown = select.value; pane.render(); });
  label.append(select);
  return label;
}

/** What the colours mean: the gradient with the values its ends stand for, and the cut-off. */
function heatLegend(output, cut) {
  const block = make("div", "heat-legend"), bar = make("div", "heat-bar"), ends = make("div", "heat-ends small muted num");
  bar.style.backgroundImage = pictureHeat.gradient(cut);
  ends.append(make("span", "", pictureHeat.valueText(output, 0)), make("span", "", pictureHeat.valueText(output, 1)));
  block.append(bar, ends);
  if (cut > 0) block.append(make("p", "small muted", `Nothing is drawn below ${pictureHeat.valueText(output, cut)}.`));
  return block;
}

/**
 * Put the chosen heat map on the pane's layer and return the parts it adds to the card, none without a map. Call it
 * after showAreas and before the card draws the layer. outputs: what the model or the set declares.
 */
function showHeat(pane, sources, outputs) {
  if (!sources.length) return [];
  const names = sources.map((s) => s.name), name = pictureHeat.chosen(names, pane.heatShown);
  const parts = [heatChoice(pane, names, name)], source = sources.find((s) => s.name === name);
  if (!source) return parts;
  const map = pictureAreas.load(source.address, () => pane.render());
  if (!map) return [...parts, make("p", "muted small", `Loading the heat map "${name}"…`)];
  if (map === "failed") return [...parts, make("p", "muted small", `The heat map "${name}" could not be loaded.`)];
  const { strength, cut } = pane.hooks.options().heat;
  pane.layer.addMap({ canvas: pictureAreas.paintedOnce(`${source.address}\nheat ${cut}`, map, () => pictureHeat.paint(map.values, cut)), rect: source.rect, strength });
  const output = (outputs || []).find((o) => o.name === name && o.kind === "heat");
  return [...parts, heatLegend(output, cut), make("p", "small muted", pictureHeat.NOTE)];
}
