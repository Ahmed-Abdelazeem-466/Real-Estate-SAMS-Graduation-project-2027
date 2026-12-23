# Aqar-Pulse v2.1 — Clean Real Estate Data & CV Pipeline

Simple, auditable, compliant data pipeline for the **Data Science Graduation Project (2027)**, scoped to **Greater Cairo's 9 New Urban Communities** (*New Cairo, Al Rehab, Madinaty, Mostakbal City, El Shorouk, New Heliopolis, New Capital, Sheikh Zayed / New Zayed, and 6th of October / October Gardens*).

## Key Engineering Guarantees (v2.1)
1. **Collect ≠ Compute:** The scraper *only* collects and validates facts. Derived features (NPV cash price, OSM distances, target encodings, fraud labels, clustering) run *after* train/test split—zero leakage.
2. **2 Clean Primary Portals (Property Finder + Nawy):** Coldwell Banker is dropped by default to avoid missing metadata, and stale Property Finder ads (`> 120 days` old) are automatically quarantined.
3. **~100% Verified Portal GPS (`0%` Fake Centroids):** Property Finder provides unit GPS pins (`portal_pin`), and Nawy syncs verified compound GPS coordinates (`portal_compound_pin`) from Nawy's compound directory/pages—cached in SQLite (`compound_gps`).
4. **Clean Computer Vision Pipeline (`download_cv_images.py`):**
   - Strips `/brochure_images/` 3D renders at scrape time (`0` synthetic brochure URLs in `listings_clean.csv`).
   - Skips unbuilt `under_construction` units, quarantines reused URLs with conflicting labels, crops outer watermark borders, deduplicates via 64-bit perceptual hash (`dHash`), and supports **CLIP zero-shot indoor-room verification** (`--clip-indoor-filter`).

## How to Run
```bash
# 0. Install dependencies:
pip install -r requirements.txt

# 1. Run parser & v2.1 audit unit tests:
python -m unittest discover -s tests -v

# 2. Deep December production scrape (~8,000 sale + 1,200 rent rows to eliminate compound sparsity):
python run_scrape.py --reset --per-portal 4000 --rent-limit 1200

# 3. Download & verify clean indoor room photos for Computer Vision:
python download_cv_images.py --limit-listings 2500 --clip-indoor-filter
```
