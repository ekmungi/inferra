"""Make the demonstration files: a picture of spots with its marks, and a short video of moving spots.

They are drawn here from random numbers, so they carry no licence terms and need no download. Inferra
makes them in the demo folder of its data folder (~/.inferra/data/demo) the first time it starts;
`python -m inferra.samples <folder>` makes them again.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2
import numpy as np

PICTURE = "spots.png"
VIDEO = "moving-spots.mp4"
SEED = 7


def _background(rng: np.random.Generator, width: int, height: int) -> np.ndarray:
    """A grey background with a gentle shading and some grain, as a photographed dish or slide has."""
    yy, xx = np.mgrid[0:height, 0:width]
    shade = 150 + 25 * np.sin(xx / width * 2.6) * np.cos(yy / height * 1.9)
    grain = cv2.GaussianBlur(rng.normal(0, 9, (height, width)).astype(np.float32), (0, 0), 1.2)
    return shade + grain


def _spot(canvas: np.ndarray, x: float, y: float, radius: float, level: float) -> None:
    """Paint a soft-edged round spot of the given brightness onto a grey canvas."""
    cv2.circle(canvas, (round(x * 4), round(y * 4)), round(radius * 4), float(level), thickness=-1, lineType=cv2.LINE_AA, shift=2)


def make_picture(folder: Path, width: int = 1600, height: int = 1200) -> Path:
    """Draw the picture and write its marks; a few faint spots are marked but too faint to find."""
    rng = np.random.default_rng(SEED)
    canvas = _background(rng, width, height).astype(np.float32)
    marks, placed = [], []
    while len(placed) < 160:
        x, y = rng.uniform(30, width - 30), rng.uniform(30, height - 30)
        if any((x - px) ** 2 + (y - py) ** 2 < 40**2 for px, py in placed):
            continue
        placed.append((x, y))
        light = rng.random() < 0.35
        faint = rng.random() < 0.06  # marked by a person, but too faint for the example model
        radius = rng.uniform(10, 18) if light else rng.uniform(5, 10)
        level = (165 if faint else 235) if light else (138 if faint else 55)
        _spot(canvas, x, y, radius, level)
        marks.append({"x": round(x, 1), "y": round(y, 1), "cls": "light spot" if light else "dark spot"})
    picture = cv2.GaussianBlur(np.clip(canvas, 0, 255).astype(np.uint8), (0, 0), 0.8)
    path = Path(folder) / PICTURE
    cv2.imwrite(str(path), picture)
    marked = {"note": "Drawn by inferra.samples: every spot's centre and class. A few spots are faint on purpose.",
              "distance": 8, "marks": marks}
    path.with_name(path.stem + ".marks.json").write_text(json.dumps(marked, indent=1), encoding="utf-8")
    return path


def make_video(folder: Path, width: int = 640, height: int = 480, frames: int = 150, fps: float = 25.0) -> Path:
    """Draw a video of spots that drift and bounce off the edges; some spots appear part way through."""
    rng = np.random.default_rng(SEED + 1)
    background = _background(rng, width, height).astype(np.float32)
    count = 24
    pos = rng.uniform([20, 20], [width - 20, height - 20], (count, 2))
    vel = rng.uniform(-3, 3, (count, 2))
    light = rng.random(count) < 0.4
    radius = np.where(light, rng.uniform(9, 14, count), rng.uniform(5, 8, count))
    start = np.where(rng.random(count) < 0.25, rng.integers(0, frames // 2, count), 0)
    path = Path(folder) / VIDEO
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height))
    if not writer.isOpened():
        raise RuntimeError("OpenCV cannot write an MP4 video on this computer")
    try:
        for n in range(frames):
            canvas = background.copy()
            for i in range(count):
                if n >= start[i]:
                    _spot(canvas, pos[i, 0], pos[i, 1], radius[i], 235 if light[i] else 55)
            pos += vel
            for axis, limit in ((0, width), (1, height)):
                out = (pos[:, axis] < 15) | (pos[:, axis] > limit - 15)
                vel[out, axis] *= -1
            gray = cv2.GaussianBlur(np.clip(canvas, 0, 255).astype(np.uint8), (0, 0), 0.8)
            writer.write(cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR))
    finally:
        writer.release()
    return path


def make_demo(folder: Path) -> list[Path]:
    """Make the demonstration picture and video in a folder, which is created when it is missing."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    return [make_picture(folder), make_video(folder)]


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data") / "demo"
    for made in make_demo(target):
        print(made)
