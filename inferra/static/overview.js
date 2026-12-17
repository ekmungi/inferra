// The two overviews: all pictures of the open project, and all projects. Each is a page of cards or a detailed list that
// sorts by its columns; the browser keeps the choice for each. overview-rows.js makes the rows.

const overview = (() => {
  const TITLES = { pictures: "All pictures", projects: "All projects" };
  const VIEW_NAMES = { cards: "Cards", list: "List" };
  const PICTURE_COLUMNS = [["name", "Name"], ["marked", "Human annotations"], ["found", "Found"], ["missed", "Missed"], ["wrong", "False finds"]];
  const PROJECT_COLUMNS = [["name", "Name"], ["files", "Pictures"], ["models", "Models"], ["kinds", "Kind of results"], ["opened", "Last opened"]];
  const NUMBERS = new Set(["marked", "found", "missed", "wrong", "labels", "files", "models"]);
  const page = $("overview");
  let sort = { pictures: null, projects: null }; // {key, down} by place; null is the order of the files, or the worst first
  let model = null; // the id of the stored answers the list of pictures counts

  /** The overview on screen, "pictures" or "projects"; null when another view is. */
  const place = () => ({ all: "pictures", projects: "projects" })[document.body.dataset.view] || null;
  const viewOf = (where) => overviewRows.viewOf(localStorage.getItem(overviewRows.STORE), where);

  /** Keep the time a project was opened, for the list of projects. */
  function remember(project) {
    localStorage.setItem(overviewRows.OPENED, overviewRows.withEntry(localStorage.getItem(overviewRows.OPENED), project, new Date().toISOString()));
  }

  /** The switch between cards and a list, the same two signs at the right end of each heading. */
  function viewSwitch(where) {
    const box = make("div", "seg modes");
    box.setAttribute("role", "group");
    box.setAttribute("aria-label", "View");
    box.append(...Object.entries(VIEW_NAMES).map(([view, name]) => {
      const button = make("button");
      button.type = "button";
      button.title = name;
      button.setAttribute("aria-label", name);
      button.setAttribute("aria-pressed", String(view === viewOf(where)));
      button.innerHTML = icons.markup(view); // one of the page's own fixed drawings
      button.addEventListener("click", () => {
        localStorage.setItem(overviewRows.STORE, overviewRows.withEntry(localStorage.getItem(overviewRows.STORE), where, view));
        draw();
        page.querySelector(`.modes [aria-label="${name}"]`).focus();
      });
      return button;
    }));
    return box;
  }

  function thumbnail(id) {
    const picture = make("img");
    picture.loading = "lazy"; // before src, so a thousand pictures are not asked for at once
    picture.decoding = "async";
    picture.alt = "";
    if (id) picture.src = `/api/media/${encodeURIComponent(id)}/thumbnail`;
    return picture;
  }

  /** One card: a picture over a name and a line; signs may follow. */
  function card(row, image, line, current) {
    const button = make("button", "over-card"), square = make("span", "over-square"), text = make("span", "over-text");
    button.type = "button";
    button.dataset.id = row.id;
    button.title = row.name;
    if (current) button.setAttribute("aria-current", "true");
    square.append(...(image ? [thumbnail(image)] : []));
    text.append(make("b", "over-name", row.name), ...line);
    button.append(square, text);
    return button;
  }

  /** A table whose headings sort it; cells(row, key) gives the words of one cell. */
  function list(where, columns, rows, image, cells, currentId) {
    const order = sort[where], element = make("table", "over-list"), head = make("tr"), body = make("tbody");
    head.append(...columns.map(([key, name]) => {
      const cell = make("th", NUMBERS.has(key) ? "num" : ""), button = make("button", "sort", name), chosen = order && order.key === key;
      cell.scope = "col";
      cell.setAttribute("aria-sort", chosen ? (order.down ? "descending" : "ascending") : "none");
      button.type = "button";
      button.addEventListener("click", () => {
        const first = NUMBERS.has(key) || key === "opened"; // the largest number or the newest time is what one looks for
        sort = { ...sort, [where]: { key, down: chosen ? !order.down : first } };
        draw();
        page.querySelectorAll(".sort")[columns.findIndex(([k]) => k === key)].focus();
      });
      cell.append(button);
      return cell;
    }));
    body.append(...rows.map((row) => {
      const line = make("tr");
      line.dataset.id = row.id;
      if (row.id === currentId) line.setAttribute("aria-current", "true");
      line.append(...columns.map(([key]) => {
        const cell = make("td", NUMBERS.has(key) ? "num" : "");
        if (key !== "name") { cell.textContent = cells(row, key); if ((key === "missed" || key === "wrong") && row[key]) cell.classList.add(`bad-${key}`); return cell; }
        const open = make("button", "over-open");
        open.type = "button";
        open.append(image(row) ? thumbnail(image(row)) : make("span", "over-none"), make("span", "over-name", row.name));
        cell.append(open);
        return cell;
      }));
      return line;
    }));
    const top = make("thead");
    top.append(head);
    element.append(top, body);
    const box = make("div", "over-table");
    box.append(element);
    return box;
  }

  /** The heading: what is shown, how much, and at its right end the choices and the switch. */
  function heading(where, count, ends) {
    const head = make("div", "over-head"), text = make("div");
    text.append(make("h2", "", TITLES[where]), make("p", "quiet small num", count));
    const right = make("div", "row");
    right.append(...ends, viewSwitch(where));
    head.append(text, right);
    return head;
  }

  /** The choice of the model the list counts. */
  function modelChoice(answers) {
    const label = make("label", "row small quiet", "Model"), select = make("select");
    select.id = "overview-model";
    select.append(...answers.map((a) => new Option(a.label, a.id, false, a.id === model)));
    select.addEventListener("change", () => { model = select.value; draw(); $("overview-model").focus(); });
    label.append(select);
    return label;
  }

  /** The same filter as the strip's: all pictures, or those in which a shown model is wrong. */
  function filterChoice() {
    const box = make("div", "seg");
    box.setAttribute("role", "group");
    box.setAttribute("aria-label", "Which pictures are shown");
    box.append(...[["All", false, strip.files.length], ["With mistakes", true, strip.wrong.size]].map(([name, only, count]) => {
      const button = make("button", "", `${name} `);
      button.type = "button";
      button.setAttribute("aria-pressed", String(strip.only === only));
      button.append(make("span", "num", number(count)));
      button.addEventListener("click", () => strip.filter(only));
      return button;
    }));
    return box;
  }

  function drawPictures() {
    const names = new Map(projectAnswers().map((a) => [a.id, a.label]));
    const answers = (state.scores ? state.scores.answers : []).filter((a) => a.pictures.length).map((a) => ({ ...a, label: names.get(a.id) || a.label }));
    const shownIds = shownPanes().map((p) => p.shown);
    if (!answers.some((a) => a.id === model)) model = ((answers.find((a) => shownIds.includes(pictureLabels.choiceOf(a.id))) || answers[0]) || { id: null }).id;
    const files = strip.shown, rows = overviewRows.pictures(files, answers.find((a) => a.id === model) || null), open = state.file ? state.file.id : null;
    const asList = viewOf("pictures") === "list";
    const judged = !$("wrong-files").hidden, compared = new Set(answers.filter((a) => shownIds.includes(pictureLabels.choiceOf(a.id))).flatMap((a) => a.pictures.map((p) => p.media)));
    const ends = [...(asList && judged ? [modelChoice(answers)] : []), ...(judged ? [filterChoice()] : [])];
    const count = files.length === strip.files.length ? `${number(files.length)} ${files.length === 1 ? "file" : "files"}` : `${number(files.length)} of ${number(strip.files.length)} files`;
    const head = heading("pictures", count, ends);
    if (!files.length) return [head, make("p", "empty quiet", strip.files.length ? "No picture fits." : "No files here yet.")];
    if (!asList) return [head, cardGrid(rows.map((row) => card(row, row.id, judged ? signs(row.id, compared.has(row.id)) : [], row.id === open)))];
    const order = sort.pictures, chosen = answers.find((a) => a.id === model);
    const columns = [...(chosen && chosen.total ? PICTURE_COLUMNS : PICTURE_COLUMNS.slice(0, 1)), ...(rows.some((r) => r.labels) ? [["labels", "Wrong labels"]] : [])];
    const sorted = order ? overviewRows.sorted(rows, order.key, order.down) : overviewRows.worstFirst(rows);
    return [head, list("pictures", columns, sorted, (row) => row.id, (row, key) => (row[key] === null ? "–" : number(row[key])), open)];
  }

  /** The strip's signs for a picture in words: what the shown models miss and find wrongly, or that they are right. */
  function signs(id, compared) {
    const wrong = strip.wrong.get(id);
    if (!wrong) return [make("span", "small quiet", compared ? "No mistake" : "Not compared")];
    const line = make("span", "over-signs num small");
    const sign = (name, text) => { const part = make("span"); part.append(make("i", name), text); return part; };
    line.append(...(wrong.missed ? [sign("flag-missed", `${number(wrong.missed)} missed`)] : []), ...(wrong.wrong ? [sign("flag-wrong", `${number(wrong.wrong)} false`)] : []),
      ...(wrong.labels ? [sign("flag-wrong", "wrong label")] : []));
    return [line];
  }

  function cardGrid(cards) {
    const grid = make("div", "over-grid");
    grid.append(...cards);
    return grid;
  }

  function drawProjects() {
    const rows = overviewRows.projects(state.projects, localStorage.getItem(overviewRows.OPENED)), order = sort.projects || { key: "opened", down: true };
    const sorted = overviewRows.sorted(rows, order.key, order.down), models = (n) => `${number(n)} ${n === 1 ? "model" : "models"}`;
    const head = heading("projects", `${number(rows.length)} ${rows.length === 1 ? "project" : "projects"}`, []);
    if (viewOf("projects") !== "list") return [head, cardGrid(sorted.map((row) => card(row, row.cover, [make("span", "small quiet num", `${row.held} · ${models(row.models)}`)], row.id === state.project)))];
    const words = { files: (row) => row.held, models: (row) => number(row.models), kinds: (row) => row.kinds || "–", opened: (row) => (row.opened ? new Date(row.opened).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "–") };
    return [head, list("projects", PROJECT_COLUMNS, sorted, (row) => row.cover, (row, key) => words[key](row), state.project)];
  }

  function draw() {
    const where = place();
    if (where) page.replaceChildren(...(where === "pictures" ? drawPictures() : drawProjects()));
  }

  /** Draw again when the files, the ticks or the scores changed and an overview is on screen; the place on the page stays. */
  function refresh() {
    if (!place()) return;
    const at = page.scrollTop;
    draw();
    page.scrollTop = at;
  }

  page.addEventListener("click", (event) => {
    const held = event.target.closest("[data-id]");
    if (!held || event.target.closest("thead")) return;
    const id = held.dataset.id, projects = place() === "projects";
    showView("pictures");
    if (projects && id !== state.project) openProject(id).catch(fail);
    else if (!projects && !(state.file && state.file.id === id)) { strip.mark(id); openFile(id).catch(fail); }
  });

  return { refresh, remember };
})();
