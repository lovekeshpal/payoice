from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import Settings, get_settings
from app.modules.auth.router import router as auth_router
from app.modules.business.router import router as business_router
from app.modules.clients.router import router as clients_router
from app.modules.invoices.router import router as invoices_router
from app.modules.ledger.router import router as ledger_router
from app.modules.payments.router import router as payments_router
from app.modules.share.router import router as share_router


def create_app(app_settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application."""
    cfg = app_settings or get_settings()
    is_production = cfg.environment == "production"

    application = FastAPI(
        title=cfg.app_name,
        docs_url=None if is_production else "/docs",
        redoc_url=None if is_production else "/redoc",
        openapi_url=None if is_production else "/openapi.json",
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(auth_router)
    application.include_router(business_router)
    application.include_router(clients_router)
    application.include_router(invoices_router)
    application.include_router(payments_router)
    application.include_router(ledger_router)
    application.include_router(share_router)

    @application.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "environment": cfg.environment}

    return application


settings = get_settings()
app = create_app(settings)
