"""Stage 2: extraction. Rule-based extractor (always available) + Gemini structured output with
quote verification. Every confirmed requirement must be grounded in a verbatim quote."""
import json
import os
import re
import urllib.error
import urllib.request

from pydantic import ValidationError

from .audit import rescore
from .checklists import detect_type, items_for
from .schemas import (Ambiguity, Assumption, Brief, Deliverable, LLMExtraction, Requirement)
from .text import locate, quote_exists, sentences, uid

REQ_CUE = re.compile(
    r"\b(need|needs|want|wants|should|must|would like|looking for|require[sd]?|have to|has to|will|can|"
    r"to be able|build|create|make|develop|design|add|include|allow|let|support|ability to|feature|"
    r"we are|we're|i am|i'm)\b", re.I)
REQ_QUESTION_OK = re.compile(r"^(can|could|would) you\b", re.I)

VAGUE = [
    (r"\b(etc\.?|and so on|and more|and stuff|and things)\b", "Open-ended list. Which items are actually included?"),
    (r"\b(simple|easy|basic|minimal)\b", "'Simple' is subjective. Which features can be left out?"),
    (r"\b(modern|clean|beautiful|nice|attractive|professional|premium|sleek|cool|stylish|good[- ]looking)\b",
     "Design taste is not specified. Can the client share example sites or apps they like?"),
    (r"\b(fast|quick|snappy|instant)\b(?! (launch|delivery))", "No measurable speed or performance target."),
    (r"\b(like (uber|amazon|airbnb|instagram|netflix|swiggy|zomato|olx|udemy|facebook|whatsapp)|similar to|something like|just like|"
     r"same as)\b", "Reference product named. Which specific parts should be copied?"),
    (r"\b(asap|urgent(ly)?|soon|as soon as possible|right away|quickly)\b", "No actual date given for 'soon'."),
    (r"\b(cheap(er)?|affordable|low[- ]cost|reasonable|not too expensive|low budget|tight budget|budget (is )?tight)\b",
     "Cost expectation is not a number."),
    (r"\b(scalable|seamless|user[- ]friendly|intuitive|powerful|advanced|robust|smart|AI[- ]powered|"
     r"best[- ]in[- ]class|world[- ]class)\b", "Buzzword without a measurable meaning. What does it need to do?"),
    (r"\b(maybe|perhaps|not sure|might|possibly|if possible|probably|i think|we'll see|tbd|not decided|somehow)\b",
     "Client is undecided on this point."),
]
TENSION = [
    (r"\b(cheap(er)?|affordable|low[- ]cost|low budget|tight budget|budget (is )?tight|not too expensive)\b",
     r"\b(premium|enterprise|million users|large[- ]scale|many features|everything|full[- ]featured)\b",
     "Possible conflict: low cost expectation vs. premium / large-scale expectations."),
    (r"\b(asap|urgent(ly)?|within (a|1|one|two|2) (week|weeks))\b",
     r"\b(everything|many features|full[- ]featured|complete platform|e-?commerce|marketplace)\b",
     "Possible conflict: very tight timeline vs. broad scope."),
]

DELIVERABLE_RULES = [
    (r"\b(login|sign ?up|sign ?in|register|otp|authentication)\b", "User sign-up and login"),
    (r"\b(payments?|pay online|razorpay|stripe|paypal|upi|checkout)\b", "Online payment integration"),
    (r"\b(admin|administrator)\b", "Admin panel"),
    (r"\b(dashboard|reports?|analytics)\b", "Dashboard / reports"),
    (r"\b(notifications?|reminders?|alerts?|push)\b", "Notifications"),
    (r"\b(search|filter)\b", "Search and filtering"),
    (r"\b(chat|messag(e|ing))\b", "Chat / messaging"),
    (r"\b(book(ing)?|appointments?|schedul\w+|reservations?)\b", "Booking / scheduling flow"),
    (r"\b(cart|catalog|products?|orders?)\b", "Product catalogue and orders"),
    (r"\b(android|ios|iphone)\b", "Mobile app build(s) for the stated platform(s)"),
    (r"\b(website|landing page|web ?app|portal)\b", "Responsive web pages"),
    (r"\b(excel|csv|spreadsheets?|import|export)\b", "Data import / export"),
    (r"\b(invoices?|billing)\b", "Invoicing / billing"),
    (r"\b(upload|documents?|files?)\b", "File upload / document handling"),
]
STANDARD_DELIVERABLES = {
    "Web App": ["Domain and hosting setup", "Basic admin/user guide"],
    "Mobile App": ["App store listing and submission", "Basic admin/user guide"],
    "Internal Tool": ["User training / handover session", "Data migration from current files"],
}
ALWAYS = ["Working version deployed at a public URL", "Source code handed over to the client",
          "Testing and one bug-fix round before handover"]


def is_requirement(s: dict) -> bool:
    t = s["text"]
    if t.endswith("?") and not REQ_QUESTION_OK.match(t):
        return False
    return bool(s["bullet"] or REQ_CUE.search(t))


def detect_ambiguities(text: str, line: int | None, source: str = "Original request") -> list[Ambiguity]:
    out, seen = [], set()
    for pat, issue in VAGUE:
        m = re.search(pat, text, re.I)
        if m and issue not in seen:
            seen.add(issue)
            out.append(Ambiguity(id=uid("a"), quote=text, term=m.group(0), issue=issue, line=line, source=source))
    return out


def _dimension(text: str, project_type: str) -> str:
    items = items_for(project_type)
    for dim in ("Budget", "Timeline", "Users", "Tech"):
        for it in items:
            if it.dimension == dim and it.matches(text):
                return dim
    return "Scope"


def _concrete(text: str, project_type: str) -> bool:
    skip = {"goal", "out_of_scope", "design", "milestones", "feedback", "support", "volume"}
    return any(it.matches(text) for it in items_for(project_type) if it.id not in skip)


def _deliverables(sents: list[dict], project_type: str) -> list[Deliverable]:
    out, seen = [], set()
    for pat, label in DELIVERABLE_RULES:
        for s in sents:
            if re.search(pat, s["text"], re.I) and label not in seen:
                seen.add(label)
                out.append(Deliverable(id=uid("d"), text=label, status="stated", quote=s["text"], checked=True))
                break
    for label in STANDARD_DELIVERABLES.get(project_type, []) + ALWAYS:
        out.append(Deliverable(id=uid("d"), text=label, status="suggested", checked=False))
    return out


def rules_extract(text: str, project_type: str) -> dict:
    sents = sentences(text)
    reqs, ambs, assumptions = [], [], []
    for s in sents:
        amb = detect_ambiguities(s["text"], s["line"])
        ambs += amb
        if not is_requirement(s) and _dimension(s["text"], project_type) not in ("Budget", "Timeline"):
            continue  # short budget / deadline statements are hard constraints worth confirming
        if amb and not _concrete(s["text"], project_type):
            continue  # purely vague wording: flag it, don't confirm it
        reqs.append(Requirement(id=uid("r"), text=s["text"], quote=s["text"], dimension=_dimension(s["text"], project_type),
                                line=s["line"]))
    for pat_a, pat_b, issue in TENSION:
        if re.search(pat_a, text, re.I) and re.search(pat_b, text, re.I):
            ambs.append(Ambiguity(id=uid("a"), quote="", term="", issue=issue))
    goal_item = items_for(project_type)[0]
    goal = next((s["text"] for s in sents if goal_item.matches(s["text"]) and is_requirement(s)), "")
    if not goal:
        goal = reqs[0].text if reqs else (sents[0]["text"] if sents else "")
    return {"goal": goal, "requirements": reqs, "ambiguities": ambs, "assumptions": assumptions,
            "deliverables": _deliverables(sents, project_type)}


# ---------------------------------------------------------------- Gemini ----

GEMINI_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "goal": {"type": "STRING"},
        "requirements": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
            "text": {"type": "STRING"}, "quote": {"type": "STRING"},
            "dimension": {"type": "STRING", "enum": ["Scope", "Users", "Tech", "Timeline", "Budget"]}},
            "required": ["text", "quote", "dimension"]}},
        "assumptions": {"type": "ARRAY", "items": {"type": "STRING"}},
        "ambiguities": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
            "quote": {"type": "STRING"}, "issue": {"type": "STRING"}}, "required": ["quote", "issue"]}},
        "deliverables": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
            "text": {"type": "STRING"}, "quote": {"type": "STRING"}}, "required": ["text", "quote"]}},
    },
    "required": ["goal", "requirements", "assumptions", "ambiguities", "deliverables"],
}

PROMPT = """You are a requirements analyst. Read the client's raw request below and extract structured facts.
STRICT RULES:
- Only list a requirement if the client actually stated it. Each requirement MUST include `quote`: an exact,
  character-for-character copy of a span (max 200 chars) from the request. Never paraphrase inside `quote`.
- Do NOT invent features, numbers, dates, budgets or platforms. If it is not in the text, leave it out.
- `ambiguities`: vague or subjective wording the client used (quote it exactly) and why it is unclear.
- `assumptions`: things a developer might silently assume but the client did NOT say.
- `deliverables`: concrete things the client expects to receive, each with an exact quote.
- `goal`: one sentence describing the business goal, using the client's own meaning.
Project category: {ptype}.

CLIENT REQUEST:
\"\"\"
{text}
\"\"\"
"""


def gemini_extract(text: str, project_type: str) -> LLMExtraction:
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        raise RuntimeError("GEMINI_API_KEY is not set")
    model = os.environ.get("GEMINI_MODEL", "gemini-2.0-flash")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = {
        "contents": [{"parts": [{"text": PROMPT.format(ptype=project_type, text=text)}]}],
        "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json",
                             "responseSchema": GEMINI_SCHEMA},
    }
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "x-goog-api-key": key})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Gemini HTTP {e.code}") from e
    raw = data["candidates"][0]["content"]["parts"][0]["text"]
    try:
        return LLMExtraction.model_validate(json.loads(raw))
    except (ValidationError, json.JSONDecodeError) as e:
        raise RuntimeError("Gemini returned invalid structure") from e


def _from_gemini(text: str, ex: LLMExtraction, base: dict) -> tuple[dict, list[str]]:
    notes, reqs, assumptions, deliverables = [], [], [], []
    dropped = 0
    for r in ex.requirements:
        if quote_exists(r.quote, text):
            reqs.append(Requirement(id=uid("r"), text=r.text, quote=r.quote, dimension=r.dimension,
                                    line=locate(r.quote, text)))
        else:
            dropped += 1
            assumptions.append(Assumption(id=uid("s"), text=r.text,
                                          reason="The AI proposed this, but no matching quote exists in the request."))
    for a in ex.assumptions:
        assumptions.append(Assumption(id=uid("s"), text=a, reason="Not stated by the client; confirm before building."))
    ambs = list(base["ambiguities"])
    seen = {a.quote for a in ambs}
    for a in ex.ambiguities:
        if quote_exists(a.quote, text) and a.quote not in seen and not any(a.quote in q for q in seen if q):
            ambs.append(Ambiguity(id=uid("a"), quote=a.quote, term=a.quote if len(a.quote) < 60 else "",
                                  issue=a.issue, line=locate(a.quote, text)))
    for d in ex.deliverables:
        if quote_exists(d.quote, text):
            deliverables.append(Deliverable(id=uid("d"), text=d.text, status="stated", quote=d.quote, checked=True))
    stated = {d.text.lower() for d in deliverables}
    deliverables += [d for d in base["deliverables"] if d.status == "suggested"
                     or d.text.lower() not in stated and not any(d.text.lower()[:10] in s for s in stated)]
    if dropped:
        notes.append(f"{dropped} AI-proposed requirement(s) had no matching quote and were downgraded to assumptions.")
    out = {"goal": ex.goal or base["goal"], "requirements": reqs or base["requirements"],
           "ambiguities": ambs, "assumptions": assumptions, "deliverables": deliverables}
    return out, notes


def analyze(text: str, project_type: str = "auto") -> Brief:
    text = text.replace("\r\n", "\n").strip()
    detected = detect_type(text)
    ptype = detected if project_type in ("auto", "", None) else project_type
    base = rules_extract(text, ptype)
    parts, notes, engine = base, [], "rules"
    if os.environ.get("GEMINI_API_KEY", "").strip():
        try:
            ex = gemini_extract(text, ptype)
            parts, notes = _from_gemini(text, ex, base)
            engine = "gemini + quote verification"
        except Exception as e:  # never break the demo: fall back to the deterministic engine
            notes.append(f"Gemini unavailable ({e}); used the built-in rule engine instead.")
            engine = "rules (fallback)"
    brief = Brief(project_type=ptype, detected_type=detected, goal=parts["goal"], original_request=text,
                  requirements=parts["requirements"], assumptions=parts["assumptions"],
                  ambiguities=parts["ambiguities"], deliverables=parts["deliverables"], engine=engine, notes=notes)
    brief = rescore(brief)
    brief.log.append(f"Analysed request: {len(brief.requirements)} confirmed requirement(s), "
                     f"{len(brief.ambiguities)} unclear item(s), {len(brief.missing)} missing decision(s). "
                     f"Clarity {brief.clarity.score}%.")
    return brief
