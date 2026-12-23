"""
run_scrape.py - SIMPLE CLI ENTRY POINT & QUALITY REPORT (v2.1)
==============================================================
Default active sources: `propertyfinder` + `nawy` across the 9 New Urban Communities
of East & West Greater Cairo (Coldwell Banker & Aqarmap omitted by default for clean,
100% GPS-verified, low-missingness tabular & CV data).

Examples:
  # 1) Validation run (~90 sale listings per portal + 45 rentals):
  python run_scrape.py --per-portal 90 --rent-limit 45

  # 2) Deep production scrape to eliminate compound sparsity (~4,000 per portal + 1,200 rentals):
  python run_scrape.py --per-portal 4000 --rent-limit 1200
"""
from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

import pandas as pd

from scraper.fetch import PoliteFetcher
from scraper.portals import ALL_PORTALS
from scraper.storage import Storage

USER_AGENT = "AqarPulse-AcademicResearch/2.1 (Data Science Graduation Project 2027; non-commercial)"

KEY_REPORT_COLS = [
    "price_egp", "area_sqm", "bedrooms", "bathrooms", "property_type",
    "city", "district", "compound", "latitude", "finishing",
    "sale_type", "delivery_status", "down_payment_pct", "installment_years",
    "seller_type", "description", "image_count",
]


def print_quality_report(storage: Storage, out_dir: Path) -> None:
    df = storage.listings_df()
    qdf = storage.quarantine_df()
    fdf = storage.fetch_log_df()

    clean_csv = out_dir / "listings_clean.csv"
    quar_csv = out_dir / "quarantine.csv"
    df.to_csv(clean_csv, index=False, encoding="utf-8-sig")
    qdf.to_csv(quar_csv, index=False, encoding="utf-8-sig")

    print("\n" + "=" * 78)
    print(" AQAR-PULSE v2.1 - DATA QUALITY, SPATIAL & CV READINESS REPORT")
    print("=" * 78)
    print(f" Clean validated rows : {len(df):,}  -> {clean_csv}")
    print(f" Quarantined rows     : {len(qdf):,}  -> {quar_csv}")
    print(f" Logged HTTP requests : {len(fdf):,}")

    if not fdf.empty:
        print("\n--- HTTP Status Breakdown by Portal ---")
        print(pd.crosstab(fdf["portal"], fdf["status"]).to_string())

    if df.empty:
        print("=" * 78)
        return

    print("\n--- Clean Rows by Portal x Purpose ---")
    print(pd.crosstab(df["portal"], df["purpose"], margins=True).to_string())

    print("\n--- Geographic Balance (New Urban Communities) ---")
    city_share = (df["city"].fillna("(missing)").value_counts(normalize=True) * 100).round(1)
    city_cnt = df["city"].fillna("(missing)").value_counts()
    geo_tbl = pd.DataFrame({"rows": city_cnt, "share_%": city_share}).head(12)
    print(geo_tbl.to_string())

    print("\n--- Verified GPS Source Breakdown ---")
    print(pd.crosstab(df["portal"], df["geo_source"], margins=True).to_string())

    print("\n--- Column Fill Rate (% Non-Null) by Portal ---")
    cols = [c for c in KEY_REPORT_COLS if c in df.columns]
    fill = df.groupby("portal")[cols].apply(lambda g: (g.notna().mean() * 100).round(1)).T
    fill["OVERALL_%"] = (df[cols].notna().mean() * 100).round(1)
    print(fill.to_string())

    # Compound density & CV eligibility summary
    sale = df[df["purpose"] == "sale"]
    cc = sale["compound"].dropna().value_counts()
    imgs_parsed = df["image_urls"].apply(lambda s: json.loads(s) if isinstance(s, str) and s else [])
    has_brochure = imgs_parsed.apply(lambda L: any("/brochure_images/" in u for u in L)).sum()
    cv_ready = df[
        (df["delivery_status"] != "under_construction")
        & (imgs_parsed.apply(len) > 0)
    ]
    print("\n--- Compound Density & CV Eligibility Audit ---")
    print(f" Unique sale compounds        : {len(cc):,} (compounds >=5 rows: {(cc >= 5).sum():,} | >=10 rows: {(cc >= 10).sum():,})")
    print(f" Brochure render URLs remaining: {has_brochure} (target: 0)")
    print(f" CV-eligible ready/resale rows : {len(cv_ready):,} (labeled: {cv_ready['finishing'].notna().sum():,})")

    if not qdf.empty:
        print("\n--- Top Quarantine Reasons (why bad/stale rows were rejected) ---")
        short_reason = qdf["reason"].astype(str).str.split("\n").str[0].str[:75]
        print(short_reason.value_counts().head(10).to_string())
    print("=" * 78 + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Aqar-Pulse v2.1 Polite Multi-Portal Scraper")
    parser.add_argument("--per-portal", type=int, default=90, help="Target SALE listings per portal (default: 90)")
    parser.add_argument("--rent-limit", type=int, default=45, help="Target RENT listings from Property Finder (default: 45)")
    parser.add_argument(
        "--portals",
        nargs="+",
        default=["propertyfinder", "nawy"],
        choices=list(ALL_PORTALS.keys()),
        help="Active portals (default: propertyfinder nawy)",
    )
    parser.add_argument("--delay", type=float, default=5.0, help="Minimum seconds between requests to same host (default: 5.0)")
    parser.add_argument("--cb-details", type=int, default=8, help="Max Coldwell Banker detail pages if CB is enabled")
    parser.add_argument("--skip-nawy-gps", action="store_true", help="Skip Nawy compound GPS sync pass")
    parser.add_argument("--reset", action="store_true", help="Delete existing aqar_pulse.db before starting a fresh run")
    parser.add_argument("--data-dir", type=str, default="data", help="Output folder for SQLite DB, CSVs, and raw pages")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%H:%M:%S",
    )

    base_dir = Path(__file__).resolve().parent / args.data_dir
    db_file = base_dir / "aqar_pulse.db"
    if args.reset and db_file.exists():
        db_file.unlink()
        logging.info("Deleted old database: %s", db_file)
    storage = Storage(db_file)
    fetcher = PoliteFetcher(
        user_agent=USER_AGENT,
        raw_dir=base_dir / "raw_pages",
        min_delay=args.delay,
        db=storage,
    )

    # 1. Sale listings across selected portals
    for name in args.portals:
        mod = ALL_PORTALS[name]
        logging.info("=== Starting %s (sale, target=%d) ===", name, args.per_portal)
        if name == "coldwellbanker":
            mod.scrape(
                fetcher, storage, limit=args.per_portal, purpose="sale",
                detail_finishing_limit=args.cb_details,
            )
        elif name == "nawy":
            mod.scrape(
                fetcher, storage, limit=args.per_portal, purpose="sale",
                resolve_gps=not args.skip_nawy_gps,
            )
        else:
            mod.scrape(fetcher, storage, limit=args.per_portal, purpose="sale")

    # 2. Rent listings across all 9 New Urban Communities
    if args.rent_limit > 0 and "propertyfinder" in args.portals:
        logging.info("=== Starting propertyfinder (rent, target=%d) ===", args.rent_limit)
        ALL_PORTALS["propertyfinder"].scrape(
            fetcher, storage, limit=args.rent_limit, purpose="rent"
        )

    print_quality_report(storage, base_dir)


if __name__ == "__main__":
    main()
