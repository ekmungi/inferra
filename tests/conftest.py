"""Shared test fixtures: the demonstration files, made once, and an app serving them."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from inferra.samples import make_demo
from inferra.server import create_app

BASE_URL = "http://127.0.0.1:8800"  # a host the app accepts


@pytest.fixture(scope="session")
def demo_data(tmp_path_factory) -> Path:
    """A data folder whose "demo" use case holds the generated picture, its marks and the video."""
    data = tmp_path_factory.mktemp("data")
    make_demo(data / "demo")
    return data


@pytest.fixture(scope="session")
def demo_picture(demo_data) -> Path:
    return demo_data / "demo" / "spots.png"


@pytest.fixture(scope="session")
def demo_video(demo_data) -> Path:
    return demo_data / "demo" / "moving-spots.mp4"


@pytest.fixture()
def client(demo_data, tmp_path) -> TestClient:
    """The app on the demonstration files, with an empty models folder: only the example model is listed."""
    return TestClient(create_app(demo_data, tmp_path / "models", device="cpu"), base_url=BASE_URL)


def write_model(folder: Path, card: dict, code: str | None = None) -> Path:
    """Make a model folder holding model.json and, unless code is None, detector.py."""
    import json

    folder.mkdir(parents=True, exist_ok=True)
    (folder / "model.json").write_text(json.dumps(card), encoding="utf-8")
    if code is not None:
        (folder / "detector.py").write_text(code, encoding="utf-8")
    return folder
