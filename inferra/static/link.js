// The address that opens the page on one project, /?project=<id>, and on the stored answers of one run in it,
// /?project=<id>&answers=<model id> (docs/export-contract.md, section 8): which project and which answers the page
// opens, the message for one it does not have, and the address once both are read.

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
    return url.pathname + url.search + url.hash;
  }

  return { ID_SHOWN, asked, askedAnswers, answersFor, choose, missing, missingAnswers, tidied };
})();

if (typeof module !== "undefined") module.exports = link; // for the tests, which run in Node
