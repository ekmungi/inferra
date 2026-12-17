// The standard name of every metric the page shows, with its formula, its conditions and one plain sentence for the help
// sign beside it. The numbers themselves come from the server; nothing is computed here.

const metrics = (() => {
  const PAIRED = "Finds and human annotations are paired one to one within the matching distance, or by the overlap of their shapes when that is chosen. The closest pair is matched first.";
  const INTERVAL = "The 95% interval comes from 1,000 samples of the pictures, drawn with replacement.";
  const OVER = "Over the pictures of this project that have both values.";
  const ALL = {
    f1: ["F1 score", "2 · TP / (2 · TP + FP + FN)", `${PAIRED} ${INTERVAL}`, "One number for both kinds of mistakes: it is 1 when nothing is missed and nothing is found wrongly."],
    recall: ["Recall", "TP / (TP + FN)", `${PAIRED} ${INTERVAL}`, "The share of the human annotations that the model found."],
    precision: ["Precision", "TP / (TP + FP)", `${PAIRED} ${INTERVAL}`, "The share of the model's finds that are right."],
    count_accuracy: ["Count accuracy", "pictures with the right number / all pictures", "A picture counts as right when the model found as many objects as there are annotations, wherever they lie. The 95% interval is Wilson's.", "The share of pictures in which the model counted correctly."],
    iou: ["IoU (Jaccard index)", "shared area / area of both together", "For paired objects it is the mean over the pairs. For areas it is taken per class over the pixels of the picture.", "How well two shapes cover each other: 1 is the same shape, 0 is no overlap."],
    dice: ["Dice coefficient", "2 · shared area / (area of one + area of the other)", "Taken per class over the pixels of the picture.", "Like IoU, with more weight on the area that both share. For pixels it equals the F1 score."],
    pq: ["Panoptic quality (PQ)", "sum of the IoU of the pairs / (TP + ½ FP + ½ FN)", "It needs an outline or a box on every object, because pairs are made by overlap.", "One number for finding the objects and for drawing their shapes."],
    accuracy: ["Accuracy", "right pictures / all pictures", "Over the pictures that have a reference label and an answer.", "The share of pictures whose label is right."],
    macro_f1: ["Macro F1 score", "mean of the F1 scores of the classes", "Every class counts the same, however many pictures it has. A class without a true picture is left out.", "How good the model is on each class, rare ones included."],
    mae: ["Mean absolute error (MAE)", "mean of |model − reference|", OVER, "How far the model's number is from the reference on average, whichever way."],
    bias: ["Mean error (bias)", "mean of (model − reference)", `${OVER} The 95% limits of agreement are the mean error ± 1.96 standard deviations of the errors.`, "Whether the model is too high or too low on average."],
    mre: ["Mean radial error (MRE)", "mean distance between a landmark and its reference", "Over the landmarks that the model found. Those it did not find are counted beside it.", "How far a landmark lies from its true place on average."],
    sdr: ["Success detection rate (SDR)", "landmarks within the distance / all reference landmarks", "The distance is the one the project calls right. A landmark that was not found counts as outside it.", "The share of landmarks that lie close enough to their true place."],
  };
  const WIDTH = 4; // decimals of an interval's ends, as many as the value itself has

  /** A metric as {name, formula, how, plain}, or null for an unknown key. */
  function of(key) {
    if (!Object.hasOwn(ALL, key)) return null;
    const [name, formula, how, plain] = ALL[key];
    return { name, formula, how, plain };
  }

  /** An interval [low, high] as words; "" without one. */
  function intervalText(interval) {
    if (!interval) return "";
    const [low, high] = interval;
    return low === high ? `no interval, every draw gave ${low}` : `95% interval ${low.toFixed(WIDTH)} to ${high.toFixed(WIDTH)}`;
  }

  /** How the finds of a model were paired with the annotations. A picture whose shapes cannot be compared falls back to the
   * distance, so a choice of overlap may hold for some pictures only, or for none. */
  function pairingText(rule, distance, found) {
    const near = `matched within ${[...new Set(distance)].join(" to ")} px`;
    const apart = found.by_distance || 0, both = found.pictures.filter((p) => p.marked && p.found).length; // only these can hold a pair
    if (rule !== "overlap" || apart >= Math.max(1, both)) return near;
    return apart ? `paired by overlap, and ${near} on ${apart} ${apart === 1 ? "picture" : "pictures"}` : "paired by overlap";
  }

  return { of, intervalText, keys: Object.keys(ALL), pairingText };
})();

if (typeof module !== "undefined") module.exports = metrics; // for the tests, which run in Node
