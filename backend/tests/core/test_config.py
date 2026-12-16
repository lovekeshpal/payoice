from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.main import create_app


def test_database_url_normalizes_neon_and_postgres_schemes() -> None:
    secret = "test-only-insecure-secret-key-at-least-32-chars"

    neon = Settings(
        database_url="postgresql://user:pass@ep-cool-123.neon.tech/neondb?sslmode=require&channel_binding=require",
        jwt_secret=secret,
        _env_file=None,
    )
    assert neon.database_url == "postgresql+asyncpg://user:pass@ep-cool-123.neon.tech/neondb?ssl=require"

    heroku_style = Settings(
        database_url="postgres://user:pass@db.example.com:5432/app",
        jwt_secret=secret,
        _env_file=None,
    )
    assert heroku_style.database_url == "postgresql+asyncpg://user:pass@db.example.com:5432/app"

    already_asyncpg = Settings(
        database_url="postgresql+asyncpg://payoice:payoice@localhost:5433/payoice",
        jwt_secret=secret,
        _env_file=None,
    )
    assert already_asyncpg.database_url == "postgresql+asyncpg://payoice:payoice@localhost:5433/payoice"


async def test_docs_disabled_in_production_and_enabled_in_staging() -> None:
    secret = "test-only-insecure-secret-key-at-least-32-chars"
    db_url = "postgresql+asyncpg://payoice:payoice@localhost:5433/payoice"

    prod_app = create_app(Settings(database_url=db_url, jwt_secret=secret, environment="production", _env_file=None))
    async with AsyncClient(transport=ASGITransport(app=prod_app), base_url="http://test") as ac:
        assert (await ac.get("/docs")).status_code == 404
        assert (await ac.get("/redoc")).status_code == 404
        assert (await ac.get("/openapi.json")).status_code == 404

    staging_app = create_app(Settings(database_url=db_url, jwt_secret=secret, environment="staging", _env_file=None))
    async with AsyncClient(transport=ASGITransport(app=staging_app), base_url="http://test") as ac:
        assert (await ac.get("/docs")).status_code == 200
        assert (await ac.get("/redoc")).status_code == 200
        assert (await ac.get("/openapi.json")).status_code == 200
