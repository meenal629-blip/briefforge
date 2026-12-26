import io
import json
import os
import sys
import urllib.error
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from app import db, gemini  # noqa: E402
from app.audit import rescore  # noqa: E402
from app.benchmark import run_all  # noqa: E402
from app.diff import diff_briefs  # noqa: E402
from app.extractor import analyze  # noqa: E402
from app.main import app  # noqa: E402
from app.samples import SAMPLES  # noqa: E402
from app.schemas import CustomItem, LLMExtraction  # noqa: E402

client = TestClient(app)
OWNER = {"X-Owner-Key": "owner-aaaaaaaaaaaaaaaa"}
OTHER = {"X-Owner-Key": "owner-bbbbbbbbbbbbbbbb"}


@pytest.fixture(autouse=True)
def fresh(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "t.db"))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    pg = os.environ.get("TEST_DATABASE_URL")  # optional: run this whole file against a real Postgres
    if pg:
        monkeypatch.setenv("DATABASE_URL", pg)
        db.reset_engine()
        with db.engine().begin() as conn:
            conn.execute(db.versions.delete())
            conn.execute(db.projects.delete())
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    db.reset_engine()
    gemini._hits.clear()
    yield
    db.reset_engine()


def make_pdf(lines, blank=False):
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    if not blank:
        y = 800
        for ln in lines:
            c.drawString(72, y, ln)
            y -= 16
    c.showPage()
    c.save()
    return buf.getvalue()


# ------------------------------------------------------------ E-Commerce

def test_ecommerce_detected_and_checklist_applies():
    b = analyze(SAMPLES[3]["text"], "auto", engine="rules")
    assert b.project_type == "E-Commerce"
    ids = {c.item_id for c in b.clarity.items}
    assert {"catalog", "payments_ec", "shipping", "tax", "returns", "stock", "promos"} <= ids
    covered = {c.item_id for c in b.clarity.items if c.covered}
    assert {"catalog", "payments_ec", "shipping", "tax", "budget", "deadline"} <= covered
    assert "returns" in {m.item_id for m in b.missing}
    assert any(d.text == "Shipping / courier integration" and d.status == "stated" for d in b.deliverables)


def test_vague_budget_is_not_a_budget():
    b = analyze("We want a website for our shop. Budget is tight but quality matters.", "auto", engine="rules")
    assert "budget" in {m.item_id for m in b.missing}
    assert any("budget" in a.term.lower() for a in b.ambiguities)


def test_hedged_statement_is_not_confirmed():
    b = analyze("We want an app for our gym. Maybe we can add payments later.", "auto", engine="rules")
    assert all("payments" not in r.text for r in b.requirements)
    assert any("payments" in a.text for a in b.assumptions)


# ---------------------------------------------------- custom checklist

def test_disable_checklist_item_removes_gap_and_question():
    b = analyze("We need a website for our salon.", "auto", engine="rules")
    assert any(q.item_id == "budget" for q in b.questions)
    score_before = b.clarity.score
    b.disabled_items = ["budget"]
    b = rescore(b)
    assert "budget" not in {m.item_id for m in b.missing}
    assert all(q.item_id != "budget" for q in b.questions)
    assert "Budget" not in {c.dimension for c in b.clarity.items if c.item_id == "budget"}
    assert b.clarity.score >= score_before


def test_custom_checklist_item_flags_then_resolves():
    b = analyze("We need a website for our salon.", "auto", engine="rules")
    b.custom_items = [CustomItem(id="c-acc", dimension="Tech", label="Accessibility (WCAG)", priority="High",
                                 keywords="wcag, accessib, screen reader", question="Must it meet WCAG?")]
    b = rescore(b)
    assert "c-acc" in {m.item_id for m in b.missing}
    q = next(q for q in b.questions if q.item_id == "c-acc")
    assert q.text == "Must it meet WCAG?"
    q.answer = "Yes, WCAG AA"
    b = rescore(b)
    assert "c-acc" not in {m.item_id for m in b.missing}
    assert any("Accessibility" in r.text for r in b.requirements)


# ------------------------------------------------------- Gemini client

def _http_error(code):
    return urllib.error.HTTPError("http://x", code, "err", {}, io.BytesIO(b"{}"))


def _ok_payload(obj):
    return {"candidates": [{"content": {"parts": [{"text": json.dumps(obj)}]}}]}


GOOD = {"goal": "Online bakery orders", "requirements": [
    {"text": "Customers can order cakes online", "quote": "order cakes online", "dimension": "Scope"},
    {"text": "AI cake designer", "quote": "an AI cake designer", "dimension": "Scope"}],
    "assumptions": ["Delivery area is not stated"],
    "ambiguities": [{"quote": "modern", "issue": "Design taste is not specified."}],
    "deliverables": [{"text": "Online ordering", "quote": "order cakes online"}]}
TEXT = "We want a modern website where people can order cakes online. Budget is 50k."


def test_gemini_falls_back_across_request_formats(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    seen = []

    def fake_post(model, body, key, timeout):
        cfg = body["generationConfig"]
        seen.append((model, "new" if "responseFormat" in cfg else "legacy" if "responseSchema" in cfg else "plain"))
        if "responseFormat" in cfg:
            raise _http_error(400)  # server does not know the new format
        return _ok_payload(GOOD)

    monkeypatch.setattr(gemini, "_post", fake_post)
    ex, meta = gemini.extract(TEXT, "Web App")
    assert meta["variant"] == "legacy" and meta["model"] == gemini.DEFAULT_MODELS[0]
    assert seen[0][1] == "new" and seen[1][1] == "legacy"
    assert gemini.STATUS["ok"] is True


def test_retired_model_name_in_settings_is_ignored(monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL", "gemini-2.0-flash")
    assert gemini.model_chain() == gemini.DEFAULT_MODELS
    monkeypatch.setenv("GEMINI_MODEL", "my-custom-model, gemini-3.8-flash")
    assert gemini.model_chain()[0] == "my-custom-model" and gemini.model_chain().count("gemini-3.8-flash") == 1


def test_gemini_skips_models_that_do_not_exist(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-9-imaginary")  # unknown model first in the chain

    def fake_post(model, body, key, timeout):
        if model == "gemini-9-imaginary":
            raise _http_error(404)
        return _ok_payload(GOOD)

    monkeypatch.setattr(gemini, "_post", fake_post)
    _, meta = gemini.extract(TEXT, "Web App")
    assert meta["model"] == gemini.DEFAULT_MODELS[0]


def test_gemini_bad_key_stops_immediately(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "bad")
    calls = []

    def fake_post(model, body, key, timeout):
        calls.append(model)
        raise _http_error(403)

    monkeypatch.setattr(gemini, "_post", fake_post)
    with pytest.raises(gemini.GeminiError, match="rejected"):
        gemini.extract(TEXT, "Web App")
    assert len(calls) == 1


def test_gemini_markdown_fenced_json_is_accepted(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    fenced = {"candidates": [{"content": {"parts": [{"text": "```json\n" + json.dumps(GOOD) + "\n```"}]}}]}
    monkeypatch.setattr(gemini, "_post", lambda *a, **k: fenced)
    ex, _ = gemini.extract(TEXT, "Web App")
    assert isinstance(ex, LLMExtraction) and len(ex.requirements) == 2


def test_analyze_with_ai_downgrades_ungrounded_claims(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setattr(gemini, "_post", lambda *a, **k: _ok_payload(GOOD))
    b = analyze(TEXT, "auto")
    assert b.engine.startswith("gemini")
    assert b.stats["ai_ungrounded_dropped"] == 1
    assert all("cake designer" not in r.text.lower() for r in b.requirements)
    assert any("cake designer" in a.text.lower() for a in b.assumptions)
    assert any("order cakes online" in r.quote for r in b.requirements)
    assert any(r.text == "Budget is 50k." for r in b.requirements)  # rule finding the AI missed is kept


def test_analyze_falls_back_to_rules_when_ai_fails(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")

    def boom(*a, **k):
        raise _http_error(500)

    monkeypatch.setattr(gemini, "_post", boom)
    monkeypatch.setattr(gemini.time, "sleep", lambda s: None)
    b = analyze(TEXT, "auto")
    assert b.engine == "rules (fallback)" and b.requirements
    assert any("rule engine" in n for n in b.notes)
    with pytest.raises(gemini.GeminiError):
        analyze(TEXT, "auto", engine="gemini")


def test_engine_gemini_requires_key():
    with pytest.raises(gemini.GeminiError):
        analyze(TEXT, "auto", engine="gemini")


def test_ai_rate_limit_uses_rules(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setenv("GEMINI_HOURLY_LIMIT", "1")
    monkeypatch.setattr(gemini, "_post", lambda *a, **k: _ok_payload(GOOD))
    assert analyze(TEXT, "auto", client_ip="1.2.3.4").engine.startswith("gemini")
    second = analyze(TEXT, "auto", client_ip="1.2.3.4")
    assert second.engine == "rules (AI limit)"
    assert analyze(TEXT, "auto", client_ip="5.6.7.8").engine.startswith("gemini")


# -------------------------------------------------------------- storage

def new_project(headers=OWNER, text=None):
    brief = client.post("/api/analyze", json={"text": text or SAMPLES[1]["text"], "engine": "rules"}).json()
    r = client.post("/api/projects", json={"brief": brief, "title": "Cloud kitchen"}, headers=headers)
    assert r.status_code == 200, r.text
    assert [v["n"] for v in r.json()["versions"]] == [1]  # the page draws history straight from this response
    return r.json()


def test_owner_key_required():
    assert client.get("/api/projects").status_code == 401
    assert client.get("/api/projects", headers={"X-Owner-Key": "short"}).status_code == 401


def test_project_lifecycle_versions_and_restore():
    p = new_project()
    pid = p["id"]
    assert p["title"] == "Cloud kitchen"
    assert [v["label"] for v in client.get(f"/api/projects/{pid}", headers=OWNER).json()["versions"]] == ["Initial analysis"]

    merged = client.post("/api/merge", json={"brief": p["brief"],
                         "reply_text": "We need it live by 15 January. iPhone and Android both."}).json()
    r = client.put(f"/api/projects/{pid}", json={"brief": merged, "snapshot": "Client reply 1"}, headers=OWNER)
    assert r.status_code == 200
    vs = r.json()["versions"]
    assert [v["n"] for v in vs] == [1, 2] and vs[1]["score"] > vs[0]["score"]

    # saving the same content again as a version is a no-op
    again = client.put(f"/api/projects/{pid}", json={"brief": merged, "snapshot": "dup"}, headers=OWNER).json()
    assert len(again["versions"]) == 2
    # autosave without snapshot does not add versions
    client.put(f"/api/projects/{pid}", json={"brief": merged, "title": "Renamed"}, headers=OWNER)
    assert client.get(f"/api/projects/{pid}", headers=OWNER).json()["title"] == "Renamed"

    d = client.get(f"/api/projects/{pid}/diff", params={"from": 1, "to": 2}, headers=OWNER).json()
    assert d["score"]["delta"] > 0 and d["questions"]["answered"] and d["missing"]["closed"]

    restored = client.post(f"/api/projects/{pid}/versions/1/restore", headers=OWNER).json()
    assert restored["brief"]["clarity"]["score"] == vs[0]["score"]
    assert restored["versions"][-1]["label"] == "Restored from v1" and len(restored["versions"]) == 3
    assert client.get(f"/api/projects/{pid}/versions/9", headers=OWNER).status_code == 404

    assert len(client.get("/api/projects", headers=OWNER).json()["projects"]) == 1
    assert client.delete(f"/api/projects/{pid}", headers=OWNER).status_code == 200
    assert client.get(f"/api/projects/{pid}", headers=OWNER).status_code == 404


def test_other_owner_cannot_see_or_change_project():
    pid = new_project()["id"]
    assert client.get(f"/api/projects/{pid}", headers=OTHER).status_code == 404
    assert client.delete(f"/api/projects/{pid}", headers=OTHER).status_code == 404
    assert client.post(f"/api/projects/{pid}/share", json={"enabled": True}, headers=OTHER).status_code == 404
    assert client.get("/api/projects", headers=OTHER).json()["projects"] == []


def test_share_link_is_read_only_and_revocable():
    p = new_project()
    pid = p["id"]
    tok = client.post(f"/api/projects/{pid}/share", json={"enabled": True}, headers=OWNER).json()["share_token"]
    assert tok and len(tok) >= 12
    assert client.post(f"/api/projects/{pid}/share", json={"enabled": True}, headers=OWNER).json()["share_token"] == tok
    s = client.get(f"/api/share/{tok}")  # no owner key needed
    assert s.status_code == 200
    body = s.json()
    assert body["title"] == "Cloud kitchen" and body["versions"] and "owner" not in json.dumps(body)
    assert client.get(f"/api/share/{tok}/diff", params={"from": 1}).status_code == 200
    assert client.put(f"/api/share/{tok}", json={}).status_code in (404, 405)  # no write route
    assert client.get(f"/s/{tok}").status_code == 200  # page route
    client.post(f"/api/projects/{pid}/share", json={"enabled": False}, headers=OWNER)
    assert client.get(f"/api/share/{tok}").status_code == 404
    assert client.get("/api/share/not-a-token").status_code == 404


def test_project_limit_per_owner(monkeypatch):
    monkeypatch.setattr(db, "MAX_PROJECTS_PER_OWNER", 2)
    new_project()
    new_project()
    brief = client.post("/api/analyze", json={"text": SAMPLES[0]["text"], "engine": "rules"}).json()
    r = client.post("/api/projects", json={"brief": brief}, headers=OWNER)
    assert r.status_code == 409 and "up to 2" in r.json()["detail"]


def test_data_survives_engine_restart(tmp_path):
    pid = new_project()["id"]
    db.reset_engine()  # simulates a process restart pointing at the same file
    assert client.get(f"/api/projects/{pid}", headers=OWNER).status_code == 200


def test_diff_between_two_briefs():
    a = analyze("We want a website for our salon.", "auto", engine="rules").model_dump()
    b_obj = analyze("We want a website for our salon. Budget is 40k.", "auto", engine="rules")
    d = diff_briefs(a, b_obj.model_dump())
    assert d["score"]["delta"] > 0 and "Budget is 40k." in d["requirements"]["added"]
    assert "Budget range" in d["missing"]["closed"]


# ------------------------------------------------------------ file upload

def test_pdf_upload_extracts_clean_text():
    pdf = make_pdf(["Request for a customer portal", "We want a website where students can book classes and",
                    "pay online.", "- Admin can upload material", "Budget is 50k."])
    r = client.post("/api/extract", files={"file": ("brief.pdf", pdf, "application/pdf")})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["pages"] == 1 and "students can book classes and pay online." in j["text"]
    assert "Request for a customer portal\nWe want" in j["text"]  # a heading is not glued to the next sentence
    assert "\n- Admin can upload material" in j["text"]
    b = client.post("/api/analyze", json={"text": j["text"], "engine": "rules"}).json()
    assert any("book classes" in r["text"] for r in b["requirements"])


def test_scanned_or_broken_pdf_gives_clear_errors():
    r = client.post("/api/extract", files={"file": ("scan.pdf", make_pdf([], blank=True), "application/pdf")})
    assert r.status_code == 422 and "scanned" in r.json()["detail"]
    r = client.post("/api/extract", files={"file": ("bad.pdf", b"%PDF-1.4 not really", "application/pdf")})
    assert r.status_code == 422 and "PDF" in r.json()["detail"]


def test_text_upload_and_rejections():
    r = client.post("/api/extract", files={"file": ("n.md", "# Notes\nWe need an app.".encode(), "text/markdown")})
    assert r.status_code == 200 and "We need an app." in r.json()["text"]
    assert client.post("/api/extract", files={"file": ("x.exe", b"MZ", "application/octet-stream")}).status_code == 422
    assert client.post("/api/extract", files={"file": ("e.txt", b"   ", "text/plain")}).status_code == 422


# -------------------------------------------------- benchmark + health

def test_benchmark_rules_regression_floor():
    rep = run_all("rules")
    s = rep["summary"]
    assert s["cases_failed"] == 0 and s["cases_ok"] == 16
    assert s["grounded_rate"] == 1.0  # every confirmed requirement quotes the source
    assert s["capture_recall"] >= 0.9 and s["gap_accuracy"] >= 0.9 and s["vague_recall"] >= 0.85


def test_benchmark_api():
    cases = client.get("/api/benchmark/cases").json()
    assert len(cases["cases"]) == 16 and cases["gemini_available"] is False
    r = client.post("/api/benchmark/case", json={"engine": "rules", "index": 5}).json()
    assert r["metrics"]["capture_recall"] == 1.0
    assert client.post("/api/benchmark/case", json={"engine": "gemini", "index": 0}).status_code == 422
    assert client.post("/api/benchmark/case", json={"engine": "rules", "index": 99}).status_code == 404


def test_health_and_gemini_check_without_key():
    h = client.get("/api/health").json()
    assert h["ok"] and h["gemini_configured"] is False and h["storage"] in ("sqlite", "postgres")
    c = client.get("/api/gemini/check").json()
    assert c["configured"] is False and c["ok"] is False


def test_gemini_check_with_simulated_api(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setattr(gemini, "_post", lambda *a, **k: _ok_payload(GOOD))
    from app import main
    main._check_cache.update(at=0, value=None)
    c = client.get("/api/gemini/check").json()
    assert c["ok"] and c["model"] == gemini.DEFAULT_MODELS[0]


def test_one_answer_does_not_tick_off_unrelated_checklist_items():
    b = analyze("We want a website for our salon.", "auto", engine="rules")
    before = {m.item_id for m in b.missing}
    q = next(q for q in b.questions if q.item_id == "goal")
    q.answer, q.answer_source = "OTP", "Your note"
    b = rescore(b)
    after = {m.item_id for m in b.missing}
    # "OTP" really does answer the login question, but must not also cover goal-label look-alikes
    assert before - after <= {"goal", "auth"}
    assert {"features", "platform_web", "integrations", "budget", "deadline"} <= after
    b.questions[[q.item_id for q in b.questions].index("budget")].answer = "Around 2 lakh"
    b = rescore(b)
    assert "budget" not in {m.item_id for m in b.missing} and "deadline" in {m.item_id for m in b.missing}
