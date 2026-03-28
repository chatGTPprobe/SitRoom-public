"""
Pytest configuration and shared fixtures for the SitRoom test suite.

Patches _startup() so no background threads or external connections are made
during test collection or fixture setup.

SAT_SCAN_ENABLED is a module-level constant in app.py, evaluated at import
time.  To test both enabled and disabled states we patch the constant directly
on the already-imported module object after import, and reload the Flask app's
Jinja2 template context on each request via the index route's render_template
call — which reads `SAT_SCAN_ENABLED` from the module globals at call time.
"""
import sys
import os
from unittest.mock import patch

import pytest

# Ensure the project root is importable regardless of where pytest is invoked.
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

# Dummy values for all optional API keys.  These ensure code paths that gate on
# 'key is set / not set' behave consistently without real credentials.
_DUMMY_ENV = {
    'AISSTREAM_KEY':      'dummy-aisstream',
    'FIRMS_KEY':          'dummy-firms',
    'WINDY_KEY':          'dummy-windy',
    'WINDY_MAP_KEY':      'dummy-windy-map',
    'WINDY_POINT_KEY':    'dummy-windy-point',
}


def _import_app():
    """Import app module (or return already-cached version) with _startup patched."""
    env = dict(_DUMMY_ENV)
    with patch.dict(os.environ, env):
        with patch('app._startup', return_value=None):
            if 'app' in sys.modules:
                return sys.modules['app']
            import app as app_module
            return app_module


@pytest.fixture(scope='session')
def app_client():
    """
    Flask test client with SAT_SCAN_ENABLED=False.

    After importing the module we patch the module-level constant so the
    template and /api/health endpoint see it as False.
    """
    import importlib

    env = dict(_DUMMY_ENV, SAT_SCAN_ENABLED='0')
    with patch.dict(os.environ, env):
        with patch('app._startup', return_value=None):
            # Force a fresh import with SAT_SCAN_ENABLED=0
            if 'app' in sys.modules:
                del sys.modules['app']
            import app as app_module

    # Patch the module-level constant directly so template rendering picks it up
    app_module.SAT_SCAN_ENABLED = False
    # Also patch the key constants derived from env
    app_module.FIRMS_KEY       = 'dummy-firms'
    app_module.WINDY_KEY       = 'dummy-windy'
    app_module.AISSTREAM_KEY   = 'dummy-aisstream'
    app_module.WINDY_MAP_KEY   = 'dummy-windy-map'
    app_module.WINDY_POINT_KEY = 'dummy-windy-point'

    flask_app = app_module.app
    flask_app.config['TESTING'] = True
    flask_app.config['DEBUG']   = False
    return flask_app.test_client()


@pytest.fixture(scope='session')
def mobile_client(app_client):
    """
    Wraps app_client to send requests with a mobile User-Agent header.
    Returns a helper that calls app_client.get() with the mobile UA set.
    """
    class MobileClient:
        MOBILE_UA = 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1'
        def get(self, path, **kwargs):
            kwargs.setdefault('headers', {})['User-Agent'] = self.MOBILE_UA
            return app_client.get(path, **kwargs)
    return MobileClient()


@pytest.fixture(scope='session')
def app_client_probe():
    """
    Flask test client with SAT_SCAN_ENABLED=True.

    A separate import (after clearing sys.modules) ensures the module-level
    constant is set correctly for this fixture's lifetime.
    """
    env = dict(_DUMMY_ENV, SAT_SCAN_ENABLED='1')
    with patch.dict(os.environ, env):
        with patch('app._startup', return_value=None):
            if 'app' in sys.modules:
                del sys.modules['app']
            import app as app_module

    # Patch the module-level constant directly
    app_module.SAT_SCAN_ENABLED = True
    app_module.FIRMS_KEY        = 'dummy-firms'
    app_module.WINDY_KEY        = 'dummy-windy'
    app_module.AISSTREAM_KEY    = 'dummy-aisstream'
    app_module.WINDY_MAP_KEY    = 'dummy-windy-map'
    app_module.WINDY_POINT_KEY  = 'dummy-windy-point'

    flask_app = app_module.app
    flask_app.config['TESTING'] = True
    flask_app.config['DEBUG']   = False
    return flask_app.test_client()
