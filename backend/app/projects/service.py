"""Projects: the books for each site.

Every number here is derived from what the owner said — sends, uses, returns, plans, progress — and nothing is
stored that can be worked out. The godown keeps its own stock in `items.stock_qty`; a send moves material out of
it and onto the project, a return moves it back, a use only touches the project.

On top of the balances sit the things a site owner actually wants told to him: which site runs out of what and
when, how much more must go, whether a site is eating more than its estimate, what the job will cost at this
rate, and whether the godown can cover next week's needs across all sites at once."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Business, Item, Party, Project, ProjectLog, ProjectStock, StockMovement
from app.projects.nlu import project_aliases, stage_percent
from app.services.timeutil import ist_date, today_ist

D = lambda x: Decimal(str(round(float(x or 0), 3)))  # noqa: E731
RATE_WINDOW = 14          # days of use that set a site's daily burn rate
LOW_DAYS = 3              # a site with less than this many days of an item left gets an alert
COVER_DAYS = 7            # a top-up is sized to last this long
STALE_DAYS = 5            # an active site nobody has spoken about for this long gets a nudge


def f(x) -> float:
    return float(x or 0)


# ------------------------------------------------------------------ reading
async def projects(session: AsyncSession, bid: uuid.UUID, include_done: bool = False) -> list[Project]:
    q = select(Project).where(Project.business_id == bid)
    if not include_done:
        q = q.where(Project.status.in_(("active", "on_hold")))
    return list((await session.execute(q.order_by(Project.created_at))).scalars().all())


async def vocabulary(session: AsyncSession, bid: uuid.UUID) -> list[dict]:
    """Every site she can still talk about. A finished site keeps its name: material comes back from it, the
    client pays for it, and she asks about it, long after the last slab."""
    return [{"id": str(p.id), "name": p.name, "aliases": p.aliases or project_aliases(p.name, p.location), "status": p.status}
            for p in await projects(session, bid, include_done=True) if p.status != "cancelled"]


async def resolve(session: AsyncSession, bid: uuid.UUID, spoken: str | None) -> dict | None:
    """The project a name refers to, or None. Exact alias first, then the first distinctive word."""
    if not spoken:
        return None
    from app.projects.nlu import find_project
    vocab = await vocabulary(session, bid)
    hit, _ = find_project(spoken, vocab)
    if hit:
        return hit
    low = spoken.lower()
    for v in vocab:
        if low in v["name"].lower() or v["name"].lower() in low:
            return v
    return None


async def _stock_row(session: AsyncSession, bid: uuid.UUID, project_id: uuid.UUID, item_id: uuid.UUID) -> ProjectStock:
    row = (await session.execute(select(ProjectStock).where(ProjectStock.project_id == project_id,
                                                            ProjectStock.item_id == item_id))).scalar_one_or_none()
    if row is None:
        row = ProjectStock(business_id=bid, project_id=project_id, item_id=item_id, planned=D(0), sent=D(0),
                           used=D(0), returned=D(0), cost=D(0))
        session.add(row)
        await session.flush()
    return row


def at_site(r: ProjectStock) -> float:
    return f(r.sent) - f(r.used) - f(r.returned)


# ------------------------------------------------------------------ writing (each returns undo effects)
async def create(session: AsyncSession, bid: uuid.UUID, name: str, client: Party | None = None, budget: float | None = None,
                 location: str | None = None, due: date | None = None, cmd_id=None) -> tuple[Project, list[dict]]:
    p = Project(business_id=bid, name=name[:120], aliases=project_aliases(name, location), client_id=client.id if client else None,
                location=location, budget=D(budget) if budget else None, progress=D(0), status="active",
                start_date=today_ist(), due_date=due, meta={})
    session.add(p)
    await session.flush()
    session.add(ProjectLog(business_id=bid, project_id=p.id, kind="note", note="Project started", command_id=cmd_id))
    return p, [{"op": "project_new", "id": str(p.id)}]


async def move(session: AsyncSession, bid: uuid.UUID, project: Project, item: Item, qty: float, kind: str,
               cmd_id=None, when: datetime | None = None) -> tuple[dict, list[dict]]:
    """send | use | return | plan. Returns (what changed, undo effects)."""
    q = D(qty)
    row = await _stock_row(session, bid, project.id, item.id)
    effects: list[dict] = []
    before_site = at_site(row)
    if kind == "send":
        row.sent = D(f(row.sent) + f(q))
        row.cost = D(f(row.cost) + f(q) * f(item.cost_price))
        item.stock_qty = (item.stock_qty or Decimal("0")) - q
        session.add(StockMovement(business_id=bid, item_id=item.id, qty_delta=-q, kind="site", ref_id=project.id,
                                  stock_after=item.stock_qty))
        effects += [{"op": "site", "row": str(row.id), "field": "sent", "delta": f(q)},
                    {"op": "site", "row": str(row.id), "field": "cost", "delta": f(q) * f(item.cost_price)},
                    {"op": "stock", "item_id": str(item.id), "delta": -f(q)}]
    elif kind == "return":
        row.returned = D(f(row.returned) + f(q))
        row.cost = D(max(0.0, f(row.cost) - f(q) * f(item.cost_price)))
        item.stock_qty = (item.stock_qty or Decimal("0")) + q
        session.add(StockMovement(business_id=bid, item_id=item.id, qty_delta=q, kind="site", ref_id=project.id,
                                  stock_after=item.stock_qty))
        effects += [{"op": "site", "row": str(row.id), "field": "returned", "delta": f(q)},
                    {"op": "site", "row": str(row.id), "field": "cost", "delta": -f(q) * f(item.cost_price)},
                    {"op": "stock", "item_id": str(item.id), "delta": f(q)}]
    elif kind == "use":
        row.used = D(f(row.used) + f(q))
        effects.append({"op": "site", "row": str(row.id), "field": "used", "delta": f(q)})
    elif kind == "plan":
        effects.append({"op": "site", "row": str(row.id), "field": "planned", "delta": f(q) - f(row.planned)})
        row.planned = q
    log = ProjectLog(business_id=bid, project_id=project.id, kind=kind, item_id=item.id, qty=q, command_id=cmd_id,
                     amount=D(f(q) * f(item.cost_price)) if kind in ("send", "use", "return") else None)
    if when:
        log.created_at = when
    session.add(log)
    await session.flush()
    effects.append({"op": "site_log", "id": str(log.id)})
    return {"item": item.name, "unit": item.unit, "qty": f(q), "before": before_site, "at_site": at_site(row),
            "godown": f(item.stock_qty), "planned": f(row.planned), "sent": f(row.sent)}, effects


async def set_progress(session: AsyncSession, bid: uuid.UUID, project: Project, pct: float | None, stage: str | None,
                       cmd_id=None) -> tuple[dict, list[dict]]:
    before = {"progress": f(project.progress), "stage": project.stage, "status": project.status}
    if pct is None and stage:
        pct = stage_percent(stage)
    if pct is not None:
        project.progress = D(max(0.0, min(100.0, pct)))
    if stage:
        project.stage = stage
    if f(project.progress) >= 100:
        project.status, project.completed_at = "completed", datetime.now(timezone.utc)
    log = ProjectLog(business_id=bid, project_id=project.id, kind="progress", progress=project.progress, stage=stage,
                     command_id=cmd_id)
    session.add(log)
    await session.flush()
    return ({"progress": f(project.progress), "stage": project.stage, "before": before["progress"]},
            [{"op": "project_progress", "id": str(project.id), **before}, {"op": "site_log", "id": str(log.id)}])


async def labour(session: AsyncSession, bid: uuid.UUID, project: Project, amount: float, heads: float | None,
                 cmd_id=None) -> tuple[dict, list[dict]]:
    log = ProjectLog(business_id=bid, project_id=project.id, kind="labour", qty=D(heads) if heads else None,
                     amount=D(amount), command_id=cmd_id, note=f"{int(heads)} workers" if heads else None)
    session.add(log)
    await session.flush()
    return {"amount": amount, "heads": heads}, [{"op": "site_log", "id": str(log.id)}]


# ------------------------------------------------------------------ the numbers an owner wants
async def snapshot(session: AsyncSession, business: Business, project: Project, item_map: dict | None = None) -> dict:
    bid = business.id
    today = today_ist()
    rows = (await session.execute(select(ProjectStock).where(ProjectStock.project_id == project.id))).scalars().all()
    items = item_map or {i.id: i for i in (await session.execute(select(Item).where(Item.business_id == bid))).scalars().all()}
    logs = (await session.execute(select(ProjectLog).where(ProjectLog.project_id == project.id, ProjectLog.voided.is_(False))
                                  .order_by(ProjectLog.created_at.desc()))).scalars().all()
    since = datetime.now(timezone.utc) - timedelta(days=RATE_WINDOW)
    used_recent: dict[uuid.UUID, float] = {}
    first_use: dict[uuid.UUID, datetime] = {}
    for lg in logs:
        if lg.kind == "use" and lg.item_id:
            first_use[lg.item_id] = min(first_use.get(lg.item_id, lg.created_at), lg.created_at)
            if lg.created_at >= since:
                used_recent[lg.item_id] = used_recent.get(lg.item_id, 0.0) + f(lg.qty)
    lines, alerts = [], []
    sent_value = used_value = 0.0
    for r in rows:
        it = items.get(r.item_id)
        if not it:
            continue
        cost = f(it.cost_price)
        here = at_site(r)
        span = RATE_WINDOW
        if r.item_id in first_use:
            span = max(1, min(RATE_WINDOW, (datetime.now(timezone.utc) - first_use[r.item_id]).days + 1))
        rate = used_recent.get(r.item_id, 0.0) / span
        days_left = (here / rate) if rate > 0 else None
        to_send = max(0.0, f(r.planned) - f(r.sent) + f(r.returned)) if f(r.planned) else None
        over = f(r.planned) > 0 and (f(r.used) + max(here, 0)) > f(r.planned) * 1.05
        state = "ok"
        if here <= 0 and rate > 0:
            state = "out"
        elif here <= 0 and f(r.used) == 0:
            state = "planned"          # estimated, not started yet: bricks before the slab is done
        elif days_left is not None and days_left < LOW_DAYS:
            state = "low"
        if over:
            state = "over" if state == "ok" else state
        top_up = 0.0
        if rate > 0 and project.status == "active":
            top_up = max(0.0, rate * COVER_DAYS - max(here, 0))
            if to_send is not None:
                top_up = min(top_up, to_send) if to_send > 0 else top_up
            top_up = round(top_up + 0.4999) if it.unit in ("bag", "pcs", "ton", "box", "crate", "carton") else round(top_up, 1)
        sent_value += f(r.sent) * cost - f(r.returned) * cost
        used_value += f(r.used) * cost
        lines.append({"item_id": str(it.id), "item": it.name, "unit": it.unit, "planned": f(r.planned), "sent": f(r.sent),
                      "used": f(r.used), "returned": f(r.returned), "at_site": round(here, 3), "rate_per_day": round(rate, 2),
                      "days_left": round(days_left, 1) if days_left is not None else None, "to_send": to_send,
                      "godown": f(it.stock_qty), "cost_price": cost, "value_at_site": round(max(here, 0) * cost, 2),
                      "used_pct_of_plan": round(100 * f(r.used) / f(r.planned)) if f(r.planned) else None,
                      "state": state, "top_up": top_up})
        if state in ("low", "out") and project.status == "active":
            alerts.append({"kind": "site_low", "project": project.name, "project_id": str(project.id), "item": it.name,
                           "unit": it.unit, "days_left": round(days_left, 1) if days_left is not None else 0,
                           "at_site": round(max(here, 0), 2), "godown": f(it.stock_qty), "top_up": top_up,
                           "can_send": f(it.stock_qty) >= top_up > 0})
        if over:
            pct_over = round(100 * ((f(r.used) + max(here, 0)) / f(r.planned) - 1))
            alerts.append({"kind": "over_plan", "project": project.name, "project_id": str(project.id), "item": it.name,
                           "unit": it.unit, "pct": pct_over})
    labour_total = sum(f(lg.amount) for lg in logs if lg.kind == "labour")
    labour_heads_week = sum(f(lg.qty) for lg in logs if lg.kind == "labour" and lg.created_at >= datetime.now(timezone.utc) - timedelta(days=7))
    progress = f(project.progress)
    spent = used_value + labour_total
    projected = round(spent / progress * 100) if progress >= 5 else None
    budget = f(project.budget) or None
    last = logs[0].created_at if logs else project.created_at
    idle_days = (today - ist_date(last)).days if last else None
    if project.status == "active" and idle_days is not None and idle_days >= STALE_DAYS:
        alerts.append({"kind": "stale", "project": project.name, "project_id": str(project.id), "days": idle_days})
    if budget and projected and projected > budget:
        alerts.append({"kind": "over_budget", "project": project.name, "project_id": str(project.id),
                       "projected": projected, "budget": budget, "pct": round(100 * (projected / budget - 1))})
    pace = None
    if project.start_date and project.due_date and project.status == "active":
        total_days = max(1, (project.due_date - project.start_date).days)
        gone = max(0, (today - project.start_date).days)
        expected = min(100.0, 100.0 * gone / total_days)
        pace = {"expected": round(expected), "actual": round(progress), "behind": round(expected - progress)}
        if expected - progress >= 15:
            alerts.append({"kind": "behind", "project": project.name, "project_id": str(project.id),
                           "behind": round(expected - progress), "due": project.due_date.isoformat()})
    client = await session.get(Party, project.client_id) if project.client_id else None
    order = {"out": 0, "low": 1, "over": 2, "ok": 3, "planned": 4}
    lines.sort(key=lambda x: (order[x["state"]], -x["value_at_site"]))
    return {"id": str(project.id), "name": project.name, "location": project.location, "client": client.name if client else None,
            "status": project.status, "progress": round(progress), "stage": project.stage, "budget": budget,
            "start_date": project.start_date.isoformat() if project.start_date else None,
            "due_date": project.due_date.isoformat() if project.due_date else None,
            "material_sent_value": round(sent_value), "material_used_value": round(used_value), "labour": round(labour_total),
            "labour_heads_week": labour_heads_week, "spent": round(spent), "projected_cost": projected, "pace": pace,
            "idle_days": idle_days, "lines": lines, "alerts": alerts,
            "log": [_log_row(lg, items) for lg in logs[:25]]}


def _log_row(lg: ProjectLog, items: dict) -> dict:
    it = items.get(lg.item_id) if lg.item_id else None
    return {"id": str(lg.id), "kind": lg.kind, "item": it.name if it else None, "unit": it.unit if it else None,
            "qty": f(lg.qty) if lg.qty is not None else None, "amount": f(lg.amount) if lg.amount is not None else None,
            "progress": f(lg.progress) if lg.progress is not None else None, "stage": lg.stage, "note": lg.note,
            "at": lg.created_at.isoformat()}


async def overview(session: AsyncSession, business: Business) -> dict:
    """Every site at once, plus what the godown must cover across all of them next week."""
    bid = business.id
    items = {i.id: i for i in (await session.execute(select(Item).where(Item.business_id == bid))).scalars().all()}
    snaps = [await snapshot(session, business, p, items) for p in await projects(session, bid, include_done=True)]
    need: dict[str, dict] = {}
    for s in snaps:
        if s["status"] != "active":
            continue
        for ln in s["lines"]:
            if ln["rate_per_day"] > 0:
                n = need.setdefault(ln["item_id"], {"item": ln["item"], "unit": ln["unit"], "need_week": 0.0, "godown": ln["godown"], "sites": []})
                n["need_week"] += max(0.0, ln["rate_per_day"] * COVER_DAYS - max(ln["at_site"], 0))
                n["sites"].append(s["name"])
    godown_short = []
    for n in need.values():
        n["need_week"] = round(n["need_week"], 1)
        if n["need_week"] > n["godown"]:
            godown_short.append({**n, "short": round(n["need_week"] - n["godown"], 1)})
    alerts = [a for s in snaps for a in s["alerts"]]
    alerts += [{"kind": "godown_short", **g} for g in godown_short]
    # the site that needs him most comes first
    snaps.sort(key=lambda x: (x["status"] != "active", -sum(1 for a in x["alerts"] if a["kind"] in ("site_low", "over_budget", "behind")), x["name"]))
    rank = {"site_low": 0, "godown_short": 1, "over_budget": 2, "behind": 3, "over_plan": 4, "stale": 5}
    alerts.sort(key=lambda a: rank.get(a["kind"], 9))
    active = [s for s in snaps if s["status"] == "active"]
    return {"projects": snaps, "alerts": alerts, "godown_needs": sorted(need.values(), key=lambda n: -n["need_week"]),
            "totals": {"active": len(active), "completed": len([s for s in snaps if s["status"] == "completed"]),
                       "material_at_sites": round(sum(ln["value_at_site"] for s in active for ln in s["lines"])),
                       "spent": round(sum(s["spent"] for s in active)),
                       "labour_week": round(sum(s["labour_heads_week"] for s in active)),
                       "avg_progress": round(sum(s["progress"] for s in active) / len(active)) if active else 0}}
