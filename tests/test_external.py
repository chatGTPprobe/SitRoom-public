"""
External API connectivity tests for the Persian Gulf Situation Room.

All tests in this module are marked @pytest.mark.slow and are skipped by
default unless you pass `-m slow` on the pytest command line, e.g.:

    python3 -m pytest tests/test_external.py -m slow -v

These tests make real outbound HTTP requests — they will fail in environments
with no internet access.
"""
import sys
import os
from unittest.mock import patch

import pytest
import requests

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

with patch('app._startup', return_value=None):
    import app as _app

# Mark all tests in this module as slow.
pytestmark = pytest.mark.slow

TIMEOUT = 15  # seconds per request


# ──────────────────────────────────────────────
# USGS Earthquake API
# ──────────────────────────────────────────────

class TestUsgsApi:
    """Live connectivity tests for the USGS FDSN earthquake service."""

    def test_usgs_api_reachable(self):
        """USGS fdsnws endpoint must return HTTP 200."""
        from datetime import datetime, timezone, timedelta
        start = (datetime.now(timezone.utc) - timedelta(hours=24)).strftime('%Y-%m-%dT%H:%M:%S')
        url = (
            f"https://earthquake.usgs.gov/fdsnws/event/1/query"
            f"?format=geojson&starttime={start}&minmagnitude=3.0"
            f"&maxdepth=10&orderby=time&limit=5"
        )
        r = requests.get(url, timeout=TIMEOUT, headers={'User-Agent': 'SitRoom-test/1.0'})
        assert r.status_code == 200

    def test_usgs_returns_geojson(self):
        """USGS response must be valid GeoJSON with a 'features' array."""
        from datetime import datetime, timezone, timedelta
        start = (datetime.now(timezone.utc) - timedelta(hours=24)).strftime('%Y-%m-%dT%H:%M:%S')
        url = (
            f"https://earthquake.usgs.gov/fdsnws/event/1/query"
            f"?format=geojson&starttime={start}&minmagnitude=3.0"
            f"&maxdepth=10&orderby=time&limit=5"
        )
        r = requests.get(url, timeout=TIMEOUT, headers={'User-Agent': 'SitRoom-test/1.0'})
        data = r.json()
        assert 'features' in data
        assert isinstance(data['features'], list)

    def test_usgs_feature_has_geometry_and_properties(self):
        """Each returned feature must have 'geometry' and 'properties' keys."""
        from datetime import datetime, timezone, timedelta
        start = (datetime.now(timezone.utc) - timedelta(hours=24)).strftime('%Y-%m-%dT%H:%M:%S')
        url = (
            f"https://earthquake.usgs.gov/fdsnws/event/1/query"
            f"?format=geojson&starttime={start}&minmagnitude=3.0"
            f"&maxdepth=10&orderby=time&limit=3"
        )
        r = requests.get(url, timeout=TIMEOUT, headers={'User-Agent': 'SitRoom-test/1.0'})
        features = r.json().get('features', [])
        if not features:
            pytest.skip("No M3.0+ shallow earthquakes in the past 24 hours — skip structural test")
        for feat in features:
            assert 'geometry' in feat
            assert 'properties' in feat


# ──────────────────────────────────────────────
# Esri World Imagery
# ──────────────────────────────────────────────

class TestEsriImagery:
    """Live connectivity tests for the Esri World Imagery tile export service."""

    def test_esri_export_returns_200(self):
        """Esri export endpoint must return 200 for a known valid bbox."""
        # Small bbox over Bandar Abbas (Hormuz strait) — always has imagery
        url = (
            "https://services.arcgisonline.com/arcgis/rest/services/World_Imagery/MapServer/export"
            "?bbox=56.22,27.17,56.30,27.23&bboxSR=4326&size=256,256&format=png32&f=image"
        )
        r = requests.get(url, timeout=TIMEOUT, headers={'User-Agent': 'SitRoom-test/1.0'})
        assert r.status_code == 200

    def test_esri_export_returns_image_content(self):
        """Esri export response body must be a non-trivial PNG (> 1 KB)."""
        url = (
            "https://services.arcgisonline.com/arcgis/rest/services/World_Imagery/MapServer/export"
            "?bbox=56.22,27.17,56.30,27.23&bboxSR=4326&size=256,256&format=png32&f=image"
        )
        r = requests.get(url, timeout=TIMEOUT, headers={'User-Agent': 'SitRoom-test/1.0'})
        assert len(r.content) > 1000, "Esri returned suspiciously small response — possible error tile"


# ──────────────────────────────────────────────
# ADS-B Exchange API
# ──────────────────────────────────────────────

class TestAdsbApi:
    """Live connectivity tests for the adsb.lol public ADS-B API."""

    def test_adsb_lol_reachable(self):
        """adsb.lol API must respond to a position query."""
        # Use the Persian Gulf center coords from the app config
        url = f"{_app.ADSB_API}/lat/{_app.CENTER_LAT}/lon/{_app.CENTER_LON}/dist/100"
        r = requests.get(url, timeout=TIMEOUT, headers={'User-Agent': 'SitRoom-test/1.0'})
        assert r.status_code == 200

    def test_adsb_response_has_ac_key(self):
        """adsb.lol response must contain an 'ac' key (may be an empty list)."""
        url = f"{_app.ADSB_API}/lat/{_app.CENTER_LAT}/lon/{_app.CENTER_LON}/dist/100"
        r = requests.get(url, timeout=TIMEOUT, headers={'User-Agent': 'SitRoom-test/1.0'})
        data = r.json()
        assert 'ac' in data
        assert isinstance(data['ac'], list)


# ──────────────────────────────────────────────
# Pikud HaOref
# ──────────────────────────────────────────────

class TestPikudHaoref:
    """Live connectivity test for the Pikud HaOref alert history endpoint."""

    def test_pikud_haoref_reachable(self):
        """Pikud HaOref history URL must return a response (not necessarily 200 —
        an empty response or 204 is also acceptable when there are no active alerts)."""
        url = 'https://www.oref.org.il/Shared/Ajax/GetAlarmsHistory.aspx?lang=en&mode=1'
        headers = {
            'Referer': 'https://www.oref.org.il/',
            'X-Requested-With': 'XMLHttpRequest',
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
        }
        r = requests.get(url, headers=headers, timeout=TIMEOUT)
        # Accept any HTTP response — even a redirect or empty body is "reachable"
        assert r.status_code < 500, f"Server error from Pikud HaOref: {r.status_code}"


# ──────────────────────────────────────────────
# RSS Feed Connectivity
# ──────────────────────────────────────────────

class TestRssFeeds:
    """Live connectivity tests for the first three RSS feed sources."""

    @pytest.mark.parametrize("feed_info", _app.RSS_FEEDS[:3])
    def test_rss_feed_reachable(self, feed_info):
        """Each of the first 3 RSS feeds must respond with a non-5xx status."""
        r = requests.get(
            feed_info['url'],
            timeout=TIMEOUT,
            headers={'User-Agent': 'SitRoom-test/1.0'},
            allow_redirects=True,
        )
        assert r.status_code < 500, (
            f"RSS feed '{feed_info['name']}' returned {r.status_code}: {feed_info['url']}"
        )
