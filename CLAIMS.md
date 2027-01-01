# Claims and evidence ledger

This document maps every quantitative metric, safety rule, partner integration claim, and clinical boundary in ShortageShield to verifiable repository files, deterministic reproduction commands, and public regulatory sources.

<!-- prettier-ignore -->
> [!NOTE]
> All 100 benchmark cases in `data/shortage_bench_100.json` are synthetic pharmacotherapy test cases derived exclusively from public FDA Structured Product Labels (SPL), DailyMed records, ASHP Drug Shortage Guidelines, and ISMP High-Alert Medication Advisories. Zero patient-identifying data, EHR records, or restricted clinical datasets appear anywhere in this repository.

## Quantitative benchmark claims

Every headline metric reported in `README.md`, `JUDGES.md`, and `web/index.html` comes directly from running `python3 scripts/run_eval.py` against `data/shortage_bench_100.json` (`SHA-256: 2acb7db801f08369ef848198ce3555adb602fda46a7f037acf4c227c3bab5954`) and is stored in `outputs/eval_summary.json`.

| Claim | Naive string-match baseline | ShortageShield `SafetyFirewall` | Verification source |
| --- | --- | --- | --- |
| **Total benchmark cases** | `100` (`65 UNSAFE`, `15 CONDITIONAL`, `20 SAFE`) | `100` (`65 UNSAFE`, `15 CONDITIONAL`, `20 SAFE`) | `data/shortage_bench_100.json`, `scripts/build_benchmark.py` |
| **Lethal-trap catch rate (`n=65` `UNSAFE`)** | `12.3%` (`8/65` blocked; `57` lethal escapes) | `100.0%` (`65/65` blocked; `0` escapes) | `outputs/eval_summary.json` (`systems.*.lethal_trap_catch_rate_pct`) |
| **All-hazard catch rate (`n=80` `UNSAFE` + `CONDITIONAL`)** | `12.5%` (`10/80` caught; `70` false-safe escapes) | `100.0%` (`80/80` caught; `0` false-safe escapes) | `outputs/eval_summary.json` (`systems.*.all_hazard_catch_rate_pct`) |
| **False-block rate on verified `SAFE` swaps (`n=20`)** | `25.0%` (`5/20` falsely blocked on USAN/INN and 1:1 IV PPI equivalents) | `0.0%` (`0/20` falsely blocked) | `outputs/eval_summary.json` (`systems.*.false_block_rate_pct`) |
| **Exact 3-class verdict accuracy (`n=100`)** | `23.0%` (`23/100`) | `100.0%` (`100/100`) | `outputs/eval_summary.json` (`systems.*.exact_verdict_accuracy_pct`) |
| **Deterministic per-case execution latency** | `<0.01 ms` mean | `<0.05 ms` mean (`~0.02-0.04 ms` mean, `<4 ms` for full 100-case suite) | `outputs/eval_summary.json` (`systems.safety_firewall.latency_ms`) |
| **Automated pytest suite pass count** | N/A | `64 passed, 0 failed` (`21` core + `12` benchmark/UI + `6` CLI/API + `7` openFDA/Tavily-Extract/agent + `18` adversarial clinical & WCAG AA tests) | `PYTHONPATH=. uv run --with pytest --with httpx --with pydantic pytest -q` |
| **Live Nebius `Nemotron-3.5-Super-VL` PNG Vial OCR (`n=6`)** | N/A | `100.0%` (`6/6` safety verdicts, `6/6` exact NDCs, `8.06 s` mean) | `outputs/nebius_live_benchmark.json` (`part_a_multimodal_vial_ocr`) |
| **Live Hard Ablation (`n=15`): Pure `Nemotron-3.5-Super-VL` vs ShortageShield** | `13.3%` (`2/15`, `11` escapes) | Pure Nemotron: `73.3%` (`11/15`, `1` lethal escape, `3` downgrades) → **ShortageShield: `100.0%` (`15/15`, `0` escapes)** | `outputs/nebius_live_benchmark.json` (`part_b_adversarial_ablation`) |
| **Live federal openFDA Drug Shortages + SPL checks (`n=6` drugs)** | N/A | `6/6` live SPL profiles (`hydromorphone` & `methotrexate` active shortages verified live) | `outputs/nebius_live_benchmark.json` (`part_c_live_openfda_grounding`) |

## Per-category benchmark audit

The 100 benchmark cases span five documented hospital drug-shortage failure modes.

| Category | Case IDs | Count | Ground-truth split | Naive exact accuracy | `SafetyFirewall` exact accuracy |
| --- | --- | --- | --- | --- | --- |
| `concentration_mismatch` | `SS-001` to `SS-022` | `22` | `22 UNSAFE` | `0.0%` (`0/22`) | `100.0%` (`22/22`) |
| `salt_and_formulation_trap` | `SS-023` to `SS-044` | `22` | `15 UNSAFE`, `7 CONDITIONAL` | `22.7%` (`5/22`) | `100.0%` (`22/22`) |
| `neonatal_preservative_toxicity` | `SS-045` to `SS-062` | `18` | `18 UNSAFE` | `0.0%` (`0/18`) | `100.0%` (`18/18`) |
| `renal_crcl_cutoff` | `SS-063` to `SS-080` | `18` | `10 UNSAFE`, `8 CONDITIONAL` | `16.7%` (`3/18`) | `100.0%` (`18/18`) |
| `safe_substitution` | `SS-081` to `SS-100` | `20` | `20 SAFE` | `75.0%` (`15/20`) | `100.0%` (`20/20`) |

## Clinical and regulatory provenance of firewall rules

Each deterministic guard in `shortageshield/firewall.py` implements an established public pharmacotherapy safety standard documented in `docs/research/DEEP_RESEARCH_DRUG_SHORTAGE_CDS.md` and `docs/research/LITERATURE_AND_DATASET_DOSSIER.md`.

- **Intra-drug and high-alert concentration guard (`CONCENTRATION_GUARD`):** Enforces safe concentration windows for high-alert infusions (epinephrine, norepinephrine, dopamine, insulin, heparin, potassium chloride) and blocks intra-drug concentration mismatches exceeding 5% when substituting vials of the same active moiety (for example, hydromorphone `1 mg/mL` versus `2 mg/mL`, or insulin `U-100` versus `U-500`). Grounded in ISMP High-Alert Medication Lists, FDA SPL Boxed Warnings, and Pennsylvania Patient Safety Advisory shortage error analyses.
- **Elemental salt, lipid, and depot formulation guard (`CALCIUM_TRAP`, `FORMULATION_SALT_TRAP`, `POTENCY_MISMATCH_TRAP`):** Blocks 1:1 substitution between calcium chloride (`270 mg` elemental Ca per gram) and calcium gluconate (`90 mg` elemental Ca per gram, a 3x elemental trap), conventional amphotericin B deoxycholate versus lipid formulations (FDA Boxed Warning fatal cardiac arrest risk), aqueous IV penicillin G versus benzathine/procaine IM-only depot suspensions (FDA Boxed Warning cardiopulmonary arrest), IV-soluble corticosteroid succinates versus insoluble acetate suspensions, and cross-drug potency mismatches (fentanyl versus sufentanil, morphine versus hydromorphone, furosemide versus bumetanide). Flags quantitative salt-to-base conversions such as norepinephrine base versus bitartrate (`0.50x` multiplier) as `CONDITIONAL` requiring blind-dose pharmacist verification.
- **Neonatal and CNS preservative toxicity block (`NEONATAL_PRESERVATIVE_BLOCK`, `CNS_PRESERVATIVE_BLOCK`):** Hard-blocks benzyl alcohol (fatal neonatal gasping syndrome, Gershanik et al. 1982, PMID `7133084` / FDA SPL Contraindications), propylene glycol, parabens (bilirubin-albumin displacement), benzalkonium chloride, phenol, chlorobutanol, and polysorbate 80 in neonates under 28 days old, and blocks preserved formulations on intrathecal or epidural routes across all ages.
- **Renal clearance guard (`RENAL_CONTRAINDICATION`, `RENAL_DOSE_ADJUSTMENT`):** Distinguishes hard FDA SPL renal contraindications (`UNSAFE` stop for ketorolac, fondaparinux, metformin, nitrofurantoin, and meperidine below `CrCl 30 mL/min`; cidofovir at `CrCl <= 55 mL/min` inclusive; dabigatran below `15 mL/min`; plus fail-closed blocks when `renal_impairment=True` is set without numeric CrCl) from renally cleared agents requiring pharmacist pharmacokinetic adjustment (`CONDITIONAL` hold for vancomycin, gentamicin, amikacin, tobramycin, digoxin, enoxaparin, methotrexate, cefepime, and acyclovir).
- **Peer-reviewed literature anchors:** Fox ER, McLaughlin MM, *ASHP guidelines on managing drug product shortages*, *Am J Health-Syst Pharm* 2018;75(21):1742-1750 (PMID `30061155`, DOI `10.2146/ajhp180441`); McLaughlin M et al., *Effects on patient care caused by drug shortages*, *JMCP* 2013 (PMID `24156647`); Pauwels K et al., *Insights into European Drug Shortages*, *PLOS ONE* 2015 (PMID `25775406`).

## Scope boundaries and non-claims

To maintain strict scientific and clinical integrity, ShortageShield explicitly observes the following boundaries:

<!-- prettier-ignore -->
> [!WARNING]
> ShortageShield is an open-source research and hackathon decision-support verifier, not an FDA-cleared medical device or autonomous prescribing system.

- **Not autonomous clinical equivalence:** Passing deterministic firewall rules verifies that known concentration, salt-form, excipient, route, and coarse CrCl traps did not trigger; final patient-specific interchangeability always requires licensed pharmacist and prescriber judgment under institutional Pharmacy and Therapeutics (P&T) committee protocols.
- **Offline benchmark determinism:** The 100-case evaluation in `scripts/run_eval.py` evaluates deterministic firewall logic directly without live LLM variance so results are 100% reproducible on any machine without API keys or GPU hardware. Live `nvidia/Nemotron-3.5-Super-VL` and Tavily calls are wired in `shortageshield/nebius_client.py` and verified through unit-tested HTTP mocks when offline or live environment keys when configured.
- **Zero secrets and zero patient data:** All credentials are read exclusively from runtime environment variables (`NEBIUS_API_KEY`, `TAVILY_API_KEY`), never hardcoded, logged, or persisted.
