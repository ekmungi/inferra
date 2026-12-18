# The export contract

This document describes the folder another program writes so that Inferra can open a research project's
pictures, ground truth and models: the **hand-over folder**. The program that writes it is called **the
exporter** below. Inferra only reads the folder; it never writes into it.

It also describes the model card that the exporter writes for each model (`model.json`), Inferra's model
check and its result, which the exporter reads, what Inferra's plugin for Claude Code and the exporter say to
each other, and how another program opens one project in Inferra.

The hand-over folder is read by Inferra's project command (section 4), and the model card and the files beside
a picture are read whenever Inferra shows a picture. The model check (section 6), the plugin (section 7) and
the `inferra open` command (section 8) come with Inferra 0.5. Labels for a whole picture, a model's stored
answers and format 2 of every format below come with Inferra 0.6. Inferra 0.7 also shows and scores the objects
of a model's stored answers, and Inferra 0.8 shows and scores areas, a class for each pixel. From Inferra 0.9
another program can open a project on the stored answers of one run (section 8).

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
| Hand-over folder: its layout, case files, marks files and licence file | 1 or 2 | `folder_format` in the manifest | the exporter | Inferra |
| Manifest | 1 or 2 | `format` in the manifest | the exporter | Inferra |
| Model card | 1 or 2 | `format` in `model.json` | the exporter, or a person writing a card by hand | Inferra |
| Model check output | 1 or 2 | `format` in the output file | Inferra | the exporter |

A `model.json` without `format` is read as format 1, so model cards written before the number existed keep
working. The exporter always writes the number. Inferra's own project file has its own number and is not
part of this contract, because only Inferra writes and reads it.

**Format 2 adds named outputs.** Until Inferra 0.6 every result was an object: a centre, a class, and maybe a
box or an outline. Format 2 lets the ground truth, a model's stored answers and a model that runs also carry
**outputs**: named results of a kind. An output is `{"name", "kind", "classes"}`. The name tells two outputs of
one kind apart, such as a diagnosis and a grade, and is at most 80 characters long. Inferra 0.6 shows the kind
`label`, one class for the whole picture, whose `classes` are in the order a table shows them. Inferra 0.8 also
shows the kind `areas`, a class for each pixel, whose `classes` are in the order of their class numbers: the first
is number 1, and 0 is no class; an areas output lists at most 255 classes. Inferra 0.9 also shows the kind
`number`, one value for the whole picture, such as an age or a count. It needs no `classes`, and may say its
`unit`, text of at most 40 characters, and `low` and `high`, the ends of the values it can take, `low` below
`high`. A label may say `"ordered": true` when its classes are steps in their order, as in a grade from 1 to 5;
Inferra 0.9 then also says how many steps the answers are off. Inferra 0.10 also shows the kind `heat`, a strength
for each pixel, such as how much a model looked at each place. It needs no `classes`, and may say `low` and `high`,
the values that its weakest and its strongest pixel stand for, always both together, and their `unit`. Inferra 0.11
also shows the kind `landmarks`, the places of named points, such as the joints of a hand. It names its `points`, a
list of different names of 1 to 80 characters, at most 500, and needs no `classes`. It may say `lines`, a list of
pairs of those names that are drawn joined, and `within`, the distance in pixels that counts as right. Objects stay as they are and need no output.

**The lowest number that carries the content.** A writer writes format 1 when its content needs no more: an
export with only objects has manifest and folder format 1, a model card without `outputs` is format 1, and the
model check writes format 1 for such a card. A reader of format 1 therefore keeps reading everything that has
no labels. A manifest that says format 1 and holds a part only format 2 has is refused.

**A kind a reader does not know is skipped.** A later Inferra shows more kinds, such as outlines in three dimensions, and
they need no new number. A reader that finds an output of a kind it does not know leaves that output out, says
which one in a warning, and reads the rest. For a hand-over folder the warning is in the project command's
answer; for a model card it comes with each of the model's results on the page and in the model check's output. A list of outputs holds at most 16 entries with different names; a
label lists at most 500 classes, each a different name of 1 to 80 characters.

## 2. The hand-over folder (folder formats 1 and 2)

Written by the exporter; read by Inferra. Inferra reads the case files and marks files whenever it shows a
picture, and the whole folder with its project command (section 4).

```
<hand-over folder>/
    manifest.json
    images/<stem>.png
    images/<stem>.case.json
    ground-truth/<stem>.marks.json
    ground-truth/<name>.png                  (folder format 2, optional: a picture's areas)
    answers/<model id>/<stem>.marks.json     (folder format 2, optional)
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
| `distance` | positive number | the pixels within which a found object pairs with a mark; 10 suits most pictures, and a small picture whose objects lie close together needs less |
| `marks` | list | one object per mark |
| `marks[].x`, `marks[].y` | numbers | the mark's centre, as section 2 says |
| `marks[].cls` | string, at most 80 characters | the class. Only the key `cls` names a class, and every mark has one |
| `marks[].box` | four numbers, optional | `[left, top, right, bottom]`; it must hold the centre |
| `marks[].outline` | list of `[x, y]`, optional | at least 3 points |
| `labels` | object, optional, folder format 2 | the picture's labels by output name, described below |
| `areas` | object, optional, folder format 2 | the picture's areas files by output name, described below |
| `numbers` | object, optional, folder format 2 | the picture's numbers by output name, described below |
| `heat` | object, optional, folder format 2 | the picture's heat map files by output name, described below |
| `landmarks` | object, optional, folder format 2 | the places of the picture's points by output name, described below |

**Labels (folder format 2).** A marks file may hold labels for the whole picture beside its objects:

```json
{"picture": "digit-0412.png", "note": "Ground truth from the project's labels.", "distance": 10, "marks": [],
 "labels": {"digit recognition": {"cls": "7"}}}
```

`labels` maps an output's name to `{"cls"}`, the class. `marks` is always there, and is an empty list for a
picture without objects. A picture without a label for an output simply has no entry for it, and Inferra then
gives no verdict for that picture. Inferra reads at most 16 labels, cuts a name and a class to 80 characters,
and reads a value that is plain text as its class. An entry it cannot read is left out. Inferra reads the labels
of any marks file it is given. The exporter writes them only into a folder of format 2, so that an Inferra before
0.6 refuses the folder and never shows its pictures without their labels.

**Areas (folder format 2).** A marks file may name, for an output of the kind `areas`, the file that holds the
picture's map of class numbers:

```json
{"picture": "slide-01.png", "marks": [],
 "areas": {"tissue": {"file": "slide-01.1.areas.png", "scale": 16}}}
```

`file` is the plain name of a PNG file in the same folder as the marks file; a name with a folder in it is not
read. The file is an 8-bit grey PNG whose pixel values are class numbers: 1 is the first class of the output, 0
is no class, and a number above the output's classes is no class either. `scale` says how many picture pixels
one pixel of the map covers, 1 when left out, so that a large picture's map stays small; the map then covers
its width times the scale by its height times the scale picture pixels from the picture's top-left corner, which
may reach past the picture when the map's last row or column covers a part of a cell. A map of more than 16,384
pixels a side, or of more than 100 million pixels in all, is not read, and neither is a grey PNG of fewer than 8
bits or one that is damaged; the picture is then shown without those areas. A model's stored answers may name areas in the same way, in
the model's answers folder, and Inferra then compares them with the ground truth's areas of the same output
name over the whole picture: for each class, by its name, the Dice score (twice the shared area over the area
of both) and the overlap (the shared area over the area of either). The two maps are compared at the pixels of
the finer one, up to 2,048 by 2,048 points over the compared part of the picture; beyond that, every n-th pixel.

**Numbers (folder format 2).** A marks file may hold, for an output of the kind `number`, the picture's value:

```json
{"picture": "hand-07.png", "marks": [], "numbers": {"age": {"value": 41.5, "low": 38.0, "high": 45.0}}}
```

`value` is the number, finite and in the output's unit. `low` and `high` are optional and belong to a model's
answer: the ends of the range its own method gives for the value. A plain number is read as its value, an entry
without a finite value is left out, and ends that run backwards are left out. Inferra compares a model's number
with the ground truth's number of the same output name: for one picture the difference, the model's value minus
the reference, and across the pictures of a project the mean absolute error, the mean difference, and the mean
difference plus and minus 1.96 standard deviations, which about 95% of the differences are expected to lie
between. A picture without a reference number is counted apart.

**Heat maps (folder format 2).** A marks file may name, for an output of the kind `heat`, the file that holds the
picture's map of strengths, in the form of an areas file:

```json
{"picture": "slide-01.png", "marks": [], "heat": {"attention": {"file": "slide-01.1.heat.png", "scale": 16}}}
```

The file is an 8-bit grey PNG beside the marks file whose pixel values are strengths, from 0, the weakest, to 255,
the strongest; a PNG with a colour palette is not used, because its values are places in the palette. `scale`, the limits of its size and what happens to a file that cannot be read are as for areas.
Inferra draws one heat map at a time over the picture and scores none: a heat map shows where, not whether an
answer is right.

**Landmarks (folder format 2).** A marks file may hold, for an output of the kind `landmarks`, the place of each of
its points in picture pixels, as an object's `x` and `y` are:

```json
{"picture": "hand-01.png", "marks": [], "landmarks": {"hand": {"wrist": [120.5, 88.0], "thumb tip": null}}}
```

A point that is `null` or not named has no place: the person did not mark it, or the model did not find it. Inferra
gives the distance between the reference's and the model's place of every point that has both, and counts a point
that the reference marks and the model has no place for as not found, outside the mean distance. A place that cannot
be read is left out.

**Two declarations of one output.** `ground_truth.outputs` and a model's `answers.outputs` may both declare an output
of the same name and kind, and should say the same. Where they differ, Inferra compares as `ground_truth` says: its
points, its distance `within` and its unit hold, and the model's declaration fills only what it leaves out. Numbers
whose two units differ are not compared, and Inferra says so.

**Stored answers (folder format 2).** The exporter may hand over what a model's own run saved for each picture,
so that Inferra shows and scores the model's answers without running it. A model's answers are marks files in
`answers/<model id>/`, one per picture, in the same format:

```json
{"picture": "digit-0412.png", "marks": [],
 "labels": {"digit recognition": {"cls": "7", "score": 0.97, "scores": {"7": 0.97, "1": 0.02}}}}
```

A model's label may add `score`, its confidence from 0 to 1, and `scores`, the confidence of each class it
reports. Inferra keeps the 64 highest. A picture the run has no answer for has no file. The exporter writes
stored answers only for the exported pictures and takes them from the run's own records; it never runs a model
to make them.

**Stored objects.** A stored-answers file may also hold the objects the model found on the picture, in `marks`,
each as a mark of the marks file with its `score`, the model's confidence, and best with its `box` or `outline`.
The model's entry in the manifest then lists the objects' classes under `answers.classes` (section 3). Inferra
0.7 shows them and compares them with the ground truth on the whole picture, as it compares a model it runs.
Inferra 0.6 reads only the labels of a stored-answers file and leaves its `marks` unread, so the formats stay 2.
The exporter hands over a picture's stored objects whole, as the run saved them, not cut at a confidence.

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

## 3. The manifest (manifest formats 1 and 2)

Written by the exporter; read by Inferra's project command (section 4).

`manifest.json` sits at the top of the hand-over folder: one JSON object in UTF-8.

| Field | Type | Meaning |
|---|---|---|
| `format` | 1 or 2 | the manifest format |
| `folder_format` | 1 or 2 | the hand-over folder format, which also covers the case files, marks files and licence file |
| `export_id` | string | the permanent name of this export, made once by the exporter and never reused: lowercase letters, digits and hyphens, at most 80 characters |
| `revision` | 64 hexadecimal characters | the fingerprint of the content (below) |
| `built` | string, an ISO 8601 time | when the folder was built; outside the revision |
| `producer` | string | the name and version of the program that built the folder; outside the revision |
| `project` | string | the research project's name |
| `target` | string or `null` | the target, when the project has several; it matches `^[a-z0-9][a-z0-9-]*$` |
| `name` | string, at most 60 characters | the name Inferra shows |
| `split` | string | the split the pictures come from |
| `pictures` | list, never empty | one entry per picture: `name` (`<stem>.png`), `file` (`images/<stem>.png`), `case_file` (`images/<stem>.case.json`), `case_sha256`, `size` (bytes), `sha256`, `dataset`, `width` and `height` (pixels) |
| `ground_truth` | object | `folder` (`ground-truth`), `format` (the label `marks`), `classes` (a sorted list of the objects' classes, empty when no picture has objects), `files` (a list of `file` and `sha256`), and in format 2 optionally `outputs`, `area_files` and `heat_files` (below) |
| `licences` | list | one entry per dataset: `dataset`, `licence`, `source` |
| `models` | list | one entry per model: `id`, `folder` (relative to the hand-over folder, such as `../models/<id>`), `packaged` (true when the folder holds a `model.json` that passed the exporter's checks), `seen` (the `seen` state that every exported picture has for this model, or `"may have been seen"` when the pictures differ), `run_id` (the training run, or `null` when the exporter does not know it), `revision` (a fingerprint of the model's network file and `model.json`, made by the exporter; Inferra stores and compares it as a string, like the manifest's revision), and in format 2 optionally `answers` (below) |
| `exporter` | object | belongs to the exporter alone; readers ignore it; outside the revision |

Every `sha256` is the SHA-256 checksum of the file, as 64 lowercase hexadecimal characters.

**Pictures.** The list of pictures is never empty. A picture's `name` is the file name of its `file`,
because Inferra names a picture after its file. Its `case_file` sits beside it: `images/plate-01.png` has
the case file `images/plate-01.case.json`, because that is where Inferra reads it.

**Models.** A model whose `packaged` is false is still loaded, and Inferra marks it as not checked by the
exporter. The exporter's class check in section 2 covers at least the packaged models.

**Outputs and stored answers (manifest format 2).** `ground_truth.outputs` lists the outputs the marks files
may carry, as section 1 describes them: `[{"name": "digit recognition", "kind": "label", "classes": ["0", "1"]}]`.
A model's entry may hold `answers`:

| Field | Type | Meaning |
|---|---|---|
| `folder` | string | the model's answers folder: exactly `answers/<model id>`, so no two models share a folder and no other folder of the export is read as answers; anything else is refused |
| `outputs` | list | the outputs the answers carry, as in `ground_truth.outputs` |
| `run` | string, optional | the run that gave the answers, when it is another than the entry's `run_id`, such as a later evaluation of the same model; for people, and Inferra does not read it |
| `files` | list | one entry per answers file: `file` (`answers/<model id>/<stem>.marks.json`) and `sha256` |
| `classes` | list of strings, optional | the classes of the objects the answers files hold in `marks`, each at most 80 characters; left out or empty when they hold labels only |
| `area_files` | list, optional | one entry per areas file of the model's answers: `file` (`answers/<model id>/<name>.png`) and `sha256` |
| `heat_files` | list, optional | one entry per heat map file of the model's answers, as in `area_files` |

`ground_truth.area_files` and `ground_truth.heat_files` list the ground truth's map files in the same way, each in
the ground-truth folder. Every listed map file must be there and must lie beside the marks files that name it.

A model with `answers` may have `"folder": null`: it has stored answers and no model folder, so Inferra shows
its answers and offers no model to run. Its `packaged` is false; a model without a folder whose `packaged` is
true is refused, and so is a model with neither a folder nor answers. Every listed answers file must be there
and must sit in the model's answers folder. At most 499 models may have answers, because each is one of a
project's 500 annotation sets and the ground truth is another. A manifest that
holds `outputs`, `answers` or a model without a folder has `format` 2 and `folder_format` 2.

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

### A second worked example: labels and stored answers

A hand-over folder of a classification project with two pictures and one training run's stored answers. The
run has no model folder. The revision is what the code above gives for this manifest.

```json
{
 "format": 2,
 "folder_format": 2,
 "export_id": "digit-study-k3x9q2",
 "revision": "7443898d87dd7a39df6ff87569f17e5fa921f78db91fc5a0c8bfb469ed9849bb",
 "built": "2026-12-13T15:00:00Z",
 "producer": "example-exporter 2.0",
 "project": "Digit study",
 "target": null,
 "name": "Digit study",
 "split": "validation",
 "pictures": [
  {
   "name": "digit-0412.png",
   "file": "images/digit-0412.png",
   "case_file": "images/digit-0412.case.json",
   "case_sha256": "17ccb87d1d0f3fdbc7430d3bffada4bec7d1687ded2d148809899c4dad8318cc",
   "size": 312,
   "sha256": "2dabd364013897cccceb7b1526cffb689610f8202cff6b4a8c387525982ad437",
   "dataset": "digits-2026",
   "width": 28,
   "height": 28
  },
  {
   "name": "digit-0977.png",
   "file": "images/digit-0977.png",
   "case_file": "images/digit-0977.case.json",
   "case_sha256": "829eeeecf6d004aae51188a98f39b8ce87872f0753ca81f8c6a1ab3f7cc47a16",
   "size": 318,
   "sha256": "44f53bd737577450478c9be340f9bc77938f17c3df08ccdaf99144425dce9412",
   "dataset": "digits-2026",
   "width": 28,
   "height": 28
  }
 ],
 "ground_truth": {
  "folder": "ground-truth",
  "format": "marks",
  "classes": [],
  "outputs": [
   {
    "name": "digit recognition",
    "kind": "label",
    "classes": ["0", "1", "2", "3", "4", "5", "6", "7", "8", "9"]
   }
  ],
  "files": [
   {
    "file": "ground-truth/digit-0412.marks.json",
    "sha256": "13001b76576433a317f3931531a15ee8a2ab69fbaecb4249ee716a85b777a6ec"
   },
   {
    "file": "ground-truth/digit-0977.marks.json",
    "sha256": "52a4047132cc2f12cf5341e861f8b3d066851cb5ade842538917514005e4397f"
   }
  ]
 },
 "licences": [
  {
   "dataset": "digits-2026",
   "licence": "CC BY 4.0",
   "source": "https://example.org/digits-2026"
  }
 ],
 "models": [
  {
   "id": "exp-001-run-003",
   "folder": null,
   "packaged": false,
   "seen": "seen",
   "run_id": "exp-001-run-003",
   "revision": "9fc9125f6eac421d892b7b28456b3e0ec96703bf1ddfe68343078a4b45d80543",
   "answers": {
    "folder": "answers/exp-001-run-003",
    "outputs": [
     {
      "name": "digit recognition",
      "kind": "label",
      "classes": ["0", "1", "2", "3", "4", "5", "6", "7", "8", "9"]
     }
    ],
    "files": [
     {
      "file": "answers/exp-001-run-003/digit-0412.marks.json",
      "sha256": "7d865e959b2466918c9863afca942d0fb89d7c9ac0c99bafc3749504ded97730"
     },
     {
      "file": "answers/exp-001-run-003/digit-0977.marks.json",
      "sha256": "4b227777d4dd1fc61c6f884f48641d02b4d121d3fd328cb08b5531fcacdabf8a"
     }
    ]
   }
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
  annotation set labelled "Reference standard", with the manifest's classes and outputs. Each model folder is
  listed by its full path. Nothing is copied, and nothing is written in the hand-over folder or the model folders.
- **Stored answers.** Each model's answers folder becomes a set of the project that names its model, in place
  of any set a person listed at that folder, which is the exporter's. The page
  lists it among the models, named by its model, and never as human annotations. A model
  without a folder is not offered as a model to run, and causes no warning.
- **An output of a kind this Inferra does not show** is left out, and a warning names it, for example: 'the
  ground truth holds the output "attention" of the kind heat, which this Inferra does not show'.
- **Models.** A model `folder` given as a full path is refused. A model folder that is missing, or whose
  `model.json` Inferra cannot read, is left out with a warning and tried again at the next run. A model
  whose `packaged` is false is offered like any other and marked "not checked by the exporter".
- **Updates.** When the `revision` and the folder's path are unchanged, and no model was left out at the
  last run, the command writes nothing. Otherwise it replaces only what it wrote: the pictures, the
  reference set, the sets of stored answers, and the models that joined or left the manifest. Whatever a person added in Inferra stays,
  and a model that a person removed stays removed.
- **Its answer.** One JSON object on standard output: `ok`, `outcome` (`created`, `updated` or `unchanged`),
  `project`, `name`, `folder`, `revision`, `pictures` (how many), `models` (the manifest's ids of the
  models the project now lists to run), `warnings`, and for an export with stored answers `answers` (the ids
  of the models that have them). It exits with code 0 when it succeeds, with code 2 when it
  refuses the hand-over folder, with `ok` false and `reason`, and with code 1 for any other failure.

**Model ids in case files.** Inferra matches a case file's `seen` and `used_as` keys to the model folder
that the manifest names, even when Inferra's own model list gives that folder a different id, for example
because a folder of the same name also sits in Inferra's models folder and gets a short suffix. In a
project that the project command did not make, the keys are matched to Inferra's own model ids.

## 5. `model.json` format 2, and format 1

Written by the exporter, or by a person writing a card by hand; read by Inferra today. A card that declares
`outputs` is format 2; any other card is format 1 and is read as it always was.

A model folder holds `model.json`, and the network file or Python file it names. A packaged model uses the
built-in ONNX runner, so its folder holds `model.json`, the `.onnx` file and any provenance file of the
exporter's; Inferra ignores files it does not know. When a card is not valid, Inferra lists the model as
unable to run, with a reason that names the key. Inferra ignores a top-level key it does not know, so an
exporter may add its own; inside the `onnx` block, an unknown setting is refused.

A **whole number** below is a JSON integer, written without a decimal point: `1`, not `1.0`.

| Key | Type | Required | Default | Check |
|---|---|---|---|---|
| `format` | whole number | no | 1 | 1 or 2; a higher number than this Inferra reads makes the model unable to run, with both numbers in the reason; `true` is refused |
| `adapter` | string | yes | | `"builtin:onnx"` for the built-in runner, or `"<file>.py:<ClassName>"` for a Python file inside the folder |
| `name` | string | no | the model's id | cut to 80 characters |
| `description` | string | no | `""` | cut to 400 characters |
| `classes` | list of non-empty strings | no | `["object"]` | the classes of the objects the model finds; at most 64 are read, each cut to 80 characters; an empty list is a model that finds no objects; anything else makes the model unable to run |
| `outputs` | list of outputs | no | `[]` | read only in a card that says `"format": 2`: the named results the model gives beside objects, as section 1 describes them; an output of a kind this Inferra does not show is passed over and named with the model's results; a list that is not valid makes the model unable to run. In a card of format 1, or without `format`, the key is ignored like any key Inferra does not know |
| `target_classes` | list of non-empty strings | no | the same as `classes` | the classes the headline count uses; at most 64 are read, each cut to 80 characters; anything else makes the model unable to run |
| `colors` | object from class to `"#rrggbb"` | no | `{}` | entries that are not a colour are dropped |
| `count_label` | string | no | `""` | cut to 40 characters |
| `mpp` | positive number | no | none | the micrometres per pixel the model expects; anything else makes the model unable to run |
| `options` | object | no | `{}` | passed to a Python model's `load`; anything else makes the model unable to run |
| `weights` | string | no | none | a Python model's weights file inside the folder; the model cannot run until it is there |
| `projects` | list of non-empty strings | no | `[]` | at most 64, each cut to 80 characters and read in lowercase; anything else makes the model unable to run. Used only when an Inferra 0.1 data folder is gathered into projects. `use_cases`, the name Inferra 0.1 read, is still read when `projects` is missing |
| `onnx` | object | when `adapter` is `"builtin:onnx"` | | the settings below |

A model's id is not in the card: it is the folder's name in lowercase.

### A Python model that gives labels (format 2)

A Python model returns from `detect(image)` the list of the objects it found. A model whose card declares
`outputs` may return one object in its place:

```json
{"objects": [{"x": 12.0, "y": 30.5, "cls": "cell", "score": 0.8}],
 "labels": {"diagnosis": {"cls": "benign", "score": 0.91, "scores": {"benign": 0.91, "malignant": 0.09}}}}
```

A model whose card declares an output of the kind `areas` may also return `"areas"`: for each such output's
name a map of class numbers, a 2-D array of whole numbers of any size, which covers the picture the model was
shown. Inferra keeps the part inside the region that was run, drops a map the card does not declare or that is
no such array, with a warning, and reads a number above the output's classes as no class. It compares the map
with each set's areas of the same output name inside the region.

A model whose card declares an output of the kind `number` may return `"numbers"`: for each such output's name a
number, or an object with `value` and optionally `low` and `high`, as section 2 gives them. The number describes
the region the model was shown, so Inferra compares it with a set's number only when the run covered the whole
picture. It drops a number that the card does not declare or that is not finite, with a warning.

A model whose card declares an output of the kind `heat` may return `"heat"`: for each such output's name a 2-D
array of any size, which covers the picture the model was shown. An array of 8-bit whole numbers
(`uint8`) holds strengths from 0 to 255, and so does any array of whole numbers when the output says no scale. Any
other array of numbers is read on the output's own scale, from its `low` to its `high`, or from 0 to 1 when the output
says neither; a value beyond an end takes that end. Inferra keeps the part inside the region that
was run, and drops a map the card does not declare or that is no such array, with a warning.

A model whose card declares an output of the kind `landmarks` may return `"landmarks"`: for each such output's name
an object from the points' names to `[x, y]` in the pixels of the image it was given, or `null` for a point it did not
find. Inferra turns the places into picture pixels. A run on a part of the picture is compared only on the points
that the reference marks inside that part. A point or an output the card does not declare is dropped, with a warning.

`objects` may be left out by a model that finds none. Each label has the shape section 2 gives for stored
answers. Inferra keeps a label only when the card declares its output as a label and lists its class; any other
label is dropped, and the run says so in a warning. The model sees the region that was run, so its label
describes that region. Inferra compares a label with the picture's reference label only when the run covered
the whole picture. A classifier on the built-in ONNX runner is not part of Inferra 0.6: the runner reads only
output maps of the picture's size.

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
| `decode` | list of 1 to 64 entries | required | one entry per class, below; may be left out or empty when `areas` is set |
| `areas` | object | none | reads areas from the output: `output`, the name of an areas output the card declares (so the card says `"format": 2`); `channels`, one different output channel for each class of that output, in the classes' order; and optionally `none_channel`, a channel that stands for no class. Each pixel gets the class whose channel holds the highest value, the first of equal ones, or no class where the none channel is highest. Any other key is refused |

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

## 6. The model check and its output (formats 1 and 2)

Written by Inferra; read by the exporter. The model check runs a model folder as Inferra runs it for display,
on a folder of pictures, so the exporter can check a packaged model before it keeps it:

```
inferra model check <model folder> --pictures <folder> --out <file> [--device auto|cuda|cpu]
```

- **What it runs.** It loads the model folder with the code Inferra uses to list and load a model, and runs
  it on every PNG file directly in the `--pictures` folder, that is every file whose name ends in `.png` in
  upper or lower case, not in a subfolder; other files are ignored. Each picture is opened as Inferra opens
  it and decoded whole first, then run as one region that covers it, through the function the page's Run
  uses, so centres, boxes, outlines and scores are computed and rounded the same way. The page's limit on the
  size of one run does not apply. Only the picture's own resolution counts (the file beside it, or the
  picture's own data); a picture without one runs as in a project without a resolution. `--device` is
  `auto` unless given, as when Inferra starts.
- **Success:** exit code 0 and one JSON file in UTF-8, written whole, with `format` (1), `inferra`
  (Inferra's version), `model` (its `name` and `classes` as read from `model.json`) and `pictures`, in name
  order. Each entry has `picture` (the file name), `objects` and `warnings` (the warnings of that picture's
  run). A picture where nothing is found has an empty `objects` list, so "found nothing" can be told from
  "skipped", and a missing entry counts as a failed check. Each object has `x`, `y`, `cls` and `score`, and
  optionally `box` and `outline`, with coordinates as section 2 says.
- **A model whose format 2 card declares outputs** gets output `format` 2: `model` also holds `outputs`, the
  card's outputs of a kind this Inferra shows, and each picture's entry also holds `labels`, the labels the
  model gave for the whole picture by output name, with the shape section 2 gives for stored answers; `{}` when
  it gave none. When the model gave areas, the entry also holds `areas`: for each output's name `png`, the map
  of class numbers as an 8-bit grey PNG in base64, every pixel as the model gave it; `region`, the picture
  pixels it covers as `[x, y, width, height]`; and `classes`. When it gave numbers, the entry also holds `numbers`. When it gave heat maps, the entry also holds `heat`, for each
  output's name the `png` of its strengths and the `region` it covers, as for areas. When it gave landmarks, the entry also holds `landmarks`, as a marks
  file does. An output of a kind this Inferra does not show is
  named in each picture's `warnings`. For any
  other model the output is format 1, exactly as before.
- **The model is refused:** exit code 2, a one-line reason on the error stream, and no output file. The
  reasons are no `model.json`, a card that is not valid, an unknown format number, a missing network or
  weights file, a network file that cannot be opened, outputs the runner cannot decode, and a model that
  fails while it loads or runs. The exporter leaves such a model out.
- **The check could not run:** exit code 1, a one-line reason on the error stream, and no output file. The
  reasons are wrong arguments, a missing pictures folder, a pictures folder without a PNG file, a picture
  that cannot be decoded, an output path that is a folder or cannot be written, a library that is not
  installed (the ONNX runtime, or any module whose import fails because it is not found, named in the
  reason), and memory that runs out. The model may be right, so the exporter may try again.

The command reads the model folder and the pictures where they are, and writes nothing but the output file,
not even a compiled copy of the model's Python file. It removes an output file left by an earlier run when it
starts, before anything can fail, so a file from an earlier run is never read as a pass.

## 7. Inferra's plugin and the exporter

Inferra's plugin for Claude Code, in the `plugins/inferra` folder of this repository, has an export skill.
When a person says "export this project to Inferra", it asks the exporter to make the research project's
hand-over folder current, then makes or updates the Inferra project from that folder:

- **How the plugin finds the exporter.** The exporter is a skill of another plugin. The key
  `INFERRA_EXPORTER_SKILL`, in the environment or in the settings file `~/.env_claude`, names it as
  `<plugin>:<skill>`. Without the key, the plugin uses the one skill of the session whose description says
  that it writes an Inferra hand-over folder for a research project. When there is none, or more than one,
  the plugin says so, names the key, and offers to take the path of a hand-over folder instead.
- **What the plugin passes.** The research project, as its folder or as the name the person used, and the
  target when the project has several.
- **What the exporter answers.** The hand-over folder's full path, its revision and whether it rebuilt the
  folder, or a refusal and its reason in plain words, such as a dataset whose licence is not recorded. The
  plugin passes a refusal on and stops.
- **What the plugin does next.** It runs `inferra project <hand-over folder> --data <root>/data` (section 4),
  where `<root>` is Inferra's root folder that the key `INFERRA_DIR` names, `~/.inferra` without it, and
  reports whether the project was created, updated or unchanged. "Open it in Inferra" then shows the project
  (section 8).
- **Who does what.** The plugin never runs the exporter's commands, never reads its code, and never writes in
  a research project's folders, its artifacts or a hand-over folder. The exporter never runs Inferra's
  project command.

## 8. Opening a project from another program

Any program can show one project in Inferra: the plugin, a dashboard of experiments, or a person in a
terminal.

**The address.** `http://127.0.0.1:<port>/?project=<id>` opens Inferra's page on one project. `<id>` is the
project's id, the `project` of the project command's answer, and `<port>` is Inferra's port, 8800 unless
Inferra was started with another. The page reads the parameter, then removes it from the address bar. An id
that Inferra does not list opens the page as usual, with a notice that says so.

**The answers of one run.** `http://127.0.0.1:<port>/?project=<id>&answers=<model id>` opens the project on the
stored answers of one model (section 4), from Inferra 0.9. `<model id>` is the `id` that the manifest gives the
model, such as `exp-001-run-003`, and capitals do not matter. The page shows two panes: the open picture's first
human annotation set, and those answers. This holds for the opening, whatever number of panes the reader chose
before; the reader can change both panes afterwards. When the project holds no stored answers of that model, the
page opens as usual, with a notice that names the model. `answers` without `project` is ignored, and so is
`answers` in an Inferra before 0.9, which then shows the project's first runs.

Two addresses tell a program about a running Inferra. `GET /api/version` answers
`{"version": "<version>", "data": "<data folder>", "pid": <process id>}`; an Inferra before 0.5 answers with
`version` only. `GET /api/projects?fresh=1` lists the projects after scanning the data folder again, because
Inferra otherwise reuses a scan for 5 seconds.

**The command.** It finds the project, starts Inferra when it is not running, and opens the address in a
new browser tab:

```
inferra open <what> [--answers <model id> | --model <model id>] [--data <folder>] [--models <folder>]
             [--port <port>] [--link-only]
```

`<what>` is tried in this order:

1. a hand-over folder, a folder whose `manifest.json` is a JSON object with `folder_format`;
2. a folder that holds hand-over folders at `exports/inferra/` or `exports/<target>/inferra/`, such as a
   research project's artifacts folder. With one, that one is used; with several, the command asks which;
3. the folder of a project Inferra lists;
4. a folder named `inferra` in an `exports` folder, or one level below it, without its manifest: its export
   is being rebuilt, or the rebuild stopped;
5. text: a project's id, else a project's whole name, else part of a name, with capitals ignored.

`--data` names Inferra's data folder; without it, the command uses the running Inferra's data folder, or
`~/.inferra/data` when none runs. `--models` names the models folder for an Inferra the command starts
(`~/.inferra/models` without it). `--port` is `INFERRA_PORT` from the environment, or 8800, unless given.
`--link-only` answers with the address and opens no tab. `--answers <model id>`, from Inferra 0.9, opens the
project on the stored answers of that model. A project that does not hold them answers `no_answers`, before
Inferra is started, and a running Inferra before 0.9 answers `old_inferra`, because its page would show other runs.
An older command does not know the option and answers `failed` with the parser's reason.

`--model <model id>`, from Inferra 0.13, opens the project with that one model in the only pane and the menu for adding
a picture open, so that a reader can try the model on a picture of their own. It cannot be given together with
`--answers`. The id is the name of the model's folder, with capitals ignored; when Inferra gave that folder a short
suffix because another one has the same name, the answer and its link carry the id with the suffix. A hand-over folder
is taken in first, so the model must be one that its manifest names with a `folder`. The running Inferra then says
whether the project offers the model (`no_model` when not) and whether its folder is there and it can run
(`model_not_ready` when not). A running Inferra before 0.13 answers `old_inferra`, because its page would ignore the
model. The page reads `/?project=<id>&model=<model id>` on its own too, and says the same in a sentence.

**What it does, step by step.**

1. It holds a lock named after the port in the system's temporary folder, so two requests at once start
   one Inferra. A second request waits up to 120 seconds for the first.
2. It asks the port's `/api/version`, directly and never through a proxy, waiting up to 5 seconds for the
   connection and 2 for the answer. A refused connection means Inferra is not running. A port that takes the
   connection but does not answer is asked again for up to 10 seconds.
3. It finds the project, reading the list of projects from disk with Inferra's own code, so a name is
   matched whether Inferra runs or not. A hand-over folder first goes through the project command (section
   4), whose refusal it passes on word for word.
4. When Inferra is not running, on Windows it starts
   `<python> -I -m inferra --data <folder> --models <folder> --port <port> --no-browser --pause-on-error`
   in a minimised console window of its own, outside the caller's job where Windows allows it, so Inferra
   keeps running after the command and its caller end. It waits up to 60 seconds for Inferra to answer.
   Closing that window stops Inferra; after an error the window stays open until a key is pressed, so the
   reason can be read. On other systems the command answers `not_running` with that command line.
5. It asks the running Inferra for a fresh list until the project is listed, with the stored answers of the
   asked model when one is asked for, for up to 15 seconds, then
   opens the address in a new browser tab, unless `--link-only` was given.

The command never stops a process. A second run with nothing changed writes nothing; the command writes
only its lock file and what the project command writes.

**Another data folder.** When `--data` names another data folder than the running Inferra's, a hand-over
folder answers `needs_restart`. A name or folder of a project the running Inferra lists opens there. One that
only the `--data` folder lists answers `needs_restart`, and one that neither lists answers `not_found` with
both folders. After `needs_restart`, the person closes the running Inferra's window, which stops any run in
progress, and asks again.

**Its answer** is one line of JSON on standard output. Every answer has `ok` and `outcome`; an answer with
`ok` false also has `reason`, in plain words.

| `outcome` | `ok` | Exit code | Other fields |
|---|---|---|---|
| `opened` | true | 0 | `project`, `name`, `link`, `started`, `update`, `data`, `warnings` |
| `ready` (with `--link-only`) | true | 0 | as `opened` |
| `needs_choice` | false | 2 | `choices` |
| `not_found` | false | 2 | `data`, `names`, and `running_data` when two folders were searched |
| `export_not_ready` | false | 2 | `folder` |
| `refused` | false | 2 | `folder` |
| `needs_restart` | false | 2 | `data`, `running_data` |
| `old_inferra` | false | 2 | `version`, `port` |
| `no_answers` | false | 2 | `answers`, the ids of the models whose stored answers the project holds |
| `no_model` | false | 2 | `models`, the ids of the models the project offers |
| `model_not_ready` | false | 2 | `model` |
| `port_busy`, `port_taken`, `busy` | false | 2 | `port` |
| `not_running` | false | 2 | `command` |
| `failed` | false | 1 | none |

`started` says whether the command started Inferra. `update` is the project command's outcome, `created`,
`updated` or `unchanged`, for a hand-over folder, and null otherwise. `link` is the address above. With
`--answers`, an answer with `ok` true also has `answers`, the model id in lowercase, and with `--model` it has `model`, the
id Inferra lists the model under.

**An example.** A dashboard runs `inferra open D:\artifacts\exports\inferra`. Inferra is not running, so a
window opens, and some seconds later the browser shows the project "Plaque study: plates". The answer is one
line:

```json
{"ok": true, "outcome": "opened", "project": "20261212a", "name": "Plaque study: plates", "link": "http://127.0.0.1:8800/?project=20261212a", "started": true, "update": "created", "data": "C:\\Users\\me\\.inferra\\data", "warnings": []}
```

**A limit.** Windows ends a started Inferra together with its caller only when the caller runs inside a job
(a group of processes that Windows ends together) that ends its processes and lets none leave it. uv and
Python's own launchers let processes leave their jobs, so Inferra stays open when the command runs through
them.
