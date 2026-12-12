"""What `inferra open <what>` takes <what> to be: a hand-over folder, a folder that holds hand-over folders, a
project's folder, or a project's id or name, tried in the contract's order. Reading only; nothing runs."""

import json

import pytest

from handover_kit import change_manifest, make_handover
from inferra.open_find import Stopped, find, is_handover, listed
from inferra.project_command import run
from inferra.project_list import new_project_folder, write_outside


@pytest.fixture()
def data(tmp_path):
    """A data folder with the projects Plates (from an export), Plaques, Colonies and, outside it, Wells."""
    data = tmp_path / "data"
    assert run([str(make_handover(tmp_path / "artifacts")), "--data", str(data)])[0] == 0
    new_project_folder(data, "Plaques", "20261201a")
    new_project_folder(data, "Colonies", "20261201b")
    wells = new_project_folder(tmp_path / "far", "Wells", "20261201c").folder
    write_outside(data, [wells])
    return data


def stopped(what, data):
    """The Stopped that find raises."""
    with pytest.raises(Stopped) as raised:
        find(str(what), listed(data), data)
    return raised.value


def test_a_hand_over_folder_is_one_whose_manifest_names_a_folder_format(tmp_path, data):
    handover = tmp_path / "artifacts" / "exports" / "inferra"
    assert is_handover(handover) and find(str(handover), listed(data), data) == ("handover", handover.resolve())
    other = tmp_path / "repository"
    other.mkdir()
    (other / "manifest.json").write_text(json.dumps({"name": "a research repository's own manifest"}))
    assert not is_handover(other) and stopped(other, data).outcome == "not_found"


def test_a_folder_that_holds_one_hand_over_folder_gives_it(tmp_path, data):
    assert find(str(tmp_path / "artifacts"), listed(data), data) == (
        "handover", (tmp_path / "artifacts" / "exports" / "inferra").resolve())


def test_several_hand_over_folders_give_a_choice_marked_ready_or_not(tmp_path, data):
    root = tmp_path / "two"
    (root / "exports" / "colonies").mkdir(parents=True)
    make_handover(tmp_path / "made").rename(root / "exports" / "colonies" / "inferra")  # exports/<target>/inferra
    (root / "exports" / "plates" / "inferra").mkdir(parents=True)  # being rebuilt: no manifest yet
    stop = stopped(root, data)
    assert stop.outcome == "needs_choice"
    assert [(c["target"], c["ready"]) for c in stop.fields["choices"]] == [("colonies", True), ("plates", False)]


def test_a_hand_over_folder_without_its_manifest_is_not_ready(tmp_path, data):
    handover = tmp_path / "artifacts" / "exports" / "inferra"
    (handover / "manifest.json").unlink()
    assert stopped(handover, data).outcome == "export_not_ready"
    assert stopped(tmp_path / "artifacts", data).fields == {"folder": str(handover.resolve())}
    assert find("Plaque study: plates", listed(data), data)[0] == "project"  # its earlier project still opens by name


def test_a_project_s_folder_gives_its_project_and_a_folder_of_its_pictures_does_not(tmp_path, data):
    kind, project = find(str(tmp_path / "far" / "Wells"), listed(data), data)
    assert kind == "project" and project.id == "20261201c"
    pictures = tmp_path / "artifacts" / "exports" / "inferra" / "images"
    assert stopped(pictures, data).outcome == "not_found"


def test_text_is_an_id_then_a_whole_name_then_part_of_a_name(data):
    assert find("20261201b", listed(data), data)[1].name == "Colonies"
    assert find("PLAQUES", listed(data), data)[1].id == "20261201a"  # whole name, though "plaque" is in two names
    assert find("lonie", listed(data), data)[1].id == "20261201b"
    choice = stopped("plaq", data)
    assert choice.outcome == "needs_choice" and sorted(c["name"] for c in choice.fields["choices"]) == [
        "Plaque study: plates", "Plaques"]
    missing = stopped("bees", data)
    assert missing.outcome == "not_found" and sorted(missing.fields["names"]) == [
        "Colonies", "Plaque study: plates", "Plaques", "Wells"]
    assert missing.answer()["ok"] is False and missing.answer()["data"] == str(data)


def test_a_manifest_that_cannot_be_read_is_not_a_hand_over_folder(tmp_path):
    handover = make_handover(tmp_path / "artifacts")
    change_manifest(handover, lambda m: m.pop("folder_format"))
    assert not is_handover(handover)
    (handover / "manifest.json").write_text("{half")
    assert not is_handover(handover)
