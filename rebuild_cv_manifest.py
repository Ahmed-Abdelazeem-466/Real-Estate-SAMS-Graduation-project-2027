"""
rebuild_cv_manifest.py - INSTANTLY BUILD/REFRESH cv_manifest.csv FROM cv_images/
===============================================================================
Useful if `download_cv_images.py` is stopped early or run across multiple batches.
Reconstructs `data/cv_manifest.csv` directly from saved `.jpg` files + `listings_clean.csv`.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
import pandas as pd
from PIL import Image
from download_cv_images import compute_dhash64


def main() -> None:
    base = Path(__file__).resolve().parent
    df = pd.read_csv(base / "data" / "listings_clean.csv")
    by_key = df.set_index("listing_key").to_dict("index")

    img_dir = base / "data" / "cv_images"
    rows = []
    pat = re.compile(r"^(propertyfinder|nawy|coldwellbanker)_([^_]+)_(\d+)_([0-9a-f]{8})\.jpg$")

    for p in sorted(img_dir.glob("*.jpg")):
        m = pat.match(p.name)
        if not m:
            continue
        portal, pid, idx_str, _ = m.groups()
        lkey = f"{portal}:{pid}"
        meta = by_key.get(lkey)
        if not meta:
            continue
        urls = json.loads(meta["image_urls"]) if isinstance(meta.get("image_urls"), str) and meta["image_urls"] else []
        idx = int(idx_str)
        src_url = urls[idx] if idx < len(urls) else ""
        dhash = compute_dhash64(Image.open(p))
        fin = meta["finishing"] if pd.notna(meta.get("finishing")) else None
        rows.append({
            "image_file": str(p.relative_to(base)),
            "listing_key": lkey,
            "portal": portal,
            "purpose": meta["purpose"],
            "city": meta["city"],
            "compound": meta.get("compound"),
            "finishing": fin,
            "dhash64": dhash,
            "source_url": src_url,
        })

    out = base / "data" / "cv_manifest.csv"
    pd.DataFrame(rows).to_csv(out, index=False, encoding="utf-8-sig")
    print(f"Rebuilt manifest with {len(rows):,} verified indoor images -> {out}")


if __name__ == "__main__":
    main()
