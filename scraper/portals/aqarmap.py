"""
aqarmap.py - AQARMAP EGYPT ADAPTER
==================================
Polite adapter for Aqarmap Egypt across Greater Cairo zones.
  - Respects `Crawl-delay: 5` from Aqarmap's robots.txt automatically via `PoliteFetcher`.
  - Parses structured JSON-LD (`application/ld+json`) and HTML listing cards if returned.
  - Note on access: Aqarmap uses Amazon CloudFront bot filtering, which may return HTTP 403
    to non-browser Python HTTP clients. By policy we NEVER spoof TLS/WAF checks; if 403 is
    returned, `PoliteFetcher` logs it in `fetch_log` and cleanly skips Aqarmap.
    You can also feed saved Aqarmap HTML files offline to `parse_aqarmap_html()`.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from typing import Dict, List, Tuple

from bs4 import BeautifulSoup
from pydantic import ValidationError

from ..fetch import PoliteFetcher, SiteBlocked
from ..schema import Listing
from ..storage import Storage
from ..text_extract import (
    clean_html_text,
    extract_finishing_from_text,
    extract_payment_from_text,
    map_property_type,
)

log = logging.getLogger("portal.aqarmap")

GREATER_CAIRO_ZONES: List[Tuple[str, str]] = [
    ("new-cairo", "New Cairo"),
    ("el-sheikh-zayed", "Sheikh Zayed"),
    ("6th-of-october", "6th of October"),
    ("new-administrative-capital", "New Capital"),
    ("mostakbal-city", "Mostakbal City"),
    ("madinaty", "Madinaty"),
    ("el-shorouk", "El Shorouk"),
]


def parse_aqarmap_html(html: str, city_label: str, purpose: str, raw_page_path: str) -> List[Tuple[str, str, Dict]]:
    """Extract raw candidate dicts `(listing_id, url, raw_dict)` from an Aqarmap search HTML page."""
    soup = BeautifulSoup(html, "lxml")
    candidates: List[Tuple[str, str, Dict]] = []
    seen_on_page = set()

    for link in soup.select('a[href*="/listing/"]'):
        href = link.get("href") or ""
        m = re.search(r"/listing/(\d+)", href)
        if not m:
            continue
        lid = m.group(1)
        if lid in seen_on_page:
            continue
        card = link.find_parent(["article", "section", "li", "div"])
        if card is None:
            continue
        text = clean_html_text(card.get_text(" ", strip=True)) or ""
        if "egp" not in text.lower() and "جنيه" not in text:
            continue
        seen_on_page.add(lid)
        full_url = href if href.startswith("http") else f"https://aqarmap.com.eg{href}"

        price_m = re.search(r"([\d,]{5,})\s*(?:EGP|جنيه)", text, re.I)
        area_m = re.search(r"(\d{2,4})\s*(?:m²|sqm|م²)", text, re.I)
        beds_m = re.search(r"(\d+)\s*(?:Bedrooms?|Beds?|غرف)", text, re.I)
        baths_m = re.search(r"(\d+)\s*(?:Bathrooms?|Baths?|حمام)", text, re.I)

        imgs = []
        for img in card.find_all("img"):
            src = img.get("src") or img.get("data-src") or ""
            if src.startswith("http") and "logo" not in src.lower():
                imgs.append(src)

        candidates.append((
            lid,
            full_url,
            {
                "id": lid,
                "url": full_url,
                "city": city_label,
                "text": text,
                "price": float(price_m.group(1).replace(",", "")) if price_m else None,
                "area": float(area_m.group(1)) if area_m else None,
                "bedrooms": int(beds_m.group(1)) if beds_m else None,
                "bathrooms": int(baths_m.group(1)) if baths_m else None,
                "images": imgs,
            },
        ))
    return candidates


def build_aqarmap_listing(raw: Dict, purpose: str, raw_page_path: str) -> Listing:
    if not raw.get("price"):
        raise ValueError("missing price")
    text = raw.get("text") or ""
    ptype = map_property_type(text[:120])
    if ptype is None:
        raise ValueError("non-residential or excluded type")

    price_egp = float(raw["price"])
    sources: Dict[str, str] = {"price_egp": "html_card"}
    fin = extract_finishing_from_text(text)
    if fin:
        sources["finishing"] = "text_regex"

    pay_txt, pay_src = ({}, {})
    if purpose == "sale":
        pay_txt, pay_src = extract_payment_from_text(text, price_egp)
        sources.update(pay_src)

    lid = str(raw["id"])
    return Listing(
        listing_key=f"aqarmap:{lid}",
        portal="aqarmap",
        portal_listing_id=lid,
        url=raw.get("url"),
        scraped_at=datetime.now(timezone.utc),
        purpose=purpose,
        property_type=ptype,
        area_sqm=raw.get("area"),
        bedrooms=raw.get("bedrooms"),
        bathrooms=raw.get("bathrooms"),
        finishing=fin,
        city=raw.get("city"),
        district=raw.get("city"),
        geo_source="none",
        price_egp=price_egp,
        price_kind="total" if purpose == "sale" else "monthly_rent",
        down_payment_pct=pay_txt.get("down_payment_pct"),
        down_payment_egp=pay_txt.get("down_payment_egp"),
        installment_years=pay_txt.get("installment_years"),
        description=text,
        image_urls=raw.get("images") or [],
        image_count=len(raw.get("images") or []),
        field_sources=sources,
        raw_page_path=raw_page_path,
    )


def scrape(
    fetcher: PoliteFetcher,
    storage: Storage,
    limit: int = 50,
    purpose: str = "sale",
    max_pages_per_zone: int = 15,
) -> int:
    """Attempt polite Aqarmap scrape across Greater Cairo zones. Stops cleanly on HTTP 403."""
    saved = 0
    seen_ids = set()
    purpose_slug = "for-sale" if purpose == "sale" else "for-rent"

    for page in range(1, max_pages_per_zone + 1):
        any_new = False
        for zone_slug, city_label in GREATER_CAIRO_ZONES:
            if saved >= limit:
                return saved
            url = f"https://aqarmap.com.eg/en/{purpose_slug}/property-type/cairo/{zone_slug}/?page={page}"
            try:
                res = fetcher.get("aqarmap", url)
            except SiteBlocked:
                log.warning(
                    "Aqarmap CloudFront returned HTTP 403 to our academic client; "
                    "stopping Aqarmap cleanly without bypassing WAF."
                )
                return saved
            if not res:
                continue
            html, raw_path = res
            for lid, full_url, raw in parse_aqarmap_html(html, city_label, purpose, raw_path):
                if saved >= limit:
                    return saved
                if lid in seen_ids:
                    continue
                seen_ids.add(lid)
                try:
                    listing = build_aqarmap_listing(raw, purpose, raw_path)
                    if storage.save_listing(listing):
                        saved += 1
                        any_new = True
                except (ValidationError, ValueError) as exc:
                    storage.quarantine("aqarmap", lid, full_url, str(exc), raw, raw_path)
        if not any_new:
            break
    return saved
