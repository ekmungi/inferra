"""An example model with no training and no weights: it finds dark and light spots.

It is a classical image-processing method, not an AI model, and it is here for two reasons: Inferra
works out of the box with it, and it shows the whole model contract in a few lines. Copy this folder
to start your own model.

How it works: the background brightness is estimated with a wide median filter; a pixel much darker
than its background belongs to a dark spot, and one much lighter to a light spot. Each connected group
of such pixels whose area is within the size limits is one object, reported at its centre with its
bounding box. Dark spots stand in for things such as stained cells, light spots for bright objects.
"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np


class BlobFinder:
    """Finds dark and light spots against the local background."""

    classes = ["dark spot", "light spot"]

    def load(self, folder: Path, device: str, options: dict) -> None:
        """Read the settings from model.json's "options"; there are no weights to load."""
        self.contrast = float(options.get("contrast", 30))  # grey levels a spot differs from its background
        self.min_area = int(options.get("min_area", 12))  # pixels
        self.max_area = int(options.get("max_area", 20000))
        self.background = int(options.get("background", 61))  # pixels across the background filter
        self.find = options.get("find", "both")  # "dark", "light" or "both"

    def detect(self, image: np.ndarray, cancel=None) -> list[dict]:
        """Return one object per spot: its centre, class, score and box, in the image's pixels."""
        gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
        diff = gray.astype(np.int16) - self._background(gray).astype(np.int16)
        wanted = {"dark spot": diff < -self.contrast, "light spot": diff > self.contrast}
        if self.find in ("dark", "light"):
            wanted = {f"{self.find} spot": wanted[f"{self.find} spot"]}
        found = []
        for cls, mask in wanted.items():
            count, labels, stats, centres = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
            # The mean difference from the background over each spot, as its score (stronger spots score higher)
            strength = np.bincount(labels.ravel(), weights=np.abs(diff).ravel(), minlength=count)
            for i in range(1, count):
                left, top, width, height, area = stats[i]
                if not self.min_area <= area <= self.max_area:
                    continue
                if area < 0.3 * width * height or max(width, height) > 4 * min(width, height):
                    continue  # a thin streak or a ring along an edge, not a spot
                mean = strength[i] / area
                found.append({
                    # +0.5: a pixel's index is its top-left corner, and the contract wants pixel centres
                    "x": float(centres[i][0]) + 0.5, "y": float(centres[i][1]) + 0.5, "cls": cls,
                    "score": round(min(1.0, mean / (4 * self.contrast)), 3),
                    "box": [float(left), float(top), float(left + width), float(top + height)],
                })
        return found

    def _background(self, gray: np.ndarray) -> np.ndarray:
        """The local background brightness: a median over a wide window, worked out on a smaller copy for speed."""
        shrink = max(1, self.background // 15)
        small = cv2.resize(gray, (max(1, gray.shape[1] // shrink), max(1, gray.shape[0] // shrink)), interpolation=cv2.INTER_AREA)
        size = max(3, (self.background // shrink) | 1)  # the window must be odd
        blurred = cv2.medianBlur(small, size)
        return cv2.resize(blurred, (gray.shape[1], gray.shape[0]), interpolation=cv2.INTER_LINEAR)
