"""Opens the standard dialog to choose a folder, files or a model folder, and prints the chosen paths as JSON.

The server runs this in its own process (inferra.sources.choose_paths), so the dialog's window never
shares a thread with the server. Usage: python -m inferra.dialog folder|files|model
"""

from __future__ import annotations

import json
import sys

KINDS = ("folder", "files", "model", "annotation-files", "annotation-folder")
# The suffixes Inferra opens (inferra.media); repeated here so the dialog starts without OpenCV or OpenSlide.
PICTURES = "*.png *.jpg *.jpeg *.bmp *.webp *.tif *.tiff"
SLIDES = "*.svs *.ndpi *.mrxs *.scn *.bif *.vms *.vmu *.svslide"
VIDEOS = "*.mp4 *.avi *.mov *.mkv *.webm *.m4v *.mpg *.mpeg *.wmv"
ANNOTATIONS = "*.json *.geojson *.csv *.tif *.tiff *.png"  # the formats inferra.annotations reads


def choose(kind: str) -> list[str]:
    """Show the dialog in front of other windows and return the paths chosen, or [] when cancelled."""
    import tkinter
    from tkinter import filedialog

    root = tkinter.Tk()
    root.withdraw()  # no empty main window, only the dialog
    root.attributes("-topmost", True)  # in front of the browser that asked for it
    root.update()
    try:
        if kind in ("folder", "model", "annotation-folder"):
            title = {"model": "Choose a model folder (it holds a model.json)",
                     "annotation-folder": "Choose a folder of annotation files or masks, one per picture"}.get(
                         kind, "Add a folder of pictures, videos or slides")
            chosen = filedialog.askdirectory(parent=root, title=title, mustexist=True)
            return [chosen] if chosen else []
        if kind == "annotation-files":
            chosen = filedialog.askopenfilenames(
                parent=root, title="Add annotation files: marks, CSV, COCO, QuPath GeoJSON or masks",
                filetypes=[("Annotations", ANNOTATIONS), ("All files", "*.*")])
            return list(chosen)
        chosen = filedialog.askopenfilenames(
            parent=root, title="Add pictures, videos or slides",
            filetypes=[("Pictures, videos and slides", f"{PICTURES} {VIDEOS} {SLIDES}"), ("Pictures", PICTURES),
                       ("Videos", VIDEOS), ("Slides", SLIDES), ("All files", "*.*")],
        )
        return list(chosen)
    finally:
        root.destroy()


def main(argv: list[str]) -> int:
    """Print the chosen paths as a JSON list; exit with 2 for an unknown kind."""
    if len(argv) != 1 or argv[0] not in KINDS:
        print(f"usage: python -m inferra.dialog {'|'.join(KINDS)}", file=sys.stderr)
        return 2
    print(json.dumps(choose(argv[0])))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
