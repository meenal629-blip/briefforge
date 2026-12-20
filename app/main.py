import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from .audit import merge_reply, rescore
from .checklists import CATEGORIES
from .extractor import analyze
from .samples import SAMPLES
from .schemas import AnalyzeRequest, Brief, MergeRequest

STATIC = Path(__file__).resolve().parent.parent / "static"

app = FastAPI(title="BriefForge", version="0.2.0")


@app.get("/api/health")
def health():
    return {"ok": True, "gemini_configured": bool(os.environ.get("GEMINI_API_KEY", "").strip())}


@app.get("/api/samples")
def samples():
    return {"samples": SAMPLES, "categories": CATEGORIES}


@app.post("/api/analyze", response_model=Brief)
def api_analyze(req: AnalyzeRequest):
    if req.project_type not in ("auto", *CATEGORIES):
        raise HTTPException(422, f"project_type must be 'auto' or one of {CATEGORIES}")
    return analyze(req.text, req.project_type)


@app.post("/api/rescore", response_model=Brief)
def api_rescore(brief: Brief):
    return rescore(brief)


@app.post("/api/merge", response_model=Brief)
def api_merge(req: MergeRequest):
    return merge_reply(req.brief, req.reply_text)


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")
