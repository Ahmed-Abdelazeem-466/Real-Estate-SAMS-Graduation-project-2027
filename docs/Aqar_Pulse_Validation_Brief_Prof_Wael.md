# Graduation Project Validation Brief
**Department of Data Science — Class of 2027**

- **Project Title:** *Aqar-Pulse: Explainable Fair-Price Classification, Fraud Detection, and Finishing Assessment for Greater Cairo's New Urban Communities*
- **Academic Supervisor:** Prof. Dr. Wael
- **Team Members:** *[Insert Team Names & IDs]*
- **Date:** December 2026

---

## 1. Executive Summary (Abstract)
Nominal property asking prices on Egyptian portals are heavily distorted by long-term installment markups, deceptive broker "bait ads" (entering the upfront down payment as the total price), unstated renovation liabilities, and stale or duplicate listings. Predicting a single raw asking price is therefore unreliable for buyers and investors. Following strategic guidance from **Prof. Dr. Wael**, **Aqar-Pulse** reframes valuation from raw price regression into an explainable **Decision-Intelligence System** whose primary output classifies any residential listing across **Greater Cairo's New Urban Communities (East & West Cairo)** into one of three clear verdicts: **`Opportunity`**, **`Fair`**, or **`Overestimated`**. Around this core verdict, the system integrates three analytical modules: (1) **Anomaly-Based Fraud & Bait-Ad Detection**, (2) **Computer Vision Interior Finishing Classification** on CLIP-verified indoor room photos, and (3) **Location & Rental-Yield Zone Profiling** to highlight promising areas (*مناطق واعدة*). Backed by a completed, schema-validated production dataset of **8,197 listings** (`7,135` for sale + `1,062` rental benchmarks across 9 New Urban Communities, with **99.3% verified GPS coverage**), the models will be served via a bilingual **Telegram Assistant** grounded strictly in deterministic ML tools.

---

## 2. Problem Statement, Scope & Research Questions

### Market Distortions Addressed
1. **Installment vs. Cash Distortion:** Developer 7–10 year payment plans carry 40%–100%+ nominal markups over equivalent cash resales due to inflation and opportunity cost.
2. **Broker Bait Ads & Stale Listings:** Brokers frequently post the down payment in the total-price field, tag installment ads as cash, or leave stale inflation-outdated ads online (>120 days).
3. **Hidden Finishing Liabilities:** Identical-area units differ substantially in true acquisition cost across *Unfinished/Semi-Finished*, *Finished*, and *Furnished* states, yet ~38% of listings omit structured finishing tags.
4. **Yield vs. Growth Trade-offs:** Buyers need objective metrics comparing current rental yield against service accessibility in emerging communities.

### Explicit Geographic Scope (Defense-Ready Boundary)
To avoid uncalibrated extrapolation onto historic inner-city street apartments, Aqar-Pulse is explicitly scoped to **Greater Cairo's 9 New Urban Communities**: *New Cairo, Al Rehab, Madinaty, Mostakbal City, El Shorouk, New Heliopolis, New Administrative Capital, Sheikh Zayed (incl. New Zayed), and 6th of October (incl. October Gardens)*. Out-of-scope central districts (*e.g., Maadi, Nasr City, Zamalek*) are explicitly flagged as out-of-coverage by the bot rather than guessed.

### Research Questions
- **RQ1 (Valuation Verdict):** Can gradient-boosted quantile regression with hierarchical compound shrinkage on NPV-normalized prices classify listings into *Opportunity / Fair / Overestimated* significantly more accurately than compound-median rules under both 5-Fold and `GroupKFold` validation?
- **RQ2 (Fraud Detection):** How effectively do anomaly detection models (Isolation Forest, Local Outlier Factor, and price-model residuals) identify bait ads on a manually audited ground-truth sample?
- **RQ3 (Visual Finishing):** After filtering out 3D renders and exteriors via zero-shot CLIP, does transfer learning on real indoor photos accurately classify missing finishing tiers and improve valuation accuracy?

---

## 3. Validated Data Foundation, Forensics & Ethics

Our Python collection pipeline strictly separates **raw collection** from **feature engineering** (eliminating pre-split label leakage), enforces zero silent imputation, and quarantines invalid/commercial/stale rows.

### Production Dataset Summary (`listings_clean.csv` — Completed Snapshot #1)
| Portal Source | Market Role & Safeguards | Validated Sale | Validated Rent | Total Clean Rows |
|---|---|---:|---:|---:|
| **Property Finder EG** | Brokerage resales, primary units & **real rental benchmarks**; exact unit GPS pins (`100%`); stale ads (`>120d`) quarantined | 4,000 | 1,062 | **5,062** |
| **Nawy** | Primary developer & resale inventory; structured payment plans & finishing; verified compound GPS (`98.1%`); 3D `/brochure_images/` stripped (`0` remaining) | 3,135 | 0 | **3,135** |
| **Total Production Set** | **9 East/West New Urban Communities · 895 Unique Compounds · 99.3% Verified GPS** | **7,135** | **1,062** | **8,197** |

- **Balanced Coverage & Dense Comparables:** Every community is evenly represented (New Cairo 11.2%, New Capital 11.2%, Mostakbal City 11.0%, Madinaty 10.7%, Sheikh Zayed 10.3%, 6th of October 10.3%, El Shorouk 9.2%, New Heliopolis 8.1%, Al Rehab 7.1%, New Zayed 5.6%, October Gardens 5.2%). **295 compounds have $\ge 5$ sale listings** (164 compounds have $\ge 10$), while **hierarchical empirical-Bayes shrinkage (Compound $\rightarrow$ District $\rightarrow$ City + GPS proximity)** stabilizes smaller compounds.
- **100% Core Completeness & Audit Quarantine:** `price_egp`, `area_sqm`, `bedrooms`, `bathrooms`, `property_type`, `city`, `district`, `seller_type`, and `description` are **100.0% populated** with zero guessed values (`5,163` listings carry verified finishing labels across 4 tiers). `536` commercial, land, or stale (`>120d`) records were automatically isolated in `quarantine.csv`.
- **Forensically Clean CV Image Protocol:** Unbuilt `under_construction` units and synthetic `/brochure_images/` 3D renders are excluded at ingest; downloaded photos pass **64-bit perceptual hash (`dHash`) deduplication**, conflicting-label quarantine, corner watermark cropping, and **CLIP zero-shot indoor-room filtering** so CNNs learn room finishing rather than portal watermarks or exteriors.
- **Ethical Compliance:** Respects `robots.txt` and polite delays ($\ge 5\text{s}$/request), avoids bypassing anti-bot firewalls, strips all personal contact data (names, phones, emails), and restricts use strictly to academic research.

---

## 4. Proposed Methodology, Baselines & Metrics

```mermaid
flowchart LR
    A["Clean Sale + Rent Data<br/>(9 New Urban Communities)"] --> B["Team EDA &<br/>Leakage-Free Split"]
    B --> C["NPV Cash-Equivalent<br/>Normalization"]
    C --> D["Quantile Regression + Shrinkage<br/>Fair Range [P_low, P_high]"]
    D --> E["Core Verdict:<br/>Opportunity / Fair / Overestimated"]
    B --> F["Fraud / Bait Detector<br/>(Isolation Forest + Residuals)"]
    B --> G["Indoor Filter (CLIP) +<br/>3-Class Finishing CNN"]
    B --> H["Area Yield &<br/>Accessibility Clustering"]
    E & F & G & H --> I["Telegram Assistant<br/>(Grounded Tool Calls)"]
```

1. **Team EDA & Leakage-Free Split:** Audit market anomalies, unify compound aliases, group near-duplicates, and split train/test folds (*both stratified random and compound-grouped*) **before** computing any target encodings or benchmarks.
2. **NPV Cash-Equivalent Normalization:** Discount installment schedules to Present Fair-Cash Value (with discount-rate sensitivity checks) so cash resales and multi-year developer plans are compared on one currency basis.
3. **Core Fair-Price Range & Simple Verdict:** Quantile regression (`LightGBM`, `XGBoost`, `Random Forest`) predicts `[P_low, P_high]` per $\text{m}^2$ with **SHAP** explanations:
   - $\text{NPV}_{\text{asking}} < P_{\text{low}} \rightarrow$ **`Opportunity`** *(verified non-bait)*
   - $P_{\text{low}} \le \text{NPV}_{\text{asking}} \le P_{\text{high}} \rightarrow$ **`Fair`**
   - $\text{NPV}_{\text{asking}} > P_{\text{high}} \rightarrow$ **`Overestimated`**

| Component | ML Task | Baseline Model | Candidate Models | Evaluation Metrics |
|---|---|---|---|---|
| **Fair-Price Range** | Quantile Regression | Hierarchical Compound/City Median | Ridge, Random Forest, XGBoost, LightGBM | MAE, MAPE, Interval Coverage, Pinball Loss (5-Fold + `GroupKFold`) |
| **Deal Verdict** | 3-Class Decision | Fixed % Threshold vs. Median | Quantile / Conformal Interval Classifier | Macro-F1, Per-Class Precision & Recall (on hand-labeled set) |
| **Fraud / Bait Ads** | Anomaly Detection | Deterministic Price/DP Rules | Isolation Forest, LOF, Residual Z-Score | PR-AUC, Precision@K, Recall (~400 hand-labeled ads, Cohen's $\kappa$) |
| **Photo Finishing** | 3-Class Image CV | Majority Class / Zero-Shot CLIP | CLIP Linear Probe, Fine-Tuned EfficientNet | Macro-F1, Accuracy, Confusion Matrix (on `dHash`-deduped indoor set) |
| **Area Profiling** | Clustering | City Median Tiers | K-Means, Gaussian Mixture (GMM) | Silhouette Score, Davies–Bouldin Index, Map Interpretability |

---

## 5. Deployment Layer (Telegram Bot) & 5-Month Schedule

Users send a listing link, text, or room photos to a bilingual **Telegram Bot**. An LLM agent invokes deterministic Python tools (`parse_ad`, `check_scope`, `npv_convert`, `predict_verdict_shap`, `fraud_risk`, `classify_indoor_finishing`, `zone_yield_profile`). **Strict guardrail:** every numeric figure comes from the validated ML tools—never generated by the LLM.

| Month | Phase | Concrete Deliverables |
|---|---|---|
| **Dec 2026** | Deep Scrape, EDA & Labeling | ~9,200-row dataset freeze, Team EDA notebook, `dHash`+CLIP indoor image set, ~400 hand-labeled audit rows |
| **Jan 2027** | Core Valuation Verdict | NPV module, quantile models + hierarchical shrinkage, `GroupKFold` validation, SHAP explanations |
| **Feb 2027** | Fraud & Indoor Photo CV | Anomaly-based fraud detector vs. rules + 3-class indoor finishing classifier & ablation test |
| **Mar 2027** | Area Clustering & Telegram Bot | Rental-yield + OSM accessibility clustering, FastAPI model service, tool-grounded Telegram bot |
| **Apr 2027** | Evaluation & Defense Prep | Extraction benchmark, 10–15 person usability study, final graduation thesis & defense slides |
