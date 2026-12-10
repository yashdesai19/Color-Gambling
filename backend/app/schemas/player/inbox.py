"""Messages and notices for players (/api/messages, /api/notices), owned by Chat 2."""

from app.models.enums import NoticeType
from app.schemas.common import ApiModel, EpochMs, Page


class MessageOut(ApiModel):
    id: int
    title: str
    body: str
    at: EpochMs  # sent at
    read: bool


class MessagePage(Page[MessageOut]):
    unread: int  # all unread messages of this player, not only this page


class NoticeOut(ApiModel):
    id: int
    type: NoticeType  # "bell" (list under the bell) or "popup" (shown once, then marked seen)
    title: str
    body: str
    at: EpochMs  # published at
    seen: bool
