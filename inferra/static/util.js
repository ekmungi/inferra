// Small helpers every page script uses. Text from models and files is always set with textContent,
// never as HTML, so a model's class name or a file name can never inject anything into the page.

const $ = (id) => document.getElementById(id);
const number = (n) => n.toLocaleString("en-GB"); // 3,431 rather than 3431
const unique = (items) => [...new Set(items)];
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

/** Make an element with a class name and text. */
function make(tag, className = "", text = "") {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text) element.textContent = text;
  return element;
}

/** GET or POST JSON; throws an Error carrying the server's message on failure. */
async function api(path, body) {
  const options = body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {};
  let response;
  try {
    response = await fetch(path, options);
  } catch (error) {
    throw new Error("Inferra's server is not answering. Check that the window running it is still open, then reload this page.");
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : `The server could not do this (error ${response.status}).`);
  return data;
}

/** The image item a pane shows: the oldest, which is the frame on screen while a new frame loads over it. */
function itemOf(viewer) {
  return viewer.world.getItemCount() ? viewer.world.getItemAt(0) : null;
}

/** A model's name as the page's model menus show it: marked when it cannot run, and when the exporter that handed
 * it over did not check it, in that order. */
function modelLabel(model) {
  return model.name + (model.available === false ? " (cannot run)" : "")
    + (model.unchecked ? " (not checked by the exporter)" : "");
}

if (typeof module !== "undefined") module.exports = { modelLabel }; // for the tests, which run in Node
