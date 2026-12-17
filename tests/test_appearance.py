"""Light, dark or as the computer: one choice in the shared file, with the page's own setting behind it."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from inferra.look import shared_look
from inferra.server import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    """A client whose shared choice lies in the test's own folder."""
    monkeypatch.setenv("APPEARANCE_DIR", str(tmp_path / "appearance"))
    return TestClient(create_app(tmp_path / "data", tmp_path / "models", device="cpu"), base_url="http://127.0.0.1:8800")


def test_the_copy_of_the_shared_look_is_whole():
    assert shared_look.copy_faults() == []


def test_the_page_starts_as_the_computer_and_wears_the_choice_before_it_is_drawn(client):
    assert client.get("/api/look").json() == {"mode": "auto"}
    head = client.get("/").text.split("</head>")[0]
    assert 'look.wear("auto")' in head and head.index("look.js") < head.index('look.wear("auto")')
    for name in ("look.css", "letters.css", "look.js", "fonts/fira-sans-latin-400-normal.woff2"):
        assert client.get(f"/look/{name}").status_code == 200
    assert client.get("/look/shared_look.py").status_code == 404  # the server's own code is not served


def test_a_choice_is_kept_for_every_app_and_shows_in_the_page(client, tmp_path):
    assert client.post("/api/look", json={"mode": "dark"}).json() == {"mode": "dark", "shared": True}
    assert json.loads((tmp_path / "appearance" / "choice.json").read_text(encoding="utf-8")) == {"mode": "dark"}
    assert client.get("/api/look").json() == {"mode": "dark"} and 'look.wear("dark")' in client.get("/").text


def test_a_choice_made_elsewhere_is_read_again(client):
    client.post("/api/look", json={"mode": "dark"})
    shared_look.save_mode("light")
    assert client.get("/api/look").json() == {"mode": "light"}


def test_an_unknown_mode_is_refused(client):
    assert client.post("/api/look", json={"mode": "pink"}).status_code == 422


def test_a_choice_that_cannot_be_shared_holds_in_this_app(client, monkeypatch):
    client.post("/api/look", json={"mode": "light"})

    def refused(mode):
        raise OSError("read only")

    with monkeypatch.context() as broken:
        broken.setattr(shared_look, "save_mode", refused)
        assert client.post("/api/look", json={"mode": "dark"}).json() == {"mode": "dark", "shared": False}
        assert client.get("/api/look").json() == {"mode": "dark"}  # the file still says light
    client.post("/api/look", json={"mode": "auto"})
    assert client.get("/api/look").json() == {"mode": "auto"}
