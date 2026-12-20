"""Stałe współdzielone przez moduły Go Meter."""
from datetime import timezone

APP_NAME = "Go Meter"
VERSION = "1.5.0-kai"

# Nazwy trzech okien limitów. Kolejność ma znaczenie na kartach i wykresach.
NAMES = {"rolling": "5 godzin", "weekly": "Tydzień", "monthly": "Miesiąc"}

API_HOST = "opencode.ai"
GO = "/inference/go/v1/usage"
BILLING = "/console/api/billing/status"
EXPORT = "/console/api/v2/usage/export?range="

# Wzorce modeli multimedialnych rozpoznawane po nazwie (bez prefiksu dostawcy).
IMAGES = (
    "seedream-*", "*nano-banana*", "gpt-image*", "grok-imagine-image*", "dall-e*",
    "imagen-*", "flux-*", "grok-imagine-video*", "veo-*", "seedance-*", "sora-*",
)
PINS = (
    "seedream-5.5", "gemini-nano-banana-3", "gemini-nano-banana-2.1",
    "grok-imagine-image-2.0", "gpt-image-2.5-sunburst", "grok-imagine-video-1.5-lite",
)

UTC = timezone.utc
