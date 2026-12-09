"""The project endpoints for annotations: the preview, and writing imported annotations into a set of the project
chosen or made by its label."""

import json
import shutil

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from conftest import BASE_URL
from inferra import sources
from inferra.server import create_app


def project_json(folder):
    """The format 2 project file in a folder, as a dict."""
    (path,) = folder.glob("project_inferra_*.json")
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture()
def place(demo_data, tmp_path):
    """A copy of the demo data, a folder "shots" of two pictures, and a CSV of points for a.png and an unknown name."""
    data = tmp_path / "data"
    shutil.copytree(demo_data, data)
    shots = tmp_path / "shots"
    shots.mkdir()
    Image.new("RGB", (40, 30), "white").save(shots / "a.png")
    Image.new("RGB", (40, 30), "white").save(shots / "b.png")
    points = tmp_path / "points.csv"
    points.write_text("image,x,y,class\na.png,5,6,plaque\na.png,10,12,plaque\nzzz.png,1,1,plaque\n")
    client = TestClient(create_app(data, tmp_path / "models", device="cpu"), base_url=BASE_URL)
    return {"data": data, "shots": shots, "points": points, "client": client}


def choose(client, monkeypatch, kind, paths):
    """What the server's dialog returns for kind when the person chooses paths."""
    monkeypatch.setattr(sources, "choose_paths", lambda asked: list(paths))
    return client.post("/api/choose", json={"kind": kind}).json()


def made_plates(place, monkeypatch, label="Plaque counts"):
    """Make the project Plates from the shots folder with the points imported into the set label; returns
    (project id, the import's id, the folder choice)."""
    client = place["client"]
    folder = choose(client, monkeypatch, "folder", [place["shots"]])
    notes = choose(client, monkeypatch, "annotation-files", [place["points"]])
    seen = client.post("/api/annotations/preview", json={"annotations": [notes["choice"]], "files": [folder["choice"]],
                                                         "set_label": label}).json()
    made = client.post("/api/projects", json={"name": "Plates", "files": [folder["choice"]], "imports": [seen["import"]],
                                              "distance": 12, "set_label": label})
    assert made.status_code == 200, made.text
    assert made.json()["marks"] == {"written": 1, "skipped": 0}
    return made.json()["id"], seen["import"], notes["choice"]


def test_annotations_are_previewed_then_written_into_a_set_of_the_project(place, monkeypatch):
    client, data, shots, points = place["client"], place["data"], place["shots"], place["points"]
    folder = choose(client, monkeypatch, "folder", [shots])
    notes = choose(client, monkeypatch, "annotation-files", [points])
    seen = client.post("/api/annotations/preview", json={"annotations": [notes["choice"]], "files": [folder["choice"]]}).json()
    assert seen["pictures"] == 1 and seen["objects"] == 2 and seen["classes"] == {"plaque": 2}
    assert seen["unmatched"] == 1 and seen["without"] == 1 and seen["have_marks"] == 0
    made = client.post("/api/projects", json={"name": "Plates", "files": [folder["choice"]], "imports": [seen["import"]],
                                              "distance": 12, "set_label": "Plaque counts"})
    assert made.json()["marks"] == {"written": 1, "skipped": 0}
    written = json.loads((data / "Plates" / "annotations" / "plaque-counts" / "a.marks.json").read_text())
    assert written["picture"] == "shots/a.png" and written["distance"] == 12
    (stored,) = project_json(data / "Plates")["internal"]["annotations"]
    assert stored == {"path": "annotations/plaque-counts/", "label": "Plaque counts", "format": "csv", "shape": "points",
                      "classes": ["plaque"], "made_from": str(points)}
    assert not (shots / "a.marks.json").exists()
    plates = made.json()["id"]
    listed = {m["name"]: m for m in client.get("/api/media", params={"project": plates}).json()}
    assert listed["shots/a.png"]["marked"] and not listed["shots/b.png"]["marked"]
    project = {p["id"]: p for p in client.get("/api/projects").json()}[plates]
    assert [s["label"] for s in project["sets"]] == ["Plaque counts"] and project["problems"] == []


def test_a_second_import_with_the_same_label_keeps_existing_annotations_unless_replaced(place, monkeypatch):
    client, data = place["client"], place["data"]
    plates, pending, _ = made_plates(place, monkeypatch)
    target = data / "Plates" / "annotations" / "plaque-counts" / "a.marks.json"
    target.write_text(json.dumps({"picture": "shots/a.png", "note": "by hand", "distance": 12, "marks": []}))
    again = client.post("/api/projects/settings", json={"project": plates, "name": "Plates", "imports": [pending],
                                                        "set_label": "plaque COUNTS"})
    assert again.json()["marks"] == {"written": 0, "skipped": 1}
    assert json.loads(target.read_text())["note"] == "by hand"
    replaced = client.post("/api/projects/settings", json={"project": plates, "name": "Plates", "imports": [pending],
                                                           "set_label": "Plaque counts", "replace_marks": True})
    assert replaced.json()["marks"] == {"written": 1, "skipped": 0}
    assert len(json.loads(target.read_text())["marks"]) == 2
    assert [p.name for p in target.parent.iterdir()] == ["a.marks.json"]
    (stored,) = project_json(data / "Plates")["internal"]["annotations"]
    assert stored["label"] == "Plaque counts" and stored["made_from"] == str(place["points"])


def test_an_import_with_another_label_makes_a_second_set(place, monkeypatch):
    client, data = place["client"], place["data"]
    plates, pending, _ = made_plates(place, monkeypatch)
    second = client.post("/api/projects/settings", json={"project": plates, "name": "Plates", "imports": [pending],
                                                         "set_label": "Second count"})
    assert second.json()["marks"] == {"written": 1, "skipped": 0}
    assert (data / "Plates" / "annotations" / "second-count" / "a.marks.json").is_file()
    stored = project_json(data / "Plates")["internal"]["annotations"]
    assert [(s["label"], s["path"]) for s in stored] == [("Plaque counts", "annotations/plaque-counts/"),
                                                        ("Second count", "annotations/second-count/")]
    project = {p["id"]: p for p in client.get("/api/projects").json()}[plates]
    assert [s["label"] for s in project["sets"]] == ["Plaque counts", "Second count"]


def test_the_preview_counts_pictures_with_annotations_in_the_named_set(place, monkeypatch):
    client = place["client"]
    plates, _, notes = made_plates(place, monkeypatch)

    def have_marks(label):
        """How many pictures the preview says have annotations in the set label already."""
        seen = client.post("/api/annotations/preview", json={"annotations": [notes], "project": plates,
                                                             "set_label": label})
        return seen.json()["have_marks"]

    assert have_marks("Plaque counts") == 1 and have_marks("plaque counts") == 1
    assert have_marks("Another set") == 0


def test_annotations_combined_from_two_formats_name_both_originals_and_the_first_format(place, monkeypatch):
    client, data, shots, points = place["client"], place["data"], place["shots"], place["points"]
    own = place["points"].parent / "b.marks.json"
    own.write_text(json.dumps({"note": "", "distance": 8, "marks": [{"x": 3, "y": 4, "cls": "cell"}]}))
    folder = choose(client, monkeypatch, "folder", [shots])
    first = choose(client, monkeypatch, "annotation-files", [points])
    second = choose(client, monkeypatch, "annotation-files", [own])
    seen = client.post("/api/annotations/preview", json={"annotations": [first["choice"], second["choice"]],
                                                         "files": [folder["choice"]]}).json()
    assert seen["format"] == "mixed" and seen["pictures"] == 2
    made = client.post("/api/projects", json={"name": "Plates", "files": [folder["choice"]], "imports": [seen["import"]],
                                              "set_label": "Both"})
    assert made.json()["marks"] == {"written": 2, "skipped": 0}
    (stored,) = project_json(data / "Plates")["internal"]["annotations"]
    assert stored["format"] == "csv" and stored["made_from"] == [str(points), str(own)]
    assert stored["classes"] == ["cell", "plaque"]


@pytest.mark.parametrize("label", ["", "   ", "x" * 61])
def test_a_set_label_that_is_empty_or_too_long_is_refused(place, monkeypatch, label):
    client = place["client"]
    refused = client.post("/api/projects", json={"name": "Plates", "set_label": label})
    assert refused.status_code == 422 and not (place["data"] / "Plates").exists()
    demo = next(p["id"] for p in client.get("/api/projects").json() if p["name"] == "Demo")
    assert client.post("/api/projects/settings", json={"project": demo, "name": "Demo", "set_label": label}).status_code == 422
    notes = choose(client, monkeypatch, "annotation-files", [place["points"]])
    assert client.post("/api/annotations/preview", json={"annotations": [notes["choice"]], "project": demo,
                                                         "set_label": label}).status_code == 422


def coco_polygons(folder, *names):
    """A COCO file in folder giving each named picture one square outline of class plaque; returns its path."""
    path = folder / "outlines.json"
    path.write_text(json.dumps({
        "images": [{"id": i, "file_name": name} for i, name in enumerate(names)],
        "categories": [{"id": 1, "name": "plaque"}],
        "annotations": [{"image_id": i, "category_id": 1, "segmentation": [[2, 2, 12, 2, 12, 12, 2, 12]]}
                        for i in range(len(names))]}))
    return path


def preview(client, monkeypatch, annotations, folder_choice, label):
    """The preview of one annotation file against the chosen folder, for the set label."""
    notes = choose(client, monkeypatch, "annotation-files", [annotations])
    return client.post("/api/annotations/preview", json={"annotations": [notes["choice"]], "files": [folder_choice],
                                                         "set_label": label}).json()


def test_the_preview_names_the_shape_of_what_it_read(place, monkeypatch):
    client = place["client"]
    folder = choose(client, monkeypatch, "folder", [place["shots"]])["choice"]
    outlined = preview(client, monkeypatch, coco_polygons(place["shots"].parent, "a.png"), folder, "Shapes")
    assert outlined["shape"] == "outlines" and outlined["objects"] == 1
    assert preview(client, monkeypatch, place["points"], folder, "Shapes")["shape"] == "points"


def test_the_set_records_the_shape_imported(place, monkeypatch):
    client, data = place["client"], place["data"]
    folder = choose(client, monkeypatch, "folder", [place["shots"]])["choice"]
    outlines = preview(client, monkeypatch, coco_polygons(place["shots"].parent, "a.png", "b.png"), folder, "Shapes")
    made = client.post("/api/projects", json={"name": "Plates", "files": [folder], "imports": [outlines["import"]],
                                              "set_label": "Shapes"})
    assert made.json()["marks"] == {"written": 2, "skipped": 0}

    def stored_shape():
        """The shape the project file records for the set."""
        (stored,) = project_json(data / "Plates")["internal"]["annotations"]
        return stored["shape"]

    assert stored_shape() == "outlines"
    plates = made.json()["id"]

    def import_into_set(pending):
        """Import a previewed file into the set again, replacing the annotations of the pictures it has."""
        saved = client.post("/api/projects/settings", json={"project": plates, "name": "Plates", "imports": [pending],
                                                            "set_label": "Shapes", "replace_marks": True})
        return saved.json()["marks"]

    points = preview(client, monkeypatch, place["points"], folder, "Shapes")
    assert import_into_set(points["import"]) == {"written": 1, "skipped": 0}
    assert stored_shape() == "mixed"  # a.png now holds points, b.png still outlines
    assert import_into_set(outlines["import"]) == {"written": 2, "skipped": 0}
    assert stored_shape() == "outlines"  # every picture of the set was replaced


def settings_place(demo_data, tmp_path):
    """The app on a copy of the demo data with three more models; returns (client, demo id, demo folder)."""
    from conftest import write_model

    data = tmp_path / "data"
    shutil.copytree(demo_data, data)
    for name in ("alpha", "beta", "gamma"):
        write_model(tmp_path / "models" / name, {"adapter": "builtin:onnx"})
    client = TestClient(create_app(data, tmp_path / "models", device="cpu"), base_url=BASE_URL)
    demo = next(p for p in client.get("/api/projects").json() if p["name"] == "Demo")
    folder = next(f for f in data.iterdir() if f.is_dir() and list(f.glob("project_inferra_*.json")))
    return client, demo["id"], folder


def add_on_disk(folder, model):
    """Add a model to the project file on disk directly, as another program would: through a temporary file, so
    the app's background scan never reads half a file."""
    from inferra.safe_write import write_text_safely

    (path,) = folder.glob("project_inferra_*.json")
    raw = json.loads(path.read_text(encoding="utf-8"))
    write_text_safely(path, json.dumps({**raw, "models": [*raw["models"], model]}))


def test_settings_keep_a_model_another_program_added(demo_data, tmp_path):
    client, demo, folder = settings_place(demo_data, tmp_path)
    assert client.post("/api/projects/settings", json={"project": demo, "name": "Demo",
                                                       "models": ["blob-finder", "alpha"]}).status_code == 200
    client.get("/api/projects")  # the scan is now cached, with blob-finder and alpha
    add_on_disk(folder, "beta")
    saved = client.post("/api/projects/settings", json={"project": demo, "name": "Demo", "models": ["blob-finder"],
                                                        "shown_models": ["blob-finder", "alpha"]})
    assert saved.status_code == 200 and project_json(folder)["models"] == ["blob-finder", "beta"]


def test_settings_without_a_shown_list_replace_the_models_as_before(demo_data, tmp_path):
    client, demo, folder = settings_place(demo_data, tmp_path)
    client.post("/api/projects/settings", json={"project": demo, "name": "Demo", "models": ["blob-finder", "alpha"]})
    add_on_disk(folder, "beta")
    saved = client.post("/api/projects/settings", json={"project": demo, "name": "Demo", "models": ["blob-finder"]})
    assert saved.status_code == 200 and project_json(folder)["models"] == ["blob-finder"]


def test_a_save_that_waits_too_long_for_another_program_says_so(demo_data, tmp_path, monkeypatch):
    import inferra.library as library
    from inferra.file_lock import LockTimeout

    client, demo, folder = settings_place(demo_data, tmp_path)

    def busy(folder, what, wait=10.0):
        raise LockTimeout(f"{what} is being changed by another program. Try again in a moment.")

    monkeypatch.setattr(library, "held", busy)
    saved = client.post("/api/projects/settings", json={"project": demo, "name": "Demo", "models": []})
    assert saved.status_code == 409 and "Demo is being changed by another program" in saved.json()["detail"]


def test_api_projects_lists_unchecked_models_by_inferras_id(tmp_path):
    """A model the exporter did not check is offered, and /api/projects names it in unchecked by the id Inferra
    gave its folder; a project without a record lists none."""
    from test_server import _handed_over_app

    client, project, exported = _handed_over_app(tmp_path, packaged=False)
    listed = {p["id"]: p for p in client.get("/api/projects").json()}
    assert listed[project]["unchecked"] == [exported] and exported in listed[project]["models"]
    assert all(p["unchecked"] == [] for key, p in listed.items() if key != project)


def test_a_checked_model_is_not_listed_as_unchecked(tmp_path):
    """A model whose packaged is true is not named in unchecked."""
    from test_server import _handed_over_app

    client, project, _ = _handed_over_app(tmp_path)
    assert next(p for p in client.get("/api/projects").json() if p["id"] == project)["unchecked"] == []
