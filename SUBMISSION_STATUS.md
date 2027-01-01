## Live Portal Status (Verified 2027-01-01)
- **Devpost Draft Status:** **SAVED DRAFT `#1374402`** (`Manage team` + `Project overview` + 22 `Additional info` fields saved)
- **Direct Edit URL:** https://devpost.com/submit-to/32197-nebius-ai-builder-hackathon/manage/submissions/1374402-shortageshield/project_details/edit
- **Staged Screenshot:** `/Users/ahmedzayed/Downloads/To-Upload/Nebius_ShortageShield_Cockpit.png`

---

# Nebius AI Builder Hackathon — Devpost Submission Pack (`ShortageShield`)
**Portal:** https://nebiusaibuilderhackathon.devpost.com/  
**Deadline:** **Thursday, 11 March 2027, 21:00 CET (`3:00 PM EST`)**  
**Repository:** `https://github.com/DrAhmed7887/hack-nebius-ai-builder` (`64/64` `pytest` passing, canonical `Apache-2.0` `LICENSE` at root, live Nebius Token Factory `outputs/nebius_live_benchmark.json` verified)  
**Demo Script:** `docs/DEMO_SCRIPT.md` (`< 2m45s` recording guide)  
**Staged Screenshot:** `/Users/ahmedzayed/Downloads/To-Upload/Nebius_ShortageShield_Cockpit.png`

---

## Remaining Human Steps Before Clicking Final "Submit" on Devpost
1. **Merge Finalization PR & 1-Click Public Repo Flip (Required by Nebius Rules §4):** Merge the finalization PR into `main`, verify GitHub About displays **Apache-2.0 license**, and flip `DrAhmed7887/hack-nebius-ai-builder` visibility to **Public** right before submitting (full history scanned clean: `0` secrets, `0` PHI).
2. **Record & Upload `< 3 min` Public YouTube Demo Video (`docs/DEMO_SCRIPT.md`):** Export `NEBIUS_API_KEY` and `TAVILY_API_KEY`, run `python3 -m shortageshield.cli --serve 8080`, demonstrate live `nvidia/Nemotron-3.5-Super-VL` vial-label extraction + live Tavily FDA/DailyMed/ASHP grounding + deterministic `SafetyFirewall` blocking lethal substitutions and enforcing the blind-dose override gate, with spoken audio explaining Nebius Token Factory + NVIDIA Nemotron 3.5 Super VL + Tavily.
3. **Update Devpost Draft `#1374402` & Click Submit:** Paste the public YouTube URL, refresh the Project Story below (`57/57` tests + live runtime bridge), and submit before **11 March 2027, 21:00 CET**.

---

## Devpost Form Fields (Copy-Paste Ready)

- **Project Name:** `ShortageShield`
- **Elevator Pitch (<= 200 chars):** `Hospital drug-shortage substitution verifier pairing NVIDIA Nemotron 3.5 Super VL on Nebius Token Factory & Tavily FDA/SPL grounding with a <0.05ms deterministic SafetyFirewall (65/65 traps blocked).`
- **Partner Tracks Selected:**
  1. `NVIDIA Track: Best Use of Nemotron 3.5 Super VL`
  2. `Best Use of Tavily`
- **Built With:** `python`, `nebius-token-factory`, `nvidia-nemotron-3.5-super-vl`, `tavily`, `pydantic`, `httpx`, `html5`, `javascript`, `pytest`

### Project Story (Markdown)
#### Inspiration
During hospital drug shortages, pharmacists and clinicians must substitute unfamiliar vials, concentrations, salt forms, and emergency imports under extreme time pressure. Pure LLM chat wrappers are unsafe for substitution decisions because probabilistic text generation can overlook a 3x elemental calcium mismatch (`calcium chloride` vs `calcium gluconate`), a neonatal benzyl-alcohol preservative causing fatal gasping syndrome (Gershanik et al., PMID `7133084`), an anuric `CrCl = 0` ketorolac/cidofovir contraindication, or an unparseable/European-decimal concentration slip.

#### What it does
**ShortageShield** strictly separates **multimodal perception and live regulatory retrieval** from **deterministic life-safety enforcement** via a 4-stage clinical pipeline (`ShortageShieldAgent` + tamper-evident SHA-256 audit receipts):
1. **Multimodal Vial & Bulletin Intake (`nvidia/Nemotron-3.5-Super-VL` on Nebius Token Factory):** Direct runtime calls to `https://api.tokenfactory.nebius.com/v1/chat/completions` (`shortageshield/nebius_client.py`, bridged live at `POST /api/extract-label` and `POST /api/pipeline`) parse real pharmacy vial label PNGs or shortage bulletins into strict JSON, tuned for Nemotron 3.5 Super VL's multimodal reasoning-token budget.
2. **Live Regulatory Grounding (Two-Stage `Tavily Search -> Tavily Extract` + Federal `openFDA`):** Queries authoritative regulatory domains (`fda.gov`, `dailymed.nlm.nih.gov`, `ashp.org`, `accessdata.fda.gov`) via Tavily Search & Extract (`POST /api/grounding`), paired with zero-key live federal openFDA Drug Shortages & SPL Label API lookups (`POST /api/openfda`).
3. **Zero-LLM `SafetyFirewall` (`shortageshield/firewall.py` + `web/index.html`):** Enforces concentration windows, fail-closed holds on unparseable/ambiguous strengths, salt/lipid/depot traps, neonatal (<28d) and intrathecal/epidural neurotoxic preservative blocks, and FDA renal `CrCl` cutoffs (including `cidofovir <= 55` inclusive and `renal_impairment=True` without numeric CrCl) in **`<0.05 ms`**, with a mandatory blind-dose recalculation override gate and downloadable **SHA-256 audit receipt**.

#### Verified Live Nebius Token Factory & 100-Case Benchmark Results
- **Live Multimodal PNG Vial OCR → `SafetyFirewall` (`nvidia/Nemotron-3.5-Super-VL`, `n = 6` hospital vial PNGs):** **`100.0%` (`6/6`)** end-to-end safety accuracy and **`100.0%` (`6/6`)** exact NDC extraction (`outputs/nebius_live_benchmark.json`).
- **Live Hard Adversarial Ablation (`n = 15`):** Pure `nvidia/Nemotron-3.5-Super-VL` alone scored **`73.3%` (`11/15`)** with **`1` critical lethal escape** (`cidofovir` at exact `CrCl = 55 mL/min` FDA Boxed Warning predicted `SAFE`) and **`3` unsafe-to-conditional downgrades** (`hydromorphone 1 vs 2 mg/mL`, `calcium chloride vs gluconate 3x`, high-alert concentration trap). Pairing Nemotron 3.5 Super VL with **`SafetyFirewall`** achieved **`100.0%` (`15/15`, `0` escapes)**.
- **100-Case Synthetic FDA SPL Benchmark (`outputs/eval_summary.json`):** **`100.0%` (`65/65`)** lethal traps blocked vs `12.3%` (`8/65`) naive baseline (`57` lethal escapes prevented); **`0.0%` (`0/20`)** false-block rate on verified `SAFE` equivalents vs `25.0%` (`5/20`) naive.
- **Automated Verification:** **`64/64` `pytest` tests passing** + live federal openFDA shortage verification (`6/6` SPL labels retrieved).
