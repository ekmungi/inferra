"""Opening pictures, slides and videos: sizes, page tiles, regions and frames."""

import io
import json

import numpy as np
import pytest
from PIL import Image

from inferra.media import ImageSource, VideoSource, kind_of, open_media


def test_files_are_sorted_into_pictures_slides_and_videos(tmp_path):
    assert kind_of(tmp_path / "a.PNG") == "picture"
    assert kind_of(tmp_path / "b.svs") == "slide"
    assert kind_of(tmp_path / "c.mp4") == "video"
    assert kind_of(tmp_path / "notes.txt") is None


def test_a_picture_opens_with_its_size_and_page_tiles(demo_picture):
    source = open_media(demo_picture)
    assert isinstance(source, ImageSource) and source.kind == "picture"
    assert (source.width, source.height, source.frames) == (1600, 1200, 1)
    assert 'Width="1600"' in source.dzi()
    tile = Image.open(io.BytesIO(source.tile(source.dz_levels - 1, 0, 0)))
    assert tile.format == "JPEG" and tile.size == (255, 255)  # 254 plus the one pixel of overlap
    with pytest.raises(ValueError):
        source.tile(source.dz_levels - 1, 999, 0)


def test_a_region_reads_at_scale_and_white_beyond_the_edge():
    pixels = np.zeros((100, 200, 3), np.uint8)
    source = ImageSource.from_array(pixels)
    assert source.read(0, 0, 100, 50).shape == (50, 100, 3)
    assert source.read(0, 0, 100, 50, factor=2).shape == (25, 50, 3)
    beyond = source.read(150, 0, 100, 10)  # half of it lies past the right edge
    assert beyond[:, :50].max() == 0 and beyond[:, 50:].min() == 255


def test_a_file_beside_a_picture_gives_its_resolution(tmp_path):
    path = tmp_path / "cells.png"
    Image.new("RGB", (40, 30), "white").save(path)
    assert open_media(path).mpp is None
    (tmp_path / "cells.png.json").write_text(json.dumps({"mpp": 0.5}))
    assert open_media(path).mpp == 0.5


def test_a_file_that_is_not_a_picture_is_refused(tmp_path):
    path = tmp_path / "broken.png"
    path.write_bytes(b"not a picture")
    with pytest.raises(ValueError):
        open_media(path)


def test_a_video_gives_its_frames_as_pixels_and_as_jpeg(demo_video):
    source = open_media(demo_video)
    assert isinstance(source, VideoSource) and source.kind == "video"
    assert (source.width, source.height, source.frames) == (640, 480, 150)
    assert source.fps == pytest.approx(25, abs=0.5)
    first, later = source.frame_rgb(0), source.frame_rgb(100)
    assert first.shape == (480, 640, 3) and not np.array_equal(first, later)  # the spots move
    assert np.array_equal(source.frame_rgb(0), first)  # the same frame twice is the same picture
    assert Image.open(io.BytesIO(source.frame_jpeg(5))).size == (640, 480)
    assert source.read(600, 0, 80, 40, frame=3).shape == (40, 80, 3)
    with pytest.raises(ValueError):
        source.frame_jpeg(150)
    source.close()
