"""
Command-line interface for ShortageShield: demo, JSON export, live runtime checks, and HTTP server.

Supports:
  --demo                 Print summary metrics from outputs/eval_summary.json + sample case output
  --json                 Print JSON summary from outputs/eval_summary.json
  --serve PORT           Serve web/index.html + /assets/vials/* + REST APIs:
                         GET  /api/health, /api/capabilities, /api/eval, /api/vials, /api/live-benchmark
                         POST /api/evaluate, /api/extract-label, /api/grounding, /api/openfda, /api/pipeline
  --extract-label TEXT   Run live Nebius Nemotron 3.5 Super VL label extraction on text
  --ground DRUG          Run live Tavily Search + Extract authoritative FDA/DailyMed/ASHP grounding
  --openfda DRUG         Query live federal openFDA Drug Shortages + SPL API (zero API key)
"""

import argparse
import base64
import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from typing import Any, Dict, Optional

from shortageshield.agent import ShortageShieldAgent, compute_audit_receipt_sha256
from shortageshield.baseline import naive_string_match_substitution
from shortageshield.firewall import evaluate_drug_substitution
from shortageshield.regulatory import OpenFDAShortagesClient

MAX_JSON_BODY_BYTES = 1 * 1024 * 1024  # 1 MiB for standard JSON requests
MAX_IMAGE_BODY_BYTES = 10 * 1024 * 1024  # 10 MiB for base64 vial photo uploads
NEBIUS_DEFAULT_MODEL = "nvidia/Nemotron-3.5-Super-VL"
NEBIUS_DEFAULT_ENDPOINT = "https://api.tokenfactory.nebius.com/v1/chat/completions"


def _repo_root() -> str:
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_eval_summary() -> Optional[Dict[str, Any]]:
    """Load outputs/eval_summary.json, returning None if missing."""
    summary_path = os.path.join(_repo_root(), "outputs", "eval_summary.json")
    if not os.path.exists(summary_path):
        return None
    with open(summary_path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_live_benchmark() -> Optional[Dict[str, Any]]:
    """Load outputs/nebius_live_benchmark.json if present."""
    path = os.path.join(_repo_root(), "outputs", "nebius_live_benchmark.json")
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_vial_manifest() -> Dict[str, Any]:
    """Load assets/vials/manifest.json if present."""
    path = os.path.join(_repo_root(), "assets", "vials", "manifest.json")
    if not os.path.exists(path):
        return {"vials": []}
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def get_runtime_capabilities() -> Dict[str, Any]:
    """Report live Nebius Token Factory, Tavily, and openFDA runtime availability."""
    manifest = load_vial_manifest()
    return {
        "status": "ok",
        "nebius_configured": bool(os.getenv("NEBIUS_API_KEY")),
        "tavily_configured": bool(os.getenv("TAVILY_API_KEY")),
        "openfda_live": True,
        "sample_vials_count": len(manifest.get("vials", [])),
        "model": NEBIUS_DEFAULT_MODEL,
        "nebius_endpoint": NEBIUS_DEFAULT_ENDPOINT,
    }


def get_demo_text() -> str:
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
        "ShortageShield Benchmark Summary",
        "=================================",
        f"Benchmark: {benchmark_name} v{benchmark_version}",
        f"Total cases evaluated: {total_cases}",
        "",
        "Verdict distribution:",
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
        "Sample case (first mismatch from naive baseline):",
    ]

    mismatches = naive.get("mismatches", [])
    if mismatches:
        case = mismatches[0]
        lines.extend(
            [
                f"  Case ID: {case.get('case_id', 'N/A')}",
                f"  Category: {case.get('category', 'N/A')}",
                f"  Expected verdict: {case.get('expected_verdict', 'N/A')}",
                f"  Predicted verdict: {case.get('predicted_verdict', 'N/A')}",
                f"  Exact match: {case.get('exact_match', False)}",
                f"  Blocked rules: {case.get('blocked_rules', [])}",
                f"  Latency: {case.get('latency_ms', 0.0):.4f} ms",
            ]
        )
    else:
        lines.append("  No mismatches found.")

    return "\n".join(lines)


def get_json_output() -> str:
    """Return the raw JSON summary as a string."""
    summary = load_eval_summary()
    if summary is None:
        return json.dumps({"error": "outputs/eval_summary.json not found"})
    return json.dumps(summary, indent=2)


def _allowed_drug_fields(raw: Any) -> Dict[str, Any]:
    """Filter incoming drug payload to valid DrugInfo fields."""
    if not isinstance(raw, dict):
        raise ValueError("Drug payload must be a JSON object")
    allowed = {
        "generic_name",
        "brand_name",
        "strength",
        "volume",
        "salt_form",
        "route",
        "preservative",
        "ndc",
    }
    filtered = {k: v for k, v in raw.items() if k in allowed}
    if not filtered.get("generic_name"):
        raise ValueError("Drug payload requires non-empty 'generic_name'")
    return filtered


def _allowed_patient_fields(raw: Any) -> Optional[Dict[str, Any]]:
    """Filter incoming patient context payload to valid PatientContext fields."""
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ValueError("patient_context must be a JSON object or null")
    allowed = {
        "age_years",
        "weight_kg",
        "creatinine_clearance_ml_min",
        "is_neonate",
        "renal_impairment",
    }
    return {k: v for k, v in raw.items() if k in allowed}


def handle_evaluate_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Run authoritative Python SafetyFirewall + optional Nebius second opinion."""
    original_drug = _allowed_drug_fields(payload.get("original_drug"))
    substitute_drug = _allowed_drug_fields(payload.get("substitute_drug"))
    patient_context = _allowed_patient_fields(payload.get("patient_context"))

    firewall_result = evaluate_drug_substitution(
        original_drug, substitute_drug, patient_context
    )
    naive_result = naive_string_match_substitution(
        original_drug, substitute_drug, patient_context
    )

    response: Dict[str, Any] = {
        "firewall": firewall_result,
        "naive_baseline": naive_result,
        "receipt_sha256": compute_audit_receipt_sha256(
            {
                "original_drug": original_drug,
                "substitute_drug": substitute_drug,
                "patient_context": patient_context,
                "verdict": firewall_result["verdict"],
                "blocked_rules": firewall_result["blocked_rules"],
            }
        ),
    }

    if payload.get("include_llm_second_opinion"):
        if not os.getenv("NEBIUS_API_KEY"):
            response["llm_error"] = (
                "NEBIUS_API_KEY is not configured; deterministic SafetyFirewall verdict returned."
            )
        else:
            from shortageshield.nebius_client import NebiusClient, NebiusClientError

            try:
                with NebiusClient() as client:
                    assessment = client.verify_substitution_safety(
                        original_drug, substitute_drug, patient_context
                    )
                response["llm_second_opinion"] = {
                    "model": client.config.model,
                    "endpoint": f"{client.config.base_url}/chat/completions",
                    "assessment": assessment,
                    "firewall_precedence": (
                        "Deterministic SafetyFirewall verdict is final and cannot be downgraded by LLM output."
                    ),
                }
            except NebiusClientError as exc:
                response["llm_error"] = str(exc)

    return response


def handle_extract_label_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Call Nebius Token Factory (nvidia/Nemotron-3.5-Super-VL) to parse a vial photo or label text."""
    image_base64 = payload.get("image_base64")
    image_url = payload.get("image_url")
    text_description = payload.get("text_description")
    image_mime_type = payload.get("image_mime_type") or "image/jpeg"

    # Allow scanning any built-in sample vial PNG by sample_vial_id
    sample_vial_id = payload.get("sample_vial_id")
    if sample_vial_id and not image_base64:
        manifest = load_vial_manifest()
        match = next((v for v in manifest.get("vials", []) if v.get("id") == sample_vial_id), None)
        if not match:
            raise ValueError(f"Unknown sample_vial_id: {sample_vial_id!r}")
        vial_path = os.path.join(_repo_root(), "assets", "vials", match["filename"])
        with open(vial_path, "rb") as f:
            image_base64 = base64.b64encode(f.read()).decode("ascii")
        image_mime_type = "image/png"

    if not any([image_base64, image_url, text_description]):
        raise ValueError(
            "Provide at least one of 'image_base64', 'sample_vial_id', 'image_url', or 'text_description'"
        )

    from shortageshield.nebius_client import NebiusClient

    with NebiusClient() as client:
        extracted = client.extract_drug_label_info(
            image_base64=image_base64,
            image_url=image_url,
            text_description=text_description,
            image_mime_type=image_mime_type,
        )
        return {
            "provider": "nebius-token-factory",
            "model": client.config.model,
            "endpoint": f"{client.config.base_url}/chat/completions",
            "extracted": extracted,
        }


def handle_grounding_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Call TavilyVerifier (Search + Extract) to fetch live FDA/DailyMed/ASHP shortage citations."""
    drug_name = (payload.get("drug_name") or "").strip()
    salt_form = payload.get("salt_form")
    if not drug_name:
        raise ValueError("Provide a non-empty 'drug_name'")

    from shortageshield.nebius_client import TavilyVerifier

    verifier = TavilyVerifier()
    if hasattr(verifier, "ground_and_extract"):
        result = verifier.ground_and_extract(drug_name=drug_name, salt_form=salt_form)
    else:
        result = verifier.search_drug_shortage_info(drug_name=drug_name, salt_form=salt_form)
    return {
        "provider": "tavily",
        "domains": getattr(
            TavilyVerifier,
            "AUTHORITATIVE_DOMAINS",
            ["fda.gov", "ashp.org", "dailymed.nlm.nih.gov", "accessdata.fda.gov"],
        ),
        **result,
    }


def handle_openfda_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Query live federal openFDA Drug Shortages + SPL API (zero API key required)."""
    drug_name = (payload.get("drug_name") or "").strip()
    if not drug_name:
        raise ValueError("Provide a non-empty 'drug_name'")
    client = OpenFDAShortagesClient(timeout=10.0)
    return client.lookup_full_regulatory_profile(drug_name)


def handle_pipeline_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Run the unified 4-stage ShortageShieldAgent verification pipeline."""
    original_drug = _allowed_drug_fields(payload.get("original_drug"))
    patient_context = _allowed_patient_fields(payload.get("patient_context"))
    substitute_drug = (
        _allowed_drug_fields(payload["substitute_drug"])
        if payload.get("substitute_drug")
        else None
    )

    image_b64 = payload.get("substitute_image_base64")
    image_mime = payload.get("substitute_image_mime_type") or "image/png"
    sample_vial_id = payload.get("sample_vial_id")
    if sample_vial_id and not image_b64:
        manifest = load_vial_manifest()
        match = next((v for v in manifest.get("vials", []) if v.get("id") == sample_vial_id), None)
        if not match:
            raise ValueError(f"Unknown sample_vial_id: {sample_vial_id!r}")
        vial_path = os.path.join(_repo_root(), "assets", "vials", match["filename"])
        with open(vial_path, "rb") as f:
            image_b64 = base64.b64encode(f.read()).decode("ascii")
        image_mime = "image/png"

    agent = ShortageShieldAgent()
    return agent.run_verification_pipeline(
        original_drug=original_drug,
        substitute_drug=substitute_drug,
        patient_context=patient_context,
        substitute_image_base64=image_b64,
        substitute_image_mime_type=image_mime,
        substitute_label_text=payload.get("substitute_label_text"),
        use_openfda=bool(payload.get("use_openfda", True)),
        use_tavily=bool(payload.get("use_tavily", False)),
        include_llm_second_opinion=bool(payload.get("include_llm_second_opinion", False)),
    )


class EvalHandler(BaseHTTPRequestHandler):
    """HTTP request handler serving web/index.html, sample vial PNGs, and ShortageShield REST APIs."""

    eval_summary: Optional[Dict[str, Any]] = None

    def log_message(self, format_str: str, *args: Any) -> None:
        """Suppress default request logging."""
        pass

    def _send_json(self, data: Dict[str, Any], status: int = 200) -> None:
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_bytes(self, data: bytes, content_type: str, status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _read_json_body(self, max_bytes: int) -> Dict[str, Any]:
        length_header = self.headers.get("Content-Length")
        if not length_header:
            raise ValueError("Missing Content-Length header")
        try:
            length = int(length_header)
        except ValueError as exc:
            raise ValueError("Invalid Content-Length header") from exc
        if length < 0 or length > max_bytes:
            raise OverflowError(f"Request body exceeds {max_bytes} byte limit")
        raw = self.rfile.read(length)
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"Invalid JSON payload: {exc}") from exc
        if not isinstance(parsed, dict):
            raise ValueError("JSON body must be an object")
        return parsed

    def do_GET(self) -> None:
        repo_root = _repo_root()
        index_path = os.path.join(repo_root, "web", "index.html")
        path = self.path.split("?", 1)[0]

        if path in {"/", "/index.html", "/web/index.html"}:
            if os.path.exists(index_path):
                with open(index_path, "rb") as f:
                    self._send_bytes(f.read(), "text/html; charset=utf-8")
            else:
                self._send_json({"error": "web/index.html not found"}, 404)

        elif path == "/api/health":
            self._send_json({"status": "ok"})

        elif path == "/api/capabilities":
            self._send_json(get_runtime_capabilities())

        elif path == "/api/vials":
            self._send_json(load_vial_manifest())

        elif path == "/api/live-benchmark":
            live_bench = load_live_benchmark()
            if live_bench is not None:
                self._send_json(live_bench)
            else:
                self._send_json({"error": "outputs/nebius_live_benchmark.json not found"}, 404)

        elif path == "/api/eval":
            summary = EvalHandler.eval_summary
            if summary is None:
                summary = load_eval_summary()
                EvalHandler.eval_summary = summary
            if summary is not None:
                self._send_json(summary)
            else:
                self._send_json({"error": "outputs/eval_summary.json not found"}, 404)

        elif path.startswith("/assets/vials/"):
            fname = os.path.basename(path)
            if not fname.endswith(".png"):
                self._send_json({"error": "Forbidden asset type"}, 403)
                return
            full_path = os.path.join(repo_root, "assets", "vials", fname)
            if os.path.isfile(full_path):
                with open(full_path, "rb") as f:
                    self._send_bytes(f.read(), "image/png")
            else:
                self._send_json({"error": "Vial asset not found"}, 404)

        else:
            self._send_json({"error": "Not found"}, 404)

    def do_POST(self) -> None:
        path = self.path.split("?", 1)[0]

        if path == "/api/evaluate":
            try:
                payload = self._read_json_body(MAX_JSON_BODY_BYTES)
                self._send_json(handle_evaluate_payload(payload), 200)
            except OverflowError as exc:
                self._send_json({"error": str(exc)}, 413)
            except ValueError as exc:
                self._send_json({"error": str(exc)}, 400)
            except Exception as exc:
                self._send_json({"error": f"Evaluation error: {exc}"}, 500)
            return

        if path == "/api/openfda":
            try:
                payload = self._read_json_body(MAX_JSON_BODY_BYTES)
                self._send_json(handle_openfda_payload(payload), 200)
            except OverflowError as exc:
                self._send_json({"error": str(exc)}, 413)
            except ValueError as exc:
                self._send_json({"error": str(exc)}, 400)
            except Exception as exc:
                self._send_json({"error": f"openFDA lookup failed: {exc}"}, 502)
            return

        if path == "/api/pipeline":
            try:
                payload = self._read_json_body(MAX_IMAGE_BODY_BYTES)
                if (payload.get("substitute_image_base64") or payload.get("sample_vial_id") or payload.get("substitute_label_text")) and not os.getenv("NEBIUS_API_KEY"):
                    self._send_json(
                        {"error": "NEBIUS_API_KEY is required for multimodal Nemotron 3.5 Super VL extraction."},
                        503,
                    )
                    return
                self._send_json(handle_pipeline_payload(payload), 200)
            except OverflowError as exc:
                self._send_json({"error": str(exc)}, 413)
            except ValueError as exc:
                self._send_json({"error": str(exc)}, 400)
            except Exception as exc:
                self._send_json({"error": f"Pipeline failed: {exc}"}, 502)
            return

        if path == "/api/extract-label":
            if not os.getenv("NEBIUS_API_KEY"):
                self._send_json(
                    {
                        "error": (
                            "NEBIUS_API_KEY is not set in the server environment. "
                            "Export NEBIUS_API_KEY and restart shortageshield.cli --serve to enable live "
                            "nvidia/Nemotron-3.5-Super-VL vial extraction."
                        )
                    },
                    503,
                )
                return
            try:
                payload = self._read_json_body(MAX_IMAGE_BODY_BYTES)
                self._send_json(handle_extract_label_payload(payload), 200)
            except OverflowError as exc:
                self._send_json({"error": str(exc)}, 413)
            except ValueError as exc:
                self._send_json({"error": str(exc)}, 400)
            except Exception as exc:
                self._send_json({"error": f"Nebius extraction failed: {exc}"}, 502)
            return

        if path == "/api/grounding":
            if not os.getenv("TAVILY_API_KEY"):
                self._send_json(
                    {
                        "error": (
                            "TAVILY_API_KEY is not set in the server environment. "
                            "Export TAVILY_API_KEY and restart shortageshield.cli --serve to enable live "
                            "Tavily FDA/DailyMed/ASHP grounding."
                        )
                    },
                    503,
                )
                return
            try:
                payload = self._read_json_body(MAX_JSON_BODY_BYTES)
                self._send_json(handle_grounding_payload(payload), 200)
            except OverflowError as exc:
                self._send_json({"error": str(exc)}, 413)
            except ValueError as exc:
                self._send_json({"error": str(exc)}, 400)
            except Exception as exc:
                self._send_json({"error": f"Tavily grounding failed: {exc}"}, 502)
            return

        self._send_json({"error": "Not found"}, 404)


def create_server(port: int) -> HTTPServer:
    """Create a configured ShortageShield HTTPServer bound to localhost."""
    EvalHandler.eval_summary = load_eval_summary()
    return HTTPServer(("127.0.0.1", port), EvalHandler)


def serve_on_port(port: int) -> None:
    """Start the HTTP server on the given port, blocking."""
    server = create_server(port)
    caps = get_runtime_capabilities()
    actual_port = server.server_address[1]
    print(f"ShortageShield cockpit running on http://127.0.0.1:{actual_port}", flush=True)
    print(
        f"Live integrations: openFDA=LIVE | "
        f"Nebius Nemotron VL={'ENABLED' if caps['nebius_configured'] else 'offline (set NEBIUS_API_KEY)'} | "
        f"Tavily={'ENABLED' if caps['tavily_configured'] else 'offline (set TAVILY_API_KEY)'}",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.", flush=True)
        server.shutdown()
    finally:
        server.server_close()


class ServeThread(Thread):
    """Background daemon thread to run the HTTP server."""

    def __init__(self, port: int):
        super().__init__()
        self.port = port
        self.daemon = True
        self.server: Optional[HTTPServer] = None

    def run(self) -> None:
        self.server = create_server(self.port)
        try:
            self.server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            self.server.server_close()


def main(argv: Optional[list] = None) -> None:
    """CLI entrypoint. argv allows testing with custom arguments."""
    parser = argparse.ArgumentParser(
        prog="shortageshield",
        description="ShortageShield CLI: demo, JSON export, live Nebius/Tavily/openFDA checks, and HTTP server",
    )
    parser.add_argument("--demo", action="store_true", help="Print summary metrics and sample case")
    parser.add_argument("--json", action="store_true", help="Print JSON summary")
    parser.add_argument("--serve", type=int, metavar="PORT", help="Serve HTTP cockpit and APIs at http://127.0.0.1:PORT")
    parser.add_argument(
        "--extract-label",
        type=str,
        metavar="TEXT",
        help="Run live nvidia/Nemotron-3.5-Super-VL extraction on a vial label string (requires NEBIUS_API_KEY)",
    )
    parser.add_argument(
        "--ground",
        type=str,
        metavar="DRUG",
        help="Run live Tavily Search+Extract FDA/DailyMed/ASHP shortage search (requires TAVILY_API_KEY)",
    )
    parser.add_argument(
        "--openfda",
        type=str,
        metavar="DRUG",
        help="Query live federal openFDA Drug Shortages + SPL API (zero API key required)",
    )

    args = parser.parse_args(argv)

    if args.demo:
        print(get_demo_text())
    elif args.json:
        print(get_json_output())
    elif args.extract_label:
        result = handle_extract_label_payload({"text_description": args.extract_label})
        print(json.dumps(result, indent=2))
    elif args.ground:
        result = handle_grounding_payload({"drug_name": args.ground})
        print(json.dumps(result, indent=2))
    elif args.openfda:
        result = handle_openfda_payload({"drug_name": args.openfda})
        print(json.dumps(result, indent=2))
    elif args.serve is not None:
        serve_on_port(args.serve)
    else:
        parser.print_help()


if __name__ == "__main__":
    main(None)
