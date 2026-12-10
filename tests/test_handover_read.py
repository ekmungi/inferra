"""Reading and checking a hand-over folder: each refusal the folder alone decides, and a good folder read whole."""

import shutil
import unicodedata
from pathlib import Path

import pytest

from conftest import snapshot
from handover_kit import change_manifest, make_handover
from inferra.handover_read import Model, Refusal, read_handed, readable_models

REBUILT = "this export is being rebuilt, or a rebuild stopped; run the export again"
SYNCING = "let it finish syncing"
CAFE = "café.png"  # é as one composed character
CAFE_SPLIT = unicodedata.normalize("NFD", CAFE)  # e followed by a combining accent


def manifest(edit):
    """An edit of the folder that changes its manifest with edit."""
    return lambda folder: change_manifest(folder, edit)


def picture(n: int, **fields):
    """A manifest edit that sets fields of picture n (counted from 1)."""
    return manifest(lambda m: m["pictures"][n - 1].update(fields))


def renamed(n: int, name: str):
    """A manifest edit that gives picture n another name, with its file and case file named to match."""
    stem = name.rsplit(".", 1)[0]
    return picture(n, name=name, file=f"images/{name}", case_file=f"images/{stem}.case.json")


def removed(relative: str):
    """An edit of the folder that deletes one of its files."""
    return lambda folder: (folder / relative).unlink()


def write(relative: str, text: str):
    """An edit of the folder that writes text into one of its files."""
    return lambda folder: (folder / relative).write_text(text, encoding="utf-8")


def repeated(key: str, count: int, change):
    """A manifest edit that makes the list under key hold count copies of its first entry, each passed to change."""
    return manifest(lambda m: m.update({key: [change(dict(m[key][0]), n) for n in range(count)]}))


BAD = {
    "missing manifest": (removed("manifest.json"), (REBUILT,)),
    "manifest not JSON": (write("manifest.json", "{not json"), (REBUILT,)),
    "manifest a list": (write("manifest.json", "[]"), (REBUILT,)),
    "manifest format 2": (manifest(lambda m: m.update(format=2)),
                          ("this hand-over folder is manifest format 2; this Inferra reads format 1; update Inferra",)),
    "folder format 2": (manifest(lambda m: m.update(folder_format=2)), ("folder format 2", "update Inferra")),
    "format true": (manifest(lambda m: m.update(format=True)), ("format",)),
    "format missing": (manifest(lambda m: m.pop("format")), ("format",)),
    "revision too short": (manifest(lambda m: m.update(revision="a" * 63)), ("revision",)),
    "name not text": (manifest(lambda m: m.update(name=7)), ("name",)),
    "no pictures": (manifest(lambda m: m.update(pictures=[])), ("no pictures",)),
    "501 pictures": (repeated("pictures", 501, lambda p, n: p), ("at most 500",)),
    "501 models": (repeated("models", 501, lambda e, n: {**e, "id": f"m{n}"}), ("at most 500",)),
    "61-character name": (manifest(lambda m: m.update(name="x" * 61)), ("at most 60",)),
    "export id with a capital": (manifest(lambda m: m.update(export_id="Plates-k3x9q2")),
                                 ("lowercase letters, digits and hyphens",)),
    "model id marks": (manifest(lambda m: m["models"][0].update(id="marks")), ('model id "marks"',)),
    "model id in capitals": (manifest(lambda m: m["models"][0].update(id="UNet")), ('model id "UNet"',)),
    "model id twice": (repeated("models", 2, lambda e, n: e), ('"unet"', "twice")),
    "size true": (picture(1, size=True), ("size",)),
    "size 1234.0": (picture(1, size=1234.0), ("size",)),
    "packaged as text": (manifest(lambda m: m["models"][0].update(packaged="true")), ("packaged",)),
    "run id a number": (manifest(lambda m: m["models"][0].update(run_id=3)), ("run_id",)),
    "models null": (manifest(lambda m: m.update(models=None)), ("models",)),
    "pictures an object": (manifest(lambda m: m.update(pictures={"a": 1})), ("pictures",)),
    "ground truth not marks": (manifest(lambda m: m["ground_truth"].update(format="coco")), ("marks",)),
    "names differing in capitals": (renamed(2, "PLATE-01.png"), ("plate-01.png", "PLATE-01.png")),
    "names in two Unicode forms": (lambda f: (renamed(1, CAFE)(f), renamed(2, CAFE_SPLIT)(f)), (CAFE, CAFE_SPLIT)),
    "name not the file name": (picture(1, name="other.png"), ("other.png",)),
    "case file not beside": (picture(1, case_file="ground-truth/plate-01.case.json"), ("beside",)),
    "picture leading out": (picture(1, file="../plate-01.png"), ("../plate-01.png", "outside the hand-over folder")),
    "ground-truth file leading out": (manifest(lambda m: m["ground_truth"]["files"][0].update(file="../../x.marks.json")),
                                      ("../../x.marks.json", "outside the hand-over folder")),
    "ground-truth folder leading out": (manifest(lambda m: m["ground_truth"].update(folder="..")),
                                        ("outside the hand-over folder",)),
    "missing picture": (removed("images/plate-02.png"), ("images/plate-02.png", SYNCING)),
    "missing case file": (removed("images/plate-02.case.json"), ("images/plate-02.case.json", SYNCING)),
    "missing ground-truth file": (removed("ground-truth/plate-03.marks.json"), ("plate-03.marks.json", SYNCING)),
    "picture of another size": (manifest(lambda m: m["pictures"][0].update(size=m["pictures"][0]["size"] + 1)),
                                ("images/plate-01.png", SYNCING)),
    "model folder a full path": (lambda f: change_manifest(f, lambda m: m["models"][0].update(
        folder=str((f.parent / "models" / "unet").resolve()))), ("unet", "full path")),
}


@pytest.mark.parametrize(("edit", "words"), BAD.values(), ids=BAD.keys())
def test_a_bad_handover_folder_is_refused_with_its_reason(tmp_path, edit, words):
    """Each fault the folder alone decides is refused, and the reason says what is wrong in plain words."""
    folder = make_handover(tmp_path)
    edit(folder)
    with pytest.raises(Refusal) as refused:
        read_handed(folder)
    for word in words:
        assert word in str(refused.value)


def test_a_missing_handover_folder_is_not_available(tmp_path):
    """A folder that is not there is refused as not available on this computer."""
    with pytest.raises(Refusal, match="not available on this computer"):
        read_handed(tmp_path / "nowhere")


def test_a_missing_manifest_gives_the_contracts_message_whole(tmp_path):
    """The refusal for a missing manifest is the contract's own sentence and nothing more."""
    folder = make_handover(tmp_path)
    (folder / "manifest.json").unlink()
    with pytest.raises(Refusal) as refused:
        read_handed(folder)
    assert str(refused.value) == REBUILT


def test_a_refusal_names_at_most_five_missing_files(tmp_path):
    """Seven missing pictures: the reason names five of them and counts the rest."""
    folder = make_handover(tmp_path, pictures=8)
    for n in range(1, 8):
        (folder / "images" / f"plate-0{n}.png").unlink()
    with pytest.raises(Refusal) as refused:
        read_handed(folder)
    reason = str(refused.value)
    assert sum(f"plate-0{n}.png" in reason for n in range(1, 8)) == 5
    assert "2 more" in reason


def test_a_revision_in_capitals_is_read_in_lowercase(tmp_path):
    """The contract allows any 64 hexadecimal characters, so capitals are read, and stored in lowercase so that the
    same revision written either way compares equal."""
    folder = make_handover(tmp_path)
    change_manifest(folder, lambda m: m.update(revision="AB" * 32))
    assert read_handed(folder).revision == "ab" * 32


def test_a_good_handover_folder_is_read(tmp_path):
    """The export id, revision, name, pictures with their paths, reference marks, classes and models come back."""
    folder = make_handover(tmp_path)
    handed = read_handed(folder)
    assert handed.folder == folder.resolve()
    assert (handed.export_id, handed.revision, handed.name) == ("plaque-study-plates-k3x9q2", "a" * 64,
                                                                 "Plaque study: plates")
    assert [p.name for p in handed.pictures] == ["plate-01.png", "plate-02.png", "plate-03.png"]
    assert [p.path for p in handed.pictures] == [(folder / "images" / f"plate-0{n}.png").resolve() for n in (1, 2, 3)]
    assert handed.marks_folder == (folder / "ground-truth").resolve()
    assert handed.marks_files == tuple((folder / "ground-truth" / f"plate-0{n}.marks.json").resolve() for n in (1, 2, 3))
    assert handed.classes == ("plaque",)
    assert handed.models == (Model("unet", (folder.parent / "models" / "unet").resolve(), True),)


def test_a_key_the_command_does_not_know_is_ignored(tmp_path):
    """Keys the contract does not list, at the top or in an entry, do not stop the folder from being read."""
    folder = make_handover(tmp_path)
    change_manifest(folder, lambda m: (m.update(colour="blue"), m["pictures"][0].update(extra=[1, 2]),
                                       m["models"][0].update(notes={"a": 1})))
    assert len(read_handed(folder).pictures) == 3


def test_a_model_whose_packaged_is_false_is_still_read(tmp_path):
    """A model the exporter did not check is read like any other, with packaged false."""
    folder = make_handover(tmp_path, packaged=False)
    assert read_handed(folder).models[0].packaged is False


def test_a_model_folder_without_model_json_is_left_out_with_its_reason(tmp_path):
    """A model folder whose model.json is missing is left out, and its reason names model.json."""
    folder = make_handover(tmp_path, models=("unet", "yolo"))
    (folder.parent / "models" / "unet" / "model.json").unlink()
    kept, left_out = readable_models(read_handed(folder))
    assert [m.id for m in kept] == ["yolo"]
    assert list(left_out) == ["unet"] and "model.json" in left_out["unet"]


def test_a_model_folder_that_is_missing_is_left_out_as_not_available(tmp_path):
    """A model folder that is not there is left out as not available on this computer."""
    folder = make_handover(tmp_path)
    shutil.rmtree(folder.parent / "models" / "unet")
    kept, left_out = readable_models(read_handed(folder))
    assert kept == () and "not available on this computer" in left_out["unet"]


def test_a_model_whose_card_names_a_missing_file_is_left_out(tmp_path):
    """A model.json that names a Python file the folder lacks is left out with Inferra's reason."""
    folder = make_handover(tmp_path)
    (folder.parent / "models" / "unet" / "detector.py").unlink()
    kept, left_out = readable_models(read_handed(folder))
    assert kept == () and "detector.py" in left_out["unet"]


def test_reading_a_handover_folder_writes_nothing(tmp_path):
    """Reading and checking the folder and its models leaves every file and folder under the root as it was."""
    folder = make_handover(tmp_path)
    before = snapshot(tmp_path)
    readable_models(read_handed(folder))
    with pytest.raises(Refusal):
        read_handed(Path(tmp_path) / "nowhere")
    assert snapshot(tmp_path) == before
