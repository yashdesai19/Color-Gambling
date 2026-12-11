"""Admin API (/api/admin/...), owned by Chat 1. See WORKSPLIT.md.

One module per admin area, each included below. main.py already mounts `router`.
Dev-only routes (forcing results, Tools) are added only when ENV=dev: in production they don't exist (404).
"""

from fastapi import APIRouter

from app.api.admin import auth, bets, dashboard, money, rounds, settings, support, tools, users
from app.core.config import get_settings

router = APIRouter(prefix="/api/admin")
for module in (auth, settings, dashboard, users, bets, rounds, money, support):
    router.include_router(module.router)
if get_settings().is_dev:
    router.include_router(rounds.dev_router)
    router.include_router(tools.router)
