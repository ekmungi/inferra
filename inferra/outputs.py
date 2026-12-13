"""Named outputs: what a set of annotations or a model gives beside objects, each with a name and a kind.

An output is {"name", "kind", "classes"}. The name tells two outputs of one kind apart, such as a diagnosis and a
grade. This Inferra shows two kinds: "label", one class for the whole picture, whose classes are in the order a
table shows them, and "areas", a class for each pixel (inferra.areas), whose classes are in the order of their
class numbers, the first being number 1. A manifest or a model card may declare an output of a kind a later Inferra shows; it is
skipped and named, never refused, so a new kind needs no new format number.
"""

from __future__ import annotations

from dataclasses import dataclass

LABEL = "label"  # one class for the whole picture
AREAS = "areas"  # a class for each pixel
KINDS = (LABEL, AREAS)  # the kinds this Inferra shows
AREA_CLASSES_MAX = 255  # classes of one areas output: a pixel of an areas file holds a number from 0 to 255
NAME_MAX = 80  # characters of an output's name and of a class, as a marks file allows for a class
OUTPUTS_MAX = 16  # outputs one set or one model may declare
CLASSES_MAX = 500  # classes of one label, the limit of every list in a project file


@dataclass(frozen=True)
class Output:
    """One named output: its name, its kind and, for a label, its classes in order."""

    name: str
    kind: str
    classes: tuple[str, ...] = ()

    def to_json(self) -> dict:
        """The output as a manifest, a model card and a project file hold it."""
        return {"name": self.name, "kind": self.kind, "classes": list(self.classes)}


def _classes(raw: object, where: str) -> tuple[str, ...]:
    """A label's classes: a list of different names of 1 to NAME_MAX characters. Raises ValueError otherwise."""
    if not isinstance(raw, list) or not all(isinstance(name, str) and name for name in raw):
        raise ValueError(f"{where}: classes must be a list of names")
    if len(raw) > CLASSES_MAX:
        raise ValueError(f"{where}: it lists {len(raw)} classes; at most {CLASSES_MAX} are allowed")
    long = next((name for name in raw if len(name) > NAME_MAX), None)
    if long is not None:
        raise ValueError(f'{where}: the class "{long[:40]}..." is longer than {NAME_MAX} characters')
    twice = next((name for n, name in enumerate(raw) if name in raw[:n]), None)
    if twice is not None:
        raise ValueError(f'{where}: the class "{twice}" is listed twice')
    return tuple(raw)


def read_outputs(raw: object, where: str) -> tuple[tuple[Output, ...], tuple[str, ...]]:
    """The outputs a manifest or a model card declares: those of a kind Inferra shows, and a few words for each one
    it skips, such as '"tumour" of the kind areas'.

    Raises ValueError, naming where and what is wrong, for anything but a list of at most OUTPUTS_MAX objects with
    different names, a kind, and for a label its classes.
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
        classes = _classes(entry.get("classes"), f'{where}: the output "{name}"')
        if kind == AREAS and len(classes) > AREA_CLASSES_MAX:
            raise ValueError(f'{where}: the output "{name}" lists {len(classes)} classes; areas hold at most '
                             f"{AREA_CLASSES_MAX}, the numbers one pixel of an areas file can take")
        known.append(Output(name, kind, classes))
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
