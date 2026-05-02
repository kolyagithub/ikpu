import os

SIMILARITY_THRESHOLD = 0.5
LANGUAGES = ["ru", "uz_cyrl", "uz_latn"]
DEFAULT_LANG = "ru"

BASE_DIR = os.environ.get("IKPU_DATA_DIR", os.path.join(os.path.expanduser("~"), ".ikpu"))
DATA_DIR = os.path.join(BASE_DIR, "data")
CACHE_DIR = os.path.join(DATA_DIR, "cache")
ARCHIVE_DIR = os.path.join(DATA_DIR, "archive")

CRON_INTERVAL = 3600

API_BASE = "https://tasnif.soliq.uz/api/cls-api"
DASHBOARD_URL = f"{API_BASE}/info/mxik/dashboard-short-info"
EXCEL_URL = f"{API_BASE}/excel/get/category"
MXIK_HISTORY_URL = f"{API_BASE}/integration-mxik/get/history"

LANG_PACKAGE_NAME_MAP = {
    "ru": "nameRu",
    "uz_cyrl": "nameUz",
    "uz_latn": "nameLat",
}
