"""Three sites for the demo builder, with a month of believable history.

The numbers are arranged so every kind of alert has something true to say on the day of the demo:
Whitefield runs short of cement in about two days, Hosur is behind its due date and has used more bricks than
planned, and across all three sites the godown cannot cover next week's cement. Everything is derived from the
logs below by the same service the live app uses, so the demo screen and a real one cannot disagree."""
from __future__ import annotations

import random
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Business, Item, Party, Project, ProjectLog, ProjectStock, StockMovement, Transaction
from app.projects.nlu import project_aliases
from app.services.timeutil import IST, today_ist

D = lambda x: Decimal(str(round(float(x), 3)))  # noqa: E731

SITES = [
    # name, location, client alias, budget, started days ago, due in days, progress, stage
    ("Whitefield Villa", "Whitefield", "Patil", 4800000, 70, 75, 45, "slab"),
    ("HSR Duplex", "HSR Layout", "Shalini", 3600000, 38, 110, 20, "plinth"),
    ("Hosur Warehouse", "Hosur", "Sunrise", 6200000, 120, 18, 62, "brickwork"),
]
# per site: item keyword -> (planned, daily use over the last weeks, what is at the site today)
PLAN = {
    "Whitefield Villa": {"cement": (900, 14, 26), "steel": (9000, 160, 1400), "sand": (120, 1.6, 9), "aggregate": (90, 1.2, 7), "bricks": (45000, 0, 0)},
    "HSR Duplex": {"cement": (650, 9, 60), "steel": (6500, 110, 1900), "sand": (95, 1.0, 12), "aggregate": (70, 0.8, 9)},
    "Hosur Warehouse": {"cement": (1400, 16, 70), "bricks": (60000, 1600, 5200), "blocks": (5000, 90, 600), "sand": (150, 1.4, 11)},
}
KEYS = {"cement": "Cement", "steel": "Steel", "sand": "M-Sand", "aggregate": "Aggregate", "bricks": "Bricks", "blocks": "Blocks"}
LABOUR = {"Whitefield Villa": (9, 14), "HSR Duplex": (5, 8), "Hosur Warehouse": (12, 18)}
WAGE = 750


def _ts(days_ago: int, rng: random.Random) -> datetime:
    d = today_ist() - timedelta(days=days_ago)
    return datetime.combine(d, time(rng.randint(8, 18), rng.randint(0, 59)), tzinfo=IST).astimezone(timezone.utc)


async def seed_projects(session: AsyncSession, business: Business) -> int:
    rng = random.Random("bos-sites")
    items = (await session.execute(select(Item).where(Item.business_id == business.id))).scalars().all()
    parties = (await session.execute(select(Party).where(Party.business_id == business.id))).scalars().all()

    def item(key: str) -> Item:
        return next(i for i in items if KEYS[key].lower() in i.name.lower())

    def client(alias: str) -> Party | None:
        return next((p for p in parties if alias.lower() in p.name.lower()), None)

    today = today_ist()
    n = 0
    for name, loc, who, budget, started, due_in, progress, stage in SITES:
        c = client(who)
        proj = Project(business_id=business.id, name=name, aliases=project_aliases(name, loc), client_id=c.id if c else None,
                       location=loc, budget=D(budget), progress=D(progress), stage=stage, status="active",
                       start_date=today - timedelta(days=started), due_date=today + timedelta(days=due_in), meta={"demo": True})
        proj.created_at = _ts(started, rng)
        session.add(proj)
        await session.flush()
        session.add(ProjectLog(business_id=business.id, project_id=proj.id, kind="note", note="Project started",
                               created_at=_ts(started, rng)))
        for key, (planned, rate, here_today) in PLAN[name].items():
            it = item(key)
            used = 0.0
            sent = 0.0
            window = min(45, started)
            # what was used before the window, so totals look like a job this far along
            prior_used = max(0.0, planned * progress / 100.0 - rate * window) if rate else 0.0
            if prior_used:
                sent += prior_used
                used += prior_used
                session.add(ProjectLog(business_id=business.id, project_id=proj.id, kind="send", item_id=it.id, qty=D(prior_used),
                                       amount=D(prior_used * float(it.cost_price or 0)), created_at=_ts(window + 3, rng)))
                session.add(ProjectLog(business_id=business.id, project_id=proj.id, kind="use", item_id=it.id, qty=D(prior_used),
                                       amount=D(prior_used * float(it.cost_price or 0)), created_at=_ts(window + 2, rng)))
            # the last month, day by day: sends every few days, uses most days
            stock_at_site = 0.0
            for back in range(window, 0, -1):
                if rate and rng.random() < 0.85:
                    q = round(rate * rng.uniform(0.6, 1.4), 1 if it.unit in ("ton",) else 0)
                    q = q if it.unit == "ton" else float(int(q))
                    if q > 0:
                        if stock_at_site < q:
                            top = max(q * 4, rate * 6)
                            top = round(top, 1) if it.unit == "ton" else float(int(top))
                            sent += top
                            stock_at_site += top
                            session.add(ProjectLog(business_id=business.id, project_id=proj.id, kind="send", item_id=it.id, qty=D(top),
                                                   amount=D(top * float(it.cost_price or 0)), created_at=_ts(back, rng)))
                            session.add(StockMovement(business_id=business.id, item_id=it.id, qty_delta=-D(top), kind="site",
                                                      ref_id=proj.id, created_at=_ts(back, rng)))
                        stock_at_site -= q
                        used += q
                        session.add(ProjectLog(business_id=business.id, project_id=proj.id, kind="use", item_id=it.id, qty=D(q),
                                               amount=D(q * float(it.cost_price or 0)), created_at=_ts(back, rng)))
            # end today with exactly what the story needs at the site
            gap = here_today - stock_at_site
            if gap > 0:
                sent += gap
                session.add(ProjectLog(business_id=business.id, project_id=proj.id, kind="send", item_id=it.id, qty=D(gap),
                                       amount=D(gap * float(it.cost_price or 0)), created_at=_ts(1, rng)))
            elif gap < 0:
                used += -gap
                session.add(ProjectLog(business_id=business.id, project_id=proj.id, kind="use", item_id=it.id, qty=D(-gap),
                                       amount=D(-gap * float(it.cost_price or 0)), created_at=_ts(1, rng)))
            planned_q = planned
            if name == "Hosur Warehouse" and key == "bricks":
                planned_q = round((used + here_today) / 1.09)        # 9% over the estimate: a real conversation to have
            session.add(ProjectStock(business_id=business.id, project_id=proj.id, item_id=it.id, planned=D(planned_q), sent=D(sent),
                                     used=D(used), returned=D(0), cost=D(sent * float(it.cost_price or 0))))
            n += 1
        # labour, most working days, booked as expenses so the month's profit sees them
        lo, hi = LABOUR[name]
        for back in range(min(45, started), 0, -1):
            if (today - timedelta(days=back)).weekday() == 6 or rng.random() < 0.1:
                continue
            heads = rng.randint(lo, hi)
            ts = _ts(back, rng)
            session.add(ProjectLog(business_id=business.id, project_id=proj.id, kind="labour", qty=D(heads), amount=D(heads * WAGE),
                                   note=f"{heads} workers", created_at=ts))
            session.add(Transaction(business_id=business.id, kind="expense", total=D(heads * WAGE), paid=D(heads * WAGE), mode="cash",
                                    category="labour", note=f"Labour · {name}", created_at=ts))
        # progress milestones along the way
        for pct, st, back in [(max(5, progress - 35), None, min(started, 42)), (max(5, progress - 25), None, min(started, 28)), (max(10, progress - 10), None, min(started, 14)),
                              (progress, stage, 3)]:
            session.add(ProjectLog(business_id=business.id, project_id=proj.id, kind="progress", progress=D(pct), stage=st,
                                   created_at=_ts(back, rng)))
    # what the godown bought, and from whom: so the purchase list knows who to send each order to
    from app.models import LedgerEntry, TransactionLine
    buys = [("cement", "Karnataka Cement", 400, 24), ("steel", "Deccan Steel", 6000, 21), ("sand", "Ganesh Sand", 60, 18),
            ("aggregate", "Ganesh Sand", 40, 16), ("cement", "Karnataka Cement", 450, 12), ("bricks", "Karnataka Cement", 20000, 10),
            ("blocks", "Karnataka Cement", 2000, 9), ("steel", "Deccan Steel", 5000, 6), ("cement", "Karnataka Cement", 300, 4)]
    for key, who, q, back in buys:
        it, sup = item(key), client(who)
        if not sup:
            continue
        ts = _ts(back, rng)
        amt = D(q * float(it.cost_price or 0))
        txn = Transaction(business_id=business.id, kind="purchase", party_id=sup.id, total=amt, paid=D(0), mode="credit", created_at=ts)
        txn.lines.append(TransactionLine(item_id=it.id, description=it.name, qty=D(q), unit=it.unit, unit_price=it.cost_price or 0, amount=amt))
        session.add(txn)
        await session.flush()
        sup.balance = (sup.balance or 0) - amt
        session.add(LedgerEntry(business_id=business.id, party_id=sup.id, transaction_id=txn.id, direction="credit", amount=amt,
                                balance_after=sup.balance, note="Credit purchase", created_at=ts))
        session.add(StockMovement(business_id=business.id, item_id=it.id, qty_delta=D(q), kind="purchase", transaction_id=txn.id, created_at=ts))
    # the godown after a month of sending: enough to cover one site's top-up (so a "haan" works in the demo), not a fortnight
    cement = item("cement")
    cement.stock_qty = D(160)
    await session.flush()
    return n
