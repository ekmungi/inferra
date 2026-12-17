// What the results screen shows for each kind of output across a project's pictures: the request that gives its
// table, the texts over it, the drawn parts, and the pictures it lists. results-screen.js draws the cards.
// A view is {path, word, metrics: the metrics whose help stands under the texts, cover, headline(table), detail(table), parts(table, cell, pick), list(table, cell)}: cover, when
// given, is the word for what one picture's reference holds; pick(cell) chooses a cell whose pictures are listed, and
// list gives {title, rows, line(row), back: the button's text or ""}.

const resultViews = (() => {
  const views = new Map();
  const rate = (value) => (value === null || value === undefined ? "–" : value.toFixed(2));
  const SVG = "http://www.w3.org/2000/svg";
  const PLOT = { side: 300, left: 58, bottom: 40, top: 8, right: 12, dot: 4.5 }; // pixels of the agreement plot

  /** The table of reference classes (rows) against answered classes (columns); a count is a button for its cell. */
  function grid(shown, cell, pick) {
    const element = make("table", "rw-grid");
    const head = make("tr");
    head.append(make("th", "", "Reference ↓  Answered →"), ...shown.classes.map((name) => make("th", "num", name)));
    element.append(make("thead"), make("tbody"));
    element.tHead.append(head);
    element.tBodies[0].append(...shown.classes.map((reference, r) => {
      const row = make("tr");
      row.append(make("th", "label", reference), ...shown.classes.map((answer, a) => {
        const count = shown.counts[r][a];
        const td = make("td", `num${r === a ? " hit" : ""}`);
        if (!count) { td.textContent = "·"; return td; }
        const button = make("button", "rw-cell", number(count));
        button.type = "button";
        button.title = `List the ${count === 1 ? "picture" : "pictures"}: the reference says ${reference}, the model answered ${answer}`;
        button.setAttribute("aria-pressed", String(!!cell && cell.reference === reference && cell.answer === answer));
        button.addEventListener("click", () => pick({ reference, answer }));
        td.append(button);
        return td;
      }));
      return row;
    }));
    return element;
  }

  /** Each class's pictures in the reference and in the answers, with its recall and precision. */
  function classes(shown) {
    const rows = shown.by_class.map((c) => {
      const row = make("tr");
      row.append(make("td", "label", c.name), make("td", "num", number(c.reference)), make("td", "num", number(c.answered)),
        make("td", "num", rate(c.recall)), make("td", "num", rate(c.precision)));
      return row;
    });
    return table([["", "Class"], ["num", "Reference"], ["num", "Answered"], ["num", "Recall"], ["num", "Precision"]], rows);
  }

  views.set("label", {
    path: "label-table", word: "label", metrics: ["accuracy", "macro_f1"],
    headline: pictureLabels.headline,
    detail: (shown) => [pictureLabels.accuracyText(shown), pictureLabels.stepsText(shown)].filter(Boolean).join(". "),
    parts: (shown, cell, pick) => [...(pictureLabels.drawsGrid(shown) ? [grid(shown, cell, pick)] : []),
      ...(shown.by_class.length ? [classes(shown)] : [])],
    list: (shown, cell) => ({ title: pictureLabels.listTitle(shown, cell), rows: pictureLabels.pictures(shown, cell),
      line: pictureLabels.pictureLine, back: cell ? "Show the wrong answers" : "" }),
  });

  /** One SVG element with its attributes and an optional text. */
  function svg(name, attributes, text) {
    const element = document.createElementNS(SVG, name);
    Object.entries(attributes).forEach(([key, value]) => element.setAttribute(key, value));
    if (text !== undefined) element.textContent = text;
    return element;
  }

  /** The agreement plot: one point per picture, the reference to the right and the model's value upward. */
  function agreement(shown, cell, pick) {
    const drawn = pictureNumbers.plot(shown, PLOT.side);
    if (!drawn) return [];
    const { side, left, top, bottom, right, dot } = PLOT, unit = shown.unit ? ` (${shown.unit})` : "";
    const element = svg("svg", { class: "rw-plot", viewBox: `0 0 ${left + side + right} ${top + side + bottom}`, role: "img",
      "aria-label": `The model's ${shown.output} against the reference for ${number(drawn.points.length)} pictures; the list below gives the same values` });
    const area = svg("g", { transform: `translate(${left} ${top})` });
    drawn.ticks.forEach((t) => area.append(
      svg("line", { class: "grid", x1: t.x, x2: t.x, y1: 0, y2: side }), svg("line", { class: "grid", x1: 0, x2: side, y1: t.y, y2: t.y }),
      svg("text", { x: t.x, y: side + 15, "text-anchor": "middle" }, t.text), svg("text", { x: -7, y: t.y + 4, "text-anchor": "end" }, t.text)));
    area.append(svg("line", { class: "same", x1: 0, y1: side, x2: side, y2: 0 }),
      svg("text", { class: "axis", x: side / 2, y: side + 34, "text-anchor": "middle" }, `Reference${unit}`),
      svg("text", { class: "axis", transform: `translate(${-left + 12} ${side / 2}) rotate(-90)`, "text-anchor": "middle" }, `Model${unit}`));
    const chosen = cell && cell.media;
    area.append(...drawn.points.map(({ x, y, row }) => {
      const point = svg("circle", { class: `point${row.media === chosen ? " chosen" : ""}`, cx: x, cy: y, r: dot });
      point.append(svg("title", {}, `${row.name}\n${pictureNumbers.pictureLine(row, shown.unit)}`));
      point.addEventListener("click", () => pick({ media: row.media }));
      return point;
    }));
    element.append(area);
    const figure = make("figure", "rw-figure");
    figure.append(element, make("figcaption", "small muted", "Each point is a picture. On the diagonal the model and the reference agree; above it the model is too high. Click a point to find its picture below."));
    return [figure];
  }

  views.set("number", {
    path: "number-table", word: "number", metrics: ["mae", "bias"],
    headline: pictureNumbers.headline,
    detail: pictureNumbers.biasText,
    parts: agreement,
    list: (shown, cell) => {
      const rows = shown.rows.filter((r) => r.difference !== null && (!cell || r.media === cell.media));
      return { title: cell ? "The chosen picture" : `${number(rows.length)} ${rows.length === 1 ? "picture" : "pictures"}, the largest error first`,
        rows, line: (r) => pictureNumbers.pictureLine(r, shown.unit), back: cell ? "Show every picture" : "" };
    },
  });

  /** Each point's distances across the pictures. */
  function byPoint(shown) {
    const far = (value) => (value === null ? "–" : pictureLandmarks.distanceText(value));
    const rows = shown.by_point.map((p) => {
      const row = make("tr");
      row.append(make("td", "label", p.name), make("td", "num", far(p.mean)), make("td", "num", far(p.largest)),
        ...(shown.within === null ? [] : [make("td", "num", p.share === null ? "–" : pictureLandmarks.shareText(p.share))]), make("td", "num", number(p.missed)));
      return row;
    });
    return table([["", "Point"], ["num", "MRE"], ["num", "Largest"], ...(shown.within === null ? [] : [["num", "SDR"]]), ["num", "Not found"]], rows);
  }

  views.set("landmarks", {
    path: "landmark-table", word: "landmarks", cover: "landmark", metrics: ["mre", "sdr"],
    headline: pictureLandmarks.headline,
    detail: pictureLandmarks.detail,
    parts: (shown) => (shown.marked ? [byPoint(shown)] : []),
    list: (shown) => ({ title: `${number(shown.rows.length)} ${shown.rows.length === 1 ? "picture" : "pictures"}, the largest mean radial error first`,
      rows: shown.rows, line: (r) => pictureLandmarks.pictureLine(r), back: "" }),
  });

  return views;
})();
