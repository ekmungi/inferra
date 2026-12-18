// The switch for light, dark or as the computer. The choice counts in every app that reads the shared file, so the page
// asks again when its window comes to the front (look.js).

(() => {
  const buttons = [...document.querySelectorAll("#modes [data-mode]")];
  const show = () => buttons.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.mode === look.mode)));

  async function choose(mode) {
    look.wear(mode);
    show();
    const kept = await api("/api/look", { mode });
    if (!kept.shared) setNotice("This choice holds in Inferra only, because the file shared with other apps could not be written.");
  }

  buttons.forEach((b) => b.addEventListener("click", () => choose(b.dataset.mode).catch(fail)));
  document.addEventListener("look", show);
  look.follow(async () => {
    const answer = await fetch("/api/look");
    setTimeout(show); // a mode can change without another theme, which tells nobody
    return answer.ok ? (await answer.json()).mode : null; // null changes nothing
  });
  show();
})();
