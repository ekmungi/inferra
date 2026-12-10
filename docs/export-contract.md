# The export contract

This document describes the folder another program writes so that Inferra can open a research project's
pictures, ground truth and models: the **hand-over folder**. The program that writes it is called **the
exporter** below. Inferra only reads the folder; it never writes into it.

It also describes the model card that the exporter writes for each model (`model.json`), the result of
Inferra's model check, which the exporter reads, and what Inferra's plugin for Claude Code and the
exporter say to each other.

Some parts describe Inferra features that come in a later version: the model check and the plugin. Each
such part says so. The hand-over folder is read by Inferra's project command (section 4), and the model
card and the files beside a picture are read whenever Inferra shows a picture.

## 1. How the formats are numbered

Each format carries a number. A reader refuses a number higher than it knows, with a message that names
the number it found and the highest it reads, for example: "this export is folder format 2; this Inferra
reads folder format 1; update Inferra". A change that alters a format raises its number.

An added key keeps the format number when three things hold: the key is optional, a reader that does not
know it can ignore it, and a file without it means what it meant before. A reader ignores a case file key
it does not know. The case file's `used_as` key (section 2) was added this way, so the folder format
stays 1.

| Format | Number | Where the number is written | Written by | Read by |
|---|---|---|---|---|
| Hand-over folder: its layout, case files, marks files and licence file | 1 | `folder_format` in the manifest | the exporter | Inferra |
| Manifest | 1 | `format` in the manifest | the exporter | Inferra |
| Model card | 1 | `format` in `model.json` | the exporter, or a person writing a card by hand | Inferra |
| Model check output | 1 | `format` in the output file | Inferra | the exporter |

A `model.json` without `format` is read as format 1, so model cards written before the number existed keep
working. The exporter always writes the number. Inferra's own project file has its own number and is not
part of this contract, because only Inferra writes and reads it.

## 2. The hand-over folder (folder format 1)

Written by the exporter; read by Inferra. Inferra reads the case files and marks files whenever it shows a
picture, and the whole folder with its project command (section 4).

```
<hand-over folder>/
    manifest.json
    images/<stem>.png
    images/<stem>.case.json
    ground-truth/<stem>.marks.json
    LICENCE.md
```

A typical exporter keeps its packaged model folders beside the hand-over folder, for example
`exports/<target>/inferra/` for the hand-over folder and `exports/<target>/models/<model id>/` for the
models. The manifest names each model folder by a path relative to the hand-over folder.

- **Pictures.** Every picture is a PNG file. Two picture names may not differ only in upper and lower case
  or in Unicode form.
- **Coordinates.** Every `x` and `y` in this contract, in the marks files and in the model check's output, is
  in full-resolution picture pixels, and a coordinate is a pixel's centre counted from the centre of the
  top-left pixel: the third column from the left has x = 2, and its left edge is at x = 1.5. The exporter
  converts each project's points to this rule.
- **Files Inferra does not know** are ignored.

### The case file: `images/<stem>.case.json`

One per picture, beside it. One JSON object:

| Key | Type | Meaning |
|---|---|---|
| `source` | string | the name of the dataset the picture comes from |
| `split` | string | the split the picture comes from, such as `test` |
| `licence` | string | the dataset's licence terms |
| `note` | string, at most 400 characters | shown with the picture's set; Inferra cuts a longer note |
| `seen` | object | for each model id, `"seen"`, `"not seen"` or `"may have been seen"`: whether the picture shaped the model, by training it or by choosing it |
| `used_as` | object, optional | for each model id, `"training"`, `"validation"`, `"test"` or `"training or validation"`: what that model's run used the picture for |

The keys of `seen` and `used_as` are model ids, as section 3 defines them. Inferra cuts each key to 80
characters and reads it in lowercase.

**What `seen` means.** `seen` says whether the picture shaped the model, by training it or by choosing it:

- `"seen"`: it did, through training or validation;
- `"not seen"`: it did not;
- `"may have been seen"`: the exporter does not know.

**What `used_as` means.** Each wording says what that model's run used the picture for:

- `"training"`: the model learned from it;
- `"validation"`: it decided when training stopped or which round was kept;
- `"test"`: the run used it only to measure the model, neither to train it nor to decide when training
  stopped or which round was kept;
- `"training or validation"`: one of the two, and the exporter does not know which.

**The two go together.** An exporter that writes `used_as` for a model also writes the `seen` wording that
goes with it:

| `used_as` | `seen` |
|---|---|
| `"training"`, `"validation"`, `"training or validation"` | `"seen"` |
| `"test"` | `"not seen"` |

A model the exporter knows nothing about is left out of `used_as`, and its `seen` is `"may have been seen"`.

**The exporter writes only what it can show, and leaves out the rest.**

1. **From the run's records.** A picture gets `"test"`, with `seen` `"not seen"`, only when the run's own
   records show that its split was used neither to train the model or any model it started from, nor to
   decide when training stopped or which round was kept. A split that the run evaluated during training, to stop it or to keep a round, is
   `"validation"`.
2. **From a person's statement.** A statement that a person recorded in the exporter's settings also
   counts. It is meant for a model whose publisher names the data it trained and tested on. Pictures from
   the stated training data are `"training"`, and pictures from the stated test data are `"test"`. Any
   other picture of that model is left out of `used_as`, with `seen` `"may have been seen"`. The exporter
   keeps a copy of the statement in the manifest's `exporter` block, and may name the statement's source
   in the case file's `note`.
3. **When the evaluated split cannot be told apart.** Sometimes the exporter knows which split the run
   evaluated, but cannot tell whether that split also chose or trained the model. The exporter then leaves
   the model out of `used_as` for that split's pictures and writes `seen` `"may have been seen"`. Pictures
   of the run's other splits are `"training or validation"`, with `seen` `"seen"`.

**What Inferra shows.** Inferra shows `note` with the picture's set for the model in the pane, and drops a
`seen` or `used_as` wording that is not one of those above. When it drops a `used_as` wording, it follows
that model's `seen`. It names a picture's set "Test set" only when `used_as` is `"test"` and `seen` is
`"not seen"`; when the two disagree, it follows `seen`. An Inferra older than 0.4 ignores
`used_as` and shows `seen`, which is why the exporter always writes `seen` beside it.

### The marks file: `ground-truth/<stem>.marks.json`

One per picture, in Inferra's marks format:

```json
{"picture": "plate-01.png", "note": "Ground truth from the project's labels.", "distance": 10,
 "marks": [{"x": 120.5, "y": 88.0, "cls": "plaque"},
           {"x": 300.0, "y": 41.5, "cls": "plaque", "box": [290.0, 31.5, 310.0, 51.5]}]}
```

| Key | Type | Meaning |
|---|---|---|
| `picture` | string | the picture's file name, `<stem>.png`, without a folder. Inferra finds a picture's marks by this field, not by the file's name |
| `note` | string, optional, at most 400 characters | a note about the marks |
| `distance` | positive number | the pixels within which a found object pairs with a mark; the exporter writes 10 |
| `marks` | list | one object per mark |
| `marks[].x`, `marks[].y` | numbers | the mark's centre, as section 2 says |
| `marks[].cls` | string, at most 80 characters | the class. Only the key `cls` names a class, and every mark has one |
| `marks[].box` | four numbers, optional | `[left, top, right, bottom]`; it must hold the centre |
| `marks[].outline` | list of `[x, y]`, optional | at least 3 points |

**Class spelling.** Inferra pairs a found object with a mark by class only when the model knows every class
that the marks use, so a spelling difference silently changes what is scored. Class names in the marks
files therefore use exactly the spelling of the packaged models' `classes`. The exporter refuses to write
when a class in the marks and a class of a packaged model are the same apart from capitals, spaces or
Unicode form. When a packaged model simply does not know a class that the marks use, the exporter names the
class and the model and goes on, because a model trained on fewer classes is a fair comparison. A mark
without a class is refused.

### The licence file: `LICENCE.md`

A short paragraph under `# Licences`, then one section per dataset with its licence, and its source when the
source is known, so the folder can be read on its own. The file is for people: Inferra does not read it.

```markdown
# Licences

These pictures were exported from a research project's datasets. Each dataset keeps its own terms.

## plates-2025

- Licence: CC BY 4.0
- Source: https://example.org/plates-2025
```

## 3. The manifest (manifest format 1)

Written by the exporter; read by Inferra's project command (section 4).

`manifest.json` sits at the top of the hand-over folder: one JSON object in UTF-8.

| Field | Type | Meaning |
|---|---|---|
| `format` | 1 | the manifest format |
| `folder_format` | 1 | the hand-over folder format, which also covers the case files, marks files and licence file |
| `export_id` | string | the permanent name of this export, made once by the exporter and never reused: lowercase letters, digits and hyphens, at most 80 characters |
| `revision` | 64 hexadecimal characters | the fingerprint of the content (below) |
| `built` | string, an ISO 8601 time | when the folder was built; outside the revision |
| `producer` | string | the name and version of the program that built the folder; outside the revision |
| `project` | string | the research project's name |
| `target` | string or `null` | the target, when the project has several; it matches `^[a-z0-9][a-z0-9-]*$` |
| `name` | string, at most 60 characters | the name Inferra shows |
| `split` | string | the split the pictures come from |
| `pictures` | list, never empty | one entry per picture: `name` (`<stem>.png`), `file` (`images/<stem>.png`), `case_file` (`images/<stem>.case.json`), `case_sha256`, `size` (bytes), `sha256`, `dataset`, `width` and `height` (pixels) |
| `ground_truth` | object | `folder` (`ground-truth`), `format` (the label `marks`), `classes` (a sorted list), `files` (a list of `file` and `sha256`) |
| `licences` | list | one entry per dataset: `dataset`, `licence`, `source` |
| `models` | list | one entry per model: `id`, `folder` (relative to the hand-over folder, such as `../models/<id>`), `packaged` (true when the folder holds a `model.json` that passed the exporter's checks), `seen` (the `seen` state that every exported picture has for this model, or `"may have been seen"` when the pictures differ), `run_id` (the training run, or `null` when the exporter does not know it), `revision` (a fingerprint of the model's network file and `model.json`, made by the exporter; Inferra stores and compares it as a string, like the manifest's revision) |
| `exporter` | object | belongs to the exporter alone; readers ignore it; outside the revision |

Every `sha256` is the SHA-256 checksum of the file, as 64 lowercase hexadecimal characters.

**Pictures.** The list of pictures is never empty. A picture's `name` is the file name of its `file`,
because Inferra names a picture after its file. Its `case_file` sits beside it: `images/plate-01.png` has
the case file `images/plate-01.case.json`, because that is where Inferra reads it.

**Models.** A model whose `packaged` is false is still loaded, and Inferra marks it as not checked by the
exporter. The exporter's class check in section 2 covers at least the packaged models.

**Limits.** At most 500 pictures and at most 500 models, which is Inferra's limit for each list in a project
file; `name` at most 60 characters; class names at most 80 characters. The exporter refuses early, and
Inferra's project command refuses too.

**Model ids** are lowercase, at most 80 characters long, match `^[a-z0-9][a-z0-9._-]*$`, and are never `marks`.
Inferra names a model by its folder's name in lowercase, renames a folder called `marks`, and cuts a case
file's `seen` and `used_as` keys to 80 characters, so any other id would not match the case files' keys.

### The revision

The revision is the SHA-256 checksum of the manifest in a fixed form:

1. Leave out the top-level fields `built`, `producer`, `revision` and `exporter`. A model's own `revision`,
   inside `models`, stays, so that a changed model changes the manifest's revision.
2. Put every list in a fixed order: a list of strings by Unicode code point, and a list of objects by the
   first of the keys `name`, `file`, `dataset` and `id` that every entry carries. Entries with the same
   value keep their written order, and any other list keeps its written order.
3. Write it as JSON with the keys sorted at every level of nesting, no spaces (the separators `,` and `:`),
   and every other character as itself, in UTF-8, except the escapes JSON requires, written as Python's
   `json` module writes them.

Every path in the manifest is relative to the hand-over folder and uses forward slashes. This Python code
computes the revision:

```python
import hashlib
import json

LEFT_OUT = ("built", "producer", "revision", "exporter")
ORDER_KEYS = ("name", "file", "dataset", "id")


def in_order(value):
    """The value with every list in its fixed order."""
    if isinstance(value, dict):
        return {key: in_order(item) for key, item in value.items()}
    if isinstance(value, list):
        items = [in_order(item) for item in value]
        if all(isinstance(item, str) for item in items):
            return sorted(items)
        key = next((k for k in ORDER_KEYS if all(isinstance(item, dict) and k in item for item in items)), None)
        return sorted(items, key=lambda item: item[key]) if key else items
    return value


def revision(manifest: dict) -> str:
    kept = {key: item for key, item in manifest.items() if key not in LEFT_OUT}
    text = json.dumps(in_order(kept), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
```

Inferra treats the revision as a plain string: it stores it and compares it, and never computes it, so the
fixed form matters only to the exporter.

### Writing and reading order

The exporter removes the manifest before it rebuilds a folder, and writes the new manifest last. Inferra
reads the manifest first. A missing or unreadable manifest means that the export is being rebuilt or that
a rebuild stopped, and Inferra says: "this export is being rebuilt, or a rebuild stopped; run the export
again".

### A worked example

A hand-over folder with two pictures and one model. The checksums are those of made-up files; the revision
is what the code above gives for this manifest.

```json
{
 "format": 1,
 "folder_format": 1,
 "export_id": "plaque-study-plates-k3x9q2",
 "revision": "5aeb6b18c6765f2078100533d814dbf995eed59b606736a9eb3e32179a053a53",
 "built": "2026-12-09T15:00:00Z",
 "producer": "example-exporter 1.0",
 "project": "Plaque study",
 "target": "plates",
 "name": "Plaque study: plates",
 "split": "test",
 "pictures": [
  {
   "name": "plate-01.png",
   "file": "images/plate-01.png",
   "case_file": "images/plate-01.case.json",
   "case_sha256": "17ccb87d1d0f3fdbc7430d3bffada4bec7d1687ded2d148809899c4dad8318cc",
   "size": 482113,
   "sha256": "2dabd364013897cccceb7b1526cffb689610f8202cff6b4a8c387525982ad437",
   "dataset": "plates-2025",
   "width": 1024,
   "height": 768
  },
  {
   "name": "plate-02.png",
   "file": "images/plate-02.png",
   "case_file": "images/plate-02.case.json",
   "case_sha256": "829eeeecf6d004aae51188a98f39b8ce87872f0753ca81f8c6a1ab3f7cc47a16",
   "size": 475902,
   "sha256": "44f53bd737577450478c9be340f9bc77938f17c3df08ccdaf99144425dce9412",
   "dataset": "plates-2025",
   "width": 1024,
   "height": 768
  }
 ],
 "ground_truth": {
  "folder": "ground-truth",
  "format": "marks",
  "classes": [
   "plaque"
  ],
  "files": [
   {
    "file": "ground-truth/plate-01.marks.json",
    "sha256": "13001b76576433a317f3931531a15ee8a2ab69fbaecb4249ee716a85b777a6ec"
   },
   {
    "file": "ground-truth/plate-02.marks.json",
    "sha256": "52a4047132cc2f12cf5341e861f8b3d066851cb5ade842538917514005e4397f"
   }
  ]
 },
 "licences": [
  {
   "dataset": "plates-2025",
   "licence": "CC BY 4.0",
   "source": "https://example.org/plates-2025"
  }
 ],
 "models": [
  {
   "id": "plaque-finder",
   "folder": "../models/plaque-finder",
   "packaged": true,
   "seen": "not seen",
   "run_id": "exp-001-run-003",
   "revision": "9fc9125f6eac421d892b7b28456b3e0ec96703bf1ddfe68343078a4b45d80543"
  }
 ],
 "exporter": {
  "inputs": "d6e8588e4c83832434b4d1f967cc072116a28a396dffc26fb6ab5005af13e1c1"
 }
}
```

## 4. How Inferra's project command uses a hand-over folder

`inferra project <hand-over folder> [--data <folder>]` makes an Inferra project from a hand-over folder,
or brings up to date the project it made from that export before. `--data` names Inferra's data folder,
as it does when Inferra starts. The command does not start Inferra, and it works whether Inferra is
running or not.

- **It checks everything before it writes.** It reads the manifest first and checks each field's type, the
  limits, the names and paths, and that every listed picture, case file and marks file is there and that
  each picture has its listed `size`. It never computes a checksum or the revision, and it ignores a key it
  does not know. A folder that fails a check is refused, with the reason in plain words, and nothing is
  written, deleted or locked.
- **One project per export.** It finds the project by `export_id`, never by path. The same export given
  from another path, for example from another drive letter, updates the same project, and the project's
  entries move to the new path. A new project's folder is named after the manifest's `name`.
- **It reads the folder where it is.** Each picture is listed by its full path, so its name in Inferra is
  its file name, which is what the marks files' `picture` field gives. The `ground-truth` folder becomes an
  annotation set labelled "Reference standard", with the manifest's classes. Each model folder is listed by
  its full path. Nothing is copied, and nothing is written in the hand-over folder or the model folders.
- **Models.** A model `folder` given as a full path is refused. A model folder that is missing, or whose
  `model.json` Inferra cannot read, is left out with a warning and tried again at the next run. A model
  whose `packaged` is false is offered like any other and marked "not checked by the exporter".
- **Updates.** When the `revision` and the folder's path are unchanged, and no model was left out at the
  last run, the command writes nothing. Otherwise it replaces only what it wrote: the pictures, the
  reference set, and the models that joined or left the manifest. Whatever a person added in Inferra stays,
  and a model that a person removed stays removed.
- **Its answer.** One JSON object on standard output: `ok`, `outcome` (`created`, `updated` or `unchanged`),
  `project`, `name`, `folder`, `revision`, `pictures` (how many), `models` (the manifest's ids of the
  models the project now lists) and `warnings`. It exits with code 0 when it succeeds, with code 2 when it
  refuses the hand-over folder, with `ok` false and `reason`, and with code 1 for any other failure.

**Model ids in case files.** Inferra matches a case file's `seen` and `used_as` keys to the model folder
that the manifest names, even when Inferra's own model list gives that folder a different id, for example
because a folder of the same name also sits in Inferra's models folder and gets a short suffix. In a
project that the project command did not make, the keys are matched to Inferra's own model ids.

## 5. `model.json` format 1

Written by the exporter, or by a person writing a card by hand; read by Inferra today.

A model folder holds `model.json`, and the network file or Python file it names. A packaged model uses the
built-in ONNX runner, so its folder holds `model.json`, the `.onnx` file and any provenance file of the
exporter's; Inferra ignores files it does not know. When a card is not valid, Inferra lists the model as
unable to run, with a reason that names the key. Inferra ignores a top-level key it does not know, so an
exporter may add its own; inside the `onnx` block, an unknown setting is refused.

A **whole number** below is a JSON integer, written without a decimal point: `1`, not `1.0`.

| Key | Type | Required | Default | Check |
|---|---|---|---|---|
| `format` | whole number | no | 1 | at least 1; a higher number than this Inferra reads makes the model unable to run, with both numbers in the reason; `true` is refused |
| `adapter` | string | yes | | `"builtin:onnx"` for the built-in runner, or `"<file>.py:<ClassName>"` for a Python file inside the folder |
| `name` | string | no | the model's id | cut to 80 characters |
| `description` | string | no | `""` | cut to 400 characters |
| `classes` | list of non-empty strings | no | `["object"]` | at most 64 are read, each cut to 80 characters; anything else makes the model unable to run |
| `target_classes` | list of non-empty strings | no | the same as `classes` | the classes the headline count uses; at most 64 are read, each cut to 80 characters; anything else makes the model unable to run |
| `colors` | object from class to `"#rrggbb"` | no | `{}` | entries that are not a colour are dropped |
| `count_label` | string | no | `""` | cut to 40 characters |
| `mpp` | positive number | no | none | the micrometres per pixel the model expects; anything else makes the model unable to run |
| `options` | object | no | `{}` | passed to a Python model's `load`; anything else makes the model unable to run |
| `weights` | string | no | none | a Python model's weights file inside the folder; the model cannot run until it is there |
| `projects` | list of non-empty strings | no | `[]` | at most 64, each cut to 80 characters and read in lowercase; anything else makes the model unable to run. Used only when an Inferra 0.1 data folder is gathered into projects. `use_cases`, the name Inferra 0.1 read, is still read when `projects` is missing |
| `onnx` | object | when `adapter` is `"builtin:onnx"` | | the settings below |

A model's id is not in the card: it is the folder's name in lowercase.

### The `onnx` block

A setting the runner does not know is refused.

| Setting | Type | Default | Check |
|---|---|---|---|
| `file` | string | required | names an `.onnx` file inside the model folder |
| `scale` | number | 1 | above 0; the picture enters the network at this size, resized as PyTorch's area resize does: averaging pixels to shrink it, repeating them to enlarge it |
| `patch` | whole number | the whole picture at once | at least 1; square patches of this many pixels; a multiple of `pad_multiple` |
| `overlap` | whole number | 0 | at least 0 and smaller than `patch`; needs `patch` |
| `pad_multiple` | whole number | 1 | at least 1; the picture is padded at the bottom and right up to a multiple of it |
| `pad_mode` | `"reflect"`, `"edge"`, `"black"` or `"white"` | `"reflect"` | how the padding is filled |
| `channels` | `"rgb"` or `"bgr"` | `"rgb"` | the colour order the network takes |
| `pixels` | `"0-1"` or `"0-255"` | `"0-1"` | the value range before `mean` and `std` |
| `mean` | three numbers | `[0, 0, 0]` | in the network's colour order |
| `std` | three numbers | `[1, 1, 1]` | in the network's colour order; none may be 0 |
| `output` | string | the network's first output | the name of the output to read |
| `decode` | list of 1 to 64 entries | required | one entry per class, below |

The runner swaps the colour order when `channels` asks, divides by 255 when `pixels` is `"0-1"`, then
subtracts `mean` and divides by `std`. The network takes one input shaped `(1, 3, height, width)` in 32-bit
or 16-bit floats, and the output the runner reads is shaped `(1, channels, height, width)` at the input's own size. A
network that takes a fixed size needs `patch` set to that size.

### The `decode` entries

| Setting | For | Type | Default | Check |
|---|---|---|---|---|
| `class` | both | string | required | one of the model's `classes` |
| `channel` | both | whole number | required | at least 0; the output channel to read |
| `decoding` | both | `"centre_map"` or `"mask"` | required | `centre_map` gives one object per peak, `mask` one object per connected piece |
| `activation` | both | `"none"`, `"sigmoid"` or `"softmax"` | `"none"` | applied before the threshold |
| `threshold` | both | number | 0.5 | from 0 to below 1 when there is an activation |
| `min_distance` | `centre_map` | whole number | 1 | at least 1; network pixels within which a stronger peak hides a weaker one |
| `area_channel` | `centre_map` | whole number | none | at least 0; the channel whose map gives each peak its area, and so a box |
| `area_activation` | `centre_map` | as `activation` | the entry's own `activation` | needs `area_channel` |
| `area_threshold` | `centre_map` | number | 0.5 | needs `area_channel`; from 0 to below 1 when the area activation is not `"none"` |
| `min_area` | `mask` | whole number | 1 | at least 1; the smallest piece kept, in network pixels |
| `box` | `mask` | `"pixels"` or `"circle"` | `"pixels"` | the rectangle around the piece, or the square around a circle of its area |

A setting that does not belong to the entry's `decoding` is refused.

## 6. The model check's output (format 1)

Written by Inferra; read by the exporter. The model check comes in a later version. It runs a model folder
as Inferra would, on a folder of
pictures:

```
inferra model check <model folder> --pictures <folder> --out <file>
```

- **Success:** exit code 0 and one JSON file in UTF-8 with `format` (1), `inferra` (Inferra's version),
  `model` (its `name` and `classes` as read from `model.json`) and `pictures`. `pictures` has one entry for
  every PNG file directly in the `--pictures` folder, that is every file whose name ends in `.png` in upper
  or lower case, not in a subfolder; other files are ignored. Each entry has `picture` (the file name),
  `objects` and `warnings`. A
  picture where nothing is found has an empty `objects` list, so "found nothing" can be told from
  "skipped", and a missing entry counts as a failed check. Each object has `x`, `y`, `cls` and `score`, and
  optionally `box` and `outline`, with coordinates as section 2 says.
- **The model is refused:** exit code 2, a one-line reason on the error stream, and no output file. The
  reasons are no `model.json`, a card that is not valid, an unknown format number, a missing network file,
  or outputs the runner cannot decode.
- **Any other failure,** such as a missing pictures folder, a picture that cannot be read or wrong
  arguments: exit code 1, a reason, and no output file.

The command writes nothing but the output file. The exporter deletes any old output file before each run,
so a file left by an earlier run is never read as a pass.

## 7. Inferra's plugin and the exporter

Inferra's plugin for Claude Code comes in a later version. When a person asks it to open a research project
in Inferra, it asks the exporter to make the project's hand-over folder current:

- The plugin passes the research project, as its folder or as the name the person used, and the target when
  the project has several.
- The exporter answers with the hand-over folder's full path, its revision and whether it rebuilt the
  folder, or with a refusal and its reason in plain words, such as a dataset whose licence is not recorded.
- The plugin never runs the exporter's commands itself, and the exporter never runs Inferra's project
  command.
