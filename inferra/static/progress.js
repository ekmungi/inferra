// Follows what the server is doing during runs, by asking /api/progress a few times a second. The
// server runs one model at a time, so while one pane's model runs the others wait; each pane turns the
// status into its own sentence.

const POLL_MS = 250; // four times a second: smooth enough for the bar, light on the server
const STAGE_TEXT = {
  waiting: () => "Waiting for the model before it",
  running: () => "Starting",
  loading: (p) => `Loading ${p.detail || "the model"}`,
  reading: () => "Reading the region",
  finding: (p) => (p.total ? `Running: ${number(p.done)} of ${number(p.total)} patches` : "Running the model"),
  frames: (p) => (p.total ? `Frames: ${number(p.done)} of ${number(p.total)}` : "Running on the frames"),
};
const COUNTED_STAGES = new Set(["finding", "frames"]); // the stages that report how far they are
const WAITING_TEXT = "Waiting: the models run one at a time";

/** The sentence for a status, or "" for idle. */
function stageText(status) {
  const say = STAGE_TEXT[status.stage];
  return say ? say(status) : "";
}

/** How far the stage is, between 0 and 1, or null when the stage does not report it. */
function stageFraction(status) {
  return COUNTED_STAGES.has(status.stage) && status.total > 0 ? status.done / status.total : null;
}

class RunWatcher {
  /** @param onStatus called with each status the server reports while watching */
  constructor(onStatus) {
    this.onStatus = onStatus;
    this.timer = null;
  }

  start() {
    if (this.timer) return;
    const poll = async () => {
      try {
        this.onStatus(await fetch("/api/progress").then((r) => r.json()));
      } catch (error) { /* each run reports a lost server itself; keep polling quietly */ }
    };
    poll();
    this.timer = setInterval(poll, POLL_MS);
  }

  stop() {
    clearInterval(this.timer);
    this.timer = null;
  }
}
