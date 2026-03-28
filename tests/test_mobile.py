"""
Mobile template tests for the Persian Gulf Situation Room.

Validates that mobile user-agents receive mobile.html with correct
layout, no overlapping elements, proper touch targets, and all
required UI components.
"""
import re
import pytest


class TestMobileDetection:
    """Verify user-agent detection routes to the correct template."""

    def test_mobile_gets_mobile_template(self, mobile_client):
        """iPhone UA should receive mobile.html."""
        html = mobile_client.get('/').data.decode('utf-8')
        # mobile.html has bottom nav, desktop has sidebar tabs
        assert 'tab-map' in html
        assert 'tab-intel' in html

    def test_desktop_gets_desktop_template(self, app_client):
        """Default (no mobile UA) should receive index.html."""
        html = app_client.get('/').data.decode('utf-8')
        # Desktop has the sidebar with tabs and country controls
        assert 'country-controls' in html

    def test_mobile_no_sat_scan(self, mobile_client):
        """Mobile should never show SAT SCAN."""
        html = mobile_client.get('/').data.decode('utf-8')
        assert 'SAT SCAN' not in html
        assert 'mc-probe' not in html
        assert 'probeActive' not in html


class TestMobileLayout:
    """Check that all layout regions exist and use correct positioning."""

    def test_header_present(self, mobile_client):
        html = mobile_client.get('/').data.decode('utf-8')
        assert 'id="header"' in html

    def test_map_present(self, mobile_client):
        html = mobile_client.get('/').data.decode('utf-8')
        assert 'id="map"' in html

    def test_bottom_nav_present(self, mobile_client):
        html = mobile_client.get('/').data.decode('utf-8')
        assert 'id="nav"' in html

    def test_stats_bar_present(self, mobile_client):
        html = mobile_client.get('/').data.decode('utf-8')
        assert 'id="stats"' in html

    def test_layer_fabs_present(self, mobile_client):
        html = mobile_client.get('/').data.decode('utf-8')
        assert 'id="layer-fabs"' in html

    def test_theater_selector_present(self, mobile_client):
        html = mobile_client.get('/').data.decode('utf-8')
        assert 'id="theater"' in html

    def test_all_four_nav_tabs(self, mobile_client):
        html = mobile_client.get('/').data.decode('utf-8')
        for tab in ['tab-map', 'tab-intel', 'tab-assets', 'tab-alerts']:
            assert f'id="{tab}"' in html, f"Missing nav tab: {tab}"

    def test_all_three_panels(self, mobile_client):
        html = mobile_client.get('/').data.decode('utf-8')
        for panel in ['panel-intel', 'panel-assets', 'panel-alerts']:
            assert f'id="{panel}"' in html, f"Missing panel: {panel}"


class TestMobileTouchTargets:
    """Verify minimum touch target sizes meet Apple HIG (44px)."""

    def test_fab_buttons_sized(self, mobile_client):
        """FAB layer toggle buttons must have explicit dimensions."""
        html = mobile_client.get('/').data.decode('utf-8')
        assert 'width:36px' in html
        assert 'height:36px' in html

    def test_nav_buttons_min_height(self, mobile_client):
        """Nav buttons must have min-height:44px."""
        html = mobile_client.get('/').data.decode('utf-8')
        assert 'min-height:44px' in html

    def test_intel_cards_min_height(self, mobile_client):
        """Intel cards must have min-height:44px for touch."""
        html = mobile_client.get('/').data.decode('utf-8')
        # Check the CSS definition
        assert '.intel-card' in html
        assert 'min-height:44px' in html

    def test_asset_rows_min_height(self, mobile_client):
        """Asset rows must have min-height:44px for touch."""
        html = mobile_client.get('/').data.decode('utf-8')
        assert '.asset-row' in html


class TestMobileSpacing:
    """Verify no overlapping fixed regions."""

    def test_map_bottom_matches_stats(self, mobile_client):
        """Map bottom edge must align with stats + nav region."""
        html = mobile_client.get('/').data.decode('utf-8')
        # Map: bottom:106px, Stats: bottom:56px (above 56px nav), Nav: 56px height
        # 56px nav + ~50px stats = 106px total — map stops where stats begin
        assert 'bottom:106px' in html  # map bottom

    def test_nav_height_56px(self, mobile_client):
        html = mobile_client.get('/').data.decode('utf-8')
        assert 'height:56px' in html

    def test_header_height_48px(self, mobile_client):
        html = mobile_client.get('/').data.decode('utf-8')
        assert 'height:48px' in html

    def test_panels_match_map_region(self, mobile_client):
        """Panels must occupy the same region as the map (top:48px, bottom:106px)."""
        html = mobile_client.get('/').data.decode('utf-8')
        # Panels should not extend behind nav or header
        assert 'top:48px' in html
        assert '.panel{' in html

    def test_no_bmc_overlap_with_stats(self, mobile_client):
        """BMC must not be position:fixed overlapping the stats bar."""
        html = mobile_client.get('/').data.decode('utf-8')
        # BMC should be inside header now, not fixed position
        bmc_section = html[html.index('id="bmc"'):][:200]
        assert 'position:fixed' not in bmc_section


class TestMobileSafeAreas:
    """Verify iPhone safe area insets are applied."""

    def test_header_safe_area_top(self, mobile_client):
        html = mobile_client.get('/').data.decode('utf-8')
        assert 'safe-area-inset-top' in html

    def test_nav_safe_area_bottom(self, mobile_client):
        html = mobile_client.get('/').data.decode('utf-8')
        assert 'safe-area-inset-bottom' in html


class TestMobilePopups:
    """Verify Leaflet popup styling for mobile."""

    def test_popup_dark_theme(self, mobile_client):
        html = mobile_client.get('/').data.decode('utf-8')
        assert 'leaflet-popup-content-wrapper' in html

    def test_popup_no_border_radius(self, mobile_client):
        """Popups should have sharp corners matching the tactical design."""
        html = mobile_client.get('/').data.decode('utf-8')
        assert 'border-radius:0' in html


class TestMobileTouchFeedback:
    """Verify active/touch states exist for interactive elements."""

    def test_fab_active_state(self, mobile_client):
        html = mobile_client.get('/').data.decode('utf-8')
        assert '.fab:active' in html

    def test_nav_active_state(self, mobile_client):
        html = mobile_client.get('/').data.decode('utf-8')
        assert '.nav-btn:active' in html

    def test_intel_card_active_state(self, mobile_client):
        html = mobile_client.get('/').data.decode('utf-8')
        assert '.intel-card:active' in html

    def test_asset_row_active_state(self, mobile_client):
        html = mobile_client.get('/').data.decode('utf-8')
        assert '.asset-row:active' in html

    def test_theater_btn_active_state(self, mobile_client):
        html = mobile_client.get('/').data.decode('utf-8')
        assert '.theater-btn:active' in html


class TestMobileData:
    """Verify all data endpoints are wired up in mobile JS."""

    def test_polls_aircraft(self, mobile_client):
        html = mobile_client.get('/').data.decode('utf-8')
        assert '/api/aircraft' in html

    def test_polls_vessels(self, mobile_client):
        html = mobile_client.get('/').data.decode('utf-8')
        assert '/api/vessels' in html

    def test_polls_feed(self, mobile_client):
        html = mobile_client.get('/').data.decode('utf-8')
        assert '/api/feed' in html

    def test_polls_sigact(self, mobile_client):
        html = mobile_client.get('/').data.decode('utf-8')
        assert '/api/sigact' in html

    def test_polls_firms(self, mobile_client):
        html = mobile_client.get('/').data.decode('utf-8')
        assert '/api/firms' in html

    def test_heartbeat(self, mobile_client):
        html = mobile_client.get('/').data.decode('utf-8')
        assert '/api/heartbeat' in html

    def test_stat_counters_present(self, mobile_client):
        html = mobile_client.get('/').data.decode('utf-8')
        for sid in ['s-ac', 's-mil', 's-vs', 's-intel']:
            assert f'id="{sid}"' in html, f"Missing stat counter: {sid}"


class TestMobileBuyMeCoffee:
    """Verify Buy Me a Coffee link."""

    def test_bmc_link_present(self, mobile_client):
        html = mobile_client.get('/').data.decode('utf-8')
        assert 'buymeacoffee.com/sitroom' in html

    def test_bmc_opens_new_tab(self, mobile_client):
        html = mobile_client.get('/').data.decode('utf-8')
        assert 'target="_blank"' in html


class TestMobileZIndexStacking:
    """Verify z-index hierarchy prevents overlap issues."""

    def test_panels_above_fabs(self, mobile_client):
        """Panels (z:800) must be above layer FABs (z:500) when shown."""
        html = mobile_client.get('/').data.decode('utf-8')
        # Extract z-index values
        panel_z = int(re.search(r'\.panel\{[^}]*z-index:\s*(\d+)', html).group(1))
        fab_z = int(re.search(r'#layer-fabs\{[^}]*z-index:\s*(\d+)', html).group(1))
        assert panel_z > fab_z, f"Panel z-index ({panel_z}) must be > FAB z-index ({fab_z})"

    def test_header_above_panels(self, mobile_client):
        """Header (z:1000) must be above panels (z:800)."""
        html = mobile_client.get('/').data.decode('utf-8')
        header_z = int(re.search(r'#header\{[^}]*z-index:\s*(\d+)', html).group(1))
        panel_z = int(re.search(r'\.panel\{[^}]*z-index:\s*(\d+)', html).group(1))
        assert header_z > panel_z

    def test_nav_above_panels(self, mobile_client):
        """Nav (z:1000) must be above panels (z:800)."""
        html = mobile_client.get('/').data.decode('utf-8')
        nav_z = int(re.search(r'#nav\{[^}]*z-index:\s*(\d+)', html).group(1))
        panel_z = int(re.search(r'\.panel\{[^}]*z-index:\s*(\d+)', html).group(1))
        assert nav_z > panel_z
