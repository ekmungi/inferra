// The ticks of the side panel: each human annotation set, each model's stored answers and each model of the project. The
// ticked ones stand beside each other in the panes, in the order they were ticked, up to MAX_PANES.

const choices = (() => {
  /** One row: a tick, the name, a number at the right, and why it cannot be chosen when off. */
  function row(choice, ticked, full, onToggle) {
    const button = make("button", `choice${choice.off ? " off" : ""}`);
    button.type = "button";
    button.dataset.choice = choice.id;
    button.disabled = !!choice.off;
    button.title = choice.off || (full && !ticked ? `${MAX_PANES} panes are shown. Untick one first.` : choice.title || "");
    button.setAttribute("aria-pressed", String(ticked));
    const tick = make("i", "box");
    tick.innerHTML = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3.500 8.500l3 3 6-7"/></svg>';
    const names = make("span", "choice-text");
    names.append(make("span", "choice-name", choice.name));
    if (choice.line) names.append(make("span", "choice-line", choice.line));
    button.append(tick, names, make("span", "choice-score num", choice.score || ""));
    button.addEventListener("click", () => onToggle(choice.id));
    return button;
  }

  /** Fill a list with rows, keeping the keyboard's place; empty says what to do when there is nothing to choose. */
  function fill(list, rows, shown, empty, onToggle) {
    const focused = list.contains(document.activeElement) ? document.activeElement.dataset.choice : null;
    const full = shown.length >= MAX_PANES;
    list.replaceChildren(...(rows.length ? rows.map((r) => row(r, shown.includes(r.id), full, onToggle)) : [make("p", "small quiet", empty)]));
    if (focused) [...list.children].find((b) => b.dataset.choice === focused)?.focus();
  }

  /** The F1 score of a set of stored answers over the project's pictures; "" before it is known or without objects. */
  function scoreOf(scores, answersId) {
    const found = scores && scores.answers.find((a) => a.id === answersId);
    return found && found.total && found.total.f1 !== null ? found.total.f1.toFixed(4) : "";
  }

  /**
   * Draw both lists. project: the open project or {}; models: its models; file: the open file's details or null;
   * scores: the answer of object-scores or null; shown: the choices in the panes; onToggle(choice id).
   */
  function show({ project, models, file, scores, shown, onToggle }) {
    const stored = (project.answers || []).map((a) => ({ id: pictureLabels.choiceOf(a.id), name: a.label, score: scoreOf(scores, a.id),
      title: `What the run of ${a.model} saved for these pictures` }));
    const runnable = models.map((m) => ({ id: m.id, name: modelLabel(m), off: m.available ? "" : m.error || "This model cannot run here.", title: m.description }));
    fill($("model-list"), [...stored, ...runnable], shown, "No models yet. Add a model folder with the plus sign.", onToggle);
    $("score-name").textContent = stored.some((r) => r.score) ? "F1 score" : "";
    const counted = file && file.kind !== "video"; // a video has no annotation sets
    const sets = (project.sets || []).map((s) => {
      const held = counted ? file.sets.find((f) => f.id === s.id) : null;
      return { id: humanSets.choiceOf(s.id), name: s.label, off: counted && !held ? "This set holds nothing for the open picture." : "",
        line: humanSets.setLine(s, counted ? (held ? held.marks.length : 0) : null, held ? held.labels : null) };
    });
    fill($("set-list"), sets, shown, "None yet. Add them in Project settings, part 2.", onToggle);
  }

  return { show, scoreOf };
})();
