// Tables for a pane's card: counts per class, and the comparison with people's marks. Each class has a
// box that shows or hides it on the picture.

const ALL_ROW = "all"; // the server's row that ignores class (inferra.scoring.ALL)
const FEW = 10; // below this many marks a class's scores are greyed: too few to trust

/** The box that shows or hides a class; onToggle(name, shown) is called when it changes. */
function toggleCell(name, hidden, onToggle) {
  const box = make("input");
  box.type = "checkbox";
  box.checked = !hidden.has(name);
  box.setAttribute("aria-label", `Show ${classLabel(name)} on the picture`);
  box.addEventListener("change", () => onToggle(name, box.checked));
  const cell = make("td", "toggle");
  cell.append(box);
  return cell;
}

/** A class's name cell, with its colour swatch. */
function labelCell(name, color) {
  const td = make("td", "label");
  const swatch = make("span", "swatch");
  swatch.style.background = color;
  td.append(swatch, classLabel(name));
  return td;
}

/** A table from headings, [[class, text or element]], and its rows. */
function table(headings, rows) {
  const element = make("table");
  const head = make("tr");
  headings.forEach(([className, text]) => {
    const cell = make("th", className);
    cell.append(text);
    head.append(cell);
  });
  element.append(make("thead"), make("tbody"));
  element.tHead.append(head);
  element.tBodies[0].append(...rows);
  return element;
}

/** The count table: one row per class; area in mm² adds a density column, null leaves it out. */
function countTable(counts, names, colors, area, hidden, onToggle) {
  const rows = names.map((name) => {
    const row = make("tr");
    row.append(toggleCell(name, hidden, onToggle), labelCell(name, colors[name]), make("td", "num", number(counts[name] || 0)));
    if (area) row.append(make("td", "num", number(Math.round((counts[name] || 0) / area))));
    return row;
  });
  return table([["toggle", ""], ["", "Class"], ["num", "Count"], ...(area ? [["num", "per mm²"]] : [])], rows);
}

const ratio = (value) => (value === null || value === undefined ? "–" : value.toFixed(2));

/**
 * The comparison table: marked, found, paired, precision, recall and F1 per class, then all classes. byOverlap
 * adds, for a comparison by the overlap of shapes, the mean IoU (Jaccard index) of the pairs and the panoptic quality.
 */
function scoreTable(rows, colors, hidden, onToggle, byOverlap = false) {
  const built = rows.filter((r) => r.name === ALL_ROW || r.marked || r.found).map((r) => {
    const row = make("tr", r.name === ALL_ROW ? "sum" : "");
    const few = r.marked < FEW;
    row.append(r.name === ALL_ROW ? make("td", "toggle") : toggleCell(r.name, hidden, onToggle),
      r.name === ALL_ROW ? make("td", "label", "All classes") : labelCell(r.name, colors[r.name]),
      make("td", "num", number(r.marked)), make("td", "num", number(r.found)));
    [r.precision, r.recall, r.f1, ...(byOverlap ? [r.overlap, r.pq] : [])].forEach((value) => {
      const cell = make("td", "num", ratio(value));
      if (few) { cell.style.opacity = "0.55"; cell.title = `Fewer than ${FEW} human annotations: too few to trust`; }
      row.append(cell);
    });
    return row;
  });
  const more = byOverlap ? [["num", help.button("iou", "IoU")], ["num", help.button("pq", "PQ")]] : [];
  return table([["toggle", ""], ["", "Class"], ["num", "Human"], ["num", "Found"], ["num", help.button("precision", "Precision")], ["num", help.button("recall", "Recall")], ["num", help.button("f1", "F1")], ...more], built);
}
