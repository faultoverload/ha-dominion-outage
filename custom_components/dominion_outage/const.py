"""Constants for the Dominion Energy Outage Map integration."""

DOMAIN = "dominion_outage"

# Dominion Energy (Virginia / North Carolina) publishes its public outage map
# through KUBRA StormCenter. These ids come from the BOOTSTRAP_CONFIG block in
# https://outagemap.dominionenergy.com/ and are not secrets.
KUBRA_BASE = "https://kubra.io"
DEFAULT_INSTANCE_ID = "9c691bb6-767e-4532-b00e-286ac9adc223"
DEFAULT_VIEW_ID = "38b5394c-8bca-4dfd-ac59-b321615446bd"

CONF_AREA_ID = "area_id"
CONF_AREA_NAME = "area_name"
CONF_INSTANCE_ID = "instance_id"
CONF_VIEW_ID = "view_id"
CONF_RADIUS_M = "radius_m"

DEFAULT_AREA_ID = "BOUN|Southeastern Virginia|York|county"
DEFAULT_RADIUS_M = 150
SCAN_INTERVAL_SECONDS = 300

# Cluster-tile zoom range used by the StormCenter map.
MIN_ZOOM = 7
MAX_ZOOM = 14
