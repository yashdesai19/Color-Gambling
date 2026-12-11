"""Admin > Tools: DEV ONLY test helpers (registered only when ENV=dev). Super admins."""

import random
import secrets
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter
from pydantic import Field
from sqlalchemy import select

from app.api.deps import Client, DbSession, require
from app.core.db import get_sessionmaker
from app.core.security import hash_password
from app.models import Admin, User, Wallet
from app.models.enums import LedgerType
from app.permissions import Section
from app.schemas.common import ApiModel
from app.services import audit, rounds
from app.services.bets import place_bet
from app.services.ledger import InsufficientBalance, move_coins
from app.services.settings import get_game_settings

router = APIRouter(prefix="/tools", tags=["admin tools (dev only)"])
Boss = Annotated[Admin, require(Section.tools, write=True)]
PICKS = ["teal", "amber", "indigo", *range(10)]


class SeedIn(ApiModel):
    count: Annotated[int, Field(ge=1, le=50)] = 5


@router.post("/seed-users")
async def seed_users(body: SeedIn, admin: Boss, session: DbSession, client: Client):
    """Test players 90000xxxxx / password test123, with 10,000 coins each."""
    pw = await hash_password("test123")
    made = []
    async with session.begin():
        while len(made) < body.count:
            mobile = f"90000{secrets.randbelow(100000):05d}"
            if await session.scalar(select(User.id).where(User.mobile == mobile)):
                continue
            u = User(mobile=mobile, password_hash=pw, invite_code=secrets.token_hex(3).upper(),
                     nickname=f"Tester{secrets.randbelow(10000)}")
            session.add(u)
            await session.flush()
            session.add(Wallet(user_id=u.id))
            await session.flush()
            await move_coins(session, u.id, Decimal(10000), LedgerType.admin_adjust, ref="seed test user",
                             admin_id=admin.id)
            made.append(mobile)
        audit.record(session, admin_id=admin.id, action=f"seed {len(made)} test users", ip=client.ip)
    return {"mobiles": made, "password": "test123"}


@router.post("/simulate-bets")
async def simulate_bets(admin: Boss, session: DbSession, client: Client):
    """One random bet (10/50/100) per active player per open room in the current round."""
    rules = await get_game_settings()
    async with session.begin():
        ids = (await session.scalars(select(User.id).where(User.disabled.is_(False), User.deleted_at.is_(None))
                                     .limit(500))).all()
        audit.record(session, admin_id=admin.id, action="simulate bets", ip=client.ip)
    placed = 0
    for uid in ids:
        for room, cfg in rules.rooms.items():
            if not cfg.enabled:
                continue
            try:
                async with get_sessionmaker()() as s:
                    await place_bet(s, uid, room, random.choice(PICKS), Decimal(random.choice([10, 50, 100])))
                placed += 1
            except InsufficientBalance:
                continue
    return {"placed": placed}


@router.post("/settle-now")
async def settle_now(admin: Boss, session: DbSession, client: Client):
    done = await rounds.settle_due(datetime.now(UTC))
    async with session.begin():
        audit.record(session, admin_id=admin.id, action=f"settle now ({len(done)} rounds)", ip=client.ip)
    return {"settled": len(done)}
