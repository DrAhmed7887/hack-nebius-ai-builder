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

### 1:25 – 2:10 | Live Nebius Token Factory (`nvidia/Nemotron-3.5-Super-VL`) + openFDA + Tavily Search & Extract
- **On screen:**
  1. Scroll to the **Live Nebius + Tavily Runtime Bridge** panel.
  2. Click built-in hospital vial PNG chip **`SS-023 · Calcium Gluconate`** (or **`SS-045 · Bacteriostatic NaCl`**) — show the actual vial label photo appear and watch live `nvidia/Nemotron-3.5-Super-VL` on `https://api.tokenfactory.nebius.com/v1/chat/completions` extract NDC, concentration, salt, and preservative into Vial B and fire `SafetyFirewall`.
  3. Click **Check live openFDA shortage & SPL** (works live with zero API key!) and **Tavily Search + Extract grounding** to pull live FDA/DailyMed/ASHP shortage bulletins and boxed warnings.
  4. Click **Download SHA-256 audit receipt (.json)** to show tamper-evident P&T pharmacy logging.
- **Voiceover:**  
  "Here is our live Nebius and partner stack in action. Clicking any hospital vial photo sends the PNG directly to **NVIDIA Nemotron 3.5 Super VL** on **Nebius Token Factory**—no third-party routers—achieving 100% end-to-end vision-to-safety and NDC accuracy across all 6 test vials. Clicking **openFDA** and **Tavily Search + Extract** pulls live federal shortage status and verbatim SPL boxed warnings. And every decision exports a tamper-evident SHA-256 pharmacy audit receipt."

### 2:10 – 2:45 | Live Nebius Ablation + 100-Case FDA SPL Benchmark
- **On screen:** Scroll to the **Live Nebius Token Factory Evaluation** table (`Pure Nemotron 73.3%` with `EDGE-01` cidofovir `CrCl=55` lethal escape vs **`ShortageShield 100.0%`**, `0` escapes) and the 100-case benchmark (`65/65` traps blocked, `64 passed` pytest).
- **Voiceover:**  
  "Why combine Nemotron 3.5 Super VL with a deterministic firewall? On our live 15-case adversarial ablation on Nebius Token Factory, Nemotron alone scored 73.3%—missing an exact CrCl-55 cidofovir FDA Boxed Warning and softening three lethal traps like hydromorphone 1 versus 2 mg/mL to conditional. Pairing Nemotron's multimodal vision with our sub-0.05 millisecond `SafetyFirewall` hits 100% with zero escapes—and 65 out of 65 across our 100-case FDA SPL benchmark, verified by 64 automated tests. Apache-2.0 open source, ready to run in 60 seconds. Thanks for watching."
