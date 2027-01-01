"""
ShortageShieldAgent: End-to-End 4-Stage Hospital Drug-Shortage Verification Pipeline.

Stage 1 (Perception):       NVIDIA Nemotron 3.5 Super VL on Nebius Token Factory
                            parses vial label photos or shortage bulletins into strict JSON.
Stage 2 (Grounding):        Live federal openFDA Drug Shortages + SPL API (zero key)
                            and Tavily Search + Extract (fda.gov, dailymed, ashp.org).
Stage 3 (Deterministic):    Zero-LLM SafetyFirewall (<0.05 ms) computes binding verdict
                            (SAFE / CONDITIONAL / UNSAFE) — cannot be downgraded by LLMs.
Stage 4 (Audit & Receipt):  Optional Nemotron clinical second-opinion with explicit
                            disagreement detection + SHA-256 tamper-evident receipt.
"""

import hashlib
import json
import os
import re
import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from shortageshield.baseline import naive_string_match_substitution
from shortageshield.firewall import evaluate_drug_substitution
from shortageshield.regulatory import OpenFDAShortagesClient


def normalize_vlm_extraction(
    extracted: Dict[str, Any],
    fallback_route: Optional[str] = None,
) -> Dict[str, Any]:
    """Normalize raw Nemotron 3.5 Super VL JSON output into SafetyFirewall DrugInfo schema."""
    raw_name = (
        extracted.get("generic_name")
        or extracted.get("drug_name")
        or ""
    ).strip()
    raw_strength = (
        extracted.get("strength")
        or extracted.get("strength_concentration")
        or ""
    )
    if isinstance(raw_strength, (int, float)):
        raw_strength = str(raw_strength)
    raw_strength = raw_strength.strip()

    raw_salt = (extracted.get("salt_form") or "").strip()
    # Infer common salts from full drug name if VLM returned salt_form=null
    if not raw_salt and raw_name:
        low_name = raw_name.lower()
        for salt_kw in (
            "chloride",
            "gluconate",
            "bitartrate",
            "hydrochloride",
            "sulfate",
            "succinate",
            "acetate",
            "liposomal",
            "deoxycholate",
            "benzathine",
            "procaine",
            "sodium",
            "potassium",
            "tromethamine",
            "citrate",
            "base",
        ):
            if re.search(rf"\b{salt_kw}\b", low_name):
                raw_salt = salt_kw
                break

    raw_route = (extracted.get("route") or fallback_route or "").strip()
    # Normalize compound routes like "IV / IM / SC" to the primary parenteral route matching fallback if present
    if raw_route and "/" in raw_route:
        tokens = [t.strip().upper() for t in re.split(r"[/,;]+", raw_route) if t.strip()]
        fb = (fallback_route or "").strip().upper()
        if fb and fb in tokens:
            raw_route = fb
        elif tokens:
            raw_route = tokens[0]
    elif raw_route:
        # Handle phrases like "For Intravenous (IV) Infusion Only"
        up = raw_route.upper()
        for code, pat in (
            ("IT", r"\b(?:INTRATHECAL|IT)\b"),
            ("IV", r"\b(?:INTRAVENOUS|IV)\b"),
            ("IM", r"\b(?:INTRAMUSCULAR|IM)\b"),
            ("SC", r"\b(?:SUBCUTANEOUS|SC|SQ)\b"),
            ("PO", r"\b(?:ORAL|PO)\b"),
        ):
            if re.search(pat, up):
                raw_route = code
                break

    raw_preserv = extracted.get("preservative")
    if not raw_preserv or str(raw_preserv).strip().lower() in {"null", "none", "n/a"}:
        preservative = "preservative-free"
    else:
        preservative = str(raw_preserv).strip()

    # If label explicitly contains "hcl" in drug_name, normalize salt_form
    if not raw_salt and re.search(r"\bhcl\b", raw_name.lower()):
        raw_salt = "hydrochloride"

    # Extract concise primary concentration token if parenthetical double-form exists,
    # e.g. "1,000 mg / 10 mL (100 mg/mL)" -> parse_concentration handles the first match accurately
    return {
        "generic_name": raw_name or "unknown",
        "brand_name": extracted.get("brand_name") or raw_name or None,
        "strength": raw_strength or None,
        "volume": extracted.get("volume") or None,
        "salt_form": raw_salt or None,
        "route": raw_route or None,
        "preservative": preservative,
        "ndc": extracted.get("ndc") or None,
    }


def compute_audit_receipt_sha256(record: Dict[str, Any]) -> str:
    """Compute canonical SHA-256 tamper-evident digest for a pharmacy verification record."""
    canonical = json.dumps(record, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class ShortageShieldAgent:
    """Orchestrates multimodal VLM intake, live FDA/Tavily grounding, and deterministic veto."""

    def __init__(self, openfda_timeout: float = 8.0) -> None:
        self.openfda = OpenFDAShortagesClient(timeout=openfda_timeout)

    def run_verification_pipeline(
        self,
        original_drug: Dict[str, Any],
        substitute_drug: Optional[Dict[str, Any]] = None,
        patient_context: Optional[Dict[str, Any]] = None,
        substitute_image_base64: Optional[str] = None,
        substitute_image_mime_type: str = "image/png",
        substitute_label_text: Optional[str] = None,
        use_openfda: bool = True,
        use_tavily: bool = False,
        include_llm_second_opinion: bool = False,
    ) -> Dict[str, Any]:
        """Run all four clinical verification stages and return a SHA-256 signed receipt."""
        t_start = time.perf_counter()
        stage_trace = []

        # Stage 1: Multimodal Vial Label Perception via Nebius Token Factory
        perception_meta: Dict[str, Any] = {"mode": "structured_input"}
        resolved_substitute = dict(substitute_drug) if substitute_drug else None

        if substitute_image_base64 or substitute_label_text:
            t1 = time.perf_counter()
            from shortageshield.nebius_client import NebiusClient

            with NebiusClient() as client:
                vlm_out = client.extract_drug_label_info_with_meta(
                    image_base64=substitute_image_base64,
                    text_description=substitute_label_text,
                    image_mime_type=substitute_image_mime_type,
                )
            resolved_substitute = normalize_vlm_extraction(
                vlm_out["extracted"],
                fallback_route=original_drug.get("route"),
            )
            perception_meta = {
                "mode": "nebius_nemotron_vl",
                "provider": "nebius-token-factory",
                "model": vlm_out["model"],
                "endpoint": vlm_out["endpoint"],
                "request_id": vlm_out["request_id"],
                "usage": vlm_out["usage"],
                "latency_ms": round((time.perf_counter() - t1) * 1000.0, 1),
                "raw_extracted": vlm_out["extracted"],
            }
            stage_trace.append("1.perception:nebius_nemotron_vl")
        else:
            stage_trace.append("1.perception:structured_input")

        if not resolved_substitute:
            raise ValueError("Provide either 'substitute_drug' or a vial label image/text")

        # Stage 2: Live Regulatory Grounding (openFDA + optional Tavily Search & Extract)
        grounding: Dict[str, Any] = {}
        if use_openfda:
            t2 = time.perf_counter()
            grounding["openfda"] = self.openfda.lookup_full_regulatory_profile(
                original_drug.get("generic_name") or resolved_substitute.get("generic_name") or ""
            )
            grounding["openfda_latency_ms"] = round((time.perf_counter() - t2) * 1000.0, 1)
            stage_trace.append("2a.grounding:openfda_live")

        if use_tavily and os.getenv("TAVILY_API_KEY"):
            t2b = time.perf_counter()
            from shortageshield.nebius_client import TavilyVerifier

            try:
                verifier = TavilyVerifier()
                grounding["tavily"] = verifier.ground_and_extract(
                    drug_name=resolved_substitute.get("generic_name") or "",
                    salt_form=resolved_substitute.get("salt_form"),
                )
                grounding["tavily_latency_ms"] = round((time.perf_counter() - t2b) * 1000.0, 1)
                stage_trace.append("2b.grounding:tavily_search_extract")
            except Exception as exc:
                grounding["tavily_error"] = str(exc)

        # Stage 3: Zero-LLM Deterministic SafetyFirewall Veto
        t3 = time.perf_counter()
        firewall_result = evaluate_drug_substitution(
            original_drug, resolved_substitute, patient_context
        )
        fw_latency_ms = round((time.perf_counter() - t3) * 1000.0, 4)
        naive_result = naive_string_match_substitution(
            original_drug, resolved_substitute, patient_context
        )
        stage_trace.append(f"3.safety_firewall:{firewall_result['verdict']}")

        # Stage 4: Optional Nebius Nemotron Second Opinion (cannot override UNSAFE!)
        second_opinion: Optional[Dict[str, Any]] = None
        if include_llm_second_opinion and os.getenv("NEBIUS_API_KEY"):
            t4 = time.perf_counter()
            from shortageshield.nebius_client import NebiusClient

            try:
                with NebiusClient() as client:
                    assessment = client.verify_substitution_safety(
                        original_drug, resolved_substitute, patient_context
                    )
                llm_verdict = str(assessment.get("verdict", "")).upper()
                attempted_downgrade = (
                    firewall_result["verdict"] == "UNSAFE" and llm_verdict != "UNSAFE"
                )
                second_opinion = {
                    "model": client.config.model,
                    "latency_ms": round((time.perf_counter() - t4) * 1000.0, 1),
                    "assessment": assessment,
                    "llm_attempted_unsafe_downgrade": attempted_downgrade,
                    "enforced_verdict": firewall_result["verdict"],
                }
                stage_trace.append("4.second_opinion:nebius_nemotron")
            except Exception as exc:
                second_opinion = {"error": str(exc), "enforced_verdict": firewall_result["verdict"]}

        timestamp_utc = datetime.now(timezone.utc).isoformat()
        payload_for_hash = {
            "timestamp_utc": timestamp_utc,
            "original_drug": original_drug,
            "substitute_drug": resolved_substitute,
            "patient_context": patient_context,
            "firewall_verdict": firewall_result["verdict"],
            "blocked_rules": firewall_result["blocked_rules"],
            "errors": firewall_result["errors"],
            "warnings": firewall_result["warnings"],
        }
        receipt_sha256 = compute_audit_receipt_sha256(payload_for_hash)

        return {
            "receipt_sha256": receipt_sha256,
            "timestamp_utc": timestamp_utc,
            "total_latency_ms": round((time.perf_counter() - t_start) * 1000.0, 2),
            "firewall_latency_ms": fw_latency_ms,
            "stage_trace": stage_trace,
            "original_drug": original_drug,
            "substitute_drug": resolved_substitute,
            "patient_context": patient_context,
            "perception": perception_meta,
            "grounding": grounding,
            "firewall": firewall_result,
            "naive_baseline": naive_result,
            "llm_second_opinion": second_opinion,
            "binding_verdict": firewall_result["verdict"],
        }
