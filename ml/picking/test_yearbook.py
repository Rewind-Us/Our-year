import json
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

from ml.picking.album import recommend_album
from ml.picking.yearbook import ScoredPhoto, monthly_recommendations


def photo(photo_id, date, technical, aesthetic, fingerprint=0):
    return ScoredPhoto(photo_id, datetime.fromisoformat(date), fingerprint, technical, aesthetic)


class MonthlyRecommendationTest(unittest.TestCase):
    def test_confirmed_wins_and_only_quality_passes_are_ranked(self):
        photos = [
            photo("better_local_june", "2026-06-03T12:00:00", 10, 10),
            photo("higher_quality", "2026-07-01T10:00:00", 7, 6),
            photo("tied_but_sharper", "2026-07-01T10:00:05", 9, 7),
            photo("preferred", "2026-07-01T10:00:10", 4, 7),
            photo("blurry", "2026-07-02T10:00:00", 3.99, 9.5),
            photo("low_quality_only", "2026-08-01T10:00:00", 3, 8),
            photo("last_year", "2025-08-01T10:00:00", 8, 9),
        ]
        months = monthly_recommendations(photos, year=2026, confirmed={"2026-06": "shared_photo"})
        self.assertEqual([slot["month"] for slot in months], [f"2026-{n:02d}" for n in range(1, 13)])
        self.assertEqual((months[5]["status"], months[5]["photo_id"]), ("confirmed", "shared_photo"))
        self.assertEqual((months[6]["status"], months[6]["photo_id"]), ("recommended", "preferred"))
        self.assertEqual(months[6]["eligible_photo_count"], 3)
        self.assertEqual(months[6]["other_photo_ids"], [])
        self.assertEqual(months[7]["status"], "below_quality_threshold")
        self.assertEqual(months[8]["status"], "no_photos")

    def test_all_pairs_in_each_burst_and_distinct_alternatives(self):
        photos = [
            photo("a", "2026-07-01T10:00:00", 6, 6, 0),
            photo("b", "2026-07-01T10:00:03", 6, 7, 0b001111),
            photo("c", "2026-07-01T10:00:05", 6, 8, 0b111111),
            photo("d", "2026-07-01T16:00:00", 6, 5, 0),
            photo("e", "2026-07-01T19:00:00", 6, 4, 0),
        ]
        july = monthly_recommendations(photos, year=2026, hash_distance=4)[6]
        self.assertEqual(july["photo_id"], "c")
        self.assertEqual(july["other_photo_ids"], ["b", "d"])

    def test_capture_month_uses_photo_local_date(self):
        photos = [
            photo("june", "2026-06-30T23:59:59+09:00", 6, 6),
            photo("july", "2026-07-01T00:00:00+09:00", 6, 7),
            photo("local_time_only", "2026-07-01T00:00:01", 6, 6),
        ]
        june, july = monthly_recommendations(photos, year=2026)[5:7]
        self.assertEqual(june["photo_id"], "june")
        self.assertEqual(july["photo_id"], "july")
        self.assertEqual(july["other_photo_ids"], ["local_time_only"])

    def test_invalid_confirmations_and_threshold(self):
        with self.assertRaises(ValueError):
            monthly_recommendations([], year=2026, confirmed={"2025-06": "wrong_year"})
        with self.assertRaises(ValueError):
            monthly_recommendations([], year=2026, technical_min=float("nan"))


class AlbumIntegrationTest(unittest.TestCase):
    def test_manifest_keeps_app_ids_and_skips_covered_months_before_scoring(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            Image.new("RGB", (75, 75), "#dda000").save(folder / "local.png")
            Image.new("RGB", (75, 75), "#aabbee").save(folder / "undated.png")
            (folder / "broken.png").write_text("damaged", encoding="utf-8")
            entries = [
                {"photo_id": "local_10", "path": "june.png", "captured_at": "2026-06-01T10:00:00"},
                {"photo_id": "local_11", "path": "local.png", "captured_at": "2026-07-01T10:00:00"},
                {"photo_id": "local_12", "path": "undated.png"},
                {"photo_id": "local_13", "path": "broken.png", "captured_at": "2026-07-02T10:00:00"},
                {"photo_id": "local_14", "path": "local.png", "captured_at": "2026-07-01T10:00:00"},
            ]
            calls = []

            def score(image):
                calls.append(image.size)
                return (5, 6.5)

            report = recommend_album(folder, score, year=2026, confirmed={"2026-06": "shared_1"}, entries=entries)
            self.assertEqual(calls, [(75, 75)])
            self.assertEqual(report["skipped_confirmed_photo_count"], 1)
            self.assertEqual(report["months"][5]["photo_id"], "shared_1")
            self.assertEqual(report["months"][6]["photo_id"], "local_11")
            self.assertEqual(report["undated_photo_ids"], ["local_12"])
            self.assertEqual(report["errors"][0]["photo_id"], "local_13")
            self.assertEqual(report["duplicates"][0]["original_photo_id"], "local_11")
            self.assertNotIn(directory, json.dumps(report))

    def test_folder_mode_reads_exif_and_rejects_outside_paths(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            exif = Image.Exif()
            exif[36867] = "2026:09:21 14:09:00"
            exif[36881] = "+09:00"
            Image.new("RGB", (75, 75), "red").save(folder / "album.jpg", exif=exif)
            report = recommend_album(folder, lambda image: (5, 5), year=2026)
            self.assertEqual(report["months"][8]["photo_id"], "album.jpg")
            with self.assertRaises(ValueError):
                recommend_album(folder, lambda image: (5, 5), year=2026,
                                entries=[{"photo_id": "outside", "path": "../album.jpg"}])


if __name__ == "__main__":
    unittest.main()
