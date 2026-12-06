"""Importers keep the shapes other tools wrote (COCO polygons, boxes and run-length masks), while every object keeps
the centre it had when only points were imported, so counts and scores do not change."""

import numpy as np
import pytest

from inferra.annotation_formats import rle
from inferra.annotations import read_annotations
from inferra.outlines import outline_box
from test_annotations import coco, pictures, points, write  # the fixtures of the point-only tests


def marks_of(imported, name: str) -> list[dict]:
    """The objects imported for one picture."""
    return imported.marked[name]["marks"]


def coco_file(tmp_path, annotations: list[dict], size: tuple[int, int] = (60, 40)):
    """A COCO file listing a.png of the given (width, height), with these annotations of category 1, "plaque"."""
    return write(tmp_path / "instances.json", {
        "images": [{"id": 1, "file_name": "a.png", "width": size[0], "height": size[1]}],
        "categories": [{"id": 1, "name": "plaque"}],
        "annotations": [{"image_id": 1, "category_id": 1, **a} for a in annotations],
    })


def encode(mask: np.ndarray) -> list[int]:
    """The run lengths of a boolean mask down its columns, starting with background, as COCO writes them."""
    flat = mask.flatten(order="F").astype(bool)
    edges = np.flatnonzero(np.diff(flat)) + 1
    runs = np.diff(np.r_[0, edges, flat.size]).tolist()
    return [0, *runs] if flat[0] else runs


def to_string(counts: list[int]) -> str:
    """Run lengths in the compressed string form pycocotools writes; the reverse of counts_from_string."""
    chars = []
    for i, value in enumerate(counts):
        x = value - counts[i - 2] if i > 2 else value
        more = True
        while more:
            c = x & 0x1F
            x >>= 5
            more = x != -1 if c & 0x10 else x != 0
            chars.append(chr((c | 0x20 if more else c) + 48))
    return "".join(chars)


def block(rows: slice, columns: slice, size: tuple[int, int] = (40, 60)) -> np.ndarray:
    """A (height, width) boolean mask holding one rectangle."""
    mask = np.zeros(size, dtype=bool)
    mask[rows, columns] = True
    return mask


# The centres stay as they were

def test_coco_objects_keep_the_centres_they_had_before(tmp_path):
    imported = read_annotations(write(tmp_path / "instances.json", coco()), pictures(tmp_path, "a.png", "empty.png"))
    assert points(imported, "a.png") == [(3.0, 3.0, "plaque"), (5.0, 5.0, "well"), (12.0, 23.0, "plaque")]


# Polygons

def test_coco_polygons_become_outlines_and_keep_their_centres(tmp_path):
    small, large = [0, 0, 4, 0, 4, 4, 0, 4], [10, 5, 30, 5, 30, 20, 10, 20]
    path = coco_file(tmp_path, [{"bbox": [0, 0, 30, 20], "segmentation": [small, large]},
                                {"segmentation": [small, large]}])
    boxed, unboxed = marks_of(read_annotations(path, pictures(tmp_path, "a.png")), "a.png")
    # an object in two pieces keeps the outline of the larger piece, and its centre as before: the box's centre
    assert boxed == {"x": 15.0, "y": 10.0, "cls": "plaque", "box": [0.0, 0.0, 30.0, 20.0],
                     "outline": [[10.0, 5.0], [30.0, 5.0], [30.0, 20.0], [10.0, 20.0]]}
    # without a box, the centre is still the area-weighted centre of every piece
    assert (unboxed["x"], unboxed["y"]) == pytest.approx(((16 * 2 + 300 * 20) / 316, (16 * 2 + 300 * 12.5) / 316))
    assert unboxed["outline"] == boxed["outline"] and "box" not in unboxed


def test_a_polygon_piece_that_cannot_be_read_is_passed_over(tmp_path):
    path = coco_file(tmp_path, [{"bbox": [10, 5, 20, 15], "segmentation": [[0, 0, 4, 0, 4], [10, 5, 30, 5, 30, 20, 10, 20]]},
                                {"bbox": [10, 5, 20, 15], "segmentation": [[1, 1, "a", 2, 3, 3]]}])
    imported = read_annotations(path, pictures(tmp_path, "a.png"))
    pieces, unreadable = marks_of(imported, "a.png")
    assert pieces["outline"] == [[10.0, 5.0], [30.0, 5.0], [30.0, 20.0], [10.0, 20.0]]
    # no piece can be read: the object keeps its box and its centre, and the warning counts the outline
    assert unreadable == {"x": 20.0, "y": 12.5, "cls": "plaque", "box": [10.0, 5.0, 30.0, 20.0]}
    assert any("1 box or outline could not be read" in w for w in imported.warnings)


# Boxes

def test_coco_boxes_without_a_segmentation_become_boxes(tmp_path):
    path = coco_file(tmp_path, [{"bbox": [10, 20, 4, 6]}, {"bbox": ["10", "20", "4", "6"], "segmentation": []}])
    imported = read_annotations(path, pictures(tmp_path, "a.png"))
    # numbers written as text place the object as before, and its box follows them
    assert marks_of(imported, "a.png") == [{"x": 12.0, "y": 23.0, "cls": "plaque", "box": [10.0, 20.0, 14.0, 26.0]}] * 2
    assert not any("could not be read" in w for w in imported.warnings)


def test_a_box_without_a_size_leaves_the_outline_and_is_counted(tmp_path):
    path = coco_file(tmp_path, [{"bbox": [10, 5, 0, 15], "segmentation": [[10, 5, 30, 5, 30, 20, 10, 20]]}])
    imported = read_annotations(path, pictures(tmp_path, "a.png"))
    (only,) = marks_of(imported, "a.png")
    assert (only["x"], only["y"]) == (20.0, 12.5) and "box" not in only and len(only["outline"]) == 4
    assert any("1 box or outline could not be read" in w for w in imported.warnings)


# Run-length masks

def test_coco_rle_masks_are_traced_into_outlines(tmp_path):
    counts = encode(block(slice(4, 10), slice(10, 20)))
    listed = {"size": [40, 60], "counts": counts}
    compressed = {"size": [40, 60], "counts": to_string(counts)}
    path = coco_file(tmp_path, [{"bbox": [10, 4, 10, 6], "segmentation": listed, "iscrowd": 1},
                                {"bbox": [10, 4, 10, 6], "segmentation": compressed}])
    from_list, from_string = marks_of(read_annotations(path, pictures(tmp_path, "a.png")), "a.png")
    assert from_list == from_string
    # the outline runs through the middles of the edge pixels, inside the box
    assert (from_list["x"], from_list["y"]) == (15.0, 7.0) and from_list["box"] == [10.0, 4.0, 20.0, 10.0]
    assert outline_box(from_list["outline"]) == [10.5, 4.5, 19.5, 9.5] and len(from_list["outline"]) == 4


def test_an_rle_mask_without_a_box_is_placed_at_its_pixels_centre(tmp_path):
    mask = block(slice(4, 10), slice(10, 20)) | block(slice(30, 32), slice(50, 52))  # a large piece and a small one
    path = coco_file(tmp_path, [{"segmentation": {"size": [40, 60], "counts": to_string(encode(mask))}}])
    (only,) = marks_of(read_annotations(path, pictures(tmp_path, "a.png")), "a.png")
    assert (only["x"], only["y"]) == pytest.approx(((60 * 15 + 4 * 51) / 64, (60 * 7 + 4 * 31) / 64))
    assert outline_box(only["outline"]) == [10.5, 4.5, 19.5, 9.5] and "box" not in only  # the larger piece


def test_compressed_rle_counts_read_back():
    for counts in ([5, 3, 2], [0, 7, 1, 1, 30, 2], [100000, 3, 99990, 40, 5, 123456, 1], [2400], [1200, 1200]):
        assert rle.counts_from_string(to_string(counts)) == counts
    assert rle.counts_from_string("532") == [5, 3, 2]


def test_broken_rle_leaves_a_box_and_a_warning(tmp_path):
    imported = read_annotations(write(tmp_path / "instances.json", coco()), pictures(tmp_path, "a.png"))
    # the fixture's crowd mask has two runs for 40 x 60 pixels: its box stays, and the object keeps its centre
    crowd = next(m for m in marks_of(imported, "a.png") if m["x"] == 3.0)
    assert crowd == {"x": 3.0, "y": 3.0, "cls": "plaque", "box": [2.0, 2.0, 4.0, 4.0]}
    assert any("1 mask could not be read" in w for w in imported.warnings)
    # the mask "abc" has no box and stops in the middle of a number: it is skipped as before
    assert any("1 object" in w and "no box or outline" in w for w in imported.warnings)


@pytest.mark.parametrize("segmentation", [
    {"size": [40, 60], "counts": [1, 2]},                 # the runs do not fill the mask
    {"size": [40, 60], "counts": "abc"},                  # cut off in the middle of a number
    {"size": [40, 60], "counts": "5\x7f"},                # a character that is not a count
    {"size": [40, 60], "counts": [-1, 2401]},
    {"size": [40, 60], "counts": ["1200", "1200"]},
    {"size": [40, 60], "counts": [1199.5, 1200.5]},
    {"size": [40, 60], "counts": [True, 2399]},
    {"size": [40, 60], "counts": [2400]},                 # no pixel is set
    {"size": [0, 60], "counts": []},
    {"size": [40], "counts": [2400]},
    {"counts": [2400]},
    {"size": [100000, 100000], "counts": [0, 10 ** 10]},  # far more pixels than one object may decode
    "not a mask",
])
def test_rle_that_cannot_be_decoded_is_refused(segmentation):
    with pytest.raises(ValueError):
        rle.decode_rle(segmentation)


def test_rle_decoding_gives_the_part_of_the_mask_that_holds_the_object():
    mask = block(slice(4, 10), slice(10, 20))
    window, left, top = rle.decode_rle({"size": [40, 60], "counts": [float(c) for c in encode(mask)]})
    assert (left, top) == (10, 4) and window.shape == (6, 10) and window.all()
    wide = block(slice(38, 40), slice(0, 2)) | block(slice(0, 1), slice(1, 3))  # runs that cross into the next column
    window, left, top = rle.decode_rle({"size": [40, 60], "counts": to_string(encode(wide))})
    assert (left, top) == (0, 0) and np.array_equal(window, wide[:, :3])
