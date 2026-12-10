"""Round periods, identical to roundAt() in the frontend's game.js (a test checks this). Owned by Chat 1.

A day is an IST day (UTC+5:30, no daylight saving) split into 480 rounds of 180 seconds.
Period = YYYYMMDD of the IST day + round number 001-480, for example "20261210001".
"""

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, timezone

ROUND_SEC = 180
ROUNDS_PER_DAY = 86400 // ROUND_SEC  # 480
IST = timezone(timedelta(hours=5, minutes=30), "IST")
_ROUND = timedelta(seconds=ROUND_SEC)
_PERIOD = re.compile(r"[0-9]{11}")


@dataclass(frozen=True)
class RoundWindow:
    period: str
    day: date  # IST day
    index: int  # 1..480
    starts_at: datetime  # UTC
    ends_at: datetime  # UTC

    def lock_at(self, lock_sec: int) -> datetime:
        """Betting closes `lock_sec` seconds before the result."""
        return self.ends_at - timedelta(seconds=lock_sec)

    def next(self) -> "RoundWindow":
        return round_at(self.ends_at)


def _aware(ts: datetime) -> datetime:
    if ts.tzinfo is None:
        raise ValueError("timestamp must be timezone-aware")
    return ts


def _window(day: date, index: int) -> RoundWindow:
    starts = datetime.combine(day, time(0), IST) + (index - 1) * _ROUND
    return RoundWindow(
        period=f"{day:%Y%m%d}{index:03d}", day=day, index=index,
        starts_at=starts.astimezone(UTC), ends_at=(starts + _ROUND).astimezone(UTC),
    )


def round_at(ts: datetime) -> RoundWindow:
    """The round that contains `ts`."""
    local = _aware(ts).astimezone(IST)
    index = (local - datetime.combine(local.date(), time(0), IST)) // _ROUND + 1
    return _window(local.date(), index)


def parse_period(period: str) -> RoundWindow:
    """'20261210001' -> its round window. Raises ValueError for anything that isn't a real period."""
    if not _PERIOD.fullmatch(period):
        raise ValueError("A period is 11 digits: YYYYMMDD + 001-480")
    day = date(int(period[:4]), int(period[4:6]), int(period[6:8]))
    index = int(period[8:])
    if not 1 <= index <= ROUNDS_PER_DAY:
        raise ValueError(f"Round number must be 001-{ROUNDS_PER_DAY}")
    return _window(day, index)


def ist_day(ts: datetime) -> date:
    """The IST calendar day of `ts` (daily bonus, sign-in streaks, luck-draw limits, reports)."""
    return _aware(ts).astimezone(IST).date()
