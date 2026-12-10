"""Players who registered with my invite code (/api/invites), owned by Chat 2."""

from app.schemas.common import ApiModel, EpochMs


class InviteOut(ApiModel):
    id: int
    phone: str  # masked: 98*****210
    at: EpochMs  # registered at
