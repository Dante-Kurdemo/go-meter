"""Stałe współdzielone przez moduły Go Meter."""
from datetime import timezone

APP_NAME = "Go Meter"
VERSION = "2.1.0-kai"

# Nazwy okien limitów dostawcy (gdy dostawca je udostępnia).
NAMES = {"rolling": "5 godzin", "weekly": "Tydzień", "monthly": "Miesiąc"}

# Domyślny host OpenCode Go (jeden z adapterów dostawców).
OPENCODE_HOST = "opencode.ai"
GO = "/inference/go/v1/usage"
BILLING = "/console/api/billing/status"
BILLING_EXPORT = "/console/api/v2/usage/export?range="
# Publiczne katalogi cen (bez klucza): katalog OpenCode i zapasowy models.dev.
OPENCODE_CATALOG = "https://models.opencode.ai/experimental/v2.0/api.json"
MODELS_DEV_CATALOG = "https://models.dev/api.json"

# Adapter GetVibeAPI.
GETVIBE_HOST = "getvibeapi.com"
GETVIBE_KEY_USAGE = "/api/key/usage"
GETVIBE_USAGE = "/v1/usage?group_by=day,model&period=30d"

UTC = timezone.utc
