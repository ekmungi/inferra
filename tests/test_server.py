"""The web server: who may call it, the listings, and running the example model on a picture and a video."""

import io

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
    assert client.get("/api/version").json() == {"version": __version__}


def test_a_post_from_another_site_is_refused(client):
    assert client.post("/api/cancel", headers={"origin": "https://elsewhere.example"}).status_code == 403
    assert client.post("/api/cancel", headers={"sec-fetch-site": "cross-site"}).status_code == 403
    assert client.post("/api/cancel", headers={"origin": BASE_URL, "sec-fetch-site": "same-origin"}).status_code == 200


def test_the_page_and_its_scripts_are_served_fresh(client):
    page = client.get("/")
    assert page.status_code == 200 and "Inferra" in page.text and page.headers["cache-control"] == "no-cache"
    assert client.get("/static/app.js").headers["cache-control"] == "no-cache"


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
    assert (info["frames"], info["width"], info["marks"]) == (150, 640, [])
    assert client.get(f"/api/media/{picture}/thumbnail").headers["content-type"] == "image/jpeg"
    assert client.get("/api/media/nosuchfile").status_code == 404


def test_the_example_model_runs_on_the_marked_picture_and_is_scored(client):
    picture = media_ids(client)["images/spots.png"]
    result = client.post("/api/detect", json={"media": picture, "model": "blob-finder", "x": 0, "y": 0, "w": 1600, "h": 1200}).json()
    assert not result["cancelled"] and result["frame"] == 0
    rows = {r["name"]: r for r in result["score"]["rows"]}
    assert rows["all"]["marked"] == 160 and rows["all"]["paired"] >= 150 and rows["all"]["found"] - rows["all"]["paired"] <= 2
    assert len(result["score"]["marks"]) == 160 and all("paired" in o for o in result["objects"])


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


def test_annotations_are_previewed_then_written_into_the_project_folder(demo_data, tmp_path, monkeypatch):
    import json
    import shutil

    from inferra import sources

    data = tmp_path / "data"
    shutil.copytree(demo_data, data)
    shots = tmp_path / "shots"
    shots.mkdir()
    Image.new("RGB", (40, 30), "white").save(shots / "a.png")
    Image.new("RGB", (40, 30), "white").save(shots / "b.png")
    points = tmp_path / "points.csv"
    points.write_text("image,x,y,class\na.png,5,6,plaque\na.png,10,12,plaque\nzzz.png,1,1,plaque\n")
    client = TestClient(create_app(data, tmp_path / "models", device="cpu"), base_url=BASE_URL)
    answers = [[shots], [points]]
    monkeypatch.setattr(sources, "choose_paths", lambda kind: answers.pop(0))
    folder = client.post("/api/choose", json={"kind": "folder"}).json()
    notes = client.post("/api/choose", json={"kind": "annotation-files"}).json()
    seen = client.post("/api/annotations/preview", json={"annotations": [notes["choice"]], "files": [folder["choice"]]}).json()
    assert seen["pictures"] == 1 and seen["objects"] == 2 and seen["classes"] == {"plaque": 2}
    assert seen["unmatched"] == 1 and seen["without"] == 1 and seen["have_marks"] == 0
    made = client.post("/api/projects", json={"name": "Plates", "files": [folder["choice"]], "imports": [seen["import"]],
                                              "distance": 12})
    assert made.json()["marks"] == {"written": 1, "skipped": 0}
    plates = made.json()["id"]
    written = json.loads((data / "Plates" / "annotations" / "human-annotations" / "a.marks.json").read_text())
    assert written["picture"] == "shots/a.png" and written["distance"] == 12 and not (shots / "a.marks.json").exists()
    listed = {m["name"]: m for m in client.get("/api/media", params={"project": plates}).json()}
    assert listed["shots/a.png"]["marked"] and not listed["shots/b.png"]["marked"]
    again = client.post("/api/projects/settings", json={"project": plates, "name": "Plates", "imports": [seen["import"]]})
    assert again.json()["marks"] == {"written": 0, "skipped": 1}  # marks there already are kept unless replaced
