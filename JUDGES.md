# Judge guide for ShortageShield

ShortageShield is a hospital drug-shortage therapeutic-substitution safety verifier built for the Nebius AI Builder Hackathon (December 18, 2026 to March 11, 2027). It separates probabilistic vision-language extraction (`nvidia/Nemotron-3.5-Super-VL` on Nebius Token Factory) and live regulatory grounding (Tavily Search) from a deterministic pharmacy safety firewall that blocks lethal concentration, salt-form, neonatal preservative, and renal clearance traps before any recommendation reaches a clinician.

<!-- prettier-ignore -->
> [!IMPORTANT]
> You can verify the entire 100-case FDA SPL benchmark, the 64-test unit/API/pipeline/adversarial-audit suite, the live Nebius Token Factory artifact (`outputs/nebius_live_benchmark.json`), and the interactive clinical pharmacy cockpit locally in under 60 seconds — including **live federal openFDA shortage checks with zero API keys**.

## Verify the build in 60 seconds

Follow these three commands from the repository root to reproduce every metric reported in this submission.

1. Run the deterministic 100-case benchmark evaluation comparing naive string-match substitution against `SafetyFirewall`:

   ```bash
   python3 scripts/run_eval.py
   ```

2. Run the automated test suite covering all 21 core unit tests, 12 benchmark and UI integrity tests, 6 CLI/REST API tests, 7 openFDA/Tavily-Extract/agent-pipeline tests, and 18 adversarial clinical/accessibility audit tests (`64 passed`):

   ```bash
   PYTHONPATH=. uv run --with pytest --with httpx --with pydantic pytest -q
   ```

3. Launch the local ShortageShield server (cockpit + 6 clickable synthetic hospital vial PNGs + live zero-key `POST /api/openfda` + `POST /api/pipeline`, `/api/extract-label`, `/api/grounding`) or open `web/index.html` directly offline via `file://`:

   ```bash
   python3 -m shortageshield.cli --serve 8080
   # Open http://127.0.0.1:8080 (or open web/index.html directly via file://)
   ```

## Walkthrough of the 30-second logged-out cockpit

The interactive web application in `web/index.html` opens directly into a dark-mode clinical pharmacy verification workspace requiring zero login or external CDN calls.

- **Preloaded shortage cases and custom builder:** Switch among eight flagship cases from `data/shortage_bench_100.json` (covering calcium 3x elemental salt traps, neonatal benzyl-alcohol gasping syndrome blocks, hydromorphone 1 mg/mL versus 2 mg/mL cabinet swaps, intrathecal methotrexate preservative blocks, ketorolac renal contraindications, norepinephrine 0.50x salt-to-base gates, cefepime renal neurotoxicity gates, and verified 1:1 IV proton-pump inhibitor interchanges) or choose **Custom substitution input** to test any combination live.
- **Vial A versus substitute Vial B diff:** Inspect dynamic inline SVG pharmacy vial schematics alongside a six-dimension structured comparison table comparing active moiety, parsed per-milliliter concentration, salt and lipid formulation, route compatibility, inactive excipients, and organ clearance.
- **Mandatory pharmacist blind-dose override gate:** Verify that `UNSAFE` lethal traps lock out single-click overrides completely, while `CONDITIONAL` holds open a native modal `<dialog>` requiring the verifying pharmacist to enter an independent recalculated dose multiplier or renal interval (for example, `0.50x` for norepinephrine bitartrate or `1 g q24h` for cefepime at CrCl 25 mL/min), enter license credentials, and attest to FDA Structured Product Label (SPL) verification before generating an audit record.
- **Nebius `nvidia/Nemotron-3.5-Super-VL` and Tavily grounding panel:** Inspect the strict JSON label-extraction payload from Nebius Token Factory alongside authoritative DailyMed, FDA Drug Shortages, and ASHP citation links.

## Alignment with official judging criteria

The sections below map ShortageShield's implementation directly to the four official Nebius AI Builder Hackathon judging criteria and bonus partner tracks.

### Technological implementation

ShortageShield calls the Nebius Token Factory inference endpoint (`https://api.tokenfactory.nebius.com/v1/chat/completions`) directly in `shortageshield/nebius_client.py` without third-party routers. Multimodal perception (`extract_drug_label_info_with_meta`) uses `nvidia/Nemotron-3.5-Super-VL` engineered for its multimodal reasoning-token budget (`max_tokens=4096`, `multimodal_tokens: image`) to parse vial photos or shortage bulletins into strict `DrugInfo` JSON. Live testing (`outputs/nebius_live_benchmark.json`) verified **`6/6` (`100.0%`)** PNG vial OCR → `SafetyFirewall` accuracy and **`6/6`** exact NDC extraction, while our 15-case hard adversarial ablation proved empirically that pure `Nemotron-3.5-Super-VL` alone scored `73.3%` (`11/15`, including 1 `cidofovir CrCl=55` lethal escape and 3 hard-stop downgrades) versus **`100.0%` (`15/15`, 0 escapes)** with `SafetyFirewall` in `<0.05 ms`. Every verification can also be exported as a tamper-evident **SHA-256 audit receipt**.

### Presentation and documentation

Every architectural claim, rule threshold, and benchmark figure is reproducible offline and cross-referenced in `CLAIMS.md`, `G0_BLUEPRINT.md`, and `docs/`. The zero-dependency cockpit in `web/index.html` lets judges inspect side-by-side vial diffs, naive baseline failure modes, and blind-dose override gates immediately.

### Potential impact

Hospital drug shortages routinely force pharmacies to stock unfamiliar concentrations, alternative salts, or multidose preserved vials under severe time pressure. Documented sentinel incidents analyzed by the Institute for Safe Medication Practices (ISMP) and the American Society of Health-System Pharmacists (ASHP) show catastrophic overdoses when clinicians apply volume-for-volume or ingredient-name assumptions during shortages. On our 100-case FDA SPL benchmark (`data/shortage_bench_100.json`), naive ingredient-and-route matching catches only `12.3%` (`8/65`) of lethal traps while falsely blocking `25.0%` (`5/20`) of safe equivalents. `SafetyFirewall` blocks `100.0%` (`65/65`) of lethal traps, catches `100.0%` (`80/80`) of total hazards (`65 UNSAFE` + `15 CONDITIONAL`), and achieves a `0.0%` (`0/20`) false-block rate.

### Quality of the idea

Rather than asking a probabilistic language model to decide life-safety pharmacology on its own, ShortageShield assigns each layer the task it performs best: vision-language models parse messy physical vial labels, live web grounding retrieves current regulatory bulletins, deterministic pharmacy rules enforce non-negotiable safety boundaries, and a blind-dose human-in-the-loop gate prevents automation complacency during conditional overrides.

## Partner track eligibility

ShortageShield qualifies for two official Builder Program partner tracks in addition to the Overall competition.

| Partner track | Model or endpoint used | Implementation location | Core contribution |
| --- | --- | --- | --- |
| **Best Use of NVIDIA** | `nvidia/Nemotron-3.5-Super-VL` hosted on Nebius Token Factory (`https://api.tokenfactory.nebius.com/v1/chat/completions`) | `shortageshield/nebius_client.py`, `shortageshield/agent.py`, `scripts/run_live_nebius_eval.py`, and `web/index.html` | Multimodal vial-label PNG OCR (`6/6` = `100%` live NDC & safety accuracy) + clinical second-opinion reasoning paired with deterministic veto (`outputs/nebius_live_benchmark.json`) |
| **Best Use of Tavily** | Two-stage **`Tavily Search`** (`include_domains` restricted to `fda.gov`, `dailymed.nlm.nih.gov`, `ashp.org`, `accessdata.fda.gov`, `drugshortages.ca`) → **`Tavily Extract`** | `shortageshield/nebius_client.py` (`TavilyVerifier.ground_and_extract`), `shortageshield/cli.py` (`POST /api/grounding`), and `web/index.html` | Grounds shortage status and extracts verbatim Structured Product Label warnings with traceable authoritative URLs, complemented by live zero-key federal openFDA (`shortageshield/regulatory.py`) |

## Optional live Nebius and Tavily verification

If you wish to test live API calls against your own Builder Program credentials, export your keys in your shell session without modifying any repository files and start the local server:

```bash
export NEBIUS_API_KEY="your-nebius-token-factory-key"
export TAVILY_API_KEY="your-tavily-api-key"
python3 -m shortageshield.cli --serve 8080
# Open http://127.0.0.1:8080 to upload a vial photo/text into Nemotron 3.5 Super VL
# or fetch live FDA/DailyMed/ASHP grounding via Tavily
```
