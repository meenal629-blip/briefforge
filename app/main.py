import os
import re
import time
from pathlib import Path

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse

from . import db, files, gemini
from .audit import merge_reply, rescore
from .bench_data import CASES
from .benchmark import run_case
from .checklists import CATEGORIES, base_items
from .diff import diff_briefs
from .extractor import analyze
from .samples import SAMPLES
from .schemas import (AnalyzeRequest, BenchRequest, Brief, MergeRequest, ProjectCreate, ProjectSave, ShareRequest)

STATIC = Path(__file__).resolve().parent.parent / "static"
VERSION = "1.0.0"

app = FastAPI(title="BriefForge", version=VERSION)


# ------------------------------------------------------------------ helpers

def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    return fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "")


def owner_key(x_owner_key: str = Header(default="")) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_-]{16,64}", x_owner_key or ""):
        raise HTTPException(401, "Missing or invalid owner key")
    return x_owner_key


@app.exception_handler(db.NotFound)
async def _nf(_, e):
    return JSONResponse({"detail": str(e)}, status_code=404)


@app.exception_handler(db.LimitReached)
async def _lim(_, e):
    return JSONResponse({"detail": str(e)}, status_code=409)


@app.exception_handler(files.FileError)
async def _fe(_, e):
    return JSONResponse({"detail": str(e)}, status_code=422)


@app.exception_handler(gemini.GeminiError)
async def _ge(_, e):
    return JSONResponse({"detail": str(e)}, status_code=502)


def _ready(brief: Brief) -> dict:
    return rescore(brief).model_dump()


# --------------------------------------------------------------- core API

@app.get("/api/health")
def health():
    try:
        storage = db.backend()
    except Exception as e:  # noqa: BLE001
        storage = f"unavailable ({type(e).__name__})"
    return {"ok": True, "version": VERSION, "gemini_configured": gemini.configured(),
            "gemini_models": gemini.model_chain() if gemini.configured() else [],
            "gemini_last": gemini.STATUS, "storage": storage}


_check_cache: dict = {"at": 0, "value": None}


@app.get("/api/gemini/check")
def gemini_check():
    """Live diagnostic: makes one tiny structured request and reports which model and request format worked."""
    if not gemini.configured():
        return {"configured": False, "ok": False, "error": "GEMINI_API_KEY is not set on the server."}
    if time.time() - _check_cache["at"] < 60 and _check_cache["value"]:
        return _check_cache["value"]
    t0 = time.time()
    try:
        ex, meta = gemini.extract("We need a simple website for our bakery. Budget is 50k.", "Web App", timeout=25)
        value = {"configured": True, "ok": True, **meta, "requirements_found": len(ex.requirements),
                 "ms": int((time.time() - t0) * 1000)}
    except gemini.GeminiError as e:
        value = {"configured": True, "ok": False, "error": str(e), "tried_models": gemini.model_chain(),
                 "ms": int((time.time() - t0) * 1000)}
    _check_cache.update(at=time.time(), value=value)
    return value


@app.get("/api/samples")
def samples():
    return {"samples": SAMPLES, "categories": CATEGORIES}


@app.get("/api/checklist/{ptype}")
def checklist(ptype: str):
    if ptype not in CATEGORIES:
        raise HTTPException(404, "Unknown project type")
    return {"items": [{"id": i.id, "dimension": i.dimension, "label": i.label, "priority": i.priority}
                      for i in base_items(ptype)]}


@app.post("/api/extract")
async def extract_file(file: UploadFile = File(...)):
    data = await file.read(files.MAX_BYTES + 1)
    return files.extract(file.filename or "", data)


@app.post("/api/analyze", response_model=Brief)
def api_analyze(req: AnalyzeRequest, request: Request):
    if req.project_type not in ("auto", *CATEGORIES):
        raise HTTPException(422, f"project_type must be 'auto' or one of {CATEGORIES}")
    return analyze(req.text, req.project_type, engine=req.engine, client_ip=client_ip(request))


@app.post("/api/rescore", response_model=Brief)
def api_rescore(brief: Brief):
    return rescore(brief)


@app.post("/api/merge", response_model=Brief)
def api_merge(req: MergeRequest):
    return merge_reply(req.brief, req.reply_text)


# -------------------------------------------------------------- benchmark

@app.get("/api/benchmark/cases")
def bench_cases():
    return {"cases": [{"index": i, "name": c["name"], "chars": len(c["text"]), "type": c["type"]}
                      for i, c in enumerate(CASES)],
            "gemini_available": gemini.configured()}


@app.post("/api/benchmark/case")
def bench_case(req: BenchRequest):
    if req.index >= len(CASES):
        raise HTTPException(404, "No such case")
    if req.engine == "gemini" and not gemini.configured():
        raise HTTPException(422, "Gemini is not configured on this server.")
    return run_case(req.index, req.engine)


# ------------------------------------------------------ saved projects

@app.post("/api/projects")
def create_project(req: ProjectCreate, owner: str = Depends(owner_key)):
    p = db.create_project(owner, _ready(req.brief), req.title or req.brief.goal[:80])
    p["versions"] = db.list_versions(owner, p["id"])
    return p


@app.get("/api/projects")
def list_projects(owner: str = Depends(owner_key)):
    return {"projects": db.list_projects(owner)}


@app.get("/api/projects/{pid}")
def get_project(pid: str, owner: str = Depends(owner_key)):
    p = db.get_project(owner, pid)
    p["versions"] = db.list_versions(owner, pid)
    return p


@app.put("/api/projects/{pid}")
def save_project(pid: str, req: ProjectSave, owner: str = Depends(owner_key)):
    p = db.save_project(owner, pid, _ready(req.brief), req.title, req.snapshot)
    p["versions"] = db.list_versions(owner, pid)
    return p


@app.delete("/api/projects/{pid}")
def delete_project(pid: str, owner: str = Depends(owner_key)):
    db.delete_project(owner, pid)
    return {"deleted": True}


@app.get("/api/projects/{pid}/versions")
def versions(pid: str, owner: str = Depends(owner_key)):
    return {"versions": db.list_versions(owner, pid)}


@app.get("/api/projects/{pid}/versions/{n}")
def version(pid: str, n: int, owner: str = Depends(owner_key)):
    return db.get_version(owner, pid, n)


@app.post("/api/projects/{pid}/versions/{n}/restore")
def restore(pid: str, n: int, owner: str = Depends(owner_key)):
    p = db.restore_version(owner, pid, n)
    p["versions"] = db.list_versions(owner, pid)
    return p


@app.get("/api/projects/{pid}/diff")
def project_diff(pid: str, frm: int = Query(alias="from"), to: int | None = None, owner: str = Depends(owner_key)):
    old = db.get_version(owner, pid, frm)["brief"]
    new = db.get_version(owner, pid, to)["brief"] if to else db.get_project(owner, pid)["brief"]
    return diff_briefs(old, new)


@app.post("/api/projects/{pid}/share")
def share(pid: str, req: ShareRequest, owner: str = Depends(owner_key)):
    return db.set_share(owner, pid, req.enabled)


# ------------------------------------------------------ read-only sharing

@app.get("/api/share/{token}")
def shared(token: str):
    data = db.get_shared(token)
    data.pop("_pid", None)
    return data


@app.get("/api/share/{token}/diff")
def shared_diff(token: str, frm: int = Query(alias="from"), to: int | None = None):
    old = db.get_shared_version(token, frm)["brief"]
    new = db.get_shared_version(token, to)["brief"] if to else db.get_shared(token)["brief"]
    return diff_briefs(old, new)


# -------------------------------------------------------------- the page

@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/s/{token}")
def share_page(token: str):
    return FileResponse(STATIC / "index.html")
