"""The add buttons' storage: adding folders, files and model folders that stay where they are."""

import json

from PIL import Image

from conftest import write_model
from inferra.sources import add_media, add_model, added_media, added_models, media_id, read_sources


def picture(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (20, 10), "white").save(path)
    return path


def test_a_folder_and_a_file_are_added_once_each(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    folder = tmp_path / "shots"
    picture(folder / "a.png")
    picture(folder / "sub" / "b.jpg")
    picture(folder / ".hidden" / "c.png")
    (folder / "notes.txt").write_text("not a picture")
    single = picture(tmp_path / "single.png")
    done = add_media(data, "traffic", [folder, single])
    assert done.added == 3 and done.refused == []
    listed = added_media(data)
    assert [m.name for m in listed] == ["shots/a.png", "shots/sub/b.jpg", "single.png"]
    assert {m.project for m in listed} == {"traffic"} and listed[2].id == media_id(single)
    assert add_media(data, "traffic", [folder]).added == 0  # added before


def test_paths_that_cannot_be_added_are_refused_with_a_reason(tmp_path):
    data = tmp_path / "data"
    inside = picture(data / "demo" / "x.png")
    text = tmp_path / "notes.txt"
    text.write_text("no")
    done = add_media(data, "demo", [tmp_path / "missing", text, inside])
    assert done.added == 0 and len(done.refused) == 3
    assert "not found" in done.refused[0] and "not a picture" in done.refused[1] and "already" in done.refused[2]
    assert read_sources(data) == {"media": [], "models": []}


def test_a_model_folder_is_added_only_when_its_model_json_is_valid(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    good = write_model(tmp_path / "good", {"adapter": "detector.py:Detector"}, "class Detector:\n    pass\n")
    bad = write_model(tmp_path / "bad", {"adapter": "nothing"}, "")
    empty = tmp_path / "empty"
    empty.mkdir()
    assert add_model(data, good).added == 1
    assert add_model(data, good).added == 0  # added before
    assert "not valid" in add_model(data, bad).refused[0]
    assert "no model.json" in add_model(data, empty).refused[0]
    assert added_models(data) == [good.resolve()]


def test_a_damaged_list_reads_as_empty(tmp_path):
    (tmp_path / ".sources.json").write_text(json.dumps({"media": [{"path": 3}]}))
    assert read_sources(tmp_path) == {"media": [], "models": []}


def test_a_list_written_by_inferra_0_1_still_reads(tmp_path):
    (tmp_path / ".sources.json").write_text(json.dumps({"media": [{"use_case": "traffic", "path": "C:/x.png"}], "models": []}))
    assert read_sources(tmp_path)["media"] == [{"project": "traffic", "path": "C:/x.png"}]
