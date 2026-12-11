"""Bets, orders and round results. Owned by Chat 2 (/api/rounds/verify is Chat 1's).

    POST /api/bets                   {room, period?, selection, amount} -> {bet, coins}
    GET  /api/bets                   my orders, ?status=pending|won|lost|void&room=
    GET  /api/rooms/{room}/round     the current round (seed hash only; never the seed or result)
    GET  /api/rooms/{room}/history   finished rounds, newest first
    GET  /api/rooms/{room}/trend     today's settled results, oldest first
    GET  /api/results?period=        one finished period in every room
"""

from typing import Annotated

from fastapi import APIRouter, Path, Query, status

from app.api.deps import CurrentUser, DbSession
from app.models.enums import BetStatus
from app.schemas.common import Page, PageParams
from app.schemas.player.game import BetIn, BetOut, BetPlaced, ResultRow, RoomId
from app.services.player import game
from app.services.rounds import RoundOut

router = APIRouter(tags=["player: game"])
Room = Annotated[RoomId, Path()]


@router.post("/bets", status_code=status.HTTP_201_CREATED)
async def place(body: BetIn, user: CurrentUser, session: DbSession) -> BetPlaced:
    return await game.bet(session, user.id, body.room, body.selection, body.amount, body.period)


@router.get("/bets")
async def my_bets(
    user: CurrentUser, session: DbSession, page: Annotated[PageParams, Query()],
    bet_status: Annotated[BetStatus | None, Query(alias="status")] = None,
    room: Annotated[RoomId | None, Query()] = None,
) -> Page[BetOut]:
    return await game.list_bets(session, user.id, page, bet_status, room)


@router.get("/rooms/{room}/round")
async def current_round(room: Room) -> RoundOut:
    return await game.current(room)


@router.get("/rooms/{room}/history")
async def history(room: Room, session: DbSession, page: Annotated[PageParams, Query()]) -> Page[RoundOut]:
    return await game.history(session, room, page)


@router.get("/rooms/{room}/trend")
async def trend(room: Room, session: DbSession) -> list[ResultRow]:
    return await game.trend(session, room)


@router.get("/results")
async def results(period: Annotated[str, Query(max_length=11)], session: DbSession) -> list[ResultRow]:
    return await game.search(session, period)
