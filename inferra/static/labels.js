// Labels for the whole picture on the page: the pane choice that shows a model's stored answers, a picture's labels
// as the rows of a results card, and the texts and lists of the results window across a project's pictures.
// Kept free of the page so it can be tested on its own in Node.

const pictureLabels = (() => {
  const PREFIX = "answers:"; // a stored-answers choice is "answers:<set id>"; a model id never holds ":"
  const SET_PLAIN = "marks", SET_PREFIX = "marks:"; // the choices of a human annotation set (sets.js)
  const GRID_MAX = 30; // classes up to which the table of reference against answered classes is drawn

  /** A number as the rest of the page writes it: 3,431 rather than 3431. */
  const number = (n) => n.toLocaleString("en-GB");
  const plural = (n, one, many) => `${number(n)} ${n === 1 ? one : many}`;
  /** An object's own entry for a name, or undefined: a label called "constructor" or "toString" is a name like any other. */
  const own = (object, name) => (object && Object.prototype.hasOwnProperty.call(object, name) ? object[name] : undefined);

  /** The pane choice that shows one model's stored answers. */
  const choiceOf = (id) => PREFIX + id;

  /** Whether a pane choice shows a model's stored answers. */
  const isAnswersChoice = (value) => typeof value === "string" && value.startsWith(PREFIX);

  /** Whether a pane choice shows what is on file, a human set or stored answers, so that Run runs nothing for it. */
  const showsFile = (value) => isAnswersChoice(value)
    || (typeof value === "string" && (value === SET_PLAIN || value.startsWith(SET_PREFIX)));

  /** The stored answers a choice names, among a project's or a file's; null when it names none of them. */
  function answersOf(value, stored) {
    if (!isAnswersChoice(value)) return null;
    const id = value.slice(PREFIX.length);
    return (stored || []).find((s) => s.id === id) || null;
  }

  /** A confidence from 0 to 1 as a whole percentage; "" when there is none. */
  function percent(score) {
    if (typeof score !== "number") return "";
    const whole = Math.round(score * 100);
    if (whole === 0 && score > 0) return "under 1%";
    if (whole === 100 && score < 1) return "over 99%";
    return `${whole}%`;
  }

  /** One label as a card row; reference and correct are null without a verdict. */
  const row = (name, label, reference, correct) => ({
    name, cls: label.cls, score: typeof label.score === "number" ? label.score : null,
    scores: Object.entries(label.scores || {}).sort((a, b) => b[1] - a[1]), reference, correct,
  });

  /** Stored labels as card rows, each with the reference label of the same name when the set has one. */
  function rows(labels, reference) {
    return Object.entries(labels || {}).map(([name, label]) => {
      const truth = own(reference, name) ? own(reference, name).cls : null;
      return row(name, label, truth, truth === null ? null : truth === label.cls);
    });
  }

  /** A live run's labels as card rows, with the server's verdicts against one set (null: no set). */
  function resultRows(result, set) {
    const verdicts = (set && result.scores && result.scores[set.id] && result.scores[set.id].labels) || {};
    return Object.entries(result.labels || {}).map(([name, label]) => {
      const found = own(verdicts, name) || {};
      return row(name, label, found.reference === undefined ? null : found.reference, found.correct === undefined ? null : found.correct);
    });
  }

  /** What a row says about its answer against a set's label; whole is false for a run on a part of the picture. */
  function verdictText(found, setLabel, whole = true) {
    if (!whole) return "For the drawn region, so not compared with the picture's label";
    if (!setLabel) return "No human annotations to compare with";
    if (found.correct === true) return `Correct, as ${setLabel} says`;
    if (found.correct === false) return `Wrong: ${setLabel} says ${found.reference}`;
    return `${setLabel} has no label for this picture`;
  }

  /** The sign beside a label in a pane's head, {text, cls}: right, or what people said instead; null when nothing was compared. */
  function verdictSign(found, whole = true) {
    if (!whole || found.correct === null) return null;
    return found.correct ? { text: "right", cls: "right-mark" } : { text: `annotated ${found.reference}`, cls: "wrong-mark" };
  }

  /** The results window's headline. */
  const headline = (table) => (table.compared ? `${number(table.correct)} of ${number(table.compared)} correct` : "Nothing to compare");

  /** The accuracy with its 95% interval and the macro F1; "" when nothing was compared. */
  function accuracyText(table) {
    if (!table.compared) return "";
    const [low, high] = table.interval;
    return `Accuracy ${table.accuracy.toFixed(3)} (95% interval ${low.toFixed(3)} to ${high.toFixed(3)}), macro F1 ${table.macro_f1.toFixed(3)}`;
  }

  /** How far the answers of a label whose classes are in order are off; "" for any other label. */
  function stepsText(table) {
    const found = table.ordered;
    if (!found) return "";
    const kappa = found.kappa === null ? "" : `, weighted kappa ${found.kappa.toFixed(3)}`;
    return `${percent(found.within_one)} right or one step off (${number(found.one_off)} one step, ${number(found.further)} further)${kappa}`;
  }

  /** How many of the project's pictures the numbers cover, and how many lack a reference or an answer. word names
   * what the reference holds. A table of points counts its pictures with both under with_both, any other under compared. */
  function coverText(table, word = "label") {
    const both = table.with_both === undefined ? table.compared : table.with_both;
    const parts = [both
      ? `${number(both)} of this project's ${plural(table.pictures, "picture", "pictures")} have a reference ${word} and an answer.`
      : `None of this project's ${plural(table.pictures, "picture", "pictures")} has both a reference ${word} and an answer.`];
    const unlabelled = table.pictures - table.with_reference, unanswered = table.pictures - table.with_answer;
    if (unlabelled) parts.push(`${number(unlabelled)} ${unlabelled === 1 ? "has" : "have"} no reference ${word}.`);
    if (unanswered) parts.push(`${number(unanswered)} ${unanswered === 1 ? "has" : "have"} no stored answer.`);
    return parts.join(" ");
  }

  /** The pictures the window lists: those of one cell {reference, answer}, or the wrong answers when cell is null. */
  const pictures = (table, cell) => table.rows.filter((r) => (cell
    ? r.reference === cell.reference && r.answer === cell.answer && r.correct !== null : r.correct === false));

  /** The heading over the listed pictures. */
  function listTitle(table, cell) {
    const count = pictures(table, cell).length;
    if (!cell) return `${plural(count, "wrong answer", "wrong answers")}, the most confident first`;
    return `${plural(count, "picture", "pictures")}: the reference says ${cell.reference}, the model answered ${cell.answer}`;
  }

  /** One listed picture's answer and reference. */
  const pictureLine = (r) => `answered ${r.answer}${typeof r.score === "number" ? ` (${percent(r.score)})` : ""}, reference ${r.reference}`;

  /** Whether the table of reference against answered classes is small enough to draw. */
  const drawsGrid = (table) => table.classes.length > 0 && table.classes.length <= GRID_MAX;

  /** The sets of stored answers with the names to show: just the model's, because the page says elsewhere that they are
   * stored answers. Beside models that can run here the full names stay, so that the two cannot be mixed up. */
  const named = (stored, besideModels) => (besideModels ? stored : stored.map((s) => ({ ...s, label: s.label.replace(/ \(stored answers\)$/, "") })));

  return { named, choiceOf, isAnswersChoice, showsFile, answersOf, percent, rows, resultRows, verdictText, verdictSign,
    headline, accuracyText, stepsText, coverText, pictures, listTitle, pictureLine, drawsGrid };
})();

if (typeof module !== "undefined") module.exports = pictureLabels; // for the tests, which run in Node
