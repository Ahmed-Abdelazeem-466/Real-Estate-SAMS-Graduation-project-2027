"""
text_extract.py - SAFE, CONSERVATIVE TEXT HELPERS
=================================================
Principle P3 from our plan:
  "Structured JSON first, regex last - and always record when regex was used."

These helpers ONLY run when a field is missing from the portal's structured JSON,
and every extracted field is tagged as `"text_regex"` in `field_sources`.

Fixes all v1 regex bugs:
  - "unfurnished" / "not furnished" / "غير مفروش" NEVER match "furnished"
  - Word boundaries prevent partial-word collisions
  - No "< 50 means millions" silent multiplier unless explicit unit (M / million / مليون) is written
  - Never invents default values (returns None when unsure)
"""
from __future__ import annotations

import html as html_lib
import re
from typing import Dict, Optional, Tuple

from .schema import PropertyType

_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


_CITY_ALIASES = {
    "new cairo city": "New Cairo",
    "new cairo": "New Cairo",
    "6th settlement": "New Cairo",
    "south new cairo": "New Cairo",
    "golden square": "New Cairo",
    "el lotus": "New Cairo",
    "el choueifat": "New Cairo",
    "north investors": "New Cairo",
    "south investors": "New Cairo",
    "sheikh zayed city": "Sheikh Zayed",
    "el sheikh zayed": "Sheikh Zayed",
    "sheikh zayed": "Sheikh Zayed",
    "new zayed": "New Zayed",
    "6 october city": "6th of October",
    "6th of october city": "6th of October",
    "6th of october": "6th of October",
    "6 october": "6th of October",
    "october gardens": "October Gardens",
    "hadayek october": "October Gardens",
    "northern expansion": "6th of October",
    "new capital city": "New Capital",
    "new administrative capital": "New Capital",
    "new capital": "New Capital",
    "mostakbal city - future city": "Mostakbal City",
    "mostakbal city": "Mostakbal City",
    "madinaty": "Madinaty",
    "al rehab": "Al Rehab",
    "el rehab": "Al Rehab",
    "rehab city": "Al Rehab",
    "shorouk city": "El Shorouk",
    "el shorouk city": "El Shorouk",
    "el shorouk": "El Shorouk",
    "shorouk": "El Shorouk",
    "new heliopolis city": "New Heliopolis",
    "new heliopolis": "New Heliopolis",
}


def normalize_city(raw_city: Optional[str]) -> Optional[str]:
    """Unify Greater Cairo city spellings across portals (e.g. '6 October' -> '6th of October')."""
    if not raw_city:
        return None
    cleaned = raw_city.strip()
    return _CITY_ALIASES.get(cleaned.lower(), cleaned)


def clean_html_text(raw: Optional[str]) -> Optional[str]:
    """Strip HTML tags and normalize whitespace while keeping full text."""
    if not raw:
        return None
    txt = html_lib.unescape(str(raw))
    txt = re.sub(r"<br\s*/?>|</p>|</li>", "\n", txt, flags=re.I)
    txt = re.sub(r"<[^>]+>", " ", txt)
    txt = re.sub(r"[ \t]+", " ", txt)
    txt = re.sub(r"\n{3,}", "\n\n", txt).strip()
    return txt or None


def map_property_type(raw_type: Optional[str]) -> Optional[PropertyType]:
    """Map a portal's raw property type label to our canonical residential enum.
    Returns None if the label is commercial/land/non-unit (so caller can skip/quarantine)."""
    if not raw_type:
        return None
    t = raw_type.strip().lower()

    # Reject non-residential or whole-building / land categories immediately
    non_unit_terms = (
        "land", "plot", "office", "clinic", "medical", "retail", "shop", "store",
        "commercial", "administrative", "admin", "warehouse", "factory", "pharmacy",
        "whole building", "full floor", "half floor", "bulk sale", "garage",
        "أرض", "عيادة", "مكتب", "محل", "تجاري", "إداري", "اداري", "عمارة", "مخزن", "مصنع",
    )
    if any(k in t for k in non_unit_terms):
        return None

    if any(k in t for k in ("studio", "ستوديو", "استوديو")):
        return "studio"
    if any(k in t for k in ("duplex", "ivilla", "i-villa", "دوبلكس", "اي فيلا", "آي فيلا")):
        return "duplex"
    if any(k in t for k in ("penthouse", "roof", "بنتهاوس", "رووف")):
        return "penthouse"
    if any(k in t for k in ("chalet", "cabin", "cabana", "شاليه", "شالية", "كابانا")):
        return "chalet"
    if any(k in t for k in ("townhouse", "town house", "تاون هاوس")):
        return "townhouse"
    if any(k in t for k in ("twin_house", "twin house", "twinhouse", "توين هاوس")):
        return "twin_house"
    if any(k in t for k in ("villa", "standalone", "stand alone", "palace", "فيلا", "قصر")):
        return "villa"
    if any(k in t for k in ("apartment", "flat", "hotel apartment", "family house", "شقة", "شقه")):
        return "apartment"
    return "other"


def map_finishing_structured(raw: Optional[str]) -> Optional[str]:
    """Map structured finishing strings from Nawy / Coldwell Banker / Aqarmap."""
    if not raw:
        return None
    t = raw.strip().lower().replace("-", "_").replace(" ", "_")
    if t in ("furnished", "fully_furnished"):
        return "furnished"
    if any(k in t for k in ("unfinshed", "unfinished", "not_finished", "core", "shell", "red_brick")):
        return "core_shell"
    if "semi" in t or "half" in t:
        return "semi_finished"
    if any(k in t for k in ("finished", "super_lux", "lux", "extra_super_lux", "nawy_finish")):
        return "finished"
    return None


def extract_finishing_from_text(text: Optional[str]) -> Optional[str]:
    """Conservative text fallback for finishing status. Returns None if ambiguous."""
    if not text:
        return None
    t = text.translate(_ARABIC_DIGITS)

    # Check explicit negations BEFORE checking "furnished" or "finished"
    has_unfurnished = bool(re.search(r"\bunfurnished\b|\bnot\s+furnished\b|غير\s*مفروش|بدون\s*فرش", t, re.I))

    if re.search(r"\bcore\s*(?:&|and)?\s*shell\b|\bunfinished\b|\bnot\s+finished\b|طوب\s*[أا]حمر|بدون\s*تشطيب", t, re.I):
        return "core_shell"
    if re.search(r"\bsemi[\s\-]*finished\b|نصف\s*تشطيب|نص\s*تشطيب|على\s*المحارة", t, re.I):
        return "semi_finished"
    if not has_unfurnished and re.search(
        r"\bfully\s+furnished\b|\bfurnished\s+(?:apartment|villa|studio|duplex|unit)\b|مفروشة?\s*بالكامل|فرش\s*كامل|شقة\s*مفروشة",
        t,
        re.I,
    ):
        return "furnished"
    if re.search(
        r"\bfully\s+finished\b|\bsuper\s*lux\b|\bultra\s*lux\b|تشطيب\s*(?:كامل|سوبر\s*لوكس|الترا\s*لوكس)|متشطبة\s*بالكامل",
        t,
        re.I,
    ):
        return "finished"
    return None


def extract_floor_from_text(text: Optional[str]) -> Optional[int]:
    """Extract floor number from description/title when clearly stated."""
    if not text:
        return None
    t = text.translate(_ARABIC_DIGITS)
    if re.search(r"\bground\s+floor\b|دور\s*[أا]رضي|الطابق\s*الأرضي", t, re.I):
        return 0
    m = re.search(
        r"\b(\d{1,2})\s*(?:st|nd|rd|th)?\s+floor\b|(?:الدور|الطابق)\s*(\d{1,2})\b",
        t,
        re.I,
    )
    if m:
        fl = int(m.group(1) or m.group(2))
        if 0 <= fl <= 50:
            return fl
    return None


def extract_payment_from_text(
    text: Optional[str], price_egp: float
) -> Tuple[Dict[str, object], Dict[str, str]]:
    """Conservative payment-plan extractor from title/description.
    Only extracts values with explicit markers (%, years, Million/K)."""
    out: Dict[str, object] = {}
    sources: Dict[str, str] = {}
    if not text or price_egp <= 0:
        return out, sources

    t = text.translate(_ARABIC_DIGITS)

    # 1. Down payment percentage (e.g. "10% down payment", "3% DP", "مقدم 10%")
    m_pct = re.search(
        r"\b(\d{1,2}(?:\.\d+)?)\s*%\s*(?:down\s*payment|dp\b|مقدم)|"
        r"(?:down\s*payment|dp\b|مقدم)\s*[:\-]?\s*(\d{1,2}(?:\.\d+)?)\s*%",
        t,
        re.I,
    )
    if m_pct:
        pct = float(m_pct.group(1) or m_pct.group(2))
        if 0 <= pct <= 95:
            out["down_payment_pct"] = pct
            out["down_payment_egp"] = round(price_egp * (pct / 100.0), 0)
            sources["down_payment_pct"] = "text_regex"
            sources["down_payment_egp"] = "derived_from_pct"

    # 2. Explicit cash-amount down payment ONLY if an explicit unit or >=5-digit EGP number is given
    if "down_payment_egp" not in out:
        m_amt = re.search(
            r"(?:down\s*payment|dp\b|مقدم)\s*(?:of\s*)?[:\-]?\s*(?:egp\s*)?"
            r"(\d+(?:,\d{3})+|\d+(?:\.\d+)?\s*(?:million|m\b|thousand|k\b|مليون|ألف|الف))",
            t,
            re.I,
        )
        if m_amt:
            raw_amt = m_amt.group(1).lower().replace(",", "").strip()
            val: Optional[float] = None
            num_m = re.match(r"(\d+(?:\.\d+)?)\s*(.*)", raw_amt)
            if num_m:
                num, unit = float(num_m.group(1)), num_m.group(2).strip()
                if unit in ("million", "m", "مليون"):
                    val = num * 1_000_000
                elif unit in ("thousand", "k", "ألف", "الف"):
                    val = num * 1_000
                elif unit == "" and num >= 50_000:
                    val = num
            if val and 50_000 <= val < price_egp:
                out["down_payment_egp"] = round(val, 0)
                out["down_payment_pct"] = round((val / price_egp) * 100.0, 2)
                sources["down_payment_egp"] = "text_regex"
                sources["down_payment_pct"] = "derived_from_egp"

    # 3. Installment years (e.g. "over 9 years", "8 years installments", "تقسيط على 8 سنوات")
    m_yr = re.search(
        r"(?:over|up\s+to|for|على|علي|تقسيط\s*على|اقساط\s*على)\s*(\d{1,2}(?:\.\d+)?)\s*(?:years?|yrs?|سنوات|سنين|سنة|سنه)\b|"
        r"\b(\d{1,2}(?:\.\d+)?)\s*(?:years?|yrs?|سنوات|سنين)\s*(?:installments?|payment\s*plan|equal)",
        t,
        re.I,
    )
    if m_yr:
        yrs = float(m_yr.group(1) or m_yr.group(2))
        if 1 <= yrs <= 15:
            out["installment_years"] = yrs
            sources["installment_years"] = "text_regex"

    return out, sources
