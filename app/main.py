"""Loopback application. Blocking PDF, HTTP and SQLite work uses sync routes."""

import os
import re
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Form, Query, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import gemini, retrieval
from .pipeline import analyze
from .provider import Config
from .schemas import (
    Answer,
    BaseModel,
    Decision,
    DraftRequest,
    Mode,
    Problem,
    Question,
    Recent,
    Report,
    Suggestions,
)
from .storage import Store

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = dict(A="Juniper", B="Cobalt", C="Orchid", D="Willow", E="Aster")
EXAMPLES = {**SAMPLES, "F": "Cedar"}


class Health(BaseModel):
    local: bool
    assisted: bool
    gemini: bool
    semantic: bool
    gemini_model: str | None
    max_bytes: int
    max_pages: int


class Example(BaseModel):
    id: str
    name: str
    requests_text: str


def upload(file, field, limit):
    blob = file.file.read(limit + 1)
    if len(blob) > limit:
        raise Problem(
            "oversize",
            f"The {field} draft exceeds the upload limit.",
            field,
            "Choose a smaller PDF.",
            413,
        )
    if not blob:
        raise Problem("empty", f"The {field} file is empty.", field)
    if not blob.startswith(b"%PDF-") or file.content_type not in (
        "application/pdf",
        "application/octet-stream",
        None,
    ):
        raise Problem("type", f"The {field} file must be a PDF.", field, status=415)
    name = re.sub(
        r"[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]",
        "",
        file.filename.replace("\\", "/").split("/")[-1],
    ).strip()
    return blob, name[:240] or f"{field}.pdf"


def create_app(db_path=None, config=None, transport=None):
    store = Store(Path(db_path or os.getenv("CLAUSE_DB", "data/clausetrace.sqlite3")))
    config = config or Config()
    limit = int(os.getenv("CLAUSE_MAX_MIB", "10")) * 1024 * 1024
    pages = int(os.getenv("CLAUSE_MAX_PAGES", "20"))

    @asynccontextmanager
    async def lifespan(_):
        store.init()
        yield

    api = FastAPI(
        title="ClauseTrace", version="2.0", lifespan=lifespan, docs_url=None, redoc_url=None
    )

    @api.get("/docs", include_in_schema=False)
    def docs():
        return get_swagger_ui_html(
            openapi_url="/openapi.json",
            title="ClauseTrace API",
            swagger_js_url="/vendor/swagger-ui-bundle.js",
            swagger_css_url="/vendor/swagger-ui.css",
            swagger_favicon_url="/mark.svg",
            swagger_ui_parameters={"validatorUrl": None},
        )

    api.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
    )

    @api.middleware("http")
    async def guard(request, call_next):
        if request.method in ("POST", "DELETE", "PUT", "PATCH"):
            origin = request.headers.get("origin")
            if origin and origin not in {
                "http://" + request.headers["host"],
                "http://localhost:5173",
                "http://127.0.0.1:5173",
            }:
                return JSONResponse(
                    {
                        "code": "origin",
                        "message": "Unknown origin.",
                        "action": "Use the local app.",
                    },
                    403,
                )
        if request.method == "POST":
            length = request.headers.get("content-length", "")
            if (
                not length.isdigit()
                or len(length) > 10
                or int(length) > 2 * limit + 65536
                or "transfer-encoding" in request.headers
            ):
                return JSONResponse(
                    Problem(
                        "size",
                        "Invalid or oversized upload.",
                        "drafts",
                        "Use smaller PDFs with a known length.",
                        413,
                    ).body,
                    413,
                )
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @api.exception_handler(Problem)
    async def problem(_, exc):
        return JSONResponse(exc.body, exc.status)

    @api.exception_handler(RequestValidationError)
    async def invalid(_, exc):
        field = str(exc.errors()[0]["loc"][-1])
        return JSONResponse(
            Problem(
                "invalid",
                f"Invalid or missing {field}.",
                field,
                "Check your files and form fields.",
            ).body,
            422,
        )

    @api.exception_handler(sqlite3.Error)
    async def db_error(*_):
        return JSONResponse(
            Problem(
                "storage",
                "Storage is unavailable.",
                "database",
                "Check free space and folder permissions.",
            ).body,
            503,
        )

    @api.get("/api/health")
    def health() -> Health:
        store.recent(1)
        return Health(
            local=True,
            assisted=config.ready,
            gemini=config.google_ready,
            gemini_model=config.google_model if config.google_ready else None,
            semantic=retrieval.available(config),
            max_bytes=limit,
            max_pages=pages,
        )

    @api.get("/api/examples")
    def examples(extended: bool = False) -> list[Example]:
        return [
            Example(
                id=k,
                name=v,
                requests_text=(ROOT / "examples" / k / "requests.txt").read_text(encoding="utf8"),
            )
            for k, v in (EXAMPLES if extended else SAMPLES).items()
        ]

    @api.get("/api/examples/{key}/{version}")
    def sample(key: str, version: str):
        if key not in EXAMPLES or version not in ("v1", "v2"):
            raise Problem(
                "example", "Example not found.", "example", "Choose a listed example.", 404
            )
        return FileResponse(
            ROOT / "examples" / key / (version + ".pdf"),
            media_type="application/pdf",
            filename=f"{EXAMPLES[key]}-{version}.pdf",
        )

    @api.post("/api/comparisons", status_code=201)
    def create(
        original: UploadFile,
        revised: UploadFile,
        requests_text: str = Form("", max_length=8000),
        mode: Mode = Form("local"),
        allow_external: bool = Form(False),
    ) -> Report:
        lines = [line for line in requests_text.splitlines() if line.strip()]
        if len(lines) > 40 or any(len(line) > 500 for line in lines):
            raise Problem(
                "requests",
                "Use up to 40 requests, each under 501 characters.",
                "requests_text",
                "Shorten or split the list.",
            )
        files, names = zip(
            upload(original, "original", limit), upload(revised, "revised", limit), strict=True
        )
        report = analyze(files, names, lines, mode, allow_external, config, pages, transport)
        store.save(report)
        return report

    @api.get("/api/comparisons")
    def history(limit: int = Query(40, ge=1, le=100)) -> list[Recent]:
        return store.recent(limit)

    @api.post("/api/requests/parse")
    def draft(request: DraftRequest) -> Suggestions:
        try:
            return gemini.suggest(request, config, transport)
        except gemini.AIError as error:
            raise Problem(
                "suggestions",
                str(error),
                "text",
                "Keep your note or edit the requests manually.",
                502,
            ) from None

    @api.post("/api/comparisons/{uid}/questions")
    def ask(uid: str, question: Question) -> Answer:
        return gemini.ask(store.read(uid), question, config, transport)

    @api.get("/api/comparisons/{uid}")
    def read(uid: str) -> Report:
        return store.read(uid)

    @api.post("/api/comparisons/{uid}/reviews", status_code=201)
    def review(uid: str, decision: Decision) -> Report:
        return store.read(uid, decision)

    @api.delete("/api/comparisons/{uid}", status_code=204)
    def delete(uid: str):
        store.delete(uid)
        return Response(status_code=204)

    dist = ROOT / "web" / "dist"
    if dist.is_dir():
        api.mount("/", StaticFiles(directory=dist, html=True), name="web")
    return api


app = create_app()
