"""
Tests for shortageshield.cli with background HTTP daemon.

Tests cover:
  - --demo prints summary metrics + sample case
  - --json prints JSON summary
  - /api/health endpoint returns {"status": "ok"}
  - /api/eval endpoint returns full eval_summary.json content
"""

import json
import os
import sys
import tempfile
from threading import Thread
from http.server import HTTPServer, BaseHTTPRequestHandler
from unittest.mock import Mock, patch

import pytest
import httpx

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shortageshield import cli


def test_demo_prints_metrics_and_sample_case(capsys):
    """--demo prints summary metrics and a sample case."""
    cli.main(["--demo"])
    captured = capsys.readouterr()
    out = captured.out
    
    assert "ShortageShield Benchmark Summary" in out
    assert "Total cases evaluated:" in out
    assert "SafetyFirewall exact accuracy:" in out
    assert "Naive baseline exact accuracy:" in out
    assert "Sample case" in out


def test_json_prints_full_summary(capsys):
    """--json prints valid JSON with all required fields."""
    cli.main(["--json"])
    captured = capsys.readouterr()
    out = captured.out
    
    data = json.loads(out)
    assert "benchmark_name" in data
    assert "benchmark_version" in data
    assert "benchmark_cases" in data
    assert "systems" in data
    assert "safety_firewall" in data["systems"]
    assert "naive_string_match" in data["systems"]


class HealthEvalHandler(BaseHTTPRequestHandler):
    """Handler for pytest background server that loads eval_summary dynamically."""
    
    def log_message(self, format_str, *args):
        pass
    
    def _send_json(self, data, status=200):
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    
    def do_GET(self):
        if self.path == "/api/health":
            self._send_json({"status": "ok"})
        elif self.path == "/api/eval":
            summary = cli.load_eval_summary()
            if summary is not None:
                self._send_json(summary)
            else:
                self._send_json({"error": "not found"}, 404)
        else:
            self._send_json({"error": "not found"}, 404)


def start_server_on_ephemeral_port() -> tuple[Thread, int, str]:
    """Start HTTP server on an ephemeral port (0) and return (Thread, port, base_url)."""
    server = HTTPServer(("127.0.0.1", 0), HealthEvalHandler)
    port = server.server_address[1]
    base_url = f"http://127.0.0.1:{port}"
    
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    
    return thread, port, base_url


def test_api_health_on_background_server():
    """GET /api/health returns {"status": "ok"} from background daemon thread."""
    thread, port, base_url = start_server_on_ephemeral_port()
    
    try:
        with httpx.Client(base_url=base_url, timeout=5.0) as client:
            resp = client.get("/api/health")
            assert resp.status_code == 200
            assert resp.json() == {"status": "ok"}
    finally:
        thread.join(timeout=2.0)


def test_api_eval_returns_full_summary_on_background_server():
    """GET /api/eval returns full eval_summary.json from background daemon thread."""
    thread, port, base_url = start_server_on_ephemeral_port()
    
    try:
        with httpx.Client(base_url=base_url, timeout=5.0) as client:
            resp = client.get("/api/eval")
            assert resp.status_code == 200
            data = resp.json()
            
            assert "benchmark_name" in data
            assert "systems" in data
            assert "safety_firewall" in data["systems"]
            
            sf = data["systems"]["safety_firewall"]
            assert "exact_verdict_accuracy_pct" in sf
            assert sf["exact_verdict_accuracy_pct"] == 100.0
    finally:
        thread.join(timeout=2.0)


def _start_real_cli_server():
    """Start the real cli.EvalHandler server on an ephemeral port."""
    server = cli.create_server(0)
    port = server.server_address[1]
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread, f"http://127.0.0.1:{port}"


def test_real_cli_server_get_routes_and_post_evaluate():
    """Real cli.EvalHandler serves cockpit HTML, /api/capabilities, and POST /api/evaluate."""
    server, thread, base_url = _start_real_cli_server()
    try:
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("NEBIUS_API_KEY", None)
            os.environ.pop("TAVILY_API_KEY", None)
            with httpx.Client(base_url=base_url, timeout=5.0) as client:
                root_resp = client.get("/")
                assert root_resp.status_code == 200
                assert "ShortageShield" in root_resp.text

                caps_resp = client.get("/api/capabilities")
                assert caps_resp.status_code == 200
                caps = caps_resp.json()
                assert caps["status"] == "ok"
                assert caps["model"] == "nvidia/Nemotron-3.5-Super-VL"
                assert caps["nebius_configured"] is False
                assert caps["tavily_configured"] is False

                eval_resp = client.post(
                    "/api/evaluate",
                    json={
                        "original_drug": {
                            "generic_name": "calcium chloride",
                            "strength": "100 mg/mL",
                            "salt_form": "chloride",
                            "route": "IV",
                        },
                        "substitute_drug": {
                            "generic_name": "calcium gluconate",
                            "strength": "100 mg/mL",
                            "salt_form": "gluconate",
                            "route": "IV",
                        },
                    },
                )
                assert eval_resp.status_code == 200
                body = eval_resp.json()
                assert body["firewall"]["verdict"] == "UNSAFE"
                assert "CALCIUM_TRAP" in body["firewall"]["blocked_rules"]
                assert body["naive_baseline"]["verdict"] == "SAFE"

                bad_resp = client.post("/api/evaluate", json={"original_drug": {}})
                assert bad_resp.status_code == 400

                # Missing API keys return clean 503 guidance
                assert client.post("/api/extract-label", json={"text_description": "test"}).status_code == 503
                assert client.post("/api/grounding", json={"drug_name": "norepinephrine"}).status_code == 503
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)


def test_real_cli_server_live_extract_and_grounding_mocks():
    """POST /api/extract-label and POST /api/grounding wire NebiusClient and TavilyVerifier."""
    server, thread, base_url = _start_real_cli_server()
    try:
        fake_nebius_instance = Mock()
        fake_nebius_instance.config.model = "nvidia/Nemotron-3.5-Super-VL"
        fake_nebius_instance.extract_drug_label_info.return_value = {
            "drug_name": "calcium gluconate",
            "strength_concentration": "100 mg/mL",
            "salt_form": "gluconate",
            "route": "IV",
            "preservative": None,
        }
        fake_nebius_ctx = Mock()
        fake_nebius_ctx.__enter__ = Mock(return_value=fake_nebius_instance)
        fake_nebius_ctx.__exit__ = Mock(return_value=None)

        fake_tavily_payload = {
            "query": "FDA drug shortage calcium gluconate",
            "has_shortage_info": True,
            "results": [{"url": "https://www.fda.gov/drugs/shortages", "title": "FDA Shortage"}],
            "answer": "Calcium gluconate shortage active.",
            "citations": ["https://www.fda.gov/drugs/shortages"],
            "tools_used": ["tavily.search", "tavily.extract"],
            "extracted_documents": [],
        }
        fake_tavily_instance = Mock()
        fake_tavily_instance.search_drug_shortage_info.return_value = fake_tavily_payload
        fake_tavily_instance.ground_and_extract.return_value = fake_tavily_payload

        with patch.dict(os.environ, {"NEBIUS_API_KEY": "test-nebius", "TAVILY_API_KEY": "test-tavily"}):
            with patch("shortageshield.nebius_client.NebiusClient", return_value=fake_nebius_ctx):
                with patch("shortageshield.nebius_client.TavilyVerifier", return_value=fake_tavily_instance) as mock_tv:
                    mock_tv.AUTHORITATIVE_DOMAINS = ["fda.gov", "ashp.org", "dailymed.nlm.nih.gov"]
                    with httpx.Client(base_url=base_url, timeout=5.0) as client:
                        ext_resp = client.post(
                            "/api/extract-label",
                            json={"text_description": "Calcium gluconate 100 mg/mL IV"},
                        )
                        assert ext_resp.status_code == 200
                        ext_body = ext_resp.json()
                        assert ext_body["model"] == "nvidia/Nemotron-3.5-Super-VL"
                        assert ext_body["extracted"]["drug_name"] == "calcium gluconate"

                        g_resp = client.post(
                            "/api/grounding",
                            json={"drug_name": "calcium gluconate", "salt_form": "gluconate"},
                        )
                        assert g_resp.status_code == 200
                        g_body = g_resp.json()
                        assert g_body["provider"] == "tavily"
                        assert g_body["has_shortage_info"] is True
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)
