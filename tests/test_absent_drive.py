"""A project outside the data folder whose drive is away: Inferra remembers its code and its export, the project
command refuses to make a second project of that export, and no remembered code is given again."""

import json
import shutil
from datetime import date

from conftest import snapshot
from handover_kit import make_handover
from inferra.library import Library
from inferra.migration import prepare_projects
from inferra.project_command import run
from inferra.project_file import new_code
from inferra.project_list import LIST_FILE, new_project_folder, read_known, read_outside, write_outside

DAY = date(2026, 12, 12)
FIRST = new_code(DAY, set())  # the first code of the day, which a new project would get


def today() -> date:
    """The clock of these tests."""
    return DAY


def listed(data):
    """The data folder's list of outside folders as stored."""
    return json.loads((data / LIST_FILE).read_text(encoding="utf-8"))


def moved_out(tmp_path, data, handover):
    """Make the export's project, move it to a stand-in drive and put it on the list; returns its folder there."""
    code, answer = run([str(handover), "--data", str(data)], clock=today)
    assert code == 0 and answer["outcome"] == "created", answer
    drive = tmp_path / "drive"
    drive.mkdir()
    outside = drive / "Plates"
    shutil.move(answer["folder"], outside)
    write_outside(data, [outside])
    return outside


def test_the_list_remembers_each_outside_project_s_code_and_export(tmp_path):
    data, handover = tmp_path / "data", make_handover(tmp_path / "artifacts")
    outside = moved_out(tmp_path, data, handover)
    stored = listed(data)
    assert stored["outside"] == [str(outside.resolve())]
    assert stored["known"] == {str(outside.resolve()): {"code": FIRST, "export_id": "plaque-study-plates-k3x9q2"}}
    assert read_outside(data) == [outside.resolve()]  # read as before


def test_an_away_folder_keeps_its_entry_and_an_entry_off_the_list_is_dropped(tmp_path):
    data, handover = tmp_path / "data", make_handover(tmp_path / "artifacts")
    outside = moved_out(tmp_path, data, handover)
    away = outside.with_name("Plates away")
    outside.rename(away)
    other = new_project_folder(tmp_path / "elsewhere", "Colonies", "20261201a").folder
    write_outside(data, [outside, other])  # the app writes the list while the drive is away
    known = listed(data)["known"]
    assert known[str(outside.resolve())]["code"] == FIRST and known[str(other.resolve())]["code"] == "20261201a"
    write_outside(data, [outside])
    assert list(listed(data)["known"]) == [str(outside.resolve())]
    stray = listed(data)
    stray["known"]["C:/nowhere"] = {"code": "20261111a", "export_id": None}
    (data / LIST_FILE).write_text(json.dumps(stray), encoding="utf-8")
    assert "20261111a" not in {k.code for k in read_known(data).values()}  # an entry whose path is not listed


def test_the_command_refuses_while_the_export_s_project_is_on_a_drive_that_is_away(tmp_path):
    data, handover = tmp_path / "data", make_handover(tmp_path / "artifacts")
    outside = moved_out(tmp_path, data, handover)
    assert run([str(handover), "--data", str(data)], clock=today)[1]["outcome"] == "unchanged"
    away = outside.with_name("Plates away")
    outside.rename(away)
    before = snapshot(data)
    code, answer = run([str(handover), "--data", str(data)], clock=today)
    assert code == 2 and str(outside.resolve()) in answer["reason"]
    assert "connect" in answer["reason"] and LIST_FILE in answer["reason"]
    assert snapshot(data) == before  # no second project
    away.rename(outside)
    code, answer = run([str(handover), "--data", str(data)], clock=today)
    assert code == 0 and answer["outcome"] == "unchanged" and answer["project"] == FIRST


def test_an_away_folder_without_an_entry_gives_a_warning_and_no_refusal(tmp_path):
    data, handover = tmp_path / "data", make_handover(tmp_path / "artifacts")
    data.mkdir()
    gone = tmp_path / "drive" / "Old project"
    (data / LIST_FILE).write_text(json.dumps({"outside": [str(gone)]}), encoding="utf-8")  # as Inferra 0.4 wrote it
    code, answer = run([str(handover), "--data", str(data)], clock=today)
    assert code == 0 and answer["outcome"] == "created"
    assert any(str(gone) in w and "second" in w for w in answer["warnings"]), answer["warnings"]


def test_a_new_project_never_gets_the_code_of_a_project_on_a_drive_that_is_away(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    colonies = new_project_folder(tmp_path / "drive", "Colonies", FIRST).folder
    write_outside(data, [colonies])
    colonies.rename(colonies.with_name("Colonies away"))
    code, answer = run([str(make_handover(tmp_path / "artifacts")), "--data", str(data)], clock=today)
    assert code == 0 and answer["project"] != FIRST
    library = Library(data, tmp_path / "models", "cpu", clock=today)
    assert library.create_project("Bees") not in {FIRST, answer["project"]}


def test_a_start_adds_the_entries_a_list_written_by_inferra_0_4_lacks_and_a_second_start_writes_nothing(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    colonies = new_project_folder(tmp_path / "drive", "Colonies", "20261201a").folder
    (data / LIST_FILE).write_text(json.dumps({"outside": [str(colonies.resolve())]}), encoding="utf-8")
    prepare_projects(data, [], DAY)
    assert listed(data)["known"] == {str(colonies.resolve()): {"code": "20261201a", "export_id": None}}
    before = snapshot(data)
    prepare_projects(data, [], DAY)
    assert snapshot(data) == before
