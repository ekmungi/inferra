// The cards of the results screen about found objects: the metrics with their intervals, the pictures with a mistake, the
// confusion matrix of the counts, the classes, and all models on one scale. results-screen.js puts them on the page.

const objectResults = (() => {
  const SVG = "http://www.w3.org/2000/svg";
  const MATRIX_MAX = 12; // a larger count makes a matrix too fine to read, and the classes' table says enough
  const DIGITS = 4; // decimals of the metrics, so that close models still differ
  const GALLERY_MAX = 60; // pictures shown at once; the rest are counted
  const rate = (value) => (value === null || value === undefined ? "–" : value.toFixed(DIGITS));

  /** One SVG element with its attributes and an optional text. */
  function svg(name, attributes, text) {
    const element = document.createElementNS(SVG, name);
    Object.entries(attributes).forEach(([key, value]) => element.setAttribute(key, value));
    if (text !== undefined) element.textContent = text;
    return element;
  }

  /** A card with its title, the line under it, and its parts. */
  function card(width, title, line, ...parts) {
    const box = make("section", `card ${width}`), head = make("header");
    head.append(make("h2", "", title), make("p", "quiet small", line));
    box.append(head, ...parts);
    return box;
  }

  /** The four metrics. found: one set of answers of object-scores; rule: how the pairs were made, in words. */
  function tiles(found, rule) {
    const { total, pictures, exact } = found, missed = total.marked - total.paired, wrong = total.found - total.paired;
    const tile = (key, value, what, interval) => {
      const box = make("div", "tile");
      box.append(help.button(key), make("div", "big num", rate(value)), make("p", "quiet small num", what), make("p", "quiet small num", metrics.intervalText(interval)));
      return box;
    };
    const row = make("section", "tiles w12");
    row.append(tile("f1", total.f1, rule, total.intervals.f1),
      tile("recall", total.recall, `${number(total.paired)} of ${number(total.marked)} found, ${number(missed)} missed`, total.intervals.recall),
      tile("precision", total.precision, `${number(wrong)} false ${wrong === 1 ? "find" : "finds"}`, total.intervals.precision),
      tile("count_accuracy", pictures.length ? exact / pictures.length : null, `${number(exact)} of ${number(pictures.length)} pictures`, found.exact_interval));
    return row;
  }

  /** The marks of one picture's answer as a drawing over its thumbnail, in the picture's own pixels, whose first one has its
   * centre at 0. */
  function marksOver(file, answersId, setId, byOverlap) {
    const set = file.sets.find((s) => s.id === setId), answers = file.answers.find((a) => a.id === answersId);
    if (!set || !answers || !answers.scores) return null;
    const scored = answers.scores[setId], compared = (byOverlap && scored.overlap) || scored;
    const drawing = svg("svg", { class: "over", viewBox: `-0.5 -0.5 ${file.width} ${file.height}`, "aria-hidden": "true" });
    const least = Math.max(file.width, file.height) * 0.03, r = Math.max(least, set.distance); // seen on a small picture too
    set.marks.forEach((m, n) => drawing.append(svg("circle", { class: compared.mark_paired[n] ? "ring" : "missed", cx: m.x, cy: m.y, r })));
    answers.marks.forEach((m, n) => drawing.append(compared.paired[n] ? svg("circle", { class: "found", cx: m.x, cy: m.y, r: least * 0.5 })
      : svg("path", { class: "wrong", d: `M${m.x - r * 0.7} ${m.y - r * 0.7}l${r * 1.4} ${r * 1.4}m0 ${-r * 1.4}l${-r * 1.4} ${r * 1.4}` })));
    return drawing;
  }

  /** Add the marks to each shown picture once it comes into sight, so a long row asks for nothing that is not seen. */
  function watchPictures(row, answersId, setId, byOverlap) {
    const seen = new IntersectionObserver((entries) => entries.filter((e) => e.isIntersecting).forEach(async ({ target }) => {
      seen.unobserve(target);
      try {
        const over = marksOver(await api(`/api/media/${encodeURIComponent(target.dataset.media)}`), answersId, setId, byOverlap);
        if (over) target.querySelector(".square").append(over);
      } catch { /* the picture and its counts still stand; only the marks are missing */ }
    }), { root: null, rootMargin: "200px" });
    [...row.children].forEach((child) => { if (child.dataset.media) seen.observe(child); });
  }

  /** The pictures with a mistake, the most mistakes first; onOpen(media id) opens one. */
  function gallery(found, setId, byOverlap, width, onOpen) {
    const wrong = found.pictures.map((p) => ({ ...p, ...pictureList.mistakesIn(p) })).filter((p) => p.missed || p.wrong || p.labels)
      .sort((a, b) => b.missed + b.wrong + b.labels - a.missed - a.wrong - a.labels);
    const row = make("div", "wrongs");
    row.append(...wrong.slice(0, GALLERY_MAX).map((p) => {
      const button = make("button", "wrong-picture"), square = make("span", "square"), image = make("img"), text = make("span", "wrong-text");
      button.type = "button";
      button.dataset.media = p.media;
      image.loading = "lazy";
      image.alt = "";
      image.src = `/api/media/${encodeURIComponent(p.media)}/thumbnail`;
      square.append(image);
      text.append(make("b", "", p.name.replace(/^.*\//, "")), ...verdictSigns(p));
      button.append(square, text);
      button.addEventListener("click", () => onOpen(p.media));
      return button;
    }));
    if (!wrong.length) row.append(make("p", "empty quiet", "This model makes no mistake in these pictures."));
    watchPictures(row, found.id, setId, byOverlap);
    const more = wrong.length > GALLERY_MAX ? `, the first ${GALLERY_MAX} of them here` : "";
    return card(width, "Pictures with a mistake", `${number(wrong.length)} of ${number(found.pictures.length)}, the most mistakes first${more}. Click one to open it`, row);
  }

  /** The largest count of a set's pictures, which decides whether the matrix can be read. */
  const largestCount = (found) => Math.max(0, ...found.pictures.flatMap((p) => [p.marked, p.found]));

  /** The confusion matrix of the counts: true number by found number, in pictures. */
  function matrix(found, width) {
    const size = [...Array(largestCount(found) + 1).keys()];
    const count = (i, j) => found.pictures.filter((p) => p.marked === i && p.found === j).length;
    const element = make("table"), body = make("tbody"), foot = make("tfoot"), last = make("tr");
    body.append(...size.map((i) => {
      const row = make("tr"), head = make("th", "num", String(i));
      head.scope = "row";
      row.append(head, ...size.map((j) => {
        const held = count(i, j);
        return make("td", i === j ? "right" : held ? "off" : "none", held ? number(held) : "");
      }));
      return row;
    }));
    last.append(make("th"), ...size.map((n) => { const head = make("th", "num", String(n)); head.scope = "col"; return head; }));
    foot.append(last);
    element.append(body, foot);
    const box = make("div", "matrix");
    box.append(make("span", "up quiet small", "True number"), element, make("span", "along quiet small", "Number that the model found"));
    return card(width, "True and found number", "Confusion matrix of the counts, in pictures", box);
  }

  /** The metrics of each class, when the pairs were made by class and there are several. */
  function classes(found, width) {
    const rows = found.by_class.map((c) => {
      const row = make("tr");
      row.append(make("td", "label", classLabel(c.name)), ...[c.marked, c.found, c.paired].map((n) => make("td", "num", number(n))),
        ...[c.precision, c.recall, c.f1].map((value) => make("td", "num", rate(value))));
      return row;
    });
    const headings = [["", "Class"], ["num", "Human"], ["num", "Found"], ["num", "Pairs"], ["num", "Precision"], ["num", "Recall"], ["num", "F1 score"]];
    const scroll = make("div", "rw-scroll");
    scroll.append(table(headings, rows));
    return card(width, "Classes", "Pairs count only within a class", scroll);
  }

  /** All models on one scale by their F1 score; onChoose(answers id) shows one. */
  function compare(answers, chosenId, onChoose) {
    const scored = answers.filter((a) => a.total && a.total.f1 !== null);
    const least = Math.min(...scored.map((a) => a.total.f1));
    const low = Math.max(0, least - Math.max(0.002, (1 - least) * 0.25)); // the scale starts a little below the worst model
    const uneven = new Set(scored.map((a) => a.pictures.length)).size > 1;
    const list = make("div", "scale");
    list.append(...scored.map((a) => {
      const row = make("button", "scale-row"), track = make("span", "scale-track"), dot = make("i", a.id === chosenId ? "gold" : "");
      row.type = "button";
      row.title = `${number(a.total.marked - a.total.paired)} missed, ${number(a.total.found - a.total.paired)} false`;
      if (a.id === chosenId) row.setAttribute("aria-current", "true");
      track.style.setProperty("--at", `${(100 * (a.total.f1 - low)) / Math.max(1e-9, 1 - low)}%`);
      track.append(dot);
      row.append(make("span", "scale-name", a.label), track, make("span", "num", rate(a.total.f1)));
      row.addEventListener("click", () => onChoose(a.id));
      return row;
    }));
    const ends = make("div", "scale-ends quiet small num");
    ends.append(make("span", "", low.toFixed(3)), make("span", "", "1"));
    return card("w12", "All models on these pictures", `F1 score. Click a model to see its results.${uneven ? " Some models have no answer for a part of the pictures, so their scores cover fewer" : ""}`, list, ends);
  }

  /** Every card about the objects of one set of answers: [] when neither side holds any object. */
  function cards({ scores, found, byOverlap, onOpen, onChoose }) {
    if (!found.total) return [];
    const one = found.classes.length === 1 ? `Class ${classLabel(found.classes[0])}` : "All classes", distance = scores.distance;
    const rule = `${one}, ${metrics.pairingText(scores.rule, distance, found)}`;
    const readable = largestCount(found) <= MATRIX_MAX, several = found.by_class.length > 1;
    const beside = [...(readable ? [matrix(found, "w5")] : []), ...(several ? [classes(found, readable ? "w12" : "w5")] : [])];
    return [tiles(found, rule), gallery(found, scores.reference.id, byOverlap, beside.length ? "w7" : "w12", onOpen), ...beside,
      ...(scores.answers.filter((a) => a.total).length > 1 ? [compare(scores.answers, found.id, onChoose)] : [])];
  }

  return { cards, card };
})();
