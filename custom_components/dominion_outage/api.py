"""Minimal client for the public KUBRA StormCenter feed used by Dominion Energy."""

from __future__ import annotations

import logging
from typing import Any

import aiohttp

from .const import KUBRA_BASE, MAX_ZOOM, MIN_ZOOM
from .geo import match_house, quadkey

_LOGGER = logging.getLogger(__name__)
_TIMEOUT = aiohttp.ClientTimeout(total=30)


class KubraError(Exception):
    """Raised when the outage feed cannot be read or parsed."""


def _num(value: Any) -> int | None:
    """KUBRA wraps counts as {"val": n}; tiny counts can be {"min": a, "max": b}."""
    if isinstance(value, dict):
        for key in ("val", "max", "min"):
            if isinstance(value.get(key), (int, float)):
                return int(value[key])
        return None
    if isinstance(value, (int, float)):
        return int(value)
    return None


def _pct(value: Any) -> float | None:
    if isinstance(value, dict):
        value = value.get("val")
    return float(value) if isinstance(value, (int, float)) else None


def flatten_areas(report: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Return {areaId: normalised area dict} for every leaf (county) in the report."""
    out: dict[str, dict[str, Any]] = {}

    def walk(nodes: list[dict[str, Any]], parent: str | None) -> None:
        for node in nodes or []:
            children = node.get("areas") or []
            if children:
                walk(children, node.get("name"))
                continue
            area_id = node.get("areaId") or f"{parent}|{node.get('name')}"
            out[area_id] = {
                "area_id": area_id,
                "name": node.get("name"),
                "region": node.get("geopolitical") or parent,
                "customers_out": _num(node.get("cust_a")) or 0,
                "customers_served": _num(node.get("cust_s")),
                "percent_out": _pct(node.get("percent_cust_a")),
                "outages": node.get("n_out"),
                "etr": node.get("etr"),
                "etr_confidence": node.get("etr_confidence"),
            }

    walk(report.get("file_data", {}).get("areas", []), None)
    return out


class KubraOutageClient:
    """Reads the public outage map JSON for a StormCenter instance/view."""

    def __init__(self, session: aiohttp.ClientSession, instance_id: str, view_id: str) -> None:
        self._session = session
        self._instance = instance_id
        self._view = view_id
        self._deployment_id: str | None = None
        self._report_source: str | None = None
        self._cluster_layer: str | None = None

    async def _get_json(self, url: str, *, missing_ok: bool = False) -> dict[str, Any] | None:
        try:
            async with self._session.get(url, timeout=_TIMEOUT) as resp:
                if resp.status == 404 and missing_ok:
                    return None
                if resp.status != 200:
                    raise KubraError(f"HTTP {resp.status} from {url}")
                return await resp.json(content_type=None)
        except (TimeoutError, aiohttp.ClientError, ValueError) as err:
            raise KubraError(f"Request failed for {url}: {err}") from err

    def _api(self, tail: str) -> str:
        return (
            f"{KUBRA_BASE}/stormcenter/api/v1/stormcenters/{self._instance}"
            f"/views/{self._view}/{tail}"
        )

    async def _discover(self, deployment_id: str) -> None:
        """Find the county report path and the outage-cluster layer from the config."""
        conf = await self._get_json(self._api(f"configuration/{deployment_id}?preview=false"))
        try:
            reports = conf["config"]["reports"]["data"]["interval_generation_data"]
            self._report_source = reports[0]["source"]
            layers = conf["config"]["layers"]["data"]["interval_generation_data"]
            self._cluster_layer = next(
                layer["id"] for layer in layers if layer["type"].startswith("CLUSTER_LAYER")
            )
        except (KeyError, IndexError, TypeError, StopIteration) as err:
            raise KubraError("No report/cluster layer in StormCenter config") from err
        self._deployment_id = deployment_id

    async def _house_outage(
        self, state: dict[str, Any], lat: float, lon: float, radius_m: float
    ) -> dict[str, Any] | None:
        """Walk the cluster tiles over (lat, lon) and return the outage that affects it."""
        template = (
            f"{KUBRA_BASE}/{state['data']['cluster_interval_generation_data']}"
            f"/public/{self._cluster_layer}/{{quadkey}}.json"
        )
        features: list[dict[str, Any]] = []
        for zoom in range(MIN_ZOOM, MAX_ZOOM + 1):
            key = quadkey(lat, lon, zoom)
            tile = await self._get_json(
                template.replace("{qkh}", key[-3:][::-1]).replace("{quadkey}", key),
                missing_ok=True,
            )
            if tile is None:  # 404 = no outages in this tile
                return None
            features = tile.get("file_data") or []
            if zoom == MAX_ZOOM or not any((f.get("desc") or {}).get("cluster") for f in features):
                break
        return match_house(features, lat, lon, radius_m)

    async def async_fetch(
        self, lat: float | None = None, lon: float | None = None, radius_m: float = 150
    ) -> dict[str, Any]:
        """Return county data plus (when lat/lon are given) the outage at that location."""
        state = await self._get_json(self._api("currentState?preview=false"))
        try:
            data_path = state["data"]["interval_generation_data"]
            deployment_id = state["stormcenterDeploymentId"]
        except KeyError as err:
            raise KubraError(f"Unexpected currentState shape: missing {err}") from err

        if deployment_id != self._deployment_id or not self._report_source:
            await self._discover(deployment_id)

        report = await self._get_json(f"{KUBRA_BASE}/{data_path}/{self._report_source}")
        summary: dict[str, Any] = {}
        try:
            summary = (
                await self._get_json(f"{KUBRA_BASE}/{data_path}/public/summary-1/data.json") or {}
            )
        except KubraError as err:  # summary is nice-to-have only
            _LOGGER.debug("Summary fetch failed: %s", err)

        house_ok = False
        house: dict[str, Any] | None = None
        if lat is not None and lon is not None:
            try:
                house = await self._house_outage(state, lat, lon, radius_m)
                house_ok = True
            except KubraError as err:  # keep county data even if tiles fail
                _LOGGER.warning("House-level outage lookup failed: %s", err)

        totals = report.get("file_data", {}).get("totals", {}) or {}
        generated = (summary.get("summaryFileData") or {}).get("date_generated")
        return {
            "generated": generated,
            "areas": flatten_areas(report),
            "totals": {
                "customers_out": _num(totals.get("cust_a")),
                "customers_served": _num(totals.get("cust_s")),
                "percent_out": _pct(totals.get("percent_cust_a")),
                "outages": totals.get("n_out"),
            },
            "house_ok": house_ok,
            "house": house,
        }
