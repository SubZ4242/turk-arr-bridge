import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import bridge  # noqa: E402


def _episode_map():
    episodes = [{"seasonNumber": 1, "episodeNumber": n, "airDate": f"2021-09-{n:02d}"} for n in range(1, 11)]
    episodes += [{"seasonNumber": 2, "episodeNumber": n, "airDate": ""} for n in range(1, 11)]
    return bridge._build_episode_map(episodes)


def _single_season_map():
    return bridge._build_episode_map([{"seasonNumber": 1, "episodeNumber": n} for n in range(1, 9)])


class LanguageTagTests(unittest.TestCase):
    def test_turkish_audio_markers_get_tag_before_quality(self):
        tag = bridge.add_turkish_language_tag
        self.assertEqual(tag("Ayla (2017) 1080p NF WEB-DL [TR-EN] DDP5.1 H264-TURG"),
                         "Ayla (2017) TURKISH 1080p NF WEB-DL [TR-EN] DDP5.1 H264-TURG")
        self.assertEqual(tag("Exodus Gods and Kings (2014) 1080p DUAL [TR-EN] BluRay DD5.1 x264-TT"),
                         "Exodus Gods and Kings (2014) TURKISH 1080p DUAL [TR-EN] BluRay DD5.1 x264-TT")
        self.assertIn("TURKISH 1080p", tag("Matrix 1999 Turkce Dublaj 1080p BluRay"))
        self.assertIn("TURKISH 1080p", tag("Kurtlar Vadisi Filistin (2011) TR 1080p AMZN Web-DL"))
        self.assertIn("TURKISH 1080p", tag("Yargi S03E10 1080p WEB-DL [TR] AAC H264"))

    def test_subtitle_only_and_untagged_releases_stay(self):
        tag = bridge.add_turkish_language_tag
        for title in ("The Matrix Resurrections (2021) 1080p BluRay [EN-TRSubs] DD+7.1 x264-TURG",
                      "Afterschool (2008) - 1080p MUBI Web-DL (EN-TR Sub) AAC H.264 - TURG",
                      "Film (2010) 1080p Türkçe Altyazılı BluRay",
                      "Ayla 2017 1080p NF WEB-DL DDP5.1 H264-TURG",
                      "Film 2014 TURKISH 1080p WEB-DL [TR]",
                      "Tron Legacy 2010 1080p BluRay"):
            self.assertEqual(tag(title), title)

    def test_dub_with_subs_is_still_turkish(self):
        self.assertIn("TURKISH", bridge.add_turkish_language_tag("Film (2010) 1080p Türkçe Dublaj + TR Sub"))


class SequelGuardTests(unittest.TestCase):
    def test_numbered_sequels_are_other_parts(self):
        titles = ["Yol Arkadaşım", "Yol Arkadasim"]
        self.assertTrue(bridge.is_other_part("Yol Arkadasim 2 (2018) 1080p AMZN Web-DL", titles))
        self.assertTrue(bridge.is_other_part("Recep Ivedik III 2010 1080p", ["Recep İvedik"]))
        self.assertFalse(bridge.is_other_part("Yol Arkadasim (2017) 1080p", titles))
        self.assertFalse(bridge.is_other_part("Kutsal Damacana 1 (2007) 1080p", ["Kutsal Damacana"]))
        self.assertFalse(bridge.is_other_part("Yol Arkadasim 1080p NF WEB-DL", titles))
        # Der laengste Titel zaehlt: die Fortsetzung selbst ist kein "anderer Teil".
        self.assertFalse(bridge.is_other_part("Hukumet Kadin 2 (2013) 1080p", ["Hükümet Kadın", "Hukumet Kadin 2"]))

    def test_year_alignment_skips_sequels(self):
        xml = (b'<?xml version="1.0" encoding="UTF-8"?><rss><channel>'
               b'<item><title>Yol Arkadasim 2 (2018) 1080p NF WEB-DL</title><guid>a</guid></item>'
               b'</channel></rss>')
        out = bridge.align_movie_release_years(xml, "Yol Arkadasim 2017", ["Yol Arkadasim"])
        self.assertIn(b"(2018)", out)


class RewriteHelperTests(unittest.TestCase):
    def test_build_rewritten_title_keeps_meta(self):
        build = bridge.build_rewritten_title
        self.assertEqual(build("Sut Kardesler (1976) 1080p WEB-DL", "Süt Kardeşler", "Süt Kardeşler 1976"),
                         "Süt Kardeşler (1976) 1080p WEB-DL")
        self.assertEqual(build("Yargi S03E10 1080p WEB-DL", "Family Secrets", "Family Secrets"),
                         "Family Secrets S03E10 1080p WEB-DL")
        self.assertEqual(build("Masum 2. Sezon 1080p", "Innocent", "Innocent"), "Innocent S02 1080p")
        self.assertEqual(build("Ayla 1080p WEB-DL", "Ayla: The Daughter of War", "Ayla 2017"),
                         "Ayla: The Daughter of War 2017 1080p WEB-DL")

    def test_quality_token_only_as_whole_word(self):
        self.assertEqual(bridge.build_rewritten_title("Matrix REMUX 1080p", "Matrix", "Matrix 1999"),
                         "Matrix 1999 REMUX 1080p")

    def test_movie_collections_are_detected(self):
        for title in ("Matrix - The Ultimate Collection BR REMUX-d3g",
                      "The Matrix Trilogy (1999-2003) 1080p DUAL [TR-EN] BluRay",
                      "The Matrix (1999-2021) BOXSET 1080p DUAL BluRay",
                      "Cakallarla Dans I-II-III-IV-V 1080p NF WEB-DL",
                      "Yol Arkadasim 1-2 (2017-2018) 1080p NF WEB-DL"):
            self.assertTrue(bridge.MULTI_MOVIE_RE.search(title), title)
        for title in ("Matrix 1999 1080p BluRay DTS x264", "Ayla (2017) 1080p DDP5.1 H.264-TURG",
                      "Hababam Sinifi 1975 2160p WEB-DL OPUS2 0 VP9", "Film (2010) AAC2.0 - 1080p"):
            self.assertFalse(bridge.MULTI_MOVIE_RE.search(title), title)

    def test_single_season_pack(self):
        emap = _single_season_map()
        self.assertEqual(bridge.single_season_pack_title("Sahsiyet (2018) 1080p WEB-DL AAC H264", emap, 2018),
                         "Sahsiyet (2018) S01 1080p WEB-DL AAC H264")
        # Gleichnamiger Film aus einem anderen Jahr bzw. Serienjahr unbekannt
        self.assertIsNone(bridge.single_season_pack_title("Persona (1966) 1080p BluRay", emap, 2018))
        self.assertIsNone(bridge.single_season_pack_title("Sahsiyet (2018) 1080p WEB-DL", emap))
        self.assertEqual(bridge.single_season_pack_title("Sahsiyet Tum Bolumler 1080p WEB-DL", emap),
                         "Sahsiyet Tum Bolumler S01 1080p WEB-DL")
        for title in ("Sahsiyet S01E03 1080p", "Sahsiyet 3.Blm 1080p", "Sahsiyet S02 1080p",
                      "Sahsiyet 1-8 1080p", "Sahsiyet (2018.04.12) 1080p"):
            self.assertIsNone(bridge.single_season_pack_title(title, emap), title)
        # Mehrere Staffeln: kein Raten.
        self.assertIsNone(bridge.single_season_pack_title("Yargi (2021) 1080p", _episode_map()))

    def test_absolute_numbers(self):
        emap = _episode_map()
        self.assertEqual(bridge.absolute_numbers_for(emap, 2, 3), [13])
        self.assertEqual(bridge.absolute_numbers_for(emap, 1, 5), [5])
        self.assertEqual(bridge.absolute_numbers_for(None, 1, 1), [])


class RssTests(unittest.TestCase):
    def setUp(self):
        self.cache = bridge.TitleCache()
        self.cache.add_mapping("Family Secrets (2021)", ["Yargi"], "Yargı", series_id=7)
        self.cache.add_mapping("Kurtlar Vadisi", [], "Kurtlar Vadisi", series_id=9)
        self.cache.add_mapping("Kutsal Damacana", [], "Kutsal Damacana", movie_id=271,
                               movie_meta={"year": 2007})
        self.cache.add_mapping("Kutsal Damacana: Dracoola", [], "", movie_id=113,
                               movie_meta={"year": 2011})
        self.cache.add_mapping("Ayla: The Daughter of War", ["Ayla"], "Ayla", movie_id=5,
                               movie_meta={"year": 2017})
        self.cache.add_mapping("Yol Arkadaşım", [], "", movie_id=6, movie_meta={"year": 2017})
        self.cache.mark_refreshed()
        self.patches = [
            patch.object(bridge, "title_cache", self.cache),
            patch.object(bridge, "get_episode_map", lambda series_id: _episode_map()),
            patch.object(bridge, "verified_arr_title", lambda kind, arr_id, cands, year=None: cands[0]),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def match(self, title, kinds=("series", "movie")):
        entry = bridge.match_library_release(title, set(kinds))
        return (entry["kind"], entry["id"]) if entry else None

    def test_matching(self):
        self.assertEqual(self.match("Yargi 12.Blm (2021.09.12) 1080p WEB-DL"), ("series", 7))
        self.assertEqual(self.match("Kurtlar Vadisi 12. Bölüm 720p"), ("series", 9))
        self.assertIsNone(self.match("Kurtlar Vadisi Pusu 12. Bölüm 720p"))
        self.assertEqual(self.match("Kutsal Damacana (2007) 1080p AMZN Web-DL"), ("movie", 271))
        self.assertEqual(self.match("Kutsal Damacana Dracoola (2011) 1080p"), ("movie", 113))
        self.assertEqual(self.match("Ayla (2017) 1080p NF WEB-DL"), ("movie", 5))
        # Anderes Jahr = anderer Film, Fortsetzung = anderer Teil, Fremdes bleibt fremd
        self.assertIsNone(self.match("Ayla (1995) 1080p"))
        self.assertIsNone(self.match("Yol Arkadasim 2 (2018) 1080p"))
        self.assertIsNone(self.match("Ayla Vuslat (2021) 1080p"))
        self.assertIsNone(self.match("Muslum Gurses Discografi mp3"))
        self.assertIsNone(self.match("Ayla Trilogy (2017-2020) 1080p"))
        # Sonarr-RSS sieht nur Serien
        self.assertIsNone(self.match("Ayla (2017) 1080p", ("series",)))

    def test_sequel_from_mixed_search_variants_is_not_rewritten_to_part_one(self):
        # Die Suchvarianten von Teil 1 enthielten die Titel von Teil 2; ohne
        # Bibliotheks-Abgleich wurde "Organize isler 2-Sazan Sarmali" zu Teil 1.
        self.cache.add_mapping("Krumme Dinger am Bosporus", ["Organize Isler"], "Organize İşler",
                               movie_id=801, movie_meta={"year": 2005})
        self.cache.add_mapping("Pénzcsapda", ["Organize Isler 2 Sazan Sarmali"],
                               "Organize İşler: Sazan Sarmalı", movie_id=879, movie_meta={"year": 2019})
        release = "Organize isler 2-Sazan Sarmali 1080P NF WEB-DL H264 DD 5.1 TURG"
        self.assertTrue(bridge.belongs_to_other_library_movie(release, arr_id=801))
        self.assertFalse(bridge.belongs_to_other_library_movie(release, arr_id=879))
        self.assertFalse(bridge.belongs_to_other_library_movie(
            "Organize Isler (2005) 1080p WEB-DL", arr_id=801))
        # Jahres-Angleichung: Teil 2 ist nicht "Teil 1 mit falschem Jahr"
        self.cache.add_mapping("Eyyvah Eyvah", [], "", movie_id=160, movie_meta={"year": 2010})
        self.cache.add_mapping("Eyyvah Eyvah 2", [], "", movie_id=157, movie_meta={"year": 2011})
        xml = ('<rss><channel><item><title>Eyyvah Eyvah 2 2011 1080p NF WEB-DL</title></item>'
               '<item><title>Eyyvah Eyvah 2009 1080p NF WEB-DL</title></item></channel></rss>').encode()
        out = bridge.align_movie_release_years(
            xml, "Eyyvah Eyvah 2010", ["Eyyvah Eyvah", "Eyyvah Eyvah 2"]).decode()
        self.assertIn("Eyyvah Eyvah 2 2011", out)
        self.assertIn("Eyyvah Eyvah 2010 1080p", out)

    def test_rss_feed_is_rewritten(self):
        xml = ('<?xml version="1.0" encoding="UTF-8"?><rss><channel>'
               '<item><title>Yargi 12.Blm (2021.09.05) 1080p WEB-DL AAC2.0 H.264-TURG</title><guid>a</guid></item>'
               '<item><title>Yargi SO2 BL 3 720p WEB-DL</title><guid>b</guid></item>'
               '<item><title>Ayla (2017) 1080p NF WEB-DL [TR-EN] DDP5.1</title><guid>c</guid></item>'
               '<item><title>Tamamen Baska Dizi 5.Blm 1080p</title><guid>d</guid></item>'
               '</channel></rss>').encode()
        out = bridge.rewrite_rss_feed(xml, "search").decode()
        # Das Ausstrahlungsdatum hat Vorrang vor der fortlaufenden Nummer.
        self.assertIn("Family Secrets (2021) S01E05 (2021.09.05) 1080p WEB-DL", out)
        self.assertIn("Family Secrets (2021) S02E03 720p WEB-DL", out)
        self.assertIn("Ayla: The Daughter of War (2017) TURKISH 1080p NF WEB-DL [TR-EN]", out)
        self.assertIn("Tamamen Baska Dizi 5.Blm 1080p", out)

    def test_rss_series_without_episode_stays_unless_single_season_pack(self):
        self.cache.add_mapping("Persona", ["Sahsiyet"], "Şahsiyet", series_id=11, year=2018)
        self.cache.add_mapping("The Choice (2020)", ["Babil"], "Babil", series_id=12)
        single = {11: _single_season_map()}
        with patch.object(bridge, "get_episode_map", lambda sid: single.get(sid, _episode_map())):
            rewrite = lambda t: bridge.rewrite_library_release(t, bridge.match_library_release(t, {"series"}))
            self.assertEqual(rewrite("Sahsiyet 2018 1080p WEB-DL AAC H.264 TURG"),
                             "Persona 2018 S01 1080p WEB-DL AAC H.264 TURG")
            self.assertEqual(rewrite("Babil - Babylon (2022) 1080p WEB-DL [TR-EN]"),
                             "Babil - Babylon (2022) 1080p WEB-DL [TR-EN]")
            self.assertEqual(rewrite("Yargi Butun Bolumler"), "Yargi Butun Bolumler")
            self.assertEqual(rewrite("Sahsiyet (1966) 1080p BluRay"), "Sahsiyet (1966) 1080p BluRay")

    def test_tracker_typo_without_e(self):
        self.assertEqual(bridge.clean_tracker_episode_tokens("Leyla ile Mecnun S0108 1080p"),
                         "Leyla ile Mecnun S01E08 1080p")
        self.assertEqual(bridge.clean_tracker_episode_tokens("Film S2016 1080p"), "Film S2016 1080p")

    def test_rss_passthrough_hook(self):
        class Upstream:
            ok = True
            status_code = 200
            headers = {"Content-Type": "application/rss+xml"}
            content = ('<?xml version="1.0" encoding="UTF-8"?><rss><channel>'
                       '<item><title>Yargi 12.Blm 1080p WEB-DL</title><guid>a</guid></item>'
                       '</channel></rss>').encode()
        with patch.object(bridge, "_api_request_authorized", return_value=True), \
                patch.object(bridge.requests, "get", return_value=Upstream()):
            response = bridge.app.test_client().get("/torznab/api?t=tvsearch&cat=5000")
        self.assertIn(b"Family Secrets (2021) S02E02 1080p WEB-DL", response.data)


if __name__ == "__main__":
    unittest.main()
