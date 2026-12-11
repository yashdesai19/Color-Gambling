from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import admin, auth, health, player, public, rounds
from app.core.config import get_settings
from app.core.db import dispose_engine, init_engine
from app.core.errors import install_error_handlers
from app.core.redis import close_redis
from app.services import events
from app.services.auth import seed_default_admin
from app.services.scheduler import Scheduler


def create_app() -> FastAPI:
    settings = get_settings()
    settings.check_production_safety()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        init_engine()
        await seed_default_admin()
        scheduler = Scheduler()
        if settings.SCHEDULER_ENABLED:
            scheduler.start()
        yield
        await scheduler.stop()
        await events.drain()
        await dispose_engine()
        await close_redis()

    app = FastAPI(
        title="ColorRush API",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/api/docs" if settings.ENV != "prod" else None,
        openapi_url="/api/openapi.json" if settings.ENV != "prod" else None,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    install_error_handlers(app)
    app.include_router(health.router)
    app.include_router(auth.router)  # /api/auth/...   Chat 1
    app.include_router(rounds.router)  # /api/rounds/verify   Chat 1
    app.include_router(public.router)  # /api/settings, /api/content   Chat 1
    app.include_router(admin.router)  # /api/admin/...  Chat 1
    app.include_router(player.router)  # /api/...        Chat 2
    app.include_router(player.ws_router)  # /ws/...      Chat 2
    return app


app = create_app()
