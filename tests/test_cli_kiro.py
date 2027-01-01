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
