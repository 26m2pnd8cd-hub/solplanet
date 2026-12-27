"""Constants for the Solplanet Pro Cloud integration."""

from __future__ import annotations

DOMAIN = "solplanet_pro"

API_BASE_URL = "https://eu-api-genergal.aisweicloud.com"
EP_PLANT_OVERVIEW = "/pro/getPlantOverviewPro"
EP_DEVICE_LIST = "/pro/getDeviceListPro"
EP_LAST_TS_DATA = "/pro/getLastTsDataPro"

CONF_APP_KEY = "app_key"
CONF_APP_SECRET = "app_secret"
CONF_TOKEN = "token"
CONF_PLANT_API_KEY = "plant_api_key"
CONF_PLANT_NAME = "plant_name"
CONF_SCAN_INTERVAL = "scan_interval"

DEFAULT_PLANT_NAME = "Solplanet"
DEFAULT_SCAN_INTERVAL = 60
MIN_SCAN_INTERVAL = 30
MAX_SCAN_INTERVAL = 300

REQUEST_TIMEOUT = 20

MANUFACTURER = "Solplanet"
