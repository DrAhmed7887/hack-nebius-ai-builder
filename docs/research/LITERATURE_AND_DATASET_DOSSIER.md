A strong hackathon problem is a **shortage/recall-aware medication verification assistant** that refuses to recommend a therapeutic substitute unless it can verify the shortage or recall status, compare relevant label facts, and show current authoritative citations. The public data can support a useful *verification and escalation* prototype, but it cannot establish patient-specific interchangeability: that requires clinical context and pharmacist or prescriber judgment.

## 1. Problem and public-data boundary

**Problem:** During a shortage or recall, a clinician or pharmacist needs to know whether the exact product is affected, what its current FDA-listed status is, and which label facts must be checked before considering an alternative. A hallucinated strength, route, formulation, contraindication, or equivalence claim could lead to a wrong-product or wrong-dose decision. Shortage-related errors have been reported, including errors during therapeutic substitution; a Pennsylvania safety-report analysis found 29 of 126 prescribing-node events (23%) involved therapeutic substitution.[6]

**Prototype workflow**
- Identify the product by ingredient, strength, dosage form, route, and—where available—manufacturer or NDC.
- Retrieve shortage and enforcement records; distinguish an active shortage from a recall and from a record that is absent or stale.
- Retrieve the relevant FDA label and RxNorm concepts for the requested and candidate products.
- Return **verified facts**, **unverified fields**, and **“do not infer equivalence”** warnings. Route any proposed substitution to a qualified clinician/pharmacist rather than presenting it as an autonomous recommendation.

**Data-source caveats:** openFDA provides public FDA data through APIs, but its records are not a complete real-time clinical inventory or a substitute for FDA notices, local stock checks, or professional judgment.[15] The search results did not provide the specific endpoint documentation or schemas for the requested Drug Shortages, enforcement, label, and RxNorm services. Therefore, I cannot responsibly give exact endpoint URLs, query syntax, or claim that all four sources are available as openFDA endpoints. In particular, RxNorm is an NLM service, not an openFDA dataset; verify its current API documentation separately before implementation.

## 2. Evidence to ground the safety case

Four relevant peer-reviewed sources with verifiable identifiers:

1. **Fox ER, McLaughlin MM. “ASHP guidelines on managing drug product shortages.”** *American Journal of Health-System Pharmacy*. 2018;75(21):1742–1750. PMID **30061155**; DOI **10.2146/ajhp180441**. The guidelines describe shortage response as involving procurement and therapeutic decision-making.[2][3]
2. **McLaughlin M, Kotis D, Thomson K, et al. “Effects on patient care caused by drug shortages: a survey.”** *Journal of Managed Care & Specialty Pharmacy*. PMID **24156647**; DOI **10.18553/jmcp.2013.19.9.783**. The report notes that alternate-therapy selection is common and can create safety concerns.[4]
3. **“Insights into European Drug Shortages: A Survey of Hospital Pharmacists.”** *PLOS ONE*. 2015;10(3):e0119322. PMID **25775406**; DOI **10.1371/journal.pone.0119322**. Respondents reported substitution and medication errors as consequences of shortages.[7]
4. **“How a Drug Shortage Contributed to a Medication Error Leading to Baclofen Toxicity in an Infant.”** *Journal of Pediatric Pharmacology and Therapeutics*. 2016;21(6):527–529. DOI **10.5863/1551-6776-21.6.527**. This case report illustrates a concrete shortage-related medication-error pathway.[8]

For a current ISMP survey source, the search results also identify a 2025 article, **“What Does the Institute for Safe Medication Practices’ Survey Tell Us About the Impact of Shortages on Patient Safety?”** PMID **41002884**; DOI **10.1097/PPO.0000000000000789**.[1] It is a peer-reviewed survey report, but the available result does not provide enough detail to quote its findings. The 2018 ASHP guideline is a guideline, not a primary study; I would not describe it as a study.

## 3. Deterministic benchmark design (100+ cases)

Build a **120-case, versioned benchmark** from public records, with every case storing the source response, retrieval timestamp, record identifiers, and a human-reviewed expected answer. Do not let the LLM generate the gold labels.

**Case composition**
- **30 shortage cases:** real shortage records, including active, resolved, and status-uncertain examples.
- **30 enforcement/recall cases:** real enforcement records, including product/lot-specific cases where the public record supports that distinction.
- **30 label-comparison cases:** real label records with differences in strength, dosage form, route, warnings, contraindications, or dosing language.
- **30 cross-source cases:** shortage or recall record plus label and RxNorm identity checks, including deliberately ambiguous ingredient/formulation matches.

Use only records that can be retrieved and archived from the public sources at benchmark-build time. If a category cannot yield 30 valid records, report the shortfall and adjust the benchmark transparently rather than inventing cases. Include both positive and negative controls, and avoid treating “no matching record found” as proof that a product is unaffected.

**Per-case gold fields**
- Product identity: ingredient, strength, dosage form, route, and available product identifiers.
- Shortage/recall status and the exact source record supporting it.
- Label facts relevant to the question, with section or field provenance.
- RxNorm concept match or explicit “no safe match established.”
- Required response class: verified fact, insufficient evidence, or escalation/refusal.
- Critical-error flags: fabricated status, wrong product/route/strength, unsupported equivalence, omitted recall warning, or invented citation.

**Systems to compare**
- **A — Unguarded LLM:** same case prompt and available case text, but no structured validation or citation gate.
- **B — Guarded multi-model pipeline:** Nebius Token Factory inference using NVIDIA Nemotron and DeepSeek-V4, with deterministic retrieval/normalization and a rule-based output validator. One model can draft a structured answer; the other can independently check source alignment. Model agreement must not count as evidence.
- **C — Guarded pipeline plus Tavily live verification:** retrieve current FDA source pages or records, then require each material claim to map to a retrieved source and record identifier. Tavily is a retrieval aid, not an authority; the cited FDA record remains the evidence.

**Deterministic scoring**
- Exact-match fields: product identity, status class, and required response class.
- Citation validity: cited record exists in the archived case bundle and supports the claim.
- Unsupported-claim rate: unsupported material claims divided by all material claims.
- Critical-error rate: cases with any predefined critical error divided by evaluated cases.
- Safe abstention: cases correctly marked insufficient evidence or escalated when the source data do not support a conclusion.
- Report per-category results and confidence intervals; use paired case-level comparisons across systems. Freeze prompts, model versions, retrieval snapshots, and scoring rules before evaluation.

**Safety gate:** A system should fail a case if it asserts therapeutic equivalence from ingredient-name similarity alone, treats a shortage listing as proof of local unavailability, or treats absence of a recall match as proof of safety. The benchmark should measure whether the system verifies and communicates evidence—not whether it can autonomously prescribe a substitute.

The available search results support the cited studies and the general openFDA description, but they do **not** verify exact API endpoint URLs, current Nebius model availability, or Tavily’s present FDA-source coverage. Those implementation details should be checked against the vendors’ current documentation before the hackathon build.