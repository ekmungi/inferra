// What the overviews of the pictures and of the projects show: one row for each picture with a model's mistakes, one for
// each project, their order, and the choice between cards and a list. overview.js draws them.

const overviewRows = (() => {
  const STORE = "inferra.views"; // {pictures: "cards" or "list", projects: ...}: the view chosen for each overview
  const OPENED = "inferra.opened"; // {project id: ISO time}: when each project was last opened in this browser
  const VIEWS = ["cards", "list"];
  const KIND_WORDS = { label: "Label", number: "Number", areas: "Areas", heat: "Heat map", landmarks: "Landmarks" };

  /** A stored object, or {} when nothing usable is kept. */
  function stored(text) {
    try {
      const value = JSON.parse(text || "{}");
      return value && typeof value === "object" && !Array.isArray(value) ? value : {};
    } catch {
      return {}; // a damaged entry counts as no choice
    }
  }

  /** The view of one overview from what the browser kept; cards until a person chooses. */
  const viewOf = (text, place) => (VIEWS.includes(stored(text)[place]) ? stored(text)[place] : VIEWS[0]);

  /** What the browser keeps once a view was chosen for a place, or a time for a project. */
  const withEntry = (text, key, value) => JSON.stringify({ ...stored(text), [key]: value });

  /**
   * One row for each picture: {id, name, marked, found, missed, wrong, labels}. answers is one model's entry of
   * object-scores, or null; the numbers of a picture it does not hold are null, which is not the same as no mistake.
   */
  function pictures(files, answers) {
    const held = new Map((answers ? answers.pictures : []).map((p) => [p.media, p]));
    return files.map((file) => {
      const scored = held.get(file.id);
      const numbers = scored ? { marked: scored.marked, found: scored.found, ...pictureList.mistakesIn(scored) }
        : { marked: null, found: null, missed: null, wrong: null, labels: null };
      return { id: file.id, name: file.name.replace(/^.*\//, ""), kind: file.kind, ...numbers };
    });
  }

  /** The rows with the most mistakes first; pictures without a comparison come last, and equal ones keep their order. */
  function worstFirst(rows) {
    const mistakes = (row) => (row.missed === null ? -1 : row.missed + row.wrong + row.labels);
    return [...rows].sort((a, b) => mistakes(b) - mistakes(a));
  }

  /** The rows by one column, up or down. A missing value always comes last, and names sort as people count: 2 before 10. */
  function sorted(rows, key, down) {
    const missing = (value) => value === null || value === undefined || value === "";
    return [...rows].sort((a, b) => {
      if (missing(a[key]) || missing(b[key])) return Number(missing(a[key])) - Number(missing(b[key]));
      const order = typeof a[key] === "string" ? a[key].localeCompare(b[key], undefined, { numeric: true, sensitivity: "base" }) : a[key] - b[key];
      return down ? -order : order;
    });
  }

  /** The kinds of results a project holds, in words: "Objects, Label"; "" when it holds neither annotations nor answers. */
  function kindsOf(project) {
    const held = [...(project.sets || []), ...(project.answers || [])];
    const outputs = held.flatMap((entry) => (entry.outputs || []).map((o) => KIND_WORDS[o.kind]));
    const objects = held.some((entry) => (entry.classes || []).length || !(entry.outputs || []).length) ? ["Objects"] : [];
    return [...new Set([...objects, ...outputs.filter(Boolean)])].join(", ");
  }

  /** Whether a project's annotations or answers hold objects; true while it has neither, because some may come. */
  const holdsObjects = (project) => !kindsOf(project) || kindsOf(project).split(", ").includes("Objects");

  /** What files a project holds, in words: "60 pictures", "1 picture, 1 video"; "no pictures yet" for an empty one. */
  function heldText(project) {
    const kinds = project.kinds || {};
    const parts = ["picture", "slide", "video"].filter((kind) => kinds[kind]).map((kind) => `${number(kinds[kind])} ${kind}${kinds[kind] === 1 ? "" : "s"}`);
    return parts.join(", ") || "no pictures yet";
  }

  /** One row for each project: {id, name, files, held, models, kinds, opened, cover}. opened is an ISO time, or "" when this
   * browser has not opened it; cover is the id of the picture to show, or null. */
  function projects(list, openedText) {
    const times = stored(openedText);
    return list.map((p) => ({ id: p.id, name: p.name, note: p.note || "", files: p.files, held: heldText(p), kinds: kindsOf(p), opened: times[p.id] || "",
      models: new Set([...(p.models || []), ...(p.answers || []).map((a) => a.model)]).size, cover: p.cover || null }));
  }

  return { STORE, OPENED, viewOf, withEntry, pictures, worstFirst, sorted, kindsOf, holdsObjects, heldText, projects };
})();

if (typeof module !== "undefined") module.exports = overviewRows; // for the tests, which run in Node
