"""Importing other tools' annotation files as marks: each format, picture matching and the atomic write."""

import json
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from inferra.annotations import AnnotationError, Imported, combine, detect_format, read_annotations, write_marks
from inferra.scoring import read_marks


def picture(folder: Path, name: str, size: tuple[int, int] = (60, 40)) -> Path:
    """A blank colour picture of the given (width, height)."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    Image.new("RGB", size, (255, 255, 255)).save(path)
    return path


def pictures(folder: Path, *names: str) -> dict[str, Path]:
    """The {file name: path} mapping the importer is given."""
    return {name: picture(folder, name) for name in names}


def write(path: Path, content) -> Path:
    """A text file, or a JSON file when the content is not text."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
    return path


def mask(path: Path, array: np.ndarray) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(array).save(path)
    return path


def points(imported: Imported, name: str) -> list[tuple[float, float, str]]:
    return sorted((m["x"], m["y"], m["cls"]) for m in imported.marked[name]["marks"])


def two_objects(dtype=np.uint16) -> np.ndarray:
    """A 60x40 label picture: object 1 covers x 10..13, y 4..5; object 700 covers one pixel at (30, 20)."""
    labels = np.zeros((40, 60), dtype=dtype)
    labels[4:6, 10:14] = 1
    labels[20, 30] = 700
    return labels


# Inferra's own marks files

def test_marks_files_match_their_pictures_by_stem_whatever_the_case(tmp_path):
    shown = pictures(tmp_path / "photos", "A.PNG", "b.png")
    write(tmp_path / "marks" / "a.marks.json",
          {"note": "by hand", "distance": 4, "marks": [{"x": 1, "y": 2, "cls": "spot"}, {"x": "no"}]})
    imported = read_annotations(tmp_path / "marks", shown)
    assert imported.format == "marks"
    assert imported.marked["A.PNG"] == {"note": "by hand", "distance": 4,
                                        "marks": [{"x": 1.0, "y": 2.0, "cls": "spot"}]}
    assert imported.classes == {"spot": 1} and imported.without_annotations == ["b.png"]
    assert any("1 entry" in w for w in imported.warnings)


def test_a_marks_file_without_a_list_of_marks_is_refused(tmp_path):
    path = write(tmp_path / "a.marks.json", {"note": "nothing"})
    with pytest.raises(AnnotationError, match="a.marks.json"):
        read_annotations(path, pictures(tmp_path, "a.png"))


def test_marks_beside_the_pictures_are_read_and_the_pictures_are_not_taken_for_masks(tmp_path):
    shown = pictures(tmp_path, "a.png")
    write(tmp_path / "a.marks.json", {"marks": [{"x": 3, "y": 3, "cls": "spot"}]})
    write(tmp_path / "a.case.json", {"age": "unknown"})  # another file of Inferra's; not an annotation
    assert detect_format(tmp_path) == "marks"
    assert points(read_annotations(tmp_path, shown), "a.png") == [(3.0, 3.0, "spot")]


# CSV of points

def test_a_csv_with_picture_and_class_columns_gives_each_picture_its_points(tmp_path):
    path = write(tmp_path / "all.csv",
                 "Image,Centroid_X,centroid_y,Label\ntrain/a.jpg,1.5,2,cell\nb,3,4,debris\nzzz.png,5,6,cell\n")
    imported = read_annotations(path, pictures(tmp_path, "a.png", "b.png"), distance=7)
    assert imported.format == "csv"
    assert points(imported, "a.png") == [(1.5, 2.0, "cell")] and points(imported, "b.png") == [(3.0, 4.0, "debris")]
    assert imported.unmatched == ["zzz.png"] and imported.marked["a.png"]["distance"] == 7
    assert imported.classes == {"cell": 1, "debris": 1}


def test_a_csv_without_picture_or_class_columns_uses_its_stem_and_one_class(tmp_path):
    path = write(tmp_path / "a.csv", "﻿X;Y\n1,5;2\nbad;3\n")
    imported = read_annotations(path, pictures(tmp_path, "a.png"))
    assert points(imported, "a.png") == [(1.5, 2.0, "object")]
    assert any("class column" in w and "object" in w for w in imported.warnings)
    assert any("line 3" in w for w in imported.warnings)
    assert points(read_annotations(path, pictures(tmp_path, "a.png"), cls="plaque"), "a.png")[0][2] == "plaque"


@pytest.mark.parametrize("text", ["a,b\n1,2\n", "1,2\n3,4\n", "", "x,y\nno,no\n"])
def test_a_csv_without_usable_points_is_refused(tmp_path, text):
    path = write(tmp_path / "a.csv", text)
    with pytest.raises(AnnotationError, match="a.csv"):
        read_annotations(path, pictures(tmp_path, "a.png"))


# COCO

def coco() -> dict:
    return {
        "images": [{"id": 1, "file_name": "val/a.jpg"}, {"id": 2, "file_name": "missing.png"},
                   {"id": 3, "file_name": "empty.png"}],
        "categories": [{"id": 5, "name": "plaque"}, {"id": 6, "name": "well"}],
        "annotations": [
            {"image_id": 1, "category_id": 5, "bbox": [10, 20, 4, 6]},
            {"image_id": 1, "category_id": 6, "segmentation": [[0, 0, 10, 0, 10, 10, 0, 10]]},
            {"image_id": 1, "category_id": 5, "iscrowd": 1, "bbox": [2, 2, 2, 2],
             "segmentation": {"counts": [1, 2], "size": [40, 60]}},
            {"image_id": 1, "category_id": 5, "segmentation": {"counts": "abc", "size": [40, 60]}},
            {"image_id": 2, "category_id": 5, "bbox": [0, 0, 2, 2]},
        ],
    }


def test_coco_boxes_and_outlines_become_centre_points(tmp_path):
    path = write(tmp_path / "instances.json", coco())
    imported = read_annotations(path, pictures(tmp_path, "a.png", "empty.png", "other.png"))
    assert imported.format == "coco"
    assert points(imported, "a.png") == [(3.0, 3.0, "plaque"), (5.0, 5.0, "well"), (12.0, 23.0, "plaque")]
    assert imported.marked["empty.png"]["marks"] == []  # listed with no objects: nothing is on it
    assert imported.unmatched == ["missing.png"] and imported.without_annotations == ["other.png"]
    assert any("1 object" in w and "no box or outline" in w for w in imported.warnings)


def test_coco_without_its_lists_is_refused(tmp_path):
    path = write(tmp_path / "bad.json", {"images": [], "annotations": "none"})
    with pytest.raises(AnnotationError, match="bad.json"):
        read_annotations(path, {})


# QuPath GeoJSON

def feature(kind: str, coordinates, **properties) -> dict:
    return {"type": "Feature", "geometry": {"type": kind, "coordinates": coordinates}, "properties": properties}


def square(x: float, y: float, side: float) -> list:
    return [[x, y], [x + side, y], [x + side, y + side], [x, y + side], [x, y]]


def test_geojson_shapes_become_points_at_their_area_weighted_centre(tmp_path):
    features = [
        feature("Point", [1, 2], classification={"name": "Tumor"}),
        feature("MultiPoint", [[3, 4], [5, 6]], classification="Stroma"),
        feature("Polygon", [square(0, 0, 10), square(5, 0, 5)], name="Holed"),  # the hole pulls the centre away
        feature("MultiPolygon", [[square(0, 20, 4)], [square(10, 20, 2)]]),
        feature("LineString", [[0, 0], [1, 1]]),
    ]
    path = write(tmp_path / "a.geojson", {"type": "FeatureCollection", "features": features})
    imported = read_annotations(path, pictures(tmp_path, "a.png"))
    assert imported.format == "geojson"
    found = {cls: (x, y) for x, y, cls in points(imported, "a.png")}
    assert found["Tumor"] == (1, 2) and len(points(imported, "a.png")) == 5
    assert found["Holed"] == pytest.approx((12.5 / 3, 17.5 / 3))
    assert found["object"] == pytest.approx((3.8, 21.8))  # areas 16 at (2, 22) and 4 at (11, 21)
    assert any("LineString" in w for w in imported.warnings)


@pytest.mark.parametrize("shape", ["one", "list"])
def test_geojson_may_be_one_feature_or_a_bare_list(tmp_path, shape):
    one = feature("Point", [7, 8], classification={"names": ["Tumor", "Positive"]})
    path = write(tmp_path / "a.json", one if shape == "one" else [one])
    assert detect_format(path) == "geojson"
    assert points(read_annotations(path, pictures(tmp_path, "a.png")), "a.png") == [(7.0, 8.0, "Tumor: Positive")]


def test_broken_geojson_is_refused(tmp_path):
    path = write(tmp_path / "a.geojson", "{not json")
    with pytest.raises(AnnotationError, match="a.geojson"):
        read_annotations(path, pictures(tmp_path, "a.png"))


# Instance masks

def test_each_label_of_a_mask_becomes_a_mark_with_the_folder_as_class(tmp_path):
    shown = pictures(tmp_path / "photos", "a.png", "b.png")
    mask(tmp_path / "plaque_masks" / "a.tif", two_objects())
    mask(tmp_path / "plaque_masks" / "b.tif", np.zeros((40, 60), dtype=np.uint16))
    imported = read_annotations(tmp_path / "plaque_masks", shown)
    assert imported.format == "masks"
    assert points(imported, "a.png") == [(12.0, 5.0, "plaque"), (30.5, 20.5, "plaque")]
    assert imported.marked["b.png"]["marks"] == [] and imported.classes == {"plaque": 2}
    given = read_annotations(tmp_path / "plaque_masks" / "a.tif", shown, cls="lesion")
    assert given.classes == {"lesion": 2}


def test_a_two_value_mask_is_split_into_its_connected_pieces(tmp_path):
    pytest.importorskip("scipy")
    binary = np.zeros((40, 60), dtype=np.uint8)
    binary[0:2, 0:2] = 255
    binary[2, 2] = 255  # touches the first piece at a corner, so it belongs to it
    binary[10:12, 10:12] = 255
    path = mask(tmp_path / "well-masks" / "a.png", binary)
    imported = read_annotations(path, pictures(tmp_path, "a.png"))
    assert len(points(imported, "a.png")) == 2 and imported.classes == {"well": 2}
    assert any("connected" in w for w in imported.warnings)


def test_a_two_value_mask_is_refused_without_scipy(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "scipy", None)
    monkeypatch.setitem(sys.modules, "scipy.ndimage", None)
    binary = np.zeros((40, 60), dtype=np.uint8)
    binary[0:2, 0:2] = 1
    path = mask(tmp_path / "m" / "a.png", binary)
    with pytest.raises(AnnotationError, match="scipy"):
        read_annotations(path, pictures(tmp_path, "a.png"))


def test_a_mask_of_another_size_than_its_picture_is_refused(tmp_path):
    path = mask(tmp_path / "m" / "a.tif", two_objects())
    with pytest.raises(AnnotationError, match="60 x 40.*80 x 50"):
        read_annotations(path, {"a.png": picture(tmp_path, "a.png", (80, 50))})


def test_one_bad_mask_in_a_folder_is_reported_and_the_rest_are_read(tmp_path):
    shown = pictures(tmp_path / "photos", "a.png", "b.png")
    mask(tmp_path / "m" / "a.tif", two_objects())
    mask(tmp_path / "m" / "b.tif", np.zeros((20, 30), dtype=np.uint16))
    imported = read_annotations(tmp_path / "m", shown)
    assert list(imported.marked) == ["a.png"] and imported.without_annotations == ["b.png"]
    assert any("b.tif" in w and "30 x 20" in w for w in imported.warnings)


@pytest.mark.parametrize("array, reason", [
    (np.zeros((40, 60, 3), dtype=np.uint8), "colour"),
    (np.full((40, 60), 0.25, dtype=np.float32), "fractions"),
    (np.full((40, 60), -1, dtype=np.int32), "negative"),
])
def test_a_picture_that_is_not_a_label_picture_is_refused(tmp_path, array, reason):
    path = mask(tmp_path / "m" / "a.tif", array)
    with pytest.raises(AnnotationError, match=reason):
        read_annotations(path, pictures(tmp_path, "a.png"))


def test_a_folder_that_also_holds_the_pictures_reads_only_the_masks(tmp_path):
    shown = pictures(tmp_path, "a.png")
    mask(tmp_path / "a.tif", two_objects())
    imported = read_annotations(tmp_path, shown, cls="spot")
    assert imported.classes == {"spot": 2}


# Files made to break things

@pytest.mark.parametrize("name, content", [
    ("a.csv", "x,y," + "a" * 200_000 + "\n1,2,3\n"),  # a header field beyond the CSV reader's limit
    ("a.marks.json", '{"distance": 1' + "0" * 400 + ', "marks": []}'),  # a number too large for a float
    ("a.geojson", '[{"type": "Feature", "geometry": {"type": "Point", "coordinates": [1' + "0" * 400 + ", 1]}}]"),
    ("a.json", '{"images": [{"id": 1, "file_name": "a.png"}], "annotations": '
               '[{"image_id": 1, "bbox": [1' + "0" * 400 + ", 1, 1, 1]}]}"),
])
def test_an_oversized_value_is_refused_with_a_reason_rather_than_crashing(tmp_path, name, content):
    with pytest.raises(AnnotationError, match=name):
        read_annotations(write(tmp_path / name, content), pictures(tmp_path, "a.png"))


def test_a_marks_file_with_a_byte_order_mark_says_so(tmp_path):
    path = write(tmp_path / "a.marks.json", "﻿" + '{"marks": []}')
    with pytest.raises(AnnotationError, match="byte-order mark"):
        read_annotations(path, pictures(tmp_path, "a.png"))


# Finding the format and the pictures

def test_detect_format_names_each_kind(tmp_path):
    assert detect_format(write(tmp_path / "a.marks.json", {"marks": []})) == "marks"
    assert detect_format(write(tmp_path / "a.csv", "x,y\n")) == "csv"
    assert detect_format(write(tmp_path / "c.json", coco())) == "coco"
    assert detect_format(write(tmp_path / "g.geojson", [feature("Point", [0, 0])])) == "geojson"
    assert detect_format(mask(tmp_path / "m" / "a.tif", two_objects())) == "masks"
    assert detect_format(tmp_path / "m") == "masks"


def test_detect_format_refuses_what_it_cannot_tell(tmp_path):
    with pytest.raises(AnnotationError, match="no file or folder"):
        detect_format(tmp_path / "nowhere")
    with pytest.raises(AnnotationError, match="notes.txt"):
        detect_format(write(tmp_path / "notes.txt", "hello"))
    (tmp_path / "empty").mkdir()
    with pytest.raises(AnnotationError, match="no annotation files"):
        detect_format(tmp_path / "empty")
    write(tmp_path / "both" / "a.csv", "x,y\n1,2\n")
    write(tmp_path / "both" / "b.geojson", [feature("Point", [0, 0])])
    with pytest.raises(AnnotationError, match="more than one kind"):
        detect_format(tmp_path / "both")


def test_a_name_that_fits_two_pictures_is_reported_unless_the_extension_decides(tmp_path):
    shown = pictures(tmp_path, "a.png", "a.jpg")
    exact = read_annotations(write(tmp_path / "one.csv", "file,x,y\nA.JPG,1,2\n"), shown)
    assert list(exact.marked) == ["a.jpg"]
    unclear = read_annotations(write(tmp_path / "two.csv", "file,x,y\na,1,2\n"), shown)
    assert unclear.marked == {} and unclear.unmatched == ["a"]
    assert any("a.png" in w and "a.jpg" in w for w in unclear.warnings)


def test_a_name_with_its_folder_picks_the_picture_in_that_folder(tmp_path):
    shown = {"day1/a.png": picture(tmp_path / "day1", "a.png"), "day2/a.png": picture(tmp_path / "day2", "a.png")}
    imported = read_annotations(write(tmp_path / "all.csv", "file,x,y\nday2\\a.png,1,2\n"), shown)
    assert list(imported.marked) == ["day2/a.png"] and imported.unmatched == []


def test_a_per_picture_file_for_no_picture_is_listed_without_being_read(tmp_path):
    shown = pictures(tmp_path / "photos", "a.png")
    mask(tmp_path / "m" / "a.tif", two_objects())
    write(tmp_path / "m" / "elsewhere.tif", "not even a picture")
    imported = read_annotations(tmp_path / "m", shown)
    assert imported.unmatched == ["elsewhere"] and list(imported.marked) == ["a.png"]
    assert not any("elsewhere" in w for w in imported.warnings)


def test_imports_of_the_same_pictures_combine_instead_of_replacing_each_other(tmp_path):
    shown = pictures(tmp_path / "photos", "a.png", "b.png", "c.png")
    mask(tmp_path / "plaque_masks" / "a.tif", two_objects())
    mask(tmp_path / "well_masks" / "a.tif", two_objects())
    mask(tmp_path / "well_masks" / "b.tif", two_objects())
    plaques, wells = (read_annotations(tmp_path / name, shown) for name in ("plaque_masks", "well_masks"))
    both = combine([plaques, wells])
    assert both.format == "masks" and both.classes == {"plaque": 2, "well": 4}
    assert len(both.marked["a.png"]["marks"]) == 4 and len(both.marked["b.png"]["marks"]) == 2
    assert both.without_annotations == ["c.png"] and len(plaques.marked["a.png"]["marks"]) == 2  # inputs unchanged


def test_combining_nothing_is_refused():
    with pytest.raises(AnnotationError, match="nothing to combine"):
        combine([])


def test_videos_take_no_marks_and_points_outside_a_picture_are_pointed_out(tmp_path):
    shown = {**pictures(tmp_path, "a.png"), "clip.mp4": tmp_path / "clip.mp4"}
    path = write(tmp_path / "all.csv", "file,x,y\nclip,1,2\na,500,2\n")
    imported = read_annotations(path, shown)
    assert imported.unmatched == ["clip"] and imported.without_annotations == []
    assert any("outside" in w for w in imported.warnings)


def test_a_distance_that_is_not_positive_is_refused(tmp_path):
    with pytest.raises(AnnotationError, match="distance"):
        read_annotations(write(tmp_path / "a.csv", "x,y\n1,2\n"), {}, distance=0)


# Writing

def test_written_marks_read_back_as_inferra_reads_them(tmp_path):
    marks = {"note": "imported", "distance": 6.0, "marks": [{"x": 1.5, "y": 2.0, "cls": "spot"}]}
    write_marks(marks, tmp_path / "a.marks.json")
    assert read_marks(tmp_path / "a.marks.json") == {**marks, "labels": {}, "areas": {}, "numbers": {}, "heat": {}, "landmarks": {}}  # a file without labels reads as none
    assert [p.name for p in tmp_path.iterdir()] == ["a.marks.json"]


def test_a_failed_write_leaves_the_old_marks_and_no_temporary_file(tmp_path, monkeypatch):
    target = write(tmp_path / "a.marks.json", "old")
    monkeypatch.setattr("inferra.safe_write.os.replace", lambda a, b: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError, match="disk full"):
        write_marks({"note": "", "distance": 10, "marks": []}, target)
    assert target.read_text(encoding="utf-8") == "old" and [p.name for p in tmp_path.iterdir()] == ["a.marks.json"]


def test_marks_that_are_not_numbers_are_not_written(tmp_path):
    with pytest.raises(AnnotationError, match="a.marks.json"):
        write_marks({"note": "", "distance": 10, "marks": [{"x": float("nan"), "y": 0, "cls": "a"}]},
                    tmp_path / "a.marks.json")
    assert list(tmp_path.iterdir()) == []
