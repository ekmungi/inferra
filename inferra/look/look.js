// Shared look, version 1. Written by a script from one source. Do not change it here.
// The theme of this page. Put it into the head, before anything is drawn. It gives the first element data-theme (light or
// dark) and data-mode, and look.css does the rest.
//
//   look.wear(mode)     shows a choice: "auto" (as the computer), "light" or "dark"
//   look.follow(read)   calls read() each time the window comes to the front, and wears the mode that it gives.
//                       read can be async. Anything else than a mode, such as null, changes nothing.
//   look.mode           the mode that the page wears now, and look.theme the theme that follows from it
//   "look"              the event of the document after another theme is on, for graphs that hold colours themselves
const look = (() => {
  const modes = ["auto", "light", "dark"];
  const root = document.documentElement;
  const dark = matchMedia("(prefers-color-scheme: dark)");
  let mode = "auto";
  let chosen = 0; // Counts what was worn, so that an answer from before the last choice is too old.

  function show() {
    const before = root.dataset.theme;
    root.dataset.mode = mode;
    root.dataset.theme = mode === "auto" ? (dark.matches ? "dark" : "light") : mode;
    if (before !== root.dataset.theme) document.dispatchEvent(new CustomEvent("look", { detail: { theme: root.dataset.theme } }));
  }

  function wear(wanted) {
    chosen += 1;
    mode = modes.includes(wanted) ? wanted : "auto";
    show();
  }

  function follow(read) {
    let last = 0;
    const ask = async () => {
      if (document.visibilityState === "hidden") return;
      const mine = ++last;
      const before = chosen;
      const wanted = await Promise.resolve().then(read).catch(() => null);
      // An answer is too old when a newer question is on its way, or when the reader chose something meanwhile.
      if (modes.includes(wanted) && mine === last && before === chosen) wear(wanted);
    };
    addEventListener("focus", ask);
    document.addEventListener("visibilitychange", ask);
    addEventListener("pageshow", (event) => event.persisted && ask());
  }

  dark.addEventListener("change", show);
  return { wear, follow, get mode() { return mode; }, get theme() { return root.dataset.theme; } };
})();
