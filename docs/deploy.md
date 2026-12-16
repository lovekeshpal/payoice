# Deploying Payoice Backend to Render with Neon

The backend builds from `backend/Dockerfile`, runs `alembic upgrade head` on startup, and listens on `${PORT:-8000}` with proxy headers enabled.

## Required Environment Variables

| Variable | Description |
| :--- | :--- |
| `DATABASE_URL` | Neon PostgreSQL connection string for the target environment (`staging` or `main` Neon branch). Automatically normalized from `postgres://` or `postgresql://` to `postgresql+asyncpg://`, converting `sslmode=require` to `ssl=require` and stripping `channel_binding`. |
| `JWT_SECRET` | Random secret key (minimum 32 characters) used to sign and verify HS256 JWT access tokens. |
| `ENVIRONMENT` | Runtime environment: `staging` or `production`. In `production`, `/docs`, `/redoc`, and `/openapi.json` are disabled; `staging` keeps them enabled. |
| `COOKIE_SECURE` | Set to `true` on Render (HTTPS) so the `refresh_token` cookie is only sent over encrypted connections. |
| `CORS_ORIGINS` | JSON array of allowed frontend origin URLs (for example, `["https://staging.example.com"]`). |
| `PUBLIC_BASE_URL` | Public base URL of this API service (for example, `https://api-staging.example.com`), used to build public invoice/receipt share links. |
| `BUSINESS_TIMEZONE` | IANA timezone name used for business date boundaries such as monthly collections (default: `Asia/Kolkata`). |

## Optional & Platform Environment Variables

| Variable | Description |
| :--- | :--- |
| `PORT` | Injected automatically by Render; the container binds to `${PORT:-8000}`. |
| `ACCESS_TOKEN_MINUTES` | Lifetime of JWT access tokens in minutes (default: `15`). |
| `REFRESH_TOKEN_DAYS` | Lifetime of rotated refresh tokens and cookies in days (default: `7`). |
| `LOG_LEVEL` | Application log level (default: `INFO`). |
| `ANTHROPIC_API_KEY` | Reserved for future AI features; optional. |
| `APP_NAME` | FastAPI application title (default: `Payoice API`). |
