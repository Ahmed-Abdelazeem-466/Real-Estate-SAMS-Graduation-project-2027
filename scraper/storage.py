"""
storage.py - SQLITE STORAGE
==========================
One file (data/aqar_pulse.db) with 3 tables:
  listings    -> valid rows. Primary key = (listing_key, snapshot_date), so the same ad
                 scraped next month becomes a NEW row (time series), not an overwrite.
  quarantine  -> rows that failed validation + the reason (never silently dropped).
  fetch_log   -> every HTTP request: url, status, time.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path

import pandas as pd

from .schema import EXPORT_COLUMNS, Listing

_LIST_FIELDS = {"amenities", "image_urls", "field_sources", "parse_warnings"}


class Storage:
    def __init__(self, db_path: Path):
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        cols = ", ".join(f'"{c}"' for c in EXPORT_COLUMNS)
        self.conn.executescript(f"""
            CREATE TABLE IF NOT EXISTS listings (
                {cols}, snapshot_date TEXT,
                PRIMARY KEY (listing_key, snapshot_date)
            );
            CREATE TABLE IF NOT EXISTS quarantine (
                portal TEXT, portal_listing_id TEXT, url TEXT, reason TEXT,
                raw_json TEXT, raw_page_path TEXT, logged_at TEXT
            );
            CREATE TABLE IF NOT EXISTS fetch_log (
                portal TEXT, url TEXT, status TEXT, note TEXT, fetched_at TEXT
            );
            CREATE TABLE IF NOT EXISTS compound_gps (
                portal TEXT,
                compound_id TEXT,
                slug TEXT,
                compound_name TEXT,
                latitude REAL,
                longitude REAL,
                PRIMARY KEY (portal, compound_id)
            );
        """)

    # ---- writes ------------------------------------------------------------
    def save_listing(self, item: Listing) -> bool:
        """Insert a valid listing. Returns False if already stored for today's snapshot."""
        row = item.model_dump()
        for k in _LIST_FIELDS:
            row[k] = json.dumps(row[k], ensure_ascii=False)
        for k in ("scraped_at", "listed_at"):
            row[k] = row[k].isoformat() if row[k] else None
        row["snapshot_date"] = item.scraped_at.strftime("%Y-%m")
        cols = list(row.keys())
        sql = (f'INSERT OR IGNORE INTO listings ({", ".join(chr(34)+c+chr(34) for c in cols)}) '
               f'VALUES ({", ".join("?" for _ in cols)})')
        cur = self.conn.execute(sql, [row[c] for c in cols])
        self.conn.commit()
        return cur.rowcount == 1

    def quarantine(self, portal, listing_id, url, reason, raw: dict, raw_page_path):
        self.conn.execute(
            "INSERT INTO quarantine VALUES (?,?,?,?,?,?,?)",
            (portal, str(listing_id), url, reason[:1000],
             json.dumps(raw, ensure_ascii=False, default=str)[:20000],
             raw_page_path, datetime.now().isoformat()),
        )
        self.conn.commit()

    def log_fetch(self, portal, url, status, note=""):
        self.conn.execute("INSERT INTO fetch_log VALUES (?,?,?,?,?)",
                          (portal, url, str(status), note, datetime.now().isoformat()))
        self.conn.commit()

    def save_compound_gps(self, portal: str, compound_id: str, slug: str, name: str, lat: float, lon: float):
        if not (22.0 <= lat <= 32.0 and 24.0 <= lon <= 37.0):
            return
        self.conn.execute(
            "INSERT OR REPLACE INTO compound_gps VALUES (?,?,?,?,?,?)",
            (portal, str(compound_id), slug or "", name or "", round(float(lat), 6), round(float(lon), 6)),
        )
        self.conn.commit()

    def compound_gps_map(self, portal: str) -> dict:
        """Return {compound_name_lower: (lat, lon)} and {compound_id: (lat, lon)} from cache."""
        rows = self.conn.execute(
            "SELECT compound_id, compound_name, latitude, longitude FROM compound_gps WHERE portal = ?",
            (portal,),
        ).fetchall()
        by_id = {str(cid): (lat, lon) for cid, _, lat, lon in rows if lat and lon}
        by_name = {str(nm).strip().lower(): (lat, lon) for _, nm, lat, lon in rows if nm and lat and lon}
        return {"by_id": by_id, "by_name": by_name}

    def backfill_listing_compound_gps(self, portal: str) -> int:
        """Populate missing latitude/longitude on stored `portal` rows from `compound_gps`."""
        cur = self.conn.execute(
            """
            UPDATE listings
               SET latitude = (
                       SELECT c.latitude FROM compound_gps c
                        WHERE c.portal = listings.portal
                          AND lower(trim(c.compound_name)) = lower(trim(listings.compound))
                        LIMIT 1
                   ),
                   longitude = (
                       SELECT c.longitude FROM compound_gps c
                        WHERE c.portal = listings.portal
                          AND lower(trim(c.compound_name)) = lower(trim(listings.compound))
                        LIMIT 1
                   ),
                   geo_source = 'portal_compound_pin'
             WHERE portal = ?
               AND (latitude IS NULL OR longitude IS NULL)
               AND EXISTS (
                       SELECT 1 FROM compound_gps c
                        WHERE c.portal = listings.portal
                          AND lower(trim(c.compound_name)) = lower(trim(listings.compound))
                   )
            """,
            (portal,),
        )
        self.conn.commit()
        return cur.rowcount

    # ---- reads -------------------------------------------------------------
    def listings_df(self) -> pd.DataFrame:
        return pd.read_sql("SELECT * FROM listings", self.conn)

    def quarantine_df(self) -> pd.DataFrame:
        return pd.read_sql("SELECT * FROM quarantine", self.conn)

    def fetch_log_df(self) -> pd.DataFrame:
        return pd.read_sql("SELECT * FROM fetch_log", self.conn)
