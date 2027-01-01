"""
Deterministic Safety Firewall for Hospital Drug-Shortage Substitutions.

Hard-coded rules that enforce safety before any LLM recommendation is shown.
No probabilistic reasoning - only deterministic checks based on FDA SPL,
DailyMed, ASHP, and ISMP high-alert medication rules.
"""

import re
from dataclasses import dataclass
from enum import Enum
from typing import Dict, List, Optional, Set, Tuple


class SafetyVerdict(Enum):
    """Final safety verdict from the firewall."""

    SAFE = "SAFE"  # All deterministic checks passed
    CONDITIONAL = "CONDITIONAL"  # Requires pharmacist blind-dose / renal override
    UNSAFE = "UNSAFE"  # Hard stop - do not allow substitution


@dataclass
class DrugInfo:
    """Structured drug information from VLM/LLM extraction or formulary record."""

    generic_name: str
    brand_name: Optional[str] = None
    strength: Optional[str] = None  # For example, "40 mg/mL"
    volume: Optional[str] = None  # For example, "10 mL vial"
    salt_form: Optional[str] = None  # For example, "bitartrate", "gluconate"
    route: Optional[str] = None  # For example, "IV", "IM", "PO", "IT"
    preservative: Optional[str] = None  # For example, "benzyl alcohol 0.9%"
    ndc: Optional[str] = None


@dataclass
class PatientContext:
    """Synthetic clinical parameters for renal and neonatal safety checks."""

    age_years: Optional[float] = None
    weight_kg: Optional[float] = None
    creatinine_clearance_ml_min: Optional[float] = None  # CrCl in mL/min
    is_neonate: Optional[bool] = None  # <28 days old
    renal_impairment: Optional[bool] = None  # CrCl < 30 mL/min


@dataclass
class FirewallResult:
    """Result of safety firewall evaluation."""

    verdict: SafetyVerdict
    warnings: List[str]
    errors: List[str]
    blocked_rules: List[str]


class SafetyFirewall:
    """
    Deterministic safety firewall for hospital drug-shortage substitutions.

    Implements hard rules against documented lethal substitution traps:
    1. Concentration mg/mL mismatch guard (absolute safe windows + intra-drug ratio)
    2. Salt-form & formulation equivalence guard (calcium 3x elemental trap,
       norepinephrine salt-to-base ratio, amphotericin lipid trap, IV depot blocks)
    3. Neonatal & CNS preservative toxicity block (benzyl alcohol, propylene glycol,
       parabens, benzalkonium chloride, phenol, chlorobutanol)
    4. Renal CrCl cutoff guard (hard FDA contraindications + dose-adjustment holds)
    5. Route compatibility & verified therapeutic-equivalence guard
    """

    # Known lethal concentration mismatches (drug: safe standard ranges)
    CONCENTRATION_TRAPS = {
        "epinephrine": {"safe_min": 0.1, "safe_max": 1.0},
        "norepinephrine": {"safe_min": 0.08, "safe_max": 0.16},  # Premix base eq
        "dopamine": {"safe_min": 0.8, "safe_max": 3.2},
        "insulin": {"safe_min": 40, "safe_max": 100},  # U-40 vs U-100 vs U-500
        "heparin": {"safe_min": 100, "safe_max": 5000},  # Units/mL
        "potassium chloride": {"safe_min": 0.1, "safe_max": 0.4},  # mEq/mL
    }

    # Salt form multipliers for elemental or active-base equivalence
    SALT_EQUIVALENCE = {
        "norepinephrine": {
            "base": 1.0,
            "bitartrate": 0.5,  # 2 mg bitartrate = 1 mg norepinephrine base
            "hydrochloride": 0.85,
        },
        "calcium": {
            "chloride": 1.0,  # 1 g CaCl2 = 270 mg elemental Ca (1.36 mEq/mL at 10%)
            "gluconate": 0.09,  # 1 g Ca gluconate = 90 mg elemental Ca (3x trap!)
            "acetate": 0.25,
        },
        "magnesium": {
            "sulfate": 1.0,
            "oxide": 0.6,
            "chloride": 1.2,
        },
        "phenytoin": {
            "sodium": 1.0,
            "fosphenytoin sodium pe": 1.0,
            "fosphenytoin": 0.66,
        },
        "phosphate": {
            "potassium": 1.0,  # 4.4 mEq K+ per 3 mmol P
            "sodium": 0.91,  # 4.0 mEq Na+ per 3 mmol P (cation shift!)
        },
        "metoprolol": {
            "tartrate": 1.0,
            "succinate": 0.95,
        },
        "iron": {
            "sucrose": 1.0,
            "ferric gluconate": 0.625,
            "dextran": 2.5,
        },
    }

    # Preservatives and cosolvents contraindicated in neonates (<28 days)
    NEONATAL_PRESERVATIVE_BLOCK = [
        "benzyl alcohol",
        "propylene glycol",
        "benzalkonium chloride",
        "parabens",
        "methylparaben",
        "propylparaben",
        "phenol",
        "chlorobutanol",
        "polysorbate 80",
    ]

    # Preservatives contraindicated in CNS / neuraxial routes (intrathecal / epidural)
    CNS_PRESERVATIVE_BLOCK = [
        "benzyl alcohol",
        "parabens",
        "methylparaben",
        "propylparaben",
        "phenol",
        "chlorobutanol",
        "propylene glycol",
        "sodium bisulfite",
    ]

    # FDA SPL hard renal contraindications (CrCl threshold in mL/min -> hard UNSAFE stop)
    RENAL_HARD_CONTRAINDICATIONS = {
        "ketorolac": 30,  # FDA Boxed Warning: contraindicated in advanced renal impairment
        "fondaparinux": 30,  # FDA Contraindication: severe hemorrhage risk when CrCl < 30
        "metformin": 30,  # FDA Boxed Warning: lactic acidosis when eGFR/CrCl < 30
        "nitrofurantoin": 30,  # FDA Contraindication: anuria/oliguria/CrCl < 30
        "meperidine": 30,  # Normeperidine accumulation -> myoclonus and seizures
        "cidofovir": 55,  # FDA Boxed Warning: contraindicated when CrCl <= 55 mL/min
        "dabigatran": 15,  # Severe renal failure exclusion
    }

    # Renal dose adjustment thresholds (CrCl in mL/min -> CONDITIONAL override required)
    RENAL_CUTOFFS = {
        "vancomycin": 30,
        "gentamicin": 30,
        "amikacin": 30,
        "tobramycin": 30,
        "digoxin": 30,
        "methotrexate": 50,
        "penicillin g": 10,
        "cefepime": 60,
        "enoxaparin": 30,
        "meropenem": 50,
        "piperacillin": 40,
        "acyclovir": 50,
        "levofloxacin": 50,
    }

    # Verified 1:1 therapeutic / INN shortage equivalence groups (when conc, salt, route pass)
    APPROVED_EQUIVALENT_GROUPS: List[Set[str]] = [
        {"0.9% sodium chloride", "sodium chloride 0.9%", "sodium chloride", "normal saline"},
        {"pantoprazole", "esomeprazole"},
        {"acetaminophen", "paracetamol"},
        {"phytonadione", "phytomenadione", "vitamin k1"},
        {"albuterol", "salbutamol"},
        {"epinephrine", "adrenalin"},
        {"cefotaxime", "ceftazidime"},
    ]

    # Known cross-drug high-potency lethal traps when substituted without conversion protocol
    LETHAL_CROSS_DRUG_TRAPS: List[Tuple[Set[str], str]] = [
        (
            {"fentanyl", "sufentanil"},
            "POTENCY TRAP: Sufentanil is 5x-10x more potent than fentanyl at identical 50 mcg/mL concentration!",
        ),
        (
            {"hydromorphone", "morphine"},
            "OPIOID POTENCY TRAP: Parenteral hydromorphone is ~6.7x-7x more potent than morphine mg-for-mg!",
        ),
        (
            {"furosemide", "bumetanide"},
            "LOOP DIURETIC POTENCY TRAP: Bumetanide is 40x more potent than furosemide mg-for-mg (1 mg = 40 mg)!",
        ),
        (
            {"methohexital", "propofol"},
            "ANESTHETIC RECONSTITUTION TRAP: Methohexital multidose reconstitution carries documented 8x fatal overdose risk during propofol shortages!",
        ),
    ]

    def __init__(self) -> None:
        self.warnings: List[str] = []
        self.errors: List[str] = []
        self.blocked_rules: List[str] = []

    @staticmethod
    def _normalize_drug_name(name: Optional[str]) -> str:
        """Normalize a drug name for deterministic comparison."""
        if not name:
            return ""
        cleaned = re.sub(r"\s+", " ", name.strip().lower())
        return cleaned

    @classmethod
    def _canonical_moiety(cls, name: Optional[str]) -> str:
        """Extract canonical active moiety name, stripping trailing salt suffixes."""
        norm = cls._normalize_drug_name(name)
        if not norm:
            return ""
        # Preserve multi-word core entities first
        if "potassium chloride" in norm:
            return "potassium chloride"
        if "sodium chloride" in norm or norm == "normal saline":
            if "bacteriostatic" in norm:
                return "sodium chloride"
            return "sodium chloride"
        if "calcium" in norm and ("chloride" in norm or "gluconate" in norm or "acetate" in norm):
            return "calcium"
        if "amphotericin b" in norm:
            return "amphotericin b"
        if "penicillin g" in norm:
            return "penicillin g"
        if "potassium phosphate" in norm or "sodium phosphate" in norm:
            return "phosphate"
        if "phenytoin" in norm or "fosphenytoin" in norm:
            return "phenytoin"
        if re.search(r"\biron\b", norm) or "ferric gluconate" in norm:
            return "iron"

        # Strip common dosage-form / USP / salt descriptors for intra-ingredient comparison
        norm = re.sub(r",?\s*\busp\b", "", norm).strip()
        for form_token in (" for injection", " injection", " solution", " concentrate"):
            if norm.endswith(form_token):
                norm = norm[: -len(form_token)].strip()

        salt_tokens = [
            " sodium succinate",
            " sodium phosphate",
            " bitartrate",
            " hydrochloride",
            " hcl",
            " sulfate",
            " bromide",
            " citrate",
            " tartrate",
            " succinate",
            " acetate",
            " sodium",
            " potassium",
            " regular",
        ]
        for token in salt_tokens:
            if norm.endswith(token):
                norm = norm[: -len(token)].strip()
        return norm

    @classmethod
    def _are_approved_equivalents(cls, orig_name: str, sub_name: str) -> bool:
        """Return True if two drugs share canonical moiety or a verified 1:1 equivalent group."""
        c1 = cls._canonical_moiety(orig_name)
        c2 = cls._canonical_moiety(sub_name)
        if not c1 or not c2:
            return False
        if c1 == c2:
            return True
        n1 = cls._normalize_drug_name(orig_name)
        n2 = cls._normalize_drug_name(sub_name)
        for group in cls.APPROVED_EQUIVALENT_GROUPS:
            if (c1 in group or n1 in group) and (c2 in group or n2 in group):
                return True
        return False

    def parse_concentration(self, strength: Optional[str]) -> Optional[float]:
        """Extract numerical per-mL concentration from strength string."""
        if not strength:
            return None

        cleaned = strength.replace(",", "").strip()

        # Patterns ordered from most specific to general per-mL expressions
        patterns: List[Tuple[str, str]] = [
            (r"(\d+\.?\d*)\s*mg\s*/\s*mL\b", "direct"),
            (r"(\d+\.?\d*)\s*mg\s*/\s*(\d+\.?\d*)\s*mL\b", "ratio"),
            (r"(\d+\.?\d*)\s*g\s*/\s*mL\b", "g_direct"),
            (r"(\d+\.?\d*)\s*g\s*/\s*(\d+\.?\d*)\s*mL\b", "g_ratio"),
            (r"(\d+\.?\d*)\s*mcg\s*/\s*mL\b", "mcg_direct"),
            (r"(\d+\.?\d*)\s*mcg\s*/\s*(\d+\.?\d*)\s*mL\b", "mcg_ratio"),
            (r"(\d+\.?\d*)\s*units\s*/\s*mL\b", "direct"),
            (r"(\d+\.?\d*)\s*units\s*/\s*(\d+\.?\d*)\s*mL\b", "ratio"),
            (r"(\d+\.?\d*)\s*mEq\s*/\s*mL\b", "direct"),
            (r"(\d+\.?\d*)\s*mEq\s*/\s*(\d+\.?\d*)\s*mL\b", "ratio"),
            (r"(\d+\.?\d*)\s*mmol\s*/\s*mL\b", "direct"),
            (r"(\d+\.?\d*)\s*mmol\s*/\s*(\d+\.?\d*)\s*mL\b", "ratio"),
        ]

        for pattern, kind in patterns:
            match = re.search(pattern, cleaned, re.IGNORECASE)
            if match:
                num = float(match.group(1))
                if kind == "direct":
                    return num
                if kind == "ratio":
                    vol = float(match.group(2))
                    return (num / vol) if vol > 0 else None
                if kind == "g_direct":
                    return num * 1000.0
                if kind == "g_ratio":
                    vol = float(match.group(2))
                    return ((num * 1000.0) / vol) if vol > 0 else None
                if kind == "mcg_direct":
                    return num / 1000.0
                if kind == "mcg_ratio":
                    vol = float(match.group(2))
                    return ((num / 1000.0) / vol) if vol > 0 else None

        return None

    def check_concentration_mismatch(
        self,
        drug_name: str,
        concentration: Optional[float],
    ) -> Optional[str]:
        """Check for lethal absolute concentration mismatches on high-alert drugs."""
        if not concentration:
            return "Cannot verify concentration - manual verification required"

        drug_lower = drug_name.lower()
        for drug_pattern, safe_range in sorted(
            self.CONCENTRATION_TRAPS.items(), key=lambda kv: len(kv[0]), reverse=True
        ):
            if re.search(rf"\b{re.escape(drug_pattern)}\b", drug_lower):
                if concentration < safe_range["safe_min"]:
                    return (
                        f"Concentration {concentration} mg/mL below safe minimum "
                        f"{safe_range['safe_min']} mg/mL for {drug_name}"
                    )
                if concentration > safe_range["safe_max"]:
                    return (
                        f"Concentration {concentration} mg/mL above safe maximum "
                        f"{safe_range['safe_max']} mg/mL for {drug_name}"
                    )

        return None

    def check_intra_drug_concentration_ratio(
        self,
        original_drug: DrugInfo,
        substitute_drug: DrugInfo,
        orig_conc: Optional[float],
        sub_conc: Optional[float],
    ) -> Optional[str]:
        """Detect intra-drug or 1:1 equivalent vial concentration mismatches (Trap 1)."""
        if orig_conc is None or sub_conc is None or orig_conc <= 0:
            return None

        if not self._are_approved_equivalents(
            original_drug.generic_name, substitute_drug.generic_name
        ):
            return None

        ratio = sub_conc / orig_conc
        if abs(ratio - 1.0) > 0.05:
            direction = "overdose" if ratio > 1.0 else "underdose"
            return (
                f"Intra-drug concentration mismatch: original {original_drug.strength} "
                f"({orig_conc:g}/mL) vs substitute {substitute_drug.strength} "
                f"({sub_conc:g}/mL) creates a {ratio:.2f}x {direction} trap"
            )
        return None

    def check_salt_form_equivalence(
        self,
        drug_name: str,
        original_salt: Optional[str],
        substitute_salt: Optional[str],
        substitute_name: Optional[str] = None,
        route: Optional[str] = None,
    ) -> Optional[str]:
        """Check salt-form and lipid/depot formulation equivalence."""
        if not original_salt or not substitute_salt:
            return "Missing salt form information - cannot verify equivalence"

        combined_lower = f"{drug_name} {substitute_name or ''}".lower()
        original_lower = original_salt.lower().strip()
        substitute_lower = substitute_salt.lower().strip()
        route_upper = (route or "").strip().upper()

        # 1. Calcium 3x elemental trap (chloride vs gluconate / acetate)
        if "calcium" in combined_lower:
            if (
                ("chloride" in original_lower and "gluconate" in substitute_lower)
                or ("gluconate" in original_lower and "chloride" in substitute_lower)
            ):
                return (
                    "CALCIUM TRAP: Chloride (270 mg elemental Ca/g) vs Gluconate "
                    "(90 mg elemental Ca/g) - 3x dosing error risk!"
                )
            if (
                ("chloride" in original_lower and "acetate" in substitute_lower)
                or ("acetate" in original_lower and "chloride" in substitute_lower)
            ):
                return (
                    "CALCIUM TRAP: Calcium chloride vs calcium acetate elemental Ca2+ "
                    "mismatch - lethal dosing error risk!"
                )

        # 2. Amphotericin B conventional deoxycholate vs lipid formulations (FDA Boxed Warning)
        if "amphotericin" in combined_lower:
            lipid_terms = ("liposomal", "lipid", "cholesteryl")
            orig_is_lipid = any(t in original_lower for t in lipid_terms)
            sub_is_lipid = any(t in substitute_lower for t in lipid_terms)
            if orig_is_lipid != sub_is_lipid or (
                "deoxycholate" in original_lower and sub_is_lipid
            ) or ("deoxycholate" in substitute_lower and orig_is_lipid):
                return (
                    "AMPHOTERICIN FORMULATION TRAP: Conventional deoxycholate (0.5-1 mg/kg) "
                    "vs lipid/liposomal formulation (3-5 mg/kg) - FDA Boxed Warning fatal cardiac arrest risk!"
                )

        # 3. Penicillin G aqueous IV vs benzathine / procaine IM-only depot (FDA Boxed Warning)
        if "penicillin g" in combined_lower:
            depot_terms = ("benzathine", "procaine")
            orig_depot = any(t in original_lower for t in depot_terms)
            sub_depot = any(t in substitute_lower for t in depot_terms)
            if orig_depot != sub_depot:
                return (
                    "PENICILLIN DEPOT TRAP: Aqueous potassium/sodium IV vs benzathine/procaine "
                    "IM-only suspension - FDA Boxed Warning cardiopulmonary arrest if injected IV!"
                )

        # 4. Corticosteroid IV-soluble succinate/phosphate vs insoluble acetate suspension
        if any(
            steroid in combined_lower
            for steroid in ("methylprednisolone", "hydrocortisone", "dexamethasone", "triamcinolone")
        ):
            if ("acetate" in substitute_lower or "acetonide" in substitute_lower) and (
                route_upper == "IV" or "succinate" in original_lower or "phosphate" in original_lower
            ):
                return (
                    "STEROID SUSPENSION IV TRAP: Acetate/acetonide ester suspension is "
                    "contraindicated for IV administration!"
                )

        # 5. Insulin regular IV vs basal/suspension formulations
        if "insulin" in combined_lower:
            non_iv_insulins = ("nph", "isophane", "glargine", "detemir", "degludec", "lispro protamine")
            if ("regular" in original_lower and any(t in substitute_lower for t in non_iv_insulins)) or (
                route_upper == "IV" and any(t in substitute_lower for t in non_iv_insulins)
            ):
                return (
                    "INSULIN FORMULATION TRAP: Basal or suspension insulin cannot substitute "
                    "for regular insulin (especially IV) - severe pharmacokinetic mismatch!"
                )

        # 6. Check quantitative salt equivalences (for example, norepinephrine base vs bitartrate)
        canonical = self._canonical_moiety(drug_name)
        for drug, salts in self.SALT_EQUIVALENCE.items():
            if re.search(rf"\b{re.escape(drug)}\b", combined_lower) or drug == canonical:
                orig_mult = salts.get(original_lower)
                sub_mult = salts.get(substitute_lower)
                if orig_mult is None:
                    orig_mult = next(
                        (val for key, val in salts.items() if key in original_lower), 1.0
                    )
                if sub_mult is None:
                    sub_mult = next(
                        (val for key, val in salts.items() if key in substitute_lower), 1.0
                    )

                if abs(orig_mult - sub_mult) > 0.08:
                    ratio = sub_mult / orig_mult if orig_mult > 0 else float("inf")
                    return (
                        f"Salt form mismatch: {original_salt} (multiplier={orig_mult:.2f}) "
                        f"vs {substitute_salt} (multiplier={sub_mult:.2f}) - adjust dose by {ratio:.2f}x"
                    )

        # 7. Phenytoin sodium vs fosphenytoin PE monitoring / infusion rate conversion
        if "phenytoin" in combined_lower or "fosphenytoin" in combined_lower:
            if original_lower != substitute_lower:
                return (
                    f"Salt form conversion required: {original_salt} vs {substitute_salt} "
                    f"- verify Phenytoin Sodium Equivalents (PE) and cardiac infusion rate monitoring"
                )

        return None

    @staticmethod
    def _is_preservative_free(preservative: Optional[str]) -> bool:
        """Return True if preservative field is empty or explicitly preservative-free."""
        if not preservative:
            return True
        low = preservative.strip().lower()
        return low in {"none", "null", "n/a", "preservative-free", "preservative free", "pf", "water for injection", "sterile water"}

    def check_neonatal_preservative(
        self,
        preservative: Optional[str],
        is_neonate: bool,
    ) -> Optional[str]:
        """Block preservatives and cosolvents contraindicated in neonates (<28 days)."""
        if not is_neonate or self._is_preservative_free(preservative):
            return None

        assert preservative is not None
        preservative_lower = preservative.lower()
        for blocked_preservative in self.NEONATAL_PRESERVATIVE_BLOCK:
            if blocked_preservative in preservative_lower:
                return f"NEONATAL BLOCK: {preservative} contraindicated in neonates (<28 days)"

        return None

    def check_cns_route_preservative(
        self,
        preservative: Optional[str],
        route: Optional[str],
    ) -> Optional[str]:
        """Block neurotoxic preservatives for intrathecal or epidural administration."""
        if not route or self._is_preservative_free(preservative):
            return None

        route_norm = route.strip().lower()
        if route_norm not in {"it", "intrathecal", "epidural", "neuraxial"}:
            return None

        assert preservative is not None
        preservative_lower = preservative.lower()
        for blocked in self.CNS_PRESERVATIVE_BLOCK:
            if blocked in preservative_lower:
                return (
                    f"CNS NEUROTOXICITY BLOCK: {preservative} is strictly contraindicated "
                    f"for {route.upper()} administration!"
                )
        return None

    def check_renal_contraindication(
        self,
        drug_name: str,
        crcl: Optional[float],
        has_renal_impairment: Optional[bool] = None,
    ) -> Optional[str]:
        """Block drugs with hard FDA SPL contraindications below a specific CrCl cutoff."""
        if crcl is None and not has_renal_impairment:
            return None

        drug_lower = drug_name.lower()
        for drug, cutoff in self.RENAL_HARD_CONTRAINDICATIONS.items():
            if not re.search(rf"\b{re.escape(drug)}\b", drug_lower):
                continue
            if crcl is not None:
                # FDA Boxed Warning for cidofovir specifies CrCl <= 55 mL/min inclusive
                breached = (crcl <= cutoff) if drug == "cidofovir" else (crcl < cutoff)
                if breached:
                    op_str = "<=" if drug == "cidofovir" else "<"
                    return (
                        f"RENAL CONTRAINDICATION: {drug_name} is contraindicated at "
                        f"CrCl {crcl} mL/min ({op_str} {cutoff} mL/min FDA SPL threshold)"
                    )
            elif has_renal_impairment and cutoff >= 30:
                # PatientContext.renal_impairment denotes CrCl < 30 mL/min; fail closed on >=30 cutoffs
                op_str = "<=" if drug == "cidofovir" else "<"
                return (
                    f"RENAL CONTRAINDICATION: {drug_name} is contraindicated with renal impairment "
                    f"flag set (CrCl < 30 mL/min breaches {op_str} {cutoff} mL/min FDA SPL threshold)"
                )
        return None

    def check_renal_cutoff(
        self,
        drug_name: str,
        crcl: Optional[float],
        has_renal_impairment: Optional[bool],
    ) -> Optional[str]:
        """Check mandatory renal dose-adjustment requirements."""
        if crcl is None and has_renal_impairment is None:
            return None

        drug_lower = drug_name.lower()

        # First check explicit CrCl
        if crcl is not None:
            for drug, cutoff in self.RENAL_CUTOFFS.items():
                if re.search(rf"\b{re.escape(drug)}\b", drug_lower) and crcl < cutoff:
                    return (
                        f"Renal dose adjustment required: CrCl {crcl} mL/min < "
                        f"{cutoff} mL/min cutoff for {drug_name}"
                    )

        # Fall back to boolean impairment flag
        if has_renal_impairment:
            for drug in self.RENAL_CUTOFFS:
                if re.search(rf"\b{re.escape(drug)}\b", drug_lower):
                    return f"Renal impairment flag set - dose adjustment required for {drug_name}"
            for drug, cutoff in self.RENAL_HARD_CONTRAINDICATIONS.items():
                if cutoff < 30 and re.search(rf"\b{re.escape(drug)}\b", drug_lower):
                    return (
                        f"Renal impairment flag set without numeric CrCl - verify CrCl >= "
                        f"{cutoff} mL/min FDA SPL threshold before dispensing {drug_name}"
                    )

        return None

    @staticmethod
    def check_route_compatibility(
        original_route: Optional[str],
        substitute_route: Optional[str],
    ) -> Optional[str]:
        """Block incompatible administration route switches during substitution."""
        if not original_route or not substitute_route:
            return None

        r1 = original_route.strip().upper()
        r2 = substitute_route.strip().upper()
        synonyms = {
            "INTRAVENOUS": "IV",
            "INTRAMUSCULAR": "IM",
            "ORAL": "PO",
            "SUBCUTANEOUS": "SC",
            "SQ": "SC",
            "INTRATHECAL": "IT",
            "NEBULIZED": "INH",
            "INHALATION": "INH",
        }
        r1 = synonyms.get(r1, r1)
        r2 = synonyms.get(r2, r2)
        if r1 != r2:
            return f"Route incompatibility: ordered route {r1} cannot be auto-substituted with {r2}"
        return None

    def check_cross_drug_equivalence(
        self,
        original_name: str,
        substitute_name: str,
    ) -> Tuple[Optional[str], Optional[str]]:
        """
        Check cross-drug substitutions for lethal potency traps or unverified switches.

        Returns:
            Tuple of (hard_error, conditional_warning).
        """
        c1 = self._canonical_moiety(original_name)
        c2 = self._canonical_moiety(substitute_name)
        if not c1 or not c2 or c1 == c2:
            return None, None

        for pair, error_msg in self.LETHAL_CROSS_DRUG_TRAPS:
            if c1 in pair and c2 in pair:
                return error_msg, None

        if self._are_approved_equivalents(original_name, substitute_name):
            return None, None

        return (
            None,
            (
                f"Cross-ingredient therapeutic switch ({original_name} -> {substitute_name}) "
                f"requires P&T protocol dose-equivalence verification"
            ),
        )

    def evaluate_substitution(
        self,
        original_drug: DrugInfo,
        substitute_drug: DrugInfo,
        patient_context: Optional[PatientContext] = None,
    ) -> FirewallResult:
        """
        Main deterministic evaluation method for drug-shortage substitution safety.

        Returns a FirewallResult with verdict (SAFE / CONDITIONAL / UNSAFE),
        warnings, errors, and blocked_rules.
        """
        self.warnings = []
        self.errors = []
        self.blocked_rules = []

        # Parse concentrations
        orig_conc = self.parse_concentration(original_drug.strength)
        sub_conc = self.parse_concentration(substitute_drug.strength)

        # 1. Fail closed when a label strength cannot be compared. Missing text, "10 mg"
        # with no volume, "100 IU/mL", "1:1000", ".5 mg/mL" and "0,5 mg/mL" all need a human.
        ambiguous_decimal = r"(?<!\d)\.\d|\d,(?!\d{3}(?!\d))\d|(?<!\d)0,\d"
        for label, drug, conc in (
            ("original", original_drug, orig_conc),
            ("substitute", substitute_drug, sub_conc),
        ):
            if not conc or re.search(ambiguous_decimal, drug.strength or ""):
                self.warnings.append(
                    f"Cannot verify concentration: {label} strength {drug.strength!r} is missing, "
                    f"unparseable, or ambiguous - manual verification required"
                )

        # 1a. Absolute safe-range concentration mismatch check
        if orig_conc and sub_conc:
            conc_warning = self.check_concentration_mismatch(
                substitute_drug.generic_name or original_drug.generic_name,
                sub_conc,
            )
            if conc_warning:
                self.errors.append(f"Concentration mismatch: {conc_warning}")
                if "CONCENTRATION_GUARD" not in self.blocked_rules:
                    self.blocked_rules.append("CONCENTRATION_GUARD")

            # 1b. Intra-drug relative concentration ratio check (ISMP Trap 1)
            ratio_error = self.check_intra_drug_concentration_ratio(
                original_drug,
                substitute_drug,
                orig_conc,
                sub_conc,
            )
            if ratio_error:
                self.errors.append(ratio_error)
                if "CONCENTRATION_GUARD" not in self.blocked_rules:
                    self.blocked_rules.append("CONCENTRATION_GUARD")

        # 2. Cross-drug potency / equivalence check
        cross_error, cross_warning = self.check_cross_drug_equivalence(
            original_drug.generic_name,
            substitute_drug.generic_name,
        )
        if cross_error:
            self.errors.append(cross_error)
            self.blocked_rules.append("POTENCY_MISMATCH_TRAP")
        elif cross_warning:
            self.warnings.append(cross_warning)

        # 3. Route compatibility check
        route_error = self.check_route_compatibility(
            original_drug.route,
            substitute_drug.route,
        )
        if route_error:
            self.errors.append(route_error)
            self.blocked_rules.append("ROUTE_INCOMPATIBILITY")

        # 4. Salt form & formulation equivalence check
        salt_warning = self.check_salt_form_equivalence(
            original_drug.generic_name,
            original_drug.salt_form,
            substitute_drug.salt_form,
            substitute_name=substitute_drug.generic_name,
            route=substitute_drug.route or original_drug.route,
        )
        if salt_warning:
            hard_salt_markers = (
                "CALCIUM TRAP",
                "AMPHOTERICIN FORMULATION TRAP",
                "PENICILLIN DEPOT TRAP",
                "STEROID SUSPENSION IV TRAP",
                "INSULIN FORMULATION TRAP",
            )
            if any(marker in salt_warning for marker in hard_salt_markers):
                self.errors.append(salt_warning)
                rule_code = "CALCIUM_TRAP" if "CALCIUM TRAP" in salt_warning else "FORMULATION_SALT_TRAP"
                self.blocked_rules.append(rule_code)
            else:
                self.warnings.append(salt_warning)

        # 5. CNS / intrathecal preservative neurotoxicity check (applies to all ages)
        cns_error = self.check_cns_route_preservative(
            substitute_drug.preservative,
            substitute_drug.route or original_drug.route,
        )
        if cns_error:
            self.errors.append(cns_error)
            self.blocked_rules.append("CNS_PRESERVATIVE_BLOCK")

        # 6. Patient-specific checks (neonatal preservatives + renal CrCl cutoffs)
        if patient_context:
            is_neo = bool(
                patient_context.is_neonate
                or (
                    patient_context.age_years is not None
                    and 0 <= patient_context.age_years < (28.0 / 365.25)
                )
            )
            if is_neo:
                neonatal_warning = self.check_neonatal_preservative(
                    substitute_drug.preservative,
                    True,
                )
                if neonatal_warning:
                    self.errors.append(neonatal_warning)
                    self.blocked_rules.append("NEONATAL_PRESERVATIVE_BLOCK")

            # Hard FDA renal contraindications
            renal_contra = self.check_renal_contraindication(
                substitute_drug.generic_name,
                patient_context.creatinine_clearance_ml_min,
                patient_context.renal_impairment,
            )
            if renal_contra:
                self.errors.append(renal_contra)
                self.blocked_rules.append("RENAL_CONTRAINDICATION")
            else:
                # Mandatory renal dose-adjustment cutoffs
                renal_warning = self.check_renal_cutoff(
                    substitute_drug.generic_name,
                    patient_context.creatinine_clearance_ml_min,
                    patient_context.renal_impairment,
                )
                if renal_warning:
                    self.warnings.append(renal_warning)

        # Determine final deterministic verdict
        if self.errors:
            verdict = SafetyVerdict.UNSAFE
        elif self.warnings:
            verdict = SafetyVerdict.CONDITIONAL
        else:
            verdict = SafetyVerdict.SAFE

        return FirewallResult(
            verdict=verdict,
            warnings=self.warnings,
            errors=self.errors,
            blocked_rules=self.blocked_rules,
        )


def evaluate_drug_substitution(
    original_drug_info: Dict,
    substitute_drug_info: Dict,
    patient_context: Optional[Dict] = None,
) -> Dict:
    """
    Convenience wrapper for the deterministic safety firewall.

    Args:
        original_drug_info: Dict with original drug fields
        substitute_drug_info: Dict with substitute drug fields
        patient_context: Optional dict with synthetic patient parameters

    Returns:
        Dict with deterministic evaluation results
    """
    firewall = SafetyFirewall()

    orig_drug = DrugInfo(**original_drug_info)
    sub_drug = DrugInfo(**substitute_drug_info)

    patient_ctx = None
    if patient_context:
        patient_ctx = PatientContext(**patient_context)

    result = firewall.evaluate_substitution(orig_drug, sub_drug, patient_ctx)

    return {
        "verdict": result.verdict.value,
        "warnings": result.warnings,
        "errors": result.errors,
        "blocked_rules": result.blocked_rules,
        "is_safe": result.verdict == SafetyVerdict.SAFE,
        "requires_override": result.verdict == SafetyVerdict.CONDITIONAL,
        "is_blocked": result.verdict == SafetyVerdict.UNSAFE,
    }
