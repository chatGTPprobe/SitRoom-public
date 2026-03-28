"""
Tests for the /api/health endpoint.

The health endpoint is added to app.py as part of this test harness.
It returns the operational status of all configured data sources.
"""
import pytest


EXPECTED_SOURCE_NAMES = {
    'ADS-B', 'AIS', 'RSS Feeds', 'Seismic', 'FIRMS', 'Windy', 'SAT SCAN',
}

VALID_STATUS_VALUES = {
    'ok', 'stale', 'inactive', 'configured', 'no_key', 'enabled', 'disabled', 'degraded',
}


class TestHealthEndpoint:
    """Full test coverage for GET /api/health."""

    def test_health_returns_200(self, app_client):
        """Health endpoint must return HTTP 200."""
        resp = app_client.get('/api/health')
        assert resp.status_code == 200

    def test_health_is_json(self, app_client):
        """Response must be valid JSON."""
        resp = app_client.get('/api/health')
        assert resp.is_json

    def test_health_has_status_key(self, app_client):
        """Top-level payload must contain a 'status' key."""
        data = app_client.get('/api/health').get_json()
        assert 'status' in data

    def test_health_status_value_is_string(self, app_client):
        """'status' must be a non-empty string."""
        data = app_client.get('/api/health').get_json()
        assert isinstance(data['status'], str)
        assert len(data['status']) > 0

    def test_health_status_is_ok_or_degraded(self, app_client):
        """Overall status must be either 'ok' or 'degraded'."""
        data = app_client.get('/api/health').get_json()
        assert data['status'] in ('ok', 'degraded')

    def test_health_has_sources_key(self, app_client):
        """Payload must contain a 'sources' key."""
        data = app_client.get('/api/health').get_json()
        assert 'sources' in data

    def test_health_sources_is_list(self, app_client):
        """'sources' must be a list."""
        data = app_client.get('/api/health').get_json()
        assert isinstance(data['sources'], list)

    def test_health_sources_not_empty(self, app_client):
        """'sources' must contain at least one entry."""
        data = app_client.get('/api/health').get_json()
        assert len(data['sources']) > 0

    def test_health_each_source_has_name(self, app_client):
        """Every source dict must have a 'name' key that is a string."""
        data = app_client.get('/api/health').get_json()
        for src in data['sources']:
            assert 'name' in src, f"Source missing 'name': {src}"
            assert isinstance(src['name'], str)

    def test_health_each_source_has_status(self, app_client):
        """Every source dict must have a 'status' key that is a string."""
        data = app_client.get('/api/health').get_json()
        for src in data['sources']:
            assert 'status' in src, f"Source missing 'status': {src}"
            assert isinstance(src['status'], str)

    def test_health_each_source_has_last_update(self, app_client):
        """Every source dict must have a 'last_update' key that is numeric."""
        data = app_client.get('/api/health').get_json()
        for src in data['sources']:
            assert 'last_update' in src, f"Source missing 'last_update': {src}"
            assert isinstance(src['last_update'], (int, float))

    def test_health_source_status_values_are_recognised(self, app_client):
        """Every source's 'status' value must be one of the defined status strings."""
        data = app_client.get('/api/health').get_json()
        for src in data['sources']:
            assert src['status'] in VALID_STATUS_VALUES, (
                f"Unrecognised status '{src['status']}' for source '{src['name']}'"
            )

    def test_health_all_expected_sources_present(self, app_client):
        """All seven defined source names must appear in the sources list."""
        data = app_client.get('/api/health').get_json()
        returned_names = {src['name'] for src in data['sources']}
        for expected in EXPECTED_SOURCE_NAMES:
            assert expected in returned_names, f"Missing source: '{expected}'"

    def test_health_has_ts_key(self, app_client):
        """Payload must include a numeric 'ts' (Unix timestamp) key."""
        data = app_client.get('/api/health').get_json()
        assert 'ts' in data
        assert isinstance(data['ts'], (int, float))
        # Sanity check: timestamp must be after 2024-01-01 (1704067200)
        assert data['ts'] > 1_704_067_200

    def test_health_sat_scan_disabled_status(self, app_client):
        """With SAT_SCAN_ENABLED=0, the SAT SCAN source must have status 'disabled'."""
        data = app_client.get('/api/health').get_json()
        sat_src = next((s for s in data['sources'] if s['name'] == 'SAT SCAN'), None)
        assert sat_src is not None, "SAT SCAN source not found in health response"
        assert sat_src['status'] == 'disabled'

    def test_health_sat_scan_enabled_status(self, app_client_probe):
        """With SAT_SCAN_ENABLED=1, the SAT SCAN source must have status 'enabled'."""
        data = app_client_probe.get('/api/health').get_json()
        sat_src = next((s for s in data['sources'] if s['name'] == 'SAT SCAN'), None)
        assert sat_src is not None, "SAT SCAN source not found in health response"
        assert sat_src['status'] == 'enabled'

    def test_health_firms_configured_status(self, app_client):
        """With FIRMS_KEY='dummy-firms' set, FIRMS source should have status 'configured'."""
        data = app_client.get('/api/health').get_json()
        firms_src = next((s for s in data['sources'] if s['name'] == 'FIRMS'), None)
        assert firms_src is not None, "FIRMS source not found in health response"
        assert firms_src['status'] == 'configured'
