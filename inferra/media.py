"""Open pictures, whole-slide images and videos behind one interface.

Pictures and slides are read with OpenSlide (its ImageSlide wraps ordinary pictures), so the page's
zoomable tiles and a model's regions come from the same code. Videos are read frame by frame with
OpenCV; the page shows one frame at a time, so a model always sees exactly the frame on screen.
"""

from __future__ import annotations

import contextlib
import ctypes
import io
import math
import threading
from collections import OrderedDict
from pathlib import Path

import cv2
import numpy as np
import openslide
from openslide.deepzoom import DeepZoomGenerator
from PIL import Image

from inferra.json_files import positive_number, read_json

PICTURE_SUFFIXES = {".png", ".jpg", ".jpeg", ".bmp", ".webp"}
SLIDE_SUFFIXES = {".svs", ".tif", ".tiff", ".ndpi", ".mrxs", ".scn", ".bif", ".vms", ".vmu", ".svslide"}
VIDEO_SUFFIXES = {".mp4", ".avi", ".mov", ".mkv", ".webm", ".m4v", ".mpg", ".mpeg", ".wmv"}
SUFFIXES = PICTURE_SUFFIXES | SLIDE_SUFFIXES | VIDEO_SUFFIXES

# Deep Zoom tiles of 254 pixels plus 1 pixel of overlap give 256-pixel tiles in the browser.
TILE_SIZE = 254
TILE_OVERLAP = 1
JPEG_QUALITY = 85
THUMBNAIL_SIZE = 192  # pixels on the longer side of a thumbnail in the side panel
FRAMES_KEPT = 16  # decoded frames kept per video, so stepping back and forth needs no decoding
TAIL_FRAMES = 30  # a frame this near the stated end that cannot be read means the count was too high


def kind_of(path: Path) -> str | None:
    """"picture", "slide" or "video" from the file's suffix; None for a file Inferra does not open."""
    suffix = Path(path).suffix.lower()
    if suffix in VIDEO_SUFFIXES:
        return "video"
    if suffix in PICTURE_SUFFIXES:
        return "picture"
    if suffix in SLIDE_SUFFIXES:
        return "slide"
    return None


def open_media(path: Path) -> ImageSource | VideoSource:
    """Open a picture, a slide or a video. Raises FileNotFoundError, or ValueError for a file it cannot read."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(path)
    if kind_of(path) == "video":
        return VideoSource(path)
    return ImageSource.open(path)


def _jpeg(picture: Image.Image, quality: int = JPEG_QUALITY) -> bytes:
    out = io.BytesIO()
    picture.convert("RGB").save(out, "JPEG", quality=quality)
    return out.getvalue()


def _on_white(rgba: Image.Image) -> Image.Image:
    """Flatten an RGBA region onto white, so transparent areas (outside a slide) read as empty glass."""
    background = Image.new("RGB", rgba.size, (255, 255, 255))
    background.paste(rgba, mask=rgba.getchannel("A") if rgba.mode == "RGBA" else None)
    return background


def _resized(rgb: np.ndarray, factor: float) -> np.ndarray:
    """An RGB array shrunk (factor > 1) or enlarged (factor < 1) by the factor."""
    if factor == 1:
        return rgb
    size = (max(1, round(rgb.shape[1] / factor)), max(1, round(rgb.shape[0] / factor)))
    method = cv2.INTER_AREA if factor > 1 else cv2.INTER_LINEAR
    return cv2.resize(rgb, size, interpolation=method)


class ImageSource:
    """An opened picture or slide: its size, its resolution if known, its page tiles and its regions."""

    kind = "picture"
    frames = 1
    fps = 0.0

    def __init__(self, slide: openslide.AbstractSlide, mpp: float | None, kind: str = "picture") -> None:
        self._slide = slide
        self._zoom = DeepZoomGenerator(slide, tile_size=TILE_SIZE, overlap=TILE_OVERLAP, limit_bounds=False)
        # ImageSlide wraps a Pillow image, which is not safe to read from two threads at once. OpenSlide
        # itself is thread-safe, so slides need no lock and tiles keep flowing while a region is read.
        self._lock = threading.Lock() if isinstance(slide, openslide.ImageSlide) else contextlib.nullcontext()
        self.width, self.height = slide.dimensions
        self.mpp = mpp  # micrometres per pixel, or None when the file does not say
        self.kind = kind

    @classmethod
    def open(cls, path: Path) -> ImageSource:
        """Open a picture or a slide. Raises ValueError when the file cannot be read."""
        path = Path(path)
        try:
            slide = openslide.open_slide(str(path))
        except (openslide.OpenSlideError, OSError, Image.UnidentifiedImageError) as error:
            raise ValueError(f"{path.name} cannot be opened: {error}") from None
        except ctypes.ArgumentError:  # OpenSlide takes no path with half of a character pair in it
            raise ValueError(f"{path.name} cannot be opened: its name, or the name of a folder it is in, holds a "
                             "broken character. Rename it to open it.") from None
        kind = "picture" if isinstance(slide, openslide.ImageSlide) else "slide"
        return cls(slide, _resolution(path, slide), kind)

    @classmethod
    def from_array(cls, pixels: np.ndarray, mpp: float | None = None) -> ImageSource:
        """Open an RGB array held in memory."""
        return cls(openslide.ImageSlide(Image.fromarray(np.ascontiguousarray(pixels))), mpp)

    @property
    def dz_levels(self) -> int:
        """Number of Deep Zoom levels; the last one is full resolution."""
        return self._zoom.level_count

    def thumbnail(self, size: int = THUMBNAIL_SIZE) -> bytes:
        """A small JPEG of the whole picture for the side panel."""
        with self._lock:
            picture = self._slide.get_thumbnail((size, size))
        return _jpeg(_on_white(picture.convert("RGBA")))

    def dzi(self) -> str:
        """The Deep Zoom descriptor that the page's viewer reads."""
        return self._zoom.get_dzi("jpeg")

    def tile(self, level: int, col: int, row: int) -> bytes:
        """One page tile as JPEG bytes. Raises ValueError for an address outside the picture."""
        if not 0 <= level < self.dz_levels:
            raise ValueError(f"no level {level}")
        cols, rows = self._zoom.level_tiles[level]
        if not (0 <= col < cols and 0 <= row < rows):
            raise ValueError(f"no tile {col},{row} at level {level}")
        with self._lock:
            image = self._zoom.get_tile(level, (col, row))
        return _jpeg(image)

    def read(self, x: int, y: int, w: int, h: int, factor: float = 1.0, frame: int = 0) -> np.ndarray:
        """Read a region given in full-resolution pixels, shrunk by factor (2 halves each side).

        Returns an RGB uint8 array of about (h, w) / factor. Areas outside the picture come back white.
        """
        if w <= 0 or h <= 0 or factor <= 0:
            raise ValueError("region size and scale must be positive")
        level = self._slide.get_best_level_for_downsample(factor)
        down = self._slide.level_downsamples[level]
        with self._lock:
            rgba = self._slide.read_region((int(x), int(y)), level, (math.ceil(w / down), math.ceil(h / down)))
        rgb = np.asarray(_on_white(rgba), dtype=np.uint8)
        out = (max(1, round(w / factor)), max(1, round(h / factor)))
        if (rgb.shape[1], rgb.shape[0]) != out:
            rgb = cv2.resize(rgb, out, interpolation=cv2.INTER_AREA if factor > down else cv2.INTER_LINEAR)
        return rgb


def _resolution(path: Path, slide: openslide.AbstractSlide) -> float | None:
    """µm per pixel from a file beside the picture ("<file>.json" holding {"mpp": 0.25}) or the slide's own data."""
    for sidecar in (path.with_name(path.name + ".json"), path.with_suffix(".json")):
        if sidecar.is_file():
            try:
                mpp = positive_number(read_json(sidecar).get("mpp"))
            except (OSError, ValueError, AttributeError):
                mpp = None
            if mpp is not None:
                return mpp
    value = slide.properties.get(openslide.PROPERTY_NAME_MPP_X)
    try:
        return float(value) if value and float(value) > 0 else None
    except ValueError:
        return None


class VideoSource:
    """An opened video: its size, frame count and rate, and any frame as pixels or as a JPEG.

    The page and the runs read through separate decoders, so playing the video while a model works
    through a range of frames does not make either jump back and forth in the file.
    """

    kind = "video"
    mpp = None

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._lock = threading.Lock()
        self._readers: dict[str, list] = {}  # reader name -> [capture, the frame it reads next]
        self._cache: OrderedDict[int, np.ndarray] = OrderedDict()  # frame -> BGR pixels
        capture = self._reader("view")[0]
        self.width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
        self.height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
        self.frames = max(1, int(capture.get(cv2.CAP_PROP_FRAME_COUNT)))
        fps = capture.get(cv2.CAP_PROP_FPS)
        self.fps = float(fps) if fps and 0 < fps < 1000 else 25.0
        if self.width <= 0 or self.height <= 0:
            raise ValueError(f"{self.path.name} has no readable frames")

    def _reader(self, name: str) -> list:
        """The decoder named name, opened on first use."""
        if name not in self._readers:
            capture = cv2.VideoCapture(str(self.path))
            if not capture.isOpened():
                raise ValueError(f"{self.path.name} cannot be opened as a video")
            self._readers[name] = [capture, 0]
        return self._readers[name]

    def _bgr(self, frame: int, reader: str) -> np.ndarray:
        """Frame number frame (from 0) as BGR pixels. Raises ValueError for a frame the file does not hold."""
        if not 0 <= frame < self.frames:
            raise ValueError(f"no frame {frame}; the video has {self.frames}")
        with self._lock:
            if frame in self._cache:
                self._cache.move_to_end(frame)
                return self._cache[frame]
            entry = self._reader(reader)
            capture, upcoming = entry
            if frame != upcoming:  # reading on from the frame before needs no seek
                capture.set(cv2.CAP_PROP_POS_FRAMES, frame)
            ok, pixels = capture.read()
            if not ok:
                entry[1] = -1  # the decoder's place is unknown now, so the next read seeks
                if frame >= self.frames - TAIL_FRAMES:
                    # The file's own frame count is often an estimate a little too high: the video ends here
                    self.frames = max(1, frame)
                raise ValueError(f"frame {frame} of {self.path.name} cannot be read")
            entry[1] = frame + 1
            self._cache[frame] = pixels
            while len(self._cache) > FRAMES_KEPT:
                self._cache.popitem(last=False)
            return pixels

    def frame_rgb(self, frame: int, reader: str = "view") -> np.ndarray:
        """Frame number frame as RGB pixels."""
        return cv2.cvtColor(self._bgr(frame, reader), cv2.COLOR_BGR2RGB)

    def frame_jpeg(self, frame: int) -> bytes:
        """Frame number frame as a JPEG for the page."""
        ok, data = cv2.imencode(".jpg", self._bgr(frame, "view"), [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
        if not ok:
            raise ValueError(f"frame {frame} cannot be encoded")
        return data.tobytes()

    def thumbnail(self, size: int = THUMBNAIL_SIZE) -> bytes:
        """A small JPEG of a frame a tenth of the way in, which is rarely the black of a fade-in."""
        rgb = self.frame_rgb(min(self.frames - 1, self.frames // 10), reader="thumbnail")
        picture = Image.fromarray(rgb)
        picture.thumbnail((size, size))
        return _jpeg(picture)

    def read(self, x: int, y: int, w: int, h: int, factor: float = 1.0, frame: int = 0) -> np.ndarray:
        """Read a region of one frame, in frame pixels, shrunk by factor. Areas outside the frame come back white."""
        if w <= 0 or h <= 0 or factor <= 0:
            raise ValueError("region size and scale must be positive")
        rgb = self.frame_rgb(frame, reader="runs")
        x, y, w, h = int(x), int(y), int(math.ceil(w)), int(math.ceil(h))
        out = np.full((h, w, 3), 255, dtype=np.uint8)
        x0, y0, x1, y1 = max(0, x), max(0, y), min(self.width, x + w), min(self.height, y + h)
        if x1 > x0 and y1 > y0:
            out[y0 - y : y1 - y, x0 - x : x1 - x] = rgb[y0:y1, x0:x1]
        return _resized(out, factor)

    def close(self) -> None:
        with self._lock:
            for capture, _ in self._readers.values():
                capture.release()
            self._readers.clear()
