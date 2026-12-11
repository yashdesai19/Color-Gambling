"""Admin 8c: Complaints, Messages, Notices, Admin accounts, Audit log. Owned by Chat 1."""

from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import StringConstraints
from sqlalchemy import delete, func, select

from app.api.admin.common import ListQuery, list_query, page_out, paginate
from app.api.admin.users import ms
from app.api.deps import Client, DbSession, require
from app.core.errors import AppError, Conflict, NotFound
from app.core.security import hash_password
from app.models import Admin, AuditLog, Complaint, Message, MessageRead, MessageRecipient, Notice, User
from app.models.enums import AdminRole, Audience, ComplaintStatus, NoticeType
from app.permissions import ROLES, Section
from app.schemas.common import ApiModel, from_ms
from app.services import audit, events
from app.services.auth import revoke_all_sessions

router = APIRouter(tags=["admin support"])
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Body = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]


# ---------------------------------------------------------------- complaints

def _complaint(c: Complaint, mobile: str) -> dict:
    return {"id": c.id, "userId": c.user_id, "mobile": mobile, "type": c.type, "outId": c.out_id,
            "whatsapp": c.whatsapp, "description": c.description, "status": c.status.value, "reply": c.reply,
            "repliedAt": ms(c.replied_at), "createdAt": ms(c.created_at)}


@router.get("/complaints")
async def complaints(_: Annotated[Admin, require(Section.complaints)], session: DbSession,
                     q: Annotated[ListQuery, Depends(list_query)],
                     status: Literal["wait", "completed"] | None = None, user_id: int | None = None):
    stmt = select(Complaint, User.mobile).join(User, User.id == Complaint.user_id)
    if status:
        stmt = stmt.where(Complaint.status == ComplaintStatus(status))
    if user_id:
        stmt = stmt.where(Complaint.user_id == user_id)
    async with session.begin():
        rows, total = await paginate(session, stmt, q, {"createdAt": Complaint.id}, Complaint.id)
        waiting = await session.scalar(select(func.count()).select_from(Complaint)
                                       .where(Complaint.status == ComplaintStatus.wait))
    return page_out([_complaint(c, m) for c, m in rows], total, q, waiting=waiting)


class ReplyIn(ApiModel):
    reply: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = "Resolved"


async def _set_complaint(session, cid: int, status: ComplaintStatus, admin: Admin, ip: str, reply: str | None = None):
    c = await session.get(Complaint, cid, with_for_update=True)
    if c is None:
        raise NotFound("Complaint not found")
    c.status = status
    if reply is not None:
        c.reply, c.replied_at, c.replied_by = reply or "Resolved", datetime.now(UTC), admin.id
    audit.record(session, admin_id=admin.id, action=f"complaint {status.value}", target=f"complaint {cid}", ip=ip)
    return c


@router.post("/complaints/{cid}/reply")
async def reply_complaint(cid: int, body: ReplyIn, admin: Annotated[Admin, require(Section.complaints, write=True)],
                          session: DbSession, client: Client):
    """Reply and mark completed."""
    async with session.begin():
        c = await _set_complaint(session, cid, ComplaintStatus.completed, admin, client.ip, body.reply)
        mobile = await session.scalar(select(User.mobile).where(User.id == c.user_id))
    return _complaint(c, mobile)


@router.post("/complaints/{cid}/reopen")
async def reopen_complaint(cid: int, admin: Annotated[Admin, require(Section.complaints, write=True)],
                           session: DbSession, client: Client):
    async with session.begin():
        c = await _set_complaint(session, cid, ComplaintStatus.wait, admin, client.ip)
        mobile = await session.scalar(select(User.mobile).where(User.id == c.user_id))
    return _complaint(c, mobile)


# ---------------------------------------------------------------- messages

class MessageIn(ApiModel):
    to: Literal["all"] | list[Annotated[str, StringConstraints(pattern=r"^\d{10}$")]] = "all"
    title: Title
    body: Body


@router.get("/messages")
async def messages(_: Annotated[Admin, require(Section.messages)], session: DbSession,
                   q: Annotated[ListQuery, Depends(list_query)]):
    reads = select(func.count()).where(MessageRead.message_id == Message.id).scalar_subquery()
    recips = select(func.count()).where(MessageRecipient.message_id == Message.id).scalar_subquery()
    async with session.begin():
        rows, total = await paginate(session, select(Message, reads, recips), q, {"at": Message.id}, Message.id)
        users = await session.scalar(select(func.count()).select_from(User).where(User.deleted_at.is_(None)))
    return page_out([{"id": m.id, "title": m.title, "body": m.body, "audience": m.audience.value,
                      "reach": users if m.audience is Audience.all else n_to, "read": n_read, "at": ms(m.created_at)}
                     for m, n_read, n_to in rows], total, q)


@router.post("/messages", status_code=201)
async def send_message(body: MessageIn, admin: Annotated[Admin, require(Section.messages, write=True)],
                       session: DbSession, client: Client):
    async with session.begin():
        ids: list[int] = []
        if body.to != "all":
            ids = list((await session.scalars(select(User.id).where(User.mobile.in_(body.to),
                                                                    User.deleted_at.is_(None)))).all())
            if not ids:
                raise AppError("No registered mobiles in the list", code="VALIDATION_ERROR", status=422)
        msg = Message(audience=Audience.all if body.to == "all" else Audience.list, title=body.title, body=body.body,
                      created_by=admin.id)
        session.add(msg)
        await session.flush()
        session.add_all([MessageRecipient(message_id=msg.id, user_id=i) for i in ids])
        audit.record(session, admin_id=admin.id, action=f"message to {'all users' if not ids else f'{len(ids)} users'}",
                     target=body.title, ip=client.ip)
    event = {"type": "message_new", "id": msg.id, "title": msg.title}
    if ids:
        for i in ids:
            await events.publish_user(i, event)
    else:
        await events.publish_all(event)
    return {"id": msg.id, "recipients": len(ids) or "all"}


@router.delete("/messages/{mid}")
async def delete_message(mid: int, admin: Annotated[Admin, require(Section.messages, write=True)],
                         session: DbSession, client: Client):
    async with session.begin():
        if (await session.execute(delete(Message).where(Message.id == mid))).rowcount == 0:
            raise NotFound("Message not found")
        audit.record(session, admin_id=admin.id, action="message deleted", target=f"message {mid}", ip=client.ip)
    return {"ok": True}


# ---------------------------------------------------------------- notices

def _notice(n: Notice) -> dict:
    return {"id": n.id, "type": n.type.value, "title": n.title, "body": n.body, "startAt": ms(n.start_at),
            "endAt": ms(n.end_at), "active": n.active, "at": ms(n.created_at)}


class NoticeIn(ApiModel):
    type: Literal["bell", "popup"] = "bell"
    title: Title
    body: Annotated[str, StringConstraints(max_length=5000)] = ""
    start_at: int | None = None
    end_at: int | None = None


@router.get("/notices")
async def notices(_: Annotated[Admin, require(Section.notices)], session: DbSession):
    async with session.begin():
        rows = (await session.scalars(select(Notice).order_by(Notice.id.desc()))).all()
    return [_notice(n) for n in rows]


@router.post("/notices", status_code=201)
async def create_notice(body: NoticeIn, admin: Annotated[Admin, require(Section.notices, write=True)],
                        session: DbSession, client: Client):
    if body.start_at and body.end_at and body.end_at <= body.start_at:
        raise AppError("The end must be after the start", code="VALIDATION_ERROR", status=422)
    async with session.begin():
        n = Notice(type=NoticeType(body.type), title=body.title, body=body.body, active=True,
                   start_at=from_ms(body.start_at) if body.start_at else None,
                   end_at=from_ms(body.end_at) if body.end_at else None)
        session.add(n)
        await session.flush()
        audit.record(session, admin_id=admin.id, action=f"notice added: {body.title}", ip=client.ip)
    await events.publish_all({"type": "notice_new"})
    return _notice(n)


class NoticePatch(ApiModel):
    active: bool


@router.patch("/notices/{nid}")
async def toggle_notice(nid: int, body: NoticePatch, admin: Annotated[Admin, require(Section.notices, write=True)],
                        session: DbSession, client: Client):
    async with session.begin():
        n = await session.get(Notice, nid, with_for_update=True)
        if n is None:
            raise NotFound("Notice not found")
        n.active = body.active
        audit.record(session, admin_id=admin.id, action=f"notice {'shown' if body.active else 'hidden'}: {n.title}",
                     ip=client.ip)
    await events.publish_all({"type": "notice_new"})
    return _notice(n)


@router.delete("/notices/{nid}")
async def delete_notice(nid: int, admin: Annotated[Admin, require(Section.notices, write=True)],
                        session: DbSession, client: Client):
    async with session.begin():
        if (await session.execute(delete(Notice).where(Notice.id == nid))).rowcount == 0:
            raise NotFound("Notice not found")
        audit.record(session, admin_id=admin.id, action="notice deleted", target=f"notice {nid}", ip=client.ip)
    return {"ok": True}


# ---------------------------------------------------------------- admin accounts

def _admin(a: Admin) -> dict:
    return {"id": a.id, "username": a.username, "role": a.role.value, "roleLabel": ROLES[a.role].label,
            "active": a.active, "createdAt": ms(a.created_at)}


class AdminIn(ApiModel):
    username: Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, pattern=r"^[A-Za-z0-9_.]{3,20}$")]
    password: Annotated[str, StringConstraints(min_length=6, max_length=72)]
    role: AdminRole = AdminRole.support


class AdminPatch(ApiModel):
    role: AdminRole | None = None
    active: bool | None = None
    password: Annotated[str, StringConstraints(min_length=6, max_length=72)] | None = None


Supers = Annotated[Admin, require(Section.admins, write=True)]


@router.get("/admins")
async def admins(_: Annotated[Admin, require(Section.admins)], session: DbSession):
    async with session.begin():
        return [_admin(a) for a in (await session.scalars(select(Admin).order_by(Admin.id))).all()]


@router.post("/admins", status_code=201)
async def create_admin(body: AdminIn, me: Supers, session: DbSession, client: Client):
    pw = await hash_password(body.password)
    async with session.begin():
        if await session.scalar(select(Admin.id).where(Admin.username == body.username)):
            raise Conflict("Username already exists")
        a = Admin(username=body.username, password_hash=pw, role=body.role, active=True)
        session.add(a)
        await session.flush()
        audit.record(session, admin_id=me.id, action=f"admin created: {a.username} ({a.role.value})", ip=client.ip)
    return _admin(a)


async def _supers_left(session, excluding: int) -> int:
    return await session.scalar(select(func.count()).select_from(Admin).where(
        Admin.role == AdminRole.super, Admin.active.is_(True), Admin.id != excluding))


@router.patch("/admins/{aid}")
async def update_admin(aid: int, body: AdminPatch, me: Supers, session: DbSession, client: Client):
    pw = await hash_password(body.password) if body.password else None
    async with session.begin():
        await session.execute(select(Admin).where(Admin.role == AdminRole.super).with_for_update())
        a = await session.get(Admin, aid)
        if a is None:
            raise NotFound("Admin not found")
        demoting = a.role is AdminRole.super and a.active and (
            (body.role and body.role is not AdminRole.super) or body.active is False)
        if demoting and await _supers_left(session, a.id) == 0:
            raise Conflict("Keep at least one active Super Admin")
        changed = []
        if body.role and body.role is not a.role:
            a.role = body.role
            changed.append(f"role {body.role.value}")
        if body.active is not None and body.active != a.active:
            a.active = body.active
            changed.append("enabled" if body.active else "disabled")
        if pw:
            a.password_hash = pw
            changed.append("password")
        if changed:  # any change ends the admin's sessions, so new rights apply at once
            a.token_version += 1
            await revoke_all_sessions(session, aud="admin", principal_id=a.id)
            audit.record(session, admin_id=me.id, action=f"admin {a.username}: {', '.join(changed)}", ip=client.ip)
    return _admin(a)


@router.delete("/admins/{aid}")
async def delete_admin(aid: int, me: Supers, session: DbSession, client: Client):
    """Admins are deactivated, not erased, so the audit log keeps its names."""
    if aid == me.id:
        raise Conflict("You cannot delete your own account")
    async with session.begin():
        a = await session.get(Admin, aid, with_for_update=True)
        if a is None:
            raise NotFound("Admin not found")
        if a.role is AdminRole.super and a.active and await _supers_left(session, a.id) == 0:
            raise Conflict("Keep at least one active Super Admin")
        a.active = False
        a.token_version += 1
        await revoke_all_sessions(session, aud="admin", principal_id=a.id)
        audit.record(session, admin_id=me.id, action=f"admin deleted: {a.username}", ip=client.ip)
    return {"ok": True}


# ---------------------------------------------------------------- audit log

@router.get("/audit")
async def audit_log(_: Annotated[Admin, require(Section.audit_log)], session: DbSession,
                    q: Annotated[ListQuery, Depends(list_query)],
                    search: Annotated[str | None, Query(max_length=60)] = None, admin_id: int | None = None):
    stmt = select(AuditLog, Admin.username).outerjoin(Admin, Admin.id == AuditLog.admin_id)
    if search:
        stmt = stmt.where(AuditLog.action.ilike(f"%{search}%") | AuditLog.target.ilike(f"%{search}%"))
    if admin_id:
        stmt = stmt.where(AuditLog.admin_id == admin_id)
    async with session.begin():
        rows, total = await paginate(session, stmt, q, {"at": AuditLog.id}, AuditLog.id)
    return page_out([{"id": r.id, "at": ms(r.created_at), "adminId": r.admin_id, "admin": u, "action": r.action,
                      "target": r.target, "details": r.details, "ip": r.ip} for r, u in rows], total, q)


