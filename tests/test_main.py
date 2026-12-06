"""Starting Inferra: where its files live, and the demonstration files made on the first start."""

from inferra.__main__ import DEMO_MARK, HOME, prepare_data


def test_inferra_keeps_its_files_in_the_home_folder_not_in_the_code_folder():
    from pathlib import Path

    import inferra

    assert HOME == Path.home() / ".inferra"
    assert not HOME.resolve().is_relative_to(Path(inferra.__file__).resolve().parent.parent)


def test_the_demo_is_made_once_even_beside_other_projects(tmp_path):
    import shutil

    from inferra.project_file import project_files

    (tmp_path / "inflammation").mkdir()  # projects copied in before the first start
    assert prepare_data(tmp_path)
    assert (tmp_path / "demo" / "images" / "spots.png").is_file() and (tmp_path / DEMO_MARK).is_file()
    assert len(project_files(tmp_path / "demo")) == 1
    shutil.rmtree(tmp_path / "demo")
    assert not prepare_data(tmp_path)  # deleted on purpose, so it stays deleted
    assert not (tmp_path / "demo").exists()


def test_a_demo_folder_from_an_earlier_start_is_left_alone(tmp_path):
    (tmp_path / "demo").mkdir()
    assert not prepare_data(tmp_path)
    assert list((tmp_path / "demo").iterdir()) == []
