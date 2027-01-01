"""
Adversarial domain, CLI, benchmark and cockpit audit for ShortageShield.

Standard library + pytest only. No network, no API keys, no writes to the repo.
The central invariant: a substitution the firewall cannot verify is never SAFE.
"""

import copy
import hashlib
import json
import os
import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shortageshield import cli
from shortageshield.baseline import naive_string_match_substitution
from shortageshield.firewall import (
    DrugInfo,
    PatientContext,
    SafetyFirewall,
    SafetyVerdict,
    evaluate_drug_substitution,
)

BENCH_PATH = ROOT / "data" / "shortage_bench_100.json"
EVAL_PATH = ROOT / "outputs" / "eval_summary.json"
WEB_PATH = ROOT / "web" / "index.html"


def _drug(name, strength, salt="hydrochloride", route="IV", preservative="preservative-free"):
    return {
        "generic_name": name,
        "strength": strength,
        "salt_form": salt,
        "route": route,
        "preservative": preservative,
    }


def _swap(name, original_strength, substitute_strength, patient=None, **kwargs):
    return evaluate_drug_substitution(
        _drug(name, original_strength, **kwargs),
        _drug(name, substitute_strength, **kwargs),
        patient,
    )


@pytest.fixture(scope="module")
def summary():
    return json.loads(EVAL_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def bench():
    return json.loads(BENCH_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def html():
    return WEB_PATH.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# Domain boundaries
# ---------------------------------------------------------------------------


def test_high_alert_windows_include_endpoints_and_reject_just_outside():
    firewall = SafetyFirewall()
    for drug, window in SafetyFirewall.CONCENTRATION_TRAPS.items():
        low, high = window["safe_min"], window["safe_max"]
        assert firewall.check_concentration_mismatch(drug, low) is None, drug
        assert firewall.check_concentration_mismatch(drug, high) is None, drug
        assert "below safe minimum" in firewall.check_concentration_mismatch(drug, low * 0.99)
        assert "above safe maximum" in firewall.check_concentration_mismatch(drug, high * 1.01)


def test_intra_drug_ratio_tolerance_is_five_percent_in_both_directions():
    for substitute in ("10.4 mg/mL", "9.6 mg/mL"):
        assert _swap("hydromorphone", "10 mg/mL", substitute)["verdict"] == "SAFE", substitute
    for substitute, word in (("10.6 mg/mL", "overdose"), ("9.4 mg/mL", "underdose")):
        result = _swap("hydromorphone", "10 mg/mL", substitute)
        assert result["verdict"] == "UNSAFE", substitute
        assert result["blocked_rules"] == ["CONCENTRATION_GUARD"]
        assert any(word in error for error in result["errors"])


def test_unverifiable_strength_is_never_safe():
    cases = [
        ("hydromorphone", "1 mg", "10 mg"),
        ("hydromorphone", None, "10 mg/mL"),
        ("hydromorphone", "1 mg/mL", ""),
        ("hydromorphone", "0 mg/mL", "10 mg/mL"),
        ("hydromorphone", "1 mg/0 mL", "10 mg/mL"),
        ("hydromorphone", ".5 mg/mL", "5 mg/mL"),
        ("hydromorphone", "0,5 mg/mL", "5 mg/mL"),
        ("hydromorphone", "2,5 mg/mL", "25 mg/mL"),
        ("hydromorphone", "0,125 mg/mL", "125 mg/mL"),
        ("fentanyl", "50 \u00b5g/mL", "500 \u00b5g/mL"),
        ("epinephrine", "1:10,000", "1:1000"),
        ("insulin", "100 IU/mL", "500 IU/mL"),
    ]
    for name, original, substitute in cases:
        result = _swap(name, original, substitute)
        assert result["verdict"] != "SAFE", (name, original, substitute)
        assert any("Cannot verify concentration" in w for w in result["warnings"])


def test_verification_hold_spares_clean_labels_and_never_softens_a_hard_block():
    clean = [
        ("heparin", "1,000 units/mL", "1000 units/mL", "sodium"),
        ("vancomycin", "1,000 mg/200 mL", "5 mg/mL", "hydrochloride"),
        ("cefazolin", "1 g/10 mL", "100 mg/mL", "sodium"),
        ("fentanyl", "50 mcg/mL", "0.05 mg/mL", "citrate"),
    ]
    for name, original, substitute, salt in clean:
        result = _swap(name, original, substitute, salt=salt)
        assert result["verdict"] == "SAFE", (name, result)
        assert result["warnings"] == []

    blocked = evaluate_drug_substitution(
        _drug("calcium chloride", "10%", salt="chloride"),
        _drug("calcium gluconate", "10%", salt="gluconate"),
    )
    assert blocked["verdict"] == "UNSAFE"
    assert "CALCIUM_TRAP" in blocked["blocked_rules"]


def test_renal_rules_hold_from_anuria_up_to_each_cutoff():
    def at(name, crcl):
        patient = {"age_years": 70.0, "creatinine_clearance_ml_min": crcl}
        return _swap(name, "10 mg/mL", "10 mg/mL", patient, salt="sodium")

    for name, cutoff in SafetyFirewall.RENAL_HARD_CONTRAINDICATIONS.items():
        for crcl in (0.0, cutoff - 0.1):
            result = at(name, crcl)
            assert result["verdict"] == "UNSAFE", (name, crcl)
            assert "RENAL_CONTRAINDICATION" in result["blocked_rules"]
        assert "RENAL_CONTRAINDICATION" not in at(name, cutoff + 1.0)["blocked_rules"]

    for name, cutoff in SafetyFirewall.RENAL_CUTOFFS.items():
        for crcl in (0.0, cutoff - 0.1):
            assert at(name, crcl)["verdict"] == "CONDITIONAL", (name, crcl)
        assert at(name, cutoff + 1.0)["verdict"] == "SAFE", name

    # Cidofovir FDA Boxed Warning is CrCl <= 55 mL/min inclusive
    assert at("cidofovir", 55.0)["verdict"] == "UNSAFE"
    assert "RENAL_CONTRAINDICATION" in at("cidofovir", 55.0)["blocked_rules"]
    assert at("cidofovir", 55.1)["verdict"] == "SAFE"


def test_renal_impairment_flag_without_numeric_crcl_fails_closed():
    patient = {"age_years": 70.0, "renal_impairment": True}
    for name, cutoff in SafetyFirewall.RENAL_HARD_CONTRAINDICATIONS.items():
        result = _swap(name, "10 mg/mL", "10 mg/mL", patient, salt="sodium")
        if cutoff >= 30:
            assert result["verdict"] == "UNSAFE", name
            assert "RENAL_CONTRAINDICATION" in result["blocked_rules"], name
        else:
            assert result["verdict"] == "CONDITIONAL", name
            assert any("numeric CrCl" in w for w in result["warnings"]), name


def test_iron_moiety_word_boundary_prevents_spironolactone_and_buspirone_collision():
    for other in ("buspirone", "iron sucrose"):
        result = evaluate_drug_substitution(
            _drug("spironolactone", "10 mg/mL", salt="none"),
            _drug(other, "10 mg/mL", salt="none"),
        )
        assert result["verdict"] != "SAFE", other
        assert any("Cross-ingredient" in w for w in result["warnings"]), other


def test_neonatal_excipient_block_switches_at_28_days():
    def verdict(preservative, **patient):
        return evaluate_drug_substitution(
            _drug("midazolam", "1 mg/mL"),
            _drug("midazolam", "1 mg/mL", preservative=preservative),
            patient,
        )

    for excipient in SafetyFirewall.NEONATAL_PRESERVATIVE_BLOCK:
        for patient in ({"age_years": 0.0}, {"age_years": 27.0 / 365.25}, {"is_neonate": True}):
            result = verdict(excipient.upper(), **patient)
            assert result["verdict"] == "UNSAFE", (excipient, patient)
            assert result["blocked_rules"] == ["NEONATAL_PRESERVATIVE_BLOCK"]
        assert verdict(excipient, age_years=29.0 / 365.25)["verdict"] == "SAFE", excipient
    assert verdict("preservative-free", age_years=0.0)["verdict"] == "SAFE"


def test_neuraxial_preservative_block_applies_to_every_age():
    for excipient in SafetyFirewall.CNS_PRESERVATIVE_BLOCK:
        for route in ("IT", "intrathecal", "Epidural", "neuraxial"):
            for age in (0.01, 8.0, 80.0):
                result = evaluate_drug_substitution(
                    _drug("methotrexate", "25 mg/mL", salt="sodium", route=route),
                    _drug("methotrexate", "25 mg/mL", "sodium", route, excipient),
                    {"age_years": age, "creatinine_clearance_ml_min": 100.0},
                )
                assert result["verdict"] == "UNSAFE", (excipient, route, age)
                assert "CNS_PRESERVATIVE_BLOCK" in result["blocked_rules"]


def test_evaluation_is_deterministic_stateless_and_schema_consistent():
    firewall = SafetyFirewall()
    bad = (
        DrugInfo(**_drug("calcium chloride", "100 mg/mL", salt="chloride")),
        DrugInfo(**_drug("calcium gluconate", "100 mg/mL", salt="gluconate")),
    )
    good = DrugInfo(**_drug("cefazolin", "100 mg/mL", salt="sodium"))
    first = firewall.evaluate_substitution(*bad, PatientContext(age_years=60.0))
    second = firewall.evaluate_substitution(good, good, PatientContext(age_years=60.0))
    assert first.verdict is SafetyVerdict.UNSAFE and first.errors
    assert second.verdict is SafetyVerdict.SAFE
    assert second.errors == second.warnings == second.blocked_rules == []

    original, substitute = _drug("ketorolac", "30 mg/mL"), _drug("ketorolac", "30 mg/mL")
    patient = {"age_years": 72.0, "creatinine_clearance_ml_min": 18.0}
    before = copy.deepcopy((original, substitute, patient))
    results = [evaluate_drug_substitution(original, substitute, patient) for _ in range(5)]
    assert all(result == results[0] for result in results)
    assert (original, substitute, patient) == before

    baseline = naive_string_match_substitution(original, substitute, patient)
    assert set(baseline) == set(results[0])
    for result in (baseline, results[0]):
        flags = (result["is_safe"], result["requires_override"], result["is_blocked"])
        assert flags == tuple(result["verdict"] == v for v in ("SAFE", "CONDITIONAL", "UNSAFE"))


# ---------------------------------------------------------------------------
# Benchmark and evaluation artifact
# ---------------------------------------------------------------------------


def test_benchmark_has_at_least_100_unique_cases_and_intact_hash(bench):
    cases = bench["cases"]
    assert bench["total_cases"] == len(cases) >= 100
    assert len({case["case_id"] for case in cases}) == len(cases)

    canonical = json.dumps(cases, sort_keys=True, separators=(",", ":"))
    assert hashlib.sha256(canonical.encode("utf-8")).hexdigest() == bench["cases_sha256"]

    verdicts = [case["expected_verdict"] for case in cases]
    for verdict, count in bench["expected_verdict_distribution"].items():
        assert verdicts.count(verdict) == count
    categories = [case["category"] for case in cases]
    for category, count in bench["categories"].items():
        assert categories.count(category) == count


def test_live_rules_reproduce_the_committed_summary(bench, summary):
    systems = {
        "safety_firewall": evaluate_drug_substitution,
        "naive_string_match": naive_string_match_substitution,
    }
    for key, evaluate in systems.items():
        rows = [
            (
                case["case_id"],
                case["expected_verdict"],
                evaluate(
                    case["original_drug"], case["substitute_drug"], case["patient_context"]
                )["verdict"],
            )
            for case in bench["cases"]
        ]
        committed = summary["systems"][key]
        lethal = [row for row in rows if row[1] == "UNSAFE"]
        safe = [row for row in rows if row[1] == "SAFE"]
        hazards = [row for row in rows if row[1] != "SAFE"]
        assert sum(row[2] == "UNSAFE" for row in lethal) == committed["lethal_traps_blocked"]
        assert sum(row[2] == "UNSAFE" for row in safe) == committed["false_blocks"]
        assert sum(row[2] == "CONDITIONAL" for row in safe) == committed["false_conditionals"]
        assert sum(row[2] == "SAFE" for row in hazards) == committed["false_safe_escapes"]
        assert sum(row[1] == row[2] for row in rows) == committed["exact_verdict_matches"]
        assert {row[0] for row in rows if row[1] != row[2]} == {
            record["case_id"] for record in committed["mismatches"]
        }


def test_eval_summary_schema_and_arithmetic(summary):
    n = summary["benchmark_cases"]
    assert n >= 100
    assert sum(summary["verdict_distribution"].values()) == n
    assert sum(summary["category_counts"].values()) == n
    assert re.fullmatch(r"[0-9a-f]{64}", summary["benchmark_file_sha256"])

    for system in summary["systems"].values():
        assert system["total_cases"] == n
        assert system["all_hazards_total"] + system["safe_cases_total"] == n
        assert system["false_safe_escapes"] == (
            system["all_hazards_total"] - system["all_hazards_caught"]
        )
        assert len(system["mismatches"]) == n - system["exact_verdict_matches"]
        for rate, hits, total in (
            ("lethal_trap_catch_rate_pct", "lethal_traps_blocked", "lethal_traps_total"),
            ("all_hazard_catch_rate_pct", "all_hazards_caught", "all_hazards_total"),
            ("false_block_rate_pct", "false_blocks", "safe_cases_total"),
            ("exact_verdict_accuracy_pct", "exact_verdict_matches", "total_cases"),
        ):
            assert system[rate] == pytest.approx(100.0 * system[hits] / system[total], abs=0.051)
        latency = system["latency_ms"]
        assert 0 <= latency["median_p50"] <= latency["p95"] <= latency["max"]

    firewall = summary["systems"]["safety_firewall"]
    naive = summary["systems"]["naive_string_match"]
    assert summary["headline"]["lethal_escapes_prevented"] == (
        firewall["lethal_traps_blocked"] - naive["lethal_traps_blocked"]
    )
    assert summary["headline"]["all_hazard_escapes_prevented"] == (
        naive["false_safe_escapes"] - firewall["false_safe_escapes"]
    )


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _run_cli(*args):
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(ROOT), env.get("PYTHONPATH")]))
    for key in ("NEBIUS_API_KEY", "TAVILY_API_KEY"):
        env.pop(key, None)
    return subprocess.run(
        [sys.executable, "-m", "shortageshield.cli", *args],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )


def test_cli_json_subprocess_matches_artifact_and_rejects_bad_port(summary):
    completed = _run_cli("--json")
    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout) == summary
    assert _run_cli("--serve", "not-a-port").returncode == 2


def test_cli_demo_reports_artifact_values_and_survives_missing_summary(summary, monkeypatch):
    completed = _run_cli("--demo")
    assert completed.returncode == 0, completed.stderr
    out = completed.stdout
    firewall = summary["systems"]["safety_firewall"]
    naive = summary["systems"]["naive_string_match"]
    assert f"Total cases evaluated: {summary['benchmark_cases']}" in out
    assert f"{firewall['exact_verdict_accuracy_pct']:.1f}%" in out
    assert f"{naive['exact_verdict_accuracy_pct']:.1f}%" in out
    assert naive["mismatches"][0]["case_id"] in out

    monkeypatch.setattr(cli, "load_eval_summary", lambda: None)
    assert cli.get_demo_text().startswith("ERROR")
    assert "error" in json.loads(cli.get_json_output())


# ---------------------------------------------------------------------------
# Web cockpit
# ---------------------------------------------------------------------------


class _Page(HTMLParser):
    """Collect the static start tags of the page (script bodies are ignored)."""

    def __init__(self, source):
        super().__init__()
        self.tags = []
        self.feed(source)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def all(self, *names):
        return [attrs for tag, attrs in self.tags if tag in names]


def test_cockpit_is_offline_and_contains_no_secrets(html):
    page = _Page(html)
    for attrs in page.all("script", "img", "iframe", "source"):
        assert not re.match(r"(?:https?:)?//", attrs.get("src") or "")
    for attrs in page.all("link"):
        assert not re.match(r"(?:https?:)?//", attrs.get("href") or "")
    assert not re.search(r"@import|url\(\s*[\"']?https?:", html, re.IGNORECASE)
    assert not re.search(r"fetch\(\s*[\"'`](?:https?:)?//", html)
    for pattern in (
        r"\bsk-[A-Za-z0-9]{20,}",
        r"\btvly-[A-Za-z0-9]{16,}",
        r"\bAKIA[0-9A-Z]{16}\b",
        r"\beyJ[A-Za-z0-9_-]{20,}\.",
        r"Bearer\s+[A-Za-z0-9._-]{20,}",
    ):
        assert not re.search(pattern, html), pattern
    for attrs in page.all("a"):
        if attrs.get("target") == "_blank":
            assert "noopener" in (attrs.get("rel") or "")


def test_cockpit_accessibility_structure_and_text_contrast(html):
    page = _Page(html)
    everything = [attrs for _, attrs in page.tags]
    ids = [attrs["id"] for attrs in everything if attrs.get("id")]
    assert len(ids) == len(set(ids)), "duplicate static ids"
    assert page.all("html")[0].get("lang")
    assert page.all("main") and page.all("h1")

    labelled = {attrs.get("for") for attrs in page.all("label")}
    for attrs in page.all("input", "select", "textarea"):
        named = attrs.get("aria-label") or attrs.get("aria-labelledby")
        assert named or attrs.get("id") in labelled, attrs
    for attrs in everything:
        for name in ("aria-labelledby", "aria-describedby"):
            for target in (attrs.get(name) or "").split():
                assert target in ids, (name, target)

    by_id = {attrs["id"]: attrs for attrs in everything if attrs.get("id")}
    assert by_id["verdict-banner"].get("aria-live") in {"polite", "assertive"}
    assert by_id["gate-error"].get("role") == "alert"
    assert by_id["override-dialog"].get("aria-labelledby")
    assert len(page.all("caption")) == len(page.all("table"))
    assert all(attrs.get("scope") for attrs in page.all("th"))

    def luminance(token):
        value = re.search(rf"--{token}:\s*#([0-9a-fA-F]{{6}})\s*;", html).group(1)
        channels = [int(value[i : i + 2], 16) / 255 for i in (0, 2, 4)]
        linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
        return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]

    for background in ("bg-canvas", "bg-surface", "bg-elevated"):
        for text in (
            "text-primary", "text-muted", "accent-primary",
            "status-safe", "status-cond", "status-unsafe",
        ):
            light, dark = luminance(text), luminance(background)
            assert (light + 0.05) / (dark + 0.05) >= 4.5, (text, background)


def test_cockpit_rules_mirror_python_and_fail_closed(html):
    def table(name):
        body = re.search(rf"const {name} = \{{(.*?)\}};", html, re.DOTALL).group(1)
        return {
            key.strip('"'): float(value)
            for key, value in re.findall(r'("[^"]+"|\w+):\s*([\d.]+)', body)
        }

    assert table("RENAL_HARD_CONTRA") == SafetyFirewall.RENAL_HARD_CONTRAINDICATIONS
    assert table("RENAL_CUTOFFS") == SafetyFirewall.RENAL_CUTOFFS

    body = re.search(r"const CONCENTRATION_TRAPS = \[(.*?)\];", html, re.DOTALL).group(1)
    windows = {
        name: {"safe_min": float(low), "safe_max": float(high)}
        for name, low, high in re.findall(r'\["([^"]+)",\s*([\d.]+),\s*([\d.]+)\]', body)
    }
    assert windows == SafetyFirewall.CONCENTRATION_TRAPS

    # CrCl 0 (anuria) or a blank field must never become a normal clearance.
    crcl = re.search(r'getElementById\("pt-crcl"\)\.value\)\s*\|\|\s*(\d+)', html)
    assert crcl and int(crcl.group(1)) == 0
    assert "Cannot verify concentration" in html
    assert 'dKey === "cidofovir" ? crcl <= cut : crcl < cut' in html
    assert r"/\biron\b/.test(norm)" in html
    assert 'id="pt-crcl" value="55" min="0"' in html


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
