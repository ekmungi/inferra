"""Start Inferra: `uv run inferra` (or `uv run python -m inferra`), then use the browser tab that opens."""

from __future__ import annotations

import argparse
import logging
import os
import threading
import webbrowser
from pathlib import Path

import uvicorn

from inferra.samples import make_demo
from inferra.server import create_app

REPO = Path(__file__).resolve().parent.parent
DEFAULT_PORT = 8800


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
    """Parse the command line, build the app and serve it on this computer only."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=REPO / "data", help="folder of use cases: one folder of pictures, videos or slides each")
    parser.add_argument("--models", type=Path, default=REPO / "models", help="folder of model folders")
    parser.add_argument("--port", type=int, default=int(os.environ.get("INFERRA_PORT", DEFAULT_PORT)))
    parser.add_argument("--device", default="auto", help="auto, cuda or cpu: passed to each model when it loads")
    parser.add_argument("--no-browser", action="store_true", help="do not open a browser tab")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    log = logging.getLogger("inferra")
    if not args.data.exists():  # the first start: a demonstration picture and video to try the example model on
        log.info("making the demonstration files in %s", args.data / "demo")
        make_demo(args.data / "demo")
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
