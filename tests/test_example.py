"""The example model and the demonstration files it is shown with."""

import dataclasses
import json

import numpy as np

from inferra.detection import detect_region
from inferra.media import open_media
from inferra.plugins import list_models, load_detector
from inferra.samples import make_demo
from inferra.scoring import score


def example():
    spec = next(s for s in list_models(None) if s.id == "blob-finder")
    return spec, load_detector(spec, "cpu")


def test_the_demonstration_files_are_the_same_every_time(tmp_path, demo_data):
    made = make_demo(tmp_path / "again")
    assert [p.name for p in made] == ["spots.png", "moving-spots.mp4"]
    first = json.loads((demo_data / "demo" / "spots.marks.json").read_text())
    again = json.loads((tmp_path / "again" / "spots.marks.json").read_text())
    assert first == again and len(first["marks"]) == 160


def test_the_spot_finder_finds_almost_every_marked_spot_and_nothing_else(demo_picture):
    spec, detector = example()
    source = open_media(demo_picture)
    marks = json.loads(demo_picture.with_name("spots.marks.json").read_text())
    found = detect_region(source, detector, spec, 0, 0, source.width, source.height)
    result = score(marks["marks"], found["objects"], spec.classes, marks["distance"])
    every = result["rows"][-1]
    assert every["recall"] >= 0.93  # the faintest spots are meant to be missed
    assert every["precision"] >= 0.98
    assert all("box" in o and 0 <= o["score"] <= 1 for o in found["objects"])


def test_the_spot_finder_can_look_for_one_kind_only():
    spec, _ = example()
    dark_only = load_detector(dataclasses.replace(spec, options={**spec.options, "find": "dark"}), "cpu")
    canvas = np.full((200, 200, 3), 128, np.uint8)
    canvas[40:60, 40:60] = 20  # a dark square
    canvas[140:160, 140:160] = 240  # a light square
    assert [o["cls"] for o in dark_only.detect(canvas)] == ["dark spot"]


def test_the_spot_finder_ignores_a_plain_picture_and_the_picture_edge():
    _, detector = example()
    assert detector.detect(np.full((300, 300, 3), 128, np.uint8)) == []
    edge = np.full((300, 300, 3), 128, np.uint8)
    edge[:, :4] = 255  # a bright strip along the edge, as white padding would be
    assert detector.detect(edge) == []
