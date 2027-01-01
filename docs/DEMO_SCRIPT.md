# ShortageShield — Demo Video Recording Script (< 2m 45s)

**Target length:** `2:30–2:45` (strictly under the Nebius Rules §4 `3:00` cap)  
**Audio requirement (Rules §4):** Spoken narration explicitly explaining how ShortageShield uses **Nebius Token Factory**, **NVIDIA Nemotron 3.5 Super VL**, and **Tavily Search**.  
**Visibility:** Public YouTube video (no copyrighted music or third-party trademarks).

---

## Pre-Recording Setup (30 seconds before hitting Record)

```bash
export NEBIUS_API_KEY="your-nebius-token-factory-key"
export TAVILY_API_KEY="your-tavily-api-key"
python3 -m shortageshield.cli --serve 8080
```

Open `http://127.0.0.1:8080` in a clean 1440×900 browser window (no personal bookmarks bar). Confirm the **Live Nebius + Tavily Runtime Bridge** pill reads:
`Server connected · Nebius VL: LIVE · Tavily: LIVE`.

---

## Shot-by-Shot Script

### 0:00 – 0:25 | The Problem & Architecture Hook
- **On screen:** Top of `http://127.0.0.1:8080` showing `SS-023 · Calcium chloride 100 mg/mL -> calcium gluconate 100 mg/mL` blocked in red (`UNSAFE · CALCIUM_TRAP`).
- **Voiceover:**  
  "During hospital drug shortages, pharmacists have to substitute unfamiliar vials under extreme time pressure. Asking a plain LLM to approve a substitution is dangerous—probabilistic models can miss a 3x elemental calcium trap where both vials say 100 mg/mL, or miss benzyl alcohol in a neonate. **ShortageShield** separates multimodal perception and live regulatory search from deterministic life-safety enforcement."

### 0:25 – 0:55 | Deterministic Hard Blocks vs Naive Baseline
- **On screen:**
  1. Point to `SS-023` (`CALCIUM_TRAP` hard block, pharmacist override checkbox **locked**).
  2. Click preset **NICU Benzyl Alcohol Block (`SS-045`)** — show `NEONATAL_PRESERVATIVE_BLOCK` stopping bacteriostatic saline in a preterm neonate.
  3. Click preset **Hydromorphone 1 vs 2 mg/mL (`SS-004`)** — show `CONCENTRATION_GUARD` catching a 2x opioid overdose trap.
- **Voiceover:**  
  "Every substitution runs through our pure-Python deterministic `SafetyFirewall` in under 0.05 milliseconds. Notice on calcium chloride versus gluconate, NICU benzyl alcohol, and hydromorphone 1 versus 2 mg/mL: a naive ingredient matcher falsely clears these as safe, while ShortageShield hard-locks dispensing so no single click can override a lethal trap."

### 0:55 – 1:25 | Mandatory Blind-Dose Override Gate & Zero False Blocks
- **On screen:**
  1. Click preset **Norepinephrine Salt Gate (0.5x) (`SS-038`)** -> click **Open blind-dose override gate** -> enter `0.50x`, license `RPh-4821`, check FDA SPL attestation -> click **Confirm verified override** -> show timestamped audit entry.
  2. Click preset **Pantoprazole -> Esomeprazole (Safe) (`SS-096`)** -> show green `SAFE` verdict while naive string-matching falsely blocks it.
- **Voiceover:**  
  "For quantitative conversions like norepinephrine base to bitartrate, ShortageShield issues a `CONDITIONAL` hold and forces a blind-dose recalculation gate before unlocking dispensing. Meanwhile, verified 1:1 ASHP shortage equivalents like IV pantoprazole to esomeprazole pass with zero false blocks."

### 1:25 – 2:10 | Live Nebius Token Factory (`nvidia/Nemotron-3.5-Super-VL`) + Tavily Grounding
- **On screen:**
  1. Scroll to the **Nebius Nemotron 3.5 Super VL and Tavily citations** panel.
  2. Upload a vial photo (or paste raw label text: `Calcium Gluconate Injection USP 100 mg/mL IV 10 mL vial, preservative-free`) and click **Extract Vial B via Nemotron VL**.
  3. Show the live JSON response returned directly from `https://api.studio.nebius.com/v1/chat/completions` (`nvidia/Nemotron-3.5-Super-VL`), automatically populating Vial B and triggering `SafetyFirewall`.
  4. Click **Fetch live Tavily FDA/ASHP grounding** and show live authoritative `fda.gov` / `dailymed.nlm.nih.gov` / `ashp.org` citations refresh.
- **Voiceover:**  
  "Here is how we use our Nebius and partner stack at runtime. Clicking **Extract Vial B** calls **NVIDIA Nemotron 3.5 Super VL** directly on **Nebius Token Factory** to parse vial photos or shortage bulletins into strict JSON—no third-party routers. Clicking **Tavily grounding** queries Tavily Search restricted to FDA, DailyMed, and ASHP domains for live shortage status and boxed warnings. Even if we request an LLM second opinion, our deterministic firewall always retains final veto power."

### 2:10 – 2:40 | 100-Case FDA SPL Benchmark & CLI Verification
- **On screen:** Scroll to the **100-case FDA SPL benchmark** table, then briefly flash terminal running:
  `python3 -m shortageshield.cli --demo` and `pytest -q` (`57 passed`).
- **Voiceover:**  
  "Across 100 public FDA SPL shortage cases—with zero patient data—ShortageShield blocks 100% of lethal traps (65 out of 65 versus 12.3% for naive matching), achieves 0% false blocks on safe equivalents, and passes all 57 automated clinical and accessibility tests. ShortageShield is Apache-2.0 open source and ready to verify offline or live with your Nebius and Tavily keys in 60 seconds. Thanks for watching."
