"""Running a model on a region: coordinates, scale, context, size limits and ranges of frames."""

import numpy as np
import pytest

from inferra.detection import RegionTooLarge, detect_frames, detect_region, frame_numbers
from inferra.media import ImageSource
from inferra.plugins import ModelSpec
from inferra.tiling import Cancelled


class Recorder:
    """A detector that remembers what it was given and finds one object at given model-pixel points."""

    def __init__(self, points=((10.0, 10.0),)):
        self.points, self.shapes = points, []

    def detect(self, image):
        self.shapes.append(image.shape)
        return [{"x": x, "y": y, "cls": "thing", "box": [x - 2, y - 2, x + 2, y + 2]} for x, y in self.points]


def spec(**fields) -> ModelSpec:
    return ModelSpec(id="m", name="m", folder=None, classes=("thing", "other"), **fields)


def picture(width=400, height=300, mpp=None) -> ImageSource:
    return ImageSource.from_array(np.full((height, width, 3), 200, np.uint8), mpp=mpp)


def test_objects_come_back_in_image_pixels_with_the_context_counted():
    detector = Recorder(points=((10.0, 10.0), (50.0, 50.0)))
    result = detect_region(picture(), detector, spec(), 100, 100, 50, 50)
    # The model saw the region with 32 pixels of context on each side
    assert detector.shapes[0][:2] == (114, 114)
    # (10, 10) in the model's picture is (78, 78) in the image: in the context, outside the region, so dropped
    assert [(o["x"], o["y"]) for o in result["objects"]] == [(118.0, 118.0)]
    assert result["objects"][0]["box"] == [116.0, 116.0, 120.0, 120.0]
    assert result["counts"] == {"thing": 1, "other": 0}
    assert result["region"] == [100, 100, 50, 50] and result["area_mm2"] is None and result["frame"] == 0


def test_the_context_stops_at_the_image_edge():
    detector = Recorder()
    detect_region(picture(), detector, spec(), 0, 0, 50, 40)
    assert detector.shapes[0][:2] == (72, 82)  # context only below and to the right


def test_a_model_with_its_own_resolution_sees_the_picture_rescaled():
    detector = Recorder(points=((50.0, 50.0),))
    result = detect_region(picture(mpp=0.25), detector, spec(mpp=0.5), 100, 100, 100, 100)
    assert detector.shapes[0][:2] == (114, 114)  # (100 + 2 × 64) / 2: half the pixels, the context scaled too
    assert result["objects"][0]["x"] == pytest.approx(136.0, abs=0.1)
    assert result["area_mm2"] == pytest.approx(0.025 * 0.025)


class Shaper:
    """A detector that finds one object at (50, 50) in model pixels, with the outline it was given."""

    def __init__(self, outline):
        self.outline = outline

    def detect(self, image):
        return [{"x": 50.0, "y": 50.0, "cls": "thing", "outline": self.outline}]


def test_an_adapters_outline_is_scaled_into_picture_pixels():
    square = [[40, 40], [60, 40], [60, 60], [40, 60]]
    result = detect_region(picture(mpp=0.25), Shaper(square), spec(mpp=0.5), 100, 100, 100, 100)
    # Two picture pixels make one model pixel, and the model's picture starts 64 picture pixels before the region
    assert result["objects"][0]["outline"] == [[116.0, 116.0], [156.0, 116.0], [156.0, 156.0], [116.0, 156.0]]
    assert result["warnings"] == []


@pytest.mark.parametrize("outline", ["square", {"x": 1}, [[0, 0], [1, 1]], [[0, 0], ["a", 1], [2, 2]],
                                     [[0, 0], [float("nan"), 1], [2, 2]], [[0, 0], [1, 1], [2, 2]]])
def test_a_malformed_outline_from_an_adapter_leaves_the_object(outline, caplog):
    result = detect_region(picture(), Shaper(outline), spec(), 0, 0, 100, 100)
    assert result["objects"] == [{"x": 50.0, "y": 50.0, "cls": "thing", "score": 1.0}]
    assert result["warnings"] == ["1 outline from the model could not be read, so its object is kept without it."]
    assert "could not be read" in caplog.text


@pytest.mark.parametrize("outline", [None, [], np.zeros((0, 2))])
def test_an_empty_outline_is_no_outline_and_no_warning(outline):
    result = detect_region(picture(), Shaper(outline), spec(), 0, 0, 100, 100)
    assert "outline" not in result["objects"][0] and result["warnings"] == []


def test_only_the_objects_kept_in_the_region_are_counted_in_the_warning():
    class Several:
        def detect(self, image):
            return [{"x": x, "y": 50.0, "cls": "thing", "outline": "bad"} for x in (10.0, 50.0, 60.0)]

    result = detect_region(picture(), Several(), spec(), 40, 0, 60, 100)  # x = 10 lies in the context, outside
    assert len(result["objects"]) == 2
    assert result["warnings"] == ["2 outlines from the model could not be read, so their objects are kept without them."]


def test_a_long_outline_from_an_adapter_is_cut_to_200_points():
    angles = np.linspace(0, 2 * np.pi, 5000, endpoint=False)
    circle = np.column_stack([50 + 40 * np.cos(angles), 50 + 40 * np.sin(angles)]).tolist()
    outline = detect_region(picture(), Shaper(circle), spec(), 0, 0, 100, 100)["objects"][0]["outline"]
    assert 3 <= len(outline) <= 200


def test_a_region_off_the_picture_or_too_large_is_refused():
    with pytest.raises(ValueError):
        detect_region(picture(), Recorder(), spec(), 500, 500, 10, 10)
    with pytest.raises(RegionTooLarge):
        detect_region(picture(), Recorder(), spec(), 0, 0, 400, 300, max_pixels=1000)


def test_a_cancel_after_the_model_stops_the_run():
    with pytest.raises(Cancelled):
        detect_region(picture(), Recorder(), spec(), 0, 0, 50, 50, cancel=lambda: True)


def test_frame_numbers_cover_the_range_and_refuse_a_bad_one():
    video = type("Video", (), {"frames": 100})()
    assert frame_numbers(video, 0, 9, 3) == [0, 3, 6, 9]
    assert frame_numbers(video, 95, 500, 1) == [95, 96, 97, 98, 99]
    with pytest.raises(ValueError):
        frame_numbers(video, 50, 10, 1)
    with pytest.raises(ValueError):
        frame_numbers(type("Video", (), {"frames": 10_000})(), 0, 9_999, 1)


def test_a_range_runs_every_frame_and_reports_its_progress(demo_video):
    from inferra.media import open_media

    class Ticket:
        def __init__(self):
            self.stages, self.reports = [], []

        def __call__(self):
            return False

        def stage(self, name, detail=""):
            self.stages.append(name)

        def progress(self, done, total):
            self.reports.append((done, total))

    ticket, source = Ticket(), open_media(demo_video)
    result = detect_frames(source, Recorder(), spec(), [0, 5, 10], 0, 0, 100, 100, cancel=ticket)
    assert [r["frame"] for r in result["frames"]] == [0, 5, 10]
    assert ticket.stages == ["frames"] and ticket.reports == [(1, 3), (2, 3), (3, 3)]
    source.close()


def test_a_range_stops_where_the_video_really_ends(demo_video):
    from inferra.media import open_media

    source = open_media(demo_video)
    source.frames = 160  # as a file whose stated frame count is too high would say
    result = detect_frames(source, Recorder(), spec(), list(range(140, 160)), 0, 0, 100, 100)
    assert [r["frame"] for r in result["frames"]] == list(range(140, 150))
    assert source.frames == 150
    source.close()
