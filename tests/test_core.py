import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.pop("GEMINI_API_KEY", None)

from fastapi.testclient import TestClient  # noqa: E402

from app.audit import merge_reply, rescore  # noqa: E402
from app.extractor import _from_gemini, analyze  # noqa: E402
from app.main import app  # noqa: E402
from app.samples import SAMPLES  # noqa: E402
from app.schemas import LLMExtraction, LLMRequirement  # noqa: E402
from app.text import quote_exists  # noqa: E402

client = TestClient(app)


def test_every_confirmed_requirement_quote_exists_in_source():
    for s in SAMPLES:
        b = analyze(s["text"], "auto")
        assert b.requirements
        for r in b.requirements:
            assert quote_exists(r.quote, b.original_request), r.quote


def test_vague_wording_is_flagged_not_confirmed():
    b = analyze("We want a modern, simple website for our shop. Make it fast.", "auto")
    terms = {a.term.lower() for a in b.ambiguities}
    assert {"modern", "simple", "fast"} <= terms
    assert all("modern" not in r.text.lower() or "website" in r.text.lower() for r in b.requirements)


def test_gaps_and_questions_and_score():
    b = analyze("I need a website where customers can order food online.", "auto")
    ids = {m.item_id for m in b.missing}
    assert {"budget", "deadline"} <= ids
    assert any(q.item_id == "budget" and q.status == "open" for q in b.questions)
    assert 0 <= b.clarity.score < 60


def test_hallucinated_quote_is_downgraded():
    text = "We need a booking website for our salon."
    ex = LLMExtraction(goal="x", requirements=[
        LLMRequirement(text="Booking website", quote="booking website for our salon", dimension="Scope"),
        LLMRequirement(text="Mobile app with AI stylist", quote="an AI stylist app", dimension="Scope")])
    from app.extractor import rules_extract
    parts, notes, stats = _from_gemini(text, ex, rules_extract(text, "Web App"))
    assert stats["ai_ungrounded_dropped"] == 1
    assert [r.text for r in parts["requirements"]] == ["Booking website"]
    assert any("AI stylist" in a.text for a in parts["assumptions"])
    assert notes


def test_reply_merger_resolves_questions_and_raises_score():
    b = analyze(SAMPLES[1]["text"], "auto")
    assert any(q.item_id == "deadline" and q.status == "open" for q in b.questions)
    before = b.clarity.score
    b = merge_reply(b, "We need it live by 15 January. iPhone and Android both. Customers log in with phone OTP.")
    assert b.clarity.score > before
    by = {q.item_id: q for q in b.questions}
    assert by["deadline"].status == "answered"
    assert by["platform_mobile"].status == "answered"
    assert by["auth"].status == "answered"
    assert any(r.source == "Client reply 1" for r in b.requirements)
    assert b.log


def test_manual_answer_and_rescore():
    b = analyze("We need an app for our gym members.", "auto")
    q = next(q for q in b.questions if q.item_id == "budget")
    q.answer = "Around 2 lakh"
    q.answer_source = "Your note"
    b = rescore(b)
    assert next(q for q in b.questions if q.item_id == "budget").status == "answered"
    assert "budget" not in {m.item_id for m in b.missing}


def test_api_flow():
    r = client.post("/api/analyze", json={"text": SAMPLES[1]["text"], "project_type": "auto"})
    assert r.status_code == 200
    brief = r.json()
    r2 = client.post("/api/merge", json={"brief": brief, "reply_text": "iPhone and Android both. Launch in 6 weeks."})
    assert r2.status_code == 200
    assert r2.json()["clarity"]["score"] >= brief["clarity"]["score"]
    r3 = client.post("/api/rescore", json=r2.json())
    assert r3.status_code == 200
    assert client.get("/api/health").json()["ok"] is True
    assert client.post("/api/analyze", json={"text": "short"}).status_code == 422
