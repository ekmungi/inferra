"""Hand-over folders and the projects made from them, for the tests of the project command and format 3."""

from pathlib import Path

from inferra.handover_record import Handover
from inferra.project_file import Entries, Project, write_project


def write_handover_project(folder: Path, code: str, record: Handover, name: str = "Plates") -> Path:
    """Make folder hold a format 3 project file with record, and the empty images/ and annotations/ folders.

    Returns the folder.
    """
    folder = Path(folder)
    for sub in ("images", "annotations"):
        (folder / sub).mkdir(parents=True, exist_ok=True)
    write_project(Project(folder, code, name, internal=Entries(images=("images/",)), handover=record))
    return folder
