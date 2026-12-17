"""The local web server: media and their tiles or frames, the models, and model runs.

It runs on your own computer and listens on 127.0.0.1 only, so it has no accounts. It refuses any
request whose Host header names another computer, which stops a web page from reaching it through DNS
rebinding, and any POST that a page on another site sends. Files are addressed by an id from the
listing, never by a path.
"""

from __future__ import annotations

import json
import logging
import os
import threading
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from inferra import __version__, sources
from inferra.appearance import Appearance, look_routes
from inferra.area_results import area_routes, set_references, with_areas
from inferra.detection import detect_frames, detect_region, frame_numbers
from inferra.file_lock import LockTimeout
from inferra.heat_maps import heat_routes, with_heat
from inferra.label_results import label_routes, picture_answers
from inferra.landmark_results import landmark_routes
from inferra.number_results import number_routes
from inferra.object_results import object_routes
from inferra.library import Library
from inferra.plugins import ModelSpec
from inferra.project_routes import choose, project_routes
from inferra.runs import RunManager
from inferra.scoring import scored
from inferra.tiling import Cancelled

log = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).resolve().parent / "static"
# The only names a browser on this computer uses for the server. A web page that points its own
# domain name at 127.0.0.1 (DNS rebinding) still sends that domain as the Host, so it is refused.
ALLOWED_HOSTS = ("127.0.0.1", "localhost")


class Region(BaseModel):
    """A run's file, model and rectangle, in full-resolution image pixels."""

    media: str = Field(min_length=1, max_length=40)
    model: str = Field(min_length=1, max_length=80)
    x: float = Field(ge=0)
    y: float = Field(ge=0)
    w: float = Field(gt=0)
    h: float = Field(gt=0)
    # The panes of one press of Run share a group: they queue behind each other, and a new press
    # stops them all. Without a group, a run stops every earlier run.
    group: str | None = Field(default=None, max_length=40)
    # The page's own name for this run, with which it can be cancelled alone
    run: str | None = Field(default=None, max_length=60)


class DetectRequest(Region):
    frame: int = Field(default=0, ge=0)


class RangeRequest(Region):
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    step: int = Field(default=1, ge=1, le=10_000)


class AddRequest(BaseModel):
    """Open the dialog to add files to a project, or a model folder; the paths come from the dialog, never from here."""

    kind: Literal["folder", "files", "model"]
    project: str | None = Field(default=None, max_length=80)


class Answer(JSONResponse):
    """A JSON answer that any text can be part of. Half of a character pair, which a damaged file or a broken file
    name can hold and no answer can, is sent as a question mark."""

    def render(self, content: object) -> bytes:
        """The answer's bytes, written as JSONResponse writes them."""
        text = json.dumps(content, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        return text.encode("utf-8", "replace")


def create_app(data_dir: Path, models_dir: Path | None, device: str = "cpu") -> FastAPI:
    """Build the app for a data folder (media, one folder per project) and a models folder (model folders)."""
    app = FastAPI(title="Inferra", version=__version__, default_response_class=Answer)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(ALLOWED_HOSTS))
    data_folder = Path(data_dir).resolve()  # as /api/version names it
    library = Library(data_dir, models_dir, device)
    library.prepare()  # finish interrupted moves, move format 1 projects to format 2, adopt plain folders
    runs = RunManager()

    @app.middleware("http")
    async def same_site_posts_only(request, call_next):
        # A page on another site may send a plain POST here (to cancel a run, say); browsers mark it, so refuse it
        if request.method == "POST":
            origin = urlsplit(request.headers.get("origin", "")).hostname
            fetch_site = request.headers.get("sec-fetch-site", "same-origin")
            if (origin is not None and origin not in ALLOWED_HOSTS) or fetch_site not in ("same-origin", "none"):
                return JSONResponse({"detail": "Requests from other sites are refused."}, status_code=403)
        return await call_next(request)

    @app.middleware("http")
    async def revalidate_page(request, call_next):
        # The page and its scripts must never come from the browser's cache after Inferra is updated
        response = await call_next(request)
        if request.url.path == "/" or request.url.path.startswith(("/static/", "/look/")):
            response.headers["Cache-Control"] = "no-cache"
        return response

    @app.exception_handler(StarletteHTTPException)
    async def refused(_request, error: StarletteHTTPException) -> Answer:
        return Answer({"detail": error.detail}, error.status_code, error.headers)  # a reason can name a broken file

    @app.exception_handler(LockTimeout)
    async def busy(_request, error: LockTimeout) -> Answer:
        # Another program, such as the project command, held the project longer than a save waits
        return Answer({"detail": str(error)}, 409)

    # ---- Projects and media ---------------------------------------------------------------------

    app.include_router(project_routes(library, runs))
    app.include_router(label_routes(library))
    app.include_router(number_routes(library))
    app.include_router(object_routes(library))
    appearance = Appearance(data_folder)
    app.include_router(look_routes(appearance))
    app.include_router(area_routes(library))
    app.include_router(heat_routes(library))
    app.include_router(landmark_routes(library))

    @app.get("/api/media")
    def media(project: str | None = None) -> list[dict]:
        keys: dict[str | None, dict[str, str]] = {}  # each project's case keys, found once in this request

        def keys_of(project_id: str | None) -> dict[str, str]:
            if project_id not in keys:
                keys[project_id] = library.keys_for(project_id)
            return keys[project_id]

        return [{"id": m.id, "name": m.name, "kind": m.kind, "project": m.project,
                 "marked": library.is_marked(m.id), "case": library.case(m.id, keys_of(m.project))}
                for m in library.media(project).values()]

    @app.get("/api/media/{media_id}")
    def media_info(media_id: str) -> dict:
        source, item = library.source(media_id), library.info(media_id)
        sets = library.annotations(media_id)  # every set that holds the picture, in one answer
        stat = item.path.stat()
        return {"id": media_id, "name": item.name, "kind": item.kind, "width": source.width, "height": source.height,
                "version": f"{stat.st_size}-{int(stat.st_mtime)}",  # in frame addresses, so a replaced video is not shown from the cache
                "frames": source.frames, "fps": source.fps, "mpp": source.mpp, "case": library.case(media_id), "sets": sets,
                "answers": picture_answers(library, media_id, sets, (source.width, source.height))}  # what each model's own run saved for the picture

    @app.get("/api/media/{media_id}/thumbnail")
    def thumbnail(media_id: str) -> Response:
        return Response(library.thumbnail(media_id), media_type="image/jpeg", headers={"Cache-Control": "max-age=3600"})

    @app.get("/api/media/{media_id}/frames/{frame}.jpg")
    def video_frame(media_id: str, frame: int) -> Response:
        source = library.source(media_id)
        if source.kind != "video":
            raise HTTPException(404, "not a video")
        try:
            data = source.frame_jpeg(frame)
        except ValueError as error:
            raise HTTPException(404, str(error)) from None
        return Response(data, media_type="image/jpeg", headers={"Cache-Control": "max-age=3600"})

    @app.get("/dz/{media_id}.dzi")
    def dzi(media_id: str) -> Response:
        source = library.source(media_id)
        if source.kind == "video":
            raise HTTPException(404, "a video has no tiles; ask for its frames")
        return Response(source.dzi(), media_type="application/xml")

    @app.get("/dz/{media_id}_files/{level}/{address}.jpeg")
    def tile(media_id: str, level: int, address: str) -> Response:
        source = library.source(media_id)
        if source.kind == "video":
            raise HTTPException(404, "a video has no tiles")
        try:
            col, row = (int(part) for part in address.split("_"))
            data = source.tile(level, col, row)
        except ValueError:
            raise HTTPException(404, "no such tile") from None
        return Response(data, media_type="image/jpeg", headers={"Cache-Control": "max-age=3600"})

    # ---- Models and runs ---------------------------------------------------------------------------

    @app.get("/api/models")
    def models() -> list[dict]:
        return [spec.public() for spec in library.models()]

    def ready_detector(ticket, spec: ModelSpec):
        """The loaded detector, reporting the loading stage when it is not in memory yet."""
        if not library.is_loaded(spec.id):
            ticket.stage("loading", spec.name)
        return library.detector(spec)

    def run_or_report(work, spec: ModelSpec, request: Region) -> dict:
        """Run work in the queue; a cancel becomes {"cancelled": True} and a failure an HTTP error."""
        try:
            return runs.run(work, group=request.group, label=spec.id, name=request.run)
        except Cancelled:
            return {"cancelled": True}
        except ValueError as error:  # includes RegionTooLarge, whose message says what to do
            raise HTTPException(400, str(error)) from None
        except Exception as error:  # a model that fails to load or run must not stop the server
            log.exception("run failed for model %s", spec.id)
            raise HTTPException(500, f"The model could not run: {error}") from None

    @app.post("/api/detect")
    def detect(request: DetectRequest) -> dict:
        source, spec = library.source(request.media), library.spec(request.model)
        sets = library.annotations(request.media)

        def work(ticket):
            detector = ready_detector(ticket, spec)
            return detect_region(source, detector, spec, request.x, request.y, request.w, request.h, frame=request.frame, cancel=ticket)

        result = run_or_report(work, spec, request)
        if result.get("cancelled"):
            return result
        # Scored against every set, so the page can switch sets without running again
        compared = scored(result, sets, spec.classes)
        if "areas" in compared:  # the model's areas against each set's, and packed for the page
            compared = with_areas(compared, set_references(library, request.media, sets))
        return {**with_heat(compared), "cancelled": False, "model": spec.id, "media": request.media}

    @app.post("/api/detect-range")
    def detect_range(request: RangeRequest) -> dict:
        source, spec = library.source(request.media), library.spec(request.model)
        if source.kind != "video":
            raise HTTPException(400, "Only a video has a range of frames.")
        try:
            frames = frame_numbers(source, request.start, request.end, request.step)
        except ValueError as error:
            raise HTTPException(400, str(error)) from None

        def work(ticket):
            detector = ready_detector(ticket, spec)
            return detect_frames(source, detector, spec, frames, request.x, request.y, request.w, request.h, cancel=ticket)

        result = run_or_report(work, spec, request)
        if result.get("cancelled"):
            return result
        return {**result, "cancelled": False, "model": spec.id, "media": request.media,
                "start": frames[0], "end": frames[-1], "step": request.step}

    @app.get("/api/progress")
    def progress() -> dict:
        return runs.status()

    @app.post("/api/cancel")
    def cancel(run: str | None = Query(default=None, max_length=60)) -> dict:
        """Stop every run, or only the one the page named run."""
        runs.cancel(run)
        return {"cancelled": True}

    # ---- The add buttons ---------------------------------------------------------------------------

    @app.post("/api/add")
    def add(request: AddRequest) -> dict:
        if request.kind != "model" or request.project is not None:
            library.project(request.project)  # 404 before any dialog opens
        paths = choose(request.kind)
        if not paths:
            return {"added": 0, "refused": [], "cancelled": True}
        if request.kind == "model":
            done = sources.add_model(library.data_dir, paths[0])
            if request.project is not None and not done.refused:
                library.add_model_to(request.project, paths[0])  # the model joins the project it was added in
        else:
            done = library.add_files(request.project, paths)
        return {"added": done.added, "refused": done.refused, "cancelled": False}

    # ---- The page ------------------------------------------------------------------------------------

    @app.get("/")
    def page() -> HTMLResponse:
        """The page, with Inferra's version and the mode it wears, so that it never shows the other theme first."""
        html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
        return HTMLResponse(html.replace("{{version}}", __version__).replace("{{mode}}", appearance.mode()))

    @app.get("/api/version")
    def version() -> dict:
        """The version, the data folder this copy uses and its process, so `inferra open` knows whom it reached."""
        return {"version": __version__, "data": str(data_folder), "pid": os.getpid()}

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    threading.Thread(target=_prepare_thumbnails, args=(library,), daemon=True, name="thumbnails").start()
    return app


def _prepare_thumbnails(library: Library) -> None:
    """Make the missing thumbnails in the background at start-up, so the side panel fills quickly."""
    for media_id, item in library.media().items():
        try:
            library.thumbnail(media_id)
        except Exception:  # an unreadable file is reported when it is opened
            log.exception("could not make a thumbnail of %s", item.name)
