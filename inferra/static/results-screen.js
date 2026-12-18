// The results screen: one model's stored answers against a human set across the pictures of the open project. Objects come
// first (object-results.js), then a card for each other output, such as a label or a number (result-views.js). The models
// stand in the side panel, and a click on a picture opens it.

const resultsScreen = (() => {
  const LIST_MAX = 60; // pictures listed in a card at once; the rest are counted
  let chosen = null; // the id of the stored answers on screen
  let drawn = 0; // which drawing is the latest; an older one's tables are dropped
  let wanted = null; // the output a pane's button asked for, which is scrolled to

  const page = () => $("results");
  const onScreen = () => document.body.dataset.view === "results";
  const answers = () => projectAnswers();

  function openPicture(media) {
    showView("pictures");
    const choice = pictureLabels.choiceOf(chosen);
    if (!shownPanes().some((p) => p.shown === choice)) {
      const last = shownPanes().filter((p) => !humanSets.isSetChoice(p.shown)).pop() || panes[0]; // with every pane taken, the last model makes room
      if (state.layout < MAX_PANES) toggleChoice(choice); else choosePane(last, choice);
    }
    openFile(media).catch(fail);
  }

  function choose(id) {
    chosen = id;
    draw();
    page().scrollTop = 0;
  }

  /** The models with stored answers in the side panel, the chosen one marked with the golden dot. */
  function drawModels() {
    const rows = answers().map((a) => {
      const row = make("button", "choice one"), score = choices.scoreOf(state.scores, a.id);
      row.type = "button";
      if (a.id === chosen) row.setAttribute("aria-current", "true");
      row.append(make("span", "choice-name", a.label), ...(a.id === chosen ? [make("i", "gold")] : []), make("span", "choice-score num", score));
      row.addEventListener("click", () => choose(a.id));
      return row;
    });
    $("result-models").replaceChildren(...(rows.length ? rows : [make("p", "small quiet", "No model has stored answers here.")]));
    $("result-score-name").textContent = $("score-name").textContent;
  }

  /** One listed picture of an output: its thumbnail, its name and its answer. */
  function pictureItem(found, line) {
    const item = make("li"), button = make("button", "rw-picture"), image = make("img"), text = make("span", "rw-picture-text");
    button.type = "button";
    image.loading = "lazy";
    image.alt = "";
    image.src = `/api/media/${encodeURIComponent(found.media)}/thumbnail`;
    text.append(make("span", "rw-picture-name", found.name), make("span", "small quiet num", line(found)));
    button.append(image, text);
    button.addEventListener("click", () => openPicture(found.media));
    item.append(button);
    return item;
  }

  /** The card of one output from the server's table; a click on a cell of its table lists that cell's pictures. */
  function outputCard(view, shown) {
    const box = make("section", "card w12 output");
    let cell = null;
    const fill = () => {
      const head = make("header"), listed = view.list(shown, cell), list = make("ul", "rw-list");
      head.append(make("h2", "", shown.output), make("p", "quiet small", `The ${view.word}, compared with ${shown.reference.label}. ${pictureLabels.coverText(shown, view.cover || view.word)}`));
      const parts = make("div", "rw-parts");
      parts.append(...view.parts(shown, cell, (picked) => { cell = picked; fill(); }).map((part) => {
        const scroll = make("div", part.matches("table") ? "rw-scroll" : "");
        scroll.append(part);
        return scroll;
      }));
      const title = make("div", "rw-list-head");
      title.append(make("h3", "", listed.title));
      if (listed.back) {
        const back = make("button", "btn", listed.back);
        back.type = "button";
        back.addEventListener("click", () => { cell = null; fill(); });
        title.append(back);
      }
      list.append(...listed.rows.slice(0, LIST_MAX).map((row) => pictureItem(row, listed.line)));
      const more = listed.rows.length > LIST_MAX ? [make("p", "small quiet", `and ${number(listed.rows.length - LIST_MAX)} more`)] : [];
      const names = make("div", "metric-names");
      names.append(...(view.metrics || []).map((key) => help.button(key)));
      box.replaceChildren(head, make("p", "rw-headline num", view.headline(shown)), make("p", "num", view.detail(shown)), names, parts, title, list, ...more);
    };
    fill();
    return box;
  }

  /** The cards of the chosen answers' outputs that have a table, in the order the answers declare them. */
  async function outputCards(found) {
    const asked = (found.outputs || []).filter((o) => resultViews.has(o.kind)), setId = panel.options().setId;
    return Promise.all(asked.map(async (output) => {
      const view = resultViews.get(output.kind);
      const query = new URLSearchParams({ answers: found.id, output: output.name, ...(setId ? { reference: setId } : {}) });
      try {
        const card = outputCard(view, await api(`/api/projects/${encodeURIComponent(state.project)}/${view.path}?${query}`));
        card.dataset.output = output.name;
        return card;
      } catch (error) {
        return objectResults.card("w12", output.name, error.message);
      }
    }));
  }

  /** The words over the cards: the model, and what its answers were compared with. */
  function title(found) {
    const box = make("div", "title"), scored = state.scores && state.scores.answers.find((a) => a.id === found.id);
    const held = scored ? `${number(scored.pictures.length)} ${scored.pictures.length === 1 ? "picture" : "pictures"}` : "these pictures";
    const left = scored && scored.missing ? ` ${number(scored.missing)} more with annotations have no stored answer.` : "";
    const apart = scored && scored.by_distance ? ` ${number(scored.by_distance)} of them were paired by distance, because a shape is missing or there are too many.` : "";
    const against = state.scores && state.scores.reference ? `, compared with ${state.scores.reference.label}` : "";
    box.append(make("h1", "", found.label), make("p", "quiet", `Stored answers for ${held}${against}.${left}${apart} These numbers cover the pictures of this project only.`));
    return box;
  }

  /** Draw the screen for the chosen answers. What is on screen stays until the new cards are there, so nothing jumps. */
  async function draw() {
    const mine = ++drawn;
    const found = answers().find((a) => a.id === chosen);
    drawModels();
    if (!found) {
      const empty = make("div", "title");
      empty.append(make("h1", "", "No results yet"), make("p", "quiet", "This project holds no stored answers of a model. Results of a run on the open picture stand in the head of its pane."));
      page().replaceChildren(empty);
      return;
    }
    const outputs = await outputCards(found);
    if (mine !== drawn) return;
    const grid = make("div", "grid"), scored = state.scores && state.scores.answers.find((a) => a.id === found.id);
    if (scored) grid.append(...objectResults.cards({ scores: state.scores, found: scored, byOverlap: panel.options().byOverlap, onOpen: openPicture, onChoose: choose }));
    grid.append(...outputs);
    if (!grid.children.length) grid.append(objectResults.card("w12", "Nothing to compare", "These stored answers or the human annotations hold nothing that can be compared across the pictures."));
    page().replaceChildren(title(found), grid);
    const asked = wanted && [...grid.children].find((c) => c.dataset.output === wanted);
    wanted = null;
    if (asked) asked.scrollIntoView({ block: "start" });
  }

  /** Draw again when the screen is open: another set, another rule, or the scores have come. */
  function refresh() {
    if (!onScreen()) return;
    if (!answers().some((a) => a.id === chosen)) {
      const inPane = shownPanes().map((p) => pictureLabels.answersOf(p.shown, answers())).find(Boolean);
      chosen = (inPane || answers()[0] || { id: null }).id;
    }
    draw().catch(fail);
  }

  /** Show one set of answers, at the output {name, kind} a pane's button asked for. */
  function open(answersId, output) {
    chosen = answersId;
    wanted = output ? output.name : null;
    showView("results");
  }

  /** Forget the chosen answers, for another project. */
  function forget() {
    chosen = null;
    refresh();
  }

  return { open, refresh, forget };
})();
