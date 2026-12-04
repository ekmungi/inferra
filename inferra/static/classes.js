// Names and colours for the classes models find. A model may give its own colours in model.json; any
// colour can be changed on the page, and the changes are kept in this browser between visits.

// Colours that stand out on most pictures, for classes without a colour of their own.
const SPARE_COLORS = ["#22d3ee", "#facc15", "#4ade80", "#f97316", "#f472b6", "#a78bfa", "#60a5fa", "#fb7185", "#2dd4bf", "#e5e7eb"];
const COLOR_STORE = "inferra.colors"; // {found: {class: "#rrggbb"}, marked: {...}}: the colours chosen on the page

/** The colours chosen on the page, by kind ("found" for the models' marks, "marked" for people's marks). */
function chosenColors() {
  try {
    const saved = JSON.parse(localStorage.getItem(COLOR_STORE) || "{}");
    return { found: saved.found || {}, marked: saved.marked || {} };
  } catch (error) {
    return { found: {}, marked: {} }; // a damaged entry falls back to the standard colours
  }
}

function saveColor(kind, name, color) {
  const colors = chosenColors();
  colors[kind] = { ...colors[kind], [name]: color };
  localStorage.setItem(COLOR_STORE, JSON.stringify(colors));
}

function resetColors() { localStorage.removeItem(COLOR_STORE); }

/** A class's label: its name with a capital letter. */
function classLabel(name) {
  return name ? name.charAt(0).toUpperCase() + name.slice(1) : name;
}

/** A spare colour that depends only on the class's name, so a class looks the same in every pane and list. */
function spareColor(name) {
  let hash = 0;
  for (const char of String(name)) hash = (hash * 31 + char.codePointAt(0)) >>> 0;
  return SPARE_COLORS[hash % SPARE_COLORS.length];
}

let knownColors = {}; // every model's own colours, by class, so a mark's ring matches the model's dot

/** Learn the models' own colours; the first model to colour a class wins. */
function setModelColors(models) {
  knownColors = {};
  models.forEach((m) => Object.entries(m.colors || {}).forEach(([name, color]) => { if (!knownColors[name]) knownColors[name] = color; }));
}

/** The colour to draw a class in: chosen on the page, else the model's own, else any model's, else a spare one. */
function classColor(kind, name, modelColors = null) {
  return chosenColors()[kind][name] || (modelColors && modelColors[name]) || knownColors[name] || spareColor(name);
}
