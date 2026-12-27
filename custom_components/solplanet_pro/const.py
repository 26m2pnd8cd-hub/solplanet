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

# ProCloud web portal (optional smart meter support, v1.1.0)
PROCLOUD_BASE_URL = "https://pro-cloud.solplanet.net"
EP_PROCLOUD_LOGIN = "/api/user/login"
EP_PROCLOUD_METER_LIST = "/api/plant/meterListV2"

CONF_PROCLOUD_EMAIL = "procloud_email"
CONF_PROCLOUD_PASSWORD = "procloud_password"
CONF_PROCLOUD_PLANT_ID = "procloud_plant_id"
PROCLOUD_CONF_KEYS = (CONF_PROCLOUD_EMAIL, CONF_PROCLOUD_PASSWORD, CONF_PROCLOUD_PLANT_ID)

METER_MANUFACTURER = "Solplanet / CHINT"
