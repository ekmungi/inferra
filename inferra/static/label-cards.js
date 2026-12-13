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
 * on a part of the picture.
 */
function labelBlocks(rows, setLabel, whole = true) {
  return rows.map((r) => {
    const block = make("div", "label-block");
    const head = make("p", "label-head");
    head.append(make("span", "label-name", r.name), make("span", "label-class", r.cls));
    if (r.score !== null) head.append(make("span", "muted small", `${pictureLabels.percent(r.score)} confident`));
    const state = r.correct === true ? " correct" : r.correct === false ? " wrong" : "";
    block.append(head, make("p", `small label-verdict${state}`, pictureLabels.verdictText(r, setLabel, whole)));
    if (r.scores.length > 1) block.append(scoresTable(r.scores));
    return block;
  });
}

/** Fill the card with a model's labels alone: the first label as the headline, every label in the details. */
function labelCard(pane, rows, setLabel, whole, more) {
  const first = rows[0];
  const label = first.score !== null ? `${first.name} · ${pictureLabels.percent(first.score)} confident` : first.name;
  fillCard(pane, first.cls, label, pictureLabels.verdictText(first, setLabel, whole),
    [...labelBlocks(rows, setLabel, whole), ...more]);
}

/**
 * The card of a model's stored answers for the open picture. stored: the picture's entry {id, model, labels}, or
 * null when the model's run saved none for it; set: the human set the answer is compared with, or null.
 */
function answersCard(pane, stored, set) {
  pane.layer.clear();
  const rows = stored ? pictureLabels.rows(stored.labels, set ? set.labels : null) : [];
  if (!rows.length) {
    fillCard(pane, "–", stored ? "no label" : "no stored answer",
      stored ? "The stored answer for this picture holds no label." : "The model's run saved no answer for this picture.", []);
    return;
  }
  const all = make("button", "all-pictures", "All pictures of this project");
  all.type = "button";
  all.title = "Right and wrong answers across this project's pictures, with the worst mistakes first";
  all.addEventListener("click", () => pane.hooks.onResults(stored.id, rows[0].name));
  labelCard(pane, rows, set ? set.label : null, true,
    [all, make("p", "muted small", "Stored answers: what the model's own run saved. Nothing was run here.")]);
}
