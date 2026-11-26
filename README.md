# Dominion Energy Outage Map for Home Assistant

A Home Assistant (HACS) integration that reads Dominion Energy's **public outage map** and tells
you two things: how bad the outage is in your county, and **whether an outage actually covers your
house**, with its customer count, crew status, cause and restoration estimate. No Dominion account
or login is needed.

It sits next to the account-based `dominion_energy` billing integration rather than inside it, so
HACS updates of that integration cannot overwrite it.

> Unofficial. It reads the same public JSON that https://outagemap.dominionenergy.com/ loads in
> your browser. If the map's format changes, entities go unavailable instead of reporting wrong numbers.

## Entities

### Your house (uses the Home Assistant home location)
| Entity | Meaning |
|---|---|
| `binary_sensor.*_outage_at_house` | On when an outage on the map covers your home location |
| House outage status | Crew status (e.g. `Awaiting Assignment`, `Crew Assigned`) or `No outage` |
| House outage customers affected | Customers in that outage |
| House outage estimated restoration | Timestamp, only when Dominion posts a parseable estimate |
| House outage restoration note | Dominion's own text (e.g. `Pending Investigation`) |
| House outage cause | Dominion's stated cause |
| House outage incident ID | Diagnostic |

How "covers your house" is decided: an outage drawn as an **area** counts only if the area contains
your home location. An outage drawn only as a **point** counts if it is within the match radius
(default 150 m, change it under the integration's *Configure* button). If the map lookup itself
fails, these entities become **unavailable**, never "no outage".

### Your county
Customers out, percent out, active outages, estimated restoration, `outage_in_area`, plus
diagnostics (customers served, system-wide totals, when the map was last generated).

## Install
1. HACS > three dots > Custom repositories > add this repository as an *Integration*.
2. Install **Dominion Energy Outage Map**, restart Home Assistant.
3. Settings > Devices & services > Add integration > *Dominion Energy Outage Map*, pick your county.

Set your real home location in Home Assistant (Settings > System > General); the house match uses it.

## How it works
1. `currentState` returns the path of the latest data snapshot and the StormCenter deployment id.
2. `configuration/<deployment id>` names the county report and the outage-cluster layer (discovered, not hard-coded).
3. The county report gives per-county totals.
4. For the house match it walks the map's cluster tiles from zoom 7 down to 14 over your location
   (about eight small requests) and tests the outages in the final tile. Polygons are decoded from
   Google-style encoded polylines.

Polled every 5 minutes. The snapshot path changes on every map update, which is why several requests are needed.

**Privacy:** your coordinates are not sent anywhere. Only the map tile that contains your location
is requested, so `kubra.io` can infer your location to about a 2 km tile, the same as when you open the
public outage map and zoom in.

## Development
```
uv venv && uv pip install -r requirements_test.txt
.venv/bin/python -m pytest -q
uvx ruff check custom_components tests
```
Tests run against a real captured cluster tile (`tests/fixtures/cluster_tile_14.json`) with
synthetic coordinates and need no Home Assistant install.

## Known limits
- The format of Dominion's restoration estimate once posted has not been observed; the integration
  assumes an ISO timestamp and always exposes Dominion's text in *restoration note*.
- Area outage polygons can lag a few minutes behind a real outage.
