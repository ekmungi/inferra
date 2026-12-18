"""The web server: who may call it, the listings, and running the example model on a picture and a video."""

import io
import tomllib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from conftest import BASE_URL

DETECTOR_CODE = "class Detector:\n    pass\n"
from inferra import __version__
from inferra.project_file import is_code
from inferra.server import create_app


def demo_id(client):
    """The id the server gives the project named Demo."""
    return next(p["id"] for p in client.get("/api/projects").json() if p["name"] == "Demo")


def media_ids(client):
    """The demo project's media ids by their names in the project."""
    return {m["name"]: m["id"] for m in client.get("/api/media", params={"project": demo_id(client)}).json()}


def project_ids(client):
    """The listed projects' ids by their names."""
    return {p["name"]: p["id"] for p in client.get("/api/projects").json()}


def test_only_this_computer_may_call_it(client):
    other = TestClient(client.app, base_url="http://inferra.example.com")
    assert other.get("/api/version").status_code == 400
    assert client.get("/api/version").status_code == 200


def test_the_version_address_names_the_data_folder_and_the_process(client, demo_data):
    import os

    assert client.get("/api/version").json() == {"version": __version__, "data": str(Path(demo_data).resolve()),
                                                 "pid": os.getpid()}


def test_a_fresh_project_list_shows_a_project_made_a_moment_before(tmp_path):
    from inferra.project_list import new_project_folder

    data = tmp_path / "data"
    new_project_folder(data, "First", "20261212a")
    app = TestClient(create_app(data, tmp_path / "models", device="cpu"), base_url=BASE_URL)
    assert [p["id"] for p in app.get("/api/projects").json()] == ["20261212a"]
    new_project_folder(data, "Second", "20261212b")  # as another program, such as the project command, makes one
    assert [p["id"] for p in app.get("/api/projects").json()] == ["20261212a"]  # the scan of a moment ago is reused
    assert [p["id"] for p in app.get("/api/projects", params={"fresh": 1}).json()] == ["20261212a", "20261212b"]


def test_the_version_is_the_one_the_package_is_released_as():
    project = tomllib.loads((Path(__file__).parents[1] / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert __version__ == project["version"]


def test_a_post_from_another_site_is_refused(client):
    assert client.post("/api/cancel", headers={"origin": "https://elsewhere.example"}).status_code == 403
    assert client.post("/api/cancel", headers={"sec-fetch-site": "cross-site"}).status_code == 403
    assert client.post("/api/cancel", headers={"origin": BASE_URL, "sec-fetch-site": "same-origin"}).status_code == 200


def test_the_page_and_its_scripts_are_served_fresh(client):
    page = client.get("/")
    assert page.status_code == 200 and "Inferra" in page.text and page.headers["cache-control"] == "no-cache"
    assert client.get("/static/app.js").headers["cache-control"] == "no-cache"


def test_the_page_shows_the_version_under_the_name(client):
    page = client.get("/").text
    assert f'<span class="version">v{__version__}</span>' in page
    assert page.index("<h1>Inferra</h1>") < page.index('class="version"') < page.index('id="new-project"')
    assert "{{version}}" not in page


def test_projects_files_and_models_are_listed(client):
    projects = client.get("/api/projects").json()
    assert [u["name"] for u in projects] == ["Demo"] and projects[0]["files"] == 2
    assert projects[0]["kinds"] == {"picture": 1, "video": 1} and projects[0]["inside_data"]
    assert projects[0]["sets"][0]["label"] == "Human annotations" and projects[0]["problems"] == []
    files = {m["name"]: m for m in client.get("/api/media", params={"project": projects[0]["id"]}).json()}
    assert files["images/spots.png"]["kind"] == "picture" and files["images/spots.png"]["marked"]
    assert files["images/moving-spots.mp4"]["kind"] == "video" and not files["images/moving-spots.mp4"]["marked"]
    models = client.get("/api/models").json()
    assert [m["id"] for m in models] == ["blob-finder"] and models[0]["available"]


def test_a_picture_has_tiles_and_a_video_has_frames(client):
    ids = media_ids(client)
    picture, video = ids["images/spots.png"], ids["images/moving-spots.mp4"]
    assert client.get(f"/dz/{picture}.dzi").status_code == 200
    assert client.get(f"/dz/{picture}_files/0/0_0.jpeg").headers["content-type"] == "image/jpeg"
    assert client.get(f"/dz/{video}.dzi").status_code == 404
    frame = client.get(f"/api/media/{video}/frames/12.jpg")
    assert frame.status_code == 200 and Image.open(io.BytesIO(frame.content)).size == (640, 480)
    assert client.get(f"/api/media/{video}/frames/999.jpg").status_code == 404
    assert client.get(f"/api/media/{picture}/frames/0.jpg").status_code == 404
    info = client.get(f"/api/media/{video}").json()
    assert (info["frames"], info["width"], info["sets"]) == (150, 640, [])
    assert client.get(f"/api/media/{picture}/thumbnail").headers["content-type"] == "image/jpeg"
    assert client.get("/api/media/nosuchfile").status_code == 404


def test_the_example_model_runs_on_the_marked_picture_and_is_scored(client):
    picture = media_ids(client)["images/spots.png"]
    result = client.post("/api/detect", json={"media": picture, "model": "blob-finder", "x": 0, "y": 0, "w": 1600, "h": 1200}).json()
    assert not result["cancelled"] and result["frame"] == 0
    (compared,) = result["scores"].values()
    rows = {r["name"]: r for r in compared["rows"]}
    assert rows["all"]["marked"] == 160 and rows["all"]["paired"] >= 150 and rows["all"]["found"] - rows["all"]["paired"] <= 2
    assert len(compared["in_region"]) == len(compared["mark_paired"]) == 160 and len(compared["paired"]) == len(result["objects"])


def test_the_example_model_runs_on_a_video_frame_and_on_a_range(client):
    video = media_ids(client)["images/moving-spots.mp4"]
    region = {"media": video, "model": "blob-finder", "x": 0, "y": 0, "w": 640, "h": 480}
    one = client.post("/api/detect", json={**region, "frame": 60}).json()
    assert one["frame"] == 60 and "score" not in one and sum(one["counts"].values()) >= 15
    span = client.post("/api/detect-range", json={**region, "start": 0, "end": 149, "step": 10}).json()
    assert [f["frame"] for f in span["frames"]] == list(range(0, 150, 10))
    assert (span["start"], span["end"], span["step"]) == (0, 140, 10)
    assert span["frames"][6]["counts"] == one["counts"]  # frame 60 gives the same answer either way


@pytest.mark.parametrize("body, code", [
    ({"x": 2000, "y": 2000, "w": 10, "h": 10}, 400),  # off the picture
    ({"x": 0, "y": 0, "w": 0, "h": 10}, 422),  # no width
])
def test_a_bad_region_is_refused(client, body, code):
    picture = media_ids(client)["images/spots.png"]
    assert client.post("/api/detect", json={"media": picture, "model": "blob-finder", **body}).status_code == code


def test_a_range_needs_a_video_and_a_known_model(client):
    ids = media_ids(client)
    region = {"x": 0, "y": 0, "w": 100, "h": 100, "start": 0, "end": 5}
    assert client.post("/api/detect-range", json={"media": ids["images/spots.png"], "model": "blob-finder", **region}).status_code == 400
    assert client.post("/api/detect-range", json={"media": ids["images/moving-spots.mp4"], "model": "nothing", **region}).status_code == 404


def test_adding_to_an_unknown_project_is_refused(client):
    assert client.post("/api/add", json={"kind": "files", "project": "nowhere"}).status_code == 404


def test_a_model_that_fails_is_reported_and_the_server_carries_on(demo_data, tmp_path):
    from conftest import write_model

    write_model(tmp_path / "models" / "faulty", {"adapter": "detector.py:Detector"},
                "class Detector:\n    def detect(self, image):\n        raise RuntimeError('broken on purpose')\n")
    client = TestClient(create_app(demo_data, tmp_path / "models", device="cpu"), base_url=BASE_URL)
    picture = media_ids(client)["images/spots.png"]
    failed = client.post("/api/detect", json={"media": picture, "model": "faulty", "x": 0, "y": 0, "w": 50, "h": 50})
    assert failed.status_code == 500 and "broken on purpose" in failed.json()["detail"]
    assert client.get("/api/progress").json()["stage"] == "idle"


def test_a_new_project_becomes_a_folder_and_a_tab(demo_data, tmp_path):
    import shutil

    data = tmp_path / "data"
    shutil.copytree(demo_data, data)
    client = TestClient(create_app(data, tmp_path / "models", device="cpu"), base_url=BASE_URL)
    made = client.post("/api/projects", json={"name": "  Viral plaques "})
    assert made.status_code == 200 and made.json()["refused"] == [] and made.json()["marks"] == {"written": 0, "skipped": 0}
    made_id = made.json()["id"]
    assert is_code(made_id) and (data / "Viral plaques" / f"project_inferra_{made_id}.json").is_file()
    listed = {p["id"]: p for p in client.get("/api/projects").json()}
    assert listed[made_id]["files"] == 0 and listed[made_id]["name"] == "Viral plaques"
    assert client.get("/api/media", params={"project": made_id}).json() == []
    again = client.post("/api/projects", json={"name": "viral PLAQUES"})
    assert again.status_code == 409 and "exists already" in again.json()["detail"]


def test_the_tabs_are_in_alphabetical_order_whatever_the_capitals(demo_data, tmp_path):
    import shutil

    data = tmp_path / "data"
    shutil.copytree(demo_data, data)
    client = TestClient(create_app(data, tmp_path / "models", device="cpu"), base_url=BASE_URL)
    for name in ("Zebra fish", "apples", "Bees"):
        assert client.post("/api/projects", json={"name": name}).status_code == 200
    assert [p["name"] for p in client.get("/api/projects").json()] == ["apples", "Bees", "Demo", "Zebra fish"]


@pytest.mark.parametrize("name", ["", "   ", "../outside", ".hidden", "a/b", "a\b", "what?", "CON", "lpt1.txt", "trailing.",
                                  "x" * 61])
def test_a_project_name_that_cannot_be_a_folder_is_refused(client, name, tmp_path):
    answer = client.post("/api/projects", json={"name": name})
    assert answer.status_code == 400 and answer.json()["detail"]
    assert not (tmp_path / "outside").exists()


def test_another_site_cannot_make_a_project(client):
    answer = client.post("/api/projects", json={"name": "sneaky"}, headers={"origin": "https://elsewhere.example"})
    assert answer.status_code == 403


def test_a_project_is_opened_from_the_dialog_and_closed(demo_data, tmp_path, monkeypatch):
    import shutil

    from inferra import sources

    data = tmp_path / "data"
    shutil.copytree(demo_data, data)
    elsewhere = tmp_path / "far" / "plates"
    elsewhere.mkdir(parents=True)
    client = TestClient(create_app(data, tmp_path / "models", device="cpu"), base_url=BASE_URL)
    monkeypatch.setattr(sources, "choose_paths", lambda kind: [elsewhere] if kind == "folder" else [])
    opened = client.post("/api/projects/open", json={}).json()
    plates = opened["id"]
    assert opened["cancelled"] is False and is_code(plates)
    assert project_ids(client) == {"Demo": demo_id(client), "Plates": plates}
    assert client.post("/api/projects/close", json={"project": plates}).json() == {"closed": plates}
    assert list(project_ids(client)) == ["Demo"]
    assert client.post("/api/projects/close", json={"project": plates}).status_code == 404
    monkeypatch.setattr(sources, "choose_paths", lambda kind: [])
    assert client.post("/api/projects/open", json={}).json() == {"id": None, "cancelled": True}


def test_closing_a_data_folder_project_is_refused(client):
    refused = client.post("/api/projects/close", json={"project": demo_id(client)})
    assert refused.status_code == 400 and "data folder" in refused.json()["detail"]
    assert list(project_ids(client)) == ["Demo"]


def test_the_new_project_window_makes_a_project_from_chosen_files_and_models(demo_data, tmp_path, monkeypatch):
    import json
    import shutil

    from conftest import write_model
    from inferra import sources

    data = tmp_path / "data"
    shutil.copytree(demo_data, data)
    shots, place = tmp_path / "shots", tmp_path / "D-drive"
    shots.mkdir()
    place.mkdir()
    Image.new("RGB", (20, 10), "white").save(shots / "a.png")
    counter = write_model(tmp_path / "far" / "counter", {"adapter": "detector.py:Detector"}, DETECTOR_CODE)
    client = TestClient(create_app(data, tmp_path / "models", device="cpu"), base_url=BASE_URL)
    answers = [[shots], [counter], [place]]  # what the dialog returns, in the order the window asks
    monkeypatch.setattr(sources, "choose_paths", lambda kind: answers.pop(0))
    folder = client.post("/api/choose", json={"kind": "folder"}).json()
    assert folder["items"] == [{"name": "shots", "files": 1}]
    model = client.post("/api/choose", json={"kind": "model"}).json()
    assert model["items"] == [{"name": "counter", "id": "counter"}]
    where = client.post("/api/choose", json={"kind": "place"}).json()
    made = client.post("/api/projects", json={"name": "Plates", "note": "6-well", "mpp": 4.5, "place": where["choice"],
                                              "files": [folder["choice"]], "models": ["blob-finder"],
                                              "model_folders": [model["choice"]]})
    plates = made.json()["id"]
    assert made.json() == {"id": plates, "refused": [], "marks": {"written": 0, "skipped": 0}}
    stored_at = place / "Plates" / f"project_inferra_{plates}.json"
    stored = json.loads(stored_at.read_text())
    assert stored["note"] == "6-well" and stored["mpp"] == 4.5
    assert stored["external"]["images"] == [shots.resolve().as_posix() + "/"] and stored["internal"]["images"] == ["images/"]
    assert stored["models"] == ["blob-finder", str(counter.resolve())]
    listed = {p["id"]: p for p in client.get("/api/projects").json()}[plates]
    assert listed["files"] == 1 and listed["models"] == ["blob-finder", "counter"] and not listed["inside_data"]
    saved = client.post("/api/projects/settings", json={"project": plates, "name": "Plates 2", "models": ["counter"]})
    assert saved.status_code == 200
    stored = json.loads(stored_at.read_text())
    assert stored["name"] == "Plates 2" and stored["models"] == [str(counter.resolve())] and stored["mpp"] is None
    expired = client.post("/api/projects", json={"name": "Other", "files": ["no-such-choice"]})
    assert expired.status_code == 400 and "Choose it again" in expired.json()["detail"]


def test_the_window_adds_a_model_exported_to_onnx_which_has_no_python_file(client, tmp_path, monkeypatch):
    from conftest import write_model
    from inferra import sources
    from inferra.onnx.settings import runtime_installed

    decode = [{"class": "spot", "channel": 0, "decoding": "centre_map", "threshold": 0.5}]
    net = write_model(tmp_path / "far" / "spot-net", {"name": "Spot net", "adapter": "builtin:onnx", "classes": ["spot"],
                                                      "onnx": {"file": "net.onnx", "decode": decode}})
    (net / "net.onnx").write_bytes(b"\x08\x07")  # the window only checks the file is there; running it is tested elsewhere
    monkeypatch.setattr(sources, "choose_paths", lambda kind: [net])
    model = client.post("/api/choose", json={"kind": "model"}).json()
    assert model["items"] == [{"name": "Spot net", "id": "spot-net"}]
    made = client.post("/api/projects", json={"name": "Spots", "model_folders": [model["choice"]]})
    assert made.status_code == 200 and made.json()["refused"] == []
    assert {p["id"]: p for p in client.get("/api/projects").json()}[made.json()["id"]]["models"] == ["spot-net"]
    listed = {m["id"]: m for m in client.get("/api/models").json()}["spot-net"]
    assert listed["available"] == runtime_installed()


def test_the_window_cannot_name_a_model_folder_by_path(client, tmp_path):
    sneaky = client.post("/api/projects", json={"name": "Sneaky", "models": [str(tmp_path / "evil")]})
    assert sneaky.status_code == 400 and "Unknown model" in sneaky.json()["detail"]
    assert not (tmp_path / "Sneaky").exists()
    saved = client.post("/api/projects/settings", json={"project": demo_id(client), "name": "Demo", "models": ["C:/evil"]})
    assert saved.status_code == 400



def test_the_page_has_a_status_bar(client):
    page = client.get("/").text
    assert 'id="status"' in page and 'id="status-list"' in page and "/static/status.js" in page
    assert page.index("/static/status.js") < page.index("/static/app.js")
    assert client.get("/static/status.js").status_code == 200


def _handed_over_app(tmp_path, packaged=True):
    """The app on a project made by the project command, with a models folder holding its own "unet", so the
    exported "unet" gets a suffixed id; returns the client, the project's id and that suffixed id."""
    import json as _json

    from conftest import write_model
    from handover_kit import make_handover
    from inferra.project_command import run

    handover = make_handover(tmp_path, packaged=packaged)
    write_model(tmp_path / "models" / "unet", {"adapter": "detector.py:Detector"}, "class Detector: pass")
    code, answer = run([str(handover), "--data", str(tmp_path / "data")])
    assert code == 0, _json.dumps(answer)
    client = TestClient(create_app(tmp_path / "data", tmp_path / "models", device="cpu"), base_url=BASE_URL)
    exported = [m["id"] for m in client.get("/api/models").json() if m["id"].startswith("unet-")]
    assert len(exported) == 1
    return client, answer["project"], exported[0]


def test_a_suffixed_model_shows_its_seen_and_used_as_through_the_record(tmp_path):
    """The case files say "unet"; the exported model is listed as unet-<4 hex>; both routes give the case under it."""
    client, project, exported = _handed_over_app(tmp_path)
    pictures = client.get("/api/media", params={"project": project}).json()
    assert len(pictures) == 3
    for picture in pictures:
        assert picture["case"]["seen"] == {exported: "not seen"} and picture["case"]["used_as"] == {exported: "test"}
    one = client.get(f"/api/media/{pictures[0]['id']}").json()
    assert one["case"]["seen"] == {exported: "not seen"} and one["case"]["used_as"] == {exported: "test"}


def test_projects_without_a_record_serve_case_files_as_before(tmp_path):
    """A project the command did not make: the case file's keys are matched to Inferra's own ids, unchanged."""
    import json as _json

    from conftest import small_picture, write_model
    from inferra.project_file import Entries, Project, write_project

    folder = tmp_path / "data" / "Plates"
    small_picture(folder / "images" / "plate.png")
    (folder / "images" / "plate.case.json").write_text(_json.dumps(
        {"note": "from the lab", "seen": {"UNet": "seen"}, "used_as": {"UNet": "training"}}), encoding="utf-8")
    write_project(Project(folder, "20261209a", "Plates", internal=Entries(images=("images/",))))
    write_model(tmp_path / "models" / "unet", {"adapter": "detector.py:Detector"}, "class Detector: pass")
    client = TestClient(create_app(tmp_path / "data", tmp_path / "models", device="cpu"), base_url=BASE_URL)
    (picture,) = client.get("/api/media", params={"project": "20261209a"}).json()
    assert picture["case"] == {"note": "from the lab", "seen": {"unet": "seen"}, "used_as": {"unet": "training"}}
    assert client.get(f"/api/media/{picture['id']}").json()["case"] == picture["case"]


def test_the_page_loads_the_badge_module_before_the_panes(client):
    """pane.js uses badge.js, so the page loads it first, and the server serves it."""
    page = client.get("/").text
    assert "/static/badge.js" in page and page.index("/static/badge.js") < page.index("/static/pane.js")
    assert client.get("/static/badge.js").status_code == 200
