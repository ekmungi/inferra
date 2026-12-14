// A picture's human annotation sets on the page: one entry per set in each pane's list, the set the models'
// panes show and score against (chosen per project and kept in this browser), the line that describes a set,
// and a run's result scored against one set. Kept free of the page so it can be tested on its own in Node.

const humanSets = (() => {
  const PLAIN = "marks"; // the choice a project's layout.json names for the human annotations: the file's first set
  const PREFIX = "marks:"; // a set's choice is "marks:<set id>"; a model id never holds ":", so the two never meet
  const DEFAULT_LABEL = "Human annotations"; // the label of the set an import makes when no label is given
  const STORE = "inferra.sets"; // {project id: set id}: the set chosen for each project's models' panes
  const SHAPE_TEXT = { points: "Points", boxes: "Boxes", outlines: "Outlines", mixed: "A mix of points, boxes and outlines" };
  const FORMAT_TEXT = { csv: "made from CSV", coco: "made from COCO", geojson: "made from GeoJSON", masks: "made from instance masks" };

  /** A number as the rest of the page writes it: 3,431 rather than 3431. */
  const number = (n) => n.toLocaleString("en-GB");

  /** The pane choice that shows one set. */
  const choiceOf = (id) => PREFIX + id;

  /** Whether a pane choice shows human annotations rather than a model. */
  const isSetChoice = (value) => typeof value === "string" && (value === PLAIN || value.startsWith(PREFIX));

  /** The file's set a choice shows, or null: the plain choice means the first set. */
  function setOfChoice(value, fileSets) {
    if (!isSetChoice(value)) return null;
    if (value === PLAIN) return fileSets[0] || null;
    const id = value.slice(PREFIX.length);
    return fileSets.find((s) => s.id === id) || null;
  }

  /** Whether a set carries the default label, in any capitals, so naming it twice would say nothing more. */
  const isDefault = (set) => String(set.label).toLowerCase() === DEFAULT_LABEL.toLowerCase();

  /** A pane list's entries for the file's sets: today's wording for one set, the label added for more, except
   * for the set with the default label, which keeps the plain wording. */
  function paneOptions(fileSets) {
    if (!fileSets.length) return [{ value: PLAIN, text: "Human annotations (none for this file)", disabled: true }];
    return fileSets.map((s) => ({
      value: choiceOf(s.id),
      text: fileSets.length === 1 || isDefault(s) ? DEFAULT_LABEL : `${DEFAULT_LABEL}: ${s.label}`,
      title: `The human annotations of this file in the set "${s.label}"`,
    }));
  }

  /** The choice a pane that wants a set shows for this file: its own set, else the file's first; null when the file has none. */
  function usableChoice(wanted, fileSets) {
    if (!isSetChoice(wanted) || !fileSets.length) return null;
    return choiceOf((setOfChoice(wanted, fileSets) || fileSets[0]).id);
  }

  /** The kept choices from what the browser stored: {project id: set id}, or nothing when it is damaged. */
  function readStore(text) {
    try {
      const kept = JSON.parse(text);
      if (!kept || typeof kept !== "object" || Array.isArray(kept)) return {};
      return Object.fromEntries(Object.entries(kept).filter(([, id]) => typeof id === "string"));
    } catch {
      return {};
    }
  }

  /** The set chosen for a project: the kept one while the project still has it, else its first set, else null. */
  function chosenSet(projectId, projectSets, stored) {
    const kept = stored[projectId];
    if (projectSets.some((s) => s.id === kept)) return kept;
    return projectSets.length ? projectSets[0].id : null;
  }

  /** The kept choices with one project's set changed; the stored object is not changed. */
  const remember = (stored, projectId, setId) => ({ ...stored, [projectId]: setId });

  /** The file's set the models' panes show: the chosen one when the file is in it, else the file's first, else null. */
  const shownSet = (setId, fileSets) => fileSets.find((s) => s.id === setId) || fileSets[0] || null;

  const KIND_TEXT = { number: "Number", areas: "Areas", heat: "Heat map", landmarks: "Landmarks" }; // outputs beside labels

  /**
   * A project set's line: its shape, where it came from, and its count on the open picture (null: no count). A
   * set that declares labels for the whole picture names them first, with the open picture's labels (labels: the
   * picture's labels in the set by output name), then names its other outputs, and says nothing of objects when it
   * holds none.
   */
  function setLine(set, count, labels) {
    const made = FORMAT_TEXT[set.format];
    const kind = (SHAPE_TEXT[set.shape] || SHAPE_TEXT.points) + (made ? `, ${made}` : "");
    const counted = !(count === null || count === undefined);
    const objects = counted ? `${kind} · ${count ? number(count) : "none"} on this picture` : kind;
    const names = (set.outputs || []).filter((o) => o.kind === "label").map((o) => o.name);
    const others = (set.outputs || []).filter((o) => KIND_TEXT[o.kind]).map((o) => `${KIND_TEXT[o.kind]} "${o.name}"`);
    if (!names.length && !others.length) return objects;
    const has = (n) => !!labels && Object.prototype.hasOwnProperty.call(labels, n); // "constructor" is a name like any other
    const given = names.filter(has).map((n) => (names.length === 1 ? labels[n].cls : `${n}: ${labels[n].cls}`));
    const label = (names.length === 1 ? `Label "${names[0]}"` : `Labels ${names.join(", ")}`)
      + (counted ? ` · ${given.length ? given.join(", ") : "none"} on this picture` : "");
    return [...(names.length ? [label] : []), ...others, ...(count || (set.classes || []).length ? [objects] : [])].join("; ");
  }

  /**
   * A run's result compared with one set: {score: {rows, by_class, distance, rule, share, noOverlap}, objects,
   * marks}, where objects and marks (the set's marks inside the region) carry "paired". byOverlap asks for the
   * comparison by how much the shapes overlap: rule is then "overlap" and share the overlap that pairs. When
   * that comparison was not made, the comparison by distance is given, and noOverlap says why: "shapes" when a
   * find or an annotation here has no shape, "many" when there are too many shapes to compare; "" otherwise.
   * null when the result was not scored against the set. Neither the result nor the set is changed.
   */
  function scoreFor(result, set, byOverlap = false) {
    const scored = set && result.scores && result.scores[set.id];
    if (!scored) return null;
    const used = byOverlap && scored.overlap ? scored.overlap : scored;
    return {
      score: { rows: used.rows, by_class: used.by_class, distance: scored.distance, rule: used === scored ? "distance" : "overlap",
        share: used === scored ? null : used.share, noOverlap: byOverlap && !scored.overlap ? scored.no_overlap || "shapes" : "" },
      objects: result.objects.map((o, i) => ({ ...o, paired: !!used.paired[i] })),
      marks: scored.in_region.map((index, k) => ({ ...set.marks[index], paired: !!used.mark_paired[k] })),
    };
  }

  return { STORE, choiceOf, isSetChoice, setOfChoice, paneOptions, usableChoice, readStore, chosenSet, remember,
    shownSet, setLine, scoreFor };
})();

if (typeof module !== "undefined") module.exports = humanSets; // for the tests, which run in Node
