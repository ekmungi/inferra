"""Start Inferra: `uv run inferra` (or `uv run python -m inferra`), then use the browser tab that opens.

Three commands do one job instead and load none of the server's code, so the server's imports sit in the
functions that start it: `inferra project <hand-over folder>` makes or updates the project of a hand-over folder
(inferra.project_command), `inferra open <what>` shows one project, starting Inferra when needed
(inferra.open_command), and `inferra model check <model folder>` runs a model on pictures as Inferra would
(inferra.model_check)."""

from __future__ import annotations

import argparse
import importlib
import logging
import os
import threading
import sys
import traceback
import webbrowser
from pathlib import Path

from inferra import __version__

HOME = Path.home() / ".inferra"  # outside the code folder, so a fresh clone or an update never touches your files
DEFAULT_PORT = 8800
DEMO_MARK = ".demo-made"  # hidden, so the data folder's scan skips it
# The commands other than the server: the words that name each, and the module whose main(argv) runs it
COMMANDS = ((("project",), "inferra.project_command"), (("open",), "inferra.open_command"),
            (("model", "check"), "inferra.model_check"))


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


def pause_for_a_key() -> None:
    """Keep the window open after an error until a key is pressed, so the person can read why Inferra stopped."""
    print("\nInferra stopped with the error above. Press a key to close this window.", flush=True)
    try:
        import msvcrt
    except ImportError:
        input()
        return
    msvcrt.getch()


def main() -> None:
    """Parse the command line, build the app and serve it on this computer only; or run one of the commands
    `inferra project`, `inferra open` and `inferra model check`."""
    for words, module in COMMANDS:
        if sys.argv[1:1 + len(words)] == list(words):
            raise SystemExit(importlib.import_module(module).main(sys.argv[1 + len(words):]))
    parser = argparse.ArgumentParser(description=__doc__)
    # argparse prints and exits while it parses, so nothing is prepared, served or opened
    parser.add_argument("--version", action="version", version=f"inferra {__version__}")
    parser.add_argument("--data", type=Path, default=HOME / "data",
                        help="folder of projects: one folder of pictures, videos or slides each (default: ~/.inferra/data)")
    parser.add_argument("--models", type=Path, default=HOME / "models", help="folder of model folders (default: ~/.inferra/models)")
    parser.add_argument("--port", type=int, default=int(os.environ.get("INFERRA_PORT", DEFAULT_PORT)))
    parser.add_argument("--device", default="auto", help="auto, cuda or cpu: passed to each model when it loads")
    parser.add_argument("--no-browser", action="store_true", help="do not open a browser tab")
    parser.add_argument("--pause-on-error", action="store_true",
                        help="after an error, keep the window open until a key is pressed")
    args = parser.parse_args()
    if not args.pause_on_error:
        serve(args)
        return
    try:
        serve(args)
    except KeyboardInterrupt:  # Ctrl+C stops Inferra as usual
        raise
    except SystemExit as stop:  # uvicorn exits with code 1 when it cannot take the port
        if stop.code not in (0, None):
            pause_for_a_key()
        raise
    except BaseException:
        traceback.print_exc()
        pause_for_a_key()
        raise SystemExit(1) from None


def serve(args: argparse.Namespace) -> None:
    """Prepare the data folder, build the app and serve it until it is stopped."""
    import uvicorn

    from inferra.server import create_app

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
