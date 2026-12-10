import enum


class LedgerType(str, enum.Enum):
    register_bonus = "register_bonus"
    daily_bonus = "daily_bonus"
    sign_in = "sign_in"
    invite_bonus = "invite_bonus"
    bet = "bet"
    payout = "payout"
    refund = "refund"
    gift_code = "gift_code"
    envelope_out = "envelope_out"
    envelope_in = "envelope_in"
    envelope_refund = "envelope_refund"
    luck_draw = "luck_draw"
    admin_adjust = "admin_adjust"


class RoundStatus(str, enum.Enum):
    open = "open"
    locked = "locked"
    settled = "settled"
    void = "void"


class BetStatus(str, enum.Enum):
    pending = "pending"
    won = "won"
    lost = "lost"
    void = "void"


class EnvelopeStatus(str, enum.Enum):
    waiting = "waiting"
    claimed = "claimed"
    revoked = "revoked"


class ComplaintStatus(str, enum.Enum):
    wait = "wait"
    completed = "completed"


class NoticeType(str, enum.Enum):
    bell = "bell"
    popup = "popup"


class Audience(str, enum.Enum):
    all = "all"
    list = "list"


class AdminRole(str, enum.Enum):
    super = "super"
    manager = "manager"
    support = "support"
    viewer = "viewer"
