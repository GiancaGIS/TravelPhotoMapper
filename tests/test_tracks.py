import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from travel_photo_mapper.models.photo import PhotoInfo
from travel_photo_mapper.services.track_service import Track
from travel_photo_mapper.services.photo_edits import PhotoEdits


GPX = """<gpx xmlns="http://www.topografix.com/GPX/1/1"><trk>
<trkseg>
<trkpt lat="45" lon="9"><ele>100</ele><time>2026-04-04T08:00:00Z</time></trkpt>
<trkpt lat="45.02" lon="9"><ele>125</ele><time>2026-04-04T10:02:00+02:00</time></trkpt>
</trkseg>
<trkseg>
<trkpt lat="46" lon="10"><ele>15</ele><time>2026-04-04T08:04:00Z</time></trkpt>
<trkpt lat="46.01" lon="10"><ele>5</ele><time>2026-04-04T08:14:00Z</time></trkpt>
</trkseg></trk></gpx>"""


class TrackTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "route.gpx"
        self.path.write_text(GPX)
        self.track = Track.read(self.path)

    def test_roundtrip_and_metrics_do_not_join_segments(self):
        restored = Track.restore(self.track.state())
        self.assertEqual(restored, self.track)
        self.assertEqual(restored.coordinates()[0][0], [45, 9])
        km, duration, ascent, descent = restored.metrics()
        self.assertAlmostEqual(km, 3.336, places=2)
        self.assertEqual((duration, ascent, descent), (720, 25, 10))

    def test_exif_only_with_offset_no_overwrites_gaps_or_segment_jumps(self):
        photos = [PhotoInfo(Path("test"), "test", datetime(2026, 4, 4, 10, m),
                            taken_at_source="exif") for m in (1, 3, 5, 14, 15, 1, 2)]
        photos[5].taken_at_source = "file_mtime"
        photos[6].latitude = photos[6].longitude = 0
        self.assertEqual(self.track.matches(photos, 0), {})
        found = self.track.matches(photos, 120)
        self.assertEqual(set(found), {0, 3})
        self.assertAlmostEqual(found[0][0], 45.01)
        self.assertAlmostEqual(found[0][1], 9)
        self.assertEqual(found[3], (46.01, 10))

    def test_malformed_tracks_do_not_produce_locations(self):
        for raw in ("<gpx/>", GPX.replace('lat="45"', 'lat="nan"'),
                    GPX.replace('lon="9"', 'lon="181"'), '<!DOCTYPE gpx>'+GPX):
            self.path.write_text(raw)
            with self.assertRaises(ValueError):
                Track.read(self.path)

    def test_local_edit_is_reversible_and_survives_relink(self):
        folder = self.path.parent
        original = PhotoInfo(folder / "a.jpg", "a.jpg", latitude=20, longitude=30, altitude=100)
        edits = PhotoEdits([original], folder)
        edits.update(0, favorite=True, gps=[0, 0], tags=["Lago"])
        self.assertTrue(edits.search(0, "lago", True))
        self.assertEqual(edits.photo(0).latitude, 0)
        self.assertIsNone(edits.photo(0).altitude)
        self.assertEqual(original.latitude, 20)
        moved = folder / "moved"
        other = PhotoEdits([PhotoInfo(moved / "a.jpg", "a.jpg")], moved, edits.entries)
        self.assertEqual(other.photo(0).longitude, 0)
        edits.update(0, gps=None)
        self.assertEqual(edits.photo(0), original)
