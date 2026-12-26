"""Deterministic gap audit: coverage against the category checklist, clarity score, questions, reply merging."""
import re

from .checklists import DIM_WEIGHTS, PRIORITY_WEIGHT, Item, items_for
from .schemas import (Brief, Clarity, CoverageItem, MissingItem, Question, Reply, Requirement)
from .text import sentences, uid

PRIORITY_ORDER = {"High": 0, "Medium": 1, "Low": 2}


def brief_items(brief: Brief) -> list[Item]:
    """The checklist that applies to THIS brief: category rubric minus switched-off items plus custom ones."""
    return items_for(brief.project_type, brief.disabled_items, brief.custom_items)


def clarity_label(score: int) -> str:
    if score >= 85:
        return "Ready for estimation"
    if score >= 70:
        return "Almost ready"
    if score >= 40:
        return "Needs clarification"
    return "Not ready to start"


def _evidence(brief: Brief) -> list[str]:
    ev = [s["text"] for s in sentences(brief.original_request)]
    for r in brief.replies:
        ev += [s["text"] for s in sentences(r.text)]
    # Requirements made from answers are labelled ("Budget range: ...") and would satisfy unrelated checklist
    # items through their label, so only the client's own words count as evidence.
    ev += [r.text for r in brief.requirements if not r.id.startswith("ans-")]
    ev += [q.answer for q in brief.questions if q.answer.strip()]
    return ev


def coverage(items: list[Item], evidence: list[str], forced: dict[str, str]) -> list[CoverageItem]:
    out = []
    for it in items:
        hit = ""
        if it.id in forced:
            hit = forced[it.id]
        else:
            for e in evidence:
                if it.matches(e):
                    hit = e
                    break
        out.append(CoverageItem(item_id=it.id, dimension=it.dimension, label=it.label, priority=it.priority,
                                covered=bool(hit), evidence=hit[:220]))
    return out


def score(cov: list[CoverageItem]) -> Clarity:
    dims: dict[str, int] = {}
    total = 0.0
    for d, w in DIM_WEIGHTS.items():
        rows = [c for c in cov if c.dimension == d]
        denom = sum(PRIORITY_WEIGHT[c.priority] for c in rows) or 1
        num = sum(PRIORITY_WEIGHT[c.priority] for c in rows if c.covered)
        pct = round(100 * num / denom)
        dims[d] = pct
        total += w * pct / 100
    s = round(total)
    return Clarity(score=s, label=clarity_label(s), dimensions=dims, items=cov)


def rescore(brief: Brief) -> Brief:
    """Recompute gaps, questions and clarity from the brief's current content (after any edit)."""
    items = brief_items(brief)
    by_id = {it.id: it for it in items}

    # Answers typed by the user / merged from replies become confirmed requirements.
    answered = {q.item_id: q.answer.strip() for q in brief.questions if q.item_id and q.answer.strip()}
    keep = [r for r in brief.requirements if not r.id.startswith("ans-")]
    for q in brief.questions:
        if q.answer.strip() and q.item_id in by_id:
            keep.append(Requirement(
                id=f"ans-{q.id}", text=f"{by_id[q.item_id].label}: {q.answer.strip()}",
                quote=q.answer.strip(), source=q.answer_source or "Your note",
                dimension=by_id[q.item_id].dimension))
        elif q.answer.strip():
            keep.append(Requirement(id=f"ans-{q.id}", text=f"{q.text} → {q.answer.strip()}",
                                    quote=q.answer.strip(), source=q.answer_source or "Your note", dimension="Scope"))
    brief.requirements = keep

    cov = coverage(items, _evidence(brief), answered)
    brief.clarity = score(cov)

    cov_by = {c.item_id: c for c in cov}
    brief.missing = [
        MissingItem(id=f"m-{c.item_id}", item_id=c.item_id, dimension=c.dimension, label=c.label,
                    priority=c.priority, why=by_id[c.item_id].why)
        for c in cov if not c.covered
    ]
    brief.missing.sort(key=lambda m: PRIORITY_ORDER[m.priority])

    # Questions for checklist items that were switched off or removed disappear, unless already answered.
    brief.questions = [q for q in brief.questions
                       if not q.item_id or q.item_id in by_id or q.answer.strip()]
    existing = {q.item_id: q for q in brief.questions if q.item_id}
    for c in cov:
        q = existing.get(c.item_id)
        if c.covered:
            if q:
                q.status = "answered"
                if not q.answer.strip():
                    q.answer, q.answer_source = c.evidence, "Original request / reply"
        else:
            if q:
                q.status = "open"
            elif c.item_id not in brief.dismissed:
                brief.questions.append(Question(id=uid("q"), item_id=c.item_id, priority=c.priority,
                                                text=by_id[c.item_id].question))
    for q in brief.questions:
        if not q.item_id:  # custom questions
            q.status = "answered" if q.answer.strip() else "open"
    brief.questions.sort(key=lambda q: (q.status != "open", PRIORITY_ORDER[q.priority]))
    return brief


def merge_reply(brief: Brief, reply_text: str) -> Brief:
    """Fold a client's reply into the brief: close matching questions, add new requirements."""
    from .extractor import detect_ambiguities, is_requirement  # local import to avoid a cycle

    n = len(brief.replies) + 1
    source = f"Client reply {n}"
    open_before = sum(1 for q in brief.questions if q.status == "open")
    items = brief_items(brief)
    cov = {c.item_id: c.covered for c in coverage(items, _evidence(brief), {
        q.item_id: q.answer for q in brief.questions if q.item_id and q.answer.strip()})}
    brief.replies.append(Reply(n=n, text=reply_text))

    qmap = {q.item_id: q for q in brief.questions if q.item_id}
    matched: dict[str, list[str]] = {}
    used: set[str] = set()
    sents = sentences(reply_text)
    for s in sents:
        for it in items:
            if not cov.get(it.id) and it.matches(s["text"]):
                matched.setdefault(it.id, []).append(s["text"])
                used.add(s["text"])
    for item_id, parts in matched.items():
        q = qmap.get(item_id)
        it = next(i for i in items if i.id == item_id)
        answer = " ".join(dict.fromkeys(parts))
        if q is None:
            q = Question(id=uid("q"), item_id=item_id, priority=it.priority, text=it.question)
            brief.questions.append(q)
        q.answer, q.answer_source = answer, source

    added = 0
    for s in sents:
        if s["text"] in used:
            continue
        amb = detect_ambiguities(s["text"], s["line"], source)
        brief.ambiguities += amb
        if is_requirement(s, brief.project_type) and not amb:
            brief.requirements.append(Requirement(id=uid("r"), text=s["text"], quote=s["text"],
                                                  source=source, dimension="Scope"))
            added += 1

    rescore(brief)
    open_after = sum(1 for q in brief.questions if q.status == "open")
    brief.log.append(f"{source}: resolved {max(open_before - open_after, 0)} question(s) "
                     f"({len(matched)} detail(s) matched), added {added} new requirement(s). "
                     f"Clarity is now {brief.clarity.score}%.")
    return brief
