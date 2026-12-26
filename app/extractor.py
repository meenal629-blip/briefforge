"""Stage 2: extraction. Rule-based extractor (always available) + Gemini structured output with
quote verification. Every confirmed requirement must be grounded in a verbatim quote."""
import re

from . import gemini
from .audit import rescore
from .checklists import detect_type, items_for
from .schemas import (Ambiguity, Assumption, Brief, Deliverable, LLMExtraction, Requirement)
from .text import locate, norm, quote_exists, sentences, uid

REQ_CUE = re.compile(
    r"\b(need|needs|want|wants|should|must|would like|looking for|require[sd]?|have to|has to|will|can|"
    r"to be able|build|create|make|develop|design|add|include|allow|let|support|ability to|feature|"
    r"we are|we're|i am|i'm|mandatory|compulsory|essential|necessary|needed|required|expected|expect)\b", re.I)
REQ_QUESTION_OK = re.compile(r"^(can|could|would) you\b", re.I)

VAGUE = [
    (r"\b(etc\.?|and so on|and more|and stuff|and things)\b", "Open-ended list. Which items are actually included?"),
    (r"\b(simple|easy|basic|minimal)\b", "'Simple' is subjective. Which features can be left out?"),
    (r"\b(modern|clean|beautiful|nice|attractive|professional|premium|sleek|cool|stylish|good[- ]looking|elegant|"
     r"minimal(ist)?|luxur(y|ious)|classy|trendy|catchy|eye[- ]catching|aesthetic)\b",
     "Design taste is not specified. Can the client share example sites or apps they like?"),
    (r"\b(fast|quick|snappy|instant)\b(?! (launch|delivery))", "No measurable speed or performance target."),
    (r"\b(like (uber|amazon|airbnb|instagram|netflix|swiggy|zomato|olx|udemy|facebook|whatsapp)|similar to|something like|just like|"
     r"same as)\b", "Reference product named. Which specific parts should be copied?"),
    (r"\b(?:like|similar to|just like|same as|something like)\s+(?-i:[A-Z]\w*(?:\.\w+)*)",
     "Reference product named. Which specific parts should be copied?"),
    (r"\b(asap|urgent(ly)?|soon|as soon as possible|right away|quickly)\b", "No actual date given for 'soon'."),
    (r"\b(cheap(er)?|affordable|low[- ]cost|reasonable|not too expensive|low budget|tight budget|budget (is )?tight)\b",
     "Cost expectation is not a number."),
    (r"\bbudget\b[^.!?\n]{0,20}\b(tight|low|limited|small|not (very |that |too )?(high|big|much)|flexible)\b",
     "Cost expectation is not a number."),
    (r"\b(don'?t have|do not have|not much|limited|tight)\s+(much\s+)?(money|funds)\b",
     "Cost expectation is not a number."),
    (r"\b(scalable|seamless|user[- ]friendly|intuitive|powerful|advanced|robust|smart|AI[- ]powered|"
     r"best[- ]in[- ]class|world[- ]class)\b", "Buzzword without a measurable meaning. What does it need to do?"),
    (r"\b(maybe|perhaps|not sure|might|possibly|if possible|probably|i think|we'll see|tbd|not decided|somehow|no idea|haven'?t (decided|thought)|yet to (decide|finali[sz]e)|"
     r"open to suggestions|you (tell|suggest) me|up to you)\b",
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
    (r"\b(shipping|courier|delhivery|shiprocket|bluedart|dtdc)\b", "Shipping / courier integration"),
    (r"\b(gst|tax invoices?)\b", "GST invoice generation"),
    (r"\b(coupons?|discount codes?|promo ?codes?)\b", "Coupons and discounts"),
]
STANDARD_DELIVERABLES = {
    "Web App": ["Domain and hosting setup", "Basic admin/user guide"],
    "Mobile App": ["App store listing and submission", "Basic admin/user guide"],
    "Internal Tool": ["User training / handover session", "Data migration from current files"],
    "E-Commerce": ["Payment gateway setup and test transactions", "Product upload (CSV or admin screens)",
                   "Order, invoice and refund flow tested end to end"],
}
ALWAYS = ["Working version deployed at a public URL", "Source code handed over to the client",
          "Testing and one bug-fix round before handover"]


HEDGE_START = re.compile(r"^(maybe|perhaps|possibly|probably|not sure|i think|we might|might be)\b", re.I)


_NOT_SUBSTANTIVE = {"goal", "out_of_scope", "design", "milestones", "feedback", "support"}


def _substantive(text: str, project_type: str) -> bool:
    """The sentence mentions something a checklist cares about (users, payments, hosting, deadline...)."""
    return any(it.matches(text) for it in items_for(project_type) if it.id not in _NOT_SUBSTANTIVE)


def is_requirement(s: dict, project_type: str | None = None) -> bool:
    t = s["text"]
    if t.endswith("?") and not REQ_QUESTION_OK.match(t):
        return False
    if s["bullet"] or REQ_CUE.search(t):
        return True
    return bool(project_type) and _substantive(t, project_type)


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
        if is_requirement(s, project_type) and HEDGE_START.match(s["text"]):
            assumptions.append(Assumption(id=uid("s"), text=s["text"],
                                          reason="The client sounded unsure here, so it is not confirmed. Ask before building."))
            continue
        if not is_requirement(s, project_type) and _dimension(s["text"], project_type) not in ("Budget", "Timeline"):
            continue  # short budget / deadline statements are hard constraints worth confirming
        names_reference = any(a.issue.startswith("Reference product") for a in amb)
        if amb and not _concrete(s["text"], project_type) and not names_reference:
            continue  # purely vague wording: flag it, don't confirm it
        reqs.append(Requirement(id=uid("r"), text=s["text"], quote=s["text"], dimension=_dimension(s["text"], project_type),
                                line=s["line"]))
    for pat_a, pat_b, issue in TENSION:
        if re.search(pat_a, text, re.I) and re.search(pat_b, text, re.I):
            ambs.append(Ambiguity(id=uid("a"), quote="", term="", issue=issue))
    goal_item = items_for(project_type)[0]
    goal = next((s["text"] for s in sents if goal_item.matches(s["text"]) and is_requirement(s, project_type)), "")
    if not goal:
        goal = reqs[0].text if reqs else (sents[0]["text"] if sents else "")
    return {"goal": goal, "requirements": reqs, "ambiguities": ambs, "assumptions": assumptions,
            "deliverables": _deliverables(sents, project_type)}


# ------------------------------------------------------- AI result merging ----

def _tokens(s: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", norm(s)))


def _overlaps(a: str, b: str, ratio: float = 0.6) -> bool:
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return False
    return len(ta & tb) / min(len(ta), len(tb)) >= ratio


def _from_gemini(text: str, ex: LLMExtraction, base: dict) -> tuple[dict, list[str], dict[str, int]]:
    """Keep only AI claims whose quote really exists in the source; add rule findings the AI missed."""
    notes: list[str] = []
    reqs: list[Requirement] = []
    assumptions: list[Assumption] = list(base["assumptions"])
    dropped = 0
    for r in ex.requirements:
        if quote_exists(r.quote, text):
            reqs.append(Requirement(id=uid("r"), text=r.text, quote=r.quote, dimension=r.dimension,
                                    line=locate(r.quote, text)))
        else:
            dropped += 1
            assumptions.append(Assumption(id=uid("s"), text=r.text,
                                          reason="The AI proposed this, but no matching quote exists in the request."))
    ai_quotes = [r.quote for r in reqs]
    added = 0
    for r in base["requirements"]:
        if not any(_overlaps(r.quote, q) for q in ai_quotes):
            reqs.append(r)
            added += 1
    for a in ex.assumptions:
        if not any(_overlaps(a, x.text) for x in assumptions):
            assumptions.append(Assumption(id=uid("s"), text=a, reason="Not stated by the client; confirm before building."))

    ambs = list(base["ambiguities"])
    for a in ex.ambiguities:
        if not quote_exists(a.quote, text):
            continue
        qn = norm(a.quote)
        if any(x.term and (norm(x.term) in qn or qn in norm(x.term)) for x in ambs):
            continue  # a rule already flagged the same wording
        ambs.append(Ambiguity(id=uid("a"), quote=a.quote, term=a.quote if len(a.quote) < 60 else "",
                              issue=a.issue, line=locate(a.quote, text)))

    deliverables: list[Deliverable] = []
    for d in ex.deliverables:
        if quote_exists(d.quote, text):
            deliverables.append(Deliverable(id=uid("d"), text=d.text, status="stated", quote=d.quote, checked=True))
    for d in base["deliverables"]:
        if d.status == "stated" and any(_overlaps(d.text, x.text, 0.5) for x in deliverables):
            continue
        deliverables.append(d)

    if dropped:
        notes.append(f"{dropped} AI-proposed requirement(s) had no matching quote and were downgraded to assumptions.")
    out = {"goal": ex.goal or base["goal"], "requirements": reqs, "ambiguities": ambs,
           "assumptions": assumptions, "deliverables": deliverables}
    return out, notes, {"ai_requirements": len(ex.requirements) - dropped, "ai_ungrounded_dropped": dropped,
                        "rule_requirements_added": added}


def analyze(text: str, project_type: str = "auto", engine: str = "auto", client_ip: str = "") -> Brief:
    """engine: 'rules' (offline), 'gemini' (AI only; raises GeminiError on failure) or 'auto' (AI if
    configured and allowed, otherwise the rule engine)."""
    text = text.replace("\r\n", "\n").strip()
    detected = detect_type(text)
    ptype = detected if project_type in ("auto", "", None) else project_type
    base = rules_extract(text, ptype)
    parts, notes, label, stats = base, [], "rules", {}
    if engine == "gemini" and not gemini.configured():
        raise gemini.GeminiError("GEMINI_API_KEY is not set")
    want_ai = engine in ("auto", "gemini") and gemini.configured()
    if want_ai and engine == "auto" and not gemini.allow(client_ip):
        notes.append("AI analysis limit reached for this connection; used the built-in rule engine.")
        want_ai, label = False, "rules (AI limit)"
    if want_ai:
        try:
            ex, meta = gemini.extract(text, ptype)
            parts, more, stats = _from_gemini(text, ex, base)
            notes += more
            label = f"gemini ({meta['model']}) + quote verification"
        except gemini.GeminiError as e:
            if engine == "gemini":
                raise
            notes.append(f"AI step unavailable ({e}); used the built-in rule engine instead.")
            label = "rules (fallback)"
    brief = Brief(project_type=ptype, detected_type=detected, goal=parts["goal"], original_request=text,
                  requirements=parts["requirements"], assumptions=parts["assumptions"],
                  ambiguities=parts["ambiguities"], deliverables=parts["deliverables"], engine=label,
                  notes=notes, stats=stats)
    brief = rescore(brief)
    brief.log.append(f"Analysed request: {len(brief.requirements)} confirmed requirement(s), "
                     f"{len(brief.ambiguities)} unclear item(s), {len(brief.missing)} missing decision(s). "
                     f"Clarity {brief.clarity.score}%.")
    return brief
