"""Named outputs: what a set of annotations or a model gives beside objects, each with a name and a kind.

An output is {"name", "kind"} and what its kind adds. The name tells two outputs of one kind apart, such as a
diagnosis and a grade. This Inferra shows five kinds:

- "label", one class for the whole picture, with its "classes" in the order a table shows them; "ordered": true says
  that the order is one of steps, as in a grade from 1 to 5, so that an answer can be one step off;
- "areas", a class for each pixel (inferra.areas), with its "classes" in the order of their class numbers, the first
  being number 1;
- "number", one value for the whole picture (inferra.picture_numbers), with an optional "unit" and the "low" and
  "high" ends of the values it can take;
- "heat", a strength for each pixel (inferra.heat_maps), with optionally "low" and "high", the values that its weakest
  and its strongest pixel stand for, given together, and their "unit";
- "landmarks", the places of named points (inferra.landmarks), with the "points" in the order a list shows them, and
  optionally "lines", pairs of points that are drawn joined, and "within", the distance in pixels that counts as right.

A manifest or a model card may declare an output of a kind a later Inferra shows; it is skipped and named, never
refused, so a new kind needs no new format number.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from inferra.json_files import positive_number, real_number

LABEL = "label"  # one class for the whole picture
AREAS = "areas"  # a class for each pixel
NUMBER = "number"  # one value for the whole picture
HEAT = "heat"  # a strength for each pixel
LANDMARKS = "landmarks"  # the places of named points
KINDS = (LABEL, AREAS, NUMBER, HEAT, LANDMARKS)  # the kinds this Inferra shows
AREA_CLASSES_MAX = 255  # classes of one areas output: a pixel of an areas file holds a number from 0 to 255
NAME_MAX = 80  # characters of an output's name and of a class, as a marks file allows for a class
OUTPUTS_MAX = 16  # outputs one set or one model may declare
UNIT_MAX = 40  # characters of a number's unit, enough for a compound one written out
CLASSES_MAX = 500  # classes of one label, the limit of every list in a project file


@dataclass(frozen=True)
class Output:
    """One named output: its name, its kind, and what its kind adds (see the module's description)."""

    name: str
    kind: str
    classes: tuple[str, ...] = ()
    ordered: bool = False
    unit: str = ""
    low: float | None = None
    high: float | None = None
    points: tuple[str, ...] = ()
    lines: tuple[tuple[str, str], ...] = ()
    within: float | None = None

    def to_json(self) -> dict:
        """The output as a manifest, a model card and a project file hold it: what is not said is left out."""
        return {"name": self.name, "kind": self.kind, "classes": list(self.classes),
                **({"ordered": True} if self.ordered else {}), **({"unit": self.unit} if self.unit else {}),
                **({"low": self.low} if self.low is not None else {}),
                **({"high": self.high} if self.high is not None else {}), **({"points": list(self.points)} if self.points else {}),
                **({"lines": [list(line) for line in self.lines]} if self.lines else {}),
                **({"within": self.within} if self.within is not None else {})}


def _classes(raw: object, where: str, key: str = "classes", word: str = "class") -> tuple[str, ...]:
    """A label's classes or the points of landmarks, which key and word name in a message: a list of different names
    of 1 to NAME_MAX characters. Raises ValueError otherwise."""
    if not isinstance(raw, list) or not all(isinstance(name, str) and name for name in raw):
        raise ValueError(f"{where}: {key} must be a list of names")
    if len(raw) > CLASSES_MAX:
        raise ValueError(f"{where}: it lists {len(raw)} {key}; at most {CLASSES_MAX} are allowed")
    long = next((name for name in raw if len(name) > NAME_MAX), None)
    if long is not None:
        raise ValueError(f'{where}: the {word} "{long[:40]}..." is longer than {NAME_MAX} characters')
    twice = next((name for n, name in enumerate(raw) if name in raw[:n]), None)
    if twice is not None:
        raise ValueError(f'{where}: the {word} "{twice}" is listed twice')
    return tuple(raw)


def _classed(entry: Mapping, name: str, kind: str, where: str) -> Output:
    """A label or areas as its entry declares it. Raises ValueError."""
    classes = _classes(entry.get("classes"), where)
    if kind == AREAS and len(classes) > AREA_CLASSES_MAX:
        raise ValueError(f"{where} lists {len(classes)} classes; areas hold at most {AREA_CLASSES_MAX}, the numbers one "
                         "pixel of an areas file can take")
    ordered = entry.get("ordered", False)
    if kind == LABEL and not isinstance(ordered, bool):
        raise ValueError(f"{where}: ordered must be true or false")
    return Output(name, kind, classes, ordered=kind == LABEL and ordered)


def _ends(entry: Mapping, where: str) -> tuple[float | None, float | None]:
    """An output's "low" and "high", None for one that is not given. Raises ValueError when one is no number or low
    is not below high."""
    ends = []
    for key in ("low", "high"):
        end = real_number(entry.get(key))
        if entry.get(key) is not None and end is None:
            raise ValueError(f"{where}: {key} must be a number")
        ends.append(end)
    low, high = ends
    if low is not None and high is not None and low >= high:
        raise ValueError(f"{where}: low must be below high")
    return low, high


def _numbered(entry: Mapping, name: str, kind: str, where: str) -> Output:
    """A number or a heat map as its entry declares it. Raises ValueError."""
    unit = entry.get("unit") or ""
    if not isinstance(unit, str) or len(unit) > UNIT_MAX:
        raise ValueError(f"{where}: unit must be text of at most {UNIT_MAX} characters")
    low, high = _ends(entry, where)
    if kind == HEAT and (low is None) != (high is None):
        raise ValueError(f"{where}: low and high are the two ends of one scale, so give both or neither")
    return Output(name, kind, unit=unit, low=low, high=high)


def _pointed(entry: Mapping, name: str, kind: str, where: str) -> Output:
    """Landmarks as their entry declares them. Raises ValueError."""
    points = _classes(entry.get("points"), where, "points", "point")
    if not points:
        raise ValueError(f"{where}: points must name at least one point")
    lines = entry.get("lines") or []
    if (not isinstance(lines, list) or len(lines) > CLASSES_MAX
            or not all(isinstance(line, list) and len(line) == 2 and all(point in points for point in line) for line in lines)):
        raise ValueError(f"{where}: lines must be a list of at most {CLASSES_MAX} pairs of its points")
    within = entry.get("within")
    if within is not None and positive_number(within) is None:
        raise ValueError(f"{where}: within must be a number of pixels above 0")
    return Output(name, kind, points=points, lines=tuple(map(tuple, lines)), within=positive_number(within))


READERS: dict[str, Callable[[Mapping, str, str, str], Output]] = {LABEL: _classed, AREAS: _classed, NUMBER: _numbered,
                                                                    HEAT: _numbered, LANDMARKS: _pointed}


def read_outputs(raw: object, where: str) -> tuple[tuple[Output, ...], tuple[str, ...]]:
    """The outputs a manifest or a model card declares: those of a kind Inferra shows, and a few words for each one
    it skips, such as '"tumour" of the kind areas'.

    Raises ValueError, naming where and what is wrong, for anything but a list of at most OUTPUTS_MAX objects with
    different names, a kind, and what its kind needs.
    """
    if not isinstance(raw, list):
        raise ValueError(f"{where}: outputs must be a list")
    if len(raw) > OUTPUTS_MAX:
        raise ValueError(f"{where}: it declares {len(raw)} outputs; at most {OUTPUTS_MAX} are allowed")
    known, skipped, names = [], [], set()
    for number, entry in enumerate(raw, 1):
        name = entry.get("name") if isinstance(entry, dict) else None
        if not isinstance(name, str) or not name:
            raise ValueError(f"{where}: output {number} has no name")
        if len(name) > NAME_MAX:
            raise ValueError(f'{where}: the output name "{name[:40]}..." is longer than {NAME_MAX} characters')
        if name in names:
            raise ValueError(f'{where}: the output "{name}" is declared twice')
        names.add(name)
        kind = entry.get("kind")
        if not isinstance(kind, str) or not kind:
            raise ValueError(f'{where}: the output "{name}" must name its kind')
        if kind not in KINDS:
            skipped.append(f'"{name}" of the kind {kind[:40]}')
            continue
        known.append(READERS[kind](entry, name, kind, f'{where}: the output "{name}"'))
    return tuple(known), tuple(skipped)


def lenient_outputs(raw: object) -> tuple[Output, ...]:
    """The outputs a project file holds, each kept when it can be read and is of a kind Inferra shows; a project
    file is Inferra's own, so what cannot be read is dropped without a word, as its other fields are."""
    if not isinstance(raw, list):
        return ()
    found = []
    for entry in raw[:OUTPUTS_MAX]:
        try:
            known, _ = read_outputs([entry], "a set")
        except ValueError:
            continue
        found.extend(known)
    return tuple(found)


def classes_of(outputs: tuple[Output, ...], name: str, kind: str = LABEL) -> tuple[str, ...]:
    """The declared classes of the output of a kind called name, () when it is not declared."""
    return next((output.classes for output in outputs if output.name == name and output.kind == kind), ())


def output_of(outputs: tuple[Output, ...], name: str, kind: str) -> Output | None:
    """The declared output of a kind called name, None when it is not declared."""
    return next((output for output in outputs if output.name == name and output.kind == kind), None)


def clean_named(raw: object, clean: Callable[[object], dict | None]) -> tuple[dict[str, dict], int]:
    """The results of one kind read from a file or a model, by output name, and how many entries could not be read.

    clean reads one entry and gives None for one it cannot read. None for raw gives no results and no fault;
    anything else that is not an object counts as one unread entry. At most OUTPUTS_MAX entries are read, and each
    one beyond them counts as unread; a name is cut to NAME_MAX characters. The input is not changed.
    """
    if raw is None:
        return {}, 0
    if not isinstance(raw, Mapping):
        return {}, 1
    found, unread = {}, max(0, len(raw) - OUTPUTS_MAX)
    for name, value in list(raw.items())[:OUTPUTS_MAX]:
        read = clean(value) if isinstance(name, str) and name else None
        if read is None:
            unread += 1
        else:
            found[name[:NAME_MAX]] = read
    return found, unread
