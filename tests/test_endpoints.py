"""
Endpoint integration tests for the Persian Gulf Situation Room Flask app.

All tests use the test client fixture from conftest.py.  Background pollers
are disabled, so cache data will be empty — tests check HTTP status codes and
JSON structure, not specific values.
"""
import json
import pytest


# ──────────────────────────────────────────────
# INDEX ROUTE
# ──────────────────────────────────────────────

class TestIndexRoute:
    """Tests for GET /"""

    def test_index_returns_200(self, app_client):
        """Homepage should always return HTTP 200."""
        resp = app_client.get('/')
        assert resp.status_code == 200

    def test_index_contains_situation_room(self, app_client):
        """Page title / body must mention SITUATION ROOM."""
        resp = app_client.get('/')
        html = resp.data.decode('utf-8', errors='replace')
        assert 'SITUATION ROOM' in html

    def test_index_no_sat_scan_button_when_disabled(self, app_client):
        """When SAT_SCAN_ENABLED=0, the SAT SCAN map control must be absent."""
        resp = app_client.get('/')
        html = resp.data.decode('utf-8', errors='replace')
        # The conditional {% if sat_scan %} block wraps the SAT SCAN map control
        # and probe tab — neither should appear.
        assert 'mc-probe' not in html

    def test_index_no_sat_scan_tab_when_disabled(self, app_client):
        """When SAT_SCAN_ENABLED=0, the SAT SCAN sidebar tab must be absent."""
        resp = app_client.get('/')
        html = resp.data.decode('utf-8', errors='replace')
        assert 'id="probe-tab"' not in html

    def test_index_sat_scan_button_present_when_enabled(self, app_client_probe):
        """When SAT_SCAN_ENABLED=1, the SAT SCAN map control must appear."""
        resp = app_client_probe.get('/')
        html = resp.data.decode('utf-8', errors='replace')
        assert 'mc-probe' in html

    def test_index_sat_scan_tab_present_when_enabled(self, app_client_probe):
        """When SAT_SCAN_ENABLED=1, the SAT SCAN sidebar tab must appear."""
        resp = app_client_probe.get('/')
        html = resp.data.decode('utf-8', errors='replace')
        assert 'id="probe-tab"' in html


# ──────────────────────────────────────────────
# /api/status
# ──────────────────────────────────────────────

class TestApiStatus:
    """Tests for GET /api/status"""

    def test_status_returns_200(self, app_client):
        """Status endpoint must return 200."""
        resp = app_client.get('/api/status')
        assert resp.status_code == 200

    def test_status_is_json(self, app_client):
        """Response must be valid JSON."""
        resp = app_client.get('/api/status')
        assert resp.is_json

    def test_status_has_required_keys(self, app_client):
        """Status payload must include 'aircraft', 'vessels', 'feed', and 'time' keys."""
        data = app_client.get('/api/status').get_json()
        for key in ('aircraft', 'vessels', 'feed', 'time'):
            assert key in data, f"Missing key: {key}"

    def test_status_aircraft_subkeys(self, app_client):
        """aircraft sub-object must have 'total', 'military', 'emergency'."""
        data = app_client.get('/api/status').get_json()
        ac = data['aircraft']
        for key in ('total', 'military', 'emergency'):
            assert key in ac, f"Missing aircraft key: {key}"

    def test_status_vessels_subkeys(self, app_client):
        """vessels sub-object must have 'total' and 'ais_active'."""
        data = app_client.get('/api/status').get_json()
        vs = data['vessels']
        assert 'total' in vs
        assert 'ais_active' in vs

    def test_status_feed_subkeys(self, app_client):
        """feed sub-object must have 'total' and 'hot'."""
        data = app_client.get('/api/status').get_json()
        feed = data['feed']
        assert 'total' in feed
        assert 'hot' in feed


# ──────────────────────────────────────────────
# /api/aircraft
# ──────────────────────────────────────────────

class TestApiAircraft:
    """Tests for GET /api/aircraft"""

    def test_aircraft_returns_200(self, app_client):
        """Aircraft endpoint must return 200."""
        assert app_client.get('/api/aircraft').status_code == 200

    def test_aircraft_is_json(self, app_client):
        """Response must be valid JSON."""
        assert app_client.get('/api/aircraft').is_json

    def test_aircraft_has_aircraft_key(self, app_client):
        """Payload must have an 'aircraft' key that is a list."""
        data = app_client.get('/api/aircraft').get_json()
        assert 'aircraft' in data
        assert isinstance(data['aircraft'], list)

    def test_aircraft_has_count_keys(self, app_client):
        """Payload must include 'count', 'total', and 'total_mil'."""
        data = app_client.get('/api/aircraft').get_json()
        for key in ('count', 'total', 'total_mil'):
            assert key in data, f"Missing key: {key}"


# ──────────────────────────────────────────────
# /api/vessels
# ──────────────────────────────────────────────

class TestApiVessels:
    """Tests for GET /api/vessels"""

    def test_vessels_returns_200(self, app_client):
        """Vessels endpoint must return 200."""
        assert app_client.get('/api/vessels').status_code == 200

    def test_vessels_is_json(self, app_client):
        """Response must be valid JSON."""
        assert app_client.get('/api/vessels').is_json

    def test_vessels_has_vessels_key(self, app_client):
        """Payload must have a 'vessels' key that is a list."""
        data = app_client.get('/api/vessels').get_json()
        assert 'vessels' in data
        assert isinstance(data['vessels'], list)

    def test_vessels_no_key_returns_no_key_status(self, app_client):
        """With AISSTREAM_KEY set to a dummy value the vessels list may be empty
        but the endpoint should still return 200 and valid JSON."""
        # conftest sets AISSTREAM_KEY='dummy-aisstream'; the ws thread never
        # starts in tests, so data will be empty but structure must be correct.
        resp = app_client.get('/api/vessels')
        assert resp.status_code == 200
        data = resp.get_json()
        assert 'vessels' in data


# ──────────────────────────────────────────────
# /api/feed
# ──────────────────────────────────────────────

class TestApiFeed:
    """Tests for GET /api/feed"""

    def test_feed_returns_200(self, app_client):
        """Feed endpoint must return 200."""
        assert app_client.get('/api/feed').status_code == 200

    def test_feed_is_json(self, app_client):
        """Response must be valid JSON."""
        assert app_client.get('/api/feed').is_json

    def test_feed_has_items_key(self, app_client):
        """Payload must have an 'items' key that is a list."""
        data = app_client.get('/api/feed').get_json()
        assert 'items' in data
        assert isinstance(data['items'], list)


# ──────────────────────────────────────────────
# /api/events
# ──────────────────────────────────────────────

class TestApiEvents:
    """Tests for GET /api/events"""

    def test_events_returns_200(self, app_client):
        """Events endpoint must return 200."""
        assert app_client.get('/api/events').status_code == 200

    def test_events_has_events_key(self, app_client):
        """Payload must have an 'events' key that is a list."""
        data = app_client.get('/api/events').get_json()
        assert 'events' in data
        assert isinstance(data['events'], list)


# ──────────────────────────────────────────────
# /api/seismic
# ──────────────────────────────────────────────

class TestApiSeismic:
    """Tests for GET /api/seismic"""

    def test_seismic_returns_200(self, app_client):
        """Seismic endpoint must return 200."""
        assert app_client.get('/api/seismic').status_code == 200

    def test_seismic_has_events_key(self, app_client):
        """Payload must have an 'events' key that is a list."""
        data = app_client.get('/api/seismic').get_json()
        assert 'events' in data
        assert isinstance(data['events'], list)

    def test_seismic_has_count_key(self, app_client):
        """Payload must include a numeric 'count' key."""
        data = app_client.get('/api/seismic').get_json()
        assert 'count' in data
        assert isinstance(data['count'], int)


# ──────────────────────────────────────────────
# /api/sigact
# ──────────────────────────────────────────────

class TestApiSigact:
    """Tests for GET /api/sigact"""

    def test_sigact_returns_200(self, app_client):
        """SIGACT endpoint must return 200."""
        assert app_client.get('/api/sigact').status_code == 200

    def test_sigact_has_score_key(self, app_client):
        """Payload must have a 'score' key."""
        data = app_client.get('/api/sigact').get_json()
        assert 'score' in data

    def test_sigact_score_in_range(self, app_client):
        """SIGACT score must be an integer between 0 and 100 inclusive."""
        data = app_client.get('/api/sigact').get_json()
        score = data['score']
        assert isinstance(score, int)
        assert 0 <= score <= 100

    def test_sigact_has_level_and_signals(self, app_client):
        """Payload must contain 'level', 'signals', and 'ts' keys."""
        data = app_client.get('/api/sigact').get_json()
        for key in ('level', 'signals', 'ts'):
            assert key in data, f"Missing key: {key}"

    def test_sigact_signals_is_list(self, app_client):
        """'signals' must be a list (empty is fine when no live data)."""
        data = app_client.get('/api/sigact').get_json()
        assert isinstance(data['signals'], list)


# ──────────────────────────────────────────────
# /api/markers
# ──────────────────────────────────────────────

class TestApiMarkers:
    """Tests for GET /api/markers"""

    def test_markers_returns_200(self, app_client):
        """Markers endpoint must return 200."""
        assert app_client.get('/api/markers').status_code == 200

    def test_markers_has_markers_key(self, app_client):
        """Payload must have a 'markers' key that is a list."""
        data = app_client.get('/api/markers').get_json()
        assert 'markers' in data
        assert isinstance(data['markers'], list)


# ──────────────────────────────────────────────
# /api/health
# ──────────────────────────────────────────────

class TestApiHealth:
    """Tests for GET /api/health"""

    def test_health_returns_200(self, app_client):
        """Health endpoint must return 200."""
        assert app_client.get('/api/health').status_code == 200

    def test_health_has_status_key(self, app_client):
        """Payload must contain a 'status' key."""
        data = app_client.get('/api/health').get_json()
        assert 'status' in data

    def test_health_has_sources_key(self, app_client):
        """Payload must contain a 'sources' key that is a list."""
        data = app_client.get('/api/health').get_json()
        assert 'sources' in data
        assert isinstance(data['sources'], list)

    def test_health_sources_not_empty(self, app_client):
        """Sources list must have at least one entry."""
        data = app_client.get('/api/health').get_json()
        assert len(data['sources']) > 0

    def test_health_each_source_has_required_fields(self, app_client):
        """Every source entry must have 'name', 'status', and 'last_update'."""
        data = app_client.get('/api/health').get_json()
        for src in data['sources']:
            for field in ('name', 'status', 'last_update'):
                assert field in src, f"Source missing field '{field}': {src}"


# ──────────────────────────────────────────────
# /api/probe  (SAT SCAN — guarded by claude CLI)
# ──────────────────────────────────────────────

class TestApiProbe:
    """Tests for POST /api/probe"""

    def test_probe_without_sat_scan_enabled_returns_json(self, app_client):
        """POST /api/probe must always return valid JSON regardless of whether
        SAT_SCAN_ENABLED is set.  The endpoint has no Flask-level guard — it
        attempts the full Esri + Claude pipeline.  In test environments the
        call either succeeds (if claude CLI is available) or returns an error
        payload."""
        resp = app_client.post(
            '/api/probe',
            data=json.dumps({'lat': 26.5, 'lon': 56.0}),
            content_type='application/json',
        )
        # Must always return JSON — either a successful analysis or an error.
        assert resp.is_json
        data = resp.get_json()
        # Response must have either 'analysis' (success) or 'error' (failure).
        assert 'analysis' in data or 'error' in data

    def test_probe_with_sat_scan_enabled_returns_json(self, app_client_probe):
        """With SAT_SCAN_ENABLED=1 the endpoint must still return valid JSON
        regardless of whether the underlying services are reachable."""
        resp = app_client_probe.post(
            '/api/probe',
            data=json.dumps({'lat': 26.5, 'lon': 56.0}),
            content_type='application/json',
        )
        assert resp.is_json
        data = resp.get_json()
        assert 'analysis' in data or 'error' in data


# ──────────────────────────────────────────────
# /api/country/<name>
# ──────────────────────────────────────────────

class TestApiCountry:
    """Tests for GET /api/country/<name>"""

    def test_country_unknown_returns_404(self, app_client):
        """Unknown country name must return 404 with an 'error' key."""
        resp = app_client.get('/api/country/elbonia')
        assert resp.status_code == 404
        data = resp.get_json()
        assert 'error' in data

    def test_country_iran_returns_200_or_error(self, app_client):
        """Known country (iran) returns 200 when GitHub is reachable, or 500 if
        network is unavailable in the test environment.  Either way the response
        must be valid JSON."""
        resp = app_client.get('/api/country/iran')
        assert resp.is_json
        # In a CI environment with no network access this will be 500.
        assert resp.status_code in (200, 500)

    def test_country_usa_is_known(self, app_client):
        """USA must be in the COUNTRY_CODES mapping — endpoint won't 404."""
        resp = app_client.get('/api/country/usa')
        # 404 would mean the key is missing from COUNTRY_CODES.
        assert resp.status_code != 404
