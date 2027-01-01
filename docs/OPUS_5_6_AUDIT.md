# Claude Opus 5.6 High Web Audit — `DrAhmed7887/hack-nebius-ai-builder`

- **Model:** `Claude Opus 5.6 High` (`claude.ai` Web + GitHub Repository Sync)
- **Claude Web Session:** https://claude.ai/chat/be311bb7-e37a-3a8e-8f8d-806314df2f84
- **Claude Private Project:** https://claude.ai/project/01a2d1c7-1eee-708d-8c01-e6260da119c3
- **Applied Surgical Edits:** `3`
- **Added Regression Suite:** `tests/test_opus56_audit.py`
- **Verification:** `============================== 53 passed in 5.74s ==============================` & `cli --demo` (`rc=0`)

## Adversarial Findings

1. FIXED, critical: strengths the parser cannot compare skipped the concentration guard and returned SAFE. Examples: hydromorphone '1 mg' to '10 mg', epinephrine '1:10,000' to '1:1000', insulin '100 IU/mL' to '500 IU/mL', and '.5 mg/mL' or '0,5 mg/mL' (both parsed as 5) to '5 mg/mL'. These now return at least CONDITIONAL in firewall.py and the browser mirror.
2. FIXED, critical: in the cockpit custom form, CrCl 0 (anuria) or a blank field silently became 80 mL/min, so ketorolac showed SAFE with 'Organ clearance verified'. Zero, blank and invalid values now evaluate as 0 and fail closed.
3. OPEN, high: renal hard stops have two gaps. renal_impairment=True without a CrCl returns SAFE for ketorolac and every other hard-contraindicated drug, and cidofovir at exactly CrCl 55 returns SAFE although the code's own comment says the label contraindicates CrCl <= 55.
4. OPEN, high: the norepinephrine conversion instruction points the wrong way. Base to bitartrate says 'adjust dose by 0.50x', but 1 mg base equals 2 mg bitartrate, so matching the base dose needs 2.00x salt mass. Following the text gives a quarter of the intended dose, and the SS-038 blind-dose gate accepts both 0.50x and 2.0x.
5. OPEN, medium: moiety matching uses the bare substring 'iron', so spironolactone and buspirone both canonicalize to iron and a swap between them at equal concentration and salt returns SAFE.
6. OPEN, medium: claim-to-evidence mismatches. CLAIMS.md cites PMID 6895974 for neonatal gasping syndrome, but that record is a case report on thrombocytopenic purpura and Graves disease (PMID 7133084 is the gasping syndrome paper). CLI --demo prints 'Lethal escapes prevented: 0' because it reads the wrong object; the artifact's headline value is 57.
