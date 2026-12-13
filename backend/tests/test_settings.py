import importlib.util
from pathlib import Path

import pytest

SETTINGS_PATH = Path(__file__).resolve().parent.parent / "config" / "settings.py"


@pytest.fixture
def load_settings(monkeypatch):
    """Import a fresh copy of config/settings.py under the given environment."""

    def load(**env):
        for name in ("DEBUG", "ALLOWED_HOSTS", "CORS_ALLOWED_ORIGINS", "RENDER_EXTERNAL_HOSTNAME", "CACHE_BACKEND"):
            monkeypatch.delenv(name, raising=False)
        monkeypatch.setenv("DJANGO_SECRET_KEY", "test-secret")
        for name, value in env.items():
            monkeypatch.setenv(name, value)
        spec = importlib.util.spec_from_file_location("settings_under_test", SETTINGS_PATH)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    return load


def test_debug_is_off_unless_env_enables_it(load_settings):
    assert load_settings(DEBUG="0").DEBUG is False
    assert load_settings(DEBUG="1").DEBUG is True


def test_trusts_forwarded_proto_from_the_render_proxy(load_settings):
    assert load_settings(DEBUG="0").SECURE_PROXY_SSL_HEADER == ("HTTP_X_FORWARDED_PROTO", "https")


def test_cors_and_hosts_come_from_env(load_settings):
    s = load_settings(
        DEBUG="0",
        ALLOWED_HOSTS="api.example.com, other.example.com",
        CORS_ALLOWED_ORIGINS="https://app.vercel.app",
    )
    assert s.ALLOWED_HOSTS == ["api.example.com", "other.example.com"]
    assert s.CORS_ALLOWED_ORIGINS == ["https://app.vercel.app"]


def test_render_hostname_is_allowed_automatically(load_settings):
    s = load_settings(DEBUG="0", ALLOWED_HOSTS="api.example.com", RENDER_EXTERNAL_HOSTNAME="spotter.onrender.com")
    assert s.ALLOWED_HOSTS == ["api.example.com", "spotter.onrender.com"]


def test_secure_cookies_only_outside_debug(load_settings):
    assert load_settings(DEBUG="0").SESSION_COOKIE_SECURE is True
    assert load_settings(DEBUG="0").CSRF_COOKIE_SECURE is True
    assert load_settings(DEBUG="1").SESSION_COOKIE_SECURE is False
    assert load_settings(DEBUG="1").CSRF_COOKIE_SECURE is False


def test_cache_is_local_memory_by_default(load_settings):
    assert load_settings(DEBUG="1").CACHES["default"]["BACKEND"].endswith("LocMemCache")


def test_cache_can_be_a_shared_database_table(load_settings):
    cache = load_settings(DEBUG="0", CACHE_BACKEND="db").CACHES["default"]
    assert cache["BACKEND"] == "django.core.cache.backends.db.DatabaseCache"
    assert cache["LOCATION"] == "spotter_cache"
