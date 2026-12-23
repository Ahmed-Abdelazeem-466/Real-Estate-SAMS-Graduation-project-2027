"""
propertyfinder.py - PROPERTY FINDER EGYPT ADAPTER
=================================================
Reads the structured `__NEXT_DATA__` JSON embedded in Property Finder's search pages
(which robots.txt explicitly allows with `?page=N`).

Why this source is gold:
  - Exact GPS pin (`coordinates.lat`, `coordinates.lon`) from the listing itself
  - Clean 5-level `location_tree` (Governorate -> City -> District -> Subdistrict -> Compound)
  - Full description, bedroom/bathroom integers, area in m2, completion status,
    furnished flag, amenities, 668x452 photos, and exact `listed_date`
  - Round-robin across 7 Greater Cairo zones so no single district dominates the dataset
"""
from __future__ import annotations

import json
import logging
import math
import re
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from pydantic import ValidationError

from ..fetch import PoliteFetcher, SiteBlocked
from ..schema import Listing
from ..storage import Storage
from ..text_extract import (
    clean_html_text,
    extract_finishing_from_text,
    extract_floor_from_text,
    extract_payment_from_text,
    map_property_type,
    normalize_city,
)

log = logging.getLogger("portal.propertyfinder")

# 9 New Urban Communities of East & West Greater Cairo (verified live PF slugs)
GREATER_CAIRO_ZONES: List[Tuple[str, str, str]] = [
    ("cairo", "new-cairo-city", "New Cairo"),
    ("cairo", "new-cairo-city-al-rehab", "Al Rehab"),
    ("cairo", "madinaty", "Madinaty"),
    ("cairo", "mostakbal-city-future-city", "Mostakbal City"),
    ("cairo", "shorouk-city", "El Shorouk"),
    ("cairo", "new-heliopolis", "New Heliopolis"),
    ("cairo", "new-capital-city", "New Capital"),
    ("giza", "sheikh-zayed-city", "Sheikh Zayed"),
    ("giza", "6-october-city", "6th of October"),
]

# Stale listings distort pricing under high inflation; reject PF ads older than this threshold.
MAX_LISTING_AGE_DAYS = 120


def _extract_location(tree: list) -> Tuple[Optional[str], Optional[str], Optional[str], Optional[str]]:
    """Read (city, district, compound, full_path) from PF's ordered `location_tree`.
    Level 0 = Governorate (Cairo/Giza), Level 1 = City, Level 2+ = District / Compound."""
    ordered = sorted(tree or [], key=lambda n: int(n.get("level", 0)))
    names = [(n.get("name") or "").strip() for n in ordered if (n.get("name") or "").strip()]
    path = " > ".join(names) if names else None

    raw_city = names[1] if len(names) >= 2 else (names[0] if names else None)
    city = normalize_city(raw_city)

    # Nodes below city (level >= 2), filtering out generic "... Compounds" wrapper buckets
    deeper = [n for n in names[2:] if not n.lower().endswith("compounds")]
    district = None
    compound = None
    if len(deeper) == 1:
        had_compounds_bucket = any(n.lower().endswith("compounds") for n in names[2:])
        if had_compounds_bucket:
            compound = deeper[0]
            district = names[2] if not names[2].lower().endswith("compounds") else city
        else:
            district = deeper[0]
    elif len(deeper) >= 2:
        district = deeper[0]
        compound = deeper[1]

    # Promote Al Rehab / New Zayed / October Gardens sub-zones to canonical city labels
    if district and district.strip().lower() in ("al rehab", "el rehab", "rehab city"):
        city = "Al Rehab"
    elif district and "new zayed" in district.strip().lower():
        city = "New Zayed"
    elif district and district.strip().lower() in ("october gardens", "hadayek october"):
        city = "October Gardens"

    if district is None:
        district = city
    return city, district, compound, path


def parse_pf_property(prop: Dict, purpose: str, raw_page_path: str) -> Optional[Listing]:
    """Convert one PF `property` JSON dict into a validated `Listing` (or raise ValueError)."""
    offering = str(prop.get("offering_type") or "")
    if offering and not offering.lower().startswith("residential"):
        raise ValueError(f"non-residential offering_type: {offering}")

    raw_type = prop.get("property_type")
    ptype = map_property_type(raw_type)
    if ptype is None:
        raise ValueError(f"excluded non-unit property_type: {raw_type}")

    price_obj = prop.get("price") or {}
    if price_obj.get("is_hidden") or not price_obj.get("value"):
        raise ValueError("hidden or missing price")
    price_egp = float(price_obj["value"])
    period = str(price_obj.get("period") or "").lower()

    if purpose == "sale":
        price_kind = "total"
    else:
        price_kind = "yearly_rent" if period.startswith("year") else "monthly_rent"

    sources: Dict[str, str] = {"price_egp": "json"}
    warnings: List[str] = []

    # Area, bedrooms, bathrooms
    size_obj = prop.get("size") or {}
    area_sqm = float(size_obj["value"]) if size_obj.get("value") else None
    bedrooms = prop.get("bedrooms_value")
    if bedrooms is None and str(prop.get("bedrooms", "")).lower() == "studio":
        bedrooms = 0
    bathrooms = prop.get("bathrooms_value")

    # Completion & sale_type
    comp_status = str(prop.get("completion_status") or "").lower()
    delivery_status = None
    sale_type = None
    if "off_plan" in comp_status:
        delivery_status = "under_construction"
    elif "completed" in comp_status:
        delivery_status = "ready"

    if "primary" in comp_status or prop.get("is_direct_from_developer"):
        sale_type = "primary"
    elif comp_status:
        sale_type = "resale"

    # Seller (broker numeric ID only - never store names, emails, or phone numbers)
    broker = prop.get("broker") or {}
    broker_id = str(broker["id"]) if broker.get("id") else None
    seller_type = "developer" if prop.get("is_direct_from_developer") else ("broker" if broker_id else None)

    # Location & exact coordinates
    city, district, compound, loc_path = _extract_location(prop.get("location_tree") or [])
    coords = (prop.get("location") or {}).get("coordinates") or {}
    lat = coords.get("lat")
    lon = coords.get("lon")
    geo_source = "portal_pin" if (lat is not None and lon is not None) else "none"

    # Title, description, floor, finishing
    title = clean_html_text(prop.get("title"))
    description = clean_html_text(prop.get("description"))
    combined_text = "\n".join(x for x in (title, description) if x)

    furn_raw = str(prop.get("furnished") or "").upper()
    furnished: Optional[bool] = None
    finishing: Optional[str] = None
    if furn_raw == "YES":
        furnished = True
        finishing = "furnished"
        sources["finishing"] = "json_furnished"
    elif furn_raw in ("NO", "PARTLY"):
        furnished = False

    if finishing is None:
        fin_txt = extract_finishing_from_text(combined_text)
        if fin_txt:
            finishing = fin_txt
            sources["finishing"] = "text_regex"

    floor = extract_floor_from_text(combined_text)
    if floor is not None:
        sources["floor"] = "text_regex"

    # Payment plan (sale only)
    pay_methods = [str(m).lower() for m in (prop.get("payment_method") or [])]
    down_pct = down_egp = inst_yrs = None
    is_cash_only: Optional[bool] = None
    if purpose == "sale":
        pay_txt, pay_src = extract_payment_from_text(combined_text, price_egp)
        down_pct = pay_txt.get("down_payment_pct")
        down_egp = pay_txt.get("down_payment_egp")
        inst_yrs = pay_txt.get("installment_years")
        sources.update(pay_src)
        if "installments" in pay_methods or inst_yrs is not None or down_pct is not None:
            is_cash_only = False
            if pay_methods == ["cash"] and (inst_yrs is not None or down_pct is not None):
                warnings.append("portal_tag_cash_but_text_has_installments")
        elif pay_methods == ["cash"]:
            is_cash_only = True

    # Images (prefer 668x452 medium URLs over tiny thumbnails)
    image_urls = []
    for img in prop.get("images") or []:
        u = img.get("medium") or img.get("small")
        if u and u not in image_urls:
            image_urls.append(u)
    image_count = prop.get("images_count") or len(image_urls)

    # Listed date + stale-listing quarantine (prevents 2025 inflation-distorted prices)
    now_utc = datetime.now(timezone.utc)
    listed_at = None
    if prop.get("listed_date"):
        try:
            listed_at = datetime.fromisoformat(str(prop["listed_date"]).replace("Z", "+00:00"))
            age_days = (now_utc - listed_at).days
            if age_days > MAX_LISTING_AGE_DAYS:
                raise ValueError(f"stale listing ({age_days} days old > {MAX_LISTING_AGE_DAYS}d)")
        except ValueError as exc:
            if "stale listing" in str(exc):
                raise

    pid = str(prop["id"])
    return Listing(
        listing_key=f"propertyfinder:{pid}",
        portal="propertyfinder",
        portal_listing_id=pid,
        url=prop.get("share_url"),
        scraped_at=now_utc,
        listed_at=listed_at,
        purpose=purpose,
        property_type=ptype,
        property_type_raw=raw_type,
        sale_type=sale_type,
        area_sqm=area_sqm,
        bedrooms=bedrooms,
        bathrooms=bathrooms,
        floor=floor,
        finishing=finishing,
        furnished=furnished,
        delivery_status=delivery_status,
        city=city,
        district=district,
        compound=compound,
        location_path=loc_path,
        latitude=lat,
        longitude=lon,
        geo_source=geo_source,
        price_egp=price_egp,
        price_kind=price_kind,
        down_payment_pct=down_pct,
        down_payment_egp=down_egp,
        installment_years=inst_yrs,
        is_cash_only=is_cash_only,
        seller_type=seller_type,
        broker_id=broker_id,
        title=title,
        description=description,
        amenities=list(prop.get("amenity_names") or []),
        image_urls=image_urls,
        image_count=image_count,
        field_sources=sources,
        parse_warnings=warnings,
        raw_page_path=raw_page_path,
    )


def scrape(
    fetcher: PoliteFetcher,
    storage: Storage,
    limit: int = 50,
    purpose: str = "sale",
    max_pages_per_zone: int = 20,
) -> int:
    """Scrape up to `limit` validated listings balanced evenly across all 7 Greater Cairo zones."""
    saved = 0
    zone_counts = {slug: 0 for _, slug, _ in GREATER_CAIRO_ZONES}
    per_zone_cap = max(1, math.ceil(limit / len(GREATER_CAIRO_ZONES)))
    seen_ids = set()
    verb_path = "buy" if purpose == "sale" else "rent"
    verb_slug = "sale" if purpose == "sale" else "rent"

    for page in range(1, max_pages_per_zone + 1):
        any_new_on_pass = False
        for gov, city_slug, zone_label in GREATER_CAIRO_ZONES:
            if saved >= limit:
                return saved
            if zone_counts[city_slug] >= per_zone_cap:
                continue
            url = f"https://www.propertyfinder.eg/en/{verb_path}/{gov}/properties-for-{verb_slug}-{city_slug}.html?page={page}"
            try:
                res = fetcher.get("propertyfinder", url)
            except SiteBlocked:
                log.warning("Property Finder returned 403; stopping this portal.")
                return saved
            if not res:
                continue
            html, raw_path = res
            m = re.search(r'<script id="__NEXT_DATA__" type="application/json"[^>]*>(.*?)</script>', html, re.S)
            if not m:
                log.warning("No __NEXT_DATA__ found on %s", url)
                continue
            data = json.loads(m.group(1))
            raw_items = (
                data.get("props", {})
                .get("pageProps", {})
                .get("searchResult", {})
                .get("listings", [])
            )
            for wrapper in raw_items:
                if saved >= limit or zone_counts[city_slug] >= per_zone_cap:
                    break
                if wrapper.get("listing_type") != "property" or not wrapper.get("property"):
                    continue
                prop = wrapper["property"]
                pid = str(prop.get("id") or "")
                if not pid or pid in seen_ids:
                    continue
                seen_ids.add(pid)
                try:
                    listing = parse_pf_property(prop, purpose, raw_path)
                    if storage.save_listing(listing):
                        saved += 1
                        zone_counts[city_slug] += 1
                        any_new_on_pass = True
                except (ValidationError, ValueError) as exc:
                    storage.quarantine(
                        "propertyfinder", pid, prop.get("share_url"), str(exc), prop, raw_path
                    )
            log.info("PF [%s p.%d] zone=%d/%d | total=%d/%d", zone_label, page, zone_counts[city_slug], per_zone_cap, saved, limit)
        if not any_new_on_pass:
            break
    return saved
