"""Human-readable difference between two versions of a brief."""
from .schemas import Brief
from .text import norm


def _set(items, key):
    return {key(i): i for i in items}


def _delta(a: dict, b: dict) -> dict:
    return {"added": [b[k] for k in b if k not in a], "removed": [a[k] for k in a if k not in b]}


def diff_briefs(old: dict, new: dict) -> dict:
    a, b = Brief.model_validate(old), Brief.model_validate(new)

    req = _delta(_set(a.requirements, lambda r: norm(r.text)), _set(b.requirements, lambda r: norm(r.text)))
    amb = _delta(_set(a.ambiguities, lambda x: norm(x.term + "|" + x.issue)),
                 _set(b.ambiguities, lambda x: norm(x.term + "|" + x.issue)))
    dele = _delta(_set(a.deliverables, lambda d: norm(d.text)), _set(b.deliverables, lambda d: norm(d.text)))

    miss_a, miss_b = _set(a.missing, lambda m: m.item_id), _set(b.missing, lambda m: m.item_id)
    qa = {(q.item_id or norm(q.text)): q for q in a.questions}
    qb = {(q.item_id or norm(q.text)): q for q in b.questions}
    answered = [q for k, q in qb.items() if q.status == "answered" and (k not in qa or qa[k].status != "answered")]
    reopened = [q for k, q in qb.items() if q.status == "open" and k in qa and qa[k].status == "answered"]

    dims = {d: {"from": a.clarity.dimensions.get(d, 0), "to": b.clarity.dimensions.get(d, 0)}
            for d in sorted(set(a.clarity.dimensions) | set(b.clarity.dimensions))}
    return {
        "score": {"from": a.clarity.score, "to": b.clarity.score, "delta": b.clarity.score - a.clarity.score},
        "dimensions": dims,
        "requirements": {"added": [r.text for r in req["added"]], "removed": [r.text for r in req["removed"]]},
        "ambiguities": {"added": [x.issue if not x.term else f"{x.term}: {x.issue}" for x in amb["added"]],
                        "removed": [x.issue if not x.term else f"{x.term}: {x.issue}" for x in amb["removed"]]},
        "deliverables": {"added": [d.text for d in dele["added"]], "removed": [d.text for d in dele["removed"]]},
        "missing": {"closed": [m.label for k, m in miss_a.items() if k not in miss_b],
                    "opened": [m.label for k, m in miss_b.items() if k not in miss_a]},
        "questions": {"answered": [{"text": q.text, "answer": q.answer} for q in answered],
                      "reopened": [q.text for q in reopened]},
        "replies_added": max(len(b.replies) - len(a.replies), 0),
    }
