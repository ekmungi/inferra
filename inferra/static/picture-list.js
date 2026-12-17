// What the strip of pictures shows: the mistakes of the shown models in each picture, the filter for them, the search
// by name, and the picture that comes next. strip.js draws it.

const pictureList = (() => {
  /** The mistakes of one scored picture as {missed, wrong, labels}: missed objects, false finds and wrong labels. A wrong
   * label counts only where every object is right, because a label such as the count is wrong with each missed object. */
  function mistakesIn(picture) {
    const missed = picture.marked - picture.paired, wrong = picture.found - picture.paired;
    return { missed, wrong, labels: missed || wrong ? 0 : picture.wrong_labels };
  }

  /** The pictures in which a shown set of stored answers is wrong: Map(file id -> {missed, wrong, labels}) over all of them.
   * Each number is the largest of one model, because two models that miss the same object do not
   * miss two. scores is the server's answer of object-scores, or null before it has come. */
  function mistakes(scores, shownAnswers) {
    const out = new Map();
    for (const answers of scores ? scores.answers : []) {
      if (!shownAnswers.includes(answers.id)) continue;
      for (const picture of answers.pictures) {
        const here = mistakesIn(picture);
        if (!here.missed && !here.wrong && !here.labels) continue;
        const before = out.get(picture.media) || { missed: 0, wrong: 0, labels: 0 };
        out.set(picture.media, { missed: Math.max(before.missed, here.missed), wrong: Math.max(before.wrong, here.wrong), labels: Math.max(before.labels, here.labels) });
      }
    }
    return out;
  }

  /** Whether the stored answers can be wrong in a picture: they were compared by objects, or by a label. Numbers, areas
   * and landmarks are near or far, not right or wrong. */
  function judged(scores, project) {
    const labels = (project.sets || []).some((set) => (set.outputs || []).some((output) => output.kind === "label"));
    return !!scores && scores.answers.some((a) => a.pictures.length > 0 && (!!a.total || labels));
  }

  /** The files the strip shows: with only, those with a mistake; with find, those whose name holds it. */
  function shown(files, wrong, { only, find }) {
    const part = find.trim().toLowerCase();
    return files.filter((file) => (!only || wrong.has(file.id)) && (!part || file.name.toLowerCase().includes(part)));
  }

  /** The id of the file by steps after the open one, round at the ends; the first one when the open file is not among
   * the files, and null without any. */
  function next(files, openId, by) {
    if (!files.length) return null;
    const place = files.findIndex((file) => file.id === openId);
    return files[place < 0 ? 0 : (place + by + files.length) % files.length].id;
  }

  return { mistakesIn, mistakes, judged, shown, next };
})();

if (typeof module !== "undefined") module.exports = pictureList; // for the tests, which run in Node
