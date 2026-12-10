"""Admin roles and sections: the same as ROLES in frontend/src/pages/Admin.jsx (a test checks this).
Owned by Chat 1."""

from dataclasses import dataclass
from enum import StrEnum

from app.models.enums import AdminRole


class Section(StrEnum):
    dashboard = "Dashboard"
    users = "Users"
    bets = "Bets"
    rounds = "Rounds"
    ledger = "Ledger"
    reports = "Reports"
    alerts = "Alerts"
    gift_codes = "Gift Codes"
    red_envelopes = "Red Envelopes"
    referrals = "Referrals"
    luck_draw = "Luck Draw"
    complaints = "Complaints"
    messages = "Messages"
    notices = "Notices"
    content = "Content"
    settings = "Settings"
    admins = "Admins"
    audit_log = "Audit Log"
    tools = "Tools"  # dev-only endpoints


@dataclass(frozen=True)
class Role:
    label: str
    sections: tuple[Section, ...]
    write: bool


_ALL = tuple(Section)
S = Section

ROLES: dict[AdminRole, Role] = {
    AdminRole.super: Role("Super Admin", _ALL, write=True),
    AdminRole.manager: Role("Manager", tuple(s for s in _ALL if s not in (S.admins, S.tools, S.settings)), write=True),
    AdminRole.support: Role(
        "Support", (S.dashboard, S.users, S.bets, S.complaints, S.messages, S.notices, S.gift_codes), write=True
    ),
    AdminRole.viewer: Role(
        "Viewer (read-only)", (S.dashboard, S.users, S.bets, S.rounds, S.ledger, S.reports, S.alerts), write=False
    ),
}


def can(role: AdminRole, section: Section, *, write: bool = False) -> bool:
    r = ROLES[role]
    return section in r.sections and (r.write or not write)
