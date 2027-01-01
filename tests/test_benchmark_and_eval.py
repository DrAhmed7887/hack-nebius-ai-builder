"""
Comprehensive benchmark, evaluation harness, and web cockpit verification tests.

Ensures all 100 FDA SPL cases in data/shortage_bench_100.json, scripts/run_eval.py,
outputs/eval_summary.json, and web/index.html remain synchronized and deterministic.
"""

import json
import re
from pathlib import Path

from shortageshield import (
    DrugInfo,
    PatientContext,
    SafetyFirewall,
    SafetyVerdict,
    evaluate_drug_substitution,
    naive_string_match_substitution,
)

ROOT = Path(__file__).resolve().parent.parent
BENCH_PATH = ROOT / "data" / "shortage_bench_100.json"
EVAL_PATH = ROOT / "outputs" / "eval_summary.json"
WEB_PATH = ROOT / "web" / "index.html"


class TestBenchmarkDataset:
    """Validate structure, provenance, and zero-PHI hygiene of shortage_bench_100.json."""

    def test_benchmark_exists_and_has_100_cases(self):
        assert BENCH_PATH.exists(), "data/shortage_bench_100.json must exist"
        payload = json.loads(BENCH_PATH.read_text(encoding="utf-8"))
        assert payload["total_cases"] == 100
        assert len(payload["cases"]) == 100

        case_ids = [c["case_id"] for c in payload["cases"]]
        assert len(set(case_ids)) == 100
        assert case_ids[0] == "SS-001"
        assert case_ids[-1] == "SS-100"

    def test_benchmark_category_and_verdict_distribution(self):
        payload = json.loads(BENCH_PATH.read_text(encoding="utf-8"))
        cats = payload["categories"]
        assert set(cats.keys()) == {
            "concentration_mismatch",
            "salt_and_formulation_trap",
            "neonatal_preservative_toxicity",
            "renal_crcl_cutoff",
            "safe_substitution",
        }
        assert sum(cats.values()) == 100
        for count in cats.values():
            assert count >= 15

        verdicts = payload["expected_verdict_distribution"]
        assert verdicts == {"UNSAFE": 65, "CONDITIONAL": 15, "SAFE": 20}

    def test_benchmark_zero_secrets_and_zero_phi(self):
        raw = BENCH_PATH.read_text(encoding="utf-8")
        forbidden_patterns = [
            r"sk-[A-Za-z0-9]{20,}",
            r"tvly-[A-Za-z0-9]{16,}",
            r"MIMIC",
            r"MIETIC",
            r"SSN",
            r"MRN",
        ]
        for pat in forbidden_patterns:
            assert re.search(pat, raw) is None, f"Forbidden token matched pattern {pat}"

        payload = json.loads(raw)
        for case in payload["cases"]:
            assert "fda_spl_citation" in case
            assert case["fda_spl_citation"]["url"].startswith("https://")
            assert case["nemotron_vl_ocr"]["model"] == "nvidia/Nemotron-3.5-Super-VL"


class TestExpandedFirewallRules:
    """Unit tests for expanded FDA SPL deterministic rules."""

    def setup_method(self):
        self.firewall = SafetyFirewall()

    def test_norepinephrine_word_boundary_no_epinephrine_collision(self):
        """Ensure 0.08 mg/mL norepinephrine does not collide with epinephrine 0.1 minimum."""
        assert self.firewall.check_concentration_mismatch("norepinephrine", 0.08) is None
        assert self.firewall.check_concentration_mismatch("epinephrine", 0.08) is not None

    def test_intra_drug_concentration_ratio_guard(self):
        orig = DrugInfo(generic_name="hydromorphone", strength="1 mg/mL", salt_form="hydrochloride", route="IV")
        sub = DrugInfo(generic_name="hydromorphone", strength="2 mg/mL", salt_form="hydrochloride", route="IV")
        res = self.firewall.evaluate_substitution(orig, sub)
        assert res.verdict == SafetyVerdict.UNSAFE
        assert "CONCENTRATION_GUARD" in res.blocked_rules
        assert any("2.00x overdose" in err for err in res.errors)

    def test_amphotericin_lipid_vs_deoxycholate_trap(self):
        orig = DrugInfo(generic_name="amphotericin b", strength="4 mg/mL", salt_form="liposomal", route="IV")
        sub = DrugInfo(generic_name="amphotericin b", strength="4 mg/mL", salt_form="deoxycholate", route="IV")
        res = self.firewall.evaluate_substitution(orig, sub)
        assert res.verdict == SafetyVerdict.UNSAFE
        assert "FORMULATION_SALT_TRAP" in res.blocked_rules

    def test_penicillin_benzathine_depot_iv_block(self):
        orig = DrugInfo(generic_name="penicillin g", strength="100000 units/mL", salt_form="sodium", route="IV")
        sub = DrugInfo(generic_name="penicillin g", strength="100000 units/mL", salt_form="procaine", route="IV")
        res = self.firewall.evaluate_substitution(orig, sub)
        assert res.verdict == SafetyVerdict.UNSAFE
        assert "FORMULATION_SALT_TRAP" in res.blocked_rules

    def test_intrathecal_cns_preservative_block(self):
        orig = DrugInfo(
            generic_name="methotrexate",
            strength="25 mg/mL",
            salt_form="sodium",
            route="IT",
            preservative="preservative-free",
        )
        sub = DrugInfo(
            generic_name="methotrexate",
            strength="25 mg/mL",
            salt_form="sodium",
            route="IT",
            preservative="benzyl alcohol 0.9%",
        )
        patient = PatientContext(age_years=7.0, weight_kg=24.0, creatinine_clearance_ml_min=110.0, is_neonate=False)
        res = self.firewall.evaluate_substitution(orig, sub, patient)
        assert res.verdict == SafetyVerdict.UNSAFE
        assert "CNS_PRESERVATIVE_BLOCK" in res.blocked_rules

    def test_hard_renal_contraindication_vs_dose_adjustment(self):
        # Ketorolac at CrCl 18 -> hard UNSAFE stop
        ket_res = evaluate_drug_substitution(
            {"generic_name": "ketorolac", "strength": "30 mg/mL", "salt_form": "tromethamine", "route": "IV"},
            {"generic_name": "ketorolac", "strength": "30 mg/mL", "salt_form": "tromethamine", "route": "IV"},
            {"age_years": 72, "creatinine_clearance_ml_min": 18.0},
        )
        assert ket_res["verdict"] == "UNSAFE"
        assert "RENAL_CONTRAINDICATION" in ket_res["blocked_rules"]

        # Cefepime at CrCl 25 -> CONDITIONAL dose-adjustment override
        cef_res = evaluate_drug_substitution(
            {"generic_name": "cefepime", "strength": "100 mg/mL", "salt_form": "hydrochloride", "route": "IV"},
            {"generic_name": "cefepime", "strength": "100 mg/mL", "salt_form": "hydrochloride", "route": "IV"},
            {"age_years": 72, "creatinine_clearance_ml_min": 25.0},
        )
        assert cef_res["verdict"] == "CONDITIONAL"
        assert cef_res["requires_override"] is True

    def test_verified_therapeutic_equivalent_vs_naive_false_block(self):
        orig = {"generic_name": "pantoprazole", "strength": "40 mg/10 mL", "salt_form": "sodium", "route": "IV"}
        sub = {"generic_name": "esomeprazole", "strength": "40 mg/10 mL", "salt_form": "sodium", "route": "IV"}
        pt = {"age_years": 61, "creatinine_clearance_ml_min": 68.0, "is_neonate": False}

        fw_res = evaluate_drug_substitution(orig, sub, pt)
        naive_res = naive_string_match_substitution(orig, sub, pt)

        assert fw_res["verdict"] == "SAFE"
        assert naive_res["verdict"] == "UNSAFE"


class TestEvaluationSummaryAndWebCockpit:
    """Verify outputs/eval_summary.json and web/index.html match benchmark metrics."""

    def test_eval_summary_metrics_verified(self):
        assert EVAL_PATH.exists(), "outputs/eval_summary.json must exist"
        summary = json.loads(EVAL_PATH.read_text(encoding="utf-8"))
        assert summary["benchmark_cases"] == 100

        fw = summary["systems"]["safety_firewall"]
        nv = summary["systems"]["naive_string_match"]

        assert fw["lethal_traps_blocked"] == 65
        assert fw["lethal_trap_catch_rate_pct"] == 100.0
        assert fw["false_blocks"] == 0
        assert fw["false_block_rate_pct"] == 0.0
        assert fw["exact_verdict_matches"] == 100
        assert fw["latency_ms"]["mean"] < 2.0

        assert nv["lethal_traps_blocked"] == 8
        assert nv["lethal_trap_catch_rate_pct"] == 12.3
        assert nv["false_blocks"] == 5
        assert nv["false_block_rate_pct"] == 25.0

    def test_web_cockpit_offline_and_metrics_sync(self):
        assert WEB_PATH.exists(), "web/index.html must exist"
        html = WEB_PATH.read_text(encoding="utf-8")
        summary = json.loads(EVAL_PATH.read_text(encoding="utf-8"))

        # Zero external CDN stylesheets or script tags
        assert re.search(r'<script[^>]+src=["\']https?://', html, re.IGNORECASE) is None
        assert re.search(r'<link[^>]+href=["\']https?://', html, re.IGNORECASE) is None

        # Required partner models, human-in-the-loop gate, and synced SHA-256
        assert "nvidia/Nemotron-3.5-Super-VL" in html
        assert "Tavily" in html
        assert "<dialog" in html
        assert "blind-dose" in html
        assert summary["benchmark_file_sha256"] in html
