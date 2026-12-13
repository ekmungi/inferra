// The results window: one label of a model's stored answers against a human set, across the pictures of the open
// project. It shows how many answers are right, the table of reference against answered classes, each class's
// numbers, and the wrong answers with the most confident first. A cell lists its pictures; a picture opens it.

const resultsWindow = (() => {
  const LIST_MAX = 200; // pictures listed at once; the rest are counted
  let shown = null; // the table on screen, as the server gave it
  let cell = null; // the cell whose pictures are listed: {reference, answer}; null lists the wrong answers

  const rate = (value) => (value === null || value === undefined ? "–" : value.toFixed(2));

  /** The table of reference classes (rows) against answered classes (columns); a count is a button for its cell. */
  function grid() {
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
        button.addEventListener("click", () => { cell = { reference, answer }; draw(); });
        td.append(button);
        return td;
      }));
      return row;
    }));
    return element;
  }

  /** Each class's pictures in the reference and in the answers, with its recall and precision. */
  function classes() {
    const rows = shown.by_class.map((c) => {
      const row = make("tr");
      row.append(make("td", "label", c.name), make("td", "num", number(c.reference)), make("td", "num", number(c.answered)),
        make("td", "num", rate(c.recall)), make("td", "num", rate(c.precision)));
      return row;
    });
    return table([["", "Class"], ["num", "Reference"], ["num", "Answered"], ["num", "Recall"], ["num", "Precision"]], rows);
  }

  /** One listed picture: its thumbnail, its name and its answer; a click opens it behind the closed window. */
  function pictureItem(found) {
    const item = make("li");
    const button = make("button", "rw-picture");
    button.type = "button";
    const image = make("img");
    image.src = `/api/media/${encodeURIComponent(found.media)}/thumbnail`;
    image.alt = "";
    image.loading = "lazy";
    const text = make("span", "rw-picture-text");
    text.append(make("span", "rw-picture-name", found.name), make("span", "small muted", pictureLabels.pictureLine(found)));
    button.append(image, text);
    button.addEventListener("click", () => { $("results-window").close(); openFile(found.media).catch(fail); });
    item.append(button);
    return item;
  }

  function draw() {
    $("rw-what").textContent = `${shown.answers.label}, the label "${shown.output}", compared with ${shown.reference.label}.`;
    $("rw-headline").textContent = pictureLabels.headline(shown);
    $("rw-accuracy").textContent = pictureLabels.accuracyText(shown);
    $("rw-cover").textContent = `${pictureLabels.coverText(shown)} These numbers cover the pictures of this project only.`;
    $("rw-grid").replaceChildren(...(pictureLabels.drawsGrid(shown) ? [grid()] : []));
    $("rw-classes").replaceChildren(...(shown.by_class.length ? [classes()] : []));
    const listed = pictureLabels.pictures(shown, cell);
    $("rw-list-title").textContent = pictureLabels.listTitle(shown, cell);
    $("rw-mistakes").hidden = !cell;
    $("rw-list").replaceChildren(...listed.slice(0, LIST_MAX).map(pictureItem));
    $("rw-more").textContent = listed.length > LIST_MAX ? `and ${number(listed.length - LIST_MAX)} more` : "";
  }

  /** Ask the server for the table and show the window. setId and output may be null: the server takes the first. */
  async function open(project, answersId, setId, output) {
    const query = new URLSearchParams({ answers: answersId, ...(setId ? { reference: setId } : {}), ...(output ? { output } : {}) });
    try {
      shown = await api(`/api/projects/${encodeURIComponent(project)}/label-table?${query}`);
    } catch (error) {
      setError(error.message);
      return;
    }
    cell = null;
    draw();
    if (!$("results-window").open) $("results-window").showModal();
  }

  $("rw-close").addEventListener("click", () => $("results-window").close());
  $("rw-mistakes").addEventListener("click", () => { cell = null; draw(); });
  return { open };
})();
