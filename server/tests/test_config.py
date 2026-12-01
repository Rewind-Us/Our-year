from app.config import Settings


def test_settings_read_from_environment(monkeypatch):
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_ANON_KEY", "fake-anon-key")

    settings = Settings(_env_file=None)

    assert settings.app_env == "test"
    assert settings.supabase_url == "https://example.supabase.co"
    assert settings.supabase_anon_key.get_secret_value() == "fake-anon-key"


def test_settings_work_without_env_file(monkeypatch):
    for name in ["APP_ENV", "DATABASE_URL", "SUPABASE_URL", "SUPABASE_ANON_KEY", "SUPABASE_SERVICE_ROLE_KEY"]:
        monkeypatch.delenv(name, raising=False)

    settings = Settings(_env_file=None)

    assert settings.app_env == "local"
    assert settings.database_url is None
    assert settings.supabase_url is None


def test_secret_keys_are_hidden_when_printed(monkeypatch):
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "real-looking-secret")

    settings = Settings(_env_file=None)

    assert "real-looking-secret" not in repr(settings)
    assert "real-looking-secret" not in str(settings.supabase_service_role_key)
