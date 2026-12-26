"""Score an engine against the benchmark cases.  CLI:  python -m app.benchmark --engine both --out results.json"""
import argparse
import json
import sys
import time

from .audit import brief_items
from .bench_data import CASES
from .extractor import analyze
from .text import norm, quote_exists


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 3) if xs else None


def evaluate(case: dict, brief) -> dict:
    ids = {it.id for it in brief_items(brief)}
    req_text = [norm(r.text) + " " + norm(r.quote) for r in brief.requirements]
    capture = [{"phrase": g, "hit": any(norm(g) in t for t in req_text)} for g in case["capture"]]

    terms = [norm(a.term or a.quote) for a in brief.ambiguities if (a.term or a.quote)]
    vague = [{"phrase": g, "hit": any(norm(g) in t or (len(t) > 2 and t in norm(g)) for t in terms)} for g in case["vague"]]

    missing = {m.item_id for m in brief.missing}
    gaps, covered_lab, missing_lab = [], [i for i in case["covered"] if i in ids], [i for i in case["missing"] if i in ids]
    for i in covered_lab:
        gaps.append({"item": i, "expected": "covered", "ok": i not in missing})
    for i in missing_lab:
        gaps.append({"item": i, "expected": "missing", "ok": i in missing})
    miss_ok = [g for g in gaps if g["expected"] == "missing" and g["ok"]]
    false_alarms = [g for g in gaps if g["expected"] == "covered" and not g["ok"]]

    grounded = [quote_exists(r.quote, brief.original_request) for r in brief.requirements if r.quote]
    ai_total = brief.stats.get("ai_requirements", 0) + brief.stats.get("ai_ungrounded_dropped", 0)
    return {
        "type_ok": None if not case["type"] else brief.project_type == case["type"],
        "detected_type": brief.detected_type,
        "capture_recall": _mean([1.0 if c["hit"] else 0.0 for c in capture]),
        "vague_recall": _mean([1.0 if v["hit"] else 0.0 for v in vague]),
        "gap_accuracy": _mean([1.0 if g["ok"] else 0.0 for g in gaps]),
        "missing_recall": (len(miss_ok) / len(missing_lab)) if missing_lab else None,
        "false_alarms": len(false_alarms),
        "grounded_rate": _mean([1.0 if g else 0.0 for g in grounded]),
        "ai_ungrounded_rate": (brief.stats.get("ai_ungrounded_dropped", 0) / ai_total) if ai_total else None,
        "counts": {"requirements": len(brief.requirements), "ambiguities": len(brief.ambiguities),
                   "missing": len(brief.missing), "score": brief.clarity.score},
        "detail": {"capture": capture, "vague": vague, "gaps": gaps},
    }


def run_case(index: int, engine: str) -> dict:
    case = CASES[index]
    t0 = time.time()
    try:
        brief = analyze(case["text"], "auto", engine=engine)
    except Exception as e:  # noqa: BLE001 - report the failure for this case instead of crashing the run
        return {"index": index, "name": case["name"], "engine": engine, "error": str(e), "ms": int((time.time() - t0) * 1000)}
    return {"index": index, "name": case["name"], "engine": engine, "engine_label": brief.engine,
            "ms": int((time.time() - t0) * 1000), "metrics": evaluate(case, brief)}


def summarize(results: list[dict]) -> dict:
    ok = [r for r in results if "metrics" in r]
    m = [r["metrics"] for r in ok]
    keys = ["type_ok", "capture_recall", "vague_recall", "gap_accuracy", "missing_recall", "grounded_rate",
            "ai_ungrounded_rate"]
    out = {k: _mean([(1.0 if x[k] is True else 0.0 if x[k] is False else x[k]) for x in m]) for k in keys}
    out["false_alarms_per_case"] = _mean([x["false_alarms"] for x in m])
    out["cases_ok"], out["cases_failed"] = len(ok), len(results) - len(ok)
    out["avg_ms"] = int(sum(r["ms"] for r in ok) / len(ok)) if ok else None
    return out


def run_all(engine: str, pause: float = 0.0) -> dict:
    results = []
    for i in range(len(CASES)):
        results.append(run_case(i, engine))
        if pause:
            time.sleep(pause)
    return {"engine": engine, "summary": summarize(results), "cases": results}


def _print(report: dict):
    s = report["summary"]
    print(f"\n== {report['engine']} ==  ({s['cases_ok']} ok, {s['cases_failed']} failed, avg {s['avg_ms']} ms)")
    for k in ("type_ok", "capture_recall", "vague_recall", "gap_accuracy", "missing_recall", "grounded_rate",
              "ai_ungrounded_rate"):
        v = s[k]
        print(f"  {k:20s} {'n/a' if v is None else f'{v*100:.0f}%'}")
    print(f"  {'false_alarms/case':20s} {s['false_alarms_per_case']}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", choices=["rules", "gemini", "both"], default="rules")
    ap.add_argument("--out", help="write full JSON results here")
    ap.add_argument("--verbose", action="store_true", help="list every missed expectation")
    a = ap.parse_args()
    reports = []
    for eng in (["rules", "gemini"] if a.engine == "both" else [a.engine]):
        rep = run_all(eng, pause=2.0 if eng == "gemini" else 0.0)
        reports.append(rep)
        _print(rep)
        if a.verbose:
            for r in rep["cases"]:
                if "error" in r:
                    print(f"  ! {r['name']}: {r['error']}")
                    continue
                d = r["metrics"]["detail"]
                miss = ([f"capture:{c['phrase']}" for c in d["capture"] if not c["hit"]]
                        + [f"vague:{v['phrase']}" for v in d["vague"] if not v["hit"]]
                        + [f"gap:{g['item']}({g['expected']})" for g in d["gaps"] if not g["ok"]])
                if miss:
                    print(f"  - {r['name']}: " + ", ".join(miss))
    if a.out:
        with open(a.out, "w") as f:
            json.dump(reports, f, indent=2, ensure_ascii=False)
        print(f"\nSaved {a.out}")
    sys.exit(0)
