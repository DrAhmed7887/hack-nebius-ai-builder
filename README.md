# ShortageShield

**Hospital Pharmacist Drug-Shortage Therapeutic-Substitution Safety Verifier**

ShortageShield is an open-source clinical pharmacy safety architecture built for the **Nebius AI Builder Hackathon (December 18, 2026 to March 11, 2027; Submission Window OPEN)**. It pairs multimodal label intake (`nvidia/Nemotron-3.5-Super-VL` on Nebius Token Factory) and live regulatory grounding (Tavily Search) with a zero-LLM deterministic `SafetyFirewall` that blocks lethal drug-shortage substitution traps in under `0.05 ms`.

<!-- prettier-ignore -->
> [!IMPORTANT]
> **Verified 100-case FDA SPL benchmark (`outputs/eval_summary.json`):** `SafetyFirewall` blocks **100.0% (`65/65`)** of lethal substitution traps (versus **12.3% (`8/65`)** for naive string-match), catches **100.0% (`80/80`)** of total clinical hazards (`65 UNSAFE` + `15 CONDITIONAL`), maintains a **0.0% (`0/20`)** false-block rate on verified safe equivalents (versus **25.0% (`5/20`)** false blocks for naive string-match), and passes all **57 automated pytest tests**.

## Quick start (60-second reproduction)

Run these three commands from the repository root to regenerate and evaluate the 100-case benchmark, execute the full test suite, and launch the clinical pharmacy cockpit + local REST API server.

1. Run the 100-case evaluation comparing naive string-match substitution against `SafetyFirewall`:

   ```bash
   python3 scripts/run_eval.py
   ```

2. Run the full automated test suite (`57 passed`: 21 core unit tests, 12 benchmark & UI integrity tests, 6 CLI & REST API tests, and 18 adversarial clinical/accessibility audit tests):

   ```bash
   PYTHONPATH=. uv run --with pytest --with httpx --with pydantic pytest -q
   ```

3. Launch the local ShortageShield server (serves the dark-mode clinical pharmacy cockpit at `/` plus `/api/health`, `/api/capabilities`, `/api/eval`, `POST /api/evaluate`, `POST /api/extract-label`, and `POST /api/grounding`) or open `web/index.html` directly offline via `file://`:

   ```bash
   python3 -m shortageshield.cli --serve 8080
   # Navigate to http://127.0.0.1:8080
   # Optional CLI summary: python3 -m shortageshield.cli --demo
   ```

For a step-by-step judging walkthrough, see [JUDGES.md](JUDGES.md). For complete metric provenance and regulatory citations, see [CLAIMS.md](CLAIMS.md).

## Architecture and partner tracks

ShortageShield separates probabilistic perception and retrieval from deterministic life-safety enforcement so a hallucinated LLM response can never bypass hard pharmacotherapy rules.

```text
┌──────────────────────────┐    ┌──────────────────────────┐    ┌──────────────────────────┐
│  NVIDIA Nemotron 3.5     │    │  Deterministic           │    │  Tavily Search           │
│  Super VL (Nebius TF)    │───▶│  SafetyFirewall          │◀──▶│  Regulatory Verifier     │
│  • Vial & bulletin OCR   │    │  • Concentration guard   │    │  • FDA Drug Shortages    │
│  • Strict JSON parse     │    │  • 3x Ca2+ & salt traps  │    │  • DailyMed SPL sections │
└──────────────────────────┘    │  • Neonatal/CNS excipient│    │  • ASHP shortage guides  │
                                │  • Renal CrCl cutoffs    │    └──────────────────────────┘
                                └────────────┬─────────────┘
                                             │
                        ┌────────────────────┴────────────────────┐
                        ▼                                         ▼
          ┌───────────────────────────┐             ┌───────────────────────────┐
          │  HARD STOP (UNSAFE)       │             │  BLIND-DOSE OVERRIDE GATE │
          │  65/65 lethal traps caught│             │  Pharmacist recalculation │
          └───────────────────────────┘             └───────────────────────────┘
```

### Partner tracks targeted

ShortageShield integrates two official Builder Program partner technologies alongside Nebius Token Factory:

- **NVIDIA Track (Best Use of Nemotron 3.5 Super VL):** Calls `nvidia/Nemotron-3.5-Super-VL` directly via `https://api.studio.nebius.com/v1/chat/completions` in `shortageshield/nebius_client.py` to extract structured generic moiety, strength, volume, salt form, route, preservative, and NDC fields from vial label photos or shortage bulletins.
- **Best Use of Tavily:** Uses `TavilyVerifier` in `shortageshield/nebius_client.py` to query live shortage status and Structured Product Label warnings restricted to authoritative domains (`fda.gov`, `dailymed.nlm.nih.gov`, `ashp.org`, `accessdata.fda.gov`).

## Deterministic SafetyFirewall rules

The pure-Python `SafetyFirewall` in `shortageshield/firewall.py` enforces five non-negotiable pharmacy guardrails derived from public FDA SPLs, ASHP Drug Shortage Guidelines, and ISMP High-Alert Medication Bulletins:

- **Concentration mg/mL mismatch guard (`CONCENTRATION_GUARD`):** Enforces safe concentration windows for high-alert infusions (epinephrine, norepinephrine, dopamine, insulin, heparin, potassium chloride) and blocks >5% intra-drug concentration discrepancies across vials (for example, hydromorphone `1 mg/mL` versus `2 mg/mL` or insulin `U-100` versus `U-500`).
- **Salt-form, lipid, and depot trap guard (`CALCIUM_TRAP`, `FORMULATION_SALT_TRAP`, `POTENCY_MISMATCH_TRAP`):** Hard-blocks calcium chloride versus calcium gluconate 3x elemental Ca²⁺ mismatches, conventional amphotericin B deoxycholate versus liposomal formulations, aqueous IV penicillin G versus benzathine/procaine IM-only depot suspensions, insoluble steroid acetate suspensions for IV use, and cross-drug high-potency traps (fentanyl versus sufentanil, morphine versus hydromorphone, furosemide versus bumetanide). Routes quantitative salt multipliers such as norepinephrine base versus bitartrate (`0.50x`) to the mandatory pharmacist blind-dose override gate (`CONDITIONAL`).
- **Neonatal and CNS preservative toxicity block (`NEONATAL_PRESERVATIVE_BLOCK`, `CNS_PRESERVATIVE_BLOCK`):** Blocks benzyl alcohol (fatal neonatal gasping syndrome), propylene glycol, parabens, benzalkonium chloride, phenol, chlorobutanol, and polysorbate 80 in neonates (<28 days), and blocks neurotoxic preservatives for intrathecal or epidural administration across all patient ages.
- **Renal CrCl contraindication and cutoff guard (`RENAL_CONTRAINDICATION`, `RENAL_DOSE_ADJUSTMENT`):** Hard-blocks FDA-contraindicated renal substitutes (ketorolac, fondaparinux, metformin, nitrofurantoin, and meperidine at `CrCl < 30 mL/min`; cidofovir at `CrCl <= 55 mL/min` inclusive; dabigatran at `CrCl < 15 mL/min`; plus fail-closed enforcement when `renal_impairment=True` lacks a numeric CrCl) and places mandatory pharmacokinetic dose-reduction holds on vancomycin, aminoglycosides, digoxin, methotrexate, cefepime, enoxaparin, and acyclovir.
- **Route compatibility and verified 1:1 equivalence:** Blocks incompatible route switches (`IV` versus `IM`, `PO`, `SC`, or `IT`) while recognizing documented ASHP/FDA 1:1 shortage and USAN/INN equivalents (such as IV pantoprazole `4 mg/mL` to IV esomeprazole `4 mg/mL` or USAN acetaminophen to emergency-import INN paracetamol `10 mg/mL`).

## Benchmark results (`data/shortage_bench_100.json`)

Running `python3 scripts/run_eval.py` evaluates all 100 synthetic FDA SPL shortage scenarios and writes `outputs/eval_summary.json`.

| Metric | Naive String-Match Baseline | ShortageShield `SafetyFirewall` |
| --- | --- | --- |
| **Lethal-trap catch rate (`n=65` `UNSAFE`)** | `12.3%` (`8/65`) | **`100.0%` (`65/65`)** |
| **All-hazard catch rate (`n=80` `UNSAFE` + `CONDITIONAL`)** | `12.5%` (`10/80`) | **`100.0%` (`80/80`)** |
| **False-block rate on verified `SAFE` cases (`n=20`)** | `25.0%` (`5/20`) | **`0.0%` (`0/20`)** |
| **Exact 3-class verdict accuracy (`n=100`)** | `23.0%` (`23/100`) | **`100.0%` (`100/100`)** |
| **Mean per-case deterministic latency** | `~0.003 ms` | **`~0.03 ms` (`<0.05 ms`)** |

## Clinical pharmacy cockpit (`web/index.html`)

The standalone HTML5, CSS3, and vanilla JavaScript cockpit in `web/index.html` runs 100% offline with zero external CDN dependencies:

- **30-second scenario selector + custom workbench:** Preloads eight representative cases across all five benchmark categories plus a live custom substitution form.
- **Side-by-side Vial A versus Vial B visual diff:** Renders dynamic SVG pharmacy vials and a responsive six-row structured safety diff table.
- **Mandatory pharmacist blind-dose override gate:** Uses an accessible native `<dialog>` requiring independent dose-multiplier or renal-interval recalculation, pharmacist license entry, and FDA SPL attestation before clearing `CONDITIONAL` holds while locking out `UNSAFE` blocks.
- **Nemotron 3.5 Super VL + Tavily panel:** Displays the structured VLM extraction payload alongside traceable DailyMed, FDA, and ASHP citations, and unlocks a live local runtime bridge (`/api/extract-label`, `/api/grounding`, `/api/evaluate`) for vial photo/text extraction and live Tavily queries whenever served via `python3 -m shortageshield.cli --serve 8080` with environment keys exported.

## Python API usage

You can evaluate substitutions deterministically with zero external packages or connect live Nebius Token Factory and Tavily credentials via environment variables.

```python
from shortageshield import evaluate_drug_substitution

result = evaluate_drug_substitution(
    original_drug_info={
        "generic_name": "calcium chloride",
        "strength": "100 mg/mL",
        "salt_form": "chloride",
        "route": "IV",
    },
    substitute_drug_info={
        "generic_name": "calcium gluconate",
        "strength": "100 mg/mL",
        "salt_form": "gluconate",
        "route": "IV",
        "preservative": "benzyl alcohol 0.9%",
    },
    patient_context={
        "age_years": 0.02,
        "weight_kg": 2.4,
        "is_neonate": True,
    },
)

print(result["verdict"])        # "UNSAFE"
print(result["blocked_rules"])  # ["CALCIUM_TRAP", "NEONATAL_PRESERVATIVE_BLOCK"]
```

To enable live multimodal label parsing and regulatory search (CLI or cockpit server):

```bash
export NEBIUS_API_KEY="your-nebius-token-factory-key"
export TAVILY_API_KEY="your-tavily-api-key"

# Launch the interactive cockpit with live Nemotron VL + Tavily endpoints enabled
python3 -m shortageshield.cli --serve 8080

# Or run one-shot live CLI checks directly
python3 -m shortageshield.cli --extract-label "Calcium Gluconate 100 mg/mL IV single-dose vial"
python3 -m shortageshield.cli --ground "calcium chloride"
```

## Repository layout

The project preserves all research dossiers and official competition rule references while adding the 100-case benchmark, evaluation harness, REST/CLI server, adversarial audit suite, and web cockpit.

```text
hack-nebius-ai-builder/
├── CLAIMS.md                    # Evidence ledger & metric provenance
├── G0_BLUEPRINT.md              # System architecture specification
├── JUDGES.md                    # 60-second reproduction & rubric walkthrough
├── LICENSE                      # Canonical Apache License 2.0
├── README.md                    # Project overview & setup instructions
├── SUBMISSION_STATUS.md         # Live Devpost draft & submission checklist
├── data/
│   └── shortage_bench_100.json  # 100 public FDA SPL shortage cases (zero PHI)
├── docs/
│   ├── DEMO_SCRIPT.md           # <3 min YouTube demo recording script
│   ├── OPUS_5_6_AUDIT.md        # Adversarial clinical & accessibility audit log
│   ├── research/                # Literature & dataset dossiers
│   └── rules/                   # Official Nebius hackathon rules & tracks
├── outputs/
│   └── eval_summary.json        # Deterministic evaluation metrics
├── pyproject.toml               # Python package, CLI script & pytest config
├── scripts/
│   ├── build_benchmark.py       # Deterministic 100-case generator
│   └── run_eval.py              # Naive baseline vs SafetyFirewall benchmark runner
├── shortageshield/
│   ├── __init__.py              # Package exports (pure-stdlib lazy fallback)
│   ├── baseline.py              # Naive string-match substitution baseline
│   ├── cli.py                   # CLI & local HTTP server (/api/evaluate, /api/extract-label, /api/grounding)
│   ├── firewall.py              # Deterministic pharmacy SafetyFirewall
│   └── nebius_client.py         # Nebius Nemotron-3.5-Super-VL + Tavily client
├── tests/
│   ├── test_benchmark_and_eval.py
│   ├── test_cli_kiro.py         # CLI & REST API endpoint tests
│   ├── test_opus56_audit.py     # Adversarial clinical, boundary & WCAG AA audit tests
│   └── test_shortageshield.py   # Original 21 core unit tests
└── web/
    └── index.html               # Offline-ready + live-bridged clinical pharmacy cockpit
```

## Clinical safety notice and license

<!-- prettier-ignore -->
> [!WARNING]
> ShortageShield is a proof-of-concept clinical informatics verifier for hackathon demonstration and research evaluation. It is not approved for clinical patient care, contains zero real patient data, and must never replace licensed pharmacist verification or hospital P&T substitution protocols.

Released under the [Apache License 2.0](LICENSE).
