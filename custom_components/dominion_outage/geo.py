"""Pure geometry helpers: polyline decoding, point-in-polygon, quadkeys, house matching."""

from __future__ import annotations

import math
from typing import Any

Point = tuple[float, float]  # (lat, lon)


def decode_polyline(encoded: str, precision: int = 5) -> list[Point]:
    """Decode a Google-style encoded polyline into (lat, lon) pairs."""
    index = lat = lon = 0
    points: list[Point] = []
    factor = 10**precision
    while index < len(encoded):
        for axis in (0, 1):
            shift = result = 0
            while True:
                byte = ord(encoded[index]) - 63
                index += 1
                result |= (byte & 0x1F) << shift
                shift += 5
                if byte < 0x20:
                    break
            delta = ~(result >> 1) if result & 1 else result >> 1
            if axis == 0:
                lat += delta
            else:
                lon += delta
        points.append((lat / factor, lon / factor))
    return points


def point_in_ring(point: Point, ring: list[Point]) -> bool:
    """Ray-casting point-in-polygon test; ring is a list of (lat, lon)."""
    lat, lon = point
    inside = False
    n = len(ring)
    for i in range(n):
        lat1, lon1 = ring[i]
        lat2, lon2 = ring[(i + 1) % n]
        if (lat1 > lat) != (lat2 > lat) and lon < (lon2 - lon1) * (lat - lat1) / (
            lat2 - lat1
        ) + lon1:
            inside = not inside
    return inside


def haversine_m(a: Point, b: Point) -> float:
    """Great-circle distance in metres."""
    radius = 6_371_000.0
    phi1, phi2 = math.radians(a[0]), math.radians(b[0])
    dphi = phi2 - phi1
    dlmb = math.radians(b[1] - a[1])
    h = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlmb / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(h))


def quadkey(lat: float, lon: float, zoom: int) -> str:
    """Bing-style quadkey of the web-mercator tile containing (lat, lon)."""
    n = 2**zoom
    x = int((lon + 180.0) / 360.0 * n)
    y = int((1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * n)
    key = ""
    for i in range(zoom, 0, -1):
        mask = 1 << (i - 1)
        digit = (1 if x & mask else 0) + (2 if y & mask else 0)
        key += str(digit)
    return key


def _text(value: Any) -> str | None:
    """KUBRA localises strings as {"EN-US": ..., "orig": ...}."""
    if isinstance(value, dict):
        return value.get("EN-US") or value.get("orig")
    return value if isinstance(value, str) else None


def _count(value: Any) -> int | None:
    if isinstance(value, dict):
        value = value.get("val", value.get("max", value.get("min")))
    return int(value) if isinstance(value, (int, float)) else None


def match_house(
    features: list[dict[str, Any]], lat: float, lon: float, radius_m: float
) -> dict[str, Any] | None:
    """Return the outage that affects (lat, lon), or None.

    An outage with a polygon affects the house only if the polygon contains it.
    An outage that is only a point affects the house if it is within radius_m.
    Polygon matches win over point matches; ties go to the closest point.
    """
    house = (lat, lon)
    best: tuple[int, float, dict[str, Any]] | None = None
    for feature in features:
        geom = feature.get("geom") or {}
        rings = [decode_polyline(a) for a in geom.get("a") or []]
        points = [decode_polyline(p)[0] for p in geom.get("p") or [] if p]
        distance = min((haversine_m(house, p) for p in points), default=None)

        if rings:
            if not any(point_in_ring(house, r) for r in rings):
                continue
            rank, method = 0, "polygon"
        elif distance is not None and distance <= radius_m:
            rank, method = 1, "radius"
        else:
            continue

        desc = feature.get("desc") or {}
        sub = (desc.get("outages") or [{}])[0]
        etr = desc.get("etr") or sub.get("etr")
        outage = {
            "incident_id": desc.get("inc_id") or sub.get("inc_id"),
            "customers_affected": _count(desc.get("cust_a")),
            "crew_status": _text(desc.get("crew_status") or sub.get("crew_status")),
            "cause": _text(desc.get("cause") or sub.get("cause")),
            "etr": None if not etr or str(etr).startswith("ETR-") else etr,
            "etr_range": _text(desc.get("etrRange") or sub.get("etrRange")),
            "start_time": desc.get("start_time"),
            "distance_m": round(distance) if distance is not None else None,
            "method": method,
            "cluster": bool(desc.get("cluster")),
        }
        key = (rank, distance if distance is not None else 0.0)
        if best is None or key < best[:2]:
            best = (rank, key[1], outage)
    return best[2] if best else None
