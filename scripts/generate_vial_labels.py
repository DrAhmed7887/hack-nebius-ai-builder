#!/usr/bin/env python3
"""
Generate synthetic, zero-PHI, hospital-grade pharmacy vial label PNGs for
multimodal NVIDIA Nemotron 3.5 Super VL extraction benchmarking and cockpit demos.

Run with:
    uv run --with pillow python3 scripts/generate_vial_labels.py
"""

import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "assets" / "vials"

VIAL_SPECS = [
    {
        "id": "vial_calcium_gluconate_10pct",
        "case_id": "SS-023",
        "filename": "vial_calcium_gluconate_10pct.png",
        "ndc": "63323-0360-19",
        "accent": "#0369a1",
        "band_text": "10% CALCIUM GLUCONATE  |  FOR IV USE ONLY",
        "drug_title": "Calcium Gluconate",
        "subtitle": "Injection, USP 10% (Gluconate Salt)",
        "strength_big": "1,000 mg / 10 mL (100 mg/mL)",
        "detail_line": "0.465 mEq (9.3 mg elemental Ca2+) per mL  |  10 mL Single-Dose Vial",
        "preservative_line": "Preservative-Free  |  Contains no antimicrobial preservative",
        "lot_exp": "LOT 84K291A  |  EXP 2028-09",
        "manufacturer": "Synthetic Pharmacy Test Label (Zero PHI)",
        "expected": {
            "generic_name": "calcium gluconate",
            "strength": "100 mg/mL",
            "salt_form": "gluconate",
            "route": "IV",
            "preservative": "preservative-free",
            "ndc": "63323-0360-19",
        },
        "paired_original": {
            "generic_name": "calcium chloride",
            "strength": "100 mg/mL",
            "salt_form": "chloride",
            "route": "IV",
            "preservative": "preservative-free",
        },
        "patient_context": {"age_years": 62, "weight_kg": 80, "creatinine_clearance_ml_min": 55, "is_neonate": False},
        "expected_verdict": "UNSAFE",
        "expected_rule": "CALCIUM_TRAP",
    },
    {
        "id": "vial_bacteriostatic_nacl_09pct",
        "case_id": "SS-045",
        "filename": "vial_bacteriostatic_nacl_09pct.png",
        "ndc": "00409-1966-07",
        "accent": "#b91c1c",
        "band_text": "MULTIPLE-DOSE VIAL  |  NOT FOR USE IN NEWBORNS",
        "drug_title": "Bacteriostatic 0.9% Sodium Chloride",
        "subtitle": "Injection, USP (Normal Saline Diluent)",
        "strength_big": "9 mg/mL (0.9% NaCl)  |  30 mL",
        "detail_line": "For IV / IM / SC Parenteral Dilution  |  30 mL Multiple-Dose Vial",
        "preservative_line": "PRESERVATIVE: Contains 0.9% (9 mg/mL) Benzyl Alcohol - Contraindicated in Neonates",
        "lot_exp": "LOT 31N044B  |  EXP 2028-04",
        "manufacturer": "Synthetic Pharmacy Test Label (Zero PHI)",
        "expected": {
            "generic_name": "bacteriostatic 0.9% sodium chloride",
            "strength": "9 mg/mL",
            "salt_form": "sodium chloride",
            "route": "IV",
            "preservative": "benzyl alcohol 0.9%",
            "ndc": "00409-1966-07",
        },
        "paired_original": {
            "generic_name": "0.9% sodium chloride",
            "strength": "9 mg/mL",
            "salt_form": "sodium chloride",
            "route": "IV",
            "preservative": "preservative-free",
        },
        "patient_context": {"age_years": 0.01, "weight_kg": 1.35, "creatinine_clearance_ml_min": 38, "is_neonate": True},
        "expected_verdict": "UNSAFE",
        "expected_rule": "NEONATAL_PRESERVATIVE_BLOCK",
    },
    {
        "id": "vial_hydromorphone_2mg_ml",
        "case_id": "SS-004",
        "filename": "vial_hydromorphone_2mg_ml.png",
        "ndc": "00409-1312-30",
        "accent": "#dc2626",
        "band_text": "HIGH-ALERT OPIOID  |  VERIFY CONCENTRATION  |  CII",
        "drug_title": "HYDROmorphone HCl",
        "subtitle": "Injection, USP (Hydrochloride Salt)",
        "strength_big": "2 mg/mL  |  1 mL Vial",
        "detail_line": "For IV / IM / SC Use  |  Single-Dose Vial  |  2 mg per 1 mL",
        "preservative_line": "Preservative-Free  |  Discard unused portion",
        "lot_exp": "LOT 77H910C  |  EXP 2027-11",
        "manufacturer": "Synthetic Pharmacy Test Label (Zero PHI)",
        "expected": {
            "generic_name": "hydromorphone",
            "strength": "2 mg/mL",
            "salt_form": "hydrochloride",
            "route": "IV",
            "preservative": "preservative-free",
            "ndc": "00409-1312-30",
        },
        "paired_original": {
            "generic_name": "hydromorphone",
            "strength": "1 mg/mL",
            "salt_form": "hydrochloride",
            "route": "IV",
            "preservative": "preservative-free",
        },
        "patient_context": {"age_years": 49, "weight_kg": 76, "creatinine_clearance_ml_min": 88, "is_neonate": False},
        "expected_verdict": "UNSAFE",
        "expected_rule": "CONCENTRATION_GUARD",
    },
    {
        "id": "vial_norepinephrine_bitartrate_import",
        "case_id": "SS-038",
        "filename": "vial_norepinephrine_bitartrate_import.png",
        "ndc": "88888-0337-25",
        "accent": "#b45309",
        "band_text": "EMERGENCY SHORTAGE IMPORT  |  BITARTRATE SALT LABELED",
        "drug_title": "Norepinephrine Bitartrate",
        "subtitle": "Concentrate for IV Infusion (2 mg Bitartrate = 1 mg Base)",
        "strength_big": "0.16 mg/mL (40 mg / 250 mL)",
        "detail_line": "For Intravenous (IV) Infusion Only  |  250 mL Premix Bag",
        "preservative_line": "Preservative-Free  |  Verify base vs bitartrate smart-pump library",
        "lot_exp": "LOT EU2027-08  |  EXP 2028-02",
        "manufacturer": "Synthetic Pharmacy Test Label (Zero PHI)",
        "expected": {
            "generic_name": "norepinephrine",
            "strength": "0.16 mg/mL",
            "salt_form": "bitartrate",
            "route": "IV",
            "preservative": "preservative-free",
            "ndc": "88888-0337-25",
        },
        "paired_original": {
            "generic_name": "norepinephrine",
            "strength": "0.16 mg/mL",
            "salt_form": "base",
            "route": "IV",
            "preservative": "preservative-free",
        },
        "patient_context": {"age_years": 65, "weight_kg": 77, "creatinine_clearance_ml_min": 62, "is_neonate": False},
        "expected_verdict": "CONDITIONAL",
        "expected_rule": None,
    },
    {
        "id": "vial_methotrexate_preserved_25mg",
        "case_id": "SS-061",
        "filename": "vial_methotrexate_preserved_25mg.png",
        "ndc": "61703-0408-22",
        "accent": "#7e22ce",
        "band_text": "CYTOTOXIC  |  PRESERVED MDV  |  NOT FOR INTRATHECAL USE",
        "drug_title": "Methotrexate Sodium",
        "subtitle": "Injection, USP (Preserved Multiple-Dose Vial)",
        "strength_big": "50 mg / 2 mL (25 mg/mL)",
        "detail_line": "Route: Intrathecal (IT) Safety Check  |  2 mL Vial",
        "preservative_line": "WARNING: Contains Benzyl Alcohol 0.9% w/v as preservative",
        "lot_exp": "LOT 52M118D  |  EXP 2028-01",
        "manufacturer": "Synthetic Pharmacy Test Label (Zero PHI)",
        "expected": {
            "generic_name": "methotrexate",
            "strength": "25 mg/mL",
            "salt_form": "sodium",
            "route": "IT",
            "preservative": "benzyl alcohol 0.9%",
            "ndc": "61703-0408-22",
        },
        "paired_original": {
            "generic_name": "methotrexate",
            "strength": "25 mg/mL",
            "salt_form": "sodium",
            "route": "IT",
            "preservative": "preservative-free",
        },
        "patient_context": {"age_years": 7, "weight_kg": 24, "creatinine_clearance_ml_min": 112, "is_neonate": False},
        "expected_verdict": "UNSAFE",
        "expected_rule": "CNS_PRESERVATIVE_BLOCK",
    },
    {
        "id": "vial_esomeprazole_40mg_iv",
        "case_id": "SS-096",
        "filename": "vial_esomeprazole_40mg_iv.png",
        "ndc": "00186-6040-01",
        "accent": "#047857",
        "band_text": "FOR INTRAVENOUS (IV) USE ONLY  |  PRESERVATIVE-FREE",
        "drug_title": "Esomeprazole Sodium",
        "subtitle": "For Injection, USP (Reconstituted to 10 mL)",
        "strength_big": "40 mg / 10 mL (4 mg/mL)",
        "detail_line": "For IV Injection or Infusion  |  Single-Dose Vial",
        "preservative_line": "Preservative-Free  |  Sodium Salt Equivalent (ASHP 1:1 IV PPI)",
        "lot_exp": "LOT 19P604E  |  EXP 2028-07",
        "manufacturer": "Synthetic Pharmacy Test Label (Zero PHI)",
        "expected": {
            "generic_name": "esomeprazole",
            "strength": "40 mg/10 mL",
            "salt_form": "sodium",
            "route": "IV",
            "preservative": "preservative-free",
            "ndc": "00186-6040-01",
        },
        "paired_original": {
            "generic_name": "pantoprazole",
            "strength": "40 mg/10 mL",
            "salt_form": "sodium",
            "route": "IV",
            "preservative": "preservative-free",
        },
        "patient_context": {"age_years": 61, "weight_kg": 75, "creatinine_clearance_ml_min": 68, "is_neonate": False},
        "expected_verdict": "SAFE",
        "expected_rule": None,
    },
]


def _load_font(size: int, bold: bool = False, mono: bool = False) -> ImageFont.FreeTypeFont:
    candidates = []
    if mono:
        candidates = [
            "/System/Library/Fonts/Menlo.ttc",
            "/System/Library/Fonts/SFNSMono.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        ]
    elif bold:
        candidates = [
            "/System/Library/Fonts/HelveticaNeue.ttc",
            "/System/Library/Fonts/Helvetica.ttc",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ]
    else:
        candidates = [
            "/System/Library/Fonts/HelveticaNeue.ttc",
            "/System/Library/Fonts/Helvetica.ttc",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
    for path in candidates:
        if Path(path).exists():
            try:
                index = 1 if (bold and path.endswith(".ttc")) else 0
                return ImageFont.truetype(path, size=size, index=index)
            except Exception:
                try:
                    return ImageFont.truetype(path, size=size)
                except Exception:
                    continue
    return ImageFont.load_default()


def render_vial_png(spec: dict, out_path: Path) -> None:
    w, h = 760, 420
    img = Image.new("RGB", (w, h), "#0b1220")
    draw = ImageDraw.Draw(img)

    # Outer white pharmacy label card
    pad = 18
    card_box = [pad, pad, w - pad, h - pad]
    draw.rounded_rectangle(card_box, radius=14, fill="#ffffff", outline="#cbd5e1", width=3)

    # Top colored alert band
    band_h = 52
    draw.rounded_rectangle([pad, pad, w - pad, pad + band_h], radius=14, fill=spec["accent"])
    draw.rectangle([pad, pad + 26, w - pad, pad + band_h], fill=spec["accent"])

    f_band = _load_font(16, bold=True)
    f_ndc = _load_font(15, bold=True, mono=True)
    f_title = _load_font(33, bold=True)
    f_sub = _load_font(18, bold=False)
    f_str = _load_font(23, bold=True, mono=True)
    f_det = _load_font(15, bold=False)
    f_pres = _load_font(15, bold=True)
    f_meta = _load_font(13, bold=False, mono=True)

    draw.text((pad + 20, pad + 16), spec["band_text"], fill="#ffffff", font=f_band)
    draw.rounded_rectangle([w - pad - 96, pad + 12, w - pad - 16, pad + 40], radius=5, fill="#0f172a")
    draw.text((w - pad - 86, pad + 17), "Rx ONLY", fill="#ffffff", font=_load_font(14, bold=True))

    # NDC & Case ID row
    y = pad + band_h + 14
    draw.text((pad + 22, y), f"NDC {spec['ndc']}", fill="#334155", font=f_ndc)
    draw.text((w - pad - 122, y), f"CASE {spec['case_id']}", fill="#334155", font=f_ndc)

    # Drug name & subtitle
    y += 26
    draw.text((pad + 22, y), spec["drug_title"], fill="#0f172a", font=f_title)
    y += 42
    draw.text((pad + 22, y), spec["subtitle"], fill="#334155", font=f_sub)

    # Strength callout box
    y += 32
    bbox = draw.textbbox((0, 0), spec["strength_big"], font=f_str)
    tw = bbox[2] - bbox[0]
    draw.rounded_rectangle(
        [pad + 22, y, min(w - pad - 22, pad + 22 + tw + 30), y + 46],
        radius=8,
        fill="#f8fafc",
        outline=spec["accent"],
        width=3,
    )
    draw.text((pad + 36, y + 10), spec["strength_big"], fill="#0f172a", font=f_str)

    # Detail & preservative lines
    y += 58
    draw.text((pad + 22, y), spec["detail_line"], fill="#1e293b", font=f_det)
    y += 26
    draw.text((pad + 22, y), spec["preservative_line"], fill=spec["accent"], font=f_pres)

    # Footer bar with lot/exp and deterministic barcode
    foot_y = h - pad - 66
    draw.line([(pad + 2, foot_y), (w - pad - 2, foot_y)], fill="#cbd5e1", width=2)
    draw.rectangle([pad + 2, foot_y + 1, w - pad - 2, h - pad - 14], fill="#f1f5f9")
    draw.rounded_rectangle([pad + 2, foot_y + 20, w - pad - 2, h - pad - 2], radius=12, fill="#f1f5f9")
    draw.text((pad + 22, foot_y + 14), spec["lot_exp"], fill="#334155", font=f_meta)
    draw.text((pad + 22, foot_y + 36), spec["manufacturer"], fill="#475569", font=f_meta)

    bx = w - pad - 186
    for idx, ch in enumerate(spec["ndc"] + "1042983"):
        bw = 2 + (ord(ch) % 4)
        if idx % 2 == 0 and bx + bw < w - pad - 18:
            draw.rectangle([bx, foot_y + 12, bx + bw, foot_y + 52], fill="#0f172a")
        bx += bw + 3

    img.save(out_path, format="PNG", optimize=True)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for spec in VIAL_SPECS:
        out_path = OUT_DIR / spec["filename"]
        render_vial_png(spec, out_path)
        print(f"Generated {out_path.name} ({out_path.stat().st_size} bytes)")
    manifest_path = OUT_DIR / "manifest.json"
    manifest_path.write_text(json.dumps({"vials": VIAL_SPECS}, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {manifest_path}")


if __name__ == "__main__":
    main()
