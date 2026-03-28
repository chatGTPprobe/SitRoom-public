"""
Template rendering tests for the Persian Gulf Situation Room dashboard.

Tests verify that Jinja2 template conditional blocks (sat_scan=True/False)
render correctly, and that key UI elements are always present.
"""
import pytest


# ──────────────────────────────────────────────
# SAT SCAN conditional rendering
# ──────────────────────────────────────────────

class TestSatScanConditional:
    """Tests for {% if sat_scan %} blocks in templates/index.html."""

    def test_no_sat_scan_button_when_disabled(self, app_client):
        """SAT SCAN map control div must be absent when sat_scan=False."""
        html = app_client.get('/').data.decode('utf-8', errors='replace')
        # The map control button has id="mc-probe"
        assert 'mc-probe' not in html

    def test_no_sat_scan_tab_when_disabled(self, app_client):
        """SAT SCAN sidebar tab must be absent when sat_scan=False."""
        html = app_client.get('/').data.decode('utf-8', errors='replace')
        assert 'id="probe-tab"' not in html

    def test_no_probe_pane_content_when_disabled(self, app_client):
        """ACTIVATE SAT SCAN button text must be absent when sat_scan=False."""
        html = app_client.get('/').data.decode('utf-8', errors='replace')
        assert 'ACTIVATE SAT SCAN' not in html

    def test_sat_scan_button_present_when_enabled(self, app_client_probe):
        """SAT SCAN map control must appear when sat_scan=True."""
        html = app_client_probe.get('/').data.decode('utf-8', errors='replace')
        assert 'mc-probe' in html

    def test_sat_scan_tab_present_when_enabled(self, app_client_probe):
        """SAT SCAN sidebar tab must appear when sat_scan=True."""
        html = app_client_probe.get('/').data.decode('utf-8', errors='replace')
        assert 'id="probe-tab"' in html

    def test_sat_scan_js_block_present_when_enabled(self, app_client_probe):
        """probeActive JS variable must be rendered when sat_scan=True."""
        html = app_client_probe.get('/').data.decode('utf-8', errors='replace')
        assert 'probeActive' in html

    def test_probe_activate_button_present_when_enabled(self, app_client_probe):
        """ACTIVATE SAT SCAN button text must appear when sat_scan=True."""
        html = app_client_probe.get('/').data.decode('utf-8', errors='replace')
        assert 'ACTIVATE SAT SCAN' in html


# ──────────────────────────────────────────────
# Core UI elements — always present
# ──────────────────────────────────────────────

class TestCoreUiElements:
    """Key structural UI elements that must be present in every render."""

    def test_map_div_present(self, app_client):
        """The Leaflet map container div must be in the page."""
        html = app_client.get('/').data.decode('utf-8', errors='replace')
        assert 'id="map"' in html

    def test_ticker_present(self, app_client):
        """The live-feed ticker bar must be present."""
        html = app_client.get('/').data.decode('utf-8', errors='replace')
        assert 'id="ticker"' in html

    def test_intel_tab_present(self, app_client):
        """INTEL sidebar tab must be present."""
        html = app_client.get('/').data.decode('utf-8', errors='replace')
        assert 'INTEL' in html

    def test_air_tab_present(self, app_client):
        """AIR sidebar tab must be present."""
        html = app_client.get('/').data.decode('utf-8', errors='replace')
        assert '>AIR<' in html

    def test_sea_tab_present(self, app_client):
        """SEA sidebar tab must be present."""
        html = app_client.get('/').data.decode('utf-8', errors='replace')
        assert '>SEA<' in html

    def test_sigact_tab_present(self, app_client):
        """SIGACT sidebar tab must be present."""
        html = app_client.get('/').data.decode('utf-8', errors='replace')
        assert 'SIGACT' in html

    def test_situation_room_in_title(self, app_client):
        """Page title must include 'SITUATION ROOM'."""
        html = app_client.get('/').data.decode('utf-8', errors='replace')
        assert 'SITUATION ROOM' in html


# ──────────────────────────────────────────────
# Country buttons
# ──────────────────────────────────────────────

class TestCountryButtons:
    """Country highlight toggle buttons must all be present."""

    def test_iran_button_present(self, app_client):
        """IRAN country button must be in the page."""
        html = app_client.get('/').data.decode('utf-8', errors='replace')
        assert 'IRAN' in html

    def test_usa_button_present(self, app_client):
        """USA country button must be in the page."""
        html = app_client.get('/').data.decode('utf-8', errors='replace')
        assert 'USA' in html

    def test_australia_button_present(self, app_client):
        """AUSTRALIA country button must be in the page."""
        html = app_client.get('/').data.decode('utf-8', errors='replace')
        assert 'AUSTRALIA' in html


# ──────────────────────────────────────────────
# Buy Me a Coffee link
# ──────────────────────────────────────────────

class TestBuyMeCoffee:
    """The Buy Me a Coffee support link must always be rendered."""

    def test_buy_me_coffee_link_present(self, app_client):
        """BUY ME A COFFEE link must appear in the ticker bar."""
        html = app_client.get('/').data.decode('utf-8', errors='replace')
        assert 'buymeacoffee.com' in html

    def test_buy_me_coffee_text_present(self, app_client):
        """The visible text 'BUY ME A COFFEE' must appear in the page."""
        html = app_client.get('/').data.decode('utf-8', errors='replace')
        assert 'BUY ME A COFFEE' in html

    def test_buy_me_coffee_opens_new_tab(self, app_client):
        """The Buy Me a Coffee anchor must have target="_blank"."""
        html = app_client.get('/').data.decode('utf-8', errors='replace')
        # Find the anchor that wraps buymeacoffee.com and confirm target="_blank"
        idx = html.find('buymeacoffee.com')
        assert idx != -1
        # Walk back to the nearest opening <a tag
        anchor_start = html.rfind('<a ', 0, idx)
        anchor_snippet = html[anchor_start:idx + 50]
        assert 'target="_blank"' in anchor_snippet
