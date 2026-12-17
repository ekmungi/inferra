"""Shared test fixtures: the demonstration files, made once, and an app serving them."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from inferra.samples import make_demo
from inferra.server import create_app

BASE_URL = "http://127.0.0.1:8800"  # a host the app accepts


@pytest.fixture(autouse=True)
def own_appearance(tmp_path_factory, monkeypatch) -> None:
    """Keep the reader's real choice of light or dark out of every test."""
    monkeypatch.setenv("APPEARANCE_DIR", str(tmp_path_factory.mktemp("appearance")))


@pytest.fixture(scope="session")
def demo_data(tmp_path_factory) -> Path:
    """A data folder whose "demo" project holds the generated picture, its annotation set and the video."""
    data = tmp_path_factory.mktemp("data")
    make_demo(data / "demo")
    return data


@pytest.fixture(scope="session")
def demo_picture(demo_data) -> Path:
    """The demonstration picture, in the demo project's images folder."""
    return demo_data / "demo" / "images" / "spots.png"


@pytest.fixture(scope="session")
def demo_video(demo_data) -> Path:
    """The demonstration video, in the demo project's images folder."""
    return demo_data / "demo" / "images" / "moving-spots.mp4"


@pytest.fixture(scope="session")
def demo_marks(demo_data) -> Path:
    """The demonstration picture's file in the demo project's human annotation set."""
    return demo_data / "demo" / "annotations" / "human" / "spots.marks.json"


@pytest.fixture()
def client(demo_data, tmp_path) -> TestClient:
    """The app on the demonstration files, with an empty models folder: only the example model is listed."""
    return TestClient(create_app(demo_data, tmp_path / "models", device="cpu"), base_url=BASE_URL)


def small_picture(path: Path, size: tuple[int, int] = (20, 10)) -> Path:
    """Write a small white picture at path, making its folders, and return the path."""
    from PIL import Image

    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, "white").save(path)
    return path


def snapshot(folder: Path) -> dict[str, bytes]:
    """Everything under a folder: each file's relative POSIX path with its bytes, and each folder as "<dir>/": b""."""
    found = {}
    for path in sorted(Path(folder).rglob("*")):
        relative = path.relative_to(folder).as_posix()
        found[relative + "/" if path.is_dir() else relative] = b"" if path.is_dir() else path.read_bytes()
    return found


def format1_project(folder: Path, files=(), models=(), layout: dict | None = None, name: str = "", note: str = "",
                    mpp: float | None = None) -> Path:
    """Make a folder holding a format 1 project.json, written by Inferra's format 1 code, and return the folder."""
    from inferra.projects import Project, project_name, write_project

    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    write_project(Project(folder, name or project_name(folder.name), note=note, mpp=mpp, files=tuple(files),
                          models=tuple(models), layout=dict(layout or {})))
    return folder


def write_model(folder: Path, card: dict, code: str | None = None) -> Path:
    """Make a model folder holding model.json and, unless code is None, detector.py."""
    import json

    folder.mkdir(parents=True, exist_ok=True)
    (folder / "model.json").write_text(json.dumps(card), encoding="utf-8")
    if code is not None:
        (folder / "detector.py").write_text(code, encoding="utf-8")
    return folder
