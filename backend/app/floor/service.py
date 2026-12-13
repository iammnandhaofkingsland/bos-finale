"""The machine floor's books: issues, who was told, how fast they answered, and escalation when nobody did."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Business, FloorContact, IssueEvent, Machine, MachineIssue

# minutes to say "on it" before BOS goes one level up; critical also starts one level up (plant head told at once)
SLA = {"critical": 5, "high": 15, "medium": 30, "low": 120}
SKILL = {"breakdown": "mechanical", "leak": "mechanical", "heat": "mechanical", "noise": "mechanical",
         "electrical": "electrical", "safety": "safety", "quality": "quality", "material": "stores", "other": "mechanical"}
DOWN = {"safety", "breakdown", "electrical"}           # these stop the machine; the rest is a warning


def now() -> datetime:
    return datetime.now(timezone.utc)


async def vocabulary(session: AsyncSession, bid: uuid.UUID) -> list[dict]:
    rows = (await session.execute(select(Machine).where(Machine.business_id == bid).order_by(Machine.code))).scalars().all()
    return [{"id": str(m.id), "code": m.code, "name": m.name, "aliases": m.aliases or []} for m in rows]


async def contacts(session: AsyncSession, bid: uuid.UUID) -> list[FloorContact]:
    return list((await session.execute(select(FloorContact).where(FloorContact.business_id == bid, FloorContact.active.is_(True))
                                       .order_by(FloorContact.created_at))).scalars().all())


def _who_for(people: list[FloorContact], category: str, level: int) -> list[FloorContact]:
    """Level 0: the technician for this kind of fault and the shift supervisor. Level 1 adds the plant head.
    Level 2 is everyone. Safety always adds the safety officer and the plant head."""
    skill = SKILL.get(category, "mechanical")
    tech = next((p for p in people if p.role == "technician" and skill in (p.skills or [])), None) \
        or next((p for p in people if p.role == "technician"), None)
    out = [x for x in [tech, next((p for p in people if p.role == "supervisor"), None)] if x]
    if level >= 1 or category == "safety":
        out += [p for p in people if p.role == "plant_head"]
    if category == "safety":
        out += [p for p in people if p.role == "safety"]
    if level >= 2:
        out += [p for p in people if p.role in ("technician", "supervisor", "plant_head", "safety")]
    seen, uniq = set(), []
    for p in out:
        if p.id not in seen:
            seen.add(p.id)
            uniq.append(p)
    return uniq


async def _event(session, issue: MachineIssue, kind: str, who: str | None = None, role: str | None = None,
                 channel: str | None = None, detail: str | None = None, at: datetime | None = None) -> IssueEvent:
    e = IssueEvent(issue_id=issue.id, kind=kind, who=who, role=role, channel=channel, detail=detail)
    if at:
        e.created_at = at
    session.add(e)
    return e


async def _machine_status(session, machine_id) -> None:
    if not machine_id:
        return
    m = await session.get(Machine, machine_id)
    if m is None or m.status == "maintenance":
        return
    open_ = (await session.execute(select(MachineIssue).where(MachineIssue.machine_id == machine_id,
                                                               MachineIssue.status.in_(("open", "acknowledged"))))).scalars().all()
    m.status = "down" if any(i.category in DOWN for i in open_) else "warning" if open_ else "running"


async def report(session: AsyncSession, business: Business, machine: Machine | None, category: str, severity: str, text: str,
                 reported_by: str | None = None, cmd_id: uuid.UUID | None = None, at: datetime | None = None) -> tuple[MachineIssue, list[FloorContact], list]:
    n = (await session.execute(select(func.count()).select_from(MachineIssue).where(MachineIssue.business_id == business.id))).scalar() or 0
    level = 1 if severity == "critical" else 0
    issue = MachineIssue(business_id=business.id, machine_id=machine.id if machine else None, number=f"ISS-{n + 1:04d}",
                         category=category, severity=severity, status="open", text=text, reported_by=reported_by,
                         level=level, sla_minutes=SLA.get(severity, 30), command_id=cmd_id, meta={})
    if at:
        issue.created_at = at
    session.add(issue)
    await session.flush()
    await _event(session, issue, "reported", reported_by or "Operator", "operator", "voice", text[:300], at)
    people = _who_for(await contacts(session, business.id), category, level)
    if people:
        issue.assigned_id = people[0].id
    for p in people:
        ch = "call" if severity == "critical" else "whatsapp" if severity == "high" else "app"
        await _event(session, issue, "notified", p.name, p.role, ch, None, at)
    await session.flush()
    await _machine_status(session, issue.machine_id)
    return issue, people, [{"op": "floor_issue", "id": str(issue.id)}]


async def find_open(session: AsyncSession, bid: uuid.UUID, machine_id: str | None, number: str | None) -> MachineIssue | None:
    q = select(MachineIssue).where(MachineIssue.business_id == bid, MachineIssue.status.in_(("open", "acknowledged")))
    if number:
        q = q.where(MachineIssue.number == f"ISS-{int(number):04d}")
    elif machine_id:
        q = q.where(MachineIssue.machine_id == uuid.UUID(machine_id))
    return (await session.execute(q.order_by(MachineIssue.created_at.desc()).limit(1))).scalars().first()


async def acknowledge(session, issue: MachineIssue, who: str | None = None) -> list:
    before = {"status": issue.status, "acked_at": issue.acked_at.isoformat() if issue.acked_at else None}
    if issue.status == "open":
        issue.status, issue.acked_at = "acknowledged", now()
    tech = await session.get(FloorContact, issue.assigned_id) if issue.assigned_id else None
    await _event(session, issue, "acknowledged", who or (tech.name if tech else None), tech.role if tech else None, "voice")
    return [{"op": "floor_state", "id": str(issue.id), "before": before}]


async def resolve(session, issue: MachineIssue, who: str | None = None) -> tuple[int, list]:
    before = {"status": issue.status, "acked_at": issue.acked_at.isoformat() if issue.acked_at else None}
    issue.status, issue.resolved_at = "resolved", now()
    if not issue.acked_at:
        issue.acked_at = issue.resolved_at
    await _event(session, issue, "resolved", who, None, "voice")
    await session.flush()
    await _machine_status(session, issue.machine_id)
    mins = max(1, round((issue.resolved_at - _aware(issue.created_at)).total_seconds() / 60))
    return mins, [{"op": "floor_state", "id": str(issue.id), "before": before}]


def _aware(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


async def escalate_due(session: AsyncSession, bid: uuid.UUID, at: datetime | None = None) -> list[MachineIssue]:
    """Anything not answered within its time goes one level up: the plant head, then everyone. Runs on every floor
    read and from the scheduler, so an issue can never sit unanswered quietly."""
    at = at or now()
    rows = (await session.execute(select(MachineIssue).where(MachineIssue.business_id == bid, MachineIssue.status == "open",
                                                              MachineIssue.level < 2))).scalars().all()
    people = await contacts(session, bid)
    done = []
    for i in rows:
        last = (await session.execute(select(func.max(IssueEvent.created_at)).where(IssueEvent.issue_id == i.id,
                                                                                    IssueEvent.kind.in_(("reported", "escalated"))))).scalar()
        if last and at - _aware(last) >= timedelta(minutes=i.sla_minutes):
            i.level += 1
            told = {e for e in (await session.execute(select(IssueEvent.who).where(IssueEvent.issue_id == i.id,
                                                                                  IssueEvent.kind == "notified"))).scalars()}
            new = [p for p in _who_for(people, i.category, i.level) if p.name not in told]
            await _event(session, i, "escalated", None, None, None, f"no answer in {i.sla_minutes} min · level {i.level}", at)
            for p in new:
                await _event(session, i, "notified", p.name, p.role, "call", None, at)
            done.append(i)
    if done:
        await session.flush()
    return done


async def overview(session: AsyncSession, business: Business) -> dict:
    await escalate_due(session, business.id)
    machines = (await session.execute(select(Machine).where(Machine.business_id == business.id).order_by(Machine.pos_y, Machine.pos_x))).scalars().all()
    since = now() - timedelta(days=7)
    issues = (await session.execute(select(MachineIssue).where(MachineIssue.business_id == business.id,
                                                                (MachineIssue.status.in_(("open", "acknowledged"))) | (MachineIssue.created_at >= since))
                                    .order_by(MachineIssue.created_at.desc()).limit(60))).scalars().all()
    people = {p.id: p for p in await contacts(session, business.id)}
    mname = {m.id: m for m in machines}
    ids = [i.id for i in issues]
    evs = {}
    if ids:
        for e in (await session.execute(select(IssueEvent).where(IssueEvent.issue_id.in_(ids)).order_by(IssueEvent.created_at))).scalars():
            evs.setdefault(e.issue_id, []).append({"kind": e.kind, "who": e.who, "role": e.role, "channel": e.channel,
                                                   "detail": e.detail, "at": _aware(e.created_at).isoformat()})
    t0 = now()

    def row(i: MachineIssue) -> dict:
        m = mname.get(i.machine_id)
        a = people.get(i.assigned_id)
        age = int((t0 - _aware(i.created_at)).total_seconds() // 60)
        return {"id": str(i.id), "number": i.number, "machine": m.name if m else None, "code": m.code if m else None,
                "machine_id": str(i.machine_id) if i.machine_id else None, "category": i.category, "severity": i.severity,
                "status": i.status, "text": i.text, "reported_by": i.reported_by, "assigned": a.name if a else None,
                "assigned_phone": a.phone if a else None, "level": i.level, "sla_minutes": i.sla_minutes, "age_min": age,
                "overdue": i.status == "open" and age >= i.sla_minutes,
                "ack_min": int((_aware(i.acked_at) - _aware(i.created_at)).total_seconds() // 60) if i.acked_at else None,
                "fix_min": int((_aware(i.resolved_at) - _aware(i.created_at)).total_seconds() // 60) if i.resolved_at else None,
                "at": _aware(i.created_at).isoformat(), "events": evs.get(i.id, [])}

    rows = [row(i) for i in issues if i.status != "cancelled"]
    rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    open_rows = sorted([r for r in rows if r["status"] in ("open", "acknowledged")], key=lambda r: (rank[r["severity"]], -r["age_min"]))
    worst = {}
    for r in open_rows:
        if r["machine_id"] and r["machine_id"] not in worst:
            worst[r["machine_id"]] = r["severity"]
    acks = [r["ack_min"] for r in rows if r["ack_min"] is not None]
    fixes = [r["fix_min"] for r in rows if r["fix_min"] is not None]
    return {
        "machines": [{"id": str(m.id), "code": m.code, "name": m.name, "kind": m.kind, "zone": m.zone, "x": m.pos_x, "y": m.pos_y,
                      "status": m.status, "severity": worst.get(str(m.id))} for m in machines],
        "open": open_rows, "recent": [r for r in rows if r["status"] == "resolved"][:10],
        "people": [{"name": p.name, "role": p.role, "phone": p.phone, "skills": p.skills} for p in people.values()],
        "totals": {"machines": len(machines), "running": sum(m.status == "running" for m in machines),
                   "down": sum(m.status == "down" for m in machines), "warning": sum(m.status == "warning" for m in machines),
                   "open": len(open_rows), "critical": sum(r["severity"] == "critical" for r in open_rows),
                   "avg_ack_min": round(sum(acks) / len(acks)) if acks else None,
                   "avg_fix_min": round(sum(fixes) / len(fixes)) if fixes else None},
    }
