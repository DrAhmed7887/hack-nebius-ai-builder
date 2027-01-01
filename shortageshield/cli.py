"""
Command-line interface for ShortageShield: demo, JSON export, and HTTP server.

Supports:
  --demo   Print summary metrics from outputs/eval_summary.json + sample case output
  --json   Print JSON summary from outputs/eval_summary.json
  --serve PORT  Serve web/index.html at / plus GET /api/health and GET /api/eval
"""

import argparse
import json
import os
import sys
from http.server import HTTPServer, BaseHTTPRequestHandler
from threading import Thread


def load_eval_summary():
    """Load outputs/eval_summary.json, returning None if missing."""
    script_dir = os.path.dirname(os.path.abspath(__file__))
    repo_root = os.path.dirname(script_dir)
    summary_path = os.path.join(repo_root, "outputs", "eval_summary.json")
    if not os.path.exists(summary_path):
        return None
    with open(summary_path, "r", encoding="utf-8") as f:
        return json.load(f)


def get_demo_text():
    """Return human-readable demo summary + one sample case."""
    summary = load_eval_summary()
    if summary is None:
        return "ERROR: outputs/eval_summary.json not found"
    
    benchmark_name = summary.get("benchmark_name", "Unknown")
    benchmark_version = summary.get("benchmark_version", "Unknown")
    total_cases = summary.get("benchmark_cases", 0)
    verdict_dist = summary.get("verdict_distribution", {})
    unsafe_count = verdict_dist.get("UNSAFE", 0)
    conditional_count = verdict_dist.get("CONDITIONAL", 0)
    safe_count = verdict_dist.get("SAFE", 0)
    
    systems = summary.get("systems", {})
    sf = systems.get("safety_firewall", {})
    naive = systems.get("naive_string_match", {})
    
    sf_accuracy = sf.get("exact_verdict_accuracy_pct", 0.0)
    naive_accuracy = naive.get("exact_verdict_accuracy_pct", 0.0)
    
    sf_lat_ms = sf.get("latency_ms", {}).get("mean", 0.0)
    naive_lat_ms = naive.get("latency_ms", {}).get("mean", 0.0)
    
    lethal_escapes = summary.get("headline", {}).get(
        "lethal_escapes_prevented", sf.get("lethal_escapes_prevented", 0)
    )
    
    lines = [
        f"ShortageShield Benchmark Summary",
        f"=================================",
        f"Benchmark: {benchmark_name} v{benchmark_version}",
        f"Total cases evaluated: {total_cases}",
        "",
        f"Verdict distribution:",
        f"  UNSAFE:   {unsafe_count}",
        f"  CONDITIONAL: {conditional_count}",
        f"  SAFE:     {safe_count}",
        "",
        "System comparison:",
        f"  SafetyFirewall exact accuracy:    {sf_accuracy:.1f}%",
        f"  Naive baseline exact accuracy:    {naive_accuracy:.1f}%",
        f"  SafetyFirewall mean latency:      {sf_lat_ms:.4f} ms",
        f"  Naive baseline mean latency:      {naive_lat_ms:.4f} ms",
        f"  Lethal escapes prevented:         {lethal_escapes}",
        "",
        f"Sample case (first mismatch from naive baseline):",
    ]
    
    mismatches = naive.get("mismatches", [])
    if mismatches:
        case = mismatches[0]
        lines.extend([
            f"  Case ID: {case.get('case_id', 'N/A')}",
            f"  Category: {case.get('category', 'N/A')}",
            f"  Expected verdict: {case.get('expected_verdict', 'N/A')}",
            f"  Predicted verdict: {case.get('predicted_verdict', 'N/A')}",
            f"  Exact match: {case.get('exact_match', False)}",
            f"  Blocked rules: {case.get('blocked_rules', [])}",
            f"  Latency: {case.get('latency_ms', 0.0):.4f} ms",
        ])
    else:
        lines.append("  No mismatches found.")
    
    return "\n".join(lines)


def get_json_output():
    """Return the raw JSON summary as a string."""
    summary = load_eval_summary()
    if summary is None:
        return json.dumps({"error": "outputs/eval_summary.json not found"})
    return json.dumps(summary, indent=2)


class EvalHandler(BaseHTTPRequestHandler):
    """HTTP request handler serving index.html and /api/health, /api/eval."""
    
    # Class-level reference to eval_summary for access in handlers
    eval_summary = None
    
    def log_message(self, format_str, *args):
        """Suppress default logging."""
        pass
    
    def _send_json(self, data, status=200):
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    
    def _send_html(self, html_bytes, status=200):
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(html_bytes)))
        self.end_headers()
        self.wfile.write(html_bytes)
    
    def do_GET(self):
        script_dir = os.path.dirname(os.path.abspath(__file__))
        repo_root = os.path.dirname(script_dir)
        index_path = os.path.join(repo_root, "web", "index.html")
        
        if self.path == "/":
            if os.path.exists(index_path):
                with open(index_path, "rb") as f:
                    html = f.read()
                self._send_html(html)
            else:
                self._send_json({"error": "web/index.html not found"}, 404)
        
        elif self.path == "/api/health":
            self._send_json({"status": "ok"})
        
        elif self.path == "/api/eval":
            if EvalHandler.eval_summary is not None:
                self._send_json(EvalHandler.eval_summary)
            else:
                self._send_json({"error": "outputs/eval_summary.json not found"}, 404)
        
        else:
            self._send_json({"error": "Not found"}, 404)


def serve_on_port(port: int):
    """Start the HTTP server on the given port, blocking."""
    summary = load_eval_summary()
    EvalHandler.eval_summary = summary
    
    server = HTTPServer(("127.0.0.1", port), EvalHandler)
    print(f"ShortageShield demo server running on http://127.0.0.1:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.", flush=True)
        server.shutdown()


class ServeThread(Thread):
    """Background daemon thread to run the HTTP server."""
    
    def __init__(self, port: int):
        super().__init__()
        self.port = port
        self.daemon = True
        self._summary = load_eval_summary()
    
    def run(self):
        EvalHandler.eval_summary = self._summary
        server = HTTPServer(("127.0.0.1", self.port), EvalHandler)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


def main(argv=None):
    """CLI entrypoint. argv allows testing with custom arguments."""
    parser = argparse.ArgumentParser(
        prog="shortageshield",
        description="ShortageShield CLI: demo, JSON export, and HTTP server"
    )
    parser.add_argument("--demo", action="store_true", help="Print summary metrics and sample case")
    parser.add_argument("--json", action="store_true", help="Print JSON summary")
    parser.add_argument("--serve", type=int, metavar="PORT", help="Serve HTTP at http://127.0.0.1:PORT")
    
    args = parser.parse_args(argv)
    
    if args.demo:
        print(get_demo_text())
    elif args.json:
        print(get_json_output())
    elif args.serve is not None:
        serve_on_port(args.serve)
    else:
        parser.print_help()


if __name__ == "__main__":
    main(None)
