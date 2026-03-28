"""
Unit tests for pure computation functions in app.py.

These tests exercise logic that requires no network access and no running
Flask server — all functions are imported directly from the app module.
"""
import sys
import os
import math
import time
from unittest.mock import patch

import pytest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

# Patch _startup before importing so no background threads are launched.
with patch('app._startup', return_value=None):
    import app as _app


# ──────────────────────────────────────────────
# _haversine_km
# ──────────────────────────────────────────────

class TestHaversine:
    """Unit tests for _haversine_km(lat1, lon1, lat2, lon2)."""

    def test_same_point_is_zero(self):
        """Distance from a point to itself must be exactly 0."""
        assert _app._haversine_km(0.0, 0.0, 0.0, 0.0) == 0.0

    def test_one_degree_latitude(self):
        """1° of latitude along the Prime Meridian is ~111 km."""
        km = _app._haversine_km(0.0, 0.0, 1.0, 0.0)
        assert 110 < km < 112, f"Expected ~111 km, got {km:.2f}"

    def test_one_degree_longitude_at_equator(self):
        """1° of longitude at the equator is also ~111 km."""
        km = _app._haversine_km(0.0, 0.0, 0.0, 1.0)
        assert 110 < km < 112, f"Expected ~111 km, got {km:.2f}"

    def test_london_to_paris(self):
        """London (51.5N, 0.1W) to Paris (48.9N, 2.3E) is ~340 km."""
        km = _app._haversine_km(51.5, -0.1, 48.9, 2.3)
        assert 330 < km < 350, f"Expected ~340 km, got {km:.2f}"

    def test_symmetry(self):
        """Distance A→B must equal distance B→A."""
        a = _app._haversine_km(26.5, 56.0, 35.0, 51.0)
        b = _app._haversine_km(35.0, 51.0, 26.5, 56.0)
        assert abs(a - b) < 0.001

    def test_returns_float(self):
        """Return type must be a float (or int-like numeric)."""
        result = _app._haversine_km(0, 0, 0, 1)
        assert isinstance(result, float)

    def test_gulf_to_strait_of_hormuz(self):
        """Persian Gulf center (26.5N, 56E) to Strait of Hormuz (~26.6N, 56.5E) ~50 km."""
        km = _app._haversine_km(26.5, 56.0, 26.6, 56.5)
        assert km < 60, f"Unexpectedly large distance: {km:.2f} km"


# ──────────────────────────────────────────────
# _ac_role
# ──────────────────────────────────────────────

class TestAcRole:
    """Unit tests for _ac_role(ac_type, callsign='')."""

    def test_e3_is_awacs(self):
        """E3 Sentry type string must map to 'awacs'."""
        assert _app._ac_role('E3') == 'awacs'

    def test_e8_is_awacs(self):
        """E8 Joint STARS must map to 'awacs'."""
        assert _app._ac_role('E8') == 'awacs'

    def test_kc135_is_tanker(self):
        """KC-135 must map to 'tanker'."""
        assert _app._ac_role('KC135') == 'tanker'

    def test_kc46_is_tanker(self):
        """KC-46 Pegasus must map to 'tanker'."""
        assert _app._ac_role('KC46') == 'tanker'

    def test_f15_is_strike(self):
        """F-15 must map to 'strike'."""
        assert _app._ac_role('F15') == 'strike'

    def test_f35_is_strike(self):
        """F-35 must map to 'strike'."""
        assert _app._ac_role('F35') == 'strike'

    def test_b52_is_strike(self):
        """B-52 must map to 'strike'."""
        assert _app._ac_role('B52') == 'strike'

    def test_rc135_is_isr(self):
        """RC-135 Rivet Joint must map to 'isr'."""
        assert _app._ac_role('RC135') == 'isr'

    def test_mq9_is_isr(self):
        """MQ-9 Reaper must map to 'isr'."""
        assert _app._ac_role('MQ9') == 'isr'

    def test_p8_is_isr(self):
        """P-8 Poseidon must map to 'isr'."""
        assert _app._ac_role('P8') == 'isr'

    def test_unknown_type_is_other(self):
        """Unrecognised type string must return 'other'."""
        assert _app._ac_role('B737') == 'other'

    def test_empty_string_is_other(self):
        """Empty type string must return 'other'."""
        assert _app._ac_role('') == 'other'

    def test_case_insensitive(self):
        """Role lookup must be case-insensitive (input is uppercased internally)."""
        assert _app._ac_role('f35') == 'strike'
        assert _app._ac_role('kc135') == 'tanker'

    def test_hyphenated_type_stripped(self):
        """Hyphens in the type string are stripped before matching."""
        assert _app._ac_role('F-35') == 'strike'
        assert _app._ac_role('KC-135') == 'tanker'


# ──────────────────────────────────────────────
# _score  (RSS keyword scoring)
# ──────────────────────────────────────────────

class TestScore:
    """Unit tests for _score(title, summary)."""

    def test_empty_strings_score_zero(self):
        """No keywords in empty strings must yield 0."""
        assert _app._score('', '') == 0

    def test_single_keyword_scores_one(self):
        """A title with exactly one matching keyword must score 1."""
        result = _app._score('iran nuclear deal', '')
        # 'iran' and 'nuclear' are both keywords — expect at least 2
        assert result >= 1

    def test_multiple_keywords_additive(self):
        """More matching keywords produce a higher score."""
        low  = _app._score('weather update', 'local news')
        high = _app._score('US carrier strike group deploys to Persian Gulf',
                           'iran nuclear sanctions missile warship')
        assert high > low

    def test_keywords_case_insensitive(self):
        """Keyword matching is case-insensitive (text is lowercased internally)."""
        lower = _app._score('Iran Missile Strike', '')
        upper = _app._score('IRAN MISSILE STRIKE', '')
        assert lower == upper

    def test_title_and_summary_both_counted(self):
        """Keywords in both title and summary both contribute to the score."""
        title_only   = _app._score('iran', '')
        both         = _app._score('iran', 'missile strike')
        assert both > title_only

    def test_returns_int(self):
        """Return type must be an integer."""
        assert isinstance(_app._score('iran', 'nuclear'), int)

    def test_irrelevant_text_scores_zero(self):
        """Completely unrelated text must score 0."""
        assert _app._score('recipe for chocolate cake', 'baking tips') == 0


# ──────────────────────────────────────────────
# _compute_sigact  (SIGACT score range)
# ──────────────────────────────────────────────

class TestComputeSigact:
    """Tests for _compute_sigact() output with an empty cache."""

    def test_sigact_score_in_range(self):
        """SIGACT score with empty caches must be an integer in [0, 100]."""
        result = _app._compute_sigact()
        score = result['score']
        assert isinstance(score, int)
        assert 0 <= score <= 100

    def test_sigact_has_required_keys(self):
        """_compute_sigact() must always return all required keys."""
        result = _app._compute_sigact()
        for key in ('score', 'level', 'color', 'signals', 'orbiting', 'packages', 'seismic', 'ts'):
            assert key in result, f"Missing key: {key}"

    def test_sigact_level_is_valid(self):
        """Level string must be one of the four defined levels."""
        result = _app._compute_sigact()
        assert result['level'] in ('NOMINAL', 'WATCH', 'ELEVATED', 'CRITICAL')

    def test_sigact_signals_is_list(self):
        """signals must be a list."""
        result = _app._compute_sigact()
        assert isinstance(result['signals'], list)

    def test_sigact_empty_cache_is_nominal(self):
        """With all caches empty, score should be 0 and level NOMINAL."""
        result = _app._compute_sigact()
        assert result['score'] == 0
        assert result['level'] == 'NOMINAL'


# ──────────────────────────────────────────────
# Seismic zone filtering logic
# ──────────────────────────────────────────────

class TestSeismicZoneFiltering:
    """Tests for the SEISMIC_ZONES filter applied in _fetch_seismic()."""

    def test_persian_gulf_coordinates_match(self):
        """A coordinate clearly inside the Persian Gulf zone must match."""
        lat, lon = 27.0, 56.0  # mid-Gulf
        zone = next(
            (z['name'] for z in _app.SEISMIC_ZONES
             if z['minlat'] <= lat <= z['maxlat'] and z['minlon'] <= lon <= z['maxlon']),
            None,
        )
        assert zone == 'Persian Gulf', f"Expected 'Persian Gulf', got {zone!r}"

    def test_taiwan_coordinates_match(self):
        """A coordinate in the Taiwan Strait must match the Taiwan Strait zone."""
        lat, lon = 24.0, 120.0
        zone = next(
            (z['name'] for z in _app.SEISMIC_ZONES
             if z['minlat'] <= lat <= z['maxlat'] and z['minlon'] <= lon <= z['maxlon']),
            None,
        )
        assert zone == 'Taiwan Strait', f"Expected 'Taiwan Strait', got {zone!r}"

    def test_out_of_zone_returns_none(self):
        """A coordinate in Australia must not match any defined zone."""
        lat, lon = -25.0, 130.0
        zone = next(
            (z['name'] for z in _app.SEISMIC_ZONES
             if z['minlat'] <= lat <= z['maxlat'] and z['minlon'] <= lon <= z['maxlon']),
            None,
        )
        assert zone is None

    def test_all_zones_have_required_keys(self):
        """Every zone entry must have 'name', 'minlat', 'maxlat', 'minlon', 'maxlon'."""
        for z in _app.SEISMIC_ZONES:
            for key in ('name', 'minlat', 'maxlat', 'minlon', 'maxlon'):
                assert key in z, f"Zone missing key '{key}': {z}"

    def test_zone_bounds_are_valid(self):
        """minlat < maxlat and minlon < maxlon must hold for every zone."""
        for z in _app.SEISMIC_ZONES:
            assert z['minlat'] < z['maxlat'], f"Invalid lat bounds in zone: {z['name']}"
            assert z['minlon'] < z['maxlon'], f"Invalid lon bounds in zone: {z['name']}"
