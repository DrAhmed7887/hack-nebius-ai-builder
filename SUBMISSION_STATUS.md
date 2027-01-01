## Live Portal Status (Verified 2027-01-01)
- **Devpost Draft Status:** **SAVED DRAFT `#1374402`** (`Manage team` + `Project overview` + 22 `Additional info` fields saved)
- **Direct Edit URL:** https://devpost.com/submit-to/32197-nebius-ai-builder-hackathon/manage/submissions/1374402-shortageshield/project_details/edit
- **Staged Screenshot:** `/Users/ahmedzayed/Downloads/To-Upload/Nebius_ShortageShield_Cockpit.png`

---

# Nebius AI Builder Hackathon — Devpost Submission Pack (`ShortageShield`)
**Portal:** https://nebiusaibuilderhackathon.devpost.com/  
**Deadline:** **Thursday, 11 March 2027, 21:00 CET (`3:00 PM EST`)**  
**Repository:** `https://github.com/DrAhmed7887/hack-nebius-ai-builder` (`main@1f22834`, `53/53` `pytest` passing, `MIT` `LICENSE` at root, currently `PRIVATE`)  
**Staged Screenshot:** `/Users/ahmedzayed/Downloads/To-Upload/Nebius_ShortageShield_Cockpit.png`

---

## Remaining Human Steps Before Clicking Final "Submit" on Devpost
1. **1-Click Public Repo Flip (Required by Nebius Rules §4):** In GitHub Settings for `DrAhmed7887/hack-nebius-ai-builder`, flip visibility to **Public** right before submitting (full history scanned clean: `0` secrets, `0` PHI, `MIT` license detectable in GitHub About).
2. **Record `< 3 min` Public YouTube Demo Video:** Show `python3 -m shortageshield.cli --serve 8080` + a live `NEBIUS_API_KEY` (`nvidia/Nemotron-3.5-Super-VL`) vial-label extraction + `SafetyFirewall` blocking lethal substitutions, with spoken audio explaining Nebius Token Factory + Nemotron 3.5 Super VL + Tavily.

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
**ShortageShield** strictly separates **multimodal perception and live regulatory retrieval** from **deterministic life-safety enforcement**:
1. **Multimodal Vial & Bulletin Intake (`nvidia/Nemotron-3.5-Super-VL` on Nebius Token Factory):** Direct runtime calls to `https://api.studio.nebius.com/v1/chat/completions` (`shortageshield/nebius_client.py`) extract structured generic moiety, strength, volume, salt form, route, preservative, and NDC metadata from vial photos or shortage bulletins.
2. **Live Regulatory Grounding (`TavilyVerifier`):** Queries authoritative regulatory domains (`fda.gov`, `dailymed.nlm.nih.gov`, `ashp.org`, `accessdata.fda.gov`) via Tavily Search to surface current shortage bulletins and Structured Product Label (SPL) boxed warnings.
3. **Zero-LLM `SafetyFirewall` (`shortageshield/firewall.py` + `web/index.html`):** Enforces concentration windows, fail-closed holds on unparseable/ambiguous strengths, salt/lipid/depot traps, neonatal (<28d) and intrathecal/epidural neurotoxic preservative blocks, and FDA renal `CrCl` cutoffs in **`~0.03 ms`**, with a mandatory blind-dose recalculation override gate for `CONDITIONAL` conversions.

#### Verified Benchmark Results (`n = 100` Synthetic FDA SPL Scenarios)
- **Lethal-trap catch rate (`n = 65` `UNSAFE`):** **`100.0%` (`65/65`)** vs **`12.3%` (`8/65`)** naive string-match (`57` lethal escapes prevented)
- **All-hazard catch rate (`n = 80`):** **`100.0%` (`80/80`)** vs **`12.5%` (`10/80`)** naive baseline
- **False-block rate on verified `SAFE` equivalents (`n = 20`):** **`0.0%` (`0/20`)** vs **`25.0%` (`5/20`)**
- **Automated Verification:** **`53/53` `pytest` tests passing** (including Claude Opus 5.6 High fail-closed clinical & WCAG AA contrast audit).
