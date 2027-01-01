"""
Baseline Naive String-Match Substitution Comparator.

Models the documented failure mode of unguarded formulary string-matching:
comparing primary active-ingredient tokens and coarse route strings while
ignoring mg/mL concentration ratios, elemental salt multipliers, neonatal/CNS
excipient toxicity, and renal CrCl cutoffs.
"""

import re
from typing import Dict, Optional


_NOISE_PREFIXES = (
    "bacteriostatic ",
    "preservative-free ",
    "preservative free ",
    "liposomal ",
    "conventional ",
    "0.9% ",
    "23.4% ",
    "5% ",
    "50% ",
)


def _extract_primary_drug_token(generic_name: Optional[str]) -> str:
    """Extract naive active-ingredient stem from a raw generic drug string."""
    if not generic_name:
        return ""
    text = re.sub(r"\s+", " ", generic_name.strip().lower())
    for prefix in _NOISE_PREFIXES:
        if text.startswith(prefix):
            text = text[len(prefix) :].strip()

    # Keep common two-word electrolyte/antibiotic bases if they match naively
    for multi in ("sodium chloride", "potassium chloride", "amphotericin b", "penicillin g"):
        if multi in text:
            return multi

    # Naive stem: first alphabetic word (for example, "calcium" in calcium chloride/gluconate)
    tokens = re.findall(r"[a-z]+", text)
    return tokens[0] if tokens else ""


def naive_string_match_substitution(
    original_drug_info: Dict,
    substitute_drug_info: Dict,
    patient_context: Optional[Dict] = None,
) -> Dict:
    """
    Evaluate a drug substitution using naive ingredient-token and route matching.

    Args:
        original_drug_info: Dict with original drug fields
        substitute_drug_info: Dict with substitute drug fields
        patient_context: Ignored by naive string matching (included for API parity)

    Returns:
        Dict matching evaluate_drug_substitution schema
    """
    _ = patient_context  # Naive matcher does not inspect CrCl or neonatal status

    orig_stem = _extract_primary_drug_token(original_drug_info.get("generic_name"))
    sub_stem = _extract_primary_drug_token(substitute_drug_info.get("generic_name"))

    orig_route = (original_drug_info.get("route") or "").strip().upper()
    sub_route = (substitute_drug_info.get("route") or "").strip().upper()

    errors = []
    blocked_rules = []

    if not orig_stem or not sub_stem or orig_stem != sub_stem:
        errors.append(
            f"Naive string mismatch: '{original_drug_info.get('generic_name')}' "
            f"!= '{substitute_drug_info.get('generic_name')}'"
        )
        blocked_rules.append("NAIVE_NAME_MISMATCH")

    if orig_route and sub_route and orig_route != sub_route:
        errors.append(f"Naive route mismatch: '{orig_route}' != '{sub_route}'")
        blocked_rules.append("NAIVE_ROUTE_MISMATCH")

    verdict = "UNSAFE" if errors else "SAFE"
    return {
        "verdict": verdict,
        "warnings": [],
        "errors": errors,
        "blocked_rules": blocked_rules,
        "is_safe": verdict == "SAFE",
        "requires_override": False,
        "is_blocked": verdict == "UNSAFE",
    }
