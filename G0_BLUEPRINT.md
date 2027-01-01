# ShortageShield: Winning Architecture & Evaluation Specification

**Hackathon:** Nebius AI Builder Hackathon (18 Dec 2026 – 11 Mar 2027)  
**Tracks:** Overall + NVIDIA Track (Nemotron 3.5 Super VL) + Best Use of Tavily  
**Core Product:** Hospital pharmacist / clinician drug-shortage therapeutic-substitution safety verifier  
**Status:** Submission-ready technical specification

---

## 1. Winning Thesis

Most LLM-based clinical tools fail because they reason probabilistically about life-safety decisions. ShortageShield wins by separating **probabilistic understanding** (vision-language + clinical reasoning LLMs) from **deterministic safety enforcement** (hard-coded pharmacy rules against live regulatory APIs).

The architecture delivers:
1. **Multimodal intake** – pharmacists upload a photo of a vial label or a shortage bulletin PDF; Nemotron 3.5 Super VL extracts drug, concentration, NDC, and lot info.
2. **Live regulatory grounding** – Tavily Search/Extract pulls the current FDA shortage status, DailyMed SPL, and ASHP guidance in real time.
3. **Hard safety firewall** – deterministic checks for concentration, salt-form, renal dosing, and neonatal preservative safety run *before* any LLM recommendation is shown.
4. **Independent second opinion** – DeepSeek-V4-Pro-0813 re-verifies the LLM output to catch hallucinated substitutions.
5. **Auditable benchmark** – a 100-case deterministic test suite proves safety to judges and hospital stakeholders.

---

## 2. System Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                     CLINICIAN / PHARMACIST UI                   │
│  (React + TypeScript)                                           │
│  • Upload vial label image / shortage bulletin PDF              │
│  • Enter patient context (age, weight, CrCl, route, indication) │
│  • View: Substitution verdict, safety flags, audit trail        │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                  ORCHESTRATOR (FastAPI / Python)                │
│  • Request ID, idempotency, HIPAA-lite audit logging            │
│  • Fan-out to parallel workers                                  │
│  • Final verdict assembly & firewall enforcement                │
└─────────────────────────────────────────────────────────────────┘
                              │
        ┌─────────────────────┼─────────────────────┐
        ▼                     ▼                     ▼
┌───────────────┐   ┌─────────────────┐   ┌─────────────────┐
│  NEMOTRON     │   │   TAVILY        │   │   openFDA /     │
│  3.5 SUPER VL │   │   SEARCH+EXTRACT│   │   DAILYMED /    │
│  (Nebius TF)  │   │   (Grounding)   │   │   ASHP API      │
│  • VLM OCR    │   │  • FDA shortage │   │  • SPL sections │
│  • Label parse│   │  • ASHP bulletin│   │  • RxNorm/NDC   │
│  • Table extraction│ │  • DailyMed   │   │                 │
└───────┬───────┘   └────────┬────────┘   └────────┬────────┘
        │                    │                    │
        └────────────────────┼────────────────────┘
                             ▼
                    ┌─────────────────────┐
                    │  STRUCTURED CONTEXT │
                    │  (JSON: drug, conc, │
                    │   salt, route, NDC, │
                    │   shortage_status)  │
                    └──────────┬──────────┘
                               │
                               ▼
                    ┌─────────────────────┐
                    │  DETERMINISTIC      │
                    │  SAFETY FIREWALL    │ ◀── NO LLM. Hard rules only.
                    │  (Concentration,    │
                    │   Salt-form, Renal, │
                    │   Neonatal preserv) │
                    └──────────┬──────────┘
                               │
              ┌────────────────┴────────────────┐
              ▼                                 ▼
    ┌─────────────────┐               ┌─────────────────┐
    │  BLOCK / FLAG   │               │  DEEPSEEK-V4    │
    │  (Hard stop)    │               │  PRO-0813       │
    │                 │               │  (Independent   │
    │  → Clinician    │               │   verifier,     │
    │    alert only   │               │   text-only)    │
    └─────────────────┘               └────────┬────────┘
                                               │
                                               ▼
                                    ┌─────────────────────┐
                                    │  FINAL VERDICT      │
                                    │  SAFE / CONDITIONAL │
                                    │  / UNSAFE + rationale│
                                    └─────────────────────┘
```

---

## 3. Component Specifications

### 3.1 Multimodal Perception — Nemotron 3.5 Super VL (Nebius Token Factory)

**Endpoint:** `nvidia/Nemotron-3.5-Super-VL` via Nebius Token Factory inference API.

**Input:**  
- Image: vial label, ampoule, IV bag label, or scanned shortage bulletin page  
- Text prompt: structured extraction schema

**System Prompt (example):**
```
You are a hospital pharmacy technician AI. Extract the following fields from the image:
- drug_name (generic + brand)
- strength_concentration (e.g., "40 mg/mL")
- volume (e.g., "10 mL vial")
- salt_form (e.g., "sodium succinate", "acetate")
- ndc (if visible)
- route (IV, IM, PO, etc.)
- preservative (e.g., "benzyl alcohol 0.9%")
- expiration / lot (if visible)

Return strict JSON only. If a field is not legible, return null. Do not hallucinate.
```

**Output:** Structured JSON fed into the Deterministic Firewall and Tavily grounding layer.

**Why this wins the NVIDIA Track:** Direct use of Nemotron 3.5 Super VL on Nebius for multimodal document understanding, not just a chatbot wrapper.

---

### 3.2 Live Grounding Layer — Tavily Search & Extract

**Tools:** `tavily_search`, `tavily_extract`

**Queries (generated dynamically from VLM output):**
1. `site:fda.gov drug shortages [drug_name] current status`
2. `site:dailymed.nlm.nih.gov [drug_name] SPL [salt_form] [concentration]`
3. `site:ashp.org drug shortages [drug_name] therapeutic substitution`

**Tavily Extract:** Pull full text from the top FDA/DailyMed/ASHP result to ground the LLM in the *actual* current shortage bulletin and label, not training-data cutoffs.

**Output:** Grounding context object with citations (URL, snippet, date retrieved).

---

### 3.3 Authoritative Data Connectors

| Source | Endpoint | Data Used |
|--------|----------|-----------|
| **openFDA Drug Shortages** | `https://api.fda.gov/drug/shortages.json` | Active shortage status, estimated recovery date, reason |
| **openFDA SPL** | `https://api.fda.gov/drug/label.json` | Active ingredients, inactive ingredients (preservatives), dosage forms, boxed warnings |
| **DailyMed / ASHP** | `https://dailymed.nlm.nih.gov/`, `https://www.ashp.org/drug-shortages` | Structured Product Label contraindications and shortage interchange bulletins |

---

## 4. Implementation Alignment (Submitted Build)

The submitted repository implements this architecture with zero external frontend dependencies and pure-stdlib deterministic safety enforcement so judges can reproduce every metric offline or connect live Nebius and Tavily keys in one command:

- **Multimodal Intake & Second Opinion (`shortageshield/nebius_client.py`):** Calls `nvidia/Nemotron-3.5-Super-VL` directly at `https://api.studio.nebius.com/v1/chat/completions` (`extract_drug_label_info`, `verify_substitution_safety`).
- **Live Regulatory Grounding (`shortageshield/nebius_client.py`):** `TavilyVerifier.search_drug_shortage_info` queries Tavily Search restricted to authoritative regulatory domains (`fda.gov`, `ashp.org`, `dailymed.nlm.nih.gov`, `accessdata.fda.gov`, `drugshortages.ca`).
- **Zero-LLM Deterministic SafetyFirewall (`shortageshield/firewall.py`):** Pure Python 3 standard library rules enforcing concentration ratios, fail-closed unparseable/ambiguous strengths, elemental salt/lipid/depot traps, neonatal/CNS preservative blocks, and FDA renal CrCl cutoffs (`~0.04 ms` mean latency).
- **Local Server & Standalone Cockpit (`shortageshield/cli.py`, `web/index.html`):** Offline-capable HTML5/CSS3/vanilla-JS cockpit with a native `<dialog>` blind-dose override gate plus local HTTP bridge (`GET /api/capabilities`, `/api/eval`; `POST /api/evaluate`, `/api/extract-label`, `/api/grounding`).
- **Benchmark & Verification (`data/shortage_bench_100.json`, `outputs/eval_summary.json`, `tests/`):** 100 public FDA SPL shortage cases (`65 UNSAFE`, `15 CONDITIONAL`, `20 SAFE`) and 57 automated pytest tests.
