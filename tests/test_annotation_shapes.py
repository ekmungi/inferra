"""Importers keep the shapes other tools wrote (COCO polygons, boxes and run-length masks, GeoJSON polygons and
instance masks), while every object keeps the centre it had when only points were imported, so counts and scores do
not change."""

import time

import numpy as np
import pytest

from inferra.annotation_formats import rle
from inferra.annotations import read_annotations
from inferra.outlines import outline_box
from test_annotations import (  # the fixtures of the point-only tests
    coco, feature, mask, picture, pictures, points, square, two_objects, write,
)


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


def test_rle_masks_past_the_files_budget_keep_their_boxes_without_outlines(tmp_path):
    side = 2048  # a picture of the budget's smallest size: 8 masks spanning all its columns fit, a 9th does not
    corner = [0, 3, side - 3, 3, side - 3, 3, side * side - 2 * side - 4, 1]  # a 3 x 3 block and the last pixel
    wide = {"bbox": [0, 0, side, side], "segmentation": {"size": [side, side], "counts": corner}}
    unboxed = {"segmentation": {"size": [side, side], "counts": corner}}
    path = coco_file(tmp_path, [wide] * 11 + [unboxed], size=(side, side))
    imported = read_annotations(path, pictures(tmp_path, "a.png"))
    found = marks_of(imported, "a.png")
    assert len(found) == 11 and all((m["x"], m["y"]) == (1024.0, 1024.0) for m in found)
    assert all("outline" in m for m in found[:8]) and not any("outline" in m for m in found[8:])
    assert all(m["box"] == [0.0, 0.0, 2048.0, 2048.0] for m in found)
    assert ("instances.json: 3 masks were not traced, because the file's masks together are too large to trace, "
            "so their objects keep only their boxes") in imported.warnings
    assert any("skipped 1 object with no box" in w for w in imported.warnings)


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


# GeoJSON

def geojson_file(tmp_path, *features: dict):
    """A GeoJSON FeatureCollection for a.png."""
    return write(tmp_path / "a.geojson", {"type": "FeatureCollection", "features": list(features)})


def test_geojson_objects_keep_the_centres_they_had_before(tmp_path):
    path = geojson_file(tmp_path,
                        feature("Point", [1, 2], classification={"name": "Tumor"}),
                        feature("MultiPoint", [[3, 4], [5, 6]], classification="Stroma"),
                        feature("Polygon", [square(0, 0, 10), square(5, 0, 5)], name="Holed"),
                        feature("MultiPolygon", [[square(0, 20, 4)], [square(10, 20, 2)]]))
    found = points(read_annotations(path, pictures(tmp_path, "a.png")), "a.png")
    assert [cls for _, _, cls in found] == ["Tumor", "Stroma", "object", "Holed", "Stroma"]
    assert [(x, y) for x, y, _ in found] == [(1, 2), (3, 4), pytest.approx((3.8, 21.8)),
                                             pytest.approx((12.5 / 3, 17.5 / 3)), (5, 6)]


def test_a_geojson_polygon_becomes_the_outline_of_its_outer_ring(tmp_path):
    path = geojson_file(tmp_path, feature("Polygon", [square(0, 0, 10), square(5, 0, 5)], name="Holed"))
    (holed,) = marks_of(read_annotations(path, pictures(tmp_path, "a.png")), "a.png")
    # the hole is left out of the outline, but still moves the centre, as it did before
    assert holed["outline"] == [[0.0, 0.0], [10.0, 0.0], [10.0, 10.0], [0.0, 10.0]] and "box" not in holed
    assert (holed["x"], holed["y"]) == pytest.approx((12.5 / 3, 17.5 / 3))


def test_a_geojson_multipolygon_keeps_its_largest_polygon(tmp_path):
    path = geojson_file(tmp_path, feature("MultiPolygon", [[square(10, 20, 2)], [square(0, 20, 4), square(1, 21, 1)]]))
    (only,) = marks_of(read_annotations(path, pictures(tmp_path, "a.png")), "a.png")
    assert only["outline"] == [[0.0, 20.0], [4.0, 20.0], [4.0, 24.0], [0.0, 24.0]]  # its outer ring, without the hole


def test_geojson_points_stay_points(tmp_path):
    bare = {"type": "Feature", "geometry": {"type": "Point", "coordinates": [7, 8]}}  # no properties at all
    empty = {"type": "Feature", "geometry": {"type": "MultiPoint", "coordinates": [[1, 1]]}, "properties": None}
    imported = read_annotations(geojson_file(tmp_path, bare, empty), pictures(tmp_path, "a.png"))
    assert marks_of(imported, "a.png") == [{"x": 7.0, "y": 8.0, "cls": "object"}, {"x": 1.0, "y": 1.0, "cls": "object"}]
    assert any("2 objects without a class" in w for w in imported.warnings)


def test_a_geojson_outline_that_cannot_be_read_leaves_its_centre_and_a_warning(tmp_path):
    line = feature("Polygon", [[[0, 0], [4, 4], [0, 0]]], name="Line")  # encloses nothing
    raised = feature("Polygon", [[[0, 0, 7], [10, 0, 7], [10, 10, 7], [0, 0, 7]]], name="Raised")  # with heights
    imported = read_annotations(geojson_file(tmp_path, line, raised), pictures(tmp_path, "a.png"))
    first, second = marks_of(imported, "a.png")
    assert first == {"x": 2.0, "y": 2.0, "cls": "Line"}  # the middle of its points, as before
    assert second["outline"] == [[0.0, 0.0], [10.0, 0.0], [10.0, 10.0]]  # heights are left out
    assert any("1 box or outline could not be read" in w for w in imported.warnings)


# Instance masks

def test_each_mask_instance_gets_its_outline_and_its_box(tmp_path):
    mask(tmp_path / "plaque_masks" / "a.tif", two_objects())
    block_object, pixel = marks_of(read_annotations(tmp_path / "plaque_masks", pictures(tmp_path, "a.png")), "a.png")
    # the centres are as before; the boxes hold the pixels, and the outline runs through the edge pixels' middles
    assert (block_object["x"], block_object["y"], pixel["x"], pixel["y"]) == (12.0, 5.0, 30.5, 20.5)
    assert block_object["box"] == [10.0, 4.0, 14.0, 6.0] and pixel["box"] == [30.0, 20.0, 31.0, 21.0]
    assert block_object["outline"] == [[10.5, 4.5], [10.5, 5.5], [13.5, 5.5], [13.5, 4.5]]
    assert "outline" not in pixel  # a single pixel encloses nothing


def test_an_instance_in_two_pieces_keeps_its_larger_piece_and_a_box_around_both(tmp_path):
    labels = np.zeros((40, 60), dtype=np.uint16)
    labels[2:12, 2:12] = 3  # numbers with gaps between them, as instance masks often have
    labels[30:32, 40:42] = 3
    labels[20:25, 20:30] = 9
    mask(tmp_path / "m" / "a.png", labels)
    split, other = marks_of(read_annotations(tmp_path / "m" / "a.png", pictures(tmp_path, "a.png")), "a.png")
    assert (split["x"], split["y"]) == pytest.approx(((100 * 7 + 4 * 41) / 104, (100 * 7 + 4 * 31) / 104))
    assert split["box"] == [2.0, 2.0, 42.0, 32.0] and outline_box(split["outline"]) == [2.5, 2.5, 11.5, 11.5]
    assert other["box"] == [20.0, 20.0, 30.0, 25.0] and outline_box(other["outline"]) == [20.5, 20.5, 29.5, 24.5]


def test_objects_spread_over_the_whole_mask_stay_points_without_slowing_the_import(tmp_path):
    rows, columns = np.indices((600, 600))
    labels = ((rows % 25) * 40 + columns % 40 + 1).astype(np.uint16)  # 1000 labels interleaved over every pixel
    mask(tmp_path / "m" / "a.png", labels)
    started = time.perf_counter()
    imported = read_annotations(tmp_path / "m" / "a.png", {"a.png": picture(tmp_path, "a.png", (600, 600))})
    assert time.perf_counter() - started < 5  # tracing each label's box, the whole picture, would take minutes
    found = marks_of(imported, "a.png")
    # each object is a point at the centroid of its pixels, exactly as before outlines were imported
    ys, xs = np.nonzero(labels)
    expected = [value for k in (1, 500, 1000)
                for value in (xs[labels[ys, xs] == k].mean() + 0.5, ys[labels[ys, xs] == k].mean() + 0.5)]
    assert [found[k - 1][axis] for k in (1, 500, 1000) for axis in "xy"] == pytest.approx(expected)
    assert len(found) == 1000 and all(set(m) == {"x", "y", "cls"} for m in found)
    assert any("a.png: its objects are spread over too much of the picture" in w for w in imported.warnings)


def test_a_two_value_mask_split_into_pieces_gives_each_piece_its_outline(tmp_path):
    pytest.importorskip("scipy")
    labels = np.zeros((40, 60), dtype=np.uint8)
    labels[2:6, 2:6] = 255
    labels[10:20, 30:40] = 255
    mask(tmp_path / "m" / "a.png", labels)
    found = marks_of(read_annotations(tmp_path / "m" / "a.png", pictures(tmp_path, "a.png")), "a.png")
    assert [m["box"] for m in found] == [[2.0, 2.0, 6.0, 6.0], [30.0, 10.0, 40.0, 20.0]]
    assert [outline_box(m["outline"]) for m in found] == [[2.5, 2.5, 5.5, 5.5], [30.5, 10.5, 39.5, 19.5]]


# CSV

def test_csv_points_stay_points(tmp_path):
    path = write(tmp_path / "all.csv", 'image,x,y,class,box,outline\na.png,1.5,2,cell,"[0, 0, 3, 4]",x\n')
    imported = read_annotations(path, pictures(tmp_path, "a.png"))
    assert marks_of(imported, "a.png") == [{"x": 1.5, "y": 2.0, "cls": "cell"}]  # other columns are not shapes
