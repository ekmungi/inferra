"""Start Inferra: `uv run inferra` (or `uv run python -m inferra`), then use the browser tab that opens.

`inferra project <hand-over folder>` makes or updates the project of a hand-over folder instead
(inferra.project_command); it loads none of the server's code, so the server's imports sit in the functions
that start it."""

from __future__ import annotations

import argparse
import logging
import os
import threading
import sys
import webbrowser
from pathlib import Path

HOME = Path.home() / ".inferra"  # outside the code folder, so a fresh clone or an update never touches your files
DEFAULT_PORT = 8800
DEMO_MARK = ".demo-made"  # hidden, so the data folder's scan skips it


def prepare_data(data_dir: Path) -> bool:
    """Make the demonstration files the first time, even when the data folder holds other projects already.

    Returns True when it made them. Once made, they are not made again, so deleting the demo folder is for good.
    """
    from inferra.samples import make_demo

    data_dir = Path(data_dir)
    mark = data_dir / DEMO_MARK
    if mark.exists() or (data_dir / "demo").exists():
        return False
    make_demo(data_dir / "demo")
    mark.write_text("Inferra made the demo folder once. Delete the folder if you no longer want it; it will not come back.\n",
                    encoding="utf-8")
    return True


def pick_device(requested: str) -> str:
    """Use the graphics card when PyTorch is installed and sees one, unless a device was named."""
    if requested != "auto":
        return requested
    try:
        import torch
    except ImportError:
        return "cpu"
    return "cuda" if torch.cuda.is_available() else "cpu"


def main() -> None:
    """Parse the command line, build the app and serve it on this computer only; or run `inferra project`."""
    if sys.argv[1:2] == ["project"]:
        from inferra.project_command import main as project_main

        raise SystemExit(project_main(sys.argv[2:]))
    if sys.argv[1:3] == ["model", "check"]:
        from inferra.model_check import main as check_main

        raise SystemExit(check_main(sys.argv[3:]))
    import uvicorn

    from inferra.server import create_app

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=HOME / "data",
                        help="folder of projects: one folder of pictures, videos or slides each (default: ~/.inferra/data)")
    parser.add_argument("--models", type=Path, default=HOME / "models", help="folder of model folders (default: ~/.inferra/models)")
    parser.add_argument("--port", type=int, default=int(os.environ.get("INFERRA_PORT", DEFAULT_PORT)))
    parser.add_argument("--device", default="auto", help="auto, cuda or cpu: passed to each model when it loads")
    parser.add_argument("--no-browser", action="store_true", help="do not open a browser tab")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    log = logging.getLogger("inferra")
    if prepare_data(args.data):  # the first start: a demonstration picture and video to try the example model on
        log.info("made the demonstration files in %s", args.data / "demo")
    args.models.mkdir(parents=True, exist_ok=True)
    device = pick_device(args.device)
    log.info("data %s, models %s, device %s", args.data, args.models, device)
    url = f"http://127.0.0.1:{args.port}"
    if not args.no_browser:
        threading.Timer(1.5, webbrowser.open, args=(url,)).start()
    log.info("Inferra is at %s (press Ctrl+C here to stop it)", url)
    uvicorn.run(create_app(args.data, args.models, device), host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
