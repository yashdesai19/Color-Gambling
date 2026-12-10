"""Admin API (/api/admin/...), owned by Chat 1. See WORKSPLIT.md.

Add one module per admin section (users.py, bets.py, ...) and include its router below.
main.py already mounts `router`.
"""

from fastapi import APIRouter

router = APIRouter(prefix="/api/admin")
