"""Client tests with a fake aiohttp session (no network)."""

import asyncio
import json
from pathlib import Path

from dominion_outage import api, geo

FIX = Path(__file__).parent / "fixtures"
TILE = json.loads((FIX / "cluster_tile_14.json").read_text())

REPORT = {
    "file_data": {
        "totals": {
            "cust_a": {"val": 10},
            "cust_s": 100,
            "percent_cust_a": {"val": 10.0},
            "n_out": 3,
        },
        "areas": [
            {
                "key": "geopolitical",
                "name": "Southeastern Virginia",
                "areas": [
                    {
                        "key": "county",
                        "name": "York",
                        "cust_a": {"val": 7},
                        "cust_s": 70,
                        "percent_cust_a": {"val": 10.0},
                        "etr": "ETR-NULL",
                        "etr_confidence": None,
                        "areaId": "BOUN|Southeastern Virginia|York|county",
                        "n_out": 2,
                        "geopolitical": "Southeastern Virginia",
                    }
                ],
            }
        ],
    }
}


class FakeResp:
    def __init__(self, status, body):
        self.status, self._body = status, body

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def json(self, content_type=None):
        return self._body


class FakeSession:
    """Serves the StormCenter endpoints; cluster tiles come from a dict keyed by zoom."""

    def __init__(self, tiles):
        self.tiles, self.urls = tiles, []

    def get(self, url, timeout=None):
        self.urls.append(url)
        if "currentState" in url:
            return FakeResp(
                200,
                {
                    "stormcenterDeploymentId": "dep1",
                    "data": {
                        "interval_generation_data": "data/abc",
                        "cluster_interval_generation_data": "cluster-data/{qkh}/set/abc",
                    },
                },
            )
        if "/configuration/" in url:
            return FakeResp(
                200,
                {
                    "config": {
                        "reports": {
                            "data": {
                                "interval_generation_data": [
                                    {"source": "public/reports/r_report.json"}
                                ]
                            }
                        },
                        "layers": {
                            "data": {
                                "interval_generation_data": [
                                    {"id": "thematic-1", "type": "THEMATIC_LAYER_V2"},
                                    {"id": "cluster-1", "type": "CLUSTER_LAYER_V2"},
                                ]
                            }
                        },
                    }
                },
            )
        if url.endswith("r_report.json"):
            return FakeResp(200, REPORT)
        if url.endswith("summary-1/data.json"):
            return FakeResp(200, {"summaryFileData": {"date_generated": "2026-11-26T18:00:00Z"}})
        if "/public/cluster-1/" in url:
            key = url.rsplit("/", 1)[1].removesuffix(".json")
            tile = self.tiles.get(len(key))
            return FakeResp(404, None) if tile is None else FakeResp(200, tile)
        return FakeResp(500, None)


def _client(tiles):
    return api.KubraOutageClient(FakeSession(tiles), "i", "v"), None


def test_flatten_areas_finds_county():
    areas = api.flatten_areas(REPORT)
    assert areas["BOUN|Southeastern Virginia|York|county"]["customers_out"] == 7


def test_fetch_descends_zoom_levels_and_matches_house():
    cluster_only = {
        "file_data": [{"id": "x", "desc": {"cluster": True, "n_out": 9}, "geom": {"p": ["??"]}}]
    }
    tiles = {z: cluster_only for z in range(7, 14)}
    tiles[14] = TILE
    session = FakeSession(tiles)
    client = api.KubraOutageClient(session, "i", "v")
    poly = geo.decode_polyline(TILE["file_data"][0]["geom"]["a"][0])
    lat, lon = next(
        (la, lo)
        for la, lo in (((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a in poly for b in poly)
        if geo.point_in_ring((la, lo), poly)
    )
    # The fake tiles ignore the real quadkey for z<14; make the z=14 tile match.
    data = asyncio.run(client.async_fetch(lat, lon, 150))
    assert data["house_ok"] is True
    assert data["house"]["incident_id"] == "40027937"
    assert data["totals"]["customers_out"] == 10
    assert data["generated"] == "2026-11-26T18:00:00Z"
    zooms = [
        len(u.rsplit("/", 1)[1].removesuffix(".json"))
        for u in session.urls
        if "/public/cluster-1/" in u
    ]
    assert zooms == list(range(7, 15))


def test_missing_tile_means_no_outage_not_error():
    client = api.KubraOutageClient(FakeSession({}), "i", "v")
    data = asyncio.run(client.async_fetch(37.19, -76.5, 150))
    assert data["house_ok"] is True and data["house"] is None


def test_house_lookup_failure_keeps_county_data_and_flags_not_ok():
    class Broken(FakeSession):
        def get(self, url, timeout=None):
            if "/public/cluster-1/" in url:
                return FakeResp(500, None)
            return super().get(url, timeout)

    client = api.KubraOutageClient(Broken({}), "i", "v")
    data = asyncio.run(client.async_fetch(37.19, -76.5, 150))
    assert data["house_ok"] is False and data["house"] is None
    assert data["areas"]  # county data still present
