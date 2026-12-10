"""The ledger: the ONLY place where coin balances change. Owned by Chat 1 (see WORKSPLIT.md, "Hard rules").

    async with session.begin():
        ...the row change the coins belong to (bet, claim, refund)...
        new_balance = await move_coins(session, user_id, Decimal("-50"), LedgerType.bet, ref="sky:20261210001")

One call = one atomic `UPDATE wallets ... WHERE balance + delta >= 0 RETURNING balance` plus one append-only ledger
row, in the caller's transaction. A debit larger than the balance raises InsufficientBalance and changes nothing,
so concurrent debits can never overspend. After the transaction commits, a `balance` event is published to the
user's channel automatically (nothing is published if it rolls back).

Rules for callers
- Call inside `async with session.begin():` (a top-level transaction, not begin_nested).
- Amounts are Decimal (or int) with at most 2 decimals; never float.
- Moving coins for several users in one transaction: go in ascending user_id order (no deadlocks).
"""

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from sqlalchemy import event, func, insert, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import LedgerEntry, Wallet
from app.models.enums import LedgerType
from app.services import events

_CENT = Decimal("0.01")
_EVENTS_KEY = "ledger.balance_events"
_wallets = Wallet.__table__
_ledger = LedgerEntry.__table__


class InsufficientBalance(AppError):
    code, default_message = "INSUFFICIENT_BALANCE", "Insufficient balance"


def _amount(delta: Decimal | int) -> Decimal:
    if isinstance(delta, bool) or not isinstance(delta, Decimal | int):
        raise TypeError("coin amounts must be Decimal or int, never float")
    value = Decimal(delta)
    if not value.is_finite() or value != value.quantize(_CENT):
        raise ValueError(f"coin amounts have at most 2 decimals, got {value}")
    if value == 0:
        raise ValueError("a coin move needs a non-zero amount")
    return value


def _staked_after(kind: LedgerType, value: Decimal) -> Any:
    """Lifetime stake (VIP): bets add the stake, refunds of bets take it back."""
    if kind is LedgerType.bet:
        return _wallets.c.total_staked - value  # value is negative for a bet
    if kind is LedgerType.refund:
        return func.greatest(_wallets.c.total_staked - value, 0)
    return _wallets.c.total_staked


async def move_coins(
    session: AsyncSession,
    user_id: int,
    delta: Decimal | int,
    type: LedgerType,
    ref: str = "",
    admin_id: int | None = None,
) -> Decimal:
    """Add (delta > 0) or take (delta < 0) coins and write the ledger row. Returns the new balance."""
    kind = LedgerType(type)
    value = _amount(delta)
    if len(ref) > 200:
        raise ValueError("ledger ref is limited to 200 characters")
    if not session.in_transaction() or session.in_nested_transaction():
        raise RuntimeError("move_coins must run inside `async with session.begin():` (not a savepoint)")

    balance = await session.scalar(
        update(_wallets)
        .where(_wallets.c.user_id == user_id, _wallets.c.balance + value >= 0)
        .values(balance=_wallets.c.balance + value, total_staked=_staked_after(kind, value), updated_at=func.now())
        .returning(_wallets.c.balance)
    )
    if balance is None:
        if await session.scalar(select(_wallets.c.user_id).where(_wallets.c.user_id == user_id)) is None:
            raise AppError(f"User {user_id} has no wallet", code="WALLET_MISSING", status=500)
        raise InsufficientBalance()

    await session.execute(insert(_ledger).values(
        user_id=user_id, type=kind, delta=value, balance_after=balance, ref=ref, admin_id=admin_id,
    ))
    session.info.setdefault(_EVENTS_KEY, []).append(
        (user_id, {"type": "balance", "coins": balance, "delta": value, "reason": kind.value})
    )
    return balance


async def get_balance(session: AsyncSession, user_id: int) -> Decimal:
    balance = await session.scalar(select(_wallets.c.balance).where(_wallets.c.user_id == user_id))
    if balance is None:
        raise AppError(f"User {user_id} has no wallet", code="WALLET_MISSING", status=500)
    return balance


# ---------------------------------------------------------------- balance events after commit

@event.listens_for(Session, "after_commit")
def _publish_after_commit(session: Session) -> None:
    for user_id, payload in session.info.pop(_EVENTS_KEY, ()):
        events.schedule(events.publish_user(user_id, payload))


@event.listens_for(Session, "after_rollback")
def _forget_after_rollback(session: Session) -> None:
    session.info.pop(_EVENTS_KEY, None)


# ---------------------------------------------------------------- reconciliation

@dataclass
class Reconciliation:
    """Every balance must equal the sum of its ledger rows, and every row must continue the one before it."""

    users_checked: int
    wallet_total: Decimal
    ledger_total: Decimal
    negative_balances: int
    mismatches: list[dict[str, Any]] = field(default_factory=list)  # userId, balance, ledgerTotal, diff
    broken_rows: list[dict[str, Any]] = field(default_factory=list)  # ledgerId, userId, expected, recorded

    @property
    def ok(self) -> bool:
        return not (self.mismatches or self.broken_rows or self.negative_balances)


_MISMATCHES = text("""
    SELECT w.user_id, w.balance, COALESCE(l.total, 0) AS ledger_total
    FROM wallets w
    LEFT JOIN (SELECT user_id, SUM(delta) AS total FROM ledger GROUP BY user_id) l ON l.user_id = w.user_id
    WHERE w.balance <> COALESCE(l.total, 0)
    UNION ALL
    SELECT l.user_id, NULL, SUM(l.delta) FROM ledger l
    WHERE NOT EXISTS (SELECT 1 FROM wallets w WHERE w.user_id = l.user_id)
    GROUP BY l.user_id
    ORDER BY 1
    LIMIT :limit
""")

_BROKEN_ROWS = text("""
    SELECT id, user_id, expected, balance_after FROM (
        SELECT id, user_id, balance_after,
               COALESCE(LAG(balance_after) OVER (PARTITION BY user_id ORDER BY id), 0) + delta AS expected
        FROM ledger
    ) chain
    WHERE balance_after <> expected
    ORDER BY id
    LIMIT :limit
""")


async def reconcile(session: AsyncSession, *, limit: int = 100) -> Reconciliation:
    """Check every wallet against the ledger. Read-only; safe to run any time (admin Alerts)."""
    totals = (await session.execute(text("""
        SELECT (SELECT COUNT(*) FROM wallets),
               (SELECT COALESCE(SUM(balance), 0) FROM wallets),
               (SELECT COALESCE(SUM(delta), 0) FROM ledger),
               (SELECT COUNT(*) FROM wallets WHERE balance < 0)
    """))).one()
    mismatches = [
        {"userId": u, "balance": b, "ledgerTotal": t, "diff": (b or 0) - t}
        for u, b, t in (await session.execute(_MISMATCHES, {"limit": limit})).all()
    ]
    broken = [
        {"ledgerId": i, "userId": u, "expected": e, "recorded": r}
        for i, u, e, r in (await session.execute(_BROKEN_ROWS, {"limit": limit})).all()
    ]
    return Reconciliation(
        users_checked=totals[0], wallet_total=totals[1], ledger_total=totals[2], negative_balances=totals[3],
        mismatches=mismatches, broken_rows=broken,
    )
