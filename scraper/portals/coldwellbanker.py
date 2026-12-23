"""
coldwellbanker.py - COLDWELL BANKER EGYPT ADAPTER
=================================================
Decodes Coldwell Banker's Next.js RSC stream (`self.__next_f.push`) and reads the
structured `initialPropertyList` JSON array on `/en/residential-resale-properties-egypt`.

Critical bug fixed from v1:
  - In v1, Coldwell Banker's `starting_price` (a stale project catalog figure) overwrote
    the unit's real `sale_price` (corrupting prices by up to 10x!).
  - Here we ONLY accept individual units (`is_unit == "1"`) and ONLY use `sale_price`
    (for sale) or `rent_price` (for rent).
  - Optionally visits `/en/properties/<slug>` for a configurable number of rows to read
    the structured `Finishing` field from the unit specification table.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from typing import Dict, List, Optional

from pydantic import ValidationError

from ..fetch import PoliteFetcher, SiteBlocked
from ..schema import Listing
from ..storage import Storage
from ..text_extract import (
    clean_html_text,
    extract_finishing_from_text,
    map_finishing_structured,
    map_property_type,
    normalize_city,
)

log = logging.getLogger("portal.coldwellbanker")

CDN_BASE = "https://cbe-realestate-egypt.fsn1.your-objectstorage.com/"

GREATER_CAIRO_LOCATIONS = {
    "new cairo", "6 october", "6th of october", "el sheikh zayed", "sheikh zayed",
    "new zayed", "mostakbal city", "new administrative capital", "new capital",
    "el shorouk city", "shorouk", "new heliopolis city", "new heliopolis",
    "madinaty", "rehab", "heliopolis", "nasr city", "maadi", "zamalek",
    "mokattam", "obour city", "downtown", "dokki", "mohandessin", "mohandeseen",
    "foustat", "fustat", "october gardens", "hadayek october",
}


def decode_rsc_payload(html: str) -> str:
    """Concatenate Next.js `self.__next_f.push([1, "..."])` chunks into plain text."""
    chunks = re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)</script>', html, re.S)
    parts: List[str] = []
    for c in chunks:
        try:
            parts.append(json.loads('"' + c + '"'))
        except json.JSONDecodeError:
            continue
    return "".join(parts)


def extract_initial_property_list(payload: str) -> List[Dict]:
    """Parse the balanced JSON array after `"initialPropertyList":`."""
    marker = '"initialPropertyList":'
    idx = payload.find(marker)
    if idx == -1:
        return []
    start = payload.find("[", idx + len(marker))
    if start == -1:
        return []
    decoder = json.JSONDecoder()
    try:
        items, _ = decoder.raw_decode(payload[start:])
        return items if isinstance(items, list) else []
    except json.JSONDecodeError:
        return []


def fetch_detail_finishing(fetcher: PoliteFetcher, url: str) -> Optional[str]:
    """Fetch a Coldwell Banker unit detail page and extract its `Finishing` table cell."""
    res = fetcher.get("coldwellbanker", url)
    if not res:
        return None
    html, _ = res
    payload = decode_rsc_payload(html)
    m = re.search(r'"Finishing"\}\],\["\$","td",null,\{"className":"[^"]*","children":"([^"]+)"\}', payload)
    if m:
        return map_finishing_structured(m.group(1))
    return None


def _num_or_none(val) -> Optional[float]:
    if val in (None, "", "-"):
        return None
    try:
        f = float(str(val).replace(",", "").strip())
        return f if f > 0 else None
    except ValueError:
        return None


def parse_cb_item(
    item: Dict,
    purpose: str,
    raw_page_path: str,
    detail_finishing: Optional[str] = None,
) -> Listing:
    """Convert one Coldwell Banker `initialPropertyList` item into a `Listing`."""
    if str(item.get("is_unit")) != "1":
        raise ValueError("catalog project card (is_unit != 1)")

    loc = str(item.get("location") or "").strip()
    if loc.lower() not in GREATER_CAIRO_LOCATIONS:
        raise ValueError(f"outside Greater Cairo: {loc}")

    raw_cat = str(item.get("category") or "").strip()
    ptype = map_property_type(raw_cat)
    if ptype is None:
        raise ValueError(f"excluded non-unit category: {raw_cat}")

    if purpose == "sale":
        price_egp = _num_or_none(item.get("sale_price"))
        price_kind = "total"
    else:
        price_egp = _num_or_none(item.get("rent_price"))
        price_kind = "monthly_rent"
    if not price_egp:
        raise ValueError(f"missing {purpose}_price")

    area_sqm = _num_or_none(item.get("area"))
    land_sqm = _num_or_none(item.get("square"))
    beds = _num_or_none(item.get("number_bedroom"))
    baths = _num_or_none(item.get("number_bathroom"))

    # Compound: use explicit `project` first, else left side of `"Compound | Category"` title
    project = str(item.get("project") or "").strip()
    raw_name = str(item.get("name") or "").strip()
    compound = None
    if project and project != "-":
        compound = project
    elif "|" in raw_name:
        left = raw_name.split("|", 1)[0].strip()
        if left and left != "-":
            compound = left

    raw_sale_type = str(item.get("property_type") or "").lower()
    sale_type = "resale" if "resale" in raw_sale_type else ("primary" if raw_sale_type else None)

    desc = clean_html_text(item.get("description"))
    sources: Dict[str, str] = {"price_egp": "json"}

    finishing = detail_finishing
    if finishing:
        sources["finishing"] = "detail_table"
    elif desc:
        finishing = map_finishing_structured(desc) or extract_finishing_from_text(desc)
        if finishing:
            sources["finishing"] = "description"

    furnished = True if finishing == "furnished" else (False if finishing else None)

    # Coordinates (only if CB genuinely provides numeric coordinates - usually blank)
    det = item.get("details") or {}
    lat = _num_or_none(det.get("latitude"))
    lon = _num_or_none(det.get("longitude"))
    geo_source = "portal_pin" if (lat and lon) else "none"

    dp_egp = _num_or_none(item.get("down_payment"))
    dp_pct = round((dp_egp / price_egp) * 100.0, 2) if (dp_egp and dp_egp < price_egp) else None

    deliv_yr = str(item.get("delivery_year") or "").strip() or None

    imgs = [
        CDN_BASE + str(p).lstrip("/")
        for p in (item.get("image") or [])
        if p and isinstance(p, str)
    ]

    pid = str(item["id"])
    slug = str(item.get("slug") or "").strip()
    url = f"https://coldwellbanker-eg.com/en/properties/{slug}" if slug else None

    return Listing(
        listing_key=f"coldwellbanker:{pid}",
        portal="coldwellbanker",
        portal_listing_id=pid,
        url=url,
        scraped_at=datetime.now(timezone.utc),
        purpose=purpose,
        property_type=ptype,
        property_type_raw=raw_cat,
        sale_type=sale_type,
        area_sqm=area_sqm,
        land_area_sqm=land_sqm if (land_sqm and land_sqm >= 20) else None,
        bedrooms=int(beds) if beds is not None else None,
        bathrooms=int(baths) if baths is not None else None,
        finishing=finishing,
        furnished=furnished,
        delivery_date=deliv_yr,
        city=normalize_city(loc),
        district=loc,
        compound=compound,
        location_path=" > ".join(x for x in (loc, compound) if x) or None,
        latitude=lat,
        longitude=lon,
        geo_source=geo_source,
        price_egp=price_egp,
        price_kind=price_kind,
        down_payment_egp=dp_egp if (dp_egp and dp_egp <= price_egp) else None,
        down_payment_pct=dp_pct,
        seller_type="broker",
        title=raw_name or None,
        description=desc,
        image_urls=imgs,
        image_count=len(imgs),
        field_sources=sources,
        raw_page_path=raw_page_path,
    )


def scrape(
    fetcher: PoliteFetcher,
    storage: Storage,
    limit: int = 50,
    purpose: str = "sale",
    max_pages: int = 25,
    detail_finishing_limit: int = 10,
) -> int:
    """Scrape up to `limit` Greater Cairo units from Coldwell Banker."""
    route = (
        "residential-resale-properties-egypt"
        if purpose == "sale"
        else "residential-rent-properties-egypt"
    )
    saved = 0
    detail_fetches = 0
    seen_ids = set()

    for page in range(1, max_pages + 1):
        if saved >= limit:
            break
        url = f"https://coldwellbanker-eg.com/en/{route}?page={page}"
        try:
            res = fetcher.get("coldwellbanker", url)
        except SiteBlocked:
            log.warning("Coldwell Banker returned 403; stopping this portal.")
            return saved
        if not res:
            break
        html, raw_path = res
        payload = decode_rsc_payload(html)
        items = extract_initial_property_list(payload)
        if not items:
            break

        for item in items:
            if saved >= limit:
                break
            pid = str(item.get("id") or "")
            if not pid or pid in seen_ids:
                continue
            seen_ids.add(pid)

            slug = str(item.get("slug") or "").strip()
            det_url = f"https://coldwellbanker-eg.com/en/properties/{slug}" if slug else None

            # Pre-check Greater Cairo & unit status before spending a detail-page request
            loc_ok = str(item.get("location") or "").strip().lower() in GREATER_CAIRO_LOCATIONS
            unit_ok = str(item.get("is_unit")) == "1"
            det_fin = None
            if (
                loc_ok
                and unit_ok
                and det_url
                and not clean_html_text(item.get("description"))
                and detail_fetches < detail_finishing_limit
            ):
                try:
                    det_fin = fetch_detail_finishing(fetcher, det_url)
                    detail_fetches += 1
                except SiteBlocked:
                    detail_finishing_limit = 0

            try:
                listing = parse_cb_item(item, purpose, raw_path, detail_finishing=det_fin)
                if storage.save_listing(listing):
                    saved += 1
            except (ValidationError, ValueError) as exc:
                storage.quarantine("coldwellbanker", pid, det_url, str(exc), item, raw_path)

        log.info("ColdwellBanker [p.%d] saved so far: %d/%d", page, saved, limit)
    return saved
