import re
from pathlib import Path

import pytest

from app.core.config import Settings


def test_settings_default_values():
    settings = Settings()
    assert settings.APP_NAME == "RepoGPT"
    assert settings.JWT_ACCESS_TTL_MINUTES == 15
    assert settings.REFRESH_TTL_DAYS == 7

    assert settings.RETRIEVAL_CANDIDATES == 50
    assert len(settings.cors_origins_list) >= 1


def test_settings_mongo_uri_fallback():
    settings = Settings(
        MONGODB_URI=None,
        MONGO_APP_USER="testuser",
        MONGO_APP_PASSWORD="testpass",
        MONGO_HOST="localhost",
        MONGO_PORT=27017,
        MONGODB_DB="testdb",
    )
    uri = settings.get_mongodb_uri()
    assert "mongodb://testuser:testpass@localhost:27017/testdb?authSource=testdb" == uri


def test_settings_redis_url_generation():
    settings = Settings(
        REDIS_URL=None,
        REDIS_PASSWORD="secretredis",
        REDIS_HOST="127.0.0.1",
        REDIS_PORT=6379,
    )
    url0 = settings.get_redis_url(db=0)
    url1 = settings.get_redis_url(db=1)
    assert url0 == "redis://:secretredis@127.0.0.1:6379/0"
    assert url1 == "redis://:secretredis@127.0.0.1:6379/1"


def test_redis_url_keeps_custom_port_and_password():
    settings = Settings(REDIS_URL="redis://:p4ss@cache.internal:6380/0")
    assert settings.get_redis_url(db=1) == "redis://:p4ss@cache.internal:6380/1"
    assert Settings(REDIS_URL="redis://redis:6379").get_redis_url(db=0) == "redis://redis:6379/0"


def test_production_rejects_placeholder_secrets():
    placeholder_jwt = (
        "default-dev-secret-key-must-be-replaced-with-64-random-bytes-in-prod-environment"
    )
    with pytest.raises(ValueError, match="Insecure default values in production for: JWT_SECRET"):
        Settings(ENVIRONMENT="production", JWT_SECRET=placeholder_jwt)


@pytest.mark.parametrize(
    "mongo",
    [
        {"MONGO_ROOT_PASSWORD": "long-random-root", "MONGO_APP_PASSWORD": "long-random-app"},
        {"MONGODB_URI": "mongodb+srv://me:pw@cluster.example.net/repogpt"},  # the two are not used
    ],
)
def test_production_accepts_real_secrets(mongo):
    settings = Settings(
        ENVIRONMENT="production",
        JWT_SECRET="x" * 64,
        ENCRYPTION_KEY="Vb3H2jUiqz0Ar1n7JTwJ0yE3c7q9Lb2cQ2QK1y0Y8hE=",
        ADMIN_PASSWORD="a-long-random-admin-password",
        GITHUB_WEBHOOK_SECRET="0123456789abcdef0123456789abcdef01234567",
        **mongo,
    )
    assert settings.ENVIRONMENT == "production"


def test_env_example_has_no_comment_behind_an_empty_value():
    """Docker Compose reads ``DOMAIN=   # comment`` as the value "# comment"."""
    text = (Path(__file__).parents[3] / ".env.example").read_text(encoding="utf-8")
    assert re.findall(r"^\w+=[ \t]+#.*$", text, flags=re.MULTILINE) == []
