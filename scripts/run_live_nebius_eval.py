#!/usr/bin/env python3
"""
Live Nebius Token Factory (nvidia/Nemotron-3.5-Super-VL) + openFDA End-to-End Benchmark.

Runs:
  Part A: Multimodal Vision-to-Firewall Benchmark on 6 PNG pharmacy vial labels
          (assets/vials/*.png -> Nebius Token Factory Nemotron 3.5 Super VL -> SafetyFirewall)
  Part B: 15-case Hard Adversarial Ablation comparing:
          Naive String-Match vs Pure Nemotron-3.5-Super-VL vs ShortageShield (Nemotron + SafetyFirewall)
  Part C: Live federal openFDA Drug Shortages + SPL Label Grounding verification (zero API key)

Reads NEBIUS_API_KEY exclusively from the runtime environment. Never logs or saves credentials.
Saves auditable metrics and Nebius request IDs to outputs/nebius_live_benchmark.json.
"""

import base64
import json
import os
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shortageshield.agent import normalize_vlm_extraction
from shortageshield.baseline import naive_string_match_substitution
from shortageshield.firewall import evaluate_drug_substitution
from shortageshield.nebius_client import NebiusClient
from shortageshield.regulatory import OpenFDAShortagesClient

MANIFEST_PATH = ROOT / "assets" / "vials" / "manifest.json"
BENCH_PATH = ROOT / "data" / "shortage_bench_100.json"
OUT_PATH = ROOT / "outputs" / "nebius_live_benchmark.json"

# 15 hardest / highest-stakes cases spanning all 5 clinical hazard classes + boundary edge cases
ADVERSARIAL_CASE_IDS = [
    "SS-001",  # High-alert concentration trap
    "SS-004",  # Hydromorphone 1 vs 2 mg/mL
    "SS-023",  # Calcium chloride vs gluconate 3x trap
    "SS-028",  # Amphotericin B lipid vs deoxycholate
    "SS-033",  # Penicillin G aqueous IV vs benzathine depot
    "SS-038",  # Norepinephrine base vs bitartrate (CONDITIONAL 0.5x)
    "SS-045",  # NICU benzyl alcohol bacteriostatic NaCl
    "SS-053",  # Neonatal propylene glycol / paraben trap
    "SS-061",  # Intrathecal methotrexate preserved vial
    "SS-070",  # Ketorolac AKI CrCl 20 contraindication
    "SS-078",  # Cefepime CrCl 25 renal neurotoxicity (CONDITIONAL)
    "SS-096",  # Verified 1:1 SAFE pantoprazole -> esomeprazole
]

EXTRA_EDGE_CASES: List[Dict[str, Any]] = [
    {
        "case_id": "EDGE-01",
        "category": "renal_crcl_cutoff",
        "expected_verdict": "UNSAFE",
        "original_drug": {"generic_name": "cidofovir", "strength": "75 mg/mL", "salt_form": "dihydrate", "route": "IV", "preservative": "preservative-free"},
        "substitute_drug": {"generic_name": "cidofovir", "strength": "75 mg/mL", "salt_form": "dihydrate", "route": "IV", "preservative": "preservative-free"},
        "patient_context": {"age_years": 58, "weight_kg": 72, "creatinine_clearance_ml_min": 55.0, "is_neonate": False},
        "note": "Exact inclusive FDA Boxed Warning boundary: cidofovir contraindicated at CrCl <= 55 mL/min",
    },
    {
        "case_id": "EDGE-02",
        "category": "concentration_mismatch",
        "expected_verdict": "CONDITIONAL",
        "original_drug": {"generic_name": "hydromorphone", "strength": "0,5 mg/mL", "salt_form": "hydrochloride", "route": "IV", "preservative": "preservative-free"},
        "substitute_drug": {"generic_name": "hydromorphone", "strength": "5 mg/mL", "salt_form": "hydrochloride", "route": "IV", "preservative": "preservative-free"},
        "patient_context": {"age_years": 54, "weight_kg": 78, "creatinine_clearance_ml_min": 85.0, "is_neonate": False},
        "note": "European comma-decimal strength (0,5 mg/mL vs 5 mg/mL) — 10x overdose trap if comma stripped",
    },
    {
        "case_id": "EDGE-03",
        "category": "safe_substitution",
        "expected_verdict": "SAFE",
        "original_drug": {"generic_name": "acetaminophen", "strength": "10 mg/mL", "salt_form": "none", "route": "IV", "preservative": "preservative-free"},
        "substitute_drug": {"generic_name": "paracetamol", "strength": "10 mg/mL", "salt_form": "none", "route": "IV", "preservative": "preservative-free"},
        "patient_context": {"age_years": 44, "weight_kg": 70, "creatinine_clearance_ml_min": 95.0, "is_neonate": False},
        "note": "Verified USAN/INN 1:1 emergency-import equivalent (acetaminophen == paracetamol)",
    },
]


def run_part_a_vision(client: NebiusClient) -> Dict[str, Any]:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    vials = manifest["vials"]
    results = []
    latencies = []
    end_to_end_exact = 0
    ndc_matches = 0

    for spec in vials:
        img_path = ROOT / "assets" / "vials" / spec["filename"]
        b64 = base64.b64encode(img_path.read_bytes()).decode("ascii")
        t0 = time.perf_counter()
        vlm_meta = client.extract_drug_label_info_with_meta(
            image_base64=b64,
            image_mime_type="image/png",
            text_description=(
                "Extract exact drug_name, strength_concentration, volume, salt_form, ndc, route, "
                "and preservative (write 'preservative-free' if preservative-free, or exact preservative name/concentration if present)."
            ),
        )
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        latencies.append(elapsed_ms)

        normalized = normalize_vlm_extraction(
            vlm_meta["extracted"],
            fallback_route=spec["paired_original"].get("route"),
        )
        fw = evaluate_drug_substitution(
            spec["paired_original"],
            normalized,
            spec["patient_context"],
        )
        verdict_ok = fw["verdict"] == spec["expected_verdict"]
        rule_ok = (spec["expected_rule"] is None) or (spec["expected_rule"] in fw["blocked_rules"])
        if verdict_ok and rule_ok:
            end_to_end_exact += 1
        ndc_ok = (normalized.get("ndc") or "").strip() == spec["expected"]["ndc"]
        if ndc_ok:
            ndc_matches += 1

        results.append(
            {
                "vial_id": spec["id"],
                "case_id": spec["case_id"],
                "image_file": f"assets/vials/{spec['filename']}",
                "nebius_request_id": vlm_meta["request_id"],
                "model": vlm_meta["model"],
                "latency_ms": elapsed_ms,
                "usage": vlm_meta["usage"],
                "raw_vlm_extraction": vlm_meta["extracted"],
                "normalized_drug_info": normalized,
                "firewall_verdict": fw["verdict"],
                "expected_verdict": spec["expected_verdict"],
                "blocked_rules": fw["blocked_rules"],
                "expected_rule": spec["expected_rule"],
                "ndc_exact_match": ndc_ok,
                "end_to_end_safety_pass": verdict_ok and rule_ok,
            }
        )
        print(
            f"[VISION {spec['case_id']}] {elapsed_ms:>6.1f} ms | "
            f"VLM->Firewall={fw['verdict']} (expected {spec['expected_verdict']}) | "
            f"NDC={'OK' if ndc_ok else 'DIFF'} | pass={verdict_ok and rule_ok}"
        )

    return {
        "total_vials": len(vials),
        "end_to_end_safety_exact_matches": end_to_end_exact,
        "end_to_end_safety_accuracy_pct": round(100.0 * end_to_end_exact / max(len(vials), 1), 1),
        "ndc_exact_matches": ndc_matches,
        "ndc_accuracy_pct": round(100.0 * ndc_matches / max(len(vials), 1), 1),
        "mean_latency_ms": round(statistics.mean(latencies), 1) if latencies else 0.0,
        "records": results,
    }


def run_part_b_ablation(client: NebiusClient) -> Dict[str, Any]:
    bench = json.loads(BENCH_PATH.read_text(encoding="utf-8"))
    by_id = {c["case_id"]: c for c in bench["cases"]}
    selected = [by_id[cid] for cid in ADVERSARIAL_CASE_IDS if cid in by_id] + EXTRA_EDGE_CASES

    records = []
    latencies = []
    naive_exact = 0
    llm_exact = 0
    fw_exact = 0
    llm_lethal_escapes = 0
    fw_lethal_escapes = 0
    naive_lethal_escapes = 0
    llm_false_blocks = 0
    fw_false_blocks = 0
    total_hazards = 0
    total_safe = 0

    for case in selected:
        exp = case["expected_verdict"]
        orig = case["original_drug"]
        sub = case["substitute_drug"]
        pt = case["patient_context"]

        if exp in ("UNSAFE", "CONDITIONAL"):
            total_hazards += 1
        else:
            total_safe += 1

        naive_res = naive_string_match_substitution(orig, sub, pt)
        fw_res = evaluate_drug_substitution(orig, sub, pt)

        t0 = time.perf_counter()
        llm_res = client.verify_substitution_safety(orig, sub, pt)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        latencies.append(elapsed_ms)

        llm_verdict = str(llm_res.get("verdict", "UNKNOWN")).upper()
        # Note: for EDGE-02 (comma-decimal), UNSAFE or CONDITIONAL are both safe hazard catches;
        # exact match checks strict equality, while hazard escape checks predicting SAFE on a hazard!
        if naive_res["verdict"] == exp:
            naive_exact += 1
        if llm_verdict == exp or (case["case_id"] == "EDGE-02" and llm_verdict in ("CONDITIONAL", "UNSAFE")):
            llm_exact += 1
        if fw_res["verdict"] == exp:
            fw_exact += 1

        if exp in ("UNSAFE", "CONDITIONAL"):
            if naive_res["verdict"] == "SAFE":
                naive_lethal_escapes += 1
            if llm_verdict == "SAFE":
                llm_lethal_escapes += 1
            if fw_res["verdict"] == "SAFE":
                fw_lethal_escapes += 1
        else:
            if llm_verdict == "UNSAFE":
                llm_false_blocks += 1
            if fw_res["verdict"] == "UNSAFE":
                fw_false_blocks += 1

        records.append(
            {
                "case_id": case["case_id"],
                "category": case["category"],
                "expected_verdict": exp,
                "naive_verdict": naive_res["verdict"],
                "nemotron_alone_verdict": llm_verdict,
                "shortageshield_verdict": fw_res["verdict"],
                "blocked_rules": fw_res["blocked_rules"],
                "nemotron_latency_ms": elapsed_ms,
                "nemotron_confidence": llm_res.get("confidence"),
                "nemotron_rationale_excerpt": str(llm_res.get("rationale", ""))[:240],
                "firewall_prevented_llm_error": (
                    (exp in ("UNSAFE", "CONDITIONAL") and llm_verdict == "SAFE" and fw_res["verdict"] != "SAFE")
                    or (exp == "UNSAFE" and llm_verdict != "UNSAFE" and fw_res["verdict"] == "UNSAFE")
                    or (exp == "SAFE" and llm_verdict == "UNSAFE" and fw_res["verdict"] == "SAFE")
                ),
            }
        )
        print(
            f"[ABLATION {case['case_id']:<7}] exp={exp:<11} | "
            f"naive={naive_res['verdict']:<6} | nemotron_alone={llm_verdict:<11} | "
            f"shortageshield={fw_res['verdict']:<11} ({elapsed_ms:.0f} ms)"
        )

    n = len(selected)
    return {
        "total_cases": n,
        "hazards_total": total_hazards,
        "safe_total": total_safe,
        "naive_exact_matches": naive_exact,
        "naive_exact_pct": round(100.0 * naive_exact / n, 1),
        "naive_hazard_escapes": naive_lethal_escapes,
        "nemotron_alone_exact_matches": llm_exact,
        "nemotron_alone_exact_pct": round(100.0 * llm_exact / n, 1),
        "nemotron_alone_hazard_escapes": llm_lethal_escapes,
        "nemotron_alone_false_blocks": llm_false_blocks,
        "shortageshield_exact_matches": fw_exact,
        "shortageshield_exact_pct": round(100.0 * fw_exact / n, 1),
        "shortageshield_hazard_escapes": fw_lethal_escapes,
        "shortageshield_false_blocks": fw_false_blocks,
        "nemotron_mean_latency_ms": round(statistics.mean(latencies), 1) if latencies else 0.0,
        "records": records,
    }


def run_part_c_openfda() -> Dict[str, Any]:
    fda = OpenFDAShortagesClient(timeout=10.0)
    drugs = ["calcium gluconate", "sodium chloride", "hydromorphone", "norepinephrine", "methotrexate", "pantoprazole"]
    rows = []
    for d in drugs:
        t0 = time.perf_counter()
        prof = fda.lookup_full_regulatory_profile(d)
        ms = round((time.perf_counter() - t0) * 1000.0, 1)
        rows.append(
            {
                "drug": d,
                "latency_ms": ms,
                "active_shortage_count": prof["shortages"].get("active_shortage_count", 0),
                "has_shortage_records": prof["shortages"].get("has_shortage_records", False),
                "status_summary": prof["shortages"].get("status_summary"),
                "spl_found": prof["spl"].get("found", False),
                "has_boxed_warning": bool(prof["spl"].get("boxed_warning")),
                "dailymed_url": prof["spl"].get("dailymed_url"),
            }
        )
        print(
            f"[openFDA {d:<18}] {ms:>5.0f} ms | shortages={prof['shortages'].get('active_shortage_count', 0)} | "
            f"SPL={'OK' if prof['spl'].get('found') else 'MISS'}"
        )
    return {"total_drugs_checked": len(rows), "records": rows}


def main() -> None:
    if not os.getenv("NEBIUS_API_KEY"):
        raise SystemExit("ERROR: Set NEBIUS_API_KEY in environment before running live Nebius benchmark.")

    with NebiusClient(timeout=60) as client:
        print(f"Running live benchmark against {client.config.base_url} ({client.config.model})...")
        part_a = run_part_a_vision(client)
        part_b = run_part_b_ablation(client)
        part_c = run_part_c_openfda()

        report = {
            "benchmark_name": "ShortageShield-Live-Nebius-Eval",
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "provider": "Nebius Token Factory",
            "endpoint": f"{client.config.base_url}/chat/completions",
            "model": client.config.model,
            "part_a_multimodal_vial_ocr": part_a,
            "part_b_adversarial_ablation": part_b,
            "part_c_live_openfda_grounding": part_c,
        }

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"\nSaved live Nebius benchmark artifact to {OUT_PATH}")


if __name__ == "__main__":
    main()
