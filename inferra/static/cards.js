// A pane's results card and what it draws: a set of human annotations, a model's result (with its
// comparison against a set when the file has one), a frame a range did not take, and the chart of a range.

const SPARK = { width: 220, height: 34 };
const inside = (item, region) => !region
  || (item.x >= region.x && item.y >= region.y && item.x < region.x + region.w && item.y < region.y + region.h);
const areaText = (mm2) => `${mm2.toFixed(mm2 < 0.1 ? 3 : 2)} mm²`;

/**
 * Draw one set of human annotations in the pane, and count them per class on the card. set: {label, note, distance,
 * marks, labels, numbers}. A picture without objects shows its label, or else its number, as the card's headline.
 */
function marksCard(pane, set) {
  const areaParts = [...showAreas(pane, setAreaSources(pane.file, set, "marked")), ...showHeat(pane, setMapSources(pane.file, set, "heat"), set.outputs)];
  const landmarks = showLandmarks(pane, { found: null, reference: set.landmarks, outputs: set.outputs });
  const marks = set.marks.filter((m) => inside(m, pane.region));
  const counts = {};
  marks.forEach((m) => { counts[m.cls] = (counts[m.cls] || 0) + 1; });
  const names = Object.keys(counts).sort((a, b) => counts[b] - counts[a]);
  const colors = classColors("marked", names);
  const visible = new Set(names.filter((n) => !pane.hidden.has(n)));
  pane.layer.show([], colors, visible, { marks, ringRadius: set.distance, markColors: colors, kinds: pane.hooks.options().kinds });
  const toggle = (name, shown) => pane.toggleClass(name, shown);
  const labelRows = pictureLabels.rows(set.labels, null);
  const whole = joinParts(wholeReference(set), landmarks);
  if (labelRows.length && !set.marks.length) {
    fillCard(pane, labelRows[0].cls, labelRows[0].name, "label for the whole picture",
      [...referenceBlocks(labelRows), ...whole.blocks, ...areaParts, make("p", "note small", set.note)]);
    return;
  }
  if (whole.heads.length && !set.marks.length) {
    const { big, label, line } = whole.heads[0];
    fillCard(pane, big, label, line, [...whole.blocks, ...areaParts, make("p", "note small", set.note)]);
    return;
  }
  const maps = mapsHead(Object.keys(set.areas || {}), Object.keys(set.heat || {}), "on the whole picture");
  if (maps && !set.marks.length) {
    fillCard(pane, maps.big, maps.label, maps.line, [...areaParts, make("p", "note small", set.note)]);
    return;
  }
  fillCard(pane, number(marks.length), marks.length === 1 ? "human annotation" : "human annotations",
    pane.region ? "in the region" : "on the whole picture",
    [...referenceBlocks(labelRows), ...whole.blocks, ...areaParts, countTable(counts, names, colors, null, pane.hidden, toggle), make("p", "note small", set.note)]);
}

/**
 * Draw a model's result and fill the card. scored: its comparison with a set of human annotations,
 * {score: {rows, by_class, distance}, objects, marks} with "paired" on each object and mark, or null when the
 * file has no set; set: that set {id, label, note}, whose note the card shows. A model that gave labels for the
 * picture shows them above its counts, and a model that finds no objects shows its label as the headline.
 * result.stored marks a model's stored answers, which were not run and are of the whole picture; more holds
 * parts to add at the end of the details.
 */
function resultCard(pane, result, scored, set, more = []) {
  const model = result.modelInfo;
  const names = unique([...model.classes, ...Object.keys(result.counts)]);
  const colors = classColors("found", names, model.colors);
  const toggle = (name, shown) => pane.toggleClass(name, shown);
  // Stored labels are compared here, because the server scores only a run and stored objects and areas
  const labelRows = result.stored ? pictureLabels.rows(result.labels, set ? set.labels : null) : pictureLabels.resultRows(result, set);
  const setLabel = set ? set.label : null, whole = result.whole !== false;
  const landmarks = showLandmarks(pane, { found: result.landmarks, reference: set ? set.landmarks : null, outputs: result.landmarks ? sharedOutputs.merged(model.outputs, set && set.outputs) : [],
    drawn: pane.hooks.options().marks,
    region: whole || !result.region ? null : { x: result.region[0], y: result.region[1], w: result.region[2], h: result.region[3] }, setLabel, colors: model.colors });
  const beside = joinParts(wholeAnswer(result, model.outputs, set, whole), landmarks);
  const setScores = (set && result.scores && result.scores[set.id] && result.scores[set.id].areas) || {};
  const areaParts = [...showAreas(pane, result.areaSources ? result.areaSources(setScores) : runAreaSources(result, setScores)),
    ...showHeat(pane, result.heatSources || runHeatSources(result), model.outputs)];
  if (!names.length && !labelRows.length && (areaParts.length || beside.heads.length)) {
    pane.layer.clear();
    const heatNames = (result.heatSources || runHeatSources(result)).map((source) => source.name);
    const head = beside.heads[0] || mapsHead(result.areaNames || Object.keys(result.areas || {}), heatNames, result.stored ? "on the whole picture" : pane.where());
    fillCard(pane, head.big, head.label, head.line,
      [...beside.blocks, ...areaParts, make("p", "muted small", result.stored ? STORED_NOTE : `Run in ${result.seconds.toFixed(2)} s.`),
        make("p", "muted small", (!result.stored && model.description) || ""), ...modelNotes(model), ...more], head.verdict || null);
    return;
  }
  if (labelRows.length && !names.length) {
    pane.layer.clear();
    labelCard(pane, labelRows, setLabel, whole, [...beside.blocks, ...areaParts, make("p", "muted small", result.stored ? STORED_NOTE : `Run ${pane.where()} in ${result.seconds.toFixed(2)} s.`),
      make("p", "muted small", (!result.stored && model.description) || ""), ...modelNotes(model), ...more]);
    return;
  }
  const labelParts = [...labelBlocks(labelRows, setLabel, whole), ...beside.blocks, ...areaParts];
  if (!scored) {
    const visible = new Set(names.filter((n) => !pane.hidden.has(n)));
    pane.layer.show(result.objects, colors, visible, { kinds: pane.hooks.options().kinds });
    const total = model.target_classes.reduce((sum, c) => sum + (result.counts[c] || 0), 0);
    const label = model.count_label || (total === 1 ? "object" : "objects");
    const where = result.stored ? "on the whole picture" : pane.where();
    const line = result.area_mm2 ? `${where}: ${areaText(result.area_mm2)}, ${number(Math.round(total / result.area_mm2))} per mm²` : where;
    fillCard(pane, number(total), label, line, [...labelParts, countTable(result.counts, names, colors, result.area_mm2, pane.hidden, toggle),
      make("p", "muted small", foundText(result)), make("p", "muted small", model.description || ""), ...modelNotes(model), ...more]);
    return;
  }
  const options = pane.hooks.options();
  const score = scored.score;
  const marked = unique(scored.marks.map((m) => m.cls));
  const markColors = classColors("marked", marked);
  const visible = new Set([...names, ...marked].filter((n) => !pane.hidden.has(n)));
  pane.layer.show(scored.objects, colors, visible, {
    marks: options.marks ? scored.marks : [], ringRadius: score.distance, onlyMistakes: options.onlyMistakes, dim: options.dim, markColors, kinds: options.kinds,
  });
  const all = score.rows.find((row) => row.name === ALL_ROW);
  const extra = all.found - all.paired;
  // Which set the counts come from, when there is a choice or the chosen set does not hold this file
  const named = pane.file.sets.length > 1 || set.id !== options.setId ? ` The counts come from the set "${set.label}".` : "";
  const how = score.rule === "overlap"
    ? `when their shapes overlap by at least ${Math.round(score.share * 100)}% (the shared area over the area of both together)`
    : `within ${number(score.distance)} pixels`;
  const rule = `A find pairs with a human annotation ${how}`
    + (score.by_class ? ", when both are the same class." : ", whatever its class.")
    + (NO_OVERLAP[score.noOverlap] || "")
    + (result.stored ? " Stored answers are compared on the whole picture." : "") + named;
  fillCard(pane, `${number(all.paired)} of ${number(all.marked)}`, "found",
    extra === 1 ? "1 found that no one annotated" : `${number(extra)} found that no one annotated`,
    [...labelParts, scoreTable(score.rows, colors, pane.hidden, toggle, score.rule === "overlap"), make("p", "muted small", rule),
      make("p", "note small", set.note), make("p", "muted small", model.description || ""), ...modelNotes(model), ...more], { missed: all.marked - all.paired, wrong: extra });
}

// Why finds and annotations were paired by distance although pairing by overlap was asked for
const NO_OVERLAP = {
  shapes: " Paired by distance, because a find or an annotation here has no outline and no box to overlap.",
  many: " Paired by distance, because there are too many shapes here, or too many lying on each other, to compare by overlap. Draw a smaller region.",
};

/** How many objects a result holds and how long the run took; stored answers were not run. */
function foundText(result) {
  const found = `${number(result.objects.length)} found in all`;
  return result.stored ? `${found}, in the stored answers.` : `${found}, in ${result.seconds.toFixed(2)} s.`;
}

/** What the server notes about a model, such as an output of its card that this Inferra does not show. */
function modelNotes(model) {
  return (model.notes || []).map((text) => make("p", "muted small", text));
}

/** A video whose range of frames was run, on a frame the range did not take. */
function notRunCard(pane) {
  pane.layer.clear();
  const r = pane.range;
  fillCard(pane, "–", "not run on this frame", `The range ran on frames ${r.start + 1} to ${r.end + 1}${r.step > 1 ? `, every ${r.step}` : ""}.`, []);
}

/** The signs beside a comparison's headline: "1 missed" in amber, "2 false" or a wrong label in pink, or that all is right.
 * A label or a number brings its own sign, {text, cls}. */
function verdictSigns({ missed, wrong, labels = 0, text = "", cls = "" }) {
  if (text) return [make("span", `mark ${cls}`, text)];
  const signs = [...(missed ? [make("span", "mark missed-mark", `${number(missed)} missed`)] : []),
    ...(wrong ? [make("span", "mark wrong-mark", `${number(wrong)} false`)] : []),
    ...(labels ? [make("span", "mark wrong-mark", "wrong label")] : [])];
  return signs.length ? signs : [make("span", "mark right-mark", "all right")];
}

/**
 * Say the result in the pane's head, big and label, and put the line under it, the chart of a range of frames and the
 * details into the card that the head opens. verdict, {missed, wrong} or {text, cls}, adds the signs of a comparison with people.
 */
function fillCard(pane, big, label, line, details, verdict = null) {
  const top = make("button", "said-button");
  top.type = "button";
  top.setAttribute("aria-expanded", String(pane.expanded));
  top.title = pane.expanded ? "Hide the details" : "Show the details";
  const chevron = make("i", "i turn");
  chevron.innerHTML = icons.markup("right");
  top.append(make("b", "num", big), make("span", "said-label", label), ...(verdict ? verdictSigns(verdict) : []), chevron);
  top.addEventListener("click", () => {
    pane.expanded = !pane.expanded;
    pane.render();
    pane.said.querySelector("button").focus(); // drawing again replaced the button that was pressed
  });
  pane.said.replaceChildren(top);
  const chart = pane.range && pane.model && pane.file.kind === "video" ? [sparkline(pane)] : [];
  const body = make("div", "card-body");
  body.hidden = !pane.expanded;
  body.append(...[make("p", "card-line", line), ...details].filter((part) => !part.matches("p") || part.textContent));
  pane.card.replaceChildren(...chart, body);
  pane.card.hidden = !pane.expanded && !chart.length;
}

/** A line chart of the count on each frame of the pane's range; a click moves to that frame. */
function sparkline(pane) {
  const NS = "http://www.w3.org/2000/svg", { width, height } = SPARK, counts = pane.range.counts;
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("class", "spark");
  svg.setAttribute("width", width);
  svg.setAttribute("height", height + 4);
  svg.setAttribute("role", "img");
  const most = Math.max(0, ...counts.map((c) => c.n));
  svg.setAttribute("aria-label", `Count per frame over frames ${pane.range.start + 1} to ${pane.range.end + 1}, at most ${most}`);
  const title = document.createElementNS(NS, "title");
  title.textContent = `Count per frame (at most ${number(most)}). Click to go to a frame.`;
  const base = document.createElementNS(NS, "line");
  Object.entries({ class: "base", x1: 0, x2: width, y1: height + 1, y2: height + 1 }).forEach(([k, v]) => base.setAttribute(k, v));
  const line = document.createElementNS(NS, "polyline");
  line.setAttribute("class", "line");
  line.setAttribute("points", frames.sparkPoints(counts, width, height).map((p) => `${p.x},${p.y + 1}`).join(" "));
  svg.append(title, base, line);
  const first = counts[0].frame, last = counts[counts.length - 1].frame;
  if (pane.frame >= first && pane.frame <= last) {
    const x = ((pane.frame - first) / Math.max(1, last - first)) * width;
    const now = document.createElementNS(NS, "line");
    Object.entries({ class: "now", x1: x, x2: x, y1: 0, y2: height + 2 }).forEach(([k, v]) => now.setAttribute(k, v));
    svg.append(now);
  }
  svg.addEventListener("click", (e) => {
    const box = svg.getBoundingClientRect();
    pane.hooks.onFrame(frames.frameAt(counts, e.clientX - box.left, box.width));
  });
  return svg;
}
