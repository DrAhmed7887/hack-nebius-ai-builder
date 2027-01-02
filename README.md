# ShortageShield

**Hospital Pharmacist Drug-Shortage Therapeutic-Substitution Safety Verifier**

ShortageShield is an open-source clinical pharmacy safety architecture built for the **Nebius AI Builder Hackathon (December 18, 2026 to March 11, 2027; Submission Window OPEN)**. It pairs multimodal label intake (`nvidia/Nemotron-3.5-Super-VL` on Nebius Token Factory) and live regulatory grounding (Tavily Search) with a zero-LLM deterministic `SafetyFirewall` that blocks lethal drug-shortage substitution traps in under `0.05 ms`.

<!-- prettier-ignore -->
> [!IMPORTANT]
> **Verified Live Nebius Token Factory + 100-Case FDA SPL Benchmarks (`outputs/nebius_live_benchmark.json`, `outputs/eval_summary.json`):**
> - **Live `nvidia/Nemotron-3.5-Super-VL` PNG Vial OCR → `SafetyFirewall` (`n=6` synthetic hospital vial PNGs):** **`100.0%` (`6/6`)** end-to-end safety accuracy and **`100.0%` (`6/6`)** exact NDC extraction on Nebius Token Factory (`https://api.tokenfactory.nebius.com/v1/chat/completions`).
> - **Live Hard Adversarial Ablation (`n=15`):** Pure `nvidia/Nemotron-3.5-Super-VL` alone scored **`73.3%` (`11/15`)** with **`1` critical lethal escape** (`cidofovir` at exact `CrCl = 55 mL/min` FDA Boxed Warning predicted `SAFE`) and **`3` unsafe-to-conditional downgrades** (`hydromorphone 1 vs 2 mg/mL`, `calcium chloride vs gluconate 3x`, high-alert concentration trap). Pairing Nemotron 3.5 Super VL with **`SafetyFirewall`** raised exact accuracy to **`100.0%` (`15/15`)** with **`0` escapes** in `<0.05 ms`.
> - **100-Case Synthetic FDA SPL Benchmark:** **`100.0%` (`65/65`)** lethal traps blocked (vs `12.3%` naive), **`0.0%` (`0/20`)** false blocks (vs `25.0%` naive), and **`64/64` pytest tests passing**.

## Quick start (60-second reproduction)

Run these three commands from the repository root to regenerate and evaluate the 100-case benchmark, execute the full test suite, and launch the clinical pharmacy cockpit + local REST API server.

1. Run the 100-case evaluation comparing naive string-match substitution against `SafetyFirewall`:

   ```bash
   python3 scripts/run_eval.py
   ```

2. Run the full automated test suite (`64 passed`: 21 core unit tests, 12 benchmark & UI integrity tests, 6 CLI & REST API tests, 7 openFDA / Tavily Extract / agent pipeline tests, and 18 adversarial clinical/accessibility audit tests):

   ```bash
   PYTHONPATH=. uv run --with pytest --with httpx --with pydantic pytest -q
   ```

3. Launch the local ShortageShield server (serves the dark-mode clinical pharmacy cockpit at `/`, 6 built-in hospital vial label PNGs at `/assets/vials/*`, live zero-key openFDA lookup at `POST /api/openfda`, 4-stage pipeline at `POST /api/pipeline`, plus `/api/extract-label`, `/api/grounding`, `/api/evaluate`, `/api/eval`, `/api/live-benchmark`) or open `web/index.html` directly offline via `file://`:

   ```bash
   python3 -m shortageshield.cli --serve 8080
   # Navigate to http://127.0.0.1:8080
   # Optional live CLI commands:
   #   python3 -m shortageshield.cli --demo
   #   python3 -m shortageshield.cli --openfda "hydromorphone"
   ```

For a step-by-step judging walkthrough, see [JUDGES.md](JUDGES.md). For complete metric provenance and regulatory citations, see [CLAIMS.md](CLAIMS.md).

## Architecture and partner tracks

![ShortageShield workflow architecture](docs/workflow.svg)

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

- **NVIDIA Track (Best Use of Nemotron 3.5 Super VL):** Calls `nvidia/Nemotron-3.5-Super-VL` directly via Nebius Token Factory (`https://api.tokenfactory.nebius.com/v1/chat/completions`) in `shortageshield/nebius_client.py` and `shortageshield/agent.py`, engineered specifically for Nemotron 3.5 Super VL's multimodal reasoning-token budget (`max_tokens=4096`, `multimodal_tokens: image`, resilient JSON extraction). Verified live at **`6/6` (`100.0%`)** PNG vial-label OCR → `SafetyFirewall` accuracy and **`6/6` (`100.0%`)** exact NDC extraction (`outputs/nebius_live_benchmark.json`).
- **Best Use of Tavily:** Uses two-stage **`Tavily Search` (`include_domains` restricted to `fda.gov`, `dailymed.nlm.nih.gov`, `ashp.org`, `accessdata.fda.gov`, `drugshortages.ca`) → `Tavily Extract`** (`TavilyVerifier.ground_and_extract` in `shortageshield/nebius_client.py`), paired with live zero-key federal **openFDA Drug Shortages + SPL Label API** (`shortageshield/regulatory.py`).

## Deterministic SafetyFirewall rules

The pure-Python `SafetyFirewall` in `shortageshield/firewall.py` enforces five non-negotiable pharmacy guardrails derived from public FDA SPLs, ASHP Drug Shortage Guidelines, and ISMP High-Alert Medication Bulletins:

- **Concentration mg/mL mismatch guard (`CONCENTRATION_GUARD`):** Enforces safe concentration windows for high-alert infusions (epinephrine, norepinephrine, dopamine, insulin, heparin, potassium chloride) and blocks >5% intra-drug concentration discrepancies across vials (for example, hydromorphone `1 mg/mL` versus `2 mg/mL` or insulin `U-100` versus `U-500`).
- **Salt-form, lipid, and depot trap guard (`CALCIUM_TRAP`, `FORMULATION_SALT_TRAP`, `POTENCY_MISMATCH_TRAP`):** Hard-blocks calcium chloride versus calcium gluconate 3x elemental Ca²⁺ mismatches, conventional amphotericin B deoxycholate versus liposomal formulations, aqueous IV penicillin G versus benzathine/procaine IM-only depot suspensions, insoluble steroid acetate suspensions for IV use, and cross-drug high-potency traps (fentanyl versus sufentanil, morphine versus hydromorphone, furosemide versus bumetanide). Routes quantitative salt multipliers such as norepinephrine base versus bitartrate (`0.50x`) to the mandatory pharmacist blind-dose override gate (`CONDITIONAL`).
- **Neonatal and CNS preservative toxicity block (`NEONATAL_PRESERVATIVE_BLOCK`, `CNS_PRESERVATIVE_BLOCK`):** Blocks benzyl alcohol (fatal neonatal gasping syndrome), propylene glycol, parabens, benzalkonium chloride, phenol, chlorobutanol, and polysorbate 80 in neonates (<28 days), and blocks neurotoxic preservatives for intrathecal or epidural administration across all patient ages.
- **Renal CrCl contraindication and cutoff guard (`RENAL_CONTRAINDICATION`, `RENAL_DOSE_ADJUSTMENT`):** Hard-blocks FDA-contraindicated renal substitutes (ketorolac, fondaparinux, metformin, nitrofurantoin, and meperidine at `CrCl < 30 mL/min`; cidofovir at `CrCl <= 55 mL/min` inclusive; dabigatran at `CrCl < 15 mL/min`; plus fail-closed enforcement when `renal_impairment=True` lacks a numeric CrCl) and places mandatory pharmacokinetic dose-reduction holds on vancomycin, aminoglycosides, digoxin, methotrexate, cefepime, enoxaparin, and acyclovir.
- **Route compatibility and verified 1:1 equivalence:** Blocks incompatible route switches (`IV` versus `IM`, `PO`, `SC`, or `IT`) while recognizing documented ASHP/FDA 1:1 shortage and USAN/INN equivalents (such as IV pantoprazole `4 mg/mL` to IV esomeprazole `4 mg/mL` or USAN acetaminophen to emergency-import INN paracetamol `10 mg/mL`).

## Live Nebius Token Factory benchmark (`outputs/nebius_live_benchmark.json`)

Reproduce the live multimodal vial-OCR and adversarial ablation against Nebius Token Factory with `NEBIUS_API_KEY` set:

```bash
PYTHONPATH=. uv run --with httpx --with pydantic python3 scripts/run_live_nebius_eval.py
```

| Live Evaluation Track (`nvidia/Nemotron-3.5-Super-VL` on Nebius Token Factory) | Naive String-Match | Pure `Nemotron-3.5-Super-VL` Alone | **ShortageShield (`Nemotron VL` + `SafetyFirewall`)** |
| --- | --- | --- | --- |
| **Multimodal PNG Vial OCR → Safety Verdict (`n=6` hospital vial PNGs)** | — | — | **`100.0%` (`6/6` safety, `6/6` NDC)** |
| **Hard Adversarial Ablation Exact Accuracy (`n=15`)** | `13.3%` (`2/15`) | `73.3%` (`11/15`) | **`100.0%` (`15/15`)** |
| **Critical Lethal Escapes (`SAFE` on `UNSAFE`/`CONDITIONAL`)** | `11` escapes | **`1` escape** (`cidofovir CrCl=55`) | **`0` escapes** |
| **Unsafe-to-Conditional Soft Downgrades** | N/A | **`3` downgrades** (`SS-001`, `SS-004`, `SS-023`) | **`0` downgrades** |
| **Decision Latency** | `0.003 ms` | `6,077 ms` mean | **`<0.05 ms` deterministic veto** |

**Key takeaway:** Live testing on Nebius Token Factory proved **both** halves of ShortageShield's thesis: `nvidia/Nemotron-3.5-Super-VL` is an exceptional multimodal pharmacy-label reader (`6/6` exact NDC & safety pipeline accuracy across synthetic hospital PNG labels), **and** a deterministic `SafetyFirewall` veto layer is clinically non-negotiable because pure probabilistic inference still missed an exact `CrCl = 55 mL/min` cidofovir Boxed Warning and softened 3 lethal traps (`hydromorphone 1 vs 2 mg/mL`, `calcium chloride vs gluconate 3x`, high-alert concentration) to `CONDITIONAL`.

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
├── assets/
│   └── vials/                   # 6 synthetic hospital pharmacy vial PNGs + manifest.json
├── data/
│   └── shortage_bench_100.json  # 100 public FDA SPL shortage cases (zero PHI)
├── docs/
│   ├── DEMO_SCRIPT.md           # <3 min YouTube demo recording script
│   ├── OPUS_5_6_AUDIT.md        # Adversarial clinical & accessibility audit log
│   ├── research/                # Literature & dataset dossiers
│   └── rules/                   # Official Nebius hackathon rules & tracks
├── outputs/
│   ├── eval_summary.json        # Deterministic 100-case evaluation metrics
│   └── nebius_live_benchmark.json # Live Nebius Nemotron 3.5 Super VL + openFDA artifact
├── pyproject.toml               # Python package, CLI script & pytest config
├── scripts/
│   ├── build_benchmark.py       # Deterministic 100-case generator
│   ├── generate_vial_labels.py  # Synthetic hospital vial PNG generator
│   ├── run_eval.py              # Naive baseline vs SafetyFirewall benchmark runner
│   └── run_live_nebius_eval.py  # Live Nebius Token Factory vision + ablation benchmark
├── shortageshield/
│   ├── __init__.py              # Package exports (pure-stdlib lazy fallback)
│   ├── agent.py                 # 4-stage ShortageShieldAgent + SHA-256 audit receipts
│   ├── baseline.py              # Naive string-match substitution baseline
│   ├── cli.py                   # CLI & local HTTP server (/api/pipeline, /api/openfda, /api/extract-label, /api/grounding)
│   ├── firewall.py              # Deterministic pharmacy SafetyFirewall
│   ├── nebius_client.py         # Nebius Nemotron-3.5-Super-VL + Tavily Search & Extract client
│   └── regulatory.py            # Live zero-key federal openFDA Drug Shortages + SPL connector
├── tests/
│   ├── test_benchmark_and_eval.py
│   ├── test_cli_kiro.py         # CLI & REST API endpoint tests
│   ├── test_opus56_audit.py     # Adversarial clinical, boundary & WCAG AA audit tests
│   ├── test_pipeline_and_regulatory.py # openFDA, Tavily Extract, agent precedence & vial PNG tests
│   └── test_shortageshield.py   # Original 21 core unit tests
└── web/
    └── index.html               # Offline-ready + live-bridged clinical pharmacy cockpit
```

## Clinical safety notice and license

<!-- prettier-ignore -->
> [!WARNING]
> ShortageShield is a proof-of-concept clinical informatics verifier for hackathon demonstration and research evaluation. It is not approved for clinical patient care, contains zero real patient data, and must never replace licensed pharmacist verification or hospital P&T substitution protocols.

Released under the [Apache License 2.0](LICENSE).
