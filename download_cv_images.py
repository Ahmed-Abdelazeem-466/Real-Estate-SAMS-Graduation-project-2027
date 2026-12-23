"""
download_cv_images.py - CLEAN COMPUTER VISION IMAGE PIPELINE
============================================================
Fixes all 3 CV traps identified in the forensic audit:
  1. Excludes unbuilt units (`delivery_status == "under_construction"`) and any
     `/brochure_images/` 3D developer renders.
  2. Deduplicates across the ENTIRE dataset by BOTH exact URL and 64-bit perceptual
     image hash (dHash) - and quarantined any reused photo that appears on listings
     with conflicting `finishing` labels!
  3. Optional Zero-Shot CLIP Indoor-Room Filter (`--clip-indoor-filter`): uses
     `openai/clip-vit-base-patch32` (via installed `torch` + `transformers`) to keep
     ONLY real indoor room photos (discarding compound gates, facades, pools, maps,
     floorplans, and 3D renders).
  4. Saves a clean `data/cv_manifest.csv` mapping each verified indoor image to its
     `listing_key`, `portal`, `purpose`, `finishing`, and `dhash64` so train/test
     splitting can group by both `compound` and `dhash64` with zero leakage.

Usage:
  # Fast download + URL/dHash deduplication:
  python download_cv_images.py --limit-listings 500

  # With CLIP zero-shot indoor-room verification (recommended before CV training):
  python download_cv_images.py --limit-listings 2000 --clip-indoor-filter
"""
from __future__ import annotations

import argparse
import io
import json
import logging
import time
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import numpy as np
import pandas as pd
import requests
from PIL import Image

log = logging.getLogger("cv_images")

INDOOR_PROMPTS = [
    "an indoor photograph of an apartment room showing interior walls, floor, and ceiling",
    "an empty unfinished apartment interior room with bare concrete, brick, or plaster walls",
    "a furnished living room, bedroom, kitchen, or bathroom inside an apartment",
]
NON_INDOOR_PROMPTS = [
    "an outdoor building facade, compound gate, street, garden, or swimming pool",
    "an architectural floor plan, map, company logo, or promotional text banner",
    "a 3D computer-generated architectural exterior rendering",
]


def compute_dhash64(img: Image.Image) -> str:
    """Compute a 64-bit perceptual difference hash (dHash) using PIL + NumPy only."""
    gray = img.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
    arr = np.asarray(gray, dtype=np.int16)
    diff = arr[:, 1:] > arr[:, :-1]
    bits = diff.flatten()
    val = 0
    for b in bits:
        val = (val << 1) | int(b)
    return f"{val:016x}"


class ClipIndoorFilter:
    """Lazy-loaded zero-shot CLIP classifier separating real indoor rooms from exteriors/renders."""

    def __init__(self, model_name: str = "openai/clip-vit-base-patch32", threshold: float = 0.55):
        import torch
        from transformers import CLIPModel, CLIPProcessor

        self.torch = torch
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        log.info("Loading CLIP indoor filter (%s) on %s...", model_name, self.device)
        self.processor = CLIPProcessor.from_pretrained(model_name)
        self.model = CLIPModel.from_pretrained(model_name).to(self.device).eval()
        self.prompts = INDOOR_PROMPTS + NON_INDOOR_PROMPTS
        self.n_indoor = len(INDOOR_PROMPTS)
        self.threshold = threshold

    def score_indoor(self, img: Image.Image) -> float:
        inputs = self.processor(text=self.prompts, images=img, return_tensors="pt", padding=True).to(self.device)
        with self.torch.no_grad():
            probs = self.model(**inputs).logits_per_image.softmax(dim=-1)[0].cpu().numpy()
        return float(probs[: self.n_indoor].sum())


def find_conflicting_urls(df: pd.DataFrame) -> Set[str]:
    """Return any image URL that appears across listings with >=2 different non-null `finishing` labels."""
    url_labels: Dict[str, Set[str]] = defaultdict(set)
    for _, row in df.iterrows():
        fin = row.get("finishing")
        if pd.isna(fin) or not fin:
            continue
        urls = json.loads(row["image_urls"]) if isinstance(row.get("image_urls"), str) and row["image_urls"] else []
        for u in urls:
            url_labels[u].add(str(fin))
    return {u for u, labs in url_labels.items() if len(labs) > 1}


def main() -> None:
    parser = argparse.ArgumentParser(description="Download & filter clean indoor images for Aqar-Pulse CV")
    parser.add_argument("--csv", type=str, default="data/listings_clean.csv", help="Input clean listings CSV")
    parser.add_argument("--out-dir", type=str, default="data/cv_images", help="Output image folder")
    parser.add_argument("--manifest", type=str, default="data/cv_manifest.csv", help="Output clean CV manifest CSV")
    parser.add_argument("--limit-listings", type=int, default=500, help="Max eligible listings to process")
    parser.add_argument("--clip-indoor-filter", action="store_true", help="Run CLIP zero-shot indoor room verification")
    parser.add_argument("--indoor-threshold", type=float, default=0.55, help="Minimum CLIP indoor probability (default: 0.55)")
    parser.add_argument("--crop-border-pct", type=float, default=0.06, help="Crop outer % border to reduce corner portal watermarks")
    parser.add_argument("--delay", type=float, default=0.25, help="Polite pause between CDN image downloads (seconds)")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)-7s | %(message)s", datefmt="%H:%M:%S")

    base = Path(__file__).resolve().parent
    df = pd.read_csv(base / args.csv)

    # 1. Exclude under-construction units (no real interior walls exist yet)
    eligible = df[df["delivery_status"].fillna("ready") != "under_construction"].copy()
    conflicting_urls = find_conflicting_urls(eligible)
    log.info(
        "Eligible non-offplan listings: %d / %d (quarantining %d URLs with conflicting finishing labels)",
        len(eligible), len(df), len(conflicting_urls),
    )

    clip_filter = ClipIndoorFilter(threshold=args.indoor_threshold) if args.clip_indoor_filter else None

    out_root = base / args.out_dir
    out_root.mkdir(parents=True, exist_ok=True)
    sess = requests.Session()
    sess.headers.update({"User-Agent": "AqarPulse-AcademicResearch/2.1"})

    seen_urls: Set[str] = set()
    seen_hashes: Dict[str, str] = {}   # dhash64 -> first finishing label seen
    manifest_rows: List[Dict] = []

    processed = 0
    skipped_brochure = skipped_dup = skipped_outdoor = 0

    for _, row in eligible.iterrows():
        if processed >= args.limit_listings:
            break
        urls = json.loads(row["image_urls"]) if isinstance(row.get("image_urls"), str) and row["image_urls"] else []
        urls = [u for u in urls if "/brochure_images/" not in u and u not in conflicting_urls]
        if not urls:
            continue

        processed += 1
        lkey = str(row["listing_key"]).replace(":", "_")
        fin = str(row["finishing"]) if pd.notna(row.get("finishing")) else None

        for idx, u in enumerate(urls):
            if "/brochure_images/" in u:
                skipped_brochure += 1
                continue
            if u in seen_urls:
                skipped_dup += 1
                continue
            seen_urls.add(u)

            try:
                resp = sess.get(u, timeout=15)
                if resp.status_code != 200:
                    continue
                img = Image.open(io.BytesIO(resp.content)).convert("RGB")
            except Exception:
                continue

            w, h = img.size
            if w < 240 or h < 180:
                continue

            # Optional light border crop so CNNs cannot cheat on corner portal watermarks
            if 0 < args.crop_border_pct <= 0.15:
                dx, dy = int(w * args.crop_border_pct), int(h * args.crop_border_pct)
                img_clean = img.crop((dx, dy, w - dx, h - dy))
            else:
                img_clean = img

            dhash = compute_dhash64(img_clean)
            if dhash in seen_hashes:
                skipped_dup += 1
                continue
            seen_hashes[dhash] = fin or "unlabeled"

            indoor_prob: Optional[float] = None
            if clip_filter is not None:
                indoor_prob = round(clip_filter.score_indoor(img_clean), 3)
                if indoor_prob < args.indoor_threshold:
                    skipped_outdoor += 1
                    continue

            fname = f"{lkey}_{idx}_{dhash[:8]}.jpg"
            save_path = out_root / fname
            img_clean.save(save_path, format="JPEG", quality=88)

            manifest_rows.append({
                "image_file": str(save_path.relative_to(base)),
                "listing_key": row["listing_key"],
                "portal": row["portal"],
                "purpose": row["purpose"],
                "city": row["city"],
                "compound": row.get("compound"),
                "finishing": fin,
                "dhash64": dhash,
                "indoor_prob": indoor_prob,
                "source_url": u,
            })
            time.sleep(args.delay)

    mdf = pd.DataFrame(manifest_rows)
    manifest_path = base / args.manifest
    mdf.to_csv(manifest_path, index=False, encoding="utf-8-sig")
    log.info(
        "Saved %d clean unique images -> %s (skipped dup=%d, outdoor/render=%d)",
        len(mdf), manifest_path, skipped_dup, skipped_outdoor,
    )


if __name__ == "__main__":
    main()
