"""Player API, owned by Chat 2 (player). See WORKSPLIT.md.

- `router`     REST endpoints under /api/...  Not /api/auth, /api/admin, /api/health, /api/settings,
               /api/content or /api/rounds/verify: those belong to Chat 1.
- `ws_router`  WebSocket endpoints under /ws/...

main.py already mounts both. Add one module per area (bets.py, orders.py, rewards.py, ...) and include
its router here, for example `router.include_router(bets.router)`. Do not edit main.py.
"""

from fastapi import APIRouter

router = APIRouter(prefix="/api")
ws_router = APIRouter()
