# Changelog
## 0.13.0 (not released yet)

- **A new look.** The page has one top bar, a side panel, the panes, and the pictures in a strip at the bottom, in a
  light and a dark look. The sun, the moon and the screen at the top right choose between light, dark and what the
  computer uses. The pictures stand on the same dark ground in both. The icon is now an open pod.
- **One to four panes, in the shape you want.** The buttons 1 to 4 now include three panes. Two buttons beside them
  put the panes side by side or in two rows, remembered for each number of panes. Ticking a model or a set of human
  annotations in the side panel also gives it a pane.
- **Each pane has its own run button.** The arrow beside a model's name runs that model alone, or stops it. Run all
  runs every pane. Choosing in a pane's list what another pane shows makes the two change places.
- **Stopping one run leaves the others alone.** Before, the server could only stop every run. A pane whose new run is
  stopped or fails shows the result it had before.
- **Mistakes are drawn by kind.** A missed object is a broken amber ring and a false find a pink cross, and each kind
  can be hidden. In a project with one class, a find is a white dot, and the standard class colours leave out yellow, orange and
  pink, so that amber and pink mean a mistake only. Colours chosen by a person or given by a model stay.
- **The strip shows where a model is wrong**, filters the pictures with mistakes, and searches by name. The arrow keys
  step through the pictures, and through the frames in a video.
- **All pictures and all projects as cards or as a list.** Overview above the strip shows every picture as a card, or in
  a list with the objects found, missed and found falsely by one model; each column sorts, and the worst pictures come
  first. All projects, in the menu behind the project's name, does the same for the projects. The page keeps the
  choice for each.
- **Results for found objects across a project.** A results screen replaces the results window. For stored answers it
  gives the F1 score, recall, precision and count accuracy with 95% intervals, the pictures with a mistake, the
  confusion matrix of the counts, and all models on one scale, beside the cards for labels, numbers and landmarks.
- **`inferra open --model <model id>`** opens a project with one model chosen and the menu for adding a picture open, to
  try a model on a picture of your own. A model that is missing or cannot run is refused with a sentence that says why.
- **An added picture opens at once**, the first one when you add several.
- **Metrics carry their scientific names**, such as mean absolute error (MAE), mean radial error (MRE) and IoU, and a
  click on a name says what it means and how it is computed. The values themselves are computed as before.
- **A label and a number carry their verdict in the head of the pane**, such as "annotated middle" or "3 months too high".
  A pane whose model has not run yet says so.
- **Marks stand on the centre of their pixel.** They stood half a pixel too far up and to the left, which shows on very
  small pictures only. The counts and scores are not changed by it.
- **Opening another picture keeps the whole picture in view** when the panes change their size.

## 0.12.1 (2026-12-16)

- **A new icon** in the browser tab and beside the name at the top: the frame around what the model found, on a green
  tile. The version stands below the name as before.
- **`inferra --version`** prints the version and starts nothing.
- **The plugin's setup can rename the older settings line without leaving a copy.** A copy of the settings file is
  still the default and setup says where it lies; `rename-key --no-backup` leaves none.
- **An install from a clone runs the branch the clone has checked out.** The README and the plugin's setup now say
  so and give the command that shows the branch.

## 0.12.0 (2026-12-14)

- **Landmarks.** A project may hold landmarks, the places of points that each have a name: an output of the kind
  `landmarks`, which names its points in order, and `landmarks` in the marks files. A pane draws the reference's
  points as rings and a model's as dots, joined by a thin line, and its card lists each point's distance in pixels,
  and as a length when the picture's resolution is known. A point the model did not find is counted beside the mean.
- **Landmarks across a project.** The results window gives the mean and largest distance, each point's distances, the
  share within the distance the project calls right, and the pictures with the largest mean distance first.
- **Landmarks from a model.** A Python model whose card declares an output of the kind `landmarks` returns
  `landmarks` beside its objects, and `inferra model check` writes them.
- The list of human annotations names the outputs a set holds beside labels, such as a number or landmarks.
- The contract's formats stay 2. An Inferra before 0.12 skips a landmarks output with a warning.

## 0.11.0 (2026-12-14)

- **Heat maps.** A project may hold heat maps, a strength for each pixel, such as how much a model looked at each
  place: an output of the kind `heat`, and an 8-bit grey picture beside the marks file that names it under `heat`.
  A pane draws one at a time in one colour over the picture, more solid where it is stronger. Its card chooses the
  map and shows a legend, and two sliders under Display set how strongly it is drawn and the share of the strongest
  below which nothing is drawn. Nothing scores a heat map, and the card says so.
- **Heat maps from a model.** A Python model whose card declares an output of the kind `heat` returns `heat` beside
  its objects, and `inferra model check` writes each map whole.
- The contract's formats stay 2. An Inferra before 0.11 skips a heat output with a warning.

## 0.10.0 (2026-12-14)

- **A number for the whole picture.** A project may hold one value for each picture, such as an age or a count,
  with its unit: an output of the kind `number`, and the `numbers` key of a marks file. The card shows the
  model's number, its range when the model gives one, and its difference from the reference. Stored answers open
  a window across the project's pictures with the mean absolute error, the mean difference, the range that about
  95% of the differences are expected in, a plot of the model against the reference, and the largest errors.
- **Numbers from a model.** A Python model whose card declares an output of the kind `number` returns `numbers`
  beside its objects, and `inferra model check` writes them.
- **Labels with steps.** A label output may say that its classes are in order (`"ordered": true`). The window
  across the pictures then says how many answers are right or one step off, and the quadratic weighted kappa.
- Stored answers with several outputs get a button for each in the card, where only the first label had one.
- A confidence that a Python model gives as a numpy number is kept; it was dropped without a word.
- The contract's formats stay 2. An Inferra before 0.10 skips a number output with a warning.

## 0.9.0 (2026-12-14)

- **Open a project on the answers of one run.** Another program, such as a dashboard of experiments, can send a
  reader to what one run answered: `inferra open <what> --answers <model id>`, or the address
  `/?project=<id>&answers=<model id>`. The page shows two panes, the human annotations and that run's stored
  answers, whatever number of panes was chosen before. Until now the page opened on a project's first runs, and
  the reader had to find the run in a pane's list.
- **A run the project does not hold is refused**, with the runs it does hold (outcome `no_answers`), and a
  running Inferra before 0.9 is named (outcome `old_inferra`), because its page would show other runs.

## 0.8.0 (2026-12-13)

- **Areas, a class for each pixel.** A project may hold areas such as tumour and stroma: an 8-bit grey picture
  of class numbers beside a picture's annotations, at the picture's size or coarser, named in the marks file
  under `areas`. A pane draws them over the picture in the classes' colours; the Areas slider under Display sets
  how strongly, and each class has a box to hide it. The card lists each class's share of the picture.
- **Dice and overlap for areas.** A model's areas are compared with the chosen set's areas of the same name,
  class by class by name: the Dice score, the overlap (intersection over union) and the mean Dice. A run is
  compared inside its region, stored answers over the whole picture.
- **Areas from a model.** A Python model whose card declares an output of the kind `areas` returns a map of
  class numbers beside its objects. The built-in ONNX runner reads areas with the new `areas` setting, the class
  whose output channel is highest at each pixel. `inferra model check` writes a model's areas whole.
- **In the export contract**, areas are an output kind of format 2, with the `areas` key of a marks file and the
  lists `area_files` in the manifest; the formats stay 2. An Inferra before 0.8 skips an areas output with a
  warning, as the contract says of a kind it does not know.

## 0.7.0 (2026-12-13)

- **Pairing by how much the shapes overlap.** Until now a find paired with a human annotation only by the
  distance between their centres, so a find far too large or too small counted as correct. "Pair by how much
  the shapes overlap", under Display, pairs them when their outlines or boxes overlap by at least half
  (intersection over union), one to one, the largest overlaps first. The table adds the mean overlap of the
  pairs and the panoptic quality. Every run is compared both ways, so the box switches without running again;
  where a find or an annotation has no outline and no box, the pairs are made by distance and the card says so.
  Pairing by distance stays the default, and its scores are unchanged.
- **A model's stored objects.** Stored answers may hold the objects a model's run found, in the `marks` of its
  answers files, with their classes under `answers.classes` in the manifest. A pane that shows the stored
  answers draws them and compares them with the human annotations on the whole picture, by distance or by
  overlap. The contract's formats stay 2.

## 0.6.0 (2026-12-13)

- **A label for the whole picture, beside objects.** Until now every result and every annotation was an object
  with a centre. A marks file may now also hold `labels`: one class for the whole picture under a name, such as
  a digit or a diagnosis, so a classification project no longer needs a point in the picture's centre. A pane
  that shows the human annotations shows the picture's label, and the side panel's list of sets names it.
- **A model's stored answers.** A hand-over folder may bring what a model's own run saved for each picture, in
  `answers/<model id>/`. They are an entry of their own in a pane's list, and nothing is run for them: the card
  shows the answer, the model's confidence and whether the reference label says the same. A model may be handed
  over with stored answers and no model folder.
- **A results window across a project's pictures.** From a stored-answers card, "All pictures of this project"
  shows how many answers are correct, the accuracy with its 95% interval, macro F1, a table of reference
  classes against answered classes, each class's recall and precision, and the wrong answers with the most
  confident first. A number of the table lists its pictures, and a picture opens with one click. A picture
  without a reference label or without an answer is counted apart, never as wrong.
- **A Python model may give labels.** A card declares them under `outputs`, and `detect` may return
  `{"objects": [...], "labels": {...}}`. A run on the whole picture is compared with the reference label; a run
  on a region says that its label belongs to the region. `inferra model check` writes such a model's labels.
- **Format 2 of the export contract.** The hand-over folder, the manifest, the model card and the model check's
  output each have a format 2 for named outputs and stored answers; `docs/export-contract.md` describes them
  with a second worked example. Everything written in format 1 is read as before, a writer keeps format 1 for
  content without labels, and an output of a kind this Inferra does not show is left out with a warning in
  place of a refusal. A model card's `outputs` is read only in a card that says format 2, so a card written
  before outputs existed keeps running whatever it holds under that key. A project that holds labels or stored answers has project file format 4, which Inferra
  0.5 refuses to open; every other project file is written as before.

## 0.5.0 (2026-12-12)

- **`inferra open` shows one project, starting Inferra when needed.** Give it a hand-over folder, a folder
  that holds hand-over folders, a project's folder, or a project's id or name. It finds the project (making
  or updating it from a hand-over folder first), starts Inferra in a minimised window of its own when nothing
  answers on the port, waits until Inferra lists the project, and opens it in a new browser tab. On Windows
  the started Inferra keeps running after the command ends. It answers with one line of JSON and exits with
  0, with 2 for an answer the caller can act on, or with 1. The README and section 8 of
  [docs/export-contract.md](docs/export-contract.md) describe it.
- **A link opens the page on one project.** `http://127.0.0.1:8800/?project=<id>` opens that project, then
  tidies the address bar. An id Inferra does not list opens the page as before, with a notice.
- **A running Inferra says which data folder it uses.** `/api/version` now also gives `data` and `pid`, and
  `/api/projects?fresh=1` scans the data folder again instead of reusing the last scan.
- **`inferra model check` runs a model folder on whole pictures.** It loads the model as Inferra does, runs
  it on every PNG picture of a folder without the page's size limit, and writes the objects found to one
  JSON file. It exits with 2 when the model is at fault and with 1 when the check could not run, and writes
  nothing else, not even a compiled copy of the model's Python file.
- **A Claude Code plugin.** `/plugin marketplace add ekmungi/inferra`, then `/plugin install
  inferra@inferra`. "Open this project in Inferra" and "export this project to Inferra" then work from
  Claude Code. Its setup reads only three lines of `~/.env_claude`: `INFERRA_DIR`, the older
  `INFERRA_DATA_DIR` and `INFERRA_EXPORTER_SKILL`. On your yes it adds the `INFERRA_DIR` line or renames the
  older line to it, keeping a backup of the file, and offers to install the `inferra` command with uv.
- **`--pause-on-error`** keeps Inferra's window open after an error until a key is pressed, so the reason can
  be read.
- **Fixed: an import could make a second set with the label of a set outside the project.** In a project made
  from an export, importing annotations under "Reference standard" made a second set of that name in the
  project folder. The window and the import now refuse the label, with a message.
- **Fixed: a project on a drive that is away was made a second time.** Inferra now remembers each outside
  project's code and export. While that project's drive is unplugged, `inferra project` refuses its export
  with a message to connect the drive, instead of making a second project, and no new project takes its
  code. A folder Inferra lists that it cannot reach and knows nothing about gives a warning.

## 0.4.0 (2026-12-10)

- **`inferra project` makes a project from a hand-over folder.** Run `inferra project <hand-over folder>
  [--data <folder>]` and Inferra checks the whole folder another program exported, then lists its pictures,
  ground truth and models as a project, copying nothing. Ground truth becomes an annotation set labelled
  "Reference standard". A second run finds the same project by the export's id, writes nothing when nothing
  changed, and otherwise replaces only what it wrote, so your note, your own files, sets and models, and a
  model you removed stay as they are. The command answers with one line of JSON and exits with 0, with 2 when
  it refuses the folder, or with 1. The README and [docs/export-contract.md](docs/export-contract.md)
  describe both.
- **Project file format 3.** A project the command made carries a record of its export, and its file says
  format 3. Other projects keep format 2. Inferra 0.3 shows a format 3 project with a message that a newer
  Inferra wrote it, and opens every other project as before.
- **Saves are safe beside a second program.** Inferra and the command take the same lock file,
  `.inferra.lock`, before they write, and read the project file again once they hold it. Neither loses the
  other's change, and two projects made at the same moment get different codes. A save that waits more than
  10 seconds for the other program says so and changes nothing.
- **Project settings keeps models another program added.** Saving the window applies only the models you
  ticked or unticked, so a model the command added while the window was open stays in the project.
- **The badge names each picture's set for the pane's model.** A case file may now say what each model's run
  used the picture for, in `used_as`. The badge reads it with `seen` and shows Training set, Training or
  validation set, Validation set, Test set, Held out from this model or Set unknown. Red, amber, green and the
  new grey each have their own icon, so the badge reads without telling the colours apart. Pointing at the
  badge, or reaching it with the Tab key, shows what it means at once, with the case file's note below.
- **A model the exporter did not check is marked.** It is offered like any other, with "not checked by the
  exporter" beside its name in the pane's model menu, the side panel and Project settings. The case file's
  model names follow the export's record to each model, even when Inferra gave a model a different id.

## 0.3.5 (2026-12-09)

- **The results card and a pane's zoom, fit and move buttons keep the normal pointer.** Over a region, or
  while drawing one, the pointer showed the region's move, resize or drawing shape on top of the card and the
  buttons too, though a drag there does nothing. Buttons still show the hand.
- **Scroll bars follow Inferra's dark style.** Every scrolling area, such as the side panel, the file
  thumbnails, the results card and the project window, showed the browser's wide light scroll bar. They now
  show a thin grey one on a transparent track.

## 0.3.4 (2026-12-09)

- **A model card may name its format.** `model.json` can carry `"format": 1`. A card without it is read as
  format 1, so every model folder keeps working, and a card written for a newer Inferra is listed as unable
  to run, with a reason that names both numbers.
- **The export contract.** A new document, [docs/export-contract.md](docs/export-contract.md), describes the
  hand-over folder another program writes so that Inferra can open a research project's pictures, ground
  truth and models. It also lists every model card key with its type, default and check, and fixes the
  output of a model check that comes in a later version.

## 0.3.3 (2026-12-09)
- The toolbar **shows Inferra's version in small type under its name**, so a screenshot shows which version
  made it.

## 0.3.2 (2026-12-07)

- **One damaged file no longer stops the list of all projects.** A file can be valid JSON and still hold half
  of a character, a null character, a number that is far too large, or nesting that is far too deep. The page
  then showed no project at all, or Inferra did not start. Now each project opens as far as its files can be
  used, and all other projects open as usual. This holds for project files, annotation files, the case and
  resolution files beside a picture, model cards and Inferra's own lists.
- A path with a null character, which no path can hold, is reported in the status bar, and the rest of the
  project opens. Half of a character is shown as a question mark.
- A picture or folder whose own name holds half of a character is listed, and opening such a picture says that
  it has to be renamed. Before, such a name could stop the list of all projects.
- A model folder that cannot be reached, such as one on a network drive that refuses access, is reported as
  missing. Before, it stopped the lists of projects and models, or the start.
- A resolution or distance that is not a usable number, such as `true` or infinity, is no longer read as one.
  A model card with such an `mpp` is listed with the reason.
- Inferra reports its own version correctly again. 0.3.0 and 0.3.1 still said 0.2.0.

## 0.3.1 (2026-12-07)

- The status bar now **reports an annotation set kept outside the project that Inferra cannot show**. A
  project file may list annotations in another tool's format under `external`, such as a COCO file, or a
  folder without any `.marks.json` files. Inferra left such a set out without a word. The status bar now
  names it, with its path, and says to import it in Project settings. The original of a set you have
  imported already is not reported.

## 0.3.0 (2026-12-06)

- Each project is now **one folder with a fixed layout**: `images/` for its pictures, slides and videos,
  `annotations/` for its human annotation sets, and one project file named after the day the project was
  made, such as `project_inferra_20261206a.json`. The file has an optional `internal` section, whose paths
  are written relative to the project folder, and an optional `external` section, which holds the full
  paths of pictures and annotation sets kept elsewhere. Files added from elsewhere stay where they are.
  Models stay outside the projects, in `~/.inferra/models` or in their own folders, so several projects
  share one model.
- **Every project in the data folder is listed**, always. A project folder kept elsewhere is listed once
  you open it, and only such a project can be closed, so Close is no longer offered for a project in the
  data folder. A folder copied into the data folder while Inferra runs is listed at once, with a note that
  Inferra prepares it at the next start.
- A **status bar** along the bottom of the page says what the open project holds, such as "Demo: 1
  picture, 1 video, 1 annotation set, 1 model". When something is missing, it shows a warning with the
  count and the first missing item. The warning opens into a list of every missing item, whether an
  internal or external picture folder, annotation set or other file, or a model, each with the full path
  where Inferra looked, and of any other problem with its reason.
- **The first start moves 0.2 projects** in the data folder to the new layout, once. Pictures, slides and
  videos directly in the project folder move into `images/` with their case and resolution files;
  subfolders of pictures stay where they are and are listed in the project file. The marks files go into
  the set `annotations/human/`, together with copies of the marks of pictures kept outside the project.
  The old `project.json` is kept as `project.json.v1`, and nothing is deleted. When a step fails, every
  file is put back where it was, the project is listed with the reason, and the next start tries again;
  a second start finds nothing left to do. Project folders outside the data folder are left as they are,
  and are brought up to date when you open them again with "Open a project folder". A data folder from
  Inferra 0.1 is gathered first, as 0.2 did, and then moved.
- **Annotation sets**: a project may hold several sets of human annotations, each a folder under
  `annotations/` with one file per picture. Each file names its picture, so two pictures with the same
  name in different folders keep their annotations apart. Part 2 of the project window imports into the
  set named in its new "Annotation set" field: "Human annotations" unless you type another label, which
  makes a new set. The set records the files it was made from, their format and its classes. Inferra
  never writes into a folder outside the project.
- Objects from people and from models may carry a **box and an outline** as well as their centre. COCO
  JSON keeps polygons as outlines, boxes as boxes and run-length masks as traced outlines; QuPath GeoJSON
  keeps polygons as outlines; instance masks keep each object's box and traced outline. The built-in ONNX
  runner gives each object of a `mask` decoding its outline, and a Python model may return an `outline`.
  Outlines are simplified to at most 200 points. Only the centre is counted and scored, so counts and
  scores stay as they were.
- **The page draws these shapes**: an object's outline when it is large enough on screen, else its box,
  else the dot of a model's find or the ring of a human annotation. The Display legend has a line for
  outlines.
- **Several sets on the page**: each set of the open picture is its own entry in a pane's list, worded
  with its label, such as "Human annotations: Second reader", when the picture has more than one. When the
  project has several sets, a "Set" picker under "Show the human annotations on the models' panes" chooses
  the set that the models' panes show and are scored against. The browser remembers the choice for each
  project, and the scores follow at once. A new Human annotations section in the side panel lists the
  project's sets with their shape and their count on the open picture.
- **Dim the correct ones** draws a model's find and a human annotation that match at about a third of
  their strength, so the missed and extra ones stand out. The three display options are now remembered
  between visits.
- For people who use the **API**: `/api/media/{id}` returns `sets`, each with its id, label, shape, note,
  matching distance and marks, and `/api/detect` returns `scores`, the run compared with each set by set
  id, and `warnings`. The old `marks`, `marks_note`, `marks_distance` and `score` fields and the `paired`
  field on each object are gone. Project ids are now the project codes, such as `20261206a`, and the
  names of pictures in a project's `images/` folder start with `images/`, such as `images/spots.png`.
- **Safer files**: every project file, annotation file and project list Inferra writes goes through a
  fresh temporary file that never follows a link, and replaces the old file only once it is whole. Two
  changes to one project at the same moment both stay. Mask and COCO imports have work limits, so one file
  cannot stall Inferra: past the limit, objects keep their points or boxes without outlines, and the
  window says so.

## 0.2.0 (2026-12-04)

- The page calls a person's marks **human annotations**: in the pane list, the Display section, the colour
  and score tables and the project window.
- **Models exported to ONNX** run on a built-in runner, from their `model.json` and `.onnx` file, with no
  Python file and no PyTorch (install it with `uv sync --extra onnx`). It reads centre maps, sized from an
  area map when the network has one, and masks, boxed as rectangles or as equal-area circles. A model folder
  like this can be added in the project window like any other.
- The **Display** section now explains every shape: a ring is a person's mark, and a dot or a box is a
  model's find, shown as its box once the box is large enough on screen. Its options about marks are
  greyed out, with the reason, when the open file has no marks.
- **Annotations from other tools** come into a project through part 2 of the New project and Project
  settings window: Inferra marks, CSV files of points, COCO JSON, QuPath GeoJSON and instance masks.
  The window reads them first and says what it found per class, which pictures got nothing and which
  names fit no picture; nothing is written until the project is saved, and existing marks are kept
  unless you choose to replace them. Marks of a picture kept outside the project folder are saved in the
  project's `marks` folder.
- A **New project window** replaces the name box: one window for the name, a note, where the project
  is saved (Inferra's data folder or any other folder), its pictures, videos or slides, a resolution in
  µm per pixel, and a tick list of the models, in the order they fill the panes. **Project settings**
  opens the same window for the open project. The page still never sends a path: the server keeps
  what its own dialog chose under an id, and the window sends those ids.
- Projects can be **opened and closed** from the folder button beside the picker. Open a project folder
  from anywhere on the computer; a folder without a project file becomes a project. Closing a project
  takes it out of the picker and frees its files and models from memory; nothing on disk changes, and
  the open projects come back after a restart.
- Each project now has a **project file**, `project.json`, that holds everything it uses: its name, a
  note, the files and folders it uses from elsewhere, the models it offers, its pane layout and a
  resolution for pictures that give none. A project folder may sit anywhere on the computer, and a
  model folder may be named by its path, so `~/.inferra` need not grow with your datasets. The first
  start writes a `project.json` for every 0.1 project from its `layout.json`, `.sources.json` and the
  models' `projects` lists, deleting nothing. Files in a project folder are now listed by their names
  inside the folder (`spots.png`, not `demo/spots.png`). Files at the top of the data folder no longer
  form a "general" project. The example spot finder now appears only in the Demo project.
- **Projects** replace use cases: the tabs at the top of the side panel are now called projects.
  A model.json may say `projects`; the old `use_cases` field still works, and so does a list of added
  files saved by 0.1.
- A **New project** button beside the tabs, with a folder icon and a tooltip, makes a project folder
  from a name you type. Names that cannot be folder names, or that are taken, are refused with the
  reason.
- The plus button is now a **picture button** above the files, for adding folders and files. Adding
  a model folder has its own **chip button** beside the list of the project's models, which is new.
- Your files now live in **`~/.inferra`** (`~/.inferra/data` and `~/.inferra/models`), outside the
  code folder, so updating Inferra never touches them. `--data` and `--models` still choose other
  folders. The demo project is made once; delete it and it stays deleted.
  If you used 0.1, your files are still in the code folder's `data` folder: move them to
  `~/.inferra/data`, or start with `uv run inferra --data data`.
- A **project picker** replaces the project tabs, so any number of projects, with names of any length,
  fits on one line. Projects are listed in alphabetical order whatever the capitals.
- The panes **keep their number and their models** when you open another file. A project's
  `layout.json` sets the panes only for the first file you open in it.
- A **click no longer zooms**; the scroll wheel zooms around the pointer, and the panes follow.
- Each pane has **zoom in, zoom out, fit and move buttons** in its top right corner. Move leaves Draw
  region. The results card stays below them.
- A **black and white look** replaces the purple accent, so the picture and the marks carry the colour.
- The side panel's **sections have headings** with an icon, a title and a count, divided by thin lines.
  Files, models, display and class colours each **fold away** from their heading, and the browser
  remembers which are folded. A file with people's marks shows a small ring instead of the word Marked.
- Choosing **fewer panes stops the runs of the panes that leave the view**, so Run comes back as soon
  as the shown panes are done, instead of staying on Cancel while hidden panes run unseen.
- The toolbar's buttons have **icons**: the pane layouts, Draw region, and Run (a stop sign while it
  can be cancelled).
- An optional set of model libraries: `uv sync --extra models` installs PyTorch (on Windows and
  Linux its build for NVIDIA graphics cards), torchvision, scipy, scikit-image and timm.

## 0.1.0 (2026-12-04)

The first release.

- Open pictures, videos and whole-slide images, grouped into use cases, from the data folder or from
  anywhere on your computer with the plus button.
- Show one, two or four panes that pan and zoom together, each with its own model, and run them all on
  the same region with one press.
- Play, pause and step through a video, run the models on the frame on screen, and run them on a range
  of frames with a chart of the count per frame.
- Score each model against hand-made marks, per class, and mark which models saw a file in training.
- Add your own model as a folder with a `model.json` and a Python class; the example Spot finder needs
  no weights.
- Generated demonstration files on the first start, so the app works before you add anything.
