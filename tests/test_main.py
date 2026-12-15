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


def test_version_prints_the_name_and_the_version_and_starts_nothing(monkeypatch, capsys):
    import sys

    import pytest

    import inferra.__main__ as start
    from inferra import __version__

    def serve(args):
        raise AssertionError("--version started Inferra")

    monkeypatch.setattr(start, "serve", serve)
    monkeypatch.setattr(sys, "argv", ["inferra", "--version"])
    with pytest.raises(SystemExit) as raised:
        start.main()
    assert raised.value.code == 0
    assert capsys.readouterr().out == f"inferra {__version__}\n"


def _main_with(monkeypatch, failure, argv=("--pause-on-error",)):
    """Run main with serve replaced by one that raises failure; whether it paused, and what main raised."""
    import sys

    import pytest

    import inferra.__main__ as start

    def serve(args):
        raise failure

    paused = []
    monkeypatch.setattr(start, "serve", serve)
    monkeypatch.setattr(start, "pause_for_a_key", lambda: paused.append(True))
    monkeypatch.setattr(sys, "argv", ["inferra", *argv])
    with pytest.raises(BaseException) as raised:
        start.main()
    return bool(paused), raised.value


def test_pause_on_error_keeps_the_window_open_after_an_error_until_a_key(monkeypatch, capsys):
    paused, raised = _main_with(monkeypatch, RuntimeError("the data folder cannot be made"))
    assert paused and isinstance(raised, SystemExit) and raised.code == 1
    assert "the data folder cannot be made" in capsys.readouterr().err
    paused, raised = _main_with(monkeypatch, SystemExit(1))  # uvicorn's exit when the port is taken
    assert paused and raised.code == 1


def test_pause_on_error_lets_ctrl_c_and_a_clean_end_close_the_window(monkeypatch):
    assert _main_with(monkeypatch, KeyboardInterrupt())[0] is False
    assert _main_with(monkeypatch, SystemExit(0))[0] is False
    paused, raised = _main_with(monkeypatch, RuntimeError("no pause asked"), argv=())
    assert not paused and isinstance(raised, RuntimeError)
