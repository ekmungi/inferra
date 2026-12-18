// The parts of a pane's results card that show labels for the whole picture: a human set's label, a model's
// stored answer, and the label a model gave when it ran. labels.js holds the logic; cards.js fills the card.

const SCORES_SHOWN = 5; // classes listed with their confidence under a label, the most confident first

/** The classes a model reported for one label with their confidences, the most confident first. */
function scoresTable(scores) {
  const rows = scores.slice(0, SCORES_SHOWN).map(([name, score]) => {
    const row = make("tr");
    row.append(make("td", "label", name), make("td", "num", pictureLabels.percent(score)));
    return row;
  });
  return table([["", "Class"], ["num", "Confidence"]], rows);
}

/** One block per label of a human set: its name and its class. */
function referenceBlocks(rows) {
  return rows.map((r) => {
    const head = make("p", "label-head");
    head.append(make("span", "label-name", r.name), make("span", "label-class", r.cls));
    return head;
  });
}

/**
 * One block per label of a model: its name, class and confidence, what the set says about it, and the confidences
 * of the classes the model reported. setLabel names the set compared with (null: none); whole is false for a run
 * on a part of the picture; verdicts is false where the card's first line says it already.
 */
function labelBlocks(rows, setLabel, whole = true, verdicts = true) {
  return rows.map((r) => {
    const block = make("div", "label-block");
    const head = make("p", "label-head");
    head.append(make("span", "label-name", r.name), make("span", "label-class", r.cls));
    if (r.score !== null) head.append(make("span", "muted small", `${pictureLabels.percent(r.score)} confident`));
    const state = r.correct === true ? " correct" : r.correct === false ? " wrong" : "";
    block.append(head, ...(verdicts ? [make("p", `small label-verdict${state}`, pictureLabels.verdictText(r, setLabel, whole))] : []));
    if (r.scores.length > 1) block.append(scoresTable(r.scores));
    return block;
  });
}

/** Fill the card with a model's labels alone: the first label as the headline, every label in the details. */
function labelCard(pane, rows, setLabel, whole, more) {
  const first = rows[0];
  const label = first.score !== null ? `${first.name} · ${pictureLabels.percent(first.score)} confident` : first.name;
  fillCard(pane, first.cls, label, pictureLabels.verdictText(first, setLabel, whole),
    [...labelBlocks(rows, setLabel, whole, rows.length > 1), ...more], pictureLabels.verdictSign(first, whole));
}

/**
 * The card of a model's stored answers for the open picture. stored: the picture's entry {id, model, labels}, or
 * null when the model's run saved none for it; set: the human set the answer is compared with, or null.
 */
function answersCard(pane, stored, set) {
  const beside = stored ? [stored.areas, stored.numbers, stored.heat, stored.landmarks].some((held) => Object.keys(held || {}).length) : false;
  if (stored && (stored.marks.length || stored.classes.length || beside)) { storedObjectsCard(pane, stored, set); return; }
  pane.layer.clear();
  const rows = stored ? pictureLabels.rows(stored.labels, set ? set.labels : null) : [];
  if (!rows.length) {
    fillCard(pane, "–", stored ? "no label" : "no stored answer",
      stored ? "The stored answer for this picture holds no label." : "The model's run saved no answer for this picture.", []);
    return;
  }
  labelCard(pane, rows, set ? set.label : null, true, [...acrossButtons(pane, stored), make("p", "muted small", STORED_NOTE)]);
}

const STORED_NOTE = "Stored answers: what the model's own run saved. Nothing was run here.";

/** The button that opens the results window on one output, {name, kind}, of a model's stored answers; named says
 * the output's name on the button, for answers with several. */
function allPicturesButton(pane, answersId, output, named) {
  const all = make("button", "all-pictures", named ? `Results of this project: ${output.name}` : "Results of this project");
  all.type = "button";
  all.title = "The answers across this project's pictures against the human annotations, with the worst first";
  all.addEventListener("click", () => pane.hooks.onResults(answersId, output));
  return all;
}

/**
 * The card of stored answers that hold more than labels: drawn and compared with the set as a model's run is,
 * for the whole picture; objects by distance or by the overlap of the shapes as the display options say.
 */
function storedObjectsCard(pane, stored, set) {
  const counts = {};
  stored.marks.forEach((o) => { counts[o.cls] = (counts[o.cls] || 0) + 1; });
  // The headline counts every stored object, also of a class the manifest does not list
  const classes = unique([...stored.classes, ...Object.keys(counts)]);
  const result = { objects: stored.marks, counts, scores: stored.scores || {}, labels: stored.labels, numbers: stored.numbers, landmarks: stored.landmarks, whole: true, area_mm2: null, stored: true,
    areaNames: Object.keys(stored.areas || {}), areaSources: (scores) => setAreaSources(pane.file, stored, "found", scores),
    heatSources: setMapSources(pane.file, stored, "heat"),
    modelInfo: { outputs: stored.outputs, classes, target_classes: classes, colors: {}, count_label: "", description: STORED_NOTE } };
  resultCard(pane, result, humanSets.scoreFor(result, set, pane.hooks.options().byOverlap), set,
    acrossButtons(pane, stored));
}
