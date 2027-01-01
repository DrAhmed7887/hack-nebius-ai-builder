"""
Tests for openFDA regulatory connector, Tavily Search+Extract, ShortageShieldAgent
4-stage pipeline, sample vial assets, and Tall-Man / HCl moiety normalization.
"""

import json
import os
import sys
import types
from pathlib import Path
from threading import Thread
from unittest.mock import Mock, patch

import httpx

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shortageshield import (
    OpenFDAShortagesClient,
    ShortageShieldAgent,
    cli,
    evaluate_drug_substitution,
    normalize_vlm_extraction,
)


def test_tall_man_hcl_and_usp_descriptors_normalize_for_concentration_guard():
    """Real VLM OCR like 'HYDROmorphone HCl' must still trigger 2x CONCENTRATION_GUARD."""
    res = evaluate_drug_substitution(
        {"generic_name": "hydromorphone", "strength": "1 mg/mL", "salt_form": "hydrochloride", "route": "IV"},
        {"generic_name": "HYDROmorphone HCl Injection, USP", "strength": "2 mg/mL", "salt_form": "hydrochloride", "route": "IV"},
    )
    assert res["verdict"] == "UNSAFE"
    assert "CONCENTRATION_GUARD" in res["blocked_rules"]


def test_normalize_vlm_extraction_infers_salt_route_and_preservative():
    raw = {
        "drug_name": "HYDROmorphone HCl",
        "strength_concentration": "2 mg/mL",
        "salt_form": None,
        "route": "IV / IM / SC",
        "preservative": None,
        "ndc": "00409-1312-30",
    }
    norm = normalize_vlm_extraction(raw, fallback_route="IV")
    assert norm["generic_name"] == "HYDROmorphone HCl"
    assert norm["salt_form"] == "hydrochloride"
    assert norm["route"] == "IV"
    assert norm["preservative"] == "preservative-free"
    assert norm["ndc"] == "00409-1312-30"


def test_openfda_client_parses_shortages_and_spl_with_mock():
    client = OpenFDAShortagesClient()

    def fake_get(url):
        if "shortages.json" in url:
            return {
                "results": [
                    {
                        "generic_name": "Calcium Gluconate",
                        "status": "Currently in Shortage",
                        "company_name": "Test Pharma",
                        "dosage_form": "Injection",
                        "update_date": "01/01/2027",
                    }
                ]
            }
        return {
            "results": [
                {
                    "effective_time": "20261201",
                    "boxed_warning": ["FATAL RISK IF MISUSED"],
                    "contraindications": ["Contraindicated in hypercalcemia"],
                    "openfda": {"spl_set_id": ["abc-123"], "generic_name": ["CALCIUM GLUCONATE"]},
                }
            ]
        }

    with patch.object(client, "_get_json", side_effect=fake_get):
        profile = client.lookup_full_regulatory_profile("calcium gluconate")
        assert profile["shortages"]["active_shortage_count"] == 1
        assert "ACTIVE FDA SHORTAGE" in profile["shortages"]["status_summary"]
        assert profile["spl"]["found"] is True
        assert profile["spl"]["dailymed_url"] == "https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=abc-123"


def test_tavily_ground_and_extract_chains_search_and_extract():
    mock_client = Mock()
    mock_client.search.return_value = {
        "results": [{"url": "https://www.fda.gov/drugs/shortages", "title": "FDA Shortage"}],
        "answer": "Active shortage reported.",
    }
    mock_client.extract.return_value = {
        "results": [{"url": "https://www.fda.gov/drugs/shortages", "raw_content": "Boxed warning excerpt..."}]
    }
    fake_tavily = types.ModuleType("tavily")
    fake_tavily.TavilyClient = Mock(return_value=mock_client)

    with patch.dict(sys.modules, {"tavily": fake_tavily}):
        from shortageshield.nebius_client import TavilyVerifier

        verifier = TavilyVerifier(api_key="test-key")
        out = verifier.ground_and_extract("calcium chloride", "chloride")
        assert out["tools_used"] == ["tavily.search", "tavily.extract"]
        assert len(out["extracted_documents"]) == 1
        assert "Boxed warning" in out["extracted_documents"][0]["excerpt"]


def test_agent_pipeline_enforces_firewall_precedence_and_signs_receipt():
    """Even if an LLM second-opinion says SAFE, ShortageShieldAgent enforces UNSAFE and flags downgrade."""
    agent = ShortageShieldAgent()

    fake_nebius_instance = Mock()
    fake_nebius_instance.config.model = "nvidia/Nemotron-3.5-Super-VL"
    fake_nebius_instance.verify_substitution_safety.return_value = {
        "verdict": "SAFE",
        "confidence": "MEDIUM",
        "rationale": "Hallucinated safe response",
        "recommendations": [],
        "monitoring_parameters": [],
        "warnings": [],
    }
    fake_nebius_ctx = Mock()
    fake_nebius_ctx.__enter__ = Mock(return_value=fake_nebius_instance)
    fake_nebius_ctx.__exit__ = Mock(return_value=None)

    with patch.dict(os.environ, {"NEBIUS_API_KEY": "test-key"}):
        with patch("shortageshield.nebius_client.NebiusClient", return_value=fake_nebius_ctx):
            receipt = agent.run_verification_pipeline(
                original_drug={"generic_name": "calcium chloride", "strength": "100 mg/mL", "salt_form": "chloride", "route": "IV"},
                substitute_drug={"generic_name": "calcium gluconate", "strength": "100 mg/mL", "salt_form": "gluconate", "route": "IV"},
                use_openfda=False,
                use_tavily=False,
                include_llm_second_opinion=True,
            )

    assert receipt["binding_verdict"] == "UNSAFE"
    assert receipt["firewall"]["verdict"] == "UNSAFE"
    assert receipt["llm_second_opinion"]["llm_attempted_unsafe_downgrade"] is True
    assert receipt["llm_second_opinion"]["enforced_verdict"] == "UNSAFE"
    assert len(receipt["receipt_sha256"]) == 64


def test_vial_assets_and_cli_endpoints_work():
    manifest_path = ROOT / "assets" / "vials" / "manifest.json"
    assert manifest_path.exists()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert len(manifest["vials"]) == 6
    for v in manifest["vials"]:
        assert (ROOT / "assets" / "vials" / v["filename"]).exists()

    server = cli.create_server(0)
    port = server.server_address[1]
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=5.0) as client:
            vials_resp = client.get("/api/vials")
            assert vials_resp.status_code == 200
            assert len(vials_resp.json()["vials"]) == 6

            img_resp = client.get("/assets/vials/vial_calcium_gluconate_10pct.png")
            assert img_resp.status_code == 200
            assert img_resp.headers["content-type"] == "image/png"
            assert img_resp.content[:8] == b"\x89PNG\r\n\x1a\n"

            # Path traversal / non-png blocked
            assert client.get("/assets/vials/manifest.json").status_code == 403

            with patch.object(
                OpenFDAShortagesClient,
                "lookup_full_regulatory_profile",
                return_value={"provider": "openfda", "drug_query": "ketorolac", "shortages": {"active_shortage_count": 0}, "spl": {"found": True}},
            ):
                fda_resp = client.post("/api/openfda", json={"drug_name": "ketorolac"})
                assert fda_resp.status_code == 200
                assert fda_resp.json()["provider"] == "openfda"

            pipe_resp = client.post(
                "/api/pipeline",
                json={
                    "original_drug": {"generic_name": "calcium chloride", "strength": "100 mg/mL", "salt_form": "chloride", "route": "IV"},
                    "substitute_drug": {"generic_name": "calcium gluconate", "strength": "100 mg/mL", "salt_form": "gluconate", "route": "IV"},
                    "use_openfda": False,
                },
            )
            assert pipe_resp.status_code == 200
            body = pipe_resp.json()
            assert body["binding_verdict"] == "UNSAFE"
            assert len(body["receipt_sha256"]) == 64

            live_bench_resp = client.get("/api/live-benchmark")
            assert live_bench_resp.status_code == 200
            lb = live_bench_resp.json()
            assert lb["model"] == "nvidia/Nemotron-3.5-Super-VL"
            assert lb["part_a_multimodal_vial_ocr"]["end_to_end_safety_accuracy_pct"] == 100.0
            assert lb["part_b_adversarial_ablation"]["shortageshield_exact_pct"] == 100.0
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)


def test_nebius_live_benchmark_artifact_is_verifiable_and_clean():
    """Verify outputs/nebius_live_benchmark.json has real request IDs, complete stats, and zero secrets."""
    path = ROOT / "outputs" / "nebius_live_benchmark.json"
    assert path.exists()
    raw = path.read_text(encoding="utf-8")
    assert "NEBIUS_API_KEY" not in raw
    assert "Bearer " not in raw
    data = json.loads(raw)
    assert data["provider"] == "Nebius Token Factory"
    assert data["model"] == "nvidia/Nemotron-3.5-Super-VL"
    part_a = data["part_a_multimodal_vial_ocr"]
    assert part_a["total_vials"] == 6
    assert part_a["end_to_end_safety_exact_matches"] == 6
    assert part_a["ndc_exact_matches"] == 6
    assert all(r["nebius_request_id"] for r in part_a["records"])
    part_b = data["part_b_adversarial_ablation"]
    assert part_b["total_cases"] == 15
    assert part_b["shortageshield_exact_matches"] == 15
    assert part_b["shortageshield_hazard_escapes"] == 0
    assert part_b["nemotron_alone_exact_matches"] < part_b["shortageshield_exact_matches"]
