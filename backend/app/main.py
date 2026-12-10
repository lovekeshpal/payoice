from fastapi import FastAPI

from app.core.config import get_settings
from app.modules.clients.router import router as clients_router

settings = get_settings()
app = FastAPI(title=settings.app_name)
app.include_router(clients_router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "environment": settings.environment}
