// Split view: how many panes are shown, and the panes' linked pan and zoom. The pane the pointer is on
// leads, and the others copy its zoom and centre.

/** Show the first count panes, beside each other or in two rows, in the order of the list of panes. */
function setLayout(count) {
  const before = state.layout;
  state.layout = count;
  $("panes").dataset.count = String(count);
  showRows();
  // The order is set by the style sheet's rule and not by moving elements, which would make each viewer load again
  panes.forEach((p, i) => { p.el.hidden = i >= count; p.el.style.order = String(i); });
  fillPaneChoices();
  // A pane that comes into view shows the frame the others show
  if (state.file && state.file.kind === "video") panes.slice(before, count).forEach((p) => { if (p.frame !== state.frame) p.showFrame(state.frame); });
  redrawAll();
  requestAnimationFrame(() => follow(leadPane()));
}

let following = false; // set while the other panes copy the leader's view, so they do not lead in turn
let followPending = false;
/** Line the panes up with the leader at the next frame, once for any number of calls. */
function followSoon() {
  if (followPending) return;
  followPending = true;
  requestAnimationFrame(() => {
    followPending = false;
    // Panes of a new size show the whole picture again when they did before; otherwise they keep the leader's place
    if (state.whole) shownPanes().forEach((p) => { if (itemOf(p.viewer)) p.viewer.viewport.goHome(true); });
    else follow(leadPane());
  });
}

/**
 * Give every shown pane the leader's zoom and centre; all panes are the same size, so equal zoom is equal
 * scale. A pane still opening another file is left alone: it takes the view once it has opened.
 */
function follow(leader, immediately = true) {
  if (following || !itemOf(leader.viewer) || !leader.ready) return;
  following = true;
  const zoom = leader.viewer.viewport.getZoom(), centre = leader.viewer.viewport.getCenter();
  shownPanes().forEach((p) => {
    if (p === leader || !itemOf(p.viewer) || p.ready !== leader.ready) return;
    p.viewer.viewport.zoomTo(zoom, null, immediately);
    p.viewer.viewport.panTo(centre, immediately);
  });
  following = false;
}

/** Connect a pane's viewer: it leads the others while the pointer is on it, and it shows and edits the region. */
function wirePane(pane) {
  const viewer = pane.viewer;
  ["pointerenter", "pointerdown", "wheel", "focusin"].forEach((e) => pane.view.addEventListener(e, () => { state.leader = pane; }, { passive: true }));
  const lead = (e) => {
    if (state.leader !== pane) return;
    if (!followPending && !following && itemOf(viewer)) state.whole = pane.whole(); // not while a new size is being taken
    follow(pane, !!e.immediately);
  };
  viewer.addHandler("zoom", lead);
  viewer.addHandler("pan", lead);
  viewer.addHandler("resize", followSoon); // a pane resized after it took the view keeps the leader's scale
  viewer.addHandler("open", () => {
    pane.ready = pane.opened;
    drawOutline(); // opening a file removes the overlays, so the region is drawn again
    joinView(pane);
  });
  wireRegion(pane);
}

/** A pane that has just opened the file takes the leading pane's view, or leads when it is the first one open. */
function joinView(pane) {
  const lead = leadPane();
  if (lead === pane || lead.ready !== pane.ready || !itemOf(lead.viewer)) { follow(pane); return; }
  pane.viewer.viewport.zoomTo(lead.viewer.viewport.getZoom(), null, true);
  pane.viewer.viewport.panTo(lead.viewer.viewport.getCenter(), true);
}
