// The results window: one output of a model's stored answers against a human set, across the pictures of the open
// project. It shows the headline number, the table or plot of the output's kind (result-views.js), and the pictures
// behind it, the worst first. A picture opens it.

const resultsWindow = (() => {
  const LIST_MAX = 200; // pictures listed at once; the rest are counted
  let view = null; // how the output's kind is shown
  let shown = null; // the table on screen, as the server gave it
  let cell = null; // the part of the table or plot whose pictures are listed; null lists the worst

  /** One listed picture: its thumbnail, its name and its answer; a click opens it behind the closed window. */
  function pictureItem(found, line) {
    const item = make("li");
    const button = make("button", "rw-picture");
    button.type = "button";
    const image = make("img");
    image.src = `/api/media/${encodeURIComponent(found.media)}/thumbnail`;
    image.alt = "";
    image.loading = "lazy";
    const text = make("span", "rw-picture-text");
    text.append(make("span", "rw-picture-name", found.name), make("span", "small muted num", line(found)));
    button.append(image, text);
    button.addEventListener("click", () => { $("results-window").close(); openFile(found.media).catch(fail); });
    item.append(button);
    return item;
  }

  function draw() {
    $("rw-what").textContent = `${shown.answers.label}, the ${view.word} "${shown.output}", compared with ${shown.reference.label}.`;
    $("rw-headline").textContent = view.headline(shown);
    $("rw-detail").textContent = view.detail(shown);
    $("rw-cover").textContent = `${pictureLabels.coverText(shown, view.cover || view.word)} These numbers cover the pictures of this project only.`;
    $("rw-parts").replaceChildren(...view.parts(shown, cell, (chosen) => { cell = chosen; draw(); }).map((part) => {
      const box = make("div", part.matches("table") ? "rw-scroll" : "");
      box.append(part);
      return box;
    }));
    const listed = view.list(shown, cell);
    $("rw-list-title").textContent = listed.title;
    $("rw-back").hidden = !listed.back;
    $("rw-back").textContent = listed.back;
    $("rw-list").replaceChildren(...listed.rows.slice(0, LIST_MAX).map((row) => pictureItem(row, listed.line)));
    $("rw-more").textContent = listed.rows.length > LIST_MAX ? `and ${number(listed.rows.length - LIST_MAX)} more` : "";
  }

  /**
   * Ask the server for the table of one output, {name, kind}, and show the window. setId may be null: the server
   * takes the project's first human set.
   */
  async function open(project, answersId, setId, output) {
    const asked = resultViews.get(output.kind);
    const query = new URLSearchParams({ answers: answersId, output: output.name, ...(setId ? { reference: setId } : {}) });
    try {
      shown = await api(`/api/projects/${encodeURIComponent(project)}/${asked.path}?${query}`);
    } catch (error) {
      setError(error.message);
      return;
    }
    view = asked;
    cell = null;
    draw();
    if (!$("results-window").open) $("results-window").showModal();
  }

  $("rw-close").addEventListener("click", () => $("results-window").close());
  $("rw-back").addEventListener("click", () => { cell = null; draw(); });
  return { open };
})();
