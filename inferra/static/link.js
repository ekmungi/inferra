// The address that opens the page on one project, /?project=<id>, and on the stored answers of one run in it,
// /?project=<id>&answers=<model id>, or with one model ready for a picture of your own, /?project=<id>&model=<model id>
// (docs/export-contract.md, section 8): what the page opens, the message for what it does not have, and the address
// once all is read.

const link = (() => {
  const ID_SHOWN = 80; // characters of an unknown id the message shows

  /** The project id the address's query asks for, or null when it names none or an empty one. */
  function asked(search) {
    const value = new URLSearchParams(search).get("project");
    return value ? value : null;
  }

  /** The id of the model whose stored answers the address asks for, in lowercase as Inferra keeps it, or null. It
   *  counts only beside a project, because the remembered project may hold another run of that name. */
  function askedAnswers(search) {
    const value = new URLSearchParams(search).get("answers");
    return value && asked(search) !== null ? value.toLowerCase() : null;
  }

  /** The id of the model the address asks to open with, in lowercase, or null. It counts only beside a project, and not
   *  beside a run, whose stored answers come first. */
  function askedModel(search) {
    const value = new URLSearchParams(search).get("model");
    return value && asked(search) !== null && askedAnswers(search) === null ? value.toLowerCase() : null;
  }

  /** What to say above the panes for an asked model, and whether it can be opened: {ready, text}. offered holds the
   *  project's models. */
  function modelState(offered, id) {
    const model = offered.find((m) => m.id === id);
    if (!model) return { ready: false, text: `This project does not offer the model "${shortened(id)}", or its folder is missing.` };
    if (!model.available) return { ready: false, text: `The model "${shortened(id)}" cannot run: ${model.error || "Inferra cannot read it."}` };
    return { ready: true, text: `Add your own picture below, then press its run button to see what ${model.name || id} finds.` };
  }

  /** The asked run's entry among a project's stored answers ({id, model}); null when none is asked or held. */
  const answersFor = (stored, model) => (model === null ? null : (stored || []).find((s) => s.model === model) || null);

  /** The message for an asked run whose stored answers the project does not hold; "" otherwise. */
  function missingAnswers(stored, model) {
    if (model === null || answersFor(stored, model)) return "";
    return `This project holds no stored answers of "${shortened(model)}". The panes show other results.`;
  }

  /** The id of the project to open: the asked one when listed, else the remembered one when listed, else the
   *  first; null when there is no project. */
  function choose(projects, askedId, remembered) {
    const listed = (id) => id !== null && projects.some((p) => p.id === id);
    if (listed(askedId)) return askedId;
    if (listed(remembered)) return remembered;
    return projects.length ? projects[0].id : null;
  }

  /** The id cut to ID_SHOWN characters, the last of them "…" when it was cut, never splitting a character pair. */
  function shortened(id) {
    const characters = Array.from(id);
    return characters.length > ID_SHOWN ? characters.slice(0, ID_SHOWN - 1).join("") + "…" : id;
  }

  /** The message for an asked id that no listed project has; "" when the id is listed or none was asked. */
  function missing(projects, askedId) {
    if (askedId === null || projects.some((p) => p.id === askedId)) return "";
    return `Inferra has no project with the id "${shortened(askedId)}". It may be in another data folder, or it was closed.`;
  }

  /** The address without its project query and its run, keeping its path, its other queries and its fragment. */
  function tidied(href) {
    const url = new URL(href);
    url.searchParams.delete("project");
    url.searchParams.delete("answers");
    url.searchParams.delete("model");
    return url.pathname + url.search + url.hash;
  }

  return { ID_SHOWN, asked, askedAnswers, askedModel, answersFor, choose, missing, missingAnswers, modelState, tidied };
})();

if (typeof module !== "undefined") module.exports = link; // for the tests, which run in Node
