// What a pane's own list offers, and which choices new panes take: the pure part of static/line-up.js, so that it can be
// tested in Node without a page.

const paneMenu = (() => {
  /**
   * The list in a pane's head, in groups: [{label, options: [{value, text, title, disabled}]}]; empty groups are left out.
   * models: the project's models; fileSets: the open file's human annotation sets; stored: the project's stored answers.
   */
  function groups(models, fileSets, stored) {
    return [
      { label: "Human annotations", options: fileSets.map((s) => ({ value: humanSets.choiceOf(s.id), text: s.label, title: "", disabled: false })) },
      { label: "Stored answers", options: stored.map((a) => ({ value: pictureLabels.choiceOf(a.id), text: a.label,
        title: `What the run of ${a.model} saved for these pictures. Nothing is run.`, disabled: false })) },
      { label: "Models", options: models.map((m) => ({ value: m.id, text: modelLabel(m), disabled: !m.available,
        title: (m.available ? m.description : m.error) || "" })) },
    ].filter((group) => group.options.length);
  }

  /** The choices that count more panes take: those offered that no pane shows yet, in their order. */
  const next = (offered, shown, count) => offered.filter((id) => !shown.includes(id)).slice(0, Math.max(0, count));

  /** How many panes can stand beside each other: one for each thing to show, at least 1 and at most most. */
  const most = (offered, shown, limit) => Math.min(limit, Math.max(1, new Set([...offered, ...shown]).size));

  const ROWS_AT_FIRST = { 2: 1, 3: 1, 4: 2 }; // four panes stand two by two, where each is larger than in one line

  /** The rows kept in this browser by number of panes, {"3": 2}; {} when nothing usable is kept. */
  function keptRows(kept) {
    try {
      const rows = JSON.parse(kept);
      return rows && typeof rows === "object" && !Array.isArray(rows) ? rows : {};
    } catch {
      return {};
    }
  }

  /** In how many rows this many panes stand: as chosen before for this number, or as at first. One pane has one row. */
  const rowsFor = (kept, count) => (count < 2 ? 1 : [1, 2].includes(keptRows(kept)[count]) ? keptRows(kept)[count] : ROWS_AT_FIRST[count] || 1);

  /** What to keep once this many panes stand in so many rows. */
  const withRows = (kept, count, rows) => JSON.stringify({ ...keptRows(kept), [count]: rows });

  return { groups, next, most, rowsFor, withRows };
})();

if (typeof module !== "undefined") module.exports = paneMenu; // for the tests, which run in Node
