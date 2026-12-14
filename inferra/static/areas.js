// Areas on the page: a class for each pixel, sent by the server as a small grey picture whose pixel values are
// class numbers (0 is no class). This script turns such a picture into a coloured one, counts each class's share,
// and keeps how strongly the areas are drawn over the picture. The functions that need no page are tested in Node.

const pictureAreas = (() => {
  const STORE = "inferra.areas"; // the strength of the areas over the picture, kept in this browser
  const STRENGTH = 0.45; // a first visit shows the picture through the areas
  // Loaded maps kept while the page is open: as many as four panes can show at once, 16 outputs each, so a map
  // on screen is never dropped and loaded again without end. The least recently loaded goes beyond this.
  const KEPT = 64;
  const PAINTED = 16; // coloured canvases kept; one dropped while shown is only painted again at the next drawing
  const loaded = new Map(); // address -> {width, height, values} once loaded, or "failed"
  const waiting = new Map(); // address -> the callbacks of everyone waiting for a map that is loading
  const painted = new Map(); // address and colours -> the coloured canvas of a loaded map

  /** "#rrggbb" as [red, green, blue]; white for anything else. */
  function rgb(color) {
    const found = /^#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(String(color));
    return found ? found.slice(1).map((part) => parseInt(part, 16)) : [255, 255, 255];
  }

  /** The class numbers of a decoded grey picture: every fourth value of its red, green, blue and alpha values. */
  const numbers = (rgba) => Uint8Array.from({ length: rgba.length / 4 }, (_, i) => rgba[4 * i]);

  /**
   * The red, green, blue and alpha values of a map in its classes' colours. colors[k] is the colour of class
   * number k + 1; shown[k] says whether that class is drawn. No class, a hidden class and a number without a
   * colour stay clear.
   */
  function paint(values, colors, shown) {
    const palette = colors.map(rgb), out = new Uint8ClampedArray(values.length * 4);
    for (let i = 0; i < values.length; i++) {
      const k = values[i] - 1;
      if (k < 0 || k >= palette.length || !shown[k]) continue;
      out.set(palette[k], 4 * i);
      out[4 * i + 3] = 255;
    }
    return out;
  }

  /** Each class's share of a map's pixels: shares[k] is that of class number k + 1, for count classes. */
  function shares(values, count) {
    const found = new Array(count).fill(0);
    for (let i = 0; i < values.length; i++) if (values[i] >= 1 && values[i] <= count) found[values[i] - 1] += 1;
    return found.map((n) => (values.length ? n / values.length : 0));
  }

  /** The classes of a map: the declared ones, or "class 1", "class 2" and so on up to its highest number. */
  function classNames(declared, values) {
    if (declared && declared.length) return declared;
    let highest = 0;
    for (let i = 0; i < values.length; i++) if (values[i] > highest) highest = values[i];
    return Array.from({ length: highest }, (_, k) => `class ${k + 1}`);
  }

  /** The strength kept in the browser, from 0 to 1; the standard one for anything else. */
  function readStrength(text) {
    const kept = text === null || text === "" ? NaN : Number(text);
    return Number.isFinite(kept) && kept >= 0 && kept <= 1 ? kept : STRENGTH;
  }

  /** Keep at most kept entries of a Map, the most recently set last. */
  function trim(map, kept) {
    while (map.size > kept) map.delete(map.keys().next().value);
  }

  /**
   * A map by its address: {width, height, values} once it is loaded, null while it loads, "failed" when it
   * cannot be loaded. The first call starts the loading; onReady is called when it ends either way, for every
   * caller that asked while it was loading, such as two panes that show the same set.
   */
  function load(address, onReady, makeImage = () => new Image()) {
    const held = loaded.get(address);
    if (held) return held;
    if (waiting.has(address)) { waiting.get(address).push(onReady); return null; }
    waiting.set(address, [onReady]);
    const done = () => {
      const callbacks = waiting.get(address) || [];
      waiting.delete(address);
      callbacks.forEach((callback) => callback());
    };
    const image = makeImage();
    image.onload = () => {
      const canvas = document.createElement("canvas");
      canvas.width = image.naturalWidth;
      canvas.height = image.naturalHeight;
      const ctx = canvas.getContext("2d", { willReadFrequently: true });
      ctx.drawImage(image, 0, 0);
      const values = numbers(ctx.getImageData(0, 0, canvas.width, canvas.height).data);
      loaded.set(address, { width: canvas.width, height: canvas.height, values });
      trim(loaded, KEPT);
      done();
    };
    image.onerror = () => { loaded.set(address, "failed"); trim(loaded, KEPT); done(); };
    image.src = address;
    return null;
  }

  /** A loaded map as a canvas of the colours that color() gives, made once for each key. */
  function paintedOnce(key, map, color) {
    if (painted.has(key)) return painted.get(key);
    const canvas = document.createElement("canvas");
    canvas.width = map.width;
    canvas.height = map.height;
    canvas.getContext("2d").putImageData(new ImageData(color(), map.width, map.height), 0, 0);
    painted.set(key, canvas);
    trim(painted, PAINTED);
    return canvas;
  }

  /** A loaded map as a canvas in its classes' colours, made once for each choice of colours and shown classes. */
  function canvasOf(address, map, colors, shown) {
    return paintedOnce(`${address}\n${colors.join(",")}\n${shown.join(",")}`, map, () => paint(map.values, colors, shown));
  }

  return { STORE, STRENGTH, KEPT, rgb, numbers, paint, shares, classNames, readStrength, load, paintedOnce, canvasOf };
})();

if (typeof module !== "undefined") module.exports = pictureAreas; // for the tests, which run in Node
