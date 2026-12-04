# Inferra

Inferra shows what an image model finds in your pictures, videos and whole-slide images. You open a
file, choose up to four models, and see each model's finds side by side on the same picture or frame,
with counts per class. When people have marked a picture by hand, Inferra also scores each model
against those marks.

It runs on your own computer, in your browser. Nothing is uploaded anywhere.

![Inferra running the example model on every frame of the demonstration video](docs/screenshot.jpg)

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

The first start makes a **Demo** project there with a generated picture of spots, the marks for it, and a
short video of moving spots. The example model, **Spot finder**, finds those spots. It is a classical
method rather than an AI model, so it needs no weights and no download, and it shows the whole model
contract in a few lines. Delete the demo folder when you no longer want it; it does not come back.

To stop Inferra, press Ctrl+C in the window where it runs.

## Use it

- **Projects** are chosen in the picker at the top of the side panel, such as Traffic or Microscopy.
  Each one is a folder with a project file and lists its own files and its own models. The folder
  button beside the picker opens a menu: **New project** opens one window for the name, a note, where
  the project is saved, its pictures, videos or slides, annotations made with other tools, a resolution,
  and the models to tick; **Project
  settings** opens the same window for the open project; and the last two items open a project folder
  or close the open project.
- **Files** appear as thumbnails; a small ring shows a file that has human annotations. One click opens a
  file in every pane. Each section of the side panel folds away from its heading.
- **Panes**: choose 1, 2 or 4 at the top. Each pane has its own model, chosen in the list above it.
  The panes pan and zoom together, and they keep their number and their models when you open another
  file. The scroll wheel zooms around the pointer; a click never zooms. Each pane's corner has zoom in,
  zoom out, fit the whole picture, and move, which leaves Draw region.
- **Run** runs every pane's model on what is on screen. To run on a smaller area, press
  **Draw region** (or hold Shift) and drag. Drag a region to move it, or drag its edges to resize it;
  Delete removes it.
- **The card** in the corner of each pane gives the count. Click it for the counts per class, with a
  box to hide or show each class.
- **Human annotations**: when a picture has them, one pane can show them, and each model's pane scores
  the model against them: precision, recall and F1 per class, with the annotations drawn as rings.
  A model's finds are dots, or boxes once a box is large enough on screen to read. The Display
  options about human annotations are greyed out for a file that has none. Inferra keeps a picture's
  human annotations in a `.marks.json` file.

### Videos

A video opens with a bar under the panes:

- **Play and pause** (or the space bar), **one frame back and forward** (or the arrow keys; Shift
  moves 10 frames), and a slider.
- **Run** runs the models on the frame on screen. After that, stepping to another frame runs them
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

Each project is a folder holding a **project file**, `project.json`. The folder may sit anywhere on your
computer; new projects go in `~/.inferra/data` unless you choose another place. The files inside the
project folder belong to the project. Press the picture button above the files to add a folder or files
from anywhere else: they stay where they are, and the project file lists their paths, so the
`~/.inferra` folder does not grow with your datasets.

```json
{
  "format": 1,
  "name": "Viral plaques",
  "note": "Plaque assays in 6-well plates",
  "mpp": null,
  "files": ["D:/datasets/plates"],
  "models": ["plaque-counter", "D:/models/plaque-counter-v2"],
  "layout": {"panes": 2, "line_up": ["marks", "plaque-counter"]}
}
```

`files` lists files and folders kept outside the project folder. `models` lists the models the project
offers, by id for a folder in `~/.inferra/models`, or by full path for a model folder kept elsewhere.
`layout` sets how many panes the project opens with and what each pane shows first; it applies to the
first file you open in the project, and after that the panes stay as you set them. `mpp` is the
resolution, in micrometres per pixel, of the pictures that do not give their own.

The folder button beside the project picker makes a new project, opens a project folder from anywhere
(a folder without a `project.json` becomes a project), or closes the open project. Closing takes the
project out of the picker and frees its files and models from memory; its folder and project file stay
as they are. Inferra remembers which projects are open, in `~/.inferra/data/.projects.json`.

Inferra 0.1 kept these settings in three other places. On its first start Inferra 0.2 writes a
`project.json` into every project folder that has none, from the folder's `layout.json`, the files added
from elsewhere (`~/.inferra/data/.sources.json`) and the `projects` lists in the models' `model.json`.
It deletes none of them, but it reads them no more.

Files beside a picture, slide or video add to it. For a picture named `cells.png`:

| File | What it holds |
| --- | --- |
| `cells.marks.json` | Hand-made marks to score the models against (pictures and slides): `{"note": "...", "distance": 10, "marks": [{"x": 120.5, "y": 88, "cls": "cell"}]}`. A model's find pairs with a mark within `distance` pixels. |
| `cells.case.json` | Whether each model saw this file in training, shown on its pane: `{"note": "...", "seen": {"my-model": "seen"}}`, with `seen`, `not seen` or `may have been seen`. Videos may have one too. |
| `cells.png.json` | The picture's resolution in micrometres per pixel: `{"mpp": 0.25}`. It lets the card give an area and a density. Slides usually carry their own. |

A picture kept outside the project folder keeps its marks in the project folder instead, as
`marks/cells-<id>.marks.json`, so Inferra writes nothing into folders it only reads from.

**Importing annotations.** Part 2 of the New project and Project settings window takes over annotations
made with other tools: Inferra's own `.marks.json` files, CSV files of points, COCO JSON, QuPath GeoJSON,
and instance masks (PNG or TIFF pictures where 0 is background and each object has its own number). Add
a file or a folder, and the window reads it against the project's pictures and says how many objects of
each class it found, which pictures got none, and which annotated names fit no picture, before anything
is written. A picture that has marks already keeps them unless you tick the box to replace them. Each
object becomes one point. A box becomes its centre. An outline becomes its area-weighted centre, with
holes taken out, so the point of a ring or a crescent can lie outside the shape. A mask object becomes
the centre of its pixels. Annotations are matched to pictures by file name, ignoring capitals and
extension. A CSV needs a header with `x` and `y` (or `centroid_x` and `centroid_y`), and may add a class
column (`class`, `cls`, `label`, `type` or `name`) and a picture column (`image`, `file`, `filename` or
`picture`). Coordinates are full-resolution pixels from the picture's top-left corner. A mask's class is
its folder's name without `_masks` (`nucleus_masks` gives `nucleus`); add several mask folders at once to
give each picture all their classes. A mask that gives every object the same value is split into
connected pieces, which needs the model libraries, and objects that touch then count as one. A picture
listed with no objects is imported as marked with nothing on it, so everything a model finds there
counts as wrong.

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
  "colors": {"car": "#22d3ee", "lorry": "#facc15"},
  "count_label": "cars",
  "projects": ["traffic"],
  "weights": "model.pt",
  "options": {"threshold": 0.4}
}
```

Only `adapter` is required. `target_classes` are the classes the card's headline counts (all classes
when left out). `projects` (Inferra 0.1 called it `use_cases`) is read only once, when Inferra 0.2
first moves an older project onto its project file; after that, each project file lists its own models. `weights` names a file in the folder; the model
is listed as unable to run until that file is there. `mpp` (micrometres per pixel) is for microscopy
models: Inferra then rescales each region to the resolution the model was trained at.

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
`[left, top, right, bottom]`, and `score` is between 0 and 1. A long-running `detect` may call
`cancel()` now and then and stop when it returns true, so a newer run is not kept waiting. Inferra
runs one model at a time, and it keeps up to four models loaded.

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
  - `mask` makes one object from each connected piece above `threshold` of at least `min_area` pixels. Its box is the rectangle around the piece, or with `"box": "circle"` the square around a circle with the piece's area.

When a setting is wrong, the model is listed as not usable, with a reason that names the setting.

**What the runner cannot do.** It feeds one picture shaped `(1, 3, height, width)` and reads one output shaped `(1, channels, height, width)` at the input's own size. Networks that give boxes directly (detectors such as YOLO), outputs at a lower resolution, several inputs and channels-last layouts therefore need a Python adapter. Decodings beyond the two above, such as splitting touching objects with a watershed or drawing an object's outline, also need a Python adapter. Shrinking uses pixel averaging, so a network trained on another resize method may see slightly different pixels.

## Options

```
uv run inferra --data D:/my-data --models D:/my-models --port 8801 --device cpu --no-browser
```

`--data` and `--models` choose other folders than `~/.inferra/data` and `~/.inferra/models`. The port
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
