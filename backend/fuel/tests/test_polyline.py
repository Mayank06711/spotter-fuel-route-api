"""Polyline codec tests, anchored to Google's published example."""

from __future__ import annotations

from django.test import SimpleTestCase

from fuel.domain import polyline

# From Google's Encoded Polyline Algorithm Format documentation.
GOOGLE_POINTS = [(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)]
GOOGLE_ENCODED = "_p~iF~ps|U_ulLnnqC_mqNvxq`@"


class PolylineTests(SimpleTestCase):
    def test_encodes_googles_reference_example(self) -> None:
        self.assertEqual(polyline.encode(GOOGLE_POINTS), GOOGLE_ENCODED)

    def test_decodes_googles_reference_example(self) -> None:
        decoded = polyline.decode(GOOGLE_ENCODED)
        for (got_lat, got_lon), (want_lat, want_lon) in zip(decoded, GOOGLE_POINTS):
            self.assertAlmostEqual(got_lat, want_lat, places=5)
            self.assertAlmostEqual(got_lon, want_lon, places=5)

    def test_round_trips_at_precision_six(self) -> None:
        points = [(32.776271, -96.796856), (41.875562, -87.624421)]
        decoded = polyline.decode(polyline.encode(points, 6), 6)
        for (got_lat, got_lon), (want_lat, want_lon) in zip(decoded, points):
            self.assertAlmostEqual(got_lat, want_lat, places=6)
            self.assertAlmostEqual(got_lon, want_lon, places=6)

    def test_empty_input_is_not_an_error(self) -> None:
        self.assertEqual(polyline.decode(""), [])
        self.assertEqual(polyline.encode([]), "")
