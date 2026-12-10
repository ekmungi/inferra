// Which badge a pane's bar shows for its model and the open file: the set the file belongs to for that model, read
// from the file's case file (docs/export-contract.md, section 2), with a colour class, an icon and a tooltip. The
// colour says how fair a test the file is: red not fair, amber partly fair, green fair, grey unknown.

const badge = (() => {
  // The wordings a case file may use, as inferra/library.py defines them; tests/test_badge_wordings.py checks both
  const SEEN = ["seen", "not seen", "may have been seen"];
  const USED_AS = ["training", "validation", "test", "training or validation"];

  // Line drawings on the 24 x 24 grid of the pane's buttons, one shape for each colour, so the badge can be read
  // without telling the colours apart. They are this file's own text, never text from a file or a model.
  const ICONS = {
    "seen-yes": '<circle cx="12" cy="12" r="8.5"/><path d="M8.8 8.8l6.4 6.4M15.2 8.8l-6.4 6.4"/>', // crossed circle
    "seen-maybe": '<path d="M12 3.8 21 19.6H3z"/><path d="M12 10v4.4M12 17.2v.3"/>', // warning triangle
    "seen-no": '<circle cx="12" cy="12" r="8.5"/><path d="M8.2 12.4l2.6 2.6 5-5.6"/>', // ticked circle
    "seen-unknown": '<circle cx="12" cy="12" r="8.5"/><path d="M9.7 9.6a2.4 2.4 0 1 1 3.4 2.2c-.7.4-1.1.9-1.1 1.7v.4M12 16.9v.3"/>', // question mark
  };

  // Each row of the badge: its colour class, its text and its tooltip
  const ROWS = {
    training: ["seen-yes", "Training set",
      "This model learned from this file, so its results here are not a fair test."],
    trainingOrValidation: ["seen-yes", "Training or validation set",
      "This model learned from this file or was chosen on it, so its results here are not a fair test."],
    validation: ["seen-maybe", "Validation set",
      "This file was used to choose when this model stopped training or which round was kept, so its results "
      + "here may be somewhat better than on new files."],
    test: ["seen-no", "Test set", "This model's run held this file out and used it only to measure the model."],
    heldOut: ["seen-no", "Held out from this model", "This model did not learn from this file and was not chosen on it."],
    unknown: ["seen-unknown", "Set unknown",
      "The case file does not say how this model's run used this file, so whether its results here are a fair "
      + "test is unknown."],
  };
  const BY_USED_AS = { training: "training", "training or validation": "trainingOrValidation", validation: "validation",
    test: "test" };
  const BY_SEEN = { seen: "trainingOrValidation", "not seen": "heldOut", "may have been seen": "unknown" };

  /** {model id: wording} of a case file's object, keeping only the wordings allowed. */
  function kept(words, allowed) {
    if (!words || typeof words !== "object") return {};
    return Object.fromEntries(Object.entries(words).filter(([, word]) => allowed.includes(word)));
  }

  /** The row the case gives the model, by the first rule that applies; null for none. */
  function rowFor(caseData, modelId) {
    const seen = kept(caseData.seen, SEEN), usedAs = kept(caseData.used_as, USED_AS);
    const used = usedAs[modelId];
    // A test wording shows green only when seen agrees, so the badge never shows green against seen
    if (used && (used !== "test" || seen[modelId] === "not seen")) return BY_USED_AS[used];
    if (seen[modelId]) return BY_SEEN[seen[modelId]];
    // The case file names models but says nothing the badge can show for this one
    if (Object.keys(seen).length || Object.keys(usedAs).length) return "unknown";
    return null;
  }

  /**
   * The badge for the model a pane shows: {text, tip, cls, icon}, the tooltip followed by the case file's note
   * after a blank line; null while the pane shows a human annotation set or no model, or when the case file names
   * no model.
   */
  function choose(caseData, modelId, showingSet) {
    if (showingSet || !modelId || !caseData || typeof caseData !== "object") return null;
    const row = rowFor(caseData, modelId);
    if (!row) return null;
    const [cls, text, tip] = ROWS[row];
    const note = typeof caseData.note === "string" ? caseData.note.trim() : "";
    return { text, tip: note ? `${tip}\n\n${note}` : tip, cls, icon: ICONS[cls] };
  }

  return { SEEN, USED_AS, ICONS, choose };
})();

if (typeof module !== "undefined") module.exports = badge; // for the tests, which run in Node
