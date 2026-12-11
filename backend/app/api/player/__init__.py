"""Player API, owned by Chat 2 (player). See WORKSPLIT.md.

- `router`     REST endpoints under /api/...  Not /api/auth, /api/admin, /api/health, /api/settings,
               /api/content or /api/rounds/verify: those belong to Chat 1.
- `ws_router`  WebSocket endpoints under /ws/...

main.py already mounts both. Add one module per area (bets.py, orders.py, rewards.py, ...) and include
its router here, for example `router.include_router(bets.router)`. Do not edit main.py.

    me.py          GET/PATCH /api/me, POST /api/me/password
    inbox.py       GET /api/messages, POST /api/messages/{id}/read, GET /api/notices, POST /api/notices/{id}/seen
    complaints.py  GET/POST /api/complaints
    invites.py     GET /api/invites
"""

from fastapi import APIRouter

from app.api.player import complaints, game, inbox, invites, me, rewards, ws

router = APIRouter(prefix="/api")
router.include_router(me.router)
router.include_router(inbox.router)
router.include_router(complaints.router)
router.include_router(invites.router)
router.include_router(rewards.router)
router.include_router(game.router)

ws_router = APIRouter()
ws_router.include_router(ws.router)
