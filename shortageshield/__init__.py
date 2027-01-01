"""
ShortageShield: Hospital pharmacist drug-shortage therapeutic-substitution safety verifier.

Deterministic safety firewall with Nebius (Nemotron 3.5 Super VL) integration.
Core firewall and baseline modules run on pure Python 3 standard library;
NebiusClient loads automatically when httpx and pydantic are installed.
"""

from typing import Any

__version__ = "0.1.0"
__author__ = "ShortageShield Contributors"
__license__ = "Apache-2.0"

from .baseline import naive_string_match_substitution
from .firewall import (
    DrugInfo,
    FirewallResult,
    PatientContext,
    SafetyFirewall,
    SafetyVerdict,
    evaluate_drug_substitution,
)

_NEBIUS_EXPORTS = {
    "NebiusClient",
    "NebiusClientError",
    "NebiusConfig",
    "NebiusResponse",
    "TavilyVerifier",
    "create_nebius_client",
}

try:
    from .nebius_client import (
        NebiusClient,
        NebiusClientError,
        NebiusConfig,
        NebiusResponse,
        TavilyVerifier,
        create_nebius_client,
    )
except ImportError:
    # Allow pure-stdlib usage of SafetyFirewall and scripts/run_eval.py
    # under bare system python3 without httpx/pydantic installed globally.
    pass


def __getattr__(name: str) -> Any:
    if name in _NEBIUS_EXPORTS:
        from . import nebius_client

        return getattr(nebius_client, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    # Firewall & Baseline (pure stdlib)
    "SafetyFirewall",
    "SafetyVerdict",
    "DrugInfo",
    "PatientContext",
    "FirewallResult",
    "evaluate_drug_substitution",
    "naive_string_match_substitution",
    # Nebius Client
    "NebiusClient",
    "NebiusClientError",
    "NebiusConfig",
    "NebiusResponse",
    "TavilyVerifier",
    "create_nebius_client",
]
