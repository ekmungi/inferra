"""Writing a file whole through a fresh temporary file that never follows a file or link placed at its name."""

import os

import pytest

from inferra.annotations import write_marks
from inferra.project_file import Project, file_name, read_project, write_project
from inferra.project_list import LIST_FILE, read_outside, write_outside
from inferra.safe_write import PART, write_file_safely, write_text_safely


def names(folder):
    """The names in a folder, sorted."""
    return sorted(p.name for p in folder.iterdir())


def test_a_file_is_written_whole_and_no_temporary_file_stays(tmp_path):
    target = tmp_path / "a.json"
    write_text_safely(target, '{"name": "Plaque plates é"}')
    assert target.read_bytes() == '{"name": "Plaque plates é"}'.encode("utf-8") and names(tmp_path) == ["a.json"]
    write_file_safely(target, b"new")
    assert target.read_bytes() == b"new" and names(tmp_path) == ["a.json"]


def test_a_stale_temporary_file_is_removed_and_the_write_succeeds(tmp_path):
    target = tmp_path / "a.json"
    target.write_bytes(b"old")
    (tmp_path / ("a.json" + PART)).write_bytes(b"left by a write that was cut off")
    write_file_safely(target, b"new")
    assert target.read_bytes() == b"new" and names(tmp_path) == ["a.json"]


def test_a_link_at_the_temporary_name_is_removed_and_what_it_points_to_is_untouched(tmp_path):
    elsewhere = tmp_path / "elsewhere.txt"
    elsewhere.write_bytes(b"someone else's file")
    target = tmp_path / "a.json"
    try:
        os.symlink(elsewhere, tmp_path / ("a.json" + PART))
    except (OSError, NotImplementedError):
        pytest.skip("this system does not let the tests make a symbolic link")
    write_file_safely(target, b"new")
    assert elsewhere.read_bytes() == b"someone else's file" and target.read_bytes() == b"new"
    assert not os.path.lexists(tmp_path / ("a.json" + PART))


def test_a_second_name_of_another_file_at_the_temporary_name_is_not_written_through(tmp_path):
    elsewhere = tmp_path / "elsewhere.txt"
    elsewhere.write_bytes(b"someone else's file")
    try:
        os.link(elsewhere, tmp_path / ("a.json" + PART))  # a hard link needs no extra rights on Windows
    except (OSError, NotImplementedError):
        pytest.skip("this system does not let the tests make a hard link")
    write_file_safely(tmp_path / "a.json", b"new")
    assert elsewhere.read_bytes() == b"someone else's file" and (tmp_path / "a.json").read_bytes() == b"new"
    assert names(tmp_path) == ["a.json", "elsewhere.txt"]


def test_a_failed_write_keeps_the_old_file_and_leaves_no_temporary_file(tmp_path, monkeypatch):
    target = tmp_path / "a.json"
    target.write_bytes(b"old")

    def refuse(source, destination):
        raise OSError(28, "There is not enough space on the disk")

    monkeypatch.setattr("inferra.safe_write.os.replace", refuse)
    with pytest.raises(OSError, match="not enough space"):
        write_file_safely(target, b"new")
    assert target.read_bytes() == b"old" and names(tmp_path) == ["a.json"]


def test_inferras_files_are_written_past_a_stale_temporary_file(tmp_path):
    folder = tmp_path / "plates"
    folder.mkdir()
    for name in (file_name("20261206a"), LIST_FILE, "a.marks.json"):
        (folder / (name + PART)).write_bytes(b"stale")
    project = Project(folder, "20261206a", "Plates")
    write_project(project)
    write_outside(folder, [tmp_path / "far"])
    write_marks({"note": "", "distance": 10, "marks": []}, folder / "a.marks.json")
    assert read_project(folder) == project and read_outside(folder) == [(tmp_path / "far").resolve()]
    assert names(folder) == sorted([file_name("20261206a"), LIST_FILE, "a.marks.json"])


def refusing_replace(monkeypatch, times):
    """Make os.replace refuse with PermissionError the first times calls (every call when times is None)."""
    import inferra.safe_write as safe_write

    real, calls = os.replace, []

    def replace(src, dst):
        calls.append(dst)
        if times is None or len(calls) <= times:
            raise PermissionError(13, "The file is being used by another process")
        real(src, dst)

    monkeypatch.setattr(safe_write.os, "replace", replace)
    return calls


def test_a_refused_rename_is_tried_again(tmp_path, monkeypatch):
    target = tmp_path / "a.json"
    target.write_bytes(b"old")
    calls = refusing_replace(monkeypatch, 2)
    write_file_safely(target, b"new")
    assert target.read_bytes() == b"new" and len(calls) == 3 and names(tmp_path) == ["a.json"]


def test_a_rename_refused_every_time_fails_and_keeps_the_old_file(tmp_path, monkeypatch):
    from inferra.safe_write import RENAME_TRIES

    target = tmp_path / "a.json"
    target.write_bytes(b"old")
    calls = refusing_replace(monkeypatch, None)
    with pytest.raises(PermissionError):
        write_file_safely(target, b"new")
    assert target.read_bytes() == b"old" and len(calls) == RENAME_TRIES and names(tmp_path) == ["a.json"]
