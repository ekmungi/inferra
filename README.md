# Inferra

Inferra shows what an image model finds in your pictures, videos and whole-slide images. You open a
file, choose up to four models, and see each model's finds side by side on the same picture or frame,
with counts per class. When people have marked a picture by hand, Inferra also scores each model
against those marks.

It runs on your own computer, in your browser. Nothing is uploaded anywhere.

![Inferra with the example model beside the human annotations: the finds, and the missed spots as broken amber rings](docs/screenshot.jpg)

## Start it

You need [uv](https://docs.astral.sh/uv/getting-started/installation/), which installs Python and
everything else Inferra needs.

```
git clone https://github.com/ekmungi/inferra.git
cd inferra
uv run inferra
```

Your browser opens Inferra at `http://127.0.0.1:8800`. On Windows you can also double-click
`start.cmd`; on macOS and Linux, run `./start.sh`.

Inferra keeps your projects and models in a folder of its own, `~/.inferra` (on Windows,
`C:\Users\<you>\.inferra`). It sits outside the code folder, so updating Inferra or cloning it again
never touches your files, and the code folder's git never sees them.

The first start makes a **Demo** project there with a generated picture of spots, its human annotations,
and a short video of moving spots. The example model, **Spot finder**, finds those spots. It is a classical
method rather than an AI model, so it needs no weights and no download, and it shows the whole model
contract in a few lines. Delete the demo folder when you no longer want it; it does not come back.

To stop Inferra, press Ctrl+C in the window where it runs.

## Use it

- **Projects** are chosen from the project's name at the top, such as Traffic or Microscopy. Each one is a
  folder with a project file and lists its own files and its own models. The same menu holds **New project**,
  one window for the name, a note, where the project is saved, its pictures, videos or slides, annotations made
  with other tools, a resolution, and the models to tick; **Project settings**, the same window for the open
  project; **Open a project folder**, which opens one from anywhere on your computer; and **Close this
  project**, offered only for a project kept outside Inferra's data folder, which takes it out of the list.
  **All projects** shows them as cards or in a list with their pictures, models, kinds of results and the time
  each was last opened.
- **Pictures** stand in a strip at the bottom. One click opens a picture in every pane, and the left and right
  arrow keys open the one before and after. A bar under a picture says that a model on screen is wrong there:
  amber for a missed object, pink for a false find or a wrong label. **With mistakes** leaves only those
  pictures, and **Find a picture** at the top searches by name. **Overview** shows every picture as a card, or
  in a list with the objects one model found, missed and found falsely, which sorts by each column.
- **Panes**: the buttons **1** to **4** at the top set how many panes stand on the screen, and a project opens
  with up to three. The two buttons beside them put the panes side by side or in two rows; four panes stand two
  by two until you choose otherwise, and the browser remembers your choice for each number of panes. The panes
  pan and zoom together, and they stay when you open another picture. The scroll wheel zooms around the pointer;
  a click never zooms. Zoom in, zoom out, fit the whole picture, and move, which leaves Draw a region, stand in
  a pane's corner while the pointer is in it.
- **What a pane shows**: the name at the top of a pane is a list of the models, the stored answers and the human
  annotations. Choose one, and the pane shows it; when another pane shows it already, the two change places.
  Ticking a model or a set of annotations in the side panel gives it a pane of its own.
- **Run**: the arrow beside a model's name runs that model alone, and becomes a button that stops it. **Run all**
  runs every pane's model. Both run on what is on screen. To run on a smaller area, press **Draw a region** (or
  hold Shift) and drag. Drag a region to move it, or drag its edges to resize it; Delete removes it. Results on
  another region go when one model runs on a new one, so the panes always compare the same part of the picture.
- **The side panel**: each section folds away from its heading, and the browser remembers which are folded.
- **A pane's head** gives the count, and beside human annotations how many were found, missed and found
  wrongly. Click it for the details: the counts per class, with a box to hide or show each class.
- **Marks**: a white dot is a find, a broken amber ring a missed object, a pink cross a false find, and a thin
  ring the matching distance around a human annotation. Each kind can be hidden in the side panel. The kinds differ in
  shape as well as in colour, so they can be told apart without seeing the colours.
- **Results**, at the top right, shows one model's stored answers over all pictures of the project: the F1 score,
  the recall, the precision and the count accuracy with their 95% intervals, the pictures with a mistake, the
  confusion matrix of the counts, and all models on one scale. Click the name of a metric for what it means and
  how it is computed. Below them stands a card for each other output, such as a label or a number.
- **Light and dark**: the sun, the moon and the screen at the top right choose the light look, the dark look, or
  the one your computer uses. The pictures stand on the same dark ground in all of them.
- **Human annotations**: when a picture has them, one pane can show them, and each model's pane scores
  the model against them: precision, recall and F1 per class. A project may hold several sets of human
  annotations, such as two people's, or one made in QuPath and one in another tool. Each set that holds
  the open picture can be ticked under **Human annotations** in the side
  panel, which lists the project's sets by their labels, with the shape of their objects and their count on the open picture.
- **Labels for the whole picture**: a project may also hold one class for each picture, such as a digit or a
  diagnosis, in place of objects or beside them. A pane that shows the human annotations then shows the
  picture's label. A project made from a hand-over folder may bring a model's **stored answers**: what the
  model's own run saved for each picture. They are ticked as a model is, and nothing is run for them. Where models that can run stand beside them,
  their name ends in "(stored answers)". The pane's head shows the answer, and its details how confident the
  model was and whether the reference label of the chosen set says the same, the
  confidence of the other classes and for **Results of this project**, which opens the results with the
  number of correct answers, the accuracy with its 95% interval, a table of reference classes against
  answered classes, each class's recall and precision, and the wrong answers with the most confident first.
  A click on a number of the table lists its pictures, and a click on a picture opens it. The results cover
  the pictures of the open project only, so its numbers can differ from a run's own scores when the project
  holds only a part of the run's pictures. A picture without a reference label is counted apart and is
  never counted as wrong.
- **Pairing by overlap**: a find pairs with a human annotation when their centres lie within the set's
  distance, so a find twice the right size still counts as correct. Tick **Pair by overlap of the
  shapes** under Marks to pair them instead when their outlines or boxes overlap by at least half (the
  shared area over the area of both together), one find to one annotation, the largest overlaps first. Two
  boxes are compared exactly, and outlines to about 0.02. The
  table then adds **IoU**, the mean overlap of the pairs, and **PQ**, the panoptic quality: the sum of the
  pairs' overlaps over the pairs plus half of the missed annotations and half of the extra finds. Every run is
  compared both ways, so the box switches without running again. It needs an outline or a box on every find
  and every annotation in the region; where one has neither, the pairs are made by distance and the card says
  so. The same holds for more than 50,000 shapes at once, or for very many shapes lying on each other, which
  would take too long to compare; draw a smaller region then. Scores by distance are what they always were.
- **Stored objects**: stored answers may also hold the objects a model's run found. A pane that shows them
  draws them and compares them with the human annotations as it does for a model it runs, always on the whole
  picture.
- **Areas**: a project may also hold areas, a class for each pixel, such as tumour and stroma on a tissue
  picture. They come as a small grey picture of class numbers beside the annotations, at the picture's size or
  coarser. A pane that shows the human annotations, a model's stored answers or a model's run draws the areas
  over the picture in the classes' colours; the **Areas** slider in the side panel sets how strongly, and each class
  has a box in the pane's card to hide it. The card lists each class's share of the picture. Where a model's
  areas and the chosen set's areas carry the same name, it lists for each class the **Dice** score (twice the
  shared area over the sum of the two areas) and the **IoU** (the shared area over the area of both together), with the
  mean Dice: for a run inside the region that was run, for stored answers over the whole picture. The two maps
  are compared at the pixels of the finer one, up to 2,048 by 2,048 points; a larger part is sampled. A class
  that neither side has there gets no score, and a class that only one side has scores 0. A slide's areas are sent to the page at up to 2,048 pixels a side.
- **A number for the whole picture**: a project may also hold one value for each picture, such as an age or a
  count, with its unit. A pane's card shows the model's number, the range the model gave with it, and how far it
  is from the reference. For stored answers, **Results of this project** opens the numbers across the
  project: the mean absolute error (MAE, how far off the model is on average), the mean error (bias, whether it
  is too high or too low as a rule), the 95% limits of agreement (between which differences about 95% of the
  pictures are expected), a plot with one point per picture (the reference to the
  right, the model's value upward, so a right answer lies on the diagonal), and the pictures with the largest
  error first. A click on a point finds its picture. The 95% range assumes that the differences spread evenly
  around their mean, which few pictures or one far-off picture can spoil; the plot shows whether they do.
- **Heat maps**: a project may also hold heat maps, a strength for each pixel, such as how much a model looked at
  each place or how unsure it was there. They come as a small grey picture, from white for the strongest to black,
  at the picture's size or coarser. A pane draws one at a time in one colour, more solid where the strength is
  higher; the list in its card chooses which, or none, and the legend says what the weakest and the strongest stand
  for. In the side panel, **Heat maps** sets how strongly they are drawn, and **Leave out below** clears everything
  weaker than a share of the strongest. Nothing scores a heat map, because it shows where and not whether an answer
  is right.
- **Landmarks**: a project may also hold landmarks, the places of points that each have a name, such as the joints of
  a hand. A pane draws the human annotations' points as rings and a model's as dots, with a thin line from each ring
  to its dot and a number that stands for the point in the card's list. The list gives each point's distance in
  pixels, and as a length when the picture's micrometres per pixel are known. A point the model did not find is
  counted beside the mean distance and never hidden in it. For stored answers, **Results of this project** shows
  the mean radial error (MRE, the mean distance), each point's mean and largest distance, the success detection rate
  (SDR, the share within the distance that the project calls right), and the pictures with the largest mean first. It gives distances in pixels, because each picture may have its own
  resolution.
- **A label with steps**: when a label's classes are steps in an order, such as a grade from 1 to 5, the card
  also says how many answers are right or one step off, and the quadratic weighted kappa, an agreement that
  counts an answer two steps off four times as much as one step.
- **Shapes**: each object, whether a model's find or a human annotation, is drawn as its outline when it
  has one and the outline is large enough on screen to read, else as its box under the same rule, else
  as a dot for a model's find or a ring as wide as the matching distance for a human annotation. The
  object's centre is what is counted, and what is scored unless you pair by overlap.
- **Only the mistakes**: "Show only mistakes" under Marks hides the finds and annotations that match, and "Dim
  the correct ones" draws them faintly instead. When the project has more than one set of human annotations, the
  list under them chooses the set that the models are scored against, and the browser remembers the choice for
  each project. The browser keeps these options between visits. They are greyed out for a file without human
  annotations.

### Videos

A video opens with a bar under the panes:

- **Play and pause** (or the space bar), **one frame back and forward** (or the arrow keys; Shift
  moves 10 frames), and a slider.
- **Run all** runs the models on the frame on screen. After that, stepping to another frame runs them
  there too, so you can step through a video and watch what each model finds.
- **Run range** runs every pane's model on frames *first* to *last*, every *n* frames. The card then
  draws the count on each frame as a small line chart; click the chart to go to that frame. Playing
  the video afterwards shows each frame's finds.

Every frame comes from the server as a picture, so the finds always belong to the frame you see.
Playback is a preview and may run slower than the video's own rate.

### Pictures and slides

Pictures (PNG, JPEG, BMP, WebP) and whole-slide images (SVS, TIFF, NDPI, MRXS, SCN and the other
formats [OpenSlide](https://openslide.org) reads) open as zoomable tiles, so a slide of any size
stays fast.

## Your files

Each project is one folder. New projects go in `~/.inferra/data` unless you choose another place, and a
project folder may sit anywhere on your computer. A project folder holds:

```
Viral plaques/
  project_inferra_20261206a.json
  images/
    plate-01.png
    plate-01.case.json
  annotations/
    human-annotations/
      plate-01.marks.json
```

- `images/` holds the pictures, slides and videos kept inside the project, with the files that sit beside
  them (see the table below).
- `annotations/` holds the project's sets of human annotations, one folder per set.
- `project_inferra_<code>.json` is the **project file**. Its code is the date the project was made and
  the first letter that no other project of that day uses, such as `20261206a`. The code is the
  project's id and does not change.

Models are never kept inside a project: they stay in `~/.inferra/models` or in their own folders, so
several projects share one model. Press the picture button above the files to add a folder or files from
anywhere else: they stay where they are, the project file lists their full paths, and the `~/.inferra`
folder does not grow with your datasets.

```json
{
  "format": 2,
  "id": "20261206a",
  "name": "Viral plaques",
  "note": "Plaque assays in 6-well plates",
  "mpp": null,
  "internal": {
    "images": ["images/"],
    "annotations": [
      {"path": "annotations/human-annotations/", "label": "Human annotations", "format": "coco",
       "shape": "outlines", "classes": ["plaque"], "made_from": "D:/exports/plates.json"}
    ],
    "other": []
  },
  "external": {
    "images": ["D:/datasets/plates/"],
    "annotations": [],
    "other": []
  },
  "models": ["plaque-counter", "D:/models/plaque-counter-v2"],
  "layout": {"panes": 2, "line_up": ["marks", "plaque-counter"]}
}
```

`internal` names what the project keeps inside its folder, with paths relative to the folder, and
`external` names what it uses from elsewhere, with full paths. Both sections, and every list in them, are
optional. In each, `images` lists folders and files of pictures, slides and videos; `annotations` lists
the annotation sets; and `other` lists any other files the project relies on, which Inferra only checks
are there. Inferra shows only the files that the `images` entries name, so a picture put into `images/`
joins the project and other files in the folder do not. A picture is named in the project by its path:
`images/plate-01.png` inside the project folder, `plates/plate-01.png` in the external folder
`D:/datasets/plates/`, and its file name for an external file.

An annotation set's `label` is the name the page shows; `format` says what it was made from (`marks`,
`csv`, `coco`, `geojson` or `masks`); `shape` says whether its objects are `points`, `boxes`, `outlines`
or `mixed`; `classes` lists its classes; and `made_from` names the file or files Inferra converted it
from. `models` lists the models the project offers, by id for a folder in `~/.inferra/models`, or by full
path for a model folder kept elsewhere. `layout` sets how many panes the project opens with and what each
pane shows first (`marks` is the human annotations); it applies to the first file you open in the
project, and after that the panes stay as you set them. `mpp` is the resolution, in micrometres per
pixel, of the pictures that do not give their own.

**Annotation sets.** Each set is a folder holding one file per picture:

```json
{"picture": "images/plate-01.png", "note": "", "distance": 10,
 "marks": [{"x": 120.5, "y": 88, "cls": "plaque", "box": [101, 70, 140, 106],
            "outline": [[101, 88], [120, 70], [140, 88], [120, 106]]}]}
```

`picture` names the picture in the project, and Inferra finds a picture's annotations by it rather than
by the file's name, so two pictures with the same name in different folders get `plate-01.marks.json` and
`plate-01-2.marks.json`. A model's find pairs with an annotation within `distance` pixels of its centre.
`box` (`[left, top, right, bottom]`) and `outline` (`[[x, y], ...]`, at least 3 points) are optional, and
only the centre is scored. A set of Inferra's own files kept elsewhere may be listed under `external`, with
the format `marks`: Inferra reads it, but it never writes into a folder outside the project. Annotations in
another tool's format are not read from there: import them (see below). Until you do, the status bar says
that the set is not shown.

**The status bar** along the bottom of the page says what the open project holds, such as "Demo: 1
picture, 1 video, 1 annotation set, 1 model". When a picture folder, an annotation set, another file or a
model that the project file names cannot be found, for example because its drive is not plugged in, the
bar shows a warning with the number of missing items and where Inferra looked for the first one. Click it
for a list of every missing item, internal or external, with the full path where Inferra looked, and of
any other problem with its reason, such as annotation files whose picture is no longer in the project.
Those files are kept, and their annotations show again when the picture is back. The rest of the project
still opens. A damaged project file affects only its own project: when it cannot be read, that project is
listed with the reason, and Inferra does not write to it until the file is repaired.

The folder button beside the project picker makes a new project, opens a project folder from anywhere, or
closes the open project. Every project folder in Inferra's data folder is always listed; a folder copied
there while Inferra runs is listed at once, and Inferra prepares it at its next start. A project folder
kept elsewhere is listed once you open it. A folder without a project file gets one, with the whole folder
as its pictures (`"images": ["./"]`), and nothing in it moves. Only a project kept elsewhere can be
closed: closing takes it out of the picker and frees its files and models from memory, and its folder
stays as it is. Inferra remembers these folders in `~/.inferra/data/.projects.json`.

**Projects from Inferra 0.2** move to this layout on the first start of Inferra 0.3, once. In each project
folder in the data folder, the pictures, slides and videos directly in the folder move into `images/`
with the files beside them, and subfolders of pictures stay where they are and are listed under
`internal`. The project's `.marks.json` files move into the set `annotations/human/`, labelled "Human
annotations", and the marks that sat beside pictures kept outside the project are copied into it. The
files, models and layout of `project.json` carry over into the new project file, and `project.json` is
kept as `project.json.v1`. Nothing is deleted. When a step fails, every file is put back where it was, the
project is listed with the reason, and the next start tries again; a start after a finished move changes
nothing. A marks file whose picture cannot be found stays where it is, and the status bar names it.
Project folders outside the data folder are left as they are and listed with a note: open one again with
**Open a project folder** to bring it up to date. A data folder from Inferra 0.1 is first gathered into
project files, as Inferra 0.2 did, from each folder's `layout.json`, the files added from elsewhere
(`~/.inferra/data/.sources.json`) and the `projects` lists in the models' `model.json`, and then moved.

Files beside a picture, slide or video add to it. For a picture named `cells.png`:

| File | What it holds |
| --- | --- |
| `cells.case.json` | For each model, whether this file shaped it and what its run used the file for, shown on the model's pane: `{"note": "...", "seen": {"my-model": "not seen"}, "used_as": {"my-model": "test"}}`. `seen` is `seen` (the file trained the model, or helped choose it, such as when its training stopped), `not seen` or `may have been seen`. `used_as` may be left out. When present it is `training`, `validation`, `test` or `training or validation`. The badge on the pane names the file's set for that model: Training set, Training or validation set, Validation set, Test set, Held out from this model, or Set unknown. Point at it, or reach it with the Tab key, to read what that means and the note. Videos may have one too. |
| `cells.png.json` | The picture's resolution in micrometres per pixel: `{"mpp": 0.25}`. It lets the card give an area and a density. Slides usually carry their own. |

Another program can prepare a research project's pictures, ground truth and models for Inferra in a
hand-over folder; [docs/export-contract.md](docs/export-contract.md) describes it, and `inferra project`
turns it into a project (below).

### A project from a hand-over folder

```
uv run inferra project D:/exports/plates/inferra
```

`inferra project <hand-over folder> [--data <folder>]` makes an Inferra project from a hand-over folder, or
brings up to date the project it made from that export before. `--data` names the data folder, as when
Inferra starts. Inferra may be running or not, since the command does not start it. A running Inferra
picks up the new or updated project within 5 seconds, and the page shows it the next time it loads the list
of projects.

A hand-over folder may carry labels for the whole picture in its marks files and, for each model, the stored
answers of the model's run (folder format 2). The command then lists each model's answers in the project, also
for a model that has no model folder and so cannot run here. A folder written for an earlier Inferra (folder
format 1) is read as before.

It checks the whole folder before it writes anything: the manifest, the limits, the names and paths, and
that every picture, case file, marks file and answers file is there, each picture with its listed size. A folder that fails a check is
refused with the reason, and nothing is written. The project lists the pictures and the model folders where
they are, and the ground truth as an annotation set labelled "Reference standard". Nothing is copied.
Nothing is written in the hand-over folder or the model folders either. A model folder that is missing, or whose
`model.json` Inferra cannot read, is left out with a warning and tried again at the next run. A model the
exporter did not check is offered like any other and marked "not checked by the exporter".

A second run finds the project by the export's id and ignores the path, so the same export copied to
another drive updates the same project. When nothing changed, it writes nothing. Otherwise it replaces only what it
wrote: the pictures, the reference set, and the models that joined or left the export. Your note, the
files, sets and models you added, a new label for the reference set, and a model you removed in Project
settings all stay as they are. An update that would give a list more than 500 entries is refused.

The command answers with one line of JSON, for example `{"ok": true, "outcome": "created", "project":
"20261209a", "name": "Plaque study: plates", "folder": "...", "revision": "...", "pictures": 3, "models":
["unet"], "warnings": []}`, where `outcome` is `created`, `updated` or `unchanged`. It exits with 0 when it
succeeds and with 2 when it refuses the hand-over folder, giving `"ok": false` and the `"reason"`. Any other
failure exits with 1. That includes wrong arguments.

It looks for the project among the projects in the data folder and the projects outside it that Inferra
has open. A project outside the data folder that you closed is not found, so a second run makes a new
project. Open that folder again with **Open a project folder** first.

A Python model runs its own code when you use it. Treat a hand-over folder from someone else with the same
care as a model folder from someone else.

**Importing annotations.** Part 2 of the New project and Project settings window takes over annotations
made with other tools: Inferra's own `.marks.json` files, CSV files of points, COCO JSON, QuPath GeoJSON,
and instance masks (PNG or TIFF pictures where 0 is background and each object has its own number). Add a
file or a folder, and the window reads it against the project's pictures and says how many objects of
each class it found, which pictures got none, and which annotated names fit no picture, before anything
is written. The annotations go into the set named in the **Annotation set** field: "Human annotations"
unless you pick another of the project's sets or type a new label, which makes a new set in
`annotations/`. A picture that has annotations in that set already keeps them unless you tick the box to
replace them. Each object keeps the shapes its file gives it, with outlines simplified to at most 200
points. COCO JSON keeps each object's box, and as its outline its polygon (the largest piece, when the
polygon has several) or the traced outline of its run-length mask. QuPath GeoJSON keeps a polygon's outer
ring as its outline, and for a MultiPolygon the outer ring of its largest polygon. An instance mask keeps
each object's box and the traced outline of its largest piece. Inferra's own files keep the boxes and
outlines they hold, and a CSV gives points. The window says which shapes it read. Each object is still
scored by its centre, worked out as before: a box's centre, an outline's area-weighted centre with holes
taken out (so the centre of a ring or a crescent can lie outside the shape), or the centre of a mask
object's pixels. So that one file cannot stall Inferra, a mask whose objects are spread over too much of
the picture to trace keeps every object as a point, and a COCO file with very many large masks keeps the
rest of its objects as boxes; the window warns when this happens. Annotations are matched to pictures by
file name, ignoring capitals and extension. A CSV needs a header with `x` and `y` (or `centroid_x` and
`centroid_y`), and may add a class column (`class`, `cls`, `label`, `type` or `name`) and a picture
column (`image`, `file`, `filename` or `picture`). Coordinates are full-resolution pixels from the
picture's top-left corner. A mask's class is its folder's name without `_masks` (`nucleus_masks` gives
`nucleus`); add several mask folders at once to give each picture all their classes. A mask that gives
every object the same value is split into connected pieces, which needs the model libraries, and objects
that touch then count as one. A picture listed with no objects is imported as marked with nothing on it,
so everything a model finds there counts as wrong.

## Open a project from Claude Code or another program

**In Claude Code.** Inferra comes with a plugin for Claude Code. Install it once:

```
/plugin marketplace add ekmungi/inferra
/plugin install inferra@inferra
```

Then say "open this project in Inferra", "open plates in Inferra" or "show plates in Inferra", or, for a
research project, "export this project to Inferra". The plugin needs [uv](https://docs.astral.sh/uv/getting-started/installation/)
and the `inferra` command, which its setup offers to install the first time:

```
uv tool install --editable "C:/path/to/your/inferra/clone[models,onnx]"
```

or, without a clone, `uv tool install "inferra[models,onnx] @ git+https://github.com/ekmungi/inferra"`.

An install from a clone runs the code in that folder as it is: the `inferra` command follows whichever branch
the clone has checked out, unfinished work included, and changes when you switch branches. Check the branch
before you install, and again when Inferra behaves unlike its release:

```
git -C "C:/path/to/your/inferra/clone" branch --show-current
```

It should answer `main`. Another name is the branch you would run, and no answer means the clone is on no branch.

Step by step, "open plates in Inferra":

1. The plugin's helper reads Inferra's root folder from the key `INFERRA_DIR`, in the environment or in the
   settings file `~/.env_claude`, or uses `~/.inferra` without it. Projects are in `<root>/data` and models
   in `<root>/models`. The first time, setup offers to add the key, or to rename an older `INFERRA_DATA_DIR`
   line to it. A rename keeps a copy of the file as `~/.env_claude.inferra-backup`, unless you ask for none;
   the copy holds everything that file holds. It reads no other line of that file.
2. The helper runs `inferra open plates --data <root>/data --models <root>/models`.
3. That command finds the project called plates, starts Inferra in a window of its own when it is not
   running, and opens the project's page in a new browser tab.
4. Claude says which project is shown, whether Inferra was started, and any warnings.

"Export this project to Inferra" asks the exporter, the skill of another plugin that writes a research
project's hand-over folder, to make that folder current, then runs `inferra project` on it. The key
`INFERRA_EXPORTER_SKILL=<plugin>:<skill>` names the exporter; without it, the plugin uses the one skill of
the session that says it writes Inferra hand-over folders. Section 7 of
[docs/export-contract.md](docs/export-contract.md) describes the hand-over.

**From another program, or a terminal.**

```
inferra open <what> [--answers <model id> | --model <model id>] [--data <folder>] [--models <folder>]
             [--port <port>] [--link-only]
```

`<what>` is a hand-over folder, a folder that holds hand-over folders (such as a research project's
artifacts folder), a project's folder, or a project's id or name. The command finds the project (making or
updating it from a hand-over folder first), starts Inferra when nothing answers on the port, waits until
Inferra lists the project, and opens `http://127.0.0.1:<port>/?project=<id>` in a new browser tab.
`--link-only` gives the address without opening a tab. On Windows the started Inferra gets a minimised
window of its own and keeps running after the command ends; close that window to stop it. On macOS and
Linux the command does not start Inferra, and answers with the command line that does.

It answers with one line of JSON, for example `{"ok": true, "outcome": "opened", "project": "20261212a",
"name": "Plaque study: plates", "link": "http://127.0.0.1:8800/?project=20261212a", "started": true,
"update": "created", ...}`, and exits with 0, with 2 for an answer you can act on (such as a choice between
projects, an export that is not complete, or another program on the port), or with 1. Section 8 of
[docs/export-contract.md](docs/export-contract.md) lists every answer.

With `--answers <model id>`, such as `--answers exp-001-run-003`, the page opens on that run's stored answers beside
the human annotations, and the address ends in `&answers=<model id>`. A project that does not hold them is refused,
with the runs it does hold.

With `--model <model id>`, such as `--model exp-007-run-002-onnx`, the page opens with that one model chosen and the
menu for adding a picture open, so you can try a model on a picture of your own: add it, then press the arrow
beside the model's name. The id is
the name of the model's folder, and the address ends in `&model=<model id>`. A model that the project does not offer,
whose folder is missing, or that cannot run is refused with a sentence that says so.

The address works on its own too: `http://127.0.0.1:8800/?project=<id>` opens the page on that project. A
running Inferra describes itself at `/api/version` with its `version`, its `data` folder and its process
id, `pid`.

**Checking a model as Inferra runs it.**

```
inferra model check <model folder> --pictures <folder> --out <file> [--device auto|cuda|cpu]
```

runs a model folder on every PNG picture of a folder, each picture whole, and writes what it finds to one
JSON file. It exits with 2 when the model is at fault, and with 1 when the check could not run, such as a
picture that cannot be read or a library that is not installed. Section 6 of the contract describes the
file.

## Your models

A model is a folder holding a `model.json` and a Python file, or, for a model exported to ONNX, a
`model.json` and the `.onnx` file (see [Models exported to ONNX](#models-exported-to-onnx)). Put the folder in `~/.inferra/models`,
or press the chip button beside the model list to add a model folder from anywhere; the model then
joins the open project. The quickest start
is to copy [`inferra/examples/blob-finder`](inferra/examples/blob-finder) and change it.

`model.json`:

```json
{
  "name": "Car finder",
  "description": "Finds cars and lorries in street video.",
  "adapter": "detector.py:CarFinder",
  "classes": ["car", "lorry"],
  "target_classes": ["car"],
  "colors": {"car": "#22d3ee", "lorry": "#4ade80"},
  "count_label": "cars",
  "projects": ["traffic"],
  "weights": "model.pt",
  "options": {"threshold": 0.4}
}
```

Only `adapter` is required. `target_classes` are the classes the card's headline counts (all classes
when left out). `projects` (Inferra 0.1 called it `use_cases`) is read only once, when Inferra gathers
the projects of an Inferra 0.1 data folder into project files; after that, each project file lists its
own models. `weights` names a file in the folder; the model
is listed as unable to run until that file is there. `mpp` (micrometres per pixel) is for microscopy
models: Inferra then rescales each region to the resolution the model was trained at. `format` is the
card's format number: 2 for a card that declares `outputs`, and 1 for any other. A card without it is read as
format 1, and a card written for a newer Inferra is listed as unable to run, with the reason.
[docs/export-contract.md](docs/export-contract.md) lists every key with its type, default and check.

A model may also give a label for the whole picture, such as a diagnosis. Its card declares the label under
`outputs` and says `"format": 2`, and its `detect` returns an object in place of the list:

```json
{"format": 2, "adapter": "classifier.py:Classifier", "classes": [],
 "outputs": [{"name": "diagnosis", "kind": "label", "classes": ["benign", "malignant"]}]}
```

```python
def detect(self, image):
    return {"labels": {"diagnosis": {"cls": "benign", "score": 0.91,
                                     "scores": {"benign": 0.91, "malignant": 0.09}}}}
```

A model may give areas in the same way: the card declares `{"name": "tissue", "kind": "areas", "classes":
["tumour", "stroma"]}`, and `detect` adds `"areas": {"tissue": <a 2-D array of class numbers>}`, where 1 is the
first class and 0 no class. The array may have any size; it covers the picture the model was shown. A network
exported to ONNX gives areas with the `areas` setting of its `onnx` block, which takes at each pixel the class
whose output channel is highest: `"areas": {"output": "tissue", "channels": [1, 2], "none_channel": 0}`.

A model may give one number for the picture: the card declares `{"name": "age", "kind": "number", "unit": "years"}`,
and `detect` adds `"numbers": {"age": 41.5}`, or `{"value": 41.5, "low": 38, "high": 45}` with the range the model
gives for it.

A model may give heat maps: the card declares `{"name": "attention", "kind": "heat"}`, and `detect` adds `"heat":
{"attention": <a 2-D array>}`, of whole numbers from 0 to 255 or of other numbers from 0 to 1. When the values are on
another scale, the card says so with `"low"`, `"high"` and `"unit"`; only an array of 8-bit whole numbers (`uint8`)
then still holds strengths from 0 to 255.

A model may give landmarks: the card declares `{"name": "hand", "kind": "landmarks", "points": ["wrist", "thumb tip"]}`,
and `detect` adds `"landmarks": {"hand": {"wrist": [120.5, 88], "thumb tip": None}}`, in the pixels of the image it was
given.

`outputs` is read only in a card that says `"format": 2`. A model that finds objects too adds `"objects": [...]`
to what it returns. The model sees the region that was
run, so a label or a number describes that region; Inferra compares it with the picture's reference only when the
run covered the whole picture. The built-in ONNX runner does not read a classifier's label yet.

`detector.py`:

```python
class CarFinder:
    def load(self, folder, device, options):
        """Called once. folder holds your weights; device is "cuda" or "cpu"; options come from model.json."""
        ...

    def detect(self, image, cancel=None):
        """image is an RGB array (height x width x 3). Return one dict per object found."""
        return [{"x": 120.5, "y": 88.0, "cls": "car", "score": 0.93, "box": [100, 70, 141, 106]}]
```

`x` and `y` are the object's centre in the image's pixels, `box` (optional) is
`[left, top, right, bottom]`, and `score` is between 0 and 1. A model may also return an `outline`,
`[[x, y], ...]` in the same pixels with at least 3 points and the first not repeated at the end. The
centre is what is counted and scored; the box and the outline are only drawn. An outline of more than 200
points is simplified, and one that cannot be read is left out with a warning while its object is kept. A
long-running `detect` may call `cancel()` now and then and stop when it returns true, so a newer run is
not kept waiting. Inferra runs one model at a time, and it keeps up to four models loaded.

A network that takes fixed-size patches can run on a region of any size with
`inferra.tiling.detect_in_patches(image, batch_fn, patch, margin)`: it cuts the region into overlapping
patches, calls `batch_fn` on batches of them, and keeps each object once.

Most AI models need PyTorch. Install it once, with the other libraries image models often use
(torchvision, scipy, scikit-image and timm):

```
uv sync --extra models
```

On Windows and Linux this installs PyTorch's build for NVIDIA graphics cards, a download of a few
gigabytes, which also runs without such a card. Then start Inferra as usual. With PyTorch installed,
Inferra gives your model the graphics card when there is one (or choose with `--device cpu`). A model
that needs another library: add it with `uv add <library>`.

**A model folder is code that runs with your rights.** Only add model folders you trust.

### Models exported to ONNX

A model exported to ONNX runs on Inferra's built-in runner and needs no Python file and no PyTorch. Install the runner once with `uv sync --extra onnx`.

**Exporting a PyTorch model.** Load the trained network in evaluation mode and pass it to `torch.onnx.export` with an example input of the shape it takes, `(1, 3, height, width)`. Name the input and the output, and mark height and width as free (`dynamic_axes`) when the network accepts any size, as fully convolutional networks such as U-Nets do. Export only the network: the resizing, normalisation and decoding that your Python code does around it are described in `model.json` instead. Check the export by running the same input through PyTorch and onnxruntime; the outputs should agree to about 0.0001. PyTorch's exporter needs the `onnx` package (`pip install onnx`).

**The model folder** holds the `.onnx` file and a `model.json` such as:

```json
{
  "name": "Cell finder (ONNX)",
  "adapter": "builtin:onnx",
  "classes": ["cell", "debris"],
  "onnx": {
    "file": "model.onnx",
    "scale": 0.5,
    "pad_multiple": 32,
    "mean": [0.485, 0.456, 0.406],
    "std": [0.229, 0.224, 0.225],
    "decode": [
      {"class": "cell", "channel": 0, "decoding": "centre_map", "activation": "sigmoid", "threshold": 0.5, "min_distance": 3,
       "area_channel": 2},
      {"class": "debris", "channel": 1, "decoding": "mask", "activation": "sigmoid", "threshold": 0.5, "min_area": 50}
    ]
  }
}
```

`name`, `classes`, `colors`, `count_label`, `mpp` and `projects` mean what they mean for any model. The `onnx` block takes these settings:

- `file`: the network, inside the model folder.
- `scale` (default 1): the size at which the picture enters the network; 0.5 halves it by averaging pixels.
- `patch` and `overlap` (default: the whole picture at once): run the network on square patches of `patch` pixels that overlap by `overlap` pixels. Use this for a network that takes a fixed size, or when whole pictures need too much memory.
- `pad_multiple` (default 1) and `pad_mode` (default `reflect`; also `edge`, `black`, `white`): pad the picture's sides up to a multiple of this number, as most U-Nets need 32.
- `channels` (`rgb` or `bgr`), `pixels` (`0-1` or `0-255`), `mean` and `std`: how the network expects its colours.
- `output`: which output to read, when the network has more than one (default: the first).
- `decode`: for each class, which output `channel` holds it and how to read it. `activation` is `sigmoid` when the network gives logits, `softmax` when its channels share each pixel among the classes, and `none` when it already gives values between 0 and 1.
  - `centre_map` makes one object at each peak above `threshold`, at least `min_distance` pixels from a stronger one. On its own it gives no size, and Inferra draws each object as a dot. When the network also outputs a map of the pixels that objects cover, name that channel in `area_channel`: each covered pixel goes to its nearest peak within the same connected patch, and each object gets the box of a circle with the area of its pixels. `area_threshold` (default 0.5) and `area_activation` (default: the entry's own `activation`) say how that map is read.
  - `mask` makes one object from each connected piece above `threshold` of at least `min_area` pixels. Its box is the rectangle around the piece, or with `"box": "circle"` the square around a circle with the piece's area, and its outline is traced around the outer edge of the piece and simplified to at most 200 points.

When a setting is wrong, the model is listed as not usable, with a reason that names the setting.

**What the runner cannot do.** It feeds one picture shaped `(1, 3, height, width)` and reads one output shaped `(1, channels, height, width)` at the input's own size. Networks that give boxes directly (detectors such as YOLO), outputs at a lower resolution, several inputs and channels-last layouts therefore need a Python adapter. Decodings beyond the two above, such as splitting touching objects with a watershed, also need a Python adapter. Shrinking uses pixel averaging, so a network trained on another resize method may see slightly different pixels.

## Options

```
uv run inferra --data D:/my-data --models D:/my-models --port 8801 --device cpu --no-browser
```

`--data` and `--models` choose other folders than `~/.inferra/data` and `~/.inferra/models`, and
`inferra project` and `inferra open` take the same options. `--pause-on-error` keeps the window open after an
error until a key is pressed; `inferra open` starts Inferra with it. The port
can also be set with the `INFERRA_PORT` environment variable. Inferra answers only on this
computer (127.0.0.1) and refuses requests from other sites.

## Tests

```
uv run pytest
```

The page's own scripts are tested in Node when Node is installed.

## Licence

MIT; see [LICENSE](LICENSE). Inferra includes [OpenSeadragon](https://openseadragon.github.io), under
its BSD licence ([`inferra/static/vendor/OPENSEADRAGON-LICENSE.txt`](inferra/static/vendor/OPENSEADRAGON-LICENSE.txt)).
