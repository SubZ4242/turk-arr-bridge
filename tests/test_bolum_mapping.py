import os
import unittest
from unittest.mock import patch

os.environ.setdefault("CONFIG_FILE", "/tmp/turk-arr-bridge-test-config.json")

import bridge  # noqa: E402


def _episodes():
    eps = []
    # Staffel 1: 34 Folgen, Staffel 2: 33 Folgen, plus ein Special (Staffel 0)
    for n in range(1, 35):
        eps.append({"seasonNumber": 1, "episodeNumber": n, "airDate": f"2021-{(n % 12) + 1:02d}-{(n % 27) + 1:02d}"})
    for n in range(1, 34):
        eps.append({"seasonNumber": 2, "episodeNumber": n, "airDate": ""})
    eps.append({"seasonNumber": 0, "episodeNumber": 1, "airDate": "2021-01-01"})
    eps[-2]["airDate"] = "2024-05-26"  # S02E33
    return eps


class BolumMappingTests(unittest.TestCase):
    def setUp(self):
        self.emap = bridge._build_episode_map(_episodes())

    def test_absolute_number_maps_across_seasons(self):
        self.assertEqual(bridge.resolve_bolum_episode("Yargi 40.Bölüm 1080p WEB-DL", self.emap), (2, 6))
        self.assertEqual(bridge.resolve_bolum_episode("Ezel Bolum 12 2160p WEB-DL", self.emap), (1, 12))
        self.assertEqual(bridge.resolve_bolum_episode("Yargi 5.BLM 720p", self.emap), (1, 5))

    def test_air_date_wins_over_number(self):
        self.assertEqual(
            bridge.resolve_bolum_episode("Yargi 95.BLM Final (2024.05.26) 1080p WebDL", self.emap), (2, 33))

    def test_explicit_season_with_episode_number(self):
        self.assertEqual(bridge.resolve_bolum_episode("Yargi 2. Sezon 5. Bölüm 1080p", self.emap), (2, 5))

    def test_titles_with_sxxeyy_or_without_bolum_are_untouched(self):
        self.assertIsNone(bridge.resolve_bolum_episode("Yargi S01E05 1080p", self.emap))
        self.assertIsNone(bridge.resolve_bolum_episode("Yargi S01 1080p WEB-DL", self.emap))
        self.assertIsNone(bridge.resolve_bolum_episode("Yargi 999.Bölüm 1080p", self.emap))

    def test_rewrite_keeps_quality_and_group(self):
        self.assertEqual(
            bridge.rewrite_bolum_title("Yargi 95.BLM Final 1080p WebDL AAC H.264 - TURG", (3, 27)),
            "Yargi S03E27 Final 1080p WebDL AAC H.264 - TURG",
        )
        self.assertEqual(
            bridge.rewrite_bolum_title("Yargi 2. Sezon 5. Bölüm 1080p", (2, 5)),
            "Yargi S02E05 1080p",
        )

    def test_bl_abbreviation(self):
        self.assertEqual(bridge.resolve_bolum_episode("Kurtlar Vadisi BL 02 Remake 720p", self.emap), (1, 2))

    def test_spin_offs_are_not_mapped_to_main_series(self):
        titles = ["Kurtlar Vadisi", "The Valley of the Wolves"]
        self.assertIsNone(bridge.resolve_bolum_episode("Kurtlar Vadisi Pusu 12. Bölüm 720p", self.emap, titles))
        self.assertEqual(bridge.resolve_bolum_episode("Kurtlar Vadisi 12. Bölüm 720p", self.emap, titles), (1, 12))
        self.assertEqual(bridge.resolve_bolum_episode("Kurtlar.Vadisi.2003.Bolum.12.720p", self.emap, titles), (1, 12))
        self.assertEqual(
            bridge.resolve_bolum_episode("Family Secrets 2021 2. Sezon 5. Bölüm", self.emap, ["Family Secrets 2021"]),
            (2, 5))

    def test_series_id_lookup_by_alias_and_year(self):
        cache = bridge.TitleCache()
        cache.add_mapping("Family Secrets (2021)", ["Yargi"], "Yargı", series_id=7)
        self.assertEqual(cache.series_id_for("Yargı"), 7)
        self.assertEqual(cache.series_id_for("Family Secrets 2021"), 7)
        self.assertIsNone(cache.series_id_for("Unbekannt"))



class QueryWithYearTests(unittest.TestCase):
    """Regression: Anfragen mit Jahreszahl ueberschrieben frueher den Suchtyp."""

    def setUp(self):
        self.saved = dict(bridge._config)
        bridge._config["bridge_api_key"] = "bridge-test-key-1234567890"
        self.client = bridge.app.test_client()

    def tearDown(self):
        bridge._config.clear()
        bridge._config.update(self.saved)

    def test_tvsearch_with_year_still_enriches(self):
        empty = b'<?xml version="1.0"?><rss><channel><title>x</title></channel></rss>'
        with patch.object(bridge, "fetch_torznab", return_value=empty), \
             patch.object(bridge, "fetch_jackett_json_as_torznab", return_value=None) as native, \
             patch.object(bridge.title_cache, "get_search_titles", return_value=["Babil"]):
            response = self.client.get(
                "/torznab/api?t=tvsearch&q=The+Choice+2020&season=1&limit=11"
                "&apikey=bridge-test-key-1234567890")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(native.called, "Anreicherung wurde bei Jahres-Anfrage uebersprungen")


if __name__ == "__main__":
    unittest.main()
