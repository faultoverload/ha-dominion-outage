"""Geometry and house-matching tests against a real captured cluster tile."""

import json
from pathlib import Path

from dominion_outage import geo

TILE = json.loads((Path(__file__).parent / "fixtures" / "cluster_tile_14.json").read_text())
FEATURES = TILE["file_data"]

# Synthetic points derived from the captured polygon (not anyone's address).
INSIDE = (37.18694, -76.50271000000001)
NORTH_OF_POLYGON = (37.20261, -76.50271000000001)
SINGLE_CUSTOMER_POINT = (37.18988, -76.49507)


def test_polyline_roundtrip_known_vector():
    # Reference vector from the polyline algorithm documentation.
    assert geo.decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@") == [
        (38.5, -120.2),
        (40.7, -120.95),
        (43.252, -126.453),
    ]


def test_quadkey_known_tile():
    # Bing Maps tile system documentation: tile X=3, Y=5 at level 3 is quadkey "213".
    import math

    lon = (3.5 / 8) * 360 - 180
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * 5.5 / 8))))
    assert geo.quadkey(lat, lon, 3) == "213"
    assert geo.quadkey(37.19, -76.5, 14).startswith(geo.quadkey(37.19, -76.5, 7))


def test_point_in_ring_square():
    ring = [(0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0)]
    assert geo.point_in_ring((0.5, 0.5), ring)
    assert not geo.point_in_ring((1.5, 0.5), ring)


def test_house_inside_polygon_matches():
    outage = geo.match_house(FEATURES, *INSIDE, radius_m=150)
    assert outage is not None
    assert outage["method"] == "polygon"
    assert outage["incident_id"] == "40027937"
    assert outage["customers_affected"] == 182
    assert outage["crew_status"] == "Awaiting Assignment"
    assert outage["cause"] == "Pending Investigation"
    assert outage["etr"] is None  # ETR-NULL is normalised away


def test_house_outside_polygon_does_not_match_even_if_polygon_is_near():
    assert geo.match_house(FEATURES, *NORTH_OF_POLYGON, radius_m=150) is None


def test_point_only_outage_uses_radius():
    lat, lon = SINGLE_CUSTOMER_POINT
    near = geo.match_house(FEATURES, lat + 0.0003, lon, radius_m=150)  # ~33 m away
    assert near is not None and near["method"] == "radius"
    assert near["incident_id"] == "40029358"
    assert geo.match_house(FEATURES, lat + 0.0003, lon, radius_m=10) is None


def test_polygon_beats_nearer_point():
    # INSIDE the polygon; a point outage must not outrank the containing area.
    outage = geo.match_house(FEATURES, *INSIDE, radius_m=5000)
    assert outage["method"] == "polygon"


def test_cluster_without_ids_still_reports_sub_outage():
    cluster = FEATURES[1]
    lat, lon = geo.decode_polyline(cluster["geom"]["p"][0])[0]
    outage = geo.match_house([cluster], lat, lon, radius_m=50)
    assert outage["cluster"] is True
    assert outage["incident_id"] == "40028722"
