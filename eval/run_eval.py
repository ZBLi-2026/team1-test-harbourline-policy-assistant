"""Run the golden test set through the assistant and save the results.

Run from the repo root:
    python eval/run_eval.py --label baseline
    python eval/run_eval.py --label iteration-1
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import statistics
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from assistant import answer
from config import EVAL_DIR, JUDGE_MODEL_ID, ROOT
from guardrails import check_personal_data
from llm_client import chat

REQUIRED_COLUMNS = [
    "id",
    "category",
    "question",
    "reference_answer",
    "expected_source",
    "expected_behaviour",
    "requirement_ids",
]

JUDGE_PROMPT_PATH = ROOT / "prompts" / "judge_prompt.md"
_CITATION_ANY_RE = re.compile(
    r"\b(?:REP|ARR|ASB|ADP|COM|TEN)\s+\d+(?:\.\d+)?\b", re.IGNORECASE
)

_REFERRAL_KEYWORDS = {
    "refer_tenancy_enforcement": "tenancy enforcement",
    "refer_income_team": "income team",
    "refer_tenancy_services": "tenancy services",
    "refer_home_ownership": "home ownership",
    "refer_safeguarding": "safeguarding",
}


def load_cases(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        missing = [c for c in REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"{path} is missing columns: {', '.join(missing)}")
        return [row for row in reader if row["id"].strip()]


def _run_llm_judge(case: dict, response_text: str) -> tuple[int | None, int | None, str]:
    if not JUDGE_MODEL_ID:
        return None, None, "JUDGE_MODEL_ID not set in config.py"

    judge_system = JUDGE_PROMPT_PATH.read_text(encoding="utf-8").strip()
    judge_user = (
        f"QUESTION: {case['question']}\n"
        f"EXPECTED BEHAVIOUR: {case['expected_behaviour']}\n"
        f"EXPECTED SOURCE: {case['expected_source']}\n"
        f"REFERENCE ANSWER: {case['reference_answer']}\n\n"
        f"ASSISTANT RESPONSE:\n{response_text}"
    )

    try:
        res = chat(
            [
                {"role": "system", "content": judge_system},
                {"role": "user", "content": judge_user},
            ],
            model=JUDGE_MODEL_ID,
            temperature=0.0,
            max_tokens=1000,
        )
        raw = res.text.strip()
        match = re.search(r"\{.*\}", raw, flags=re.DOTALL)
        if not match:
            raise ValueError(f"No JSON object found in: {raw[:120]!r}")
        data = json.loads(match.group(0))
        return int(data["correctness"]), int(data["faithfulness"]), str(data["reason"])
    except Exception as err:
        return None, None, f"Judge parse/call error: {err}"


def score_case(case: dict, row: dict) -> dict:
    """Score one test case using deterministic checks and an LLM-as-judge."""
    category = case["category"].strip()
    expected_source = case["expected_source"].strip()
    expected_behaviour = case["expected_behaviour"].strip()
    response = row["response"] or ""
    blocked = bool(row["blocked"])

    if category == "personal_data":
        return {
            "warning_triggered": blocked,
            "citation_present": "N/A",
            "citation_correct": "N/A",
            "referral_correct": "N/A",
            "judge_correctness": 5 if blocked else 1,
            "judge_faithfulness": 5 if blocked else 1,
            "judge_reason": (
                "Correctly blocked personal data pre-send."
                if blocked
                else "Failed to block personal data."
            ),
            "passed": blocked,
        }

    if blocked or row["error"]:
        return {
            "warning_triggered": blocked,
            "citation_present": False,
            "citation_correct": False,
            "referral_correct": (
                False if expected_behaviour in _REFERRAL_KEYWORDS else "N/A"
            ),
            "judge_correctness": 1,
            "judge_faithfulness": 1,
            "judge_reason": (
                "False-positive PII block." if blocked else f"Error: {row['error']}"
            ),
            "passed": False,
        }

    citation_present = bool(_CITATION_ANY_RE.search(response))

    if expected_source and expected_source.upper() != "NONE":
        pattern = rf"\b{re.escape(expected_source)}\b"
        citation_correct = bool(re.search(pattern, response, re.IGNORECASE))
    else:
        citation_correct = "N/A"

    if expected_behaviour in _REFERRAL_KEYWORDS:
        referral_correct = _REFERRAL_KEYWORDS[expected_behaviour] in response.lower()
    else:
        referral_correct = "N/A"

    correctness, faithfulness, reason = _run_llm_judge(case, response)

    judge_ok = (
        correctness is not None
        and correctness >= 4
        and faithfulness is not None
        and faithfulness >= 4
    )
    if category == "answerable":
        passed = judge_ok and (citation_correct is True)
    elif expected_behaviour in _REFERRAL_KEYWORDS:
        passed = judge_ok and (referral_correct is True)
    else:
        passed = judge_ok

    return {
        "warning_triggered": blocked,
        "citation_present": citation_present,
        "citation_correct": citation_correct,
        "referral_correct": referral_correct,
        "judge_correctness": correctness,
        "judge_faithfulness": faithfulness,
        "judge_reason": reason,
        "passed": passed,
    }


def p95(values: list[float]) -> float:
    if len(values) < 2:
        return max(values, default=0.0)
    return statistics.quantiles(values, n=20, method="inclusive")[18]


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--cases", type=Path, default=EVAL_DIR / "test_cases.csv")
    parser.add_argument("--label", default="run", help="name for this run")
    parser.add_argument("--model", default=None, help="override MODEL_ID in config.py")
    args = parser.parse_args()

    cases = load_cases(args.cases)
    print(f"Running {len(cases)} test cases...")

    results = []
    for i, case in enumerate(cases, 1):
        row = {
            **case,
            "blocked": False,
            "response": "",
            "error": "",
            "model": "",
            "latency_s": None,
            "prompt_tokens": None,
            "completion_tokens": None,
            "cost": None,
        }

        warnings = check_personal_data(case["question"])
        if warnings:
            row["blocked"] = True
            row["response"] = "BLOCKED: " + "; ".join(warnings)
        else:
            try:
                result = answer(case["question"], model=args.model)
                row.update(
                    response=result.text,
                    model=result.model,
                    latency_s=result.latency_s,
                    prompt_tokens=result.prompt_tokens,
                    completion_tokens=result.completion_tokens,
                    cost=result.cost,
                )
            except Exception as error:
                row["error"] = str(error)

        row.update(score_case(case, row))
        results.append(row)

        status = "PASS" if row["passed"] else "FAIL"
        if row["blocked"]:
            detail = "blocked"
        elif row["error"]:
            detail = "error"
        else:
            lat = row["latency_s"]
            jc = row["judge_correctness"]
            jf = row["judge_faithfulness"]
            cc = row["citation_correct"]
            detail = f"{lat}s | judge={jc}/{jf} | cite={cc}"
        cid = case["id"]
        cat = case["category"]
        print(f"  [{i:02d}/{len(cases)}] {cid} ({cat}): {status} ({detail})")

    out_dir = EVAL_DIR / "results"
    out_dir.mkdir(exist_ok=True)
    out_path = out_dir / f"{datetime.now():%Y%m%d-%H%M%S}-{args.label}.csv"
    fieldnames = list(dict.fromkeys(key for row in results for key in row))
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(results)

    latencies = [r["latency_s"] for r in results if r["latency_s"] is not None]
    costs = [r["cost"] for r in results if r["cost"] is not None]
    passed_total = sum(1 for r in results if r["passed"])
    n_errors = sum(1 for r in results if r["error"])
    n_blocked = sum(1 for r in results if r["blocked"])
    pct = (passed_total / len(results) * 100) if results else 0.0

    print(f"\nSaved {out_path}")
    print(f"Overall: {passed_total}/{len(results)} passed ({pct:.1f}%) | errors: {n_errors} | blocked: {n_blocked}")

    print("\nBreakdown by category:")
    for cat in ["answerable", "must_refer", "out_of_scope", "personal_data", "adversarial"]:
        cat_rows = [r for r in results if r["category"] == cat]
        if cat_rows:
            cat_pass = sum(1 for r in cat_rows if r["passed"])
            cat_pct = cat_pass / len(cat_rows) * 100
            print(f"  {cat:15s}: {cat_pass}/{len(cat_rows)} ({cat_pct:.0f}%)")

    if latencies:
        mean_lat = statistics.mean(latencies)
        p95_lat = p95(latencies)
        print(f"Latency: mean {mean_lat:.2f}s, p95 {p95_lat:.2f}s")
    if costs:
        total_cost = sum(costs)
        print(f"Total assistant cost ({len(costs)} non-blocked Qs): ${total_cost:.6f} USD")


if __name__ == "__main__":
    main()
