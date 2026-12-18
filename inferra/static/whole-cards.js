// The parts of a pane's results card that show what belongs to the whole picture beside its label and its objects.
// Each kind gives its blocks for the details and a headline, {big, label, line} and maybe its verdict, for a card that has no objects and
// no label to show first. cards.js and label-cards.js place them.

/** One block per number of a human set: its name and its value. */
function referenceNumberBlocks(rows) {
  return rows.map((r) => {
    const head = make("p", "label-head");
    head.append(make("span", "label-name", r.name), make("span", "label-class num", pictureNumbers.valueText(r.value, r.unit)));
    return head;
  });
}

/** One block per number of a model: its name, its value, its own range, and how far it is from the set's number. */
function numberBlocks(rows, setLabel, whole) {
  return rows.map((r) => {
    const block = make("div", "label-block"), head = make("p", "label-head");
    head.append(make("span", "label-name", r.name), make("span", "label-class num", pictureNumbers.valueText(r.value, r.unit)));
    const range = pictureNumbers.rangeText(r);
    if (range) head.append(make("span", "muted small", range));
    block.append(head, make("p", "small label-verdict num", pictureNumbers.verdictText(r, setLabel, whole)));
    return block;
  });
}

/** The parts of a human set: {blocks, heads}. */
function wholeReference(set) {
  const numbers = pictureNumbers.rows(set.numbers, null, set.outputs);
  return { blocks: referenceNumberBlocks(numbers),
    heads: numbers.map((r) => ({ big: pictureNumbers.valueText(r.value, r.unit), label: r.name, line: "number for the whole picture" })) };
}

/**
 * The parts of a model's answer, stored or just run: {blocks, heads}. found holds its numbers, outputs what the model
 * declares, set is the human set compared with or null, and whole is false for a run on a part of the picture.
 */
function wholeAnswer(found, outputs, set, whole) {
  const numbers = pictureNumbers.rows(found.numbers, set ? set.numbers : null, outputs, set ? set.outputs : null), setLabel = set ? set.label : null;
  return { blocks: numberBlocks(numbers, setLabel, whole),
    heads: numbers.map((r) => ({ big: pictureNumbers.valueText(r.value, r.unit), label: r.name, line: "", verdict: pictureNumbers.verdictSign(r, whole) })) }; // the first block says the rest
}

/** Two parts of a card, each {blocks, heads}, as one, the first one's headlines first. */
const joinParts = (first, second) => ({ blocks: [...first.blocks, ...second.blocks], heads: [...first.heads, ...second.heads] });

/**
 * The headline {big, label, line} of a card whose picture has maps and nothing else to show first: its areas, or else
 * its heat maps; null without either. where says which part of the picture they are of.
 */
function mapsHead(areaNames, heatNames, where) {
  const names = areaNames.length ? areaNames : heatNames, many = names.length !== 1;
  if (!names.length) return null;
  const label = areaNames.length ? (many ? "sets of areas" : "areas") : (many ? "heat maps" : "heat map");
  return { big: many ? number(names.length) : names[0], label, line: where };
}

/** The buttons that open the results window on each output of a model's stored answers that a table can be made of. */
function acrossButtons(pane, stored) {
  return stored.outputs.filter((o) => resultViews.has(o.kind)).map((o, n, all) => allPicturesButton(pane, stored.id, o, all.length > 1));
}
