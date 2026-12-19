"""Evaluate the triage pipeline on labelled cases.

  python -m evals.run_eval --mode rules   # offline: only the deterministic safety layer (no API key)
  python -m evals.run_eval --mode full    # LLM + rules (needs GROQ_API_KEY)

Headline safety metric is UNDER-TRIAGE rate (predicted less urgent than labelled).
Writes evals/last_report.json so results can be committed / quoted in the README.
"""
import argparse
import json
import statistics
from pathlib import Path

from app.ai.schemas import URGENCY_RANK, Urgency
from app.ai.triage import triage_symptoms

SPECIALTIES = ["General Medicine", "Cardiology", "Neurology", "Dermatology", "Orthopedics", "ENT",
               "Gastroenterology", "Pediatrics", "Psychiatry"]
CASES = Path(__file__).with_name("triage_cases.jsonl")


def _fail_llm(_):  # forces rules-only path
    raise RuntimeError("offline mode")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["rules", "full"], default="rules")
    args = ap.parse_args()

    cases = [json.loads(l) for l in CASES.read_text().splitlines() if l.strip()]
    rows = []
    for c in cases:
        r = triage_symptoms(c["text"], SPECIALTIES, llm=_fail_llm if args.mode == "rules" else None)
        rows.append((c, r))

    exp = lambda c: Urgency(c["urgency"])
    n = len(rows)
    emerg = [(c, r) for c, r in rows if exp(c) == Urgency.EMERGENCY]
    report = {
        "mode": args.mode,
        "cases": n,
        "emergency_recall": sum(r.urgency_level == Urgency.EMERGENCY for _, r in emerg) / len(emerg),
        "under_triage_rate": sum(URGENCY_RANK[r.urgency_level] < URGENCY_RANK[exp(c)] for c, r in rows) / n,
        "over_triage_rate": sum(URGENCY_RANK[r.urgency_level] > URGENCY_RANK[exp(c)] for c, r in rows) / n,
    }
    if args.mode == "full":
        report.update({
            "urgency_exact_acc": sum(r.urgency_level == exp(c) for c, r in rows) / n,
            "specialty_acc": sum(r.recommended_specialty == c["specialty"] for c, r in rows) / n,
            "llm_valid_json_rate": sum(r.source == "llm+rules" for _, r in rows) / n,
            "guardrail_overrides": sum(r.guardrail_triggered for _, r in rows),
            "latency_ms_p50": int(statistics.median(r.latency_ms for _, r in rows)),
            "latency_ms_max": max(r.latency_ms for _, r in rows),
        })
    print(json.dumps(report, indent=2))
    for c, r in rows:
        if URGENCY_RANK[r.urgency_level] < URGENCY_RANK[exp(c)]:
            print(f"UNDER-TRIAGE  {c['id']}: expected {c['urgency']} got {r.urgency_level.value}"
                  + ("  (expected in rules-only mode: needs LLM)" if args.mode == "rules" and exp(c) != Urgency.EMERGENCY else ""))
    Path(__file__).with_name("last_report.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
