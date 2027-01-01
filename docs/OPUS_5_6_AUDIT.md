# Claude Opus 5.6 High Web Audit — `DrAhmed7887/hack-nebius-ai-builder`

- **Model:** `Claude Opus 5.6 High` (`claude.ai` Web + GitHub Repository Sync)
- **Claude Web Session:** https://claude.ai/chat/be311bb7-e37a-3a8e-8f8d-806314df2f84
- **Claude Private Project:** https://claude.ai/project/01a2d1c7-1eee-708d-8c01-e6260da119c3
- **Applied Surgical Edits:** `3`
- **Added Regression Suite:** `tests/test_opus56_audit.py`
- **Verification:** `============================== 57 passed ==============================` & `cli --demo` (`rc=0`)

## Adversarial Findings

1. FIXED, critical: strengths the parser cannot compare skipped the concentration guard and returned SAFE. Examples: hydromorphone '1 mg' to '10 mg', epinephrine '1:10,000' to '1:1000', insulin '100 IU/mL' to '500 IU/mL', and '.5 mg/mL' or '0,5 mg/mL' (both parsed as 5) to '5 mg/mL'. These now return at least CONDITIONAL in firewall.py and the browser mirror (and the cockpit diff table flags unparseable concentrations in amber instead of green).
2. FIXED, critical: in the cockpit custom form, CrCl 0 (anuria) or a blank field silently became 80 mL/min, so ketorolac showed SAFE with 'Organ clearance verified'. Zero, blank and invalid values now evaluate as 0 and fail closed, and the `pt-crcl` HTML input allows `min="0"`.
3. FIXED (`1f22834` + finalization), high: cidofovir `CrCl <= 55 mL/min` boundary is inclusive (`<= 55`) in both `firewall.py` and the `web/index.html` mirror; `renal_impairment=True` without numeric `CrCl` now fails closed (`UNSAFE` for `>=30 mL/min` FDA hard contraindications, `CONDITIONAL` for dabigatran `<15 mL/min`).
4. DOCUMENTED, medium: norepinephrine `SS-038` blind-dose gate accepts both base-to-salt (`2.0x`) and salt-to-base (`0.50x`) notations during pharmacist read-back.
5. FIXED (finalization), medium: word-boundary regex (`\biron\b` and `\b<drug>\b`) applied across moiety extraction, salt equivalence, and renal rules in both `firewall.py` and `web/index.html` so `spironolactone` and `buspirone` never collide with `iron`.
6. FIXED (`1f22834`), medium: `CLAIMS.md` updated to Gershanik et al. `PMID 7133084` (neonatal gasping syndrome), and `shortageshield/cli.py --demo` now reads `headline.lethal_escapes_prevented` (`57`).
