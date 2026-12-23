"""
test_parsers.py - UNIT TESTS FOR SCHEMA, PARSERS & v2.1 AUDIT FIXES
===================================================================
Run with:  python -m unittest discover -s tests -v
"""
from __future__ import annotations

import unittest
import numpy as np
from PIL import Image

from download_cv_images import compute_dhash64
from scraper.portals.coldwellbanker import parse_cb_item
from scraper.portals.nawy import parse_nawy_item
from scraper.portals.propertyfinder import parse_pf_property
from scraper.text_extract import (
    extract_finishing_from_text,
    extract_payment_from_text,
    map_finishing_structured,
    map_property_type,
)


class TestTextExtractors(unittest.TestCase):
    def test_unfurnished_never_matches_furnished(self):
        self.assertIsNone(extract_finishing_from_text("Spacious unfurnished apartment in Mivida"))
        self.assertIsNone(extract_finishing_from_text("شقة غير مفروشة بالتجمع الخامس"))
        self.assertEqual(
            extract_finishing_from_text("Fully furnished apartment ready to move"),
            "furnished",
        )

    def test_finishing_tiers(self):
        self.assertEqual(extract_finishing_from_text("Core & shell twin house"), "core_shell")
        self.assertEqual(extract_finishing_from_text("شقة نصف تشطيب"), "semi_finished")
        self.assertEqual(extract_finishing_from_text("تشطيب سوبر لوكس"), "finished")
        self.assertEqual(map_finishing_structured("Unfinshed"), "core_shell")

    def test_payment_plan_conservative(self):
        pay, src = extract_payment_from_text("Only 5% down payment over 8 years", 10_000_000)
        self.assertEqual(pay["down_payment_pct"], 5.0)
        self.assertEqual(pay["down_payment_egp"], 500_000.0)
        self.assertEqual(pay["installment_years"], 8.0)
        self.assertEqual(src["down_payment_pct"], "text_regex")

    def test_commercial_types_rejected(self):
        self.assertIsNone(map_property_type("Office Space"))
        self.assertIsNone(map_property_type("Land"))
        self.assertIsNone(map_property_type("Medical Clinic"))
        self.assertEqual(map_property_type("Twin House"), "twin_house")


class TestV21AuditFixes(unittest.TestCase):
    def test_stale_pf_listing_is_rejected(self):
        stale_prop = {
            "id": "999",
            "offering_type": "Residential for Sale",
            "property_type": "Apartment",
            "price": {"value": 5_000_000, "period": "sell", "is_hidden": False},
            "size": {"value": 150},
            "bedrooms_value": 3,
            "bathrooms_value": 2,
            "listed_date": "2025-05-10T10:00:00Z",
            "location": {"coordinates": {"lat": 30.02, "lon": 31.49}},
            "location_tree": [
                {"level": 0, "name": "Cairo"},
                {"level": 1, "name": "New Cairo City"},
                {"level": 2, "name": "Al Rehab"},
            ],
        }
        with self.assertRaises(ValueError) as ctx:
            parse_pf_property(stale_prop, purpose="sale", raw_page_path="raw.gz")
        self.assertIn("stale listing", str(ctx.exception))

    def test_nawy_strips_brochure_renders_and_attaches_compound_gps(self):
        item = {
            "id": 139927,
            "slug": "139927-apt",
            "propertyType": "Apartment",
            "saleType": "developer_sale",
            "availableUnits": 5,
            "unitArea": 126,
            "numberOfBedrooms": 2,
            "numberOfBathrooms": 2,
            "finishing": "semi_finished",
            "readyBy": "2030-12-30T00:00:00.000Z",
            "compound": {"id": 2726, "name": "The Lakes Sodic East", "slug": "2726-the-lakes-sodic"},
            "area": {"id": 16, "name": "New Heliopolis"},
            "developer": {"id": 8, "name": "SODIC"},
            "imageUrl": "https://cdn.example.com/admin/inventory/brochure_images/render1.jpg",
            "images": [
                "https://cdn.example.com/admin/inventory/brochure_images/render2.jpg",
                "https://cdn.example.com/admin/property_image/real_room.jpg",
            ],
            "paymentPlan": {
                "minPrice": 11_224_000,
                "downPaymentPercentage": 5.0,
                "minDownPayment": 561_200,
                "numberOfInstallmentYears": 8,
                "frequency": "quarterly",
                "isCash": False,
            },
        }
        listing = parse_nawy_item(item, "raw.gz", gps_by_id={"2726": (30.150258, 31.666052)})
        self.assertEqual(listing.image_urls, ["https://cdn.example.com/admin/property_image/real_room.jpg"])
        self.assertIn("stripped_brochure_renders", listing.parse_warnings)
        self.assertEqual(listing.geo_source, "portal_compound_pin")
        self.assertAlmostEqual(listing.latitude, 30.150258, places=5)

    def test_dhash64_distinguishes_patterns(self):
        arr = np.array([[[x * 8, x * 8, x * 8] for x in range(32)] for _ in range(32)], dtype=np.uint8)
        grad_lr = Image.fromarray(arr)
        grad_rl = grad_lr.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        self.assertEqual(compute_dhash64(grad_lr), compute_dhash64(grad_lr.copy()))
        self.assertNotEqual(compute_dhash64(grad_lr), compute_dhash64(grad_rl))

    def test_cb_uses_sale_price_not_starting_price(self):
        sample = {
            "id": 647036,
            "slug": "apartment-647036",
            "name": "New Giza | Twin House",
            "description": "",
            "location": "6 October",
            "category": "Twin House",
            "number_bedroom": "4",
            "number_bathroom": "4",
            "square": "263",
            "area": "440.00",
            "is_unit": "1",
            "property_type": "Resale",
            "starting_price": "3314000.00",
            "sale_price": "38000000",
            "image": ["properties-3491/647036.webp"],
            "details": {"latitude": "", "longitude": ""},
        }
        listing = parse_cb_item(sample, purpose="sale", raw_page_path="raw.gz", detail_finishing="core_shell")
        self.assertEqual(listing.price_egp, 38_000_000.0)


if __name__ == "__main__":
    unittest.main()
