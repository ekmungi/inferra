"""The example model and the demonstration files it is shown with."""

import dataclasses
import json
from datetime import date

import numpy as np

from inferra.detection import detect_region
from inferra.media import open_media
from inferra.plugins import list_models, load_detector
from inferra.project_file import is_code, project_files, read_project
from inferra.samples import make_demo
from inferra.scoring import score


def example():
    spec = next(s for s in list_models(None) if s.id == "blob-finder")
    return spec, load_detector(spec, "cpu")


def test_the_demonstration_files_are_the_same_every_time(tmp_path, demo_marks):
    made = make_demo(tmp_path / "again")
    assert [p.name for p in made] == ["spots.png", "moving-spots.mp4"]
    first = json.loads(demo_marks.read_text())
    again = json.loads((tmp_path / "again" / "annotations" / "human" / "spots.marks.json").read_text())
    assert first == again and len(first["marks"]) == 160
    assert first["picture"] == "images/spots.png"


def test_the_demo_is_a_format_2_project_with_one_human_set(demo_data):
    project = read_project(demo_data / "demo")
    assert project.name == "Demo" and is_code(project.id) and project.models == ("blob-finder",)
    assert project.internal.images == ("images/",)
    (human,) = project.internal.annotations
    assert (human.path, human.label, human.classes) == ("annotations/human/", "Human annotations", ("dark spot", "light spot"))


def test_the_demo_made_again_in_its_folder_keeps_its_code(tmp_path):
    make_demo(tmp_path / "demo", day=date(2026, 12, 6))
    assert read_project(tmp_path / "demo").id == "20261206a"
    make_demo(tmp_path / "demo", day=date(2026, 12, 7))
    assert [p.name for p in project_files(tmp_path / "demo")] == ["project_inferra_20261206a.json"]


def test_the_spot_finder_finds_almost_every_marked_spot_and_nothing_else(demo_picture, demo_marks):
    spec, detector = example()
    source = open_media(demo_picture)
    marks = json.loads(demo_marks.read_text())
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
