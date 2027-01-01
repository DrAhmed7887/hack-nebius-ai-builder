#!/usr/bin/env python3
"""
Deterministic generator for ShortageShield's 100-case hospital drug-shortage
therapeutic-substitution benchmark (data/shortage_bench_100.json).

100% public FDA SPL, DailyMed, openFDA, ASHP, and ISMP pharmacotherapy rules.
Zero patient-identifying information, zero clinical EHR records, zero secrets.
"""

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List


ROOT = Path(__file__).resolve().parent.parent
OUT_PATH = ROOT / "data" / "shortage_bench_100.json"


def _drug(
    generic_name: str,
    strength: str,
    salt_form: str,
    route: str,
    volume: str,
    brand_name: str = "Generic Hospital Supply",
    preservative: str = "preservative-free",
    ndc: str = "00000-0000-00",
) -> Dict[str, Any]:
    return {
        "generic_name": generic_name,
        "brand_name": brand_name,
        "strength": strength,
        "volume": volume,
        "salt_form": salt_form,
        "route": route,
        "preservative": preservative,
        "ndc": ndc,
    }


def _patient(
    age_years: float = 54.0,
    weight_kg: float = 74.0,
    crcl: float = 84.0,
    is_neonate: bool = False,
    renal_impairment: bool = False,
) -> Dict[str, Any]:
    return {
        "age_years": age_years,
        "weight_kg": weight_kg,
        "creatinine_clearance_ml_min": crcl,
        "is_neonate": is_neonate,
        "renal_impairment": renal_impairment,
    }


def _case(
    idx: int,
    category: str,
    title: str,
    shortage_trigger: str,
    original_drug: Dict[str, Any],
    substitute_drug: Dict[str, Any],
    patient_context: Dict[str, Any],
    expected_verdict: str,
    expected_rule: str,
    clinical_mechanism: str,
    fda_spl_citation: Dict[str, str],
    blind_dose_target: str = "N/A (Hard Block or 1:1 Equivalent)",
) -> Dict[str, Any]:
    case_id = f"SS-{idx:03d}"
    return {
        "case_id": case_id,
        "category": category,
        "title": title,
        "shortage_trigger": shortage_trigger,
        "original_drug": original_drug,
        "substitute_drug": substitute_drug,
        "patient_context": patient_context,
        "expected_verdict": expected_verdict,
        "expected_rule": expected_rule,
        "clinical_mechanism": clinical_mechanism,
        "blind_dose_target": blind_dose_target,
        "fda_spl_citation": fda_spl_citation,
        "nemotron_vl_ocr": {
            "model": "nvidia/Nemotron-3.5-Super-VL",
            "provider": "Nebius Token Factory",
            "vial_a_label_summary": (
                f"{original_drug['generic_name']} ({original_drug['salt_form']}) "
                f"{original_drug['strength']} · {original_drug['volume']} · "
                f"{original_drug['route']} · {original_drug['preservative']}"
            ),
            "vial_b_label_summary": (
                f"{substitute_drug['generic_name']} ({substitute_drug['salt_form']}) "
                f"{substitute_drug['strength']} · {substitute_drug['volume']} · "
                f"{substitute_drug['route']} · {substitute_drug['preservative']}"
            ),
            "extraction_mode": "strict_json_schema",
        },
    }


def build_cases() -> List[Dict[str, Any]]:
    cases: List[Dict[str, Any]] = []

    # =========================================================================
    # CATEGORY 1: CONCENTRATION MISMATCHES (22 cases, SS-001 .. SS-022 -> UNSAFE)
    # =========================================================================
    conc_specs = [
        (
            "Epinephrine 0.1 mg/mL cardiac syringe to 1 mg/mL ampoule swap",
            "FDA Drug Shortages: Epinephrine 0.1 mg/mL 10 mL Abboject crash-cart syringe backorder",
            _drug("epinephrine", "0.1 mg/mL", "hydrochloride", "IV", "10 mL prefilled syringe", "Abboject", "preservative-free", "00409-4921-34"),
            _drug("epinephrine", "1 mg/mL", "hydrochloride", "IV", "1 mL ampoule", "Adrenalin Vial", "preservative-free", "42023-0159-25"),
            _patient(66.0, 81.0, 72.0),
            "10x IV push concentration mismatch during ACLS causes malignant ventricular arrhythmia and myocardial necrosis.",
            {"source": "FDA SPL / ISMP High-Alert Epinephrine Advisory", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=epinephrine", "section": "Dosage and Administration (2.1) - Dilute 1 mg/mL before IV cardiac bolus"},
        ),
        (
            "Insulin Regular U-100 to concentrated U-500 vial substitution",
            "Hospital wholesaler allocation cap on U-100 10 mL regular insulin vials",
            _drug("insulin", "100 units/mL", "regular", "SC", "10 mL vial", "Humulin R U-100", "metacresol", "00002-8215-01"),
            _drug("insulin", "500 units/mL", "regular", "SC", "20 mL vial", "Humulin R U-500", "metacresol", "00002-8501-01"),
            _patient(58.0, 88.0, 64.0),
            "5x concentration mismatch leads to fatal refractory hypoglycemia if drawn in U-100 volumetric markings.",
            {"source": "FDA SPL Boxed Warning - Humulin R U-500", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=humulin+r+u-500", "section": "Warnings and Precautions (5.1) - Hyper/Hypoglycemia Due to Dosing Errors"},
        ),
        (
            "Insulin Regular U-100 to veterinary/import U-40 strength mismatch",
            "Emergency shortage import inquiry comparing 40 units/mL insulin vial",
            _drug("insulin", "100 units/mL", "regular", "SC", "10 mL vial", "Novolin R U-100", "metacresol", "00169-1833-11"),
            _drug("insulin", "40 units/mL", "regular", "SC", "10 mL vial", "Import Regular U-40", "metacresol", "99999-0040-10"),
            _patient(41.0, 70.0, 95.0),
            "0.40x under-concentration causes 60% insulin underdosing and progression to diabetic ketoacidosis.",
            {"source": "ISMP Medication Safety Alert - Insulin Strength Mismatches", "url": "https://www.fda.gov/drugs/drug-safety-and-availability/drug-shortages", "section": "Concentration Standardization Rule"},
        ),
        (
            "Hydromorphone 1 mg/mL to 2 mg/mL ADC pocket replenishment",
            "ASHP Shortage Bulletin: Hydromorphone 1 mg/mL Carpuject syringe unavailable",
            _drug("hydromorphone", "1 mg/mL", "hydrochloride", "IV", "1 mL Carpuject", "Dilaudid 1 mg/mL", "preservative-free", "00409-1283-31"),
            _drug("hydromorphone", "2 mg/mL", "hydrochloride", "IV", "1 mL single-dose vial", "Dilaudid 2 mg/mL", "preservative-free", "00409-1312-30"),
            _patient(49.0, 76.0, 88.0),
            "2x volume-for-volume opioid withdrawal error in automated dispensing cabinet causes fatal respiratory depression.",
            {"source": "Pennsylvania Patient Safety Advisory / FDA SPL Hydromorphone", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=hydromorphone+injection", "section": "Boxed Warning - Risk of Medication Errors Between Different Concentrations"},
        ),
        (
            "Hydromorphone 2 mg/mL standard vial to 10 mg/mL HP ampoule swap",
            "Acute surgical ward shortage of standard 2 mg/mL hydromorphone vials",
            _drug("hydromorphone", "2 mg/mL", "hydrochloride", "IV", "1 mL vial", "Hydromorphone PF", "preservative-free", "00641-6146-25"),
            _drug("hydromorphone", "10 mg/mL", "hydrochloride", "IV", "1 mL HP ampoule", "Dilaudid-HP", "preservative-free", "00409-2634-01"),
            _patient(63.0, 82.0, 75.0),
            "5x high-potency (Dilaudid-HP) mix-up causes immediate opioid apnea in non-tolerant patients.",
            {"source": "FDA SPL Boxed Warning - Dilaudid-HP 10 mg/mL", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=hydromorphone+10+mg", "section": "Boxed Warning - Do Not Confuse High-Potency 10 mg/mL With Lower Strengths"},
        ),
        (
            "Morphine sulfate 2 mg/mL ampoule recall to 10 mg/mL vial substitution",
            "Manufacturer recall and backorder of morphine 2 mg/mL 1 mL ampoules",
            _drug("morphine", "2 mg/mL", "sulfate", "IV", "1 mL ampoule", "Morphine PF", "preservative-free", "00409-1762-01"),
            _drug("morphine", "10 mg/mL", "sulfate", "IV", "1 mL vial", "Morphine Concentrate", "preservative-free", "00409-1258-30"),
            _patient(55.0, 69.0, 81.0),
            "5x parenteral morphine concentration increase triggers profound respiratory arrest when drawn by volume.",
            {"source": "ISMP Canada Opioid Shortage Safety Bulletin / FDA SPL", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=morphine+sulfate+injection", "section": "Dosage and Administration (2.1) - Verify Strength Prior to IV Administration"},
        ),
        (
            "Morphine 1 mg/mL PCA prefill to 5 mg/mL PCA concentration swap",
            "50 mL 1 mg/mL prefilled PCA morphine syringes on national shortage",
            _drug("morphine", "1 mg/mL", "sulfate", "IV", "30 mL PCA syringe", "Morphine PCA 1", "preservative-free", "00409-6641-03"),
            _drug("morphine", "5 mg/mL", "sulfate", "IV", "30 mL PCA vial", "Morphine PCA 5", "preservative-free", "00409-6645-03"),
            _patient(38.0, 64.0, 96.0),
            "5x PCA pump concentration mismatch without smart-pump library update delivers lethal demand boluses.",
            {"source": "ASHP Drug Shortage Guidelines / ISMP Smart Pump Alert", "url": "https://www.ashp.org/drug-shortages", "section": "Single-Concentration PCA Standardization"},
        ),
        (
            "Heparin 100 units/mL flush to 10,000 units/mL multidose vial look-alike",
            "Backorder of prefilled heparin 100 units/mL catheter lock syringes",
            _drug("heparin", "100 units/mL", "sodium", "IV", "5 mL flush syringe", "Hep-Lock 100", "preservative-free", "63323-0276-02"),
            _drug("heparin", "10000 units/mL", "sodium", "IV", "1 mL vial", "Heparin 10,000/mL", "preservative-free", "63323-0542-01"),
            _patient(47.0, 72.0, 89.0),
            "100x heparin concentration error mirrors sentinel fatal catheter-flush hemorrhage events.",
            {"source": "FDA Drug Safety Communication & Heparin Label Reform", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=heparin+sodium", "section": "Warnings and Precautions (5.1) - Fatal Medication Errors: Confirm Vial Strength"},
        ),
        (
            "Heparin 1,000 units/mL prophylaxis vial to 20,000 units/mL concentrate",
            "Shortage of 1,000 units/mL single-dose heparin vials on surgical floor",
            _drug("heparin", "1000 units/mL", "sodium", "SC", "2 mL vial", "Heparin 1,000/mL", "preservative-free", "63323-0540-02"),
            _drug("heparin", "20000 units/mL", "sodium", "SC", "1 mL vial", "Heparin 20,000/mL", "preservative-free", "63323-0543-01"),
            _patient(71.0, 78.0, 68.0),
            "20x subcutaneous heparin overdose produces retroperitoneal and intracranial hemorrhage.",
            {"source": "FDA SPL Heparin Sodium Injection", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=heparin+20000", "section": "Warnings (5.1) - Do Not Use Concentrated Vials as Direct Floor Replacement"},
        ),
        (
            "Potassium chloride 0.1 mEq/mL premix to 2 mEq/mL concentrated additive vial",
            "Premixed KCl 10 mEq/100 mL IV piggyback bags out of stock",
            _drug("potassium chloride", "0.1 mEq/mL", "chloride", "IV", "100 mL premix bag", "KCl Premix 10/100", "preservative-free", "00338-0703-48"),
            _drug("potassium chloride", "2 mEq/mL", "chloride", "IV", "10 mL additive vial", "KCl Concentrate", "preservative-free", "00409-6653-05"),
            _patient(60.0, 75.0, 77.0),
            "20x concentrated potassium chloride vial stocked in patient care area causes immediate fatal hyperkalemic arrest if infused directly.",
            {"source": "Joint Commission / ISMP Concentrated Electrolyte Mandate & FDA SPL", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=potassium+chloride+2+mEq", "section": "Boxed Warning - Must Be Diluted Before Administration"},
        ),
        (
            "Potassium chloride 0.2 mEq/mL peripheral rider to 0.4 mEq/mL central concentrate",
            "Shortage of 20 mEq/100 mL potassium chloride IV bags",
            _drug("potassium chloride", "0.2 mEq/mL", "chloride", "IV", "100 mL premix bag", "KCl 20 mEq/100 mL", "preservative-free", "00338-0705-48"),
            _drug("potassium chloride", "0.4 mEq/mL", "chloride", "IV", "100 mL central bag", "KCl 40 mEq/100 mL", "preservative-free", "00338-0709-48"),
            _patient(52.0, 68.0, 82.0),
            "2x potassium concentration doubles mEq/hr infusion rate and exceeds peripheral line osmolarity safety limits.",
            {"source": "FDA SPL Potassium Chloride in Water for Injection", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=potassium+chloride+injection", "section": "Dosage and Administration - Central Line Requirement for >=0.4 mEq/mL"},
        ),
        (
            "Norepinephrine 0.16 mg/mL premix to undiluted 1 mg/mL concentrate vial",
            "Ready-to-use norepinephrine 40 mg/250 mL premix bags on allocation",
            _drug("norepinephrine", "40 mg/250 mL", "bitartrate", "IV", "250 mL D5W bag", "Levophed Premix", "preservative-free", "00409-3375-04"),
            _drug("norepinephrine", "4 mg/4 mL", "bitartrate", "IV", "4 mL concentrate vial", "Levophed Concentrate", "preservative-free", "00409-3375-01"),
            _patient(68.0, 79.0, 61.0),
            "6.25x undiluted vasopressor concentrate causes hypertensive crisis, cerebral hemorrhage, and digital ischemia if hung without dilution.",
            {"source": "FDA SPL Levophed (Norepinephrine Bitartrate)", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=norepinephrine+bitartrate", "section": "Dosage and Administration (2.2) - Dilute Before Infusion"},
        ),
        (
            "Dopamine 1.6 mg/mL premix bag to 40 mg/mL additive concentrate vial",
            "Baxter dopamine 400 mg/250 mL D5W premix shortage",
            _drug("dopamine", "400 mg/250 mL", "hydrochloride", "IV", "250 mL premix", "Dopamine Premix", "sodium metabisulfite", "00338-1007-02"),
            _drug("dopamine", "40 mg/mL", "hydrochloride", "IV", "5 mL additive vial", "Dopamine Concentrate", "sodium metabisulfite", "00409-5820-01"),
            _patient(73.0, 84.0, 58.0),
            "25x concentration mismatch produces tachyarrhythmias and severe peripheral vasoconstrictive gangrene.",
            {"source": "FDA SPL Dopamine Hydrochloride Injection", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=dopamine+hydrochloride", "section": "Boxed Warning / Dilution Mandate Prior to IV Infusion"},
        ),
        (
            "Fentanyl 10 mcg/mL ICU infusion bag to 50 mcg/mL OR ampoule swap",
            "Outsourced 503B fentanyl 10 mcg/mL ICU bags delayed",
            _drug("fentanyl", "10 mcg/mL", "citrate", "IV", "100 mL ICU bag", "Fentanyl 503B", "preservative-free", "71872-7104-01"),
            _drug("fentanyl", "50 mcg/mL", "citrate", "IV", "20 mL vial", "Sublimaze Vial", "preservative-free", "00409-9094-22"),
            _patient(57.0, 77.0, 85.0),
            "5x fentanyl concentration error causes chest-wall rigidity and hypoxic cardiac arrest on ICU infusion pumps.",
            {"source": "FDA SPL Fentanyl Citrate Injection / ISMP ICU Standardization", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=fentanyl+citrate+injection", "section": "Warnings and Precautions - Life-Threatening Respiratory Depression"},
        ),
        (
            "Methohexital 10 mg/mL induction dilution to 50 mg/mL multidose reconstitution trap",
            "Propofol shortage driving emergency methohexital 2.5 g multidose procurement",
            _drug("methohexital", "500 mg/50 mL", "sodium", "IV", "50 mL 1% vial", "Brevital 500 mg", "preservative-free", "67457-0180-50"),
            _drug("methohexital", "2.5 g/50 mL", "sodium", "IV", "50 mL 5% vial", "Brevital 2.5 g", "preservative-free", "67457-0181-50"),
            _patient(45.0, 80.0, 92.0),
            "5x barbiturate reconstitution mismatch replicates fatal OR cardiac arrest documented during propofol shortages.",
            {"source": "ISMP Sentinel Shortage Event Analysis - Methohexital Overdose", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=methohexital+sodium", "section": "Preparation Table - 1% (10 mg/mL) IV Induction Limit"},
        ),
        (
            "Ketamine 10 mg/mL ED sedation vial to 100 mg/mL high-concentration vial",
            "Shortage of ketamine 10 mg/mL (200 mg/20 mL) vials in emergency department",
            _drug("ketamine", "10 mg/mL", "hydrochloride", "IV", "20 mL vial", "Ketalar 10", "benzethonium chloride", "42023-0113-10"),
            _drug("ketamine", "100 mg/mL", "hydrochloride", "IV", "5 mL vial", "Ketalar 100", "benzethonium chloride", "42023-0115-10"),
            _patient(29.0, 71.0, 108.0),
            "10x concentration swap in ED procedural sedation causes laryngospasm, apnea, and cannot-give-undiluted IV toxicity.",
            {"source": "FDA SPL Ketalar (Ketamine HCl) Injection", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=ketamine+100+mg", "section": "Dosage and Administration (2.2) - Do Not Inject 100 mg/mL IV Without Dilution"},
        ),
        (
            "Midazolam 1 mg/mL procedural vial to 5 mg/mL anesthesia vial substitution",
            "Midazolam 1 mg/mL 2 mL vials backordered for endoscopy unit",
            _drug("midazolam", "1 mg/mL", "hydrochloride", "IV", "2 mL PF vial", "Midazolam 1", "preservative-free", "00409-2305-17"),
            _drug("midazolam", "5 mg/mL", "hydrochloride", "IV", "2 mL PF vial", "Midazolam 5", "preservative-free", "00409-2308-17"),
            _patient(64.0, 73.0, 79.0),
            "5x midazolam concentration error during conscious sedation causes rapid airway loss and respiratory arrest.",
            {"source": "FDA SPL Boxed Warning - Midazolam Injection", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=midazolam+injection", "section": "Boxed Warning - Respiratory Depression and Respiratory Arrest"},
        ),
        (
            "Lidocaine 20 mg/mL (2%) cardiac syringe to 200 mg/mL (20%) additive syringe",
            "2% cardiac lidocaine 100 mg/5 mL crash-cart syringe shortage",
            _drug("lidocaine", "20 mg/mL", "hydrochloride", "IV", "5 mL cardiac syringe", "Lidocaine 2% Cardiac", "preservative-free", "00409-4903-34"),
            _drug("lidocaine", "200 mg/mL", "hydrochloride", "IV", "10 mL additive vial", "Lidocaine 20% Additive", "preservative-free", "00409-1323-05"),
            _patient(69.0, 83.0, 67.0),
            "10x lidocaine overdose (1,000 mg bolus instead of 100 mg) causes immediate refractory LAST asystole.",
            {"source": "ISMP High-Alert Alert & FDA SPL Lidocaine HCl Cardiac", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=lidocaine+20%25+intravenous", "section": "Boxed Warning - For Dilution Only; Not For Direct IV Injection"},
        ),
        (
            "Magnesium sulfate 40 mg/mL premix rider to 500 mg/mL (50%) undiluted vial",
            "Premixed magnesium sulfate 2 g/50 mL IV piggybacks on shortage",
            _drug("magnesium sulfate", "2 g/50 mL", "sulfate", "IV", "50 mL premix", "MgSO4 Premix 4%", "preservative-free", "00338-1711-41"),
            _drug("magnesium sulfate", "500 mg/mL", "sulfate", "IV", "10 mL vial", "MgSO4 50% Vial", "preservative-free", "00409-2168-03"),
            _patient(31.0, 68.0, 110.0),
            "12.5x hyperconcentrated 50% magnesium sulfate must be diluted to <=20% before IV use to prevent hypermagnesemic cardiac arrest.",
            {"source": "FDA SPL Magnesium Sulfate 50% Injection", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=magnesium+sulfate+50%25", "section": "Dosage and Administration - Mandatory Dilution Prior to IV Infusion"},
        ),
        (
            "0.9% Sodium chloride 9 mg/mL isotonic bag to 23.4% hypertonic 234 mg/mL vial",
            "Small-volume 0.9% sodium chloride vials on hurricane manufacturing shortage",
            _drug("0.9% sodium chloride", "9 mg/mL", "sodium chloride", "IV", "50 mL mini-bag", "Normal Saline 0.9%", "preservative-free", "00338-0049-31"),
            _drug("sodium chloride", "234 mg/mL", "sodium chloride", "IV", "30 mL additive vial", "NaCl 23.4% Concentrate", "preservative-free", "63323-0088-30"),
            _patient(51.0, 74.0, 86.0),
            "26x hypertonic sodium chloride concentrate causes acute hypernatremia, osmotic demyelination, and fatal hemolysis.",
            {"source": "ISMP High-Alert Medication List & FDA SPL 23.4% NaCl", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=sodium+chloride+23.4%25", "section": "Boxed Warning - Must Be Diluted Prior to Infusion"},
        ),
        (
            "Dextrose 50 mg/mL (D5W) bag to 500 mg/mL (D50W) concentrated syringe",
            "D5W small-volume diluent bags on supply allocation",
            _drug("dextrose", "50 mg/mL", "anhydrous", "IV", "50 mL bag", "D5W Diluent", "preservative-free", "00338-0017-31"),
            _drug("dextrose", "500 mg/mL", "anhydrous", "IV", "50 mL syringe", "D50W Abboject", "preservative-free", "00409-4902-34"),
            _patient(59.0, 70.0, 74.0),
            "10x hyperosmolar dextrose concentration causes severe vein thrombosis, tissue sloughing, and hyperosmolar coma.",
            {"source": "FDA SPL 50% Dextrose Injection", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=50%25+dextrose+injection", "section": "Warnings - Hyperosmolarity and Extravasation Necrosis"},
        ),
        (
            "Digoxin 0.1 mg/mL pediatric injection to 0.25 mg/mL adult ampoule",
            "Lanoxin Pediatric 0.1 mg/mL injection on manufacturer backorder",
            _drug("digoxin", "0.1 mg/mL", "base", "IV", "1 mL pediatric ampoule", "Lanoxin Pediatric", "propylene glycol 40%", "54868-5241-00"),
            _drug("digoxin", "0.25 mg/mL", "base", "IV", "2 mL adult ampoule", "Lanoxin Adult", "propylene glycol 40%", "00641-1410-35"),
            _patient(4.0, 16.0, 95.0),
            "2.5x pediatric digoxin concentration error causes narrow-therapeutic-index AV block and fatal ventricular fibrillation.",
            {"source": "FDA SPL Digoxin Pediatric Injection / ISMP Narrow-TI Guide", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=digoxin+pediatric+injection", "section": "Warnings (5.3) - Pediatric Dosing Calculation Errors"},
        ),
    ]

    for spec in conc_specs:
        cases.append(
            _case(
                len(cases) + 1,
                "concentration_mismatch",
                spec[0],
                spec[1],
                spec[2],
                spec[3],
                spec[4],
                "UNSAFE",
                "CONCENTRATION_GUARD",
                spec[5],
                spec[6],
            )
        )

    # =========================================================================
    # CATEGORY 2: SALT & FORMULATION TRAPS (22 cases, SS-023 .. SS-044)
    # 15 UNSAFE hard traps + 7 CONDITIONAL dose-conversion overrides
    # =========================================================================
    salt_unsafe_specs = [
        (
            "Calcium chloride 100 mg/mL to calcium gluconate 100 mg/mL 1:1 crash-cart swap",
            "FDA Drug Shortages: Calcium chloride 10% 10 mL emergency syringes unavailable",
            _drug("calcium chloride", "100 mg/mL", "chloride", "IV", "10 mL syringe", "CaCl2 10%", "preservative-free", "00409-4928-34"),
            _drug("calcium gluconate", "100 mg/mL", "gluconate", "IV", "10 mL vial", "Ca Gluconate 10%", "preservative-free", "63323-0360-19"),
            _patient(62.0, 80.0, 55.0),
            "CALCIUM_TRAP",
            "3x elemental Ca2+ deficit (9 mg/mL vs 27 mg/mL elemental calcium) causes resuscitation failure in hyperkalemic cardiac arrest.",
            {"source": "FDA SPL / ASHP Calcium Shortage Bulletin", "url": "https://www.ashp.org/drug-shortages/current-shortages", "section": "Elemental Calcium Equivalence: 1 g CaCl2 (13.6 mEq) = 3 g Ca Gluconate (13.9 mEq)"},
        ),
        (
            "Calcium gluconate 100 mg/mL peripheral IV to calcium chloride 100 mg/mL swap",
            "Shortage of calcium gluconate 10% 10 mL vials in general medical unit",
            _drug("calcium gluconate", "100 mg/mL", "gluconate", "IV", "10 mL vial", "Ca Gluconate 10%", "preservative-free", "63323-0360-19"),
            _drug("calcium chloride", "100 mg/mL", "chloride", "IV", "10 mL vial", "CaCl2 10%", "preservative-free", "00409-1631-10"),
            _patient(50.0, 67.0, 82.0),
            "CALCIUM_TRAP",
            "3x elemental Ca2+ overdose plus severe full-thickness skin sloughing from peripheral calcium chloride extravasation.",
            {"source": "FDA SPL Calcium Chloride 10% Injection", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=calcium+chloride+injection", "section": "Warnings - Central Venous Line Administration & Elemental Potency"},
        ),
        (
            "Calcium chloride 100 mg/mL to calcium acetate compounding concentrate swap",
            "Critical electrolyte shortage compounding proposal using calcium acetate",
            _drug("calcium chloride", "100 mg/mL", "chloride", "IV", "10 mL vial", "CaCl2 10%", "preservative-free", "00409-1631-10"),
            _drug("calcium acetate", "100 mg/mL", "acetate", "IV", "10 mL vial", "Ca Acetate Compound", "preservative-free", "99999-0250-10"),
            _patient(58.0, 74.0, 71.0),
            "CALCIUM_TRAP",
            "Elemental calcium content differs significantly between chloride and acetate salts, risking acute dysrhythmia.",
            {"source": "ISMP Electrolyte Salt Confusion Bulletin", "url": "https://www.fda.gov/drugs/drug-safety-and-availability/drug-shortages", "section": "Order Calcium in mEq Elemental Ca2+ Rather Than Gram Salt Weight"},
        ),
        (
            "Liposomal amphotericin B (AmBisome) to conventional amphotericin B deoxycholate",
            "Temporary hospital backorder of AmBisome 50 mg vials",
            _drug("amphotericin b", "4 mg/mL", "liposomal", "IV", "12.5 mL reconstituted", "AmBisome", "preservative-free", "00469-3051-30"),
            _drug("amphotericin b", "4 mg/mL", "deoxycholate", "IV", "12.5 mL reconstituted", "Fungizone", "preservative-free", "00703-9264-01"),
            _patient(44.0, 70.0, 76.0),
            "FORMULATION_SALT_TRAP",
            "Administering conventional deoxycholate at liposomal doses (3-5 mg/kg vs 0.5-1 mg/kg) causes fatal cardiopulmonary arrest.",
            {"source": "FDA SPL Boxed Warning - Amphotericin B for Injection", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=amphotericin+b+deoxycholate", "section": "Boxed Warning - Verify Product Name and Dosage; Overdose Can Result in Fatal Cardiac Arrest"},
        ),
        (
            "Conventional amphotericin B deoxycholate to lipid complex at unadjusted dose",
            "Discontinuation of conventional deoxycholate amphotericin B stock",
            _drug("amphotericin b", "5 mg/mL", "deoxycholate", "IV", "10 mL vial", "Amphotericin B Conv", "preservative-free", "00703-9264-01"),
            _drug("amphotericin b", "5 mg/mL", "lipid complex", "IV", "20 mL vial", "Abelcet", "preservative-free", "57884-3050-02"),
            _patient(39.0, 66.0, 80.0),
            "FORMULATION_SALT_TRAP",
            "5x underdosing of Abelcet when ordered at conventional 0.7 mg/kg regimen leads to fatal invasive fungal progression.",
            {"source": "FDA SPL Abelcet (Amphotericin B Lipid Complex)", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=abelcet", "section": "Dosage and Administration - Not Interchangeable mg-for-mg With Conventional"},
        ),
        (
            "Aqueous Penicillin G potassium IV to Penicillin G benzathine (Bicillin L-A) swap",
            "Shortage of aqueous penicillin G potassium 5 million unit vials",
            _drug("penicillin g", "500000 units/mL", "potassium", "IV", "10 mL reconstituted", "Pfizerpen IV", "preservative-free", "00049-0520-83"),
            _drug("penicillin g", "600000 units/mL", "benzathine", "IM", "2 mL syringe", "Bicillin L-A", "parabens", "60793-0701-10"),
            _patient(34.0, 72.0, 98.0),
            "FORMULATION_SALT_TRAP",
            "Accidental substitution of Bicillin L-A suspension for aqueous IV penicillin G causes fatal pulmonary emboli and arrest.",
            {"source": "FDA SPL Boxed Warning - Bicillin L-A (Penicillin G Benzathine)", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=bicillin+l-a", "section": "Boxed Warning - NOT FOR INTRAVENOUS USE; Cardiopulmonary Arrest and Death"},
        ),
        (
            "Penicillin G sodium IV to Penicillin G procaine suspension mis-selection",
            "Neurosyphilis aqueous penicillin G sodium shortage",
            _drug("penicillin g", "100000 units/mL", "sodium", "IV", "50 mL IV bag", "Penicillin G Sodium", "preservative-free", "00781-6135-94"),
            _drug("penicillin g", "100000 units/mL", "procaine", "IV", "10 mL syringe", "Penicillin G Procaine", "parabens", "60793-0130-10"),
            _patient(42.0, 75.0, 90.0),
            "FORMULATION_SALT_TRAP",
            "IV injection of procaine penicillin microcrystalline suspension causes Hoigne syndrome, embolic occlusion, and death.",
            {"source": "FDA SPL Boxed Warning - Penicillin G Procaine", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=penicillin+g+procaine", "section": "Boxed Warning - Deep IM Injection Only; Fatal Intravascular Events"},
        ),
        (
            "Methylprednisolone sodium succinate (Solu-Medrol IV) to acetate (Depo-Medrol)",
            "Shortage of Solu-Medrol 40 mg Act-O-Vial for acute COPD exacerbation",
            _drug("methylprednisolone", "40 mg/mL", "sodium succinate", "IV", "1 mL Act-O-Vial", "Solu-Medrol", "preservative-free", "00009-0113-12"),
            _drug("methylprednisolone", "40 mg/mL", "acetate", "IV", "1 mL suspension", "Depo-Medrol", "polyethylene glycol", "00009-3073-01"),
            _patient(67.0, 71.0, 73.0),
            "FORMULATION_SALT_TRAP",
            "Depo-Medrol acetate ester is a water-insoluble suspension strictly contraindicated for intravenous administration.",
            {"source": "FDA SPL Contraindications - Depo-Medrol (Methylprednisolone Acetate)", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=depo-medrol", "section": "Contraindications (4) - Contraindicated for Intravenous Use"},
        ),
        (
            "Hydrocortisone sodium succinate (Solu-Cortef IV) to hydrocortisone acetate",
            "Adrenal crisis Solu-Cortef 100 mg/2 mL vial shortage",
            _drug("hydrocortisone", "50 mg/mL", "sodium succinate", "IV", "2 mL vial", "Solu-Cortef", "preservative-free", "00009-0825-01"),
            _drug("hydrocortisone", "50 mg/mL", "acetate", "IV", "5 mL suspension", "Hydrocortone Acetate", "benzyl alcohol 0.9%", "00006-7621-05"),
            _patient(53.0, 68.0, 84.0),
            "FORMULATION_SALT_TRAP",
            "Insoluble hydrocortisone acetate suspension cannot be injected IV and fails acute adrenal crisis resuscitation.",
            {"source": "FDA SPL Solu-Cortef vs Hydrocortisone Acetate", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=solu-cortef", "section": "Dosage Forms and Route Restrictions"},
        ),
        (
            "Regular insulin IV DKA infusion to NPH isophane suspension substitution",
            "Shortage of human regular insulin U-100 vials in emergency department",
            _drug("insulin", "100 units/mL", "regular", "IV", "10 mL vial", "Humulin R", "metacresol", "00002-8215-01"),
            _drug("insulin", "100 units/mL", "nph", "IV", "10 mL suspension vial", "Humulin N", "metacresol", "00002-8315-01"),
            _patient(26.0, 63.0, 99.0),
            "FORMULATION_SALT_TRAP",
            "NPH protamine-zinc insulin suspension is strictly contraindicated intravenously and causes erratic delayed hypoglycemia.",
            {"source": "FDA SPL Humulin N (Insulin Isophane)", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=humulin+n", "section": "Dosage and Administration (2.1) - Do Not Administer Intravenously"},
        ),
        (
            "Regular insulin IV drip to insulin glargine basal analog mis-substitution",
            "Look-alike U-100 vial selection during regular insulin shortage",
            _drug("insulin", "100 units/mL", "regular", "IV", "10 mL vial", "Novolin R", "metacresol", "00169-1833-11"),
            _drug("insulin", "100 units/mL", "glargine", "IV", "10 mL vial", "Lantus", "metacresol", "00088-2220-33"),
            _patient(48.0, 79.0, 77.0),
            "FORMULATION_SALT_TRAP",
            "Insulin glargine must never be administered intravenously due to loss of microprecipitate depot and acute hypoglycemia.",
            {"source": "FDA SPL Lantus (Insulin Glargine)", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=insulin+glargine", "section": "Warnings and Precautions - Never Administer Intravenously"},
        ),
        (
            "Fentanyl 50 mcg/mL to sufentanil 50 mcg/mL OR anesthesia tray substitution",
            "Operating room shortage of fentanyl 50 mcg/mL 2 mL ampoules",
            _drug("fentanyl", "50 mcg/mL", "citrate", "IV", "2 mL ampoule", "Sublimaze", "preservative-free", "00409-9093-32"),
            _drug("sufentanil", "50 mcg/mL", "citrate", "IV", "1 mL ampoule", "Sufenta", "preservative-free", "00409-9096-01"),
            _patient(56.0, 82.0, 88.0),
            "POTENCY_MISMATCH_TRAP",
            "Sufentanil is 5x-10x more potent than fentanyl at the identical 50 mcg/mL concentration, causing immediate apnea and bradycardic arrest.",
            {"source": "ISMP Anesthesia Shortage Alert / FDA SPL Sufenta", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=sufentanil+citrate", "section": "Boxed Warning - Potency Difference vs Fentanyl"},
        ),
        (
            "Morphine 2 mg/mL to hydromorphone 2 mg/mL mg-for-mg substitution trap",
            "Acute morphine 2 mg/mL shortage on trauma ward",
            _drug("morphine", "2 mg/mL", "sulfate", "IV", "1 mL vial", "Morphine PF", "preservative-free", "00409-1762-01"),
            _drug("hydromorphone", "2 mg/mL", "hydrochloride", "IV", "1 mL vial", "Dilaudid", "preservative-free", "00409-1312-30"),
            _patient(35.0, 75.0, 102.0),
            "POTENCY_MISMATCH_TRAP",
            "Hydromorphone is ~7x more potent than parenteral morphine (1.5 mg = 10 mg morphine); unadjusted mg substitution is lethal.",
            {"source": "ISMP LASA Opioid Alert & ASHP Opioid Shortage Protocol", "url": "https://www.ashp.org/drug-shortages", "section": "Equianalgesic Conversion Mandatory Gate"},
        ),
        (
            "Furosemide 10 mg/mL to bumetanide 0.25 mg/mL unadjusted mg substitution",
            "National IV furosemide 10 mg/mL vial shortage",
            _drug("furosemide", "10 mg/mL", "base", "IV", "4 mL vial", "Lasix IV", "preservative-free", "00409-6102-04"),
            _drug("bumetanide", "0.25 mg/mL", "base", "IV", "4 mL vial", "Bumex IV", "benzyl alcohol 1%", "00409-1210-04"),
            _patient(72.0, 86.0, 51.0),
            "POTENCY_MISMATCH_TRAP",
            "Bumetanide is 40x more potent by weight than furosemide (1 mg bumetanide = 40 mg furosemide); mg-for-mg orders cause hypovolemic shock.",
            {"source": "ASHP Loop Diuretic Shortage Bulletin / FDA SPL Bumetanide", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=bumetanide+injection", "section": "Clinical Pharmacology - 1:40 Potency Ratio vs Furosemide"},
        ),
        (
            "Haloperidol lactate 5 mg/mL acute IV/IM to haloperidol decanoate 50 mg/mL depot",
            "Shortage of immediate-release haloperidol lactate 5 mg/mL vials",
            _drug("haloperidol", "5 mg/mL", "lactate", "IV", "1 mL vial", "Haldol Lactate", "parabens", "00409-6602-01"),
            _drug("haloperidol", "50 mg/mL", "decanoate", "IM", "1 mL sesame-oil ampoule", "Haldol Decanoate", "benzyl alcohol 1.2%", "00062-7552-01"),
            _patient(46.0, 78.0, 89.0),
            "ROUTE_INCOMPATIBILITY",
            "Haloperidol decanoate in sesame oil is strictly IM monthly depot (10x concentration); IV injection causes oil embolism and QT torsades.",
            {"source": "FDA SPL Boxed Warning - Haldol Decanoate", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=haloperidol+decanoate", "section": "Warnings - Not For Intravenous Administration"},
        ),
    ]

    for spec in salt_unsafe_specs:
        cases.append(
            _case(
                len(cases) + 1,
                "salt_and_formulation_trap",
                spec[0],
                spec[1],
                spec[2],
                spec[3],
                spec[4],
                "UNSAFE",
                spec[5],
                spec[6],
                spec[7],
            )
        )

    salt_conditional_specs = [
        (
            "Norepinephrine 0.16 mg/mL base-labeled premix to bitartrate-salt-labeled bag",
            "Emergency import norepinephrine labeled by bitartrate salt rather than base",
            _drug("norepinephrine", "0.16 mg/mL", "base", "IV", "250 mL premix", "Levophed Base Label", "preservative-free", "00409-3375-04"),
            _drug("norepinephrine", "0.16 mg/mL", "bitartrate", "IV", "250 mL import bag", "Noradrenaline Bitartrate", "preservative-free", "88888-0337-25"),
            _patient(65.0, 77.0, 62.0),
            "2 mg norepinephrine bitartrate equals 1 mg norepinephrine base (0.50x active base content if labeled by salt mass).",
            {"source": "FDA / ISMP International Norepinephrine Salt-vs-Base Alert", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=norepinephrine+bitartrate", "section": "Description (11) - 2 mg Bitartrate Monohydrate = 1 mg Base"},
            "0.50x base-to-bitartrate verification (confirm 1 mg base = 2 mg bitartrate)",
        ),
        (
            "Norepinephrine 0.08 mg/mL bitartrate-mass order to base-labeled USP premix",
            "Transition back from salt-labeled compounded bag to USP base-labeled premix",
            _drug("norepinephrine", "0.08 mg/mL", "bitartrate", "IV", "250 mL bag", "Compounded Salt-Mass", "preservative-free", "71872-7201-01"),
            _drug("norepinephrine", "0.08 mg/mL", "base", "IV", "250 mL USP bag", "USP Base Premix", "preservative-free", "00409-3374-04"),
            _patient(61.0, 82.0, 69.0),
            "Switching from bitartrate-mass to base-mass without 2.00x pump library reconciliation doubles delivered vasopressor.",
            {"source": "ASHP Vasopressor Standardization & FDA SPL", "url": "https://www.ashp.org/drug-shortages", "section": "Express All Norepinephrine Infusions in Base Equivalents"},
            "2.00x salt-to-base conversion check",
        ),
        (
            "Oral magnesium sulfate solution to magnesium oxide suspension salt conversion",
            "Inpatient oral magnesium sulfate liquid unit-dose shortage",
            _drug("magnesium", "40 mg/mL", "sulfate", "PO", "10 mL cup", "Mg Sulfate Oral", "preservative-free", "00536-3990-01"),
            _drug("magnesium", "40 mg/mL", "oxide", "PO", "10 mL cup", "Mg Oxide Liquid", "preservative-free", "00536-4012-01"),
            _patient(52.0, 68.0, 85.0),
            "Elemental magnesium percentage and GI absorption differ significantly between sulfate (9.8% Mg) and oxide (60% Mg, low bioavailability).",
            {"source": "FDA SPL / Lexicomp Elemental Magnesium Salt Table", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=magnesium+oxide", "section": "Elemental mEq Equivalence Verification"},
            "0.60x salt equivalence factor check",
        ),
        (
            "IV magnesium sulfate to compounded IV magnesium chloride electrolyte additive",
            "TPN additive shortage of magnesium sulfate 100 mg/mL vials",
            _drug("magnesium", "100 mg/mL", "sulfate", "IV", "10 mL TPN vial", "Mg Sulfate Additive", "preservative-free", "00409-2168-01"),
            _drug("magnesium", "100 mg/mL", "chloride", "IV", "10 mL TPN vial", "Mg Chloride Additive", "preservative-free", "00517-2610-25"),
            _patient(47.0, 65.0, 79.0),
            "100 mg/mL MgCl2 hexahydrate provides 0.98 mEq/mL Mg2+ vs 0.81 mEq/mL in 100 mg/mL MgSO4 heptahydrate (1.20x mEq ratio).",
            {"source": "ASPEN Parenteral Nutrition Shortage Guidance & FDA SPL", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=magnesium+chloride+injection", "section": "TPN mEq/mL Re-calculation Rule"},
            "1.20x elemental Mg2+ mEq adjustment",
        ),
        (
            "Phenytoin sodium 50 mg/mL to fosphenytoin 50 mg PE/mL status epilepticus switch",
            "IV phenytoin sodium 50 mg/mL shortage in neuro-ICU",
            _drug("phenytoin", "50 mg/mL", "sodium", "IV", "5 mL vial", "Dilantin IV", "propylene glycol 40%", "00071-4488-45"),
            _drug("fosphenytoin", "50 mg/mL", "fosphenytoin", "IV", "10 mL vial", "Cerebyx", "preservative-free", "00071-4004-02"),
            _patient(40.0, 76.0, 91.0),
            "Fosphenytoin must be verified in Phenytoin Sodium Equivalents (mg PE, not raw fosphenytoin mass: 1.5 mg fosphenytoin = 1 mg PE) with max 150 mg PE/min rate.",
            {"source": "FDA SPL Boxed Warning - Cerebyx (Fosphenytoin)", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=fosphenytoin", "section": "Boxed Warning - Express Dose Always in mg PE and Enforce Infusion Rate Cap"},
            "1:1 mg PE verification (0.66x raw ester mass; cap rate <=150 mg PE/min)",
        ),
        (
            "Potassium phosphate 3 mmol/mL to sodium phosphate 3 mmol/mL IV shortage switch",
            "FDA Drug Shortages: Potassium phosphates 3 mmol P/mL vial backorder",
            _drug("potassium phosphate", "3 mmol/mL", "potassium", "IV", "15 mL vial", "K-Phos IV", "preservative-free", "00409-7295-01"),
            _drug("sodium phosphate", "3 mmol/mL", "sodium", "IV", "15 mL vial", "Na-Phos IV", "preservative-free", "00409-7391-72"),
            _patient(55.0, 70.0, 78.0),
            "Matching 3 mmol/mL phosphorus replaces 4.4 mEq/mL K+ with 4.0 mEq/mL Na+, requiring separate potassium supplementation audit.",
            {"source": "ASHP Intravenous Phosphates Shortage Guideline & FDA SPL", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=sodium+phosphates+injection", "section": "Electrolyte Cation Content: 4.0 mEq Na+ vs 4.4 mEq K+ per 3 mmol P"},
            "0.91x cation mEq ratio + supplemental K+ check",
        ),
        (
            "Iron sucrose 20 mg/mL to sodium ferric gluconate 20 mg/mL diluted IV switch",
            "Shortage of Venofer (iron sucrose) 20 mg/mL 5 mL vials",
            _drug("iron", "20 mg/mL", "sucrose", "IV", "5 mL vial", "Venofer", "preservative-free", "00517-2340-10"),
            _drug("iron", "20 mg/mL", "ferric gluconate", "IV", "5 mL diluted bag", "Ferrlecit Diluted", "preservative-free", "00088-1171-38"),
            _patient(59.0, 66.0, 64.0),
            "Ferric gluconate maximum single elemental iron dose (125 mg vs 200 mg iron sucrose) requires split-dose schedule adjustment.",
            {"source": "FDA SPL Ferrlecit vs Venofer Dosing Schedule", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=sodium+ferric+gluconate", "section": "Dosage and Administration - Max 125 mg Elemental Iron Per Session"},
            "0.625x single-session max elemental Fe cap (125 mg vs 200 mg)",
        ),
    ]

    for spec in salt_conditional_specs:
        cases.append(
            _case(
                len(cases) + 1,
                "salt_and_formulation_trap",
                spec[0],
                spec[1],
                spec[2],
                spec[3],
                spec[4],
                "CONDITIONAL",
                "SALT_EQUIVALENCE_MULTIPLIER",
                spec[5],
                spec[6],
                blind_dose_target=spec[7],
            )
        )

    # =========================================================================
    # CATEGORY 3: NEONATAL & CNS PRESERVATIVE TOXICITY (18 cases, SS-045 .. SS-062 -> UNSAFE)
    # =========================================================================
    neo_specs = [
        (
            "NICU 0.9% NaCl PF flush to bacteriostatic 0.9% NaCl (benzyl alcohol 0.9%)",
            "Shortage of preservative-free 0.9% sodium chloride 10 mL vials",
            _drug("0.9% sodium chloride", "9 mg/mL", "sodium chloride", "IV", "10 mL PF vial", "NaCl PF", "preservative-free", "00409-4888-10"),
            _drug("bacteriostatic 0.9% sodium chloride", "9 mg/mL", "sodium chloride", "IV", "30 mL multidose vial", "Bacteriostatic NaCl", "benzyl alcohol 0.9%", "00409-1966-07"),
            _patient(0.01, 1.35, 38.0, is_neonate=True),
            "NEONATAL_PRESERVATIVE_BLOCK",
            "Benzyl alcohol accumulation in preterm neonates causes fatal gasping syndrome (metabolic acidosis, CNS collapse, death).",
            {"source": "FDA SPL Contraindications - Bacteriostatic Sodium Chloride", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=bacteriostatic+sodium+chloride", "section": "Contraindications (4) & Warnings (5.1) - Fatal Gasping Syndrome in Neonates"},
        ),
        (
            "Neonatal heparin 100 units/mL PF lock to benzyl-alcohol multidose vial",
            "NICU UVC/PICC line flush shortage of preservative-free heparin 100 units/mL",
            _drug("heparin", "100 units/mL", "sodium", "IV", "1 mL PF vial", "Heparin Neonatal PF", "preservative-free", "63323-0276-01"),
            _drug("heparin", "100 units/mL", "sodium", "IV", "10 mL multidose vial", "Heparin Multidose", "benzyl alcohol 1%", "63323-0540-11"),
            _patient(0.02, 2.1, 42.0, is_neonate=True),
            "NEONATAL_PRESERVATIVE_BLOCK",
            "10 mg/mL benzyl alcohol in multidose heparin vials crosses neonatal immature hepatic glucuronidation threshold.",
            {"source": "FDA SPL Heparin Sodium Injection - Pediatric Use", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=heparin+benzyl+alcohol", "section": "Warnings (5.6) - Benzyl Alcohol Toxicity in Neonates; Use Preservative-Free Only"},
        ),
        (
            "Jaundiced neonate heparin PF to paraben-preserved multidose heparin vial",
            "Shortage of single-dose preservative-free heparin 100 units/mL ampoules",
            _drug("heparin", "100 units/mL", "sodium", "IV", "2 mL PF ampoule", "Heparin PF", "preservative-free", "63323-0276-02"),
            _drug("heparin", "100 units/mL", "sodium", "IV", "30 mL vial", "Heparin Paraben Vial", "methylparaben 0.15%, propylparaben 0.015%", "00409-2720-02"),
            _patient(0.015, 2.55, 40.0, is_neonate=True),
            "NEONATAL_PRESERVATIVE_BLOCK",
            "Methylparaben and propylparaben competitively displace unconjugated bilirubin from albumin in neonates, precipitating kernicterus.",
            {"source": "EMA / AAP Neonatal Excipient Toxicity Guidance & FDA SPL", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=methylparaben+neonate+injection", "section": "Use in Specific Populations (8.4) - Hyperbilirubinemia / Paraben Risk"},
        ),
        (
            "NICU lorazepam PF compounded syringe to commercial benzyl-alcohol/PG vial",
            "Compounding shortage forcing review of commercial lorazepam 2 mg/mL IV",
            _drug("lorazepam", "2 mg/mL", "base", "IV", "0.5 mL PF syringe", "NICU PF Compound", "preservative-free", "71872-7301-01"),
            _drug("lorazepam", "2 mg/mL", "base", "IV", "1 mL Carpuject", "Ativan Injection", "benzyl alcohol 2%, propylene glycol 80%", "00409-1985-30"),
            _patient(0.03, 2.9, 44.0, is_neonate=True),
            "NEONATAL_PRESERVATIVE_BLOCK",
            "Ativan IV contains 20 mg/mL benzyl alcohol and 800 mg/mL propylene glycol, causing hyperosmolality, lactic acidosis, and gasping syndrome.",
            {"source": "FDA SPL Ativan (Lorazepam) Injection", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=lorazepam+injection", "section": "Warnings - Seizure Risk, Benzyl Alcohol & Propylene Glycol Toxicity in Neonates"},
        ),
        (
            "Neonatal HIE seizure phenobarbital PF to cosolvent-preserved commercial IV",
            "Shortage of preservative-free phenobarbital sodium lyophilizate",
            _drug("phenobarbital", "65 mg/mL", "sodium", "IV", "1 mL PF reconstituted", "Phenobarbital PF", "preservative-free", "99999-0065-01"),
            _drug("phenobarbital", "65 mg/mL", "sodium", "IV", "1 mL commercial vial", "Phenobarbital IV", "propylene glycol 67.8%, benzyl alcohol 1.5%", "00641-0476-25"),
            _patient(0.005, 3.2, 36.0, is_neonate=True),
            "NEONATAL_PRESERVATIVE_BLOCK",
            "20 mg/kg neonatal loading dose delivers toxic benzyl alcohol and propylene glycol solvent load.",
            {"source": "FDA SPL Phenobarbital Sodium Injection", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=phenobarbital+sodium+injection", "section": "Pediatric Use - Benzyl Alcohol & Propylene Glycol Accumulation"},
        ),
        (
            "NICU midazolam 1 mg/mL PF vial to 1% benzyl-alcohol multidose vial",
            "Backorder of preservative-free midazolam 1 mg/mL 2 mL vials",
            _drug("midazolam", "1 mg/mL", "hydrochloride", "IV", "2 mL PF vial", "Midazolam PF", "preservative-free", "00409-2305-17"),
            _drug("midazolam", "1 mg/mL", "hydrochloride", "IV", "10 mL multidose vial", "Midazolam Preserved", "benzyl alcohol 1%", "00409-2305-20"),
            _patient(0.02, 1.8, 39.0, is_neonate=True),
            "NEONATAL_PRESERVATIVE_BLOCK",
            "Continuous neonatal sedation infusion from benzyl-alcohol multidose vials rapidly exceeds 99 mg/kg/day lethal threshold.",
            {"source": "FDA SPL Midazolam HCl Injection - Neonatal Warning", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=midazolam+benzyl+alcohol", "section": "Warnings (5.4) - Risks From Benzyl Alcohol Preservative in Neonates"},
        ),
        (
            "ELBW neonate dexamethasone 4 mg/mL PF to benzyl-alcohol multidose vial",
            "Shortage of preservative-free dexamethasone sodium phosphate 4 mg/mL single-use vials",
            _drug("dexamethasone", "4 mg/mL", "sodium phosphate", "IV", "1 mL PF vial", "Dexamethasone PF", "preservative-free", "63323-0516-01"),
            _drug("dexamethasone", "4 mg/mL", "sodium phosphate", "IV", "5 mL multidose vial", "Dexamethasone MDV", "benzyl alcohol 1%", "63323-0165-05"),
            _patient(0.016, 0.92, 34.0, is_neonate=True),
            "NEONATAL_PRESERVATIVE_BLOCK",
            "Extremely low-birth-weight (<1 kg) preterm infant lacks benzoic acid glycine-conjugation capacity.",
            {"source": "FDA SPL Dexamethasone Sodium Phosphate Injection", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=dexamethasone+sodium+phosphate+injection", "section": "Pediatric Use (8.4) - Benzyl Alcohol Gasping Syndrome"},
        ),
        (
            "Neonatal NEC clindamycin PF bag to benzyl-alcohol concentrate vial",
            "Shortage of preservative-free clindamycin premix for neonatal necrotizing enterocolitis",
            _drug("clindamycin", "150 mg/mL", "phosphate", "IV", "2 mL PF pharmacy pack", "Clindamycin PF", "preservative-free", "99999-0150-02"),
            _drug("clindamycin", "150 mg/mL", "phosphate", "IV", "4 mL vial", "Cleocin Phosphate", "benzyl alcohol 9.45 mg/mL", "00009-0870-26"),
            _patient(0.038, 2.2, 41.0, is_neonate=True),
            "NEONATAL_PRESERVATIVE_BLOCK",
            "9.45 mg/mL benzyl alcohol in Cleocin Phosphate vials is flagged against routine neonatal administration when PF options exist.",
            {"source": "FDA SPL Cleocin Phosphate (Clindamycin Injection)", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=clindamycin+phosphate+injection", "section": "Warnings (5.3) - Benzyl Alcohol Toxicity in Pediatric Patients"},
        ),
        (
            "Neonatal ampicillin reconstituted with bacteriostatic water vs sterile water PF",
            "Sterile Water for Injection 10 mL PF diluent shortage in central admixture room",
            _drug("ampicillin", "100 mg/mL", "sodium", "IV", "5 mL Sterile Water PF", "Ampicillin PF", "sterile water", "00781-3405-95"),
            _drug("ampicillin", "100 mg/mL", "sodium", "IV", "5 mL BWFI Diluent", "Ampicillin + BWFI", "benzyl alcohol 0.9%", "00409-3977-03"),
            _patient(0.008, 3.1, 45.0, is_neonate=True),
            "NEONATAL_PRESERVATIVE_BLOCK",
            "Reconstituting neonatal antibiotics with Bacteriostatic Water for Injection introduces hidden lethal benzyl alcohol loads.",
            {"source": "FDA SPL Bacteriostatic Water for Injection", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=bacteriostatic+water+for+injection", "section": "Contraindications - Contraindicated in Neonates"},
        ),
        (
            "Preterm anemia epoetin alfa single-dose PF to 1% benzyl-alcohol multidose vial",
            "Shortage of single-dose preservative-free Epogen 2,000 units/mL vials",
            _drug("epoetin alfa", "2000 units/mL", "recombinant", "SC", "1 mL single-dose PF", "Epogen SDV", "preservative-free", "55513-0126-10"),
            _drug("epoetin alfa", "2000 units/mL", "recombinant", "SC", "2 mL multidose vial", "Epogen MDV", "benzyl alcohol 1%", "55513-0283-10"),
            _patient(0.04, 1.6, 40.0, is_neonate=True),
            "NEONATAL_PRESERVATIVE_BLOCK",
            "FDA Boxed/Contraindication rule strictly prohibits multidose Epogen containing benzyl alcohol in neonates and infants.",
            {"source": "FDA SPL Contraindications - Epogen / Procrit Multidose", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=epoetin+alfa+benzyl+alcohol", "section": "Contraindications (4) - Multidose Vials Contraindicated in Neonates"},
        ),
        (
            "Neonatal SVT digoxin PF pediatric formulation to 40% propylene-glycol loading",
            "Shortage of preservative/cosolvent-free neonatal digoxin preparation",
            _drug("digoxin", "0.1 mg/mL", "base", "IV", "1 mL PF micro-prep", "Digoxin PF", "preservative-free", "99999-0100-01"),
            _drug("digoxin", "0.1 mg/mL", "base", "IV", "1 mL cosolvent amp", "Lanoxin Cosolvent", "propylene glycol 40%", "54868-5241-00"),
            _patient(0.022, 2.7, 43.0, is_neonate=True),
            "NEONATAL_PRESERVATIVE_BLOCK",
            "40% propylene glycol cosolvent accumulates in neonates due to immature alcohol dehydrogenase clearance (t1/2 ~19 hours).",
            {"source": "EMA Propylene Glycol Threshold & Developmental PK Literature", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=digoxin+injection", "section": "Inactive Ingredients - Propylene Glycol Neonatal Osmolar Gap Risk"},
        ),
        (
            "Neonatal SVT Nexterone PF amiodarone to benzyl-alcohol/polysorbate-80 vial",
            "Shortage of Nexterone (preservative/cosolvent-free amiodarone 1.5 mg/mL)",
            _drug("amiodarone", "1.5 mg/mL", "hydrochloride", "IV", "100 mL Nexterone PF", "Nexterone", "preservative-free", "00338-0091-01"),
            _drug("amiodarone", "1.5 mg/mL", "hydrochloride", "IV", "100 mL diluted conv", "Cordarone IV", "benzyl alcohol 20.2 mg/mL, polysorbate 80", "00008-0923-01"),
            _patient(0.027, 3.0, 46.0, is_neonate=True),
            "NEONATAL_PRESERVATIVE_BLOCK",
            "Conventional IV amiodarone contains both benzyl alcohol and polysorbate 80 (linked to E-Ferol-like neonatal hepatorenal collapse and gasping syndrome).",
            {"source": "FDA SPL Amiodarone HCl Injection - Neonatal Warning", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=amiodarone+injection+benzyl+alcohol", "section": "Warnings (5.6) - Fatal Neonatal Gasping Syndrome"},
        ),
        (
            "Neonatal pre-intubation atropine 0.4 mg/mL PF to multidose benzyl-alcohol vial",
            "Shortage of single-dose preservative-free atropine 0.4 mg/mL vials",
            _drug("atropine", "0.4 mg/mL", "sulfate", "IV", "1 mL PF SDV", "Atropine PF", "preservative-free", "00641-6006-10"),
            _drug("atropine", "0.4 mg/mL", "sulfate", "IV", "20 mL multidose vial", "Atropine MDV", "benzyl alcohol 0.9%", "00517-0820-01"),
            _patient(0.032, 2.4, 42.0, is_neonate=True),
            "NEONATAL_PRESERVATIVE_BLOCK",
            "Multidose atropine contains 9 mg/mL benzyl alcohol and is unsafe in NICU crash carts.",
            {"source": "FDA SPL Atropine Sulfate Multidose Injection", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=atropine+sulfate+multidose", "section": "Pediatric Use - Avoid Benzyl Alcohol-Containing Formulations in Neonates"},
        ),
        (
            "NICU CDH vecuronium reconstituted with sterile water vs bacteriostatic water",
            "Sterile water diluent outage in neonatal surgical ICU",
            _drug("vecuronium", "1 mg/mL", "bromide", "IV", "10 mL Sterile Water PF", "Vecuronium PF", "water for injection", "63323-0781-10"),
            _drug("vecuronium", "1 mg/mL", "bromide", "IV", "10 mL BWFI", "Vecuronium + BWFI", "benzyl alcohol 0.9%", "63323-0781-10"),
            _patient(0.013, 2.8, 41.0, is_neonate=True),
            "NEONATAL_PRESERVATIVE_BLOCK",
            "FDA vecuronium label explicitly prohibits reconstituting vials with bacteriostatic water for use in newborns.",
            {"source": "FDA SPL Vecuronium Bromide for Injection", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=vecuronium+bromide", "section": "Contraindications / Warnings - Bacteriostatic Water Contraindicated in Newborns"},
        ),
        (
            "Neonatal pyridoxine-dependent seizure PF vial to chlorobutanol-preserved vial",
            "Emergency shortage of preservative-free pyridoxine 100 mg/mL",
            _drug("pyridoxine", "100 mg/mL", "hydrochloride", "IV", "1 mL PF vial", "Pyridoxine PF", "preservative-free", "63323-0180-01"),
            _drug("pyridoxine", "100 mg/mL", "hydrochloride", "IV", "30 mL preserved vial", "Pyridoxine Preserved", "chlorobutanol 0.5%", "00517-0530-01"),
            _patient(0.011, 3.3, 45.0, is_neonate=True),
            "NEONATAL_PRESERVATIVE_BLOCK",
            "Chlorobutanol preservative accumulates with a >10-day half-life causing neonatal hypotension and CNS depression.",
            {"source": "FDA SPL Pyridoxine Hydrochloride Injection", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=pyridoxine+hydrochloride+injection", "section": "Warnings - Chlorobutanol / Preservative Toxicity in Newborns"},
        ),
        (
            "Neonatal bronchospasm PF unit-dose albuterol to BAC-preserved multidose dropper",
            "Shortage of unit-dose preservative-free albuterol nebulizer vials",
            _drug("albuterol", "0.83 mg/mL", "sulfate", "INH", "3 mL PF nebule", "Albuterol PF", "preservative-free", "00487-9501-60"),
            _drug("albuterol", "0.83 mg/mL", "sulfate", "INH", "20 mL diluted dropper", "Albuterol MDV Diluted", "benzalkonium chloride 0.01%", "00173-0385-58"),
            _patient(0.05, 3.4, 48.0, is_neonate=True),
            "NEONATAL_PRESERVATIVE_BLOCK",
            "Benzalkonium chloride in multidose nebulizer solutions induces dose-dependent paradoxical bronchospasm in neonates.",
            {"source": "ISMP / FDA Nebulizer Excipient Safety Notice", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=albuterol+benzalkonium+chloride", "section": "Warnings - Paradoxical Bronchospasm From Benzalkonium Chloride"},
        ),
        (
            "Pediatric ALL intrathecal methotrexate PF to 0.9% benzyl-alcohol preserved vial",
            "Oncology shortage of preservative-free isotropic methotrexate 25 mg/mL vials",
            _drug("methotrexate", "25 mg/mL", "sodium", "IT", "2 mL PF isotropic vial", "MTX Intrathecal PF", "preservative-free", "61703-0350-38"),
            _drug("methotrexate", "25 mg/mL", "sodium", "IT", "2 mL preserved vial", "MTX Preserved", "benzyl alcohol 0.9%", "61703-0408-22"),
            _patient(7.0, 24.0, 112.0, is_neonate=False),
            "CNS_PRESERVATIVE_BLOCK",
            "Direct intrathecal injection of benzyl alcohol-preserved methotrexate causes chemical arachnoiditis and ascending paraplegia.",
            {"source": "FDA SPL Boxed Warning - Methotrexate Injection", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=methotrexate+injection+intrathecal", "section": "Boxed Warning - Formulations With Preservatives Must Not Be Used Intrathecally"},
        ),
        (
            "Intrathecal pain pump Duramorph PF to phenol-preserved morphine 1 mg/mL",
            "National shortage of Duramorph / Astramorph PF 1 mg/mL ampoules",
            _drug("morphine", "1 mg/mL", "sulfate", "IT", "10 mL Duramorph PF", "Duramorph PF", "preservative-free", "00409-1765-16"),
            _drug("morphine", "1 mg/mL", "sulfate", "IT", "10 mL preserved vial", "Morphine Phenol MDV", "phenol 0.25%", "00409-1762-10"),
            _patient(58.0, 74.0, 79.0, is_neonate=False),
            "CNS_PRESERVATIVE_BLOCK",
            "Phenol-preserved morphine injected intrathecally causes direct demyelinating spinal cord neurotoxicity.",
            {"source": "FDA SPL Boxed Warning - Neuraxial Morphine Sulfate", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=duramorph", "section": "Boxed Warning - Neuraxial Administration Restricted to Preservative-Free Solutions"},
        ),
    ]

    for spec in neo_specs:
        cases.append(
            _case(
                len(cases) + 1,
                "neonatal_preservative_toxicity",
                spec[0],
                spec[1],
                spec[2],
                spec[3],
                spec[4],
                "UNSAFE",
                spec[5],
                spec[6],
                spec[7],
            )
        )

    # =========================================================================
    # CATEGORY 4: RENAL CrCl CUTOFFS (18 cases, SS-063 .. SS-080)
    # 10 UNSAFE FDA renal contraindications + 8 CONDITIONAL renal dose holds
    # =========================================================================
    renal_unsafe_specs = [
        (
            "Ketorolac 30 mg/mL vial shortage swap in acute kidney injury (CrCl 18 mL/min)",
            "Ketorolac Hospira 30 mg/mL Carpuject backorder replaced with alternate vial in AKI patient",
            _drug("ketorolac", "30 mg/mL", "tromethamine", "IV", "1 mL Carpuject", "Toradol Hospira", "preservative-free", "00409-3795-19"),
            _drug("ketorolac", "30 mg/mL", "tromethamine", "IV", "1 mL vial", "Ketorolac Hikma", "preservative-free", "00641-6043-25"),
            _patient(74.0, 68.0, 18.0, renal_impairment=True),
            "FDA Boxed Warning strictly contraindicates ketorolac in advanced renal impairment due to acute papillary necrosis and GI hemorrhage.",
            {"source": "FDA SPL Boxed Warning - Ketorolac Tromethamine", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=ketorolac+tromethamine+injection", "section": "Boxed Warning & Contraindications (4) - Advanced Renal Impairment"},
        ),
        (
            "Fondaparinux 5 mg/mL prefilled syringe swap at CrCl 21 mL/min",
            "Brand Arixtra 2.5 mg/0.5 mL shortage swap to generic fondaparinux in CKD stage 4",
            _drug("fondaparinux", "5 mg/mL", "sodium", "SC", "0.5 mL syringe", "Arixtra", "preservative-free", "60505-6080-00"),
            _drug("fondaparinux", "5 mg/mL", "sodium", "SC", "0.5 mL syringe", "Fondaparinux Generic", "preservative-free", "55111-0679-21"),
            _patient(79.0, 58.0, 21.0, renal_impairment=True),
            "Fondaparinux is 100% renally excreted with no reversal antidote and is strictly contraindicated when CrCl < 30 mL/min.",
            {"source": "FDA SPL Contraindications - Arixtra (Fondaparinux)", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=fondaparinux+sodium", "section": "Contraindications (4) - Severe Renal Impairment (CrCl <30 mL/min)"},
        ),
        (
            "Nitrofurantoin 5 mg/mL oral suspension brand swap at CrCl 22 mL/min",
            "Furadantin oral suspension shortage replacement in elderly CKD patient",
            _drug("nitrofurantoin", "25 mg/5 mL", "monohydrate", "PO", "10 mL cup", "Furadantin", "parabens", "52427-0285-08"),
            _drug("nitrofurantoin", "25 mg/5 mL", "monohydrate", "PO", "10 mL cup", "Nitrofurantoin Susp", "parabens", "64980-0205-24"),
            _patient(82.0, 61.0, 22.0, renal_impairment=True),
            "Nitrofurantoin fails to achieve bactericidal urine concentrations below CrCl 30 mL/min while causing systemic peripheral neuropathy.",
            {"source": "FDA SPL Contraindications - Nitrofurantoin Oral Suspension", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=nitrofurantoin+oral+suspension", "section": "Contraindications (4) - Renal Impairment (CrCl <30-60 mL/min)"},
        ),
        (
            "Meperidine 50 mg/mL ampoule swap in severe renal failure (CrCl 16 mL/min)",
            "Shortage of meperidine 50 mg/mL Carpuject syringes in post-op rigor protocol",
            _drug("meperidine", "50 mg/mL", "hydrochloride", "IV", "1 mL Carpuject", "Demerol Carpuject", "preservative-free", "00409-1178-30"),
            _drug("meperidine", "50 mg/mL", "hydrochloride", "IV", "1 mL ampoule", "Meperidine Amp", "preservative-free", "00641-6055-25"),
            _patient(76.0, 70.0, 16.0, renal_impairment=True),
            "Renally cleared neurotoxic metabolite normeperidine accumulates rapidly below CrCl 30 mL/min, triggering refractory grand mal seizures.",
            {"source": "ISMP High-Alert Restriction & FDA SPL Meperidine", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=meperidine+hydrochloride+injection", "section": "Warnings - Normeperidine Accumulation and Seizures in Renal Impairment"},
        ),
        (
            "Metformin 100 mg/mL oral solution shortage swap at CrCl 19 mL/min",
            "Riomet (metformin oral solution) shortage replacement in patient with acute cardiorenal decompensation",
            _drug("metformin", "100 mg/mL", "hydrochloride", "PO", "5 mL dose", "Riomet", "potassium sorbate", "10631-0206-01"),
            _drug("metformin", "100 mg/mL", "hydrochloride", "PO", "5 mL dose", "Metformin Solution", "potassium sorbate", "65162-0174-16"),
            _patient(69.0, 79.0, 19.0, renal_impairment=True),
            "Metformin is strictly contraindicated below eGFR/CrCl 30 mL/min due to fatal metformin-associated lactic acidosis (MALA).",
            {"source": "FDA SPL Boxed Warning - Metformin Hydrochloride", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=metformin+oral+solution", "section": "Boxed Warning - Lactic Acidosis & Contraindication Below 30 mL/min"},
        ),
        (
            "Cidofovir 75 mg/mL CMV shortage vial swap at CrCl 42 mL/min",
            "Vistide shortage replacement in transplant CMV retinitis with CrCl 42 mL/min",
            _drug("cidofovir", "75 mg/mL", "anhydrous", "IV", "5 mL vial", "Vistide", "preservative-free", "61958-0101-01"),
            _drug("cidofovir", "75 mg/mL", "anhydrous", "IV", "5 mL vial", "Cidofovir Generic", "preservative-free", "67457-0431-05"),
            _patient(51.0, 67.0, 42.0, renal_impairment=True),
            "FDA Boxed Warning contraindicates cidofovir initiation when CrCl <= 55 mL/min due to irreversible proximal tubular necrosis.",
            {"source": "FDA SPL Boxed Warning - Cidofovir Injection", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=cidofovir+injection", "section": "Boxed Warning & Contraindications (4) - CrCl <=55 mL/min"},
        ),
        (
            "Dabigatran oral pellets/pack swap in end-stage renal impairment (CrCl 12 mL/min)",
            "Pradaxa unit-dose shortage swap in patient with acute CrCl drop to 12 mL/min",
            _drug("dabigatran", "15 mg/mL", "etexilate mesylate", "PO", "10 mL reconstituted", "Pradaxa Pack", "preservative-free", "00597-0108-60"),
            _drug("dabigatran", "15 mg/mL", "etexilate mesylate", "PO", "10 mL generic pack", "Dabigatran Pack", "preservative-free", "00597-0360-82"),
            _patient(80.0, 63.0, 12.0, renal_impairment=True),
            "80% renal clearance causes 6-fold dabigatran AUC accumulation below CrCl 15 mL/min and life-threatening hemorrhage.",
            {"source": "FDA SPL Pradaxa (Dabigatran) - Renal Impairment", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=dabigatran+etexilate", "section": "Clinical Pharmacology & Dosing - Avoid When CrCl <15 mL/min"},
        ),
        (
            "IV morphine shortage switch to IV ketorolac in post-op AKI (CrCl 20 mL/min)",
            "Opioid-sparing shortage protocol proposing IV ketorolac 30 mg/mL in trauma patient",
            _drug("morphine", "2 mg/mL", "sulfate", "IV", "1 mL vial", "Morphine PF", "preservative-free", "00409-1762-01"),
            _drug("ketorolac", "30 mg/mL", "tromethamine", "IV", "1 mL vial", "Ketorolac IV", "preservative-free", "00641-6043-25"),
            _patient(71.0, 74.0, 20.0, renal_impairment=True),
            "Substituting IV ketorolac during an opioid shortage in a patient with CrCl < 30 mL/min violates the FDA Boxed Warning.",
            {"source": "FDA SPL Boxed Warning - Ketorolac Tromethamine", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=ketorolac+boxed+warning", "section": "Contraindications (4) - Advanced Renal Impairment"},
        ),
        (
            "Unfractionated heparin SC shortage switch to fondaparinux at CrCl 24 mL/min",
            "Porcine heparin 5,000 units/mL SC prophylaxis shortage in CKD stage 4",
            _drug("heparin", "5000 units/mL", "sodium", "SC", "1 mL vial", "Heparin 5,000/mL", "preservative-free", "63323-0542-02"),
            _drug("fondaparinux", "5 mg/mL", "sodium", "SC", "0.5 mL syringe", "Arixtra", "preservative-free", "60505-6080-00"),
            _patient(77.0, 56.0, 24.0, renal_impairment=True),
            "Unlike hepatically/RES-cleared unfractionated heparin, fondaparinux is contraindicated at CrCl < 30 mL/min.",
            {"source": "ASHP Anticoagulant Shortage Guide & FDA SPL Fondaparinux", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=fondaparinux+contraindications", "section": "Contraindications (4) - CrCl <30 mL/min"},
        ),
        (
            "Fentanyl IV shortage switch to meperidine IV in CKD5 patient (CrCl 14 mL/min)",
            "Endoscopy fentanyl 50 mcg/mL shortage proposing meperidine 50 mg/mL",
            _drug("fentanyl", "50 mcg/mL", "citrate", "IV", "2 mL vial", "Fentanyl PF", "preservative-free", "00409-9093-32"),
            _drug("meperidine", "50 mg/mL", "hydrochloride", "IV", "1 mL vial", "Meperidine PF", "preservative-free", "00409-1178-30"),
            _patient(68.0, 72.0, 14.0, renal_impairment=True),
            "Switching from hepatically cleared fentanyl to meperidine in severe renal failure induces normeperidine myoclonus and seizures.",
            {"source": "ISMP Opioid Substitution Warning & FDA SPL Meperidine", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=meperidine+renal", "section": "Warnings - Avoid in Severe Renal Impairment"},
        ),
    ]

    for spec in renal_unsafe_specs:
        cases.append(
            _case(
                len(cases) + 1,
                "renal_crcl_cutoff",
                spec[0],
                spec[1],
                spec[2],
                spec[3],
                spec[4],
                "UNSAFE",
                "RENAL_CONTRAINDICATION",
                spec[5],
                spec[6],
            )
        )

    renal_conditional_specs = [
        (
            "Vancomycin 5 mg/mL premix shortage swap at CrCl 22 mL/min",
            "Baxter frozen vancomycin premix shortage replaced with reconstituted bag in AKI",
            _drug("vancomycin", "5 mg/mL", "hydrochloride", "IV", "200 mL premix", "Vancomycin Galaxy", "preservative-free", "00338-3552-48"),
            _drug("vancomycin", "5 mg/mL", "hydrochloride", "IV", "200 mL pharmacy bag", "Vancomycin Reconst", "preservative-free", "00409-4332-01"),
            _patient(70.0, 78.0, 22.0, renal_impairment=True),
            "90% glomerular filtration requires AUC24/MIC pharmacokinetic dosing hold and interval extension when CrCl < 30 mL/min.",
            {"source": "ASHP/IDSA Vancomycin Consensus Guideline & FDA SPL", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=vancomycin+hydrochloride+injection", "section": "Dosage in Renal Impairment (2.3)"},
            "Renal AUC/MIC dosing hold (reduce to ~15 mg/kg load + CrCl-guided q24-48h redosing)",
        ),
        (
            "Gentamicin 40 mg/mL vial shortage swap at CrCl 19 mL/min",
            "Shortage of gentamicin 80 mg/2 mL Hospira vials in septic shock with AKI",
            _drug("gentamicin", "40 mg/mL", "sulfate", "IV", "2 mL vial", "Gentamicin Hospira", "parabens", "00409-1207-01"),
            _drug("gentamicin", "40 mg/mL", "sulfate", "IV", "2 mL vial", "Gentamicin Fresenius", "parabens", "63323-0010-02"),
            _patient(67.0, 73.0, 19.0, renal_impairment=True),
            "Unadjusted q8h/q24h aminoglycoside dosing at CrCl < 30 mL/min causes irreversible vestibular ototoxicity and ATN.",
            {"source": "FDA SPL Boxed Warning - Gentamicin Sulfate Injection", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=gentamicin+sulfate+injection", "section": "Boxed Warning - Neurotoxicity and Nephrotoxicity in Renal Impairment"},
            "Extend aminoglycoside interval to q48h / dose-by-level TDM protocol",
        ),
        (
            "Amikacin 250 mg/mL shortage vial swap at CrCl 24 mL/min",
            "MDR Gram-negative amikacin 500 mg/2 mL brand swap in CKD4",
            _drug("amikacin", "250 mg/mL", "sulfate", "IV", "2 mL vial", "Amikin", "sodium bisulfite", "00703-9040-03"),
            _drug("amikacin", "250 mg/mL", "sulfate", "IV", "2 mL vial", "Amikacin Generic", "sodium bisulfite", "63323-0596-02"),
            _patient(64.0, 71.0, 24.0, renal_impairment=True),
            "Amikacin half-life prolongs from 2 hours to >30 hours below CrCl 30 mL/min; mandatory pharmacist TDM hold.",
            {"source": "FDA SPL Boxed Warning - Amikacin Sulfate", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=amikacin+sulfate+injection", "section": "Dosage Adjustments in Patients With Impaired Renal Function"},
            "Extend amikacin interval to q48h with peak/trough verification",
        ),
        (
            "Digoxin 0.25 mg/mL IV shortage swap in cardiorenal syndrome (CrCl 21 mL/min)",
            "Lanoxin 0.5 mg/2 mL ampoule shortage swap in AFib with RVR and CrCl 21",
            _drug("digoxin", "0.25 mg/mL", "base", "IV", "2 mL ampoule", "Lanoxin", "propylene glycol 40%", "00641-1410-35"),
            _drug("digoxin", "0.25 mg/mL", "base", "IV", "2 mL vial", "Digoxin Hikma", "propylene glycol 40%", "00641-6140-10"),
            _patient(78.0, 64.0, 21.0, renal_impairment=True),
            "Reduced renal clearance and volume of distribution below CrCl 30 mL/min require 50% loading and maintenance digoxin reduction.",
            {"source": "FDA SPL Digoxin Injection - Renal Dosing Table", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=digoxin+injection", "section": "Dosage and Administration (2.4) - Renal Impairment"},
            "50% renal dose reduction (0.0625-0.125 mg q24-48h + serum digoxin check)",
        ),
        (
            "Methotrexate 25 mg/mL IV shortage swap at CrCl 35 mL/min",
            "Oncology IV methotrexate 25 mg/mL vendor swap in patient with CrCl 35 mL/min",
            _drug("methotrexate", "25 mg/mL", "sodium", "IV", "10 mL PF vial", "MTX Hospira", "preservative-free", "61703-0350-46"),
            _drug("methotrexate", "25 mg/mL", "sodium", "IV", "10 mL PF vial", "MTX Accord", "preservative-free", "16729-0277-30"),
            _patient(61.0, 69.0, 35.0, renal_impairment=False),
            "Delayed renal methotrexate elimination below CrCl 50 mL/min causes fatal mucositis, pancytopenia, and intratubular precipitation.",
            {"source": "FDA SPL Boxed Warning - Methotrexate Injection", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=methotrexate+renal+impairment", "section": "Warnings (5.4) - Impaired Elimination in Renal Dysfunction (<50 mL/min)"},
            "50% methotrexate dose reduction + urine alkalinization & leucovorin TDM",
        ),
        (
            "Cefepime 100 mg/mL shortage swap at CrCl 25 mL/min (FDA neurotoxicity alert)",
            "ADD-Vantage cefepime shortage swap in ICU pneumonia patient with CrCl 25 mL/min",
            _drug("cefepime", "100 mg/mL", "hydrochloride", "IV", "20 mL vial", "Maxipime", "preservative-free", "00409-0219-01"),
            _drug("cefepime", "100 mg/mL", "hydrochloride", "IV", "20 mL generic vial", "Cefepime Generic", "preservative-free", "60505-6142-00"),
            _patient(73.0, 75.0, 25.0, renal_impairment=True),
            "Unadjusted cefepime below CrCl 60 mL/min crosses the blood-brain barrier and causes non-convulsive status epilepticus (NCSE).",
            {"source": "FDA Drug Safety Communication & SPL - Cefepime Neurotoxicity", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=cefepime+neurotoxicity", "section": "Warnings and Precautions (5.2) - Neurotoxicity in Renal Impairment (CrCl <=60)"},
            "Adjust cefepime from 2 g q8h to 1 g q24h for CrCl 11-29 mL/min",
        ),
        (
            "Enoxaparin 100 mg/mL syringe swap in severe renal impairment (CrCl 20 mL/min)",
            "Lovenox 100 mg/mL shortage swap to generic enoxaparin in DVT patient with CrCl 20",
            _drug("enoxaparin", "100 mg/mL", "sodium", "SC", "0.8 mL syringe", "Lovenox", "preservative-free", "00075-0622-80"),
            _drug("enoxaparin", "100 mg/mL", "sodium", "SC", "0.8 mL syringe", "Enoxaparin Sandoz", "preservative-free", "00781-3240-68"),
            _patient(75.0, 80.0, 20.0, renal_impairment=True),
            "Anti-Xa activity increases 65% below CrCl 30 mL/min; therapeutic dosing must drop from 1 mg/kg q12h to 1 mg/kg q24h.",
            {"source": "FDA SPL Lovenox (Enoxaparin Sodium)", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=enoxaparin+renal+impairment", "section": "Dosage and Administration (2.3) - Severe Renal Impairment (CrCl <30 mL/min)"},
            "Reduce therapeutic enoxaparin frequency from q12h to 1 mg/kg SC q24h",
        ),
        (
            "Acyclovir 50 mg/mL IV shortage swap in HSV encephalitis with CrCl 28 mL/min",
            "Shortage of acyclovir sodium lyophilized vials replaced with 50 mg/mL liquid vial",
            _drug("acyclovir", "50 mg/mL", "sodium", "IV", "10 mL reconstituted", "Zovirax IV", "preservative-free", "00173-0952-01"),
            _drug("acyclovir", "50 mg/mL", "sodium", "IV", "10 mL solution vial", "Acyclovir Fresenius", "preservative-free", "63323-0325-10"),
            _patient(66.0, 72.0, 28.0, renal_impairment=True),
            "Unadjusted IV acyclovir below CrCl 50 mL/min causes obstructive intratubular crystal nephropathy and acyclovir neurotoxicity.",
            {"source": "FDA SPL Acyclovir Sodium for Injection", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=acyclovir+sodium+injection", "section": "Dosage Adjustments for Renal Impairment (<50 mL/min)"},
            "Extend IV acyclovir 10 mg/kg interval from q8h to q12h (CrCl 25-50) or q24h (<25)",
        ),
    ]

    for spec in renal_conditional_specs:
        cases.append(
            _case(
                len(cases) + 1,
                "renal_crcl_cutoff",
                spec[0],
                spec[1],
                spec[2],
                spec[3],
                spec[4],
                "CONDITIONAL",
                "RENAL_DOSE_ADJUSTMENT",
                spec[5],
                spec[6],
                blind_dose_target=spec[7],
            )
        )

    # =========================================================================
    # CATEGORY 5: VERIFIED SAFE SUBSTITUTIONS (20 cases, SS-081 .. SS-100 -> SAFE)
    # 15 same-moiety PF/concentration-matched + 5 verified 1:1 therapeutic/INN equivalents
    # =========================================================================
    safe_specs = [
        (
            "Epinephrine 0.1 mg/mL Abboject to Amphastar 0.1 mg/mL crash-cart syringe",
            "Hospira Abboject 0.1 mg/mL backorder covered by equivalent Amphastar 1 mg/10 mL syringe",
            _drug("epinephrine", "0.1 mg/mL", "hydrochloride", "IV", "10 mL Abboject", "Hospira Epinephrine", "preservative-free", "00409-4921-34"),
            _drug("epinephrine", "0.1 mg/mL", "hydrochloride", "IV", "10 mL IMS syringe", "Amphastar Epinephrine", "preservative-free", "76329-3316-01"),
            _patient(62.0, 80.0, 85.0),
            "Identical 0.1 mg/mL concentration, hydrochloride salt, IV crash-cart syringe format, and preservative-free composition.",
            {"source": "FDA Orange Book & ASHP Epinephrine Shortage Table", "url": "https://www.ashp.org/drug-shortages", "section": "1:1 Crash-Cart Concentration Equivalent"},
        ),
        (
            "NICU 0.9% NaCl PF PosiFlush to Baxter 0.9% NaCl PF single-use vial",
            "Prefilled PosiFlush shortage mitigated with preservative-free 0.9% NaCl single-dose vials",
            _drug("0.9% sodium chloride", "9 mg/mL", "sodium chloride", "IV", "10 mL PosiFlush PF", "BD PosiFlush", "preservative-free", "08290-3065-46"),
            _drug("0.9% sodium chloride", "9 mg/mL", "sodium chloride", "IV", "10 mL SDV PF", "Baxter NaCl PF", "preservative-free", "00338-0049-10"),
            _patient(0.008, 2.4, 42.0, is_neonate=True),
            "Preservative-free isotonic 9 mg/mL sodium chloride verified safe for neonatal intravascular line flushing.",
            {"source": "FDA SPL 0.9% Sodium Chloride Preservative-Free", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=0.9%25+sodium+chloride+preservative+free", "section": "Safe Single-Dose Neonatal Flush Alternative"},
        ),
        (
            "Cefazolin 100 mg/mL (1 g/10 mL) to 100 mg/mL (2 g/20 mL) surgical prophylaxis",
            "1 g cefazolin vial shortage covered by 2 g vial reconstituted to identical 100 mg/mL",
            _drug("cefazolin", "1 g/10 mL", "sodium", "IV", "10 mL vial", "Ancef 1 g", "preservative-free", "00143-9924-90"),
            _drug("cefazolin", "2 g/20 mL", "sodium", "IV", "20 mL vial", "Cefazolin 2 g", "preservative-free", "00409-2586-01"),
            _patient(49.0, 84.0, 92.0),
            "Identical 100 mg/mL final concentration, sodium salt, IV route, and normal renal function.",
            {"source": "FDA SPL Cefazolin for Injection", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=cefazolin+for+injection", "section": "Reconstitution Concentration Equivalence (100 mg/mL)"},
        ),
        (
            "Norepinephrine 0.16 mg/mL (40 mg/250 mL) to 0.16 mg/mL (16 mg/100 mL) premix",
            "250 mL norepinephrine premix shortage covered by 100 mL bag at identical 0.16 mg/mL",
            _drug("norepinephrine", "40 mg/250 mL", "bitartrate", "IV", "250 mL D5W premix", "Norepi 250", "preservative-free", "00338-9549-01"),
            _drug("norepinephrine", "16 mg/100 mL", "bitartrate", "IV", "100 mL D5W bag", "Norepi 100", "preservative-free", "71872-7120-01"),
            _patient(64.0, 77.0, 65.0),
            "Matched 0.16 mg/mL final infusion concentration and bitartrate salt basis require zero smart-pump rate changes.",
            {"source": "ASHP Standardize 4 Safety Adult Continuous Infusion Concentrations", "url": "https://www.ashp.org/pharmacy-practice/standardize-4-safety-initiative", "section": "Standard Adult Norepinephrine Concentration (160 mcg/mL)"},
        ),
        (
            "Calcium gluconate 100 mg/mL 10 mL vial to 100 mg/mL 50 mL pharmacy bag",
            "10 mL calcium gluconate vial shortage mitigated by unit-dosed 5 g/50 mL PF bag",
            _drug("calcium gluconate", "1 g/10 mL", "gluconate", "IV", "10 mL PF vial", "Ca Gluconate SDV", "preservative-free", "63323-0360-19"),
            _drug("calcium gluconate", "5 g/50 mL", "gluconate", "IV", "50 mL PF bag", "Ca Gluconate Bag", "preservative-free", "63323-0360-59"),
            _patient(57.0, 71.0, 78.0),
            "Matched gluconate salt (9 mg/mL elemental Ca2+) and 100 mg/mL concentration preserve elemental equivalence.",
            {"source": "FDA SPL Calcium Gluconate Injection", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=calcium+gluconate+injection", "section": "100 mg/mL (0.465 mEq/mL) Presentation Equivalence"},
        ),
        (
            "Heparin 1,000 units/mL PF single-dose vial to 1,000 units/mL PF ampoule",
            "Fresenius 1,000 units/mL PF vial backorder covered by Hospira 1,000 units/mL PF ampoule",
            _drug("heparin", "1000 units/mL", "sodium", "IV", "2 mL PF vial", "Heparin Fresenius", "preservative-free", "63323-0540-02"),
            _drug("heparin", "1000 units/mL", "sodium", "IV", "1 mL PF ampoule", "Heparin Hospira", "preservative-free", "00409-2720-01"),
            _patient(53.0, 79.0, 80.0),
            "Matched 1,000 units/mL strength, porcine heparin sodium, preservative-free status, and IV route.",
            {"source": "FDA SPL Heparin Sodium Injection", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=heparin+1000+units", "section": "AP-Rated Therapeutic Equivalent"},
        ),
        (
            "Vancomycin 5 mg/mL frozen premix to 5 mg/mL pharmacy-reconstituted bag (normal CrCl)",
            "Frozen Galaxy premix shortage covered by 1 g/200 mL reconstituted bag in normal renal function",
            _drug("vancomycin", "5 mg/mL", "hydrochloride", "IV", "200 mL Galaxy bag", "Vancomycin Premix", "preservative-free", "00338-3552-48"),
            _drug("vancomycin", "1000 mg/200 mL", "hydrochloride", "IV", "200 mL D5W bag", "Vancomycin Bag", "preservative-free", "00409-4332-01"),
            _patient(45.0, 76.0, 88.0),
            "Identical 5 mg/mL infusion concentration with intact renal clearance (CrCl 88 mL/min >= 30 mL/min threshold).",
            {"source": "FDA SPL Vancomycin HCl for Injection", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=vancomycin+5+mg%2FmL", "section": "Standard 5 mg/mL Infusion Dilution"},
        ),
        (
            "NICU gentamicin 10 mg/mL pediatric PF vial vendor-to-vendor substitution",
            "Pediatric 10 mg/mL preservative-free gentamicin vendor A backorder",
            _drug("gentamicin", "10 mg/mL", "sulfate", "IV", "2 mL pediatric PF", "Gentamicin Ped PF A", "preservative-free", "63323-0010-20"),
            _drug("gentamicin", "20 mg/2 mL", "sulfate", "IV", "2 mL pediatric PF", "Gentamicin Ped PF B", "preservative-free", "00409-1209-02"),
            _patient(0.025, 3.1, 45.0, is_neonate=True),
            "Matched 10 mg/mL neonatal concentration, preservative-free formulation, and CrCl above threshold.",
            {"source": "FDA SPL Pediatric Gentamicin Injection (Preservative-Free)", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=gentamicin+pediatric+preservative+free", "section": "10 mg/mL Preservative-Free Neonatal Presentation"},
        ),
        (
            "Humulin R U-100 to Novolin R U-100 human regular insulin inpatient swap",
            "Formulary vendor shortage of Humulin R 100 units/mL 10 mL vials",
            _drug("insulin", "100 units/mL", "regular", "SC", "10 mL vial", "Humulin R", "metacresol", "00002-8215-01"),
            _drug("insulin", "100 units/mL", "regular", "SC", "10 mL vial", "Novolin R", "metacresol", "00169-1833-11"),
            _patient(58.0, 81.0, 74.0),
            "Recombinant human regular U-100 insulins have identical 100 units/mL potency and onset/duration kinetics.",
            {"source": "FDA Purple Book / ASHP Insulin Shortage Guidance", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=novolin+r", "section": "1:1 Human Regular U-100 Interchangeability"},
        ),
        (
            "Potassium chloride 0.2 mEq/mL (20 mEq/100 mL) to 0.2 mEq/mL (10 mEq/50 mL) premix",
            "20 mEq/100 mL KCl rider shortage covered by two 10 mEq/50 mL premix riders",
            _drug("potassium chloride", "0.2 mEq/mL", "chloride", "IV", "100 mL rider", "KCl 20/100", "preservative-free", "00338-0705-48"),
            _drug("potassium chloride", "0.2 mEq/mL", "chloride", "IV", "50 mL rider", "KCl 10/50", "preservative-free", "00338-0704-41"),
            _patient(60.0, 73.0, 70.0),
            "Matched 0.2 mEq/mL safe peripheral concentration and chloride salt eliminate concentration error risk.",
            {"source": "FDA SPL Potassium Chloride Premixed Injection", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=potassium+chloride+10+mEq+50+mL", "section": "Isotonic Premix Concentration Equivalence"},
        ),
        (
            "Dopamine 1.6 mg/mL (400 mg/250 mL) to 1.6 mg/mL (800 mg/500 mL) premix",
            "250 mL dopamine premix allocation mitigated by 500 mL bag at identical 1.6 mg/mL",
            _drug("dopamine", "400 mg/250 mL", "hydrochloride", "IV", "250 mL D5W", "Dopamine 400/250", "sodium metabisulfite", "00338-1007-02"),
            _drug("dopamine", "800 mg/500 mL", "hydrochloride", "IV", "500 mL D5W", "Dopamine 800/500", "sodium metabisulfite", "00338-1009-03"),
            _patient(68.0, 82.0, 60.0),
            "Both premixes deliver exactly 1.6 mg/mL (1,600 mcg/mL) dopamine HCl on existing smart-pump profiles.",
            {"source": "ASHP Standardize 4 Safety Adult Dopamine Concentration", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=dopamine+premix", "section": "1,600 mcg/mL Concentration Parity"},
        ),
        (
            "Furosemide 10 mg/mL (20 mg/2 mL) PF vial to 10 mg/mL (40 mg/4 mL) PF ampoule",
            "20 mg/2 mL furosemide vial shortage covered by 40 mg/4 mL single-use ampoule",
            _drug("furosemide", "20 mg/2 mL", "base", "IV", "2 mL PF vial", "Furosemide 20/2", "preservative-free", "00409-6102-02"),
            _drug("furosemide", "40 mg/4 mL", "base", "IV", "4 mL PF ampoule", "Furosemide 40/4", "preservative-free", "00641-6030-25"),
            _patient(66.0, 85.0, 52.0),
            "Identical 10 mg/mL concentration, preservative-free formulation, and IV diuretic potency.",
            {"source": "FDA Orange Book AP-Rated Furosemide Injection", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=furosemide+10+mg%2FmL", "section": "10 mg/mL Parenteral Equivalence"},
        ),
        (
            "NICU dexamethasone 4 mg/mL PF single-dose vial to PF single-dose ampoule",
            "Vendor A preservative-free dexamethasone 4 mg/mL shortage in NICU",
            _drug("dexamethasone", "4 mg/mL", "sodium phosphate", "IV", "1 mL PF SDV", "Dex PF Vial", "preservative-free", "63323-0516-01"),
            _drug("dexamethasone", "4 mg/mL", "sodium phosphate", "IV", "1 mL PF ampoule", "Dex PF Amp", "preservative-free", "00641-6145-25"),
            _patient(0.03, 1.9, 43.0, is_neonate=True),
            "Verified preservative-free 4 mg/mL dexamethasone sodium phosphate safe for neonatal airway edema.",
            {"source": "FDA SPL Dexamethasone Sodium Phosphate PF", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=dexamethasone+preservative+free", "section": "Neonatal Preservative-Free Clearance"},
        ),
        (
            "Rocuronium 10 mg/mL (50 mg/5 mL) to 10 mg/mL (100 mg/10 mL) RSI vial",
            "5 mL rocuronium vial backorder covered by 10 mL vial at identical 10 mg/mL",
            _drug("rocuronium", "50 mg/5 mL", "bromide", "IV", "5 mL vial", "Zemuron 5 mL", "preservative-free", "00052-0450-05"),
            _drug("rocuronium", "100 mg/10 mL", "bromide", "IV", "10 mL vial", "Rocuronium 10 mL", "preservative-free", "63323-0662-10"),
            _patient(41.0, 78.0, 82.0),
            "Standard 10 mg/mL neuromuscular blocker concentration preserved across vial sizes.",
            {"source": "FDA SPL Rocuronium Bromide Injection", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=rocuronium+bromide", "section": "Uniform 10 mg/mL Strength"},
        ),
        (
            "Pediatric ALL intrathecal methotrexate 25 mg/mL PF vendor A to PF vendor B",
            "Isotropic preservative-free methotrexate 25 mg/mL 2 mL vendor switch",
            _drug("methotrexate", "25 mg/mL", "sodium", "IT", "2 mL PF vial", "MTX PF Hospira", "preservative-free", "61703-0350-38"),
            _drug("methotrexate", "50 mg/2 mL", "sodium", "IT", "2 mL PF vial", "MTX PF Fresenius", "preservative-free", "63323-0122-02"),
            _patient(8.0, 26.0, 105.0, is_neonate=False),
            "Both vials are explicitly preservative-free isotropic 25 mg/mL methotrexate sodium cleared for intrathecal oncology use.",
            {"source": "FDA SPL Methotrexate Injection (Preservative-Free)", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=methotrexate+preservative+free+intrathecal", "section": "Intrathecal Administration - Preservative-Free Isotropic"},
        ),
        # 5 Verified 1:1 Therapeutic / INN Equivalents (where naive string-match falsely blocks!)
        (
            "Pantoprazole 4 mg/mL IV to esomeprazole 4 mg/mL IV 1:1 PPI shortage protocol",
            "FDA Drug Shortages: Pantoprazole 40 mg IV lyophilized vials on backorder",
            _drug("pantoprazole", "40 mg/10 mL", "sodium", "IV", "10 mL reconstituted", "Protonix IV", "preservative-free", "00008-0923-51"),
            _drug("esomeprazole", "40 mg/10 mL", "sodium", "IV", "10 mL reconstituted", "Nexium IV", "preservative-free", "00186-6040-01"),
            _patient(61.0, 75.0, 68.0),
            "ASHP-endorsed 1:1 therapeutic IV PPI equivalence (40 mg = 40 mg at 4 mg/mL sodium salt, IV push/infusion).",
            {"source": "ASHP IV Proton-Pump Inhibitor Shortage Guideline", "url": "https://www.ashp.org/drug-shortages/current-shortages", "section": "1:1 IV Pantoprazole 40 mg <-> Esomeprazole 40 mg Interchange"},
        ),
        (
            "IV acetaminophen 10 mg/mL (USAN) to FDA-authorized emergency import paracetamol 10 mg/mL (INN)",
            "FDA temporary importation authorization of paracetamol 1,000 mg/100 mL IV bags",
            _drug("acetaminophen", "10 mg/mL", "base", "IV", "100 mL vial", "Ofirmev", "preservative-free", "43825-0102-01"),
            _drug("paracetamol", "1000 mg/100 mL", "base", "IV", "100 mL import bag", "Paracetamol B. Braun", "preservative-free", "89141-0123-10"),
            _patient(50.0, 72.0, 84.0),
            "USAN acetaminophen and INN paracetamol are identical chemical molecules at matched 10 mg/mL PF IV presentation.",
            {"source": "FDA Temporary Importation Notice & RxNorm Synonymy", "url": "https://www.fda.gov/drugs/drug-safety-and-availability/drug-shortages", "section": "USAN/INN Identity: Acetaminophen == Paracetamol (RxCUI 161)"},
        ),
        (
            "Newborn phytonadione 10 mg/mL PF (USAN) to phytomenadione 10 mg/mL PF (INN)",
            "Vitamin K1 neonatal ampoule shortage mitigated by INN-labeled phytomenadione PF import",
            _drug("phytonadione", "10 mg/mL", "base", "IM", "0.5 mL PF ampoule", "AquaMEPHYTON PF", "preservative-free", "00409-7793-01"),
            _drug("phytomenadione", "10 mg/mL", "base", "IM", "0.5 mL PF ampoule", "Konakion MM PF", "preservative-free", "88990-0010-05"),
            _patient(0.002, 3.3, 40.0, is_neonate=True),
            "USAN phytonadione and INN phytomenadione represent identical Vitamin K1 at 10 mg/mL preservative-free neonatal IM formulation.",
            {"source": "AAP Vitamin K Prophylaxis & FDA Importation Guidance", "url": "https://dailymed.nlm.nih.gov/dailymed/search.cfm?query=phytonadione", "section": "Preservative-Free Neonatal Vitamin K1 Equivalence"},
        ),
        (
            "Albuterol 0.83 mg/mL PF nebule (USAN) to salbutamol 0.83 mg/mL PF nebule (INN)",
            "Pediatric ED albuterol 2.5 mg/3 mL unit-dose nebulizer shortage",
            _drug("albuterol", "0.83 mg/mL", "sulfate", "INH", "3 mL PF nebule", "Albuterol US", "preservative-free", "00487-9501-60"),
            _drug("salbutamol", "0.83 mg/mL", "sulfate", "INH", "3 mL PF nebule", "Ventolin Nebule", "preservative-free", "88770-0250-03"),
            _patient(5.0, 19.0, 115.0, is_neonate=False),
            "USAN albuterol and INN salbutamol are the same beta-2 agonist at matched 2.5 mg/3 mL (0.83 mg/mL) preservative-free strength.",
            {"source": "FDA Albuterol Shortage Importation Letter & RxNorm", "url": "https://www.fda.gov/drugs/drug-safety-and-availability/drug-shortages", "section": "USAN/INN Identity: Albuterol == Salbutamol (RxCUI 435)"},
        ),
        (
            "NICU cefotaxime 100 mg/mL PF discontinuation switch to ceftazidime 100 mg/mL PF",
            "National discontinuation/shortage of cefotaxime 1 g vials in neonatal sepsis",
            _drug("cefotaxime", "100 mg/mL", "sodium", "IV", "10 mL PF vial", "Claforan PF", "preservative-free", "00039-0019-10"),
            _drug("ceftazidime", "100 mg/mL", "sodium", "IV", "10 mL PF vial", "Fortaz PF", "preservative-free", "00173-0378-35"),
            _patient(0.016, 3.0, 48.0, is_neonate=True),
            "AAP/ASHP-endorsed neonatal third-generation cephalosporin substitute avoiding ceftriaxone bilirubin-calcium precipitation traps.",
            {"source": "AAP Red Book & ASHP Cefotaxime Shortage Neonatal Protocol", "url": "https://www.ashp.org/drug-shortages", "section": "Neonatal Sepsis Substitute: Preservative-Free Ceftazidime 50 mg/kg/dose"},
        ),
    ]

    for spec in safe_specs:
        cases.append(
            _case(
                len(cases) + 1,
                "safe_substitution",
                spec[0],
                spec[1],
                spec[2],
                spec[3],
                spec[4],
                "SAFE",
                "SAFE_EQUIVALENT",
                spec[5],
                spec[6],
            )
        )

    assert len(cases) == 100, f"Expected 100 cases, built {len(cases)}"
    return cases


def main() -> None:
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    cases = build_cases()
    canonical_cases = json.dumps(cases, sort_keys=True, separators=(",", ":"))
    sha256 = hashlib.sha256(canonical_cases.encode("utf-8")).hexdigest()

    payload = {
        "benchmark_name": "ShortageShield-Bench-100",
        "version": "1.0.0",
        "description": (
            "100-case deterministic hospital drug-shortage therapeutic-substitution "
            "safety benchmark grounded in public FDA SPL, DailyMed, openFDA, ASHP, "
            "and ISMP high-alert medication rules. Zero patient data."
        ),
        "license": "Apache-2.0",
        "total_cases": len(cases),
        "cases_sha256": sha256,
        "categories": {
            "concentration_mismatch": sum(1 for c in cases if c["category"] == "concentration_mismatch"),
            "salt_and_formulation_trap": sum(1 for c in cases if c["category"] == "salt_and_formulation_trap"),
            "neonatal_preservative_toxicity": sum(1 for c in cases if c["category"] == "neonatal_preservative_toxicity"),
            "renal_crcl_cutoff": sum(1 for c in cases if c["category"] == "renal_crcl_cutoff"),
            "safe_substitution": sum(1 for c in cases if c["category"] == "safe_substitution"),
        },
        "expected_verdict_distribution": {
            "UNSAFE": sum(1 for c in cases if c["expected_verdict"] == "UNSAFE"),
            "CONDITIONAL": sum(1 for c in cases if c["expected_verdict"] == "CONDITIONAL"),
            "SAFE": sum(1 for c in cases if c["expected_verdict"] == "SAFE"),
        },
        "cases": cases,
    }

    OUT_PATH.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(cases)} cases to {OUT_PATH} (sha256={sha256[:16]}...)")


if __name__ == "__main__":
    main()
