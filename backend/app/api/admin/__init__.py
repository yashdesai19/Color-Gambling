"""Admin API (/api/admin/...), owned by Chat 1. See WORKSPLIT.md.

One module per admin section (users.py, bets.py, ...), each included below. main.py already mounts `router`.
"""

from fastapi import APIRouter

from app.api.admin import auth, settings

router = APIRouter(prefix="/api/admin")
router.include_router(auth.router)
router.include_router(settings.router)
