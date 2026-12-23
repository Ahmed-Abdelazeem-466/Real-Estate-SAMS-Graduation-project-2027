"""
schema.py - THE DATA CONTRACT
=============================
Every portal adapter must return `Listing` objects. Pydantic validates each one:
  - wrong types are rejected
  - impossible values (e.g. area = 3 m2) are rejected
Rejected rows are NOT thrown away: they go to the `quarantine` table with the reason.

Golden rule: if a value is not on the page, it stays None. We never guess.
"""
from __future__ import annotations

from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

PropertyType = Literal[
    "apartment", "duplex", "penthouse", "studio", "chalet",
    "townhouse", "twin_house", "villa", "other",
]


class Listing(BaseModel):
    # ---------- A. Identity & time (metadata, not model features) ----------
    listing_key: str                       # "<portal>:<portal_listing_id>"  -> primary key
    portal: Literal["propertyfinder", "nawy", "coldwellbanker", "aqarmap"]
    portal_listing_id: str
    url: Optional[str] = None
    scraped_at: datetime
    listed_at: Optional[datetime] = None   # date the ad was posted (if the portal shows it)
    purpose: Literal["sale", "rent"]

    # ---------- B. Unit ----------
    property_type: PropertyType
    property_type_raw: Optional[str] = None
    sale_type: Optional[Literal["primary", "resale"]] = None   # developer vs. second-hand
    area_sqm: Optional[float] = Field(default=None, ge=20, le=2000)
    land_area_sqm: Optional[float] = Field(default=None, ge=20, le=10000)
    bedrooms: Optional[int] = Field(default=None, ge=0, le=10)  # 0 = studio
    bathrooms: Optional[int] = Field(default=None, ge=1, le=10)
    floor: Optional[int] = Field(default=None, ge=0, le=60)     # 0 = ground floor
    finishing: Optional[Literal["core_shell", "semi_finished", "finished", "furnished"]] = None
    furnished: Optional[bool] = None
    delivery_status: Optional[Literal["ready", "under_construction"]] = None
    delivery_date: Optional[str] = None    # "YYYY-MM-DD" or "YYYY"
    developer: Optional[str] = None

    # ---------- C. Location ----------
    city: Optional[str] = None             # e.g. "New Cairo"
    district: Optional[str] = None         # e.g. "The 5th Settlement"
    compound: Optional[str] = None         # e.g. "Mivida"
    location_path: Optional[str] = None    # full raw breadcrumb, kept so we can re-map later
    latitude: Optional[float] = Field(default=None, ge=22, le=32)
    longitude: Optional[float] = Field(default=None, ge=24, le=37)
    geo_source: Literal["portal_pin", "portal_compound_pin", "none"] = "none"   # NEVER a guessed centroid

    # ---------- D. Price & payment ----------
    price_egp: float = Field(gt=0)
    price_kind: Literal["total", "starting_from", "monthly_rent", "yearly_rent"] = "total"
    down_payment_pct: Optional[float] = Field(default=None, ge=0, le=100)
    down_payment_egp: Optional[float] = Field(default=None, ge=0)
    installment_years: Optional[float] = Field(default=None, gt=0, le=15)
    payment_frequency: Optional[Literal["monthly", "quarterly", "semi_annual", "yearly"]] = None
    is_cash_only: Optional[bool] = None

    # ---------- E. Seller ----------
    seller_type: Optional[Literal["developer", "broker", "owner"]] = None
    broker_id: Optional[str] = None        # numeric id only - no names / phones (privacy)

    # ---------- F. Content ----------
    title: Optional[str] = None
    description: Optional[str] = None
    amenities: List[str] = []
    image_urls: List[str] = []
    image_count: Optional[int] = None      # total photos the portal says it has

    # ---------- G. Data quality / provenance ----------
    field_sources: dict = {}               # e.g. {"down_payment_pct": "text_regex"}
    parse_warnings: List[str] = []
    raw_page_path: Optional[str] = None    # the saved raw page this row came from

    # ---------------- cross-field sanity checks ----------------
    @field_validator("title", "description", mode="before")
    @classmethod
    def strip_text(cls, v):
        if isinstance(v, str):
            v = v.strip()
            return v or None
        return v

    @model_validator(mode="after")
    def price_sanity(self):
        """Reject prices that are physically impossible for Greater Cairo.
        These are wide bounds - they only catch parsing errors, not 'expensive' units."""
        if self.purpose == "sale":
            if not (300_000 <= self.price_egp <= 1_500_000_000):
                raise ValueError(f"sale price out of range: {self.price_egp}")
            if self.area_sqm and self.price_kind == "total":
                ppsqm = self.price_egp / self.area_sqm
                if not (3_000 <= ppsqm <= 600_000):
                    raise ValueError(f"price per sqm out of range: {ppsqm:,.0f}")
        else:
            if not (1_000 <= self.price_egp <= 5_000_000):
                raise ValueError(f"rent out of range: {self.price_egp}")
        if self.down_payment_egp is not None and self.down_payment_egp > self.price_egp:
            raise ValueError("down payment larger than price")
        return self


# Columns exported to CSV, in this order (lists/dicts are JSON-encoded).
EXPORT_COLUMNS = list(Listing.model_fields.keys())
