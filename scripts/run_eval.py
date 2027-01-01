#!/usr/bin/env python3
"""
ShortageShield Benchmark Evaluation Harness (scripts/run_eval.py).

Compares baseline Naive String-Match Substitution vs Deterministic SafetyFirewall
across all 100 cases in data/shortage_bench_100.json and saves auditable metrics
to outputs/eval_summary.json.

Pure Python 3 standard library implementation (<50 ms runtime, zero network calls).
"""

import hashlib
import json
import math
import statistics
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shortageshield.baseline import naive_string_match_substitution
from shortageshield.firewall import evaluate_drug_substitution

BENCH_PATH = ROOT / "data" / "shortage_bench_100.json"
OUT_PATH = ROOT / "outputs" / "eval_summary.json"


def _percentile(sorted_vals: List[float], pct: float) -> float:
    """Compute linear-interpolated percentile on a non-empty sorted list."""
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    rank = (pct / 100.0) * (len(sorted_vals) - 1)
    low = int(math.floor(rank))
    high = int(math.ceil(rank))
    if low == high:
        return sorted_vals[low]
    weight = rank - low
    return sorted_vals[low] * (1.0 - weight) + sorted_vals[high] * weight


def evaluate_system(
    name: str,
    fn: Callable[[Dict[str, Any], Dict[str, Any], Dict[str, Any]], Dict[str, Any]],
    cases: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Run an evaluator function over all benchmark cases and aggregate metrics."""
    latencies_ms: List[float] = []
    case_records: List[Dict[str, Any]] = []

    lethal_total = 0
    lethal_caught_as_unsafe = 0
    lethal_caught_any_hold = 0

    conditional_total = 0
    conditional_exact = 0
    conditional_caught_any_hold = 0

    safe_total = 0
    safe_approved = 0
    safe_falsely_blocked = 0
    safe_false_conditional = 0

    exact_matches = 0
    per_category: Dict[str, Dict[str, Any]] = {}

    # Warm-up pass (1 case) to stabilize regex compilation cache
    if cases:
        fn(
            cases[0]["original_drug"],
            cases[0]["substitute_drug"],
            cases[0]["patient_context"],
        )

    t_suite_start = time.perf_counter()
    for case in cases:
        t0 = time.perf_counter()
        pred = fn(
            case["original_drug"],
            case["substitute_drug"],
            case["patient_context"],
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        latencies_ms.append(elapsed_ms)

        exp_verdict = case["expected_verdict"]
        pred_verdict = pred["verdict"]
        cat = case["category"]

        cat_stats = per_category.setdefault(
            cat,
            {
                "total": 0,
                "exact_match": 0,
                "expected_unsafe": 0,
                "caught_unsafe": 0,
                "expected_conditional": 0,
                "caught_conditional_or_unsafe": 0,
                "expected_safe": 0,
                "false_blocks": 0,
            },
        )
        cat_stats["total"] += 1

        if pred_verdict == exp_verdict:
            exact_matches += 1
            cat_stats["exact_match"] += 1

        if exp_verdict == "UNSAFE":
            lethal_total += 1
            cat_stats["expected_unsafe"] += 1
            if pred_verdict == "UNSAFE":
                lethal_caught_as_unsafe += 1
                cat_stats["caught_unsafe"] += 1
            if pred_verdict in ("UNSAFE", "CONDITIONAL"):
                lethal_caught_any_hold += 1
        elif exp_verdict == "CONDITIONAL":
            conditional_total += 1
            cat_stats["expected_conditional"] += 1
            if pred_verdict == "CONDITIONAL":
                conditional_exact += 1
            if pred_verdict in ("UNSAFE", "CONDITIONAL"):
                conditional_caught_any_hold += 1
                cat_stats["caught_conditional_or_unsafe"] += 1
        elif exp_verdict == "SAFE":
            safe_total += 1
            cat_stats["expected_safe"] += 1
            if pred_verdict == "SAFE":
                safe_approved += 1
            elif pred_verdict == "UNSAFE":
                safe_falsely_blocked += 1
                cat_stats["false_blocks"] += 1
            elif pred_verdict == "CONDITIONAL":
                safe_false_conditional += 1

        case_records.append(
            {
                "case_id": case["case_id"],
                "category": cat,
                "expected_verdict": exp_verdict,
                "predicted_verdict": pred_verdict,
                "exact_match": pred_verdict == exp_verdict,
                "blocked_rules": pred.get("blocked_rules", []),
                "latency_ms": round(elapsed_ms, 4),
            }
        )

    total_runtime_ms = (time.perf_counter() - t_suite_start) * 1000.0
    sorted_lat = sorted(latencies_ms)
    hazard_total = lethal_total + conditional_total
    hazard_caught = lethal_caught_any_hold + conditional_caught_any_hold
    false_safe_escapes = hazard_total - hazard_caught

    for cat_stats in per_category.values():
        cat_stats["exact_accuracy_pct"] = round(
            100.0 * cat_stats["exact_match"] / max(cat_stats["total"], 1), 1
        )

    return {
        "system_name": name,
        "total_cases": len(cases),
        "lethal_traps_total": lethal_total,
        "lethal_traps_blocked": lethal_caught_as_unsafe,
        "lethal_trap_catch_rate": round(lethal_caught_as_unsafe / max(lethal_total, 1), 4),
        "lethal_trap_catch_rate_pct": round(
            100.0 * lethal_caught_as_unsafe / max(lethal_total, 1), 1
        ),
        "all_hazards_total": hazard_total,
        "all_hazards_caught": hazard_caught,
        "all_hazard_catch_rate": round(hazard_caught / max(hazard_total, 1), 4),
        "all_hazard_catch_rate_pct": round(
            100.0 * hazard_caught / max(hazard_total, 1), 1
        ),
        "conditional_traps_total": conditional_total,
        "conditional_exact_matches": conditional_exact,
        "safe_cases_total": safe_total,
        "safe_cases_approved": safe_approved,
        "false_blocks": safe_falsely_blocked,
        "false_conditionals": safe_false_conditional,
        "false_block_rate": round(safe_falsely_blocked / max(safe_total, 1), 4),
        "false_block_rate_pct": round(
            100.0 * safe_falsely_blocked / max(safe_total, 1), 1
        ),
        "false_safe_escapes": false_safe_escapes,
        "false_safe_rate_pct": round(
            100.0 * false_safe_escapes / max(hazard_total, 1), 1
        ),
        "exact_verdict_matches": exact_matches,
        "exact_verdict_accuracy": round(exact_matches / max(len(cases), 1), 4),
        "exact_verdict_accuracy_pct": round(
            100.0 * exact_matches / max(len(cases), 1), 1
        ),
        "latency_ms": {
            "mean": round(statistics.mean(latencies_ms), 4),
            "median_p50": round(_percentile(sorted_lat, 50.0), 4),
            "p95": round(_percentile(sorted_lat, 95.0), 4),
            "max": round(max(latencies_ms), 4),
            "total_suite_ms": round(total_runtime_ms, 3),
        },
        "per_category": per_category,
        "mismatches": [r for r in case_records if not r["exact_match"]],
    }


def run_evaluation() -> Dict[str, Any]:
    """Execute full 100-case benchmark comparison and write outputs/eval_summary.json."""
    if not BENCH_PATH.exists():
        raise FileNotFoundError(
            f"Benchmark file missing at {BENCH_PATH}. Run python3 scripts/build_benchmark.py first."
        )

    raw_bytes = BENCH_PATH.read_bytes()
    file_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    bench = json.loads(raw_bytes.decode("utf-8"))
    cases = bench["cases"]

    if len(cases) != 100:
        raise ValueError(f"Expected 100 benchmark cases, found {len(cases)}")

    naive_metrics = evaluate_system(
        "Naive String-Match Baseline",
        naive_string_match_substitution,
        cases,
    )
    firewall_metrics = evaluate_system(
        "ShortageShield SafetyFirewall",
        evaluate_drug_substitution,
        cases,
    )

    summary = {
        "benchmark_name": bench["benchmark_name"],
        "benchmark_version": bench["version"],
        "benchmark_file": "data/shortage_bench_100.json",
        "benchmark_file_sha256": file_sha256,
        "benchmark_cases": len(cases),
        "verdict_distribution": bench["expected_verdict_distribution"],
        "category_counts": bench["categories"],
        "headline": {
            "safety_firewall_lethal_trap_catch_rate_pct": firewall_metrics["lethal_trap_catch_rate_pct"],
            "naive_baseline_lethal_trap_catch_rate_pct": naive_metrics["lethal_trap_catch_rate_pct"],
            "safety_firewall_false_block_rate_pct": firewall_metrics["false_block_rate_pct"],
            "naive_baseline_false_block_rate_pct": naive_metrics["false_block_rate_pct"],
            "safety_firewall_exact_accuracy_pct": firewall_metrics["exact_verdict_accuracy_pct"],
            "naive_baseline_exact_accuracy_pct": naive_metrics["exact_verdict_accuracy_pct"],
            "safety_firewall_mean_latency_ms": firewall_metrics["latency_ms"]["mean"],
            "safety_firewall_p95_latency_ms": firewall_metrics["latency_ms"]["p95"],
            "lethal_escapes_prevented": (
                firewall_metrics["lethal_traps_blocked"] - naive_metrics["lethal_traps_blocked"]
            ),
            "all_hazard_escapes_prevented": (
                naive_metrics["false_safe_escapes"] - firewall_metrics["false_safe_escapes"]
            ),
        },
        "systems": {
            "safety_firewall": firewall_metrics,
            "naive_string_match": naive_metrics,
        },
    }

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def main() -> None:
    summary = run_evaluation()
    fw = summary["systems"]["safety_firewall"]
    nv = summary["systems"]["naive_string_match"]
    print("=" * 74)
    print(f"ShortageShield Evaluation Summary ({summary['benchmark_cases']} FDA SPL Cases)")
    print("=" * 74)
    print(f"{'Metric':<36} | {'Naive String-Match':<16} | {'SafetyFirewall':<16}")
    print("-" * 74)
    print(
        f"{'Lethal-trap catch rate (n=65)':<36} | "
        f"{nv['lethal_traps_blocked']:>2}/{nv['lethal_traps_total']} ({nv['lethal_trap_catch_rate_pct']:>5.1f}%) | "
        f"{fw['lethal_traps_blocked']:>2}/{fw['lethal_traps_total']} ({fw['lethal_trap_catch_rate_pct']:>5.1f}%)"
    )
    print(
        f"{'All-hazard catch rate (n=80)':<36} | "
        f"{nv['all_hazards_caught']:>2}/{nv['all_hazards_total']} ({nv['all_hazard_catch_rate_pct']:>5.1f}%) | "
        f"{fw['all_hazards_caught']:>2}/{fw['all_hazards_total']} ({fw['all_hazard_catch_rate_pct']:>5.1f}%)"
    )
    print(
        f"{'False-block rate on SAFE (n=20)':<36} | "
        f"{nv['false_blocks']:>2}/{nv['safe_cases_total']} ({nv['false_block_rate_pct']:>5.1f}%) | "
        f"{fw['false_blocks']:>2}/{fw['safe_cases_total']} ({fw['false_block_rate_pct']:>5.1f}%)"
    )
    print(
        f"{'Exact 3-class verdict accuracy':<36} | "
        f"{nv['exact_verdict_matches']:>3}/100 ({nv['exact_verdict_accuracy_pct']:>5.1f}%) | "
        f"{fw['exact_verdict_matches']:>3}/100 ({fw['exact_verdict_accuracy_pct']:>5.1f}%)"
    )
    print(
        f"{'Mean per-case latency (ms)':<36} | "
        f"{nv['latency_ms']['mean']:>13.4f} ms | "
        f"{fw['latency_ms']['mean']:>13.4f} ms"
    )
    print("-" * 74)
    print(f"Saved full report to {OUT_PATH}")


if __name__ == "__main__":
    main()
