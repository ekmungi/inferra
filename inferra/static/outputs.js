// How a model's declared output and a human set's of the same name become one, so that a card and the results window
// speak of the same points, distance and unit. The server's window follows the same rule (Across.declared).

const sharedOutputs = (() => {
  const same = (output) => (other) => other.kind === output.kind && other.name === output.name;

  /**
   * The model's outputs, each as the human set declares it when the set has one of the same kind and name, filled with
   * what only the model declares: points the set does not name come after its own, and a distance, lines or unit it does not give are the model's.
   */
  function merged(outputs, theirs) {
    return (outputs || []).map((output) => {
      const own = (theirs || []).find(same(output));
      if (!own) return output;
      const points = own.points ? [...own.points, ...(output.points || []).filter((point) => !own.points.includes(point))] : output.points;
      return { ...output, ...own, ...(points ? { points } : {}), lines: own.lines && own.lines.length ? own.lines : output.lines,
        within: own.within || output.within, unit: own.unit || output.unit };
    });
  }

  /** The unit of the set's number when it is another than the model's; "" when they agree or one gives none. */
  function otherUnit(outputs, theirs, name) {
    const number = same({ kind: "number", name }), mine = (outputs || []).find(number), own = (theirs || []).find(number);
    return mine && own && mine.unit && own.unit && mine.unit !== own.unit ? own.unit : "";
  }

  return { merged, otherUnit };
})();

if (typeof module !== "undefined") module.exports = sharedOutputs; // for the tests, which run in Node
