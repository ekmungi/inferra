# Changelog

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
