"""
Live public federal regulatory connectors (openFDA Drug Shortages + openFDA SPL Label API).

Uses pure Python 3 standard library urllib.request — zero API key required,
so judges and hospital pharmacists get real-time FDA shortage status and SPL
boxed warnings immediately out of the box.
"""

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional


OPENFDA_SHORTAGES_URL = "https://api.fda.gov/drug/shortages.json"
OPENFDA_LABEL_URL = "https://api.fda.gov/drug/label.json"


def _clean_drug_term(drug_name: str) -> str:
    """Sanitize a generic drug name for Lucene query syntax in openFDA."""
    cleaned = re.sub(r"[^a-zA-Z0-9\s\-]", " ", (drug_name or "").strip())
    return re.sub(r"\s+", " ", cleaned).strip()


def _truncate(text: Optional[str], limit: int = 420) -> Optional[str]:
    if not text:
        return None
    flat = re.sub(r"\s+", " ", str(text)).strip()
    if len(flat) <= limit:
        return flat
    return flat[: limit - 1].rstrip() + "…"


class OpenFDAShortagesClient:
    """Client for public openFDA Drug Shortages and Structured Product Label endpoints."""

    def __init__(self, timeout: float = 10.0) -> None:
        self.timeout = timeout

    def _get_json(self, url: str) -> Optional[Dict[str, Any]]:
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "ShortageShield/0.2 (+https://github.com/DrAhmed7887/hack-nebius-ai-builder)",
                "Accept": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            # openFDA returns 404 when no matching records exist
            if exc.code == 404:
                return None
            raise RuntimeError(f"openFDA HTTP {exc.code}") from exc
        except Exception as exc:
            raise RuntimeError(f"openFDA request failed: {exc}") from exc

    def lookup_shortages(self, drug_name: str, limit: int = 5) -> Dict[str, Any]:
        """Query live https://api.fda.gov/drug/shortages.json for active FDA shortage records."""
        term = _clean_drug_term(drug_name)
        if not term:
            return {
                "provider": "openfda",
                "drug_query": "",
                "has_shortage_records": False,
                "active_shortage_count": 0,
                "status_summary": "No drug name provided",
                "records": [],
                "source_url": OPENFDA_SHORTAGES_URL,
            }

        query = f'generic_name:"{term}"'
        url = f"{OPENFDA_SHORTAGES_URL}?search={urllib.parse.quote(query)}&limit={int(limit)}"
        data = self._get_json(url)
        if data is None and " " in term:
            # Retry with primary active moiety token if multi-word salt query returned 404
            primary = term.split()[0]
            url = f"{OPENFDA_SHORTAGES_URL}?search={urllib.parse.quote(f'generic_name:{primary}')}&limit={int(limit)}"
            data = self._get_json(url)

        raw_results: List[Dict[str, Any]] = (data or {}).get("results", [])
        records: List[Dict[str, Any]] = []
        active_count = 0

        for item in raw_results[:limit]:
            status = item.get("status") or "Unknown"
            if "current" in status.lower():
                active_count += 1
            records.append(
                {
                    "generic_name": item.get("generic_name"),
                    "status": status,
                    "company_name": item.get("company_name"),
                    "dosage_form": item.get("dosage_form"),
                    "presentation": _truncate(item.get("presentation"), 180),
                    "availability": _truncate(item.get("availability"), 180),
                    "shortage_reason": _truncate(item.get("shortage_reason"), 180),
                    "update_date": item.get("update_date"),
                    "package_ndc": item.get("package_ndc"),
                }
            )

        if active_count > 0:
            status_summary = f"ACTIVE FDA SHORTAGE ({active_count} current record{'s' if active_count != 1 else ''} in openFDA)"
        elif records:
            status_summary = f"Historical/Resolved FDA shortage records found ({len(records)} records)"
        else:
            status_summary = "No openFDA shortage record matched this exact query"

        return {
            "provider": "openfda",
            "drug_query": term,
            "has_shortage_records": len(records) > 0,
            "active_shortage_count": active_count,
            "status_summary": status_summary,
            "records": records,
            "source_url": url,
            "citations": [
                "https://www.accessdata.fda.gov/scripts/drugshortages/default.cfm",
                url,
            ],
        }

    def lookup_spl_warnings(self, drug_name: str) -> Dict[str, Any]:
        """Query live https://api.fda.gov/drug/label.json for FDA SPL boxed warnings & contraindications."""
        term = _clean_drug_term(drug_name)
        if not term:
            return {"provider": "openfda_spl", "found": False}

        query = f'openfda.generic_name:"{term}"'
        url = f"{OPENFDA_LABEL_URL}?search={urllib.parse.quote(query)}&limit=1"
        data = self._get_json(url)
        if data is None and " " in term:
            primary = term.split()[0]
            url = f"{OPENFDA_LABEL_URL}?search={urllib.parse.quote(f'openfda.generic_name:{primary}')}&limit=1"
            data = self._get_json(url)

        results = (data or {}).get("results", [])
        if not results:
            return {"provider": "openfda_spl", "drug_query": term, "found": False, "source_url": url}

        rec = results[0]
        openfda = rec.get("openfda", {})
        set_id = (openfda.get("spl_set_id") or [None])[0]
        dailymed_url = (
            f"https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid={set_id}"
            if set_id
            else f"https://dailymed.nlm.nih.gov/dailymed/search.cfm?query={urllib.parse.quote_plus(term)}"
        )

        boxed = (rec.get("boxed_warning") or [None])[0]
        contra = (rec.get("contraindications") or [None])[0]
        warnings = (rec.get("warnings_and_cautions") or rec.get("warnings") or [None])[0]

        return {
            "provider": "openfda_spl",
            "drug_query": term,
            "found": True,
            "spl_set_id": set_id,
            "effective_time": rec.get("effective_time"),
            "brand_name": (openfda.get("brand_name") or [None])[0],
            "generic_name": (openfda.get("generic_name") or [term])[0],
            "boxed_warning": _truncate(boxed, 420),
            "contraindications": _truncate(contra, 420),
            "warnings_excerpt": _truncate(warnings, 360),
            "dailymed_url": dailymed_url,
            "source_url": url,
        }

    def lookup_full_regulatory_profile(self, drug_name: str) -> Dict[str, Any]:
        """Combine live openFDA Drug Shortages + SPL Boxed Warning lookup with resilient error handling."""
        shortages: Dict[str, Any]
        spl: Dict[str, Any]
        errors: List[str] = []

        try:
            shortages = self.lookup_shortages(drug_name)
        except Exception as exc:
            shortages = {"provider": "openfda", "has_shortage_records": False, "active_shortage_count": 0, "records": []}
            errors.append(str(exc))

        try:
            spl = self.lookup_spl_warnings(drug_name)
        except Exception as exc:
            spl = {"provider": "openfda_spl", "found": False}
            errors.append(str(exc))

        citations: List[str] = []
        if spl.get("dailymed_url"):
            citations.append(spl["dailymed_url"])
        for c in shortages.get("citations", []):
            if c not in citations:
                citations.append(c)

        return {
            "provider": "openfda",
            "drug_query": _clean_drug_term(drug_name),
            "shortages": shortages,
            "spl": spl,
            "citations": citations,
            "errors": errors,
        }
