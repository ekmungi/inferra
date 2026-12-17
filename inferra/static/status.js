// The status bar along the bottom of the page: what the project in view holds, and a warning that names its
// missing items and other problems, with a list that opens from the bar. The wording is kept free of the
// page so it can be tested on its own in Node; showStatus fills the bar.

const statusBar = (() => {
  const KINDS = [["picture", "picture", "pictures"], ["slide", "slide", "slides"], ["video", "video", "videos"]];
  const SECTIONS = { internal: "internal", external: "external" };
  const OTHERS = { models: "Model", project: "Project" }; // sections whose items are named without a kind

  /** 3,431 rather than 3431, as the rest of the page writes numbers. */
  const number = (n) => n.toLocaleString("en-GB");

  /** "1 picture", "21 pictures", or "no pictures" when there are none. */
  function counted(n, one, many) {
    return n ? `${number(n)} ${n === 1 ? one : many}` : `no ${many}`;
  }

  /** "Viral plaques: 21 pictures, 1 annotation set, 2 models"; kinds of file the project lacks are left out, and so is "no
   * models" in a project that holds the stored answers of models, which are then counted. Like a missing picture, a missing model is not counted: the warning names it, once for each model. */
  function summary(project) {
    const kinds = project.kinds || {};
    const files = KINDS.filter(([kind]) => kinds[kind]).map(([kind, one, many]) => counted(kinds[kind], one, many));
    const lost = (project.problems || []).filter((p) => p.section === "models").length;
    const models = Math.max(0, (project.models || []).length - lost);
    const answers = (project.answers || []).length;
    const parts = [...(files.length ? files : ["no files"]), counted((project.sets || []).length, "annotation set", "annotation sets"),
      ...(models || !answers ? [counted(models, "model", "models")] : []),
      ...(answers ? [`stored answers of ${counted(answers, "model", "models")}`] : [])];
    return `${project.name}: ${parts.join(", ")}`;
  }

  /** A missing item names only where Inferra looked; any other problem also says what is wrong. */
  const isMissing = (problem) => !problem.message;

  /** The bold words of the warning: how many items are missing and how many other problems there are. */
  function warning(problems) {
    const missing = problems.filter(isMissing).length, others = problems.length - missing;
    const lost = missing === 1 ? "1 item is missing" : `${number(missing)} items are missing`;
    const rest = others === 1 ? "there is 1 other problem" : `there are ${number(others)} other problems`;
    if (missing && others) return `${lost}, and ${rest}.`;
    if (missing) return `${lost}.`;
    if (others) return others === 1 ? "There is 1 problem." : `There are ${number(others)} problems.`;
    return "";
  }

  /** What an item is: "External images", "Other internal files", "Model" or "Project". */
  function place(problem) {
    if (OTHERS[problem.section]) return OTHERS[problem.section];
    const section = SECTIONS[problem.section] || String(problem.section || "");
    if (problem.kind === "other") return `Other ${section} files`;
    const words = `${section} ${problem.kind || ""}`.trim();
    return words.charAt(0).toUpperCase() + words.slice(1);
  }

  /** One line of the list: what the item is and the full path where Inferra looked for it. */
  function itemText(problem) {
    return problem.path ? `${place(problem)}: ${problem.path}` : place(problem);
  }

  /** The words beside the warning: the first missing item and where Inferra looked, or the first problem. */
  function detail(problems) {
    if (!problems.length) return "";
    const first = problems.find(isMissing) || problems[0];
    const said = isMissing(first)
      ? `Inferra could not find the ${place(first).toLowerCase()} at ${first.path}.` : first.message;
    if (problems.length === 1) return said;
    return `${said} Open the list to see ${problems.length === 2 ? "both" : `all ${number(problems.length)}`}.`;
  }

  /** A list item: the item's line, and the problem's message under it when it has one. */
  function listItem(problem, doc) {
    const item = doc.createElement("li"), line = doc.createElement("div");
    line.className = "status-item";
    line.textContent = itemText(problem); // file names reach the page as text, never as HTML
    item.append(line);
    if (problem.message) {
      const message = doc.createElement("div");
      message.className = "status-message";
      message.textContent = problem.message;
      item.append(message);
    }
    return item;
  }

  /** Fill the bar for a project as /api/projects describes it, or for no project; doc is the page's document. */
  function showStatus(project, doc = globalThis.document) {
    const part = (id) => doc.getElementById(id);
    if (!part("status-text")) return;
    const problems = (project && project.problems) || [];
    part("status-text").textContent = project && project.id ? summary(project) : "No project is open.";
    part("status-count").textContent = warning(problems);
    part("status-detail").textContent = detail(problems);
    part("status-list").replaceChildren(...problems.map((problem) => listItem(problem, doc)));
    part("status-warning").hidden = !problems.length;
    if (!problems.length) part("status-warning").open = false;
  }

  return { summary, warning, itemText, detail, showStatus };
})();

const showStatus = statusBar.showStatus; // the page fills the bar by this name

if (typeof module !== "undefined") module.exports = statusBar; // for the tests, which run in Node
