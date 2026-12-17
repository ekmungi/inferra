// The help sign beside a metric: its name is a button that opens the formula, the conditions and one plain sentence.

const help = (() => {
  /** Open the help for a metric below the element that was pressed. */
  function open(key, from) {
    const found = metrics.of(key), box = $("help");
    if (!found) return;
    box.replaceChildren(make("h3", "", found.name), make("p", "", found.plain), make("p", "formula", found.formula), make("p", "small quiet", found.how));
    box.showPopover();
    const place = from.getBoundingClientRect(), edge = 12;
    box.style.left = `${Math.max(edge, Math.min(place.left, window.innerWidth - box.offsetWidth - edge))}px`;
    const below = place.bottom + 8;
    box.style.top = `${below + box.offsetHeight + edge > window.innerHeight ? Math.max(edge, place.top - box.offsetHeight - 8) : below}px`;
  }

  /** A metric's name as a button with the help sign; text replaces the full name where there is little room. */
  function button(key, text) {
    const name = make("button", "metric", text || metrics.of(key).name);
    name.type = "button";
    name.title = `${metrics.of(key).name}: what it means`;
    name.setAttribute("aria-haspopup", "dialog");
    name.append(make("span", "help-sign", "?"));
    name.addEventListener("click", () => open(key, name));
    return name;
  }

  return { button };
})();
