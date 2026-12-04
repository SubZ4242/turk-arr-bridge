import os
import unittest
from unittest.mock import Mock, patch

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

    def test_movie_id_prefers_real_title_and_query_year(self):
        # Die Fortsetzung wird zuerst geladen; ihr Kurztitel darf den
        # gleichnamigen ersten Film nicht ueberdecken.
        cache = bridge.TitleCache()
        cache.add_mapping("Kutsal Damacana: Dracoola", [], "Kutsal Damacana: Dracoola",
                          movie_id=113, movie_meta={"year": 2011})
        cache.add_mapping("Kutsal Damacana", [], "Kutsal Damacana",
                          movie_id=271, movie_meta={"year": 2007})
        cache.add_mapping("Çalgı Çengi: İkimiz", [], "Çalgı Çengi: İkimiz",
                          movie_id=200, movie_meta={"year": 2017})
        cache.add_mapping("Çalgı Çengi", ["Calgi Cengi"], "Çalgı Çengi",
                          movie_id=294, movie_meta={"year": 2011})
        self.assertEqual(cache.movie_id_for("Kutsal Damacana 2007"), 271)
        self.assertEqual(cache.movie_id_for("Kutsal Damacana"), 271)
        self.assertEqual(cache.movie_id_for("Kutsal Damacana Dracoola 2011"), 113)
        self.assertEqual(cache.movie_id_for("Çalgı Çengi 2011"), 294)
        self.assertEqual(cache.movie_id_for("Calgi Cengi 2011"), 294)
        self.assertEqual(cache.movie_id_for("Çalgı Çengi İkimiz 2017"), 200)

    def test_movie_id_short_title_still_resolves_when_unique(self):
        cache = bridge.TitleCache()
        cache.add_mapping("Organize İşler: Sazan Sarmalı", [], "", movie_id=5,
                          movie_meta={"year": 2019})
        self.assertEqual(cache.movie_id_for("Organize İşler 2019"), 5)

    def test_short_title_year_picks_sequel_when_only_it_matches(self):
        cache = bridge.TitleCache()
        cache.add_mapping("Kutsal Damacana", [], "", movie_id=271, movie_meta={"year": 2007})
        cache.add_mapping("Kutsal Damacana: Dracoola", [], "", movie_id=113,
                          movie_meta={"year": 2011})
        self.assertEqual(cache.movie_id_for("Kutsal Damacana 2011"), 113)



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



class TrackerTypoAndRewriteTests(unittest.TestCase):
    def test_clean_tracker_tokens(self):
        self.assertEqual(bridge.clean_tracker_episode_tokens("Cukur SO3 BL10(2019.11.25)HDTV 720P"),
                         "Cukur S03E10 (2019.11.25) HDTV 720P")
        self.assertEqual(bridge.clean_tracker_episode_tokens("Pit S03E12(2019.12.09)HDTV"),
                         "Pit S03E12 (2019.12.09) HDTV")
        self.assertEqual(bridge.clean_tracker_episode_tokens("Ezel BL S01E03 2160p WEB-DL"),
                         "Ezel S01E03 2160p WEB-DL")
        self.assertEqual(bridge.clean_tracker_episode_tokens("Blade Runner 2049 1080p"),
                         "Blade Runner 2049 1080p")

    def test_filter_torznab_items_keeps_only_matching_titles(self):
        xml = (b'<?xml version="1.0"?><rss><channel>'
               b'<item><title>Pardon (2005) 1080p AMZN Web-DL</title><guid>a</guid></item>'
               b'<item><title>Pardon Me Boys 2019</title><guid>b</guid></item>'
               b'<item><title>Anderer Film 2005</title><guid>c</guid></item>'
               b'</channel></rss>')
        out = bridge.filter_torznab_items(xml, ["Pardon"]).decode()
        self.assertIn("Pardon (2005)", out)
        self.assertNotIn("Anderer Film", out)
        self.assertIsNone(bridge.filter_torznab_items(xml, ["Gibt Es Nicht"]))


class RewriteYearTests(unittest.TestCase):
    def setUp(self):
        self.saved = dict(bridge._config)
        bridge._config["bridge_api_key"] = "bridge-test-key-1234567890"
        self.client = bridge.app.test_client()

    def tearDown(self):
        bridge._config.clear()
        bridge._config.update(self.saved)
        bridge.title_cache._cache.pop("the prince 2023", None)
        bridge.title_cache._cache.pop("sakar sakir", None)

    def _search(self, url, xml, titles, cache_key, cached_titles):
        bridge.title_cache._cache[cache_key] = {"titles": set(cached_titles), "updated": None}
        with patch.object(bridge, "fetch_torznab", return_value=xml), \
             patch.object(bridge, "fetch_jackett_json_as_torznab", return_value=None), \
             patch.object(bridge, "get_episode_map", return_value=None), \
             patch.object(bridge.title_cache, "get_search_titles", return_value=titles):
            return self.client.get(url + "&apikey=bridge-test-key-1234567890").data.decode()

    def test_no_double_year_for_series_with_year_in_title(self):
        xml = (b'<?xml version="1.0"?><rss><channel>'
               b'<item><title>Prens S03E02 4K MAX Web-DL [TR] DDP5.1 H.265 HEVC-TURG</title><guid>a</guid></item>'
               b'</channel></rss>')
        body = self._search("/torznab/api?t=tvsearch&q=The+Prince+2023&season=3&limit=12", xml,
                            ["Prens", "The Prince (2023)"], "the prince 2023", ["Prens", "The Prince (2023)"])
        self.assertIn("The Prince (2023) S03E02", body)
        self.assertNotIn("2023 2023", body)

    def test_resolution_is_not_taken_as_year(self):
        xml = (b'<?xml version="1.0"?><rss><channel>'
               b'<item><title>Sakar Sakir 1080p WEB-DL AAC H264</title><guid>a</guid></item>'
               b'</channel></rss>')
        body = self._search("/torznab/api?t=search&q=Sakar+%C5%9Eakir+1977&limit=13", xml,
                            ["Sakar Şakir", "Sakar Sakir"], "sakar sakir", ["Sakar Şakir", "Sakar Sakir"])
        self.assertIn("1977 1080p", body)



class RewriteSafetyTests(unittest.TestCase):
    def setUp(self):
        self.saved = dict(bridge._config)
        bridge._config["bridge_api_key"] = "bridge-test-key-1234567890"
        self.client = bridge.app.test_client()
        bridge._verified_title_cache.clear()

    def tearDown(self):
        bridge._config.clear()
        bridge._config.update(self.saved)
        bridge._verified_title_cache.clear()
        bridge.title_cache._cache.pop("muslum", None)

    def test_release_belongs_to(self):
        self.assertTrue(bridge.release_belongs_to("Hunting Season-Av Mevsimi (2010) 1080p", ["Av Mevsimi"]))
        self.assertTrue(bridge.release_belongs_to("Paper Lives - Kagittan Hayatlar (2021) 720p", ["Kağıttan Hayatlar"]))
        self.assertFalse(bridge.release_belongs_to("This Is Muslum Gurses - Spotify [320 kbps]", ["Müslüm"]))
        self.assertFalse(bridge.release_belongs_to("Bu Dinciler O Muslumanlara Benzemiyor-Soner Yalcin", ["Müslüm"]))
        self.assertFalse(bridge.release_belongs_to("Yarin Yokmus Gibi S01 1080p", ["Gibi", "As If"]))
        self.assertFalse(bridge.release_belongs_to("Neoskola - Agility Is Hayatinda Ceviklik-Ahmet Akdag", ["Dağ"]))
        self.assertFalse(bridge.release_belongs_to("Muslum Gurses Discography", ["Müslüm"]))
        self.assertFalse(bridge.release_belongs_to("Muslum Baba Belgeseli 1080p EXXEN WEB-DL", ["Müslüm"]))
        self.assertFalse(bridge.release_belongs_to("Eskiya Dunyaya Hukumdar Olmaz S01E05 4K", ["Eşkıya"]))
        self.assertFalse(bridge.release_belongs_to(
            "Arthur Conan Doyle - Suç Detayda Saklıdır - Umut Tabak Sesli Kitap", ["Umut"]))
        self.assertTrue(bridge.release_belongs_to("Muslum 2018 1080p NF WEB-DL", ["Müslüm"]))
        self.assertTrue(bridge.release_belongs_to("Müslüm (2018) [TR] 1080p", ["Müslüm"]))
        self.assertTrue(bridge.release_belongs_to("Eşkıya 1996 1080p BluRay", ["Eşkıya"]))
        self.assertTrue(bridge.release_belongs_to("Kis Uykusu - Winter Sleep (2014) 1080p BluRay", ["Kış Uykusu"]))
        self.assertTrue(bridge.release_belongs_to("Kis Uykusu - Winter Sleep (2014) Yerli Film - 1080P H264", ["Kış Uykusu"]))
        self.assertTrue(bridge.release_belongs_to("Recep Ivedik 6 Yerli Film 1080p WEB-DL", ["Recep İvedik 6"]))
        self.assertFalse(bridge.release_belongs_to("Ataturk - Fabio L. Grassi [TURG] [Sesli Kitap] [AAC]", ["Atatürk"]))
        self.assertFalse(bridge.release_belongs_to("Ataturk - Fabio L. Grassi", ["Atatürk"]))
        self.assertFalse(bridge.release_belongs_to("Incir Receli 2011 Soundtrack [MP3]", ["İncir Reçeli"]))
        self.assertTrue(bridge.release_belongs_to(
            "Bir Zamanlar Anadolu'da - Once Upon a Time in Anatolia (2011) 720p", ["Bir Zamanlar Anadolu'da"]))
        self.assertTrue(bridge.release_belongs_to("The Matrix (Matix) 1999 2160p UHD", ["The Matrix"]))
        self.assertFalse(bridge.release_belongs_to("Muslum Gurses - Klasikleri 3 Album [MP3]", ["Müslüm"]))
        self.assertFalse(bridge.release_belongs_to("Sesli Sinema 1 - The Matrix [Podcast~M4A]", ["The Matrix"]))
        self.assertTrue(bridge.release_belongs_to("Ayla The Daughter of War 2017 1080p",
                                                  ["Ayla", "Ayla: The Daughter of War"]))

    def test_unrelated_releases_are_not_rewritten(self):
        xml = ('<?xml version="1.0"?><rss><channel>'
               '<item><title>This Is Muslum Gurses - Spotify [320 kbps]</title><guid>a</guid></item>'
               '<item><title>Muslum 2018 1080p NF WEB-DL</title><guid>b</guid></item>'
               '</channel></rss>').encode()
        bridge.title_cache._cache["muslum"] = {"titles": {"Müslüm", "Muslum"}, "updated": None}
        with patch.object(bridge, "fetch_torznab", return_value=xml), \
             patch.object(bridge, "fetch_jackett_json_as_torznab", return_value=None), \
             patch.object(bridge.title_cache, "get_search_titles", return_value=["Müslüm", "Muslum"]):
            body = self.client.get("/torznab/api?t=search&q=M%C3%BCsl%C3%BCm+2018&limit=21"
                                   "&apikey=bridge-test-key-1234567890").data.decode()
        self.assertIn("This Is Muslum Gurses - Spotify", body)
        self.assertNotIn("Müslüm 2018</title>", body)
        self.assertIn("Müslüm 2018 1080p", body)

    def test_verified_arr_title_uses_arr_parser(self):
        def fake_get(url, params=None, headers=None, timeout=None):
            hit = {"movie": {"id": 5}} if params["title"].startswith("iftarsoda") else {"movie": None}
            return Mock(ok=True, json=lambda: hit)
        with patch.object(bridge, "RADARR_URL", "http://radarr"), \
             patch.object(bridge, "RADARR_API_KEY", "k"), \
             patch.object(bridge.requests, "get", side_effect=fake_get) as get:
            self.assertEqual(bridge.verified_arr_title(
                "movie", 5, ["İftarlık Gazoz", "Iftarlik Gazoz", "iftarsoda"], 2016), "iftarsoda")
            calls = get.call_count
            bridge.verified_arr_title("movie", 5, ["İftarlık Gazoz"], 2016)
            self.assertEqual(get.call_count, calls)  # zweiter Aufruf aus dem Cache


if __name__ == "__main__":
    unittest.main()
