"""
Build the corrected, publication-grade Word (.docx) document for Prof. Dr. Wael:
`docs/Aqar_Pulse_Graduation_Project_Documentation_Updated.docx`
"""
from __future__ import annotations

from pathlib import Path
import docx
from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

NAVY = RGBColor(0x1E, 0x3A, 0x8A)
SLATE = RGBColor(0x1E, 0x29, 0x3B)
MUTED = RGBColor(0x47, 0x55, 0x69)


def set_cell_bg(cell, hex_color: str) -> None:
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def set_table_borders(table, border_color: str = "CBD5E1") -> None:
    tbl_pr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="6" w:space="0" w:color="{border_color}"/>'
        f'<w:bottom w:val="single" w:sz="8" w:space="0" w:color="1E3A8A"/>'
        f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{border_color}"/>'
        f'<w:insideV w:val="single" w:sz="4" w:space="0" w:color="{border_color}"/>'
        f'<w:left w:val="none"/><w:right w:val="none"/>'
        f"</w:tblBorders>"
    )
    tbl_pr.append(borders)


def add_page_number_footer(section) -> None:
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run_lbl = p.add_run("Aqar-Pulse — Graduation Project Validation & Methodology   |   Page ")
    run_lbl.font.name = "Calibri"
    run_lbl.font.size = Pt(9)
    run_lbl.font.color.rgb = MUTED

    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "PAGE")
    p._p.append(fld)


def style_document(doc: Document) -> None:
    for sec in doc.sections:
        sec.top_margin = Inches(0.9)
        sec.bottom_margin = Inches(0.9)
        sec.left_margin = Inches(1.0)
        sec.right_margin = Inches(1.0)
        add_page_number_footer(sec)

    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)
    normal.font.color.rgb = SLATE
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.22

    for lvl, size, space_before in [(1, 16, 14), (2, 13, 11), (3, 11.5, 8)]:
        st = doc.styles[f"Heading {lvl}"]
        st.font.name = "Calibri"
        st.font.size = Pt(size)
        st.font.bold = True
        st.font.color.rgb = NAVY if lvl <= 2 else SLATE
        st.paragraph_format.space_before = Pt(space_before)
        st.paragraph_format.space_after = Pt(4)


def add_para(doc: Document, text: str, bold_prefix: str = "", justify: bool = True) -> None:
    p = doc.add_paragraph()
    if justify:
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        rb.bold = True
    p.add_run(text)


def add_bullet(doc: Document, bold_prefix: str, text: str) -> None:
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.space_after = Pt(3)
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        rb.bold = True
    p.add_run(text)


def add_styled_table(
    doc: Document,
    caption: str,
    headers: list[str],
    rows: list[list[str]],
    col_widths: list[float] | None = None,
    right_align_cols: set[int] | None = None,
) -> None:
    cap = doc.add_paragraph()
    cap.paragraph_format.space_before = Pt(8)
    cap.paragraph_format.space_after = Pt(3)
    rc = cap.add_run(caption)
    rc.bold = True
    rc.font.size = Pt(10.5)
    rc.font.color.rgb = NAVY

    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(table)

    # Header row
    hdr_cells = table.rows[0].cells
    trPr = table.rows[0]._tr.get_or_add_trPr()
    trPr.append(parse_xml(f'<w:tblHeader {nsdecls("w")}/>'))
    for j, h in enumerate(headers):
        cell = hdr_cells[j]
        set_cell_bg(cell, "1E3A8A")
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(3)
        p.paragraph_format.space_after = Pt(3)
        if right_align_cols and j in right_align_cols:
            p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        r = p.add_run(h)
        r.bold = True
        r.font.size = Pt(9.8)
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    # Body rows
    for i, row_vals in enumerate(rows):
        row_cells = table.rows[i + 1].cells
        bg = "F8FAFC" if i % 2 == 1 else "FFFFFF"
        for j, val in enumerate(row_vals):
            cell = row_cells[j]
            set_cell_bg(cell, bg)
            cell.vertical_alignment = WD_ALIGN_VERTICAL.TOP
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(2.5)
            p.paragraph_format.space_after = Pt(2.5)
            if right_align_cols and j in right_align_cols:
                p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            r = p.add_run(str(val))
            r.font.size = Pt(9.6)
            if i == len(rows) - 1 and str(row_vals[0]).lower().startswith("total"):
                r.bold = True

    if col_widths:
        for row in table.rows:
            for j, w in enumerate(col_widths):
                row.cells[j].width = Inches(w)

    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_after = Pt(2)


def build() -> Path:
    doc = Document()
    style_document(doc)

    # =========================================================================
    # COVER PAGE
    # =========================================================================
    for txt, sz, bold, col, sp_before, sp_after in [
        ("Faculty of Computers and Information\nData Science Department", 13, True, NAVY, 24, 36),
        ("GRADUATION PROJECT PROPOSAL & METHODOLOGY DOCUMENTATION", 11, True, MUTED, 12, 18),
        ("Aqar-Pulse", 26, True, NAVY, 6, 6),
        (
            "Explainable Fair-Price Classification, Fraud Detection & Finishing Assessment\n"
            "for Greater Cairo’s New Urban Communities",
            14.5,
            True,
            SLATE,
            0,
            42,
        ),
        ("Submitted By\n[Insert Team Member Names & IDs]", 12, False, SLATE, 18, 24),
        ("Supervised By\nProf. Dr. Wael", 12.5, True, NAVY, 12, 48),
        ("Academic Year 2026 / 2027", 11.5, True, MUTED, 24, 0),
    ]:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(sp_before)
        p.paragraph_format.space_after = Pt(sp_after)
        r = p.add_run(txt)
        r.bold = bold
        r.font.size = Pt(sz)
        r.font.color.rgb = col

    doc.add_page_break()

    # =========================================================================
    # DECLARATION & ACKNOWLEDGEMENTS
    # =========================================================================
    doc.add_heading("Declaration", level=1)
    add_para(
        doc,
        "We hereby declare that this graduation project proposal and methodology report entitled "
        "“Aqar-Pulse: Explainable Fair-Price Classification, Fraud Detection & Finishing Assessment "
        "for Greater Cairo’s New Urban Communities” is our own original work carried out under the "
        "supervision of Prof. Dr. Wael. We confirm that no part of this work has been submitted for "
        "any other degree or qualification at any university or institution, and that all external "
        "sources, datasets, and scholarly references have been properly acknowledged.",
    )
    add_para(doc, "[Insert Team Member Names & Signatures]", bold_prefix="Submitted By: ", justify=False)
    add_para(doc, "Prof. Dr. Wael", bold_prefix="Academic Supervisor: ", justify=False)
    add_para(doc, "December 2026", bold_prefix="Date: ", justify=False)

    doc.add_heading("Acknowledgements", level=1)
    add_para(
        doc,
        "We express our sincere gratitude to everyone contributing to this graduation project. "
        "First and foremost, we extend our deepest appreciation to our academic supervisor, Prof. Dr. Wael, "
        "whose strategic guidance reframed our project from a conventional raw-price predictor into an "
        "explainable, market-realistic decision-intelligence system tailored to Egyptian real estate distortions.",
    )
    add_para(
        doc,
        "We also thank our teammates for their collaboration across data engineering, tabular machine learning, "
        "computer vision, and geospatial analytics, as well as the faculty members of the Data Science Department "
        "and our families for their continuous encouragement.",
    )

    doc.add_page_break()

    # =========================================================================
    # ABSTRACT
    # =========================================================================
    doc.add_heading("Abstract", level=1)
    add_para(
        doc,
        "Nominal property asking prices on Egyptian real estate portals are heavily distorted by long-term "
        "developer installment markups, deceptive broker “bait ads” (posting the upfront down payment inside "
        "the total-price field), unstated interior finishing liabilities, and stale or duplicate listings. "
        "Consequently, conventional machine learning models that predict a single nominal asking price fail "
        "to give homebuyers and investors reliable guidance.",
    )
    add_para(
        doc,
        "Aqar-Pulse reframes residential valuation from raw price regression into an explainable "
        "Decision-Intelligence System. Its primary output classifies any listing across Greater Cairo’s "
        "nine New Urban Communities into one of three actionable verdicts: Opportunity, Fair, or Overestimated. "
        "Around this core verdict, Aqar-Pulse integrates three supporting modules: (1) Anomaly-Based Fraud and "
        "Bait-Ad Detection, (2) Computer Vision Interior Finishing Classification on CLIP-verified indoor room "
        "photographs, and (3) Location and Rental-Yield Zone Profiling to highlight promising investment areas.",
    )
    add_para(
        doc,
        "To validate project feasibility prior to model training, we engineered a compliant, schema-validated "
        "data collection pipeline that strictly separates raw data acquisition from post-split feature engineering. "
        "The completed Snapshot #1 dataset comprises 8,197 validated residential listings (7,135 for sale and "
        "1,062 rental benchmarks across 895 compounds, achieving 99.3% verified GPS coverage), paired with "
        "2,220 perceptual-hash-deduplicated, CLIP-verified indoor room photographs. Installment schedules will be "
        "standardized onto a Present Fair-Cash Value (NPV) basis, fair-price intervals will be modeled via "
        "gradient-boosted quantile regression with hierarchical empirical-Bayes shrinkage and SHAP explainability, "
        "and the validated tools will be served through a bilingual (Arabic/English) Telegram assistant that "
        "never hallucinates numeric figures.",
    )

    doc.add_page_break()

    # =========================================================================
    # OVERVIEW OF CONTENTS & LIST OF TABLES / FIGURES
    # =========================================================================
    doc.add_heading("Document Outline", level=1)
    for item in [
        "Declaration & Acknowledgements",
        "Abstract",
        "List of Tables & Planned Figures",
        "Chapter 1 — Introduction (Problem Statement, Objectives, Scope, Research Questions, Significance)",
        "Chapter 2 — Literature Review (Background, Existing Approaches, Identified Gaps, Theoretical Framework)",
        "Chapter 3 — Methodology (Portal Audit & Data Collection, Validated Schema, Preprocessing, Core ML Methods, Evaluation Metrics, Ethics, Schedule)",
        "Chapters 4–7 — Planned Thesis Roadmap (Implementation, Experiments, Discussion, Conclusion)",
        "References",
    ]:
        add_bullet(doc, "", item)

    doc.add_heading("List of Tables", level=2)
    for t in [
        "Table 1 — Portal Ecosystem Audit and Source Selection Rationale",
        "Table 2 — Identified Gaps in Existing Valuation Solutions",
        "Table 3 — Completed Production Dataset (Snapshot #1) by Source",
        "Table 4 — Data Quality, Completeness, Quarantine, and CV Image Summary",
        "Table 5 — Validated Raw Data Contract (listings_clean.csv) vs. Post-Split Derived Features",
        "Table 6 — Deterministic Rule-Based Fraud Baseline (Evaluated Against Anomaly Models)",
        "Table 7 — Structured Finishing Taxonomy and Renovation Cost Allowance Ranges",
        "Table 8 — Model Selection, Baselines, and Evaluation Metrics",
        "Table 9 — Five-Month Execution Schedule (December 2026 – April 2027)",
    ]:
        add_bullet(doc, "", t)

    doc.add_heading("Planned Figures (To Be Inserted Following Team EDA)", level=2)
    add_para(
        doc,
        "System architecture flowchart, stratified geographic distribution across the nine New Urban Communities, "
        "empirical cash-versus-installment price distributions, and sample CLIP-filtered indoor room classes "
        "will be inserted upon completion of Phase 1 Exploratory Data Analysis (EDA).",
    )

    doc.add_page_break()

    # =========================================================================
    # CHAPTER 1 — INTRODUCTION
    # =========================================================================
    doc.add_heading("Chapter 1 — Introduction", level=1)

    doc.add_heading("1.1 Problem Statement", level=2)
    add_para(
        doc,
        "Online property listings in Egypt suffer from structural financial and informational distortions that "
        "invalidate naive price-prediction models and mislead buyers:",
    )
    add_bullet(
        doc,
        "Installment vs. cash distortion: ",
        "Under elevated inflation and interest rates, developer 7–10 year payment plans carry 40%–100%+ nominal "
        "markups over equivalent cash resales. Training a regressor on raw nominal prices mixes incompatible monetary scales.",
    )
    add_bullet(
        doc,
        "Deceptive broker bait ads and stale listings: ",
        "Unverified ads frequently place the upfront down payment inside the total-price field to rank first in "
        "low-price searches, mislabel installment ads as cash, or remain online for over four months despite rapid price inflation.",
    )
    add_bullet(
        doc,
        "Cross-portal and multi-broker duplication: ",
        "Identical units are frequently reposted by multiple brokers with 1%–4% commission spreads, creating "
        "train-test leakage if duplicate groups are split across folds.",
    )
    add_bullet(
        doc,
        "Hidden finishing liabilities: ",
        "Two apartments of identical floor area in the same compound differ substantially in true acquisition cost "
        "across Unfinished (Core & Shell), Semi-Finished, Finished, and Furnished states—yet roughly 37% of online "
        "listings omit structured finishing metadata.",
    )
    add_bullet(
        doc,
        "Portal sampling bias and lack of explainability: ",
        "Developer portals concentrate on off-plan primary launches while classified portals concentrate on resales, "
        "and existing portal tools output opaque point estimates without explaining why a listing is fair or overpriced.",
    )

    doc.add_heading("1.2 Project Objectives", level=2)
    add_bullet(doc, "1. ", "Standardize cash and installment listings onto a Net Present Value (NPV) cash-equivalent basis and classify every unit as Opportunity, Fair, or Overestimated.")
    add_bullet(doc, "2. ", "Detect deceptive bait ads, anomalous markups, and inconsistent payment tags using unsupervised/semi-supervised anomaly models benchmarked against transparent rules.")
    add_bullet(doc, "3. ", "Classify interior finishing status (Unfinished/Semi-Finished, Finished, Furnished) from CLIP-verified indoor room photos when text metadata is missing.")
    add_bullet(doc, "4. ", "Profile promising investment zones by combining real compound/city rental yields, OpenStreetMap service accessibility, and NPV price levels.")
    add_bullet(doc, "5. ", "Serve all analytical modules through a bilingual (Arabic/English) Telegram chatbot agent grounded strictly in deterministic Python tools.")

    doc.add_heading("1.3 Scope and Geographic Coverage", level=2)
    add_para(
        doc,
        "To prevent uncalibrated extrapolation onto historic inner-city street apartments (which follow non-compound "
        "ownership and land-share dynamics), Aqar-Pulse is explicitly scoped to Greater Cairo’s nine New Urban Communities: "
        "New Cairo, Al Rehab, Madinaty, Mostakbal City, El Shorouk, New Heliopolis, New Administrative Capital, "
        "Sheikh Zayed (including New Zayed), and 6th of October (including October Gardens). Out-of-scope central "
        "districts (e.g., Maadi, Nasr City, Zamalek, Dokki) are explicitly flagged as out-of-coverage by the bot.",
    )

    doc.add_heading("1.4 Research Questions", level=2)
    add_bullet(
        doc,
        "RQ1 (Deal Verdict): ",
        "Can gradient-boosted quantile regression with hierarchical empirical-Bayes compound shrinkage on NPV-normalized "
        "prices classify listings into Opportunity / Fair / Overestimated more accurately than compound-median rules "
        "under both stratified 5-Fold and compound-grouped (GroupKFold) validation?",
    )
    add_bullet(
        doc,
        "RQ2 (Fraud Detection): ",
        "How effectively do anomaly detection models (Isolation Forest, Local Outlier Factor, and standardized "
        "price-model residuals) identify bait ads on a doubly annotated ground-truth audit sample?",
    )
    add_bullet(
        doc,
        "RQ3 (Visual Finishing): ",
        "After filtering out 3D architectural renders and building exteriors via zero-shot CLIP, does transfer learning "
        "on real indoor room photos accurately recover missing finishing tiers and reduce downstream valuation error?",
    )

    doc.add_heading("1.5 Significance", level=2)
    add_para(
        doc,
        "Aqar-Pulse advances Egyptian proptech research beyond black-box nominal regression by releasing a clean, "
        "leakage-free, multi-portal benchmark schema and uniting financial discounting, anomaly detection, indoor "
        "computer vision, and tool-grounded conversational AI into one practical consumer-protection workflow.",
    )

    # =========================================================================
    # CHAPTER 2 — LITERATURE REVIEW
    # =========================================================================
    doc.add_heading("Chapter 2 — Literature Review", level=1)

    doc.add_heading("2.1 Background", level=2)
    add_para(
        doc,
        "Automated Valuation Models (AVMs) build on Rosen’s hedonic pricing theory [1], decomposing property value "
        "into structural, locational, and neighborhood characteristics. Standard hedonic studies assume transaction "
        "or asking prices represent immediate cash equivalents—an assumption violated in high-inflation emerging "
        "markets where developer financing embeds multi-year credit subsidies into the headline price.",
    )

    doc.add_heading("2.2 Review of Related Approaches", level=2)
    add_bullet(
        doc,
        "Quantile & Interval Valuation: ",
        "Gradient-boosted decision trees such as LightGBM [4] excel on tabular real estate data, while quantile "
        "regression [2] and Conformalized Quantile Regression (CQR) [3] replace brittle point predictions with "
        "calibrated prediction intervals. TreeSHAP [5] provides exact, additive feature attributions for each prediction.",
    )
    add_bullet(
        doc,
        "Listing Fraud & Anomaly Detection: ",
        "Because confirmed fraud labels are scarce on classified portals, unsupervised detectors—most notably "
        "Isolation Forest [6] and Local Outlier Factor (LOF) [7]—combined with hedonic regression residuals offer "
        "principled alternatives to rigid heuristic filters.",
    )
    add_bullet(
        doc,
        "Computer Vision for Property Condition: ",
        "Vision-language models such as CLIP [8] enable zero-shot filtering of non-interior photographs and synthetic "
        "renders, while lightweight convolutional backbones such as EfficientNet [9] support data-efficient transfer "
        "learning for interior quality and finishing classification.",
    )
    add_bullet(
        doc,
        "Tool-Grounded Conversational Agents: ",
        "Standalone Large Language Models (LLMs) frequently hallucinate arithmetic and local market figures. "
        "Tool-augmented agent architectures such as ReAct [10] decouple natural-language reasoning from deterministic "
        "tool execution, ensuring every numerical output is computed by verified models.",
    )

    doc.add_heading("2.3 Identified Gaps", level=2)
    add_styled_table(
        doc,
        "Table 1 — Identified Gaps in Existing Real Estate Valuation Approaches",
        ["Dimension", "Conventional Approaches", "Aqar-Pulse Contribution"],
        [
            ["Cash vs. Installments", "Train directly on raw nominal asking prices", "NPV cash-equivalent normalization (22% base rate + 18%–27% sensitivity)"],
            ["Primary Valuation Output", "Single uncalibrated point estimate", "Calibrated quantile range [P_low, P_high] -> Opportunity / Fair / Overestimated"],
            ["Bait Ads & Stale Noise", "Absorbed as training noise or fixed thresholds", "120-day stale quarantine + Isolation Forest / LOF / residual anomaly scoring"],
            ["Missing Finishing (~37%)", "Ignored or filled with constant averages", "Zero-shot CLIP indoor room filter + dHash dedup + 3-class finishing CNN"],
            ["Sparse Compounds", "Overfit one-hot encodings or city-wide means", "Hierarchical empirical-Bayes shrinkage (Compound -> District -> City + GPS)"],
            ["User Delivery", "Static portal tables or hallucination-prone LLMs", "Bilingual Telegram agent grounded strictly in deterministic Python tools"],
        ],
        col_widths=[1.4, 2.2, 2.9],
    )

    doc.add_heading("2.4 Theoretical Framework", level=2)
    add_para(
        doc,
        "Aqar-Pulse rests on five pillars: (1) discounted cash-flow (NPV) equivalence, (2) hedonic quantile regression "
        "with conformal calibration, (3) empirical-Bayes hierarchical shrinkage across spatial levels, (4) multimodal "
        "weakly supervised transfer learning on indoor imagery, and (5) deterministic tool-grounded LLM interaction.",
    )

    # =========================================================================
    # CHAPTER 3 — METHODOLOGY
    # =========================================================================
    doc.add_heading("Chapter 3 — Methodology", level=1)

    doc.add_heading("3.1 Portal Ecosystem Audit and Data Collection", level=2)
    add_para(
        doc,
        "Rather than relying blindly on a single website, we first audited six major Egyptian real estate platforms "
        "against four criteria: market segment coverage, structured metadata richness, GPS coordinate availability, "
        "and compliance with robots.txt and non-bypass ethical rules (Table 2).",
    )
    add_styled_table(
        doc,
        "Table 2 — Egyptian Real Estate Portal Ecosystem Audit and Selection Decision",
        ["Portal", "Target Segment", "Technical & Quality Audit Findings", "Decision"],
        [
            ["Property Finder EG", "Verified resales, primary units & rentals", "Rich __NEXT_DATA__ JSON, exact unit GPS pins (100%), full descriptions, listed dates; ?page=N allowed in robots.txt", "Included (Primary)"],
            ["Nawy", "Primary developer inventory & resales", "Structured payment schedules, finishing tags & handover dates; verified compound GPS pins; Allow: / in robots.txt", "Included (Primary)"],
            ["Coldwell Banker EG", "Brokerage resales & project catalogs", "81-unit pilot revealed 0% GPS, 0% delivery status, 57% missing descriptions, and 264 project-range catalog cards", "Excluded after pilot"],
            ["Aqarmap Egypt", "Classifieds & street neighborhoods", "Amazon CloudFront bot filter returns HTTP 403 to polite non-browser academic HTTP clients", "Excluded (WAF 403)"],
            ["Bayut & Dubizzle EG", "Classifieds & owner resales", "Active enterprise anti-bot challenges; excluded under strict policy against WAF/CAPTCHA circumvention", "Excluded (WAF)"],
            ["Sakneen", "Compound inventory", "Pivoted from public consumer portal to paywalled B2B developer SaaS", "Excluded (B2B)"],
        ],
        col_widths=[1.35, 1.45, 2.55, 1.15],
    )

    add_para(
        doc,
        "Concentrating automated collection on Property Finder EG and Nawy covers both sides of the market—developer "
        "primary launches, brokerage resales, and real residential rental benchmarks—using clean server-rendered JSON "
        "with zero WAF circumvention. Every HTTP request enforces a minimum 5-second per-host delay, logs its status "
        "to SQLite (fetch_log), and archives raw gzipped HTML (raw_pages/) so parsing logic remains 100% reproducible.",
    )

    add_styled_table(
        doc,
        "Table 3 — Completed Production Dataset (Snapshot #1: listings_clean.csv)",
        ["Portal Source", "Market Role & Safeguards", "Sale Rows", "Rent Rows", "Total Validated"],
        [
            ["Property Finder EG", "Resales, primary units & rental benchmarks; exact unit GPS (100%); stale ads (>120d) quarantined", "4,000", "1,062", "5,062"],
            ["Nawy", "Primary & resale units; structured payment plans & finishing; compound GPS (98.1%); 3D brochure renders stripped", "3,135", "0", "3,135"],
            ["Total Snapshot #1", "9 New Urban Communities · 895 Unique Compounds · 99.3% Verified GPS", "7,135", "1,062", "8,197"],
        ],
        col_widths=[1.4, 2.7, 0.75, 0.75, 0.9],
        right_align_cols={2, 3, 4},
    )

    doc.add_heading("3.2 Database Architecture, Quality Gates, and Data Contract", level=2)
    add_para(
        doc,
        "A foundational design principle of Aqar-Pulse is that data collection is strictly separated from feature "
        "engineering (Collect != Compute). The scraper never imputes missing values, never invents city-center GPS "
        "coordinates, and never computes dataset-wide benchmarks or fraud labels prior to train/test splitting.",
    )
    add_styled_table(
        doc,
        "Table 4 — Snapshot #1 Data Quality, Quarantine, and Indoor CV Image Summary",
        ["Quality Dimension", "Verified Production Metric"],
        [
            ["Geographic Balance", "Evenly stratified across all 9 New Urban Communities: New Cairo (11.2%), New Capital (11.2%), Mostakbal City (11.0%), Madinaty (10.7%), Sheikh Zayed (10.3%), 6th of October (10.3%), El Shorouk (9.2%), New Heliopolis (8.1%), Al Rehab (7.1%), New Zayed (5.6%), October Gardens (5.2%)"],
            ["Core Field Completeness", "100.0% non-null across price_egp, area_sqm, bedrooms, bathrooms, property_type, city, district, seller_type, and description (0% silent imputation)"],
            ["Compound Density", "895 unique compounds; 295 compounds have >= 5 sale listings and 164 compounds have >= 10 sale listings"],
            ["Verified Spatial Coverage", "99.3% verified coordinates (5,062 unit pins on Property Finder + 3,075 compound pins on Nawy; only 60 rows remain NULL)"],
            ["Automated Quarantine", "536 out-of-scope records isolated in quarantine.csv with logged reasons (415 commercial/retail/office/medical/land units + stale listings > 120 days old)"],
            ["Finishing Labels & Indoor CV Set", "5,163 tabular rows carry verified finishing labels (finished: 2,957; semi_finished: 1,011; furnished: 863; core_shell: 332). 0 synthetic /brochure_images/ remain; 2,220 unique indoor room photos verified via CLIP + 64-bit dHash in cv_manifest.csv"],
        ],
        col_widths=[1.8, 4.7],
    )

    add_styled_table(
        doc,
        "Table 5 — Validated Raw Data Contract vs. Post-Split Feature Engineering Pipeline",
        ["Stage & Group", "Fields / Engineered Features", "Role & Leakage Safeguard"],
        [
            ["Raw A: Identity & Time", "listing_key, portal, portal_listing_id, url, scraped_at, listed_at, snapshot_date, purpose", "Composite key (listing_key, snapshot_date) supports monthly longitudinal snapshots"],
            ["Raw B: Physical Unit", "property_type, sale_type, area_sqm, land_area_sqm, bedrooms, bathrooms, floor, finishing, furnished, delivery_status, delivery_date, developer", "Validated via Pydantic bounds; missing fields stay NULL rather than guessed"],
            ["Raw C: Location & GPS", "city, district, compound, location_path, latitude, longitude, geo_source", "Distinguishes portal_pin vs. portal_compound_pin vs. none"],
            ["Raw D: Price & Payment", "price_egp, price_kind, down_payment_pct, down_payment_egp, installment_years, payment_frequency, is_cash_only", "Structured JSON prioritized; conservative regex tagged in field_sources"],
            ["Raw E: Content & Audit", "seller_type, broker_id, title, description, amenities, image_urls, field_sources, parse_warnings, raw_page_path", "Strips personal data; links every row to its gzipped raw HTML archive"],
            ["Post-Split Derived Features", "npv_cash_price_egp, npv_ppsqm, hierarchical compound/city target encodings, OSM 8-category distances & accessibility, compound rental yield, duplicate_group_id, CV finishing class", "Computed strictly inside training folds after train/test splitting to guarantee zero target leakage"],
        ],
        col_widths=[1.5, 2.75, 2.25],
    )

    doc.add_heading("3.3 Preprocessing and Non-Destructive Duplicate Grouping", level=2)
    add_bullet(doc, "Sale vs. Rent Separation: ", "Sale listings (n = 7,135) form the valuation and fraud corpus, while rental listings (n = 1,062) provide empirical monthly rent per m² benchmarks across communities and compounds.")
    add_bullet(doc, "Bilingual Normalization: ", "Compound aliases, Eastern Arabic numerals, and payment terms are standardized while recording provenance in field_sources.")
    add_bullet(doc, "Non-Destructive Duplicate Grouping: ", "Rather than destructively deleting rows or overwriting asking prices with minimum values (which biases prices downward), near-duplicate listings across or within portals—matched via canonical compound, unit type, bedrooms, area tolerance, and shared 64-bit image dHash—receive a shared duplicate_group_id. All observations are preserved for broker-spread auditing, and GroupKFold keeps entire duplicate groups within the same fold.")

    doc.add_heading("3.4 Analytical and Machine Learning Methods", level=2)

    doc.add_heading("3.4.1 NPV Cash-Equivalent Standardization", level=3)
    add_para(
        doc,
        "To compare cash resales and multi-year installment contracts on a single inflation-adjusted currency basis, "
        "every specified installment schedule with upfront down payment DP, nominal total price P_nom, and duration Y "
        "years (N_q = max(1, round(4Y)) quarterly periods) is discounted to Present Fair-Cash Value:",
    )
    p_eq = doc.add_paragraph()
    p_eq.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_eq = p_eq.add_run("P_NPV = DP + [(P_nom − DP) / N_q] × [(1 − (1 + r_q)^(−N_q)) / r_q],    where r_q = r_annual / 4")
    r_eq.bold = True
    add_para(
        doc,
        "We adopt r_annual = 22% (r_q = 0.055) as the base Egyptian opportunity-cost discount rate and run formal "
        "sensitivity analyses at 18% and 27% to verify verdict stability across interest-rate regimes.",
    )

    doc.add_heading("3.4.2 Fair-Price Interval Estimation and Deal Verdict (Core Output)", level=3)
    add_para(
        doc,
        "Gradient-boosted quantile regressors (LightGBM, XGBoost) and Random Forests—paired with empirical-Bayes "
        "hierarchical shrinkage (Compound -> District -> City) and Conformalized Quantile Regression—estimate a "
        "calibrated fair-price interval [P_low, P_high] per m² on NPV prices:",
    )
    add_bullet(doc, "Opportunity: ", "Asking NPV per m² < P_low (undervalued relative to comparable units, provided the listing passes the bait-ad fraud check).")
    add_bullet(doc, "Fair: ", "Asking NPV per m² within [P_low, P_high] (aligned with local compound and structural fundamentals).")
    add_bullet(doc, "Overestimated: ", "Asking NPV per m² > P_high (priced significantly above comparable units).")
    add_para(doc, "TreeSHAP computes per-feature contributions so users see why a listing received its verdict.")

    doc.add_heading("3.4.3 Fraud and Bait-Ad Anomaly Detection", level=3)
    add_para(
        doc,
        "Unsupervised and residual-based anomaly detectors—Isolation Forest, Local Outlier Factor (LOF), and "
        "standardized quantile-regression residuals—score every listing using price-to-benchmark ratios, down-payment "
        "consistency, portal cash-tag mismatches (parse_warnings), and cross-listing price spreads. To avoid circular "
        "target leakage, deterministic rules (Table 6, computed strictly from training-fold medians) serve ONLY as "
        "the interpretable baseline model, whereas evaluation is conducted on a ~400-listing human-annotated audit "
        "sample independently labelled by two team members (reporting Cohen’s kappa agreement).",
    )
    add_styled_table(
        doc,
        "Table 6 — Deterministic Rule-Based Fraud Baseline (Benchmarked Against Anomaly Models)",
        ["Baseline Rule Category", "Deterministic Trigger (Using Training-Fold Compound/City Medians)"],
        [
            ["Down-Payment Bait Ad", "Nominal or NPV price/m² <= −45% below training-fold compound median, or title/text states down payment equal to posted total price"],
            ["Misleading Cash Tag", "Portal payment tag marked cash-only while ad text specifies multi-year installments (portal_tag_cash_but_text_has_installments)"],
            ["Duplicate Markup Spread", "Identical physical unit (shared duplicate_group_id / dHash) listed across brokers with asking price spread >= 3.5%"],
            ["Extreme Overpriced Outlier", "NPV price/m² >= +85% above training-fold compound median (excluding verified branded hotel residences)"],
        ],
        col_widths=[2.1, 4.4],
    )

    doc.add_heading("3.4.4 Computer Vision Interior Finishing Classification", level=3)
    add_para(
        doc,
        "Unbuilt under-construction units and synthetic /brochure_images/ renders are excluded prior to vision "
        "modeling. Downloaded photos pass 64-bit perceptual dHash deduplication, conflicting-label quarantine, "
        "outer-border watermark cropping, and zero-shot CLIP indoor-room verification (producing 2,220 verified "
        "indoor room photos in Snapshot #1). We compare zero-shot CLIP, a linear probe on frozen CLIP embeddings, "
        "and fine-tuned EfficientNet-B0 to predict missing finishing tiers and map them to indicative renovation "
        "cost ranges (Table 7) for True All-In Acquisition Cost estimation.",
    )
    add_styled_table(
        doc,
        "Table 7 — Structured Finishing Taxonomy, CV Operational Classes, and Indicative Cost Ranges",
        ["Raw Portal Tier (listings_clean.csv)", "Snapshot #1 Count", "Operational 3-Class CV Target", "Indicative Finishing / Touch-Up Range (EGP/m²)"],
        [
            ["core_shell (Red Brick / Unfinished)", "332", "Class 0: Unfinished / Semi-Finished", "7,000 – 10,000"],
            ["semi_finished (Plaster & Conduits)", "1,011", "Class 0: Unfinished / Semi-Finished", "4,500 – 6,500"],
            ["finished (Super Lux / Complete)", "2,957", "Class 1: Finished (Ready)", "400 – 900"],
            ["furnished (Turnkey with Furniture)", "863", "Class 2: Furnished", "0 – 400"],
            ["NULL (Omitted in Ad Text — CV Target)", "3,034", "Predicted by Indoor CV (if ready/resale)", "Mapped from predicted CV class"],
        ],
        col_widths=[1.85, 1.0, 1.85, 1.8],
        right_align_cols={1},
    )

    doc.add_heading("3.4.5 Location Intelligence and Rental-Yield Zone Profiling", level=3)
    add_para(
        doc,
        "Using the 99.3% verified GPS coordinates, Haversine distances are computed to verified OpenStreetMap (OSM) "
        "and Greater Cairo facilities across eight categories (universities/schools, hospitals, clinics, sporting clubs, "
        "supermarkets, shopping malls, public transit/monorail/LRT stations, and business hubs), aggregated into a "
        "0–100 local service accessibility score. Combining NPV price/m², empirical gross rental yield (from the "
        "1,062 rental listings), and accessibility, K-Means and Gaussian Mixture Models (GMM) segment communities "
        "into interpretable buyer/investor profiles (High-Yield Zones, Promising Emerging Growth Zones, Balanced "
        "Family Residential Zones, and Established Prime Luxury Zones).",
    )

    doc.add_heading("3.4.6 Deployment Layer: Tool-Grounded Telegram Assistant", level=3)
    add_para(
        doc,
        "Users interact in Arabic or English via a Telegram Bot by sending a property link, ad text, or room photos. "
        "An LLM agent orchestrates deterministic Python tools: parse_ad, check_scope, npv_calculator, "
        "fair_verdict_shap, fraud_check, indoor_finishing_cv, and area_yield_profile. Strict guardrail: the LLM "
        "never estimates prices or yields itself—it only summarizes the structured JSON returned by these tools.",
    )

    doc.add_heading("3.5 Evaluation Strategy and Metrics", level=2)
    add_styled_table(
        doc,
        "Table 8 — Model Selection, Baselines, and Evaluation Metrics Across Modules",
        ["Module", "Baseline Model", "Candidate ML Models", "Evaluation Metrics & Split Strategy"],
        [
            ["Fair-Price Range", "Hierarchical compound / city median", "Ridge, Random Forest, XGBoost, LightGBM (Quantile + CQR)", "MAE, MAPE, Interval Coverage, Pinball Loss (Stratified 5-Fold + Compound GroupKFold)"],
            ["3-Class Deal Verdict", "Fixed % deviation from compound median", "Calibrated Quantile / Conformal Interval Classifier", "Macro-F1, Per-Class Precision & Recall (on ~400-row human-audited set)"],
            ["Fraud / Bait Detection", "Deterministic Rule Filter (Table 6)", "Isolation Forest, Local Outlier Factor, Residual Z-Score", "PR-AUC, Precision@K, Recall (~400 doubly annotated ads + Cohen’s kappa)"],
            ["Indoor Finishing CV", "Majority Class & Zero-Shot CLIP", "CLIP Linear Probe, Fine-Tuned EfficientNet-B0", "Macro-F1, Accuracy, Confusion Matrix (dHash-grouped split) + Valuation MAE Ablation"],
            ["Zone Profiling", "City-level median summary", "K-Means, Gaussian Mixture Models (GMM)", "Silhouette Score, Davies–Bouldin Index, Domain & Map Interpretability"],
        ],
        col_widths=[1.25, 1.45, 1.8, 2.0],
    )

    doc.add_heading("3.6 Ethical Considerations", level=2)
    add_para(
        doc,
        "All data collection strictly obeys robots.txt permissions and polite rate limiting (>= 5 seconds between "
        "requests per domain), refrains from bypassing anti-bot firewalls or login walls, strips all personally "
        "identifiable broker and owner data (names, phone numbers, email addresses), and restricts the resulting "
        "dataset exclusively to non-commercial academic study.",
    )

    doc.add_heading("3.7 Five-Month Project Schedule", level=2)
    add_styled_table(
        doc,
        "Table 9 — Execution Timeline and Concrete Deliverables (December 2026 – April 2027)",
        ["Month & Phase", "Concrete Milestones & Deliverables"],
        [
            ["Dec 2026 — Data Freeze, Team EDA & Ground Truth", "Snapshot #1 completed (8,197 listings + 2,220 CLIP indoor photos); team EDA & cleaning notebook; leakage-free splits; ~400 doubly annotated fraud/verdict audit rows"],
            ["Jan 2027 — Core NPV & Fair-Price Verdict", "NPV normalization & discount-rate sensitivity; quantile regression + hierarchical shrinkage + conformal calibration; GroupKFold evaluation & SHAP"],
            ["Feb 2027 — Fraud Anomaly & Indoor CV", "Isolation Forest / LOF / residual fraud detector benchmarked against Table 6 rules; 3-class indoor finishing classifier & valuation ablation"],
            ["Mar 2027 — Zone Clustering & Telegram Bot", "Empirical rental-yield + OSM accessibility clustering (K-Means/GMM); FastAPI model service; bilingual tool-grounded Telegram assistant"],
            ["Apr 2027 — System Testing, Thesis & Defense", "End-to-end agent extraction test; 10–15 participant usability evaluation; final thesis chapters (Chapters 4–7) & defense presentation"],
        ],
        col_widths=[2.1, 4.4],
    )

    # =========================================================================
    # CHAPTERS 4–7 ROADMAP & REFERENCES
    # =========================================================================
    doc.add_heading("Chapters 4–7 — Planned Thesis Completion Roadmap", level=1)
    add_para(
        doc,
        "Following supervisor validation of Chapters 1–3 and completion of team Exploratory Data Analysis, "
        "the remaining thesis chapters will be populated systematically:",
    )
    add_bullet(doc, "Chapter 4 — System Implementation: ", "Modular software architecture, feature-store pipeline, FastAPI inference endpoints, and Telegram tool-calling workflows.")
    add_bullet(doc, "Chapter 5 — Experimental Results & Ablation Studies: ", "Quantitative comparison across 5-Fold and GroupKFold splits, discount-rate sensitivity, fraud PR-AUC curves, CV confusion matrices, and multimodal ablation results.")
    add_bullet(doc, "Chapter 6 — Discussion & Limitations: ", "Error analysis on luxury/penthouse outliers, portal coverage boundaries, and user-study feedback.")
    add_bullet(doc, "Chapter 7 — Conclusion & Future Work: ", "Summary of contributions, longitudinal multi-month price-momentum tracking, and expansion to additional Egyptian cities.")

    doc.add_heading("References", level=1)
    refs = [
        "[1] S. Rosen, “Hedonic prices and implicit markets: Product differentiation in pure competition,” Journal of Political Economy, vol. 82, no. 1, pp. 34–55, 1974.",
        "[2] R. Koenker and G. Bassett, “Regression quantiles,” Econometrica, vol. 46, no. 1, pp. 33–50, 1978.",
        "[3] Y. Romano, E. Patterson, and E. Candès, “Conformalized quantile regression,” in Advances in Neural Information Processing Systems (NeurIPS), vol. 32, 2019.",
        "[4] G. Ke et al., “LightGBM: A highly efficient gradient boosting decision tree,” in Advances in Neural Information Processing Systems (NeurIPS), vol. 30, 2017.",
        "[5] S. M. Lundberg and S.-I. Lee, “A unified approach to interpreting model predictions,” in Advances in Neural Information Processing Systems (NeurIPS), vol. 30, 2017.",
        "[6] F. T. Liu, K. M. Ting, and Z.-H. Zhou, “Isolation forest,” in Proc. IEEE Int. Conf. Data Mining (ICDM), 2008, pp. 413–422.",
        "[7] M. M. Breunig, H.-P. Kriegel, R. T. Ng, and J. Sander, “LOF: Identifying density-based local outliers,” in Proc. ACM SIGMOD, 2000, pp. 93–104.",
        "[8] A. Radford et al., “Learning transferable visual models from natural language supervision,” in Proc. Int. Conf. Machine Learning (ICML), 2021, pp. 8748–8763.",
        "[9] M. Tan and Q. V. Le, “EfficientNet: Rethinking model scaling for convolutional neural networks,” in Proc. Int. Conf. Machine Learning (ICML), 2019, pp. 6105–6114.",
        "[10] S. Yao et al., “ReAct: Synergizing reasoning and acting in language models,” in Proc. Int. Conf. Learning Representations (ICLR), 2023.",
    ]
    for ref in refs:
        p = doc.add_paragraph(ref)
        p.paragraph_format.left_indent = Inches(0.3)
        p.paragraph_format.first_line_indent = Inches(-0.3)
        p.paragraph_format.space_after = Pt(4)
        for r in p.runs:
            r.font.size = Pt(10)

    out_path = Path(__file__).resolve().parent / "Aqar_Pulse_Graduation_Project_Documentation_Updated.docx"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out_path)
    print("Saved DOCX:", out_path, out_path.stat().st_size)
    return out_path


if __name__ == "__main__":
    build()
