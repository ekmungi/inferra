"""The web server: who may call it, the listings, and running the example model on a picture and a video."""

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from conftest import BASE_URL
from inferra import __version__
from inferra.server import create_app


def media_ids(client):
    return {m["name"]: m["id"] for m in client.get("/api/media", params={"use_case": "demo"}).json()}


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


def test_use_cases_files_and_models_are_listed(client):
    use_cases = client.get("/api/use-cases").json()
    assert [u["id"] for u in use_cases] == ["demo"] and use_cases[0]["files"] == 2
    files = {m["name"]: m for m in client.get("/api/media", params={"use_case": "demo"}).json()}
    assert files["demo/spots.png"]["kind"] == "picture" and files["demo/spots.png"]["marked"]
    assert files["demo/moving-spots.mp4"]["kind"] == "video" and not files["demo/moving-spots.mp4"]["marked"]
    models = client.get("/api/models").json()
    assert [m["id"] for m in models] == ["blob-finder"] and models[0]["available"]


def test_a_picture_has_tiles_and_a_video_has_frames(client):
    ids = media_ids(client)
    picture, video = ids["demo/spots.png"], ids["demo/moving-spots.mp4"]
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
    picture = media_ids(client)["demo/spots.png"]
    result = client.post("/api/detect", json={"media": picture, "model": "blob-finder", "x": 0, "y": 0, "w": 1600, "h": 1200}).json()
    assert not result["cancelled"] and result["frame"] == 0
    rows = {r["name"]: r for r in result["score"]["rows"]}
    assert rows["all"]["marked"] == 160 and rows["all"]["paired"] >= 150 and rows["all"]["found"] - rows["all"]["paired"] <= 2
    assert len(result["score"]["marks"]) == 160 and all("paired" in o for o in result["objects"])


def test_the_example_model_runs_on_a_video_frame_and_on_a_range(client):
    video = media_ids(client)["demo/moving-spots.mp4"]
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
    picture = media_ids(client)["demo/spots.png"]
    assert client.post("/api/detect", json={"media": picture, "model": "blob-finder", **body}).status_code == code


def test_a_range_needs_a_video_and_a_known_model(client):
    ids = media_ids(client)
    region = {"x": 0, "y": 0, "w": 100, "h": 100, "start": 0, "end": 5}
    assert client.post("/api/detect-range", json={"media": ids["demo/spots.png"], "model": "blob-finder", **region}).status_code == 400
    assert client.post("/api/detect-range", json={"media": ids["demo/moving-spots.mp4"], "model": "nothing", **region}).status_code == 404


def test_adding_to_an_unknown_use_case_is_refused(client):
    assert client.post("/api/add", json={"kind": "files", "use_case": "nowhere"}).status_code == 404


def test_a_model_that_fails_is_reported_and_the_server_carries_on(demo_data, tmp_path):
    from conftest import write_model

    write_model(tmp_path / "models" / "faulty", {"adapter": "detector.py:Detector"},
                "class Detector:\n    def detect(self, image):\n        raise RuntimeError('broken on purpose')\n")
    client = TestClient(create_app(demo_data, tmp_path / "models", device="cpu"), base_url=BASE_URL)
    picture = media_ids(client)["demo/spots.png"]
    failed = client.post("/api/detect", json={"media": picture, "model": "faulty", "x": 0, "y": 0, "w": 50, "h": 50})
    assert failed.status_code == 500 and "broken on purpose" in failed.json()["detail"]
    assert client.get("/api/progress").json()["stage"] == "idle"
