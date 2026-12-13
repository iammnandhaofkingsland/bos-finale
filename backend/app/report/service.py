"""A month of one business, worked out from its own entries.

Not a dashboard of everything that can be counted: a short list of what changed, why, and what to do about it,
in the order that matters to the owner. Every figure is compared with the month before — for a month still in
progress, with the same days of the month before — because "₹4.2 lakh" means nothing and "up 12% on November,
mostly cement" means something.

What is shown depends on the kind of business: a builder sees his sites, a distributor his orders, a factory its
output, a pharmacy its expiring stock. The insights are rules, not a model, so the same month always reads the same."""
from __future__ import annotations

import calendar
import uuid
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Business, Item, Order, Party, ProductionLog, Project, ProjectLog, Transaction, Trip
from app.services import kpis
from app.services.timeutil import IST, ist_date, today_ist

f = kpis.f
FIXED = {"rent", "salary", "electricity", "phone & internet", "emi", "interest"}
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def month_bounds(m: date) -> tuple[date, date]:
    first = m.replace(day=1)
    last = first.replace(day=calendar.monthrange(first.year, first.month)[1])
    return first, last


def _utc(d: date, end: bool = False) -> datetime:
    return datetime.combine(d + timedelta(days=1) if end else d, time(0, 0), tzinfo=IST).astimezone(timezone.utc)


def _pct(now: float, before: float) -> float | None:
    if not before:
        return None
    return round(100.0 * (now - before) / abs(before), 1)


async def _txns(session: AsyncSession, bid: uuid.UUID, start: date, end: date) -> list[Transaction]:
    q = select(Transaction).where(Transaction.business_id == bid, Transaction.status == "posted",
                                  Transaction.created_at >= _utc(start), Transaction.created_at < _utc(end, True))
    return list((await session.execute(q)).scalars().all())


def _totals(txns: list[Transaction]) -> dict:
    t = defaultdict(float)
    customers = set()
    for x in txns:
        if x.kind == "sale":
            sign = -1 if (x.note or "").startswith("Return") or f(x.total) < 0 else 1
            t["sales"] += f(x.total)
            t["cogs"] += f(x.cost_total)
            t["bills"] += 1 if sign > 0 else 0
            t["mode_" + (x.mode or "cash")] += f(x.total)
            if x.mode == "credit":
                t["credit_given"] += f(x.total) - f(x.paid)
            else:
                t["cash_sales"] += f(x.paid)
            if x.party_id:
                customers.add(x.party_id)
        elif x.kind == "expense":
            t["expenses"] += f(x.total)
        elif x.kind == "purchase":
            t["purchases"] += f(x.total)
        elif x.kind == "payment_in":
            t["collected"] += f(x.total)
        elif x.kind == "payment_out":
            t["paid_out"] += f(x.total)
    t["gross_profit"] = t["sales"] - t["cogs"]
    t["net_profit"] = t["gross_profit"] - t["expenses"]
    t["margin"] = round(100 * t["gross_profit"] / t["sales"], 1) if t["sales"] else 0.0
    t["avg_bill"] = round(t["sales"] / t["bills"]) if t["bills"] else 0
    t["customers"] = len(customers)
    t["cash_in"] = t["cash_sales"] + t["collected"]
    return dict(t)


async def monthly(session: AsyncSession, business: Business, month: date | None = None) -> dict:
    bid = business.id
    today = today_ist()
    month = (month or today).replace(day=1)
    first, last = month_bounds(month)
    in_progress = first <= today <= last
    upto = min(last, today) if in_progress else last
    days_done = (upto - first).days + 1
    days_total = (last - first).days + 1
    prev_first, prev_last = month_bounds(first - timedelta(days=1))
    prev_upto = min(prev_last, prev_first + timedelta(days=days_done - 1)) if in_progress else prev_last

    cur = await _txns(session, bid, first, upto)
    prev = await _txns(session, bid, prev_first, prev_upto)
    prev_full = prev if not in_progress else await _txns(session, bid, prev_first, prev_last)
    T, P = _totals(cur), _totals(prev)
    # a builder's cost of sales is the material used up at his sites, valued at cost
    for tot, a, b in ((T, first, upto), (P, prev_first, prev_upto)):
        used = await _site_material(session, bid, a, b)
        if used:
            tot["cogs"] = tot.get("cogs", 0) + used
            tot["site_material"] = used
            tot["gross_profit"] = tot.get("sales", 0) - tot["cogs"]
            tot["net_profit"] = tot["gross_profit"] - tot.get("expenses", 0)
            tot["margin"] = round(100 * tot["gross_profit"] / tot["sales"], 1) if tot.get("sales") else 0.0
    items = {i.id: i for i in (await session.execute(select(Item).where(Item.business_id == bid))).scalars().all()}
    parties = {p.id: p for p in (await session.execute(select(Party).where(Party.business_id == bid))).scalars().all()}

    # ---- the headline numbers, each against the same stretch of last month
    def head(key: str, label: str, money: bool = True, good_up: bool = True) -> dict:
        now, before = float(T.get(key, 0)), float(P.get(key, 0))
        return {"key": key, "label": label, "value": round(now, 1 if key == "margin" else 0), "prev": round(before, 1 if key == "margin" else 0),
                "change": (round(now - before, 1) if key == "margin" else _pct(now, before)), "money": money, "good_up": good_up}
    headline = [head("sales", "revenue"), head("gross_profit", "gross_profit"), head("margin", "margin", money=False),
                head("expenses", "expenses", good_up=False), head("net_profit", "net_profit"), head("cash_in", "cash_in"),
                head("credit_given", "credit_given", good_up=False), head("collected", "collected"),
                head("bills", "bills", money=False), head("avg_bill", "avg_bill"), head("customers", "customers", money=False)]

    # ---- day by day, with last month laid underneath
    by_day = defaultdict(lambda: defaultdict(float))
    for x in cur:
        d = ist_date(x.created_at)
        if x.kind == "sale":
            by_day[d]["sales"] += f(x.total)
            by_day[d]["profit"] += f(x.total) - f(x.cost_total)
        elif x.kind == "expense":
            by_day[d]["expenses"] += f(x.total)
    prev_by_day = defaultdict(float)
    for x in prev_full:
        if x.kind == "sale":
            prev_by_day[(ist_date(x.created_at) - prev_first).days] += f(x.total)
    series = []
    for k in range(days_total):
        d = first + timedelta(days=k)
        row = {"date": d.isoformat(), "day": k + 1, "prev_sales": round(prev_by_day.get(k, 0))}
        if d <= upto:
            row.update(sales=round(by_day[d]["sales"]), profit=round(by_day[d]["profit"]), expenses=round(by_day[d]["expenses"]))
        series.append(row)

    # ---- where the month will land
    projection = None
    if in_progress and days_done >= 3:
        projected = T.get("sales", 0) / days_done * days_total
        # fixed costs are paid once a month, early; everything else runs with the days
        fixed = sum(f(x.total) for x in cur if x.kind == "expense" and (x.category or "") in FIXED)
        variable = T.get("expenses", 0) - fixed
        net = T.get("gross_profit", 0) / days_done * days_total - fixed - variable / days_done * days_total
        projection = {"sales": round(projected), "prev_month_sales": round(_totals(prev_full).get("sales", 0)),
                      "change": _pct(projected, _totals(prev_full).get("sales", 0)), "days_left": days_total - days_done,
                      "net_profit": round(net), "fixed_paid": round(fixed)}

    # ---- which days of the week sell
    wd_sum, wd_n = defaultdict(float), defaultdict(set)
    for x in cur + prev_full:
        if x.kind == "sale":
            d = ist_date(x.created_at)
            wd_sum[d.weekday()] += f(x.total)
            wd_n[d.weekday()].add(d)
    weekdays = [{"day": WEEKDAYS[k], "avg": round(wd_sum[k] / len(wd_n[k])) if wd_n[k] else 0} for k in range(7)]
    hours = defaultdict(float)
    for x in cur:
        if x.kind == "sale":
            hours[x.created_at.astimezone(IST).hour] += f(x.total)
    busiest_hour = max(hours, key=hours.get) if hours else None

    # ---- items: what sold, what earned, what did not move
    sold = defaultdict(lambda: {"qty": 0.0, "revenue": 0.0, "cost": 0.0})
    prev_sold = defaultdict(float)
    for x in cur:
        if x.kind == "sale":
            for ln in x.lines:
                if ln.item_id:
                    s = sold[ln.item_id]
                    s["qty"] += f(ln.qty); s["revenue"] += f(ln.amount); s["cost"] += f(ln.cost_amount)
    for x in prev:
        if x.kind == "sale":
            for ln in x.lines:
                if ln.item_id:
                    prev_sold[ln.item_id] += f(ln.amount)
    total_rev = sum(s["revenue"] for s in sold.values()) or 1
    item_rows = []
    for iid, s in sold.items():
        it = items.get(iid)
        if not it:
            continue
        profit = s["revenue"] - s["cost"]
        item_rows.append({"item": it.name, "unit": it.unit, "qty": round(s["qty"], 2), "revenue": round(s["revenue"]),
                          "profit": round(profit), "margin": round(100 * profit / s["revenue"], 1) if s["revenue"] else 0,
                          "share": round(100 * s["revenue"] / total_rev, 1), "change": _pct(s["revenue"], prev_sold.get(iid, 0))})
    top_items = sorted(item_rows, key=lambda r: -r["revenue"])[:8]
    best_margin = sorted([r for r in item_rows if r["revenue"] > 0.02 * total_rev], key=lambda r: -r["margin"])[:5]
    sold_ids = set(sold)
    slow = []
    for it in items.values():
        if (it.meta or {}).get("service") or (it.meta or {}).get("hidden"):
            continue
        stock = f(it.stock_qty)
        if stock > 0 and it.id not in sold_ids and it.category not in ("Raw material", "Trims", "Packaging") \
                and business.type != "builder":
            slow.append({"item": it.name, "unit": it.unit, "stock": stock, "value": round(stock * f(it.cost_price))})
    slow.sort(key=lambda r: -r["value"])
    cover = []
    for iid, s in sold.items():
        it = items.get(iid)
        if not it or (it.meta or {}).get("service"):
            continue
        rate = s["qty"] / days_done
        if rate > 0:
            days = f(it.stock_qty) / rate
            if days < 7:
                cover.append({"item": it.name, "unit": it.unit, "stock": f(it.stock_qty), "days": round(days, 1),
                              "suggest": max(0, round(rate * 14 - f(it.stock_qty)))})
    cover.sort(key=lambda r: r["days"])

    # ---- how she was paid
    pay_mix = []
    for m in ("cash", "upi", "credit", "bank", "card"):
        v = T.get("mode_" + m, 0)
        if v:
            pay_mix.append({"mode": m, "amount": round(v), "share": round(100 * v / T["sales"], 1) if T.get("sales") else 0})

    # ---- customers
    by_cust = defaultdict(float)
    for x in cur:
        if x.kind == "sale" and x.party_id:
            by_cust[x.party_id] += f(x.total)
    earlier = {x.party_id for x in prev_full if x.kind == "sale" and x.party_id}
    top_customers = [{"name": parties[pid].name, "revenue": round(v), "share": round(100 * v / T["sales"], 1) if T.get("sales") else 0,
                      "new": pid not in earlier} for pid, v in sorted(by_cust.items(), key=lambda kv: -kv[1])[:6] if pid in parties]
    new_customers = len([pid for pid in by_cust if pid not in earlier])

    # ---- credit: what is owed and how old
    rec = await kpis.receivables(session, bid)
    buckets = {"0-7": 0.0, "8-30": 0.0, "31-60": 0.0, "60+": 0.0}
    for r in rec:
        k = "0-7" if r["days"] <= 7 else "8-30" if r["days"] <= 30 else "31-60" if r["days"] <= 60 else "60+"
        buckets[k] += r["balance"]
    receivable = sum(buckets.values())
    opening = receivable - T.get("credit_given", 0) + T.get("collected", 0)
    efficiency = round(100 * T.get("collected", 0) / (opening + T.get("credit_given", 0)), 1) if (opening + T.get("credit_given", 0)) > 0 else None
    dso = round(receivable / (T["sales"] / days_done)) if T.get("sales") else None
    credit = {"receivable": round(receivable), "buckets": [{"bucket": k, "amount": round(v)} for k, v in buckets.items()],
              "collection_efficiency": efficiency, "dso": dso,
              "chase": [{"name": r["name"], "balance": r["balance"], "days": r["days"], "party_id": r["party_id"],
                         "whatsapp": kpis.whatsapp_link(r["phone"], kpis.reminder_text(business.language or "en", business.name, r["name"], r["balance"], r["days"]))}
                        for r in rec[:5]]}

    # ---- expenses by category
    exp, prev_exp = defaultdict(float), defaultdict(float)
    for x in cur:
        if x.kind == "expense":
            exp[x.category or "other"] += f(x.total)
    for x in prev:
        if x.kind == "expense":
            prev_exp[x.category or "other"] += f(x.total)
    expenses = [{"category": k, "amount": round(v), "change": _pct(v, prev_exp.get(k, 0)),
                 "share": round(100 * v / T["expenses"], 1) if T.get("expenses") else 0} for k, v in sorted(exp.items(), key=lambda kv: -kv[1])]

    # ---- GST, roughly: output tax inside this month's sales
    gst_out = 0.0
    for x in cur:
        if x.kind == "sale":
            for ln in x.lines:
                r = f(ln.gst_rate)
                if r:
                    gst_out += f(ln.amount) * r / (100 + r)
    gst = {"output_tax_estimate": round(gst_out), "note": "estimate from sale prices; the GST screen has the exact return"}

    # ---- the part that depends on the kind of business
    special = await _special(session, business, first, upto, items)

    report = {"business": {"name": business.name, "type": business.type}, "month": first.strftime("%Y-%m"),
              "label": first.strftime("%B %Y"), "prev_label": prev_first.strftime("%B %Y"), "in_progress": in_progress,
              "days_done": days_done, "days_total": days_total, "compare_note": "same days of last month" if in_progress else "whole of last month",
              "headline": headline, "series": series, "projection": projection, "weekdays": weekdays,
              "busiest_hour": busiest_hour, "top_items": top_items, "best_margin": best_margin, "slow_movers": slow[:6],
              "running_out": cover[:6], "payment_mix": pay_mix, "top_customers": top_customers, "new_customers": new_customers,
              "credit": credit, "expenses": expenses, "gst": gst, "special": special}
    report["insights"] = insights(report, T, P)
    report["available_months"] = await _months(session, bid)
    return report


async def _site_material(session: AsyncSession, bid: uuid.UUID, a: date, b: date) -> float:
    rows = (await session.execute(select(ProjectLog.amount).where(ProjectLog.business_id == bid, ProjectLog.kind == "use",
                                                                  ProjectLog.voided.is_(False), ProjectLog.created_at >= _utc(a),
                                                                  ProjectLog.created_at < _utc(b, True)))).scalars().all()
    return round(sum(f(x) for x in rows))


async def _months(session: AsyncSession, bid: uuid.UUID) -> list[str]:
    first = (await session.execute(select(Transaction.created_at).where(Transaction.business_id == bid)
                                   .order_by(Transaction.created_at).limit(1))).scalar_one_or_none()
    if not first:
        return [today_ist().strftime("%Y-%m")]
    out, m = [], ist_date(first).replace(day=1)
    end = today_ist().replace(day=1)
    while m <= end:
        out.append(m.strftime("%Y-%m"))
        m = (m + timedelta(days=32)).replace(day=1)
    return out[::-1][:12]


async def _special(session: AsyncSession, business: Business, first: date, upto: date, items: dict) -> dict:
    bid, t = business.id, business.type
    a, b = _utc(first), _utc(upto, True)
    projects = (await session.execute(select(Project).where(Project.business_id == bid, Project.status != "cancelled"))).scalars().all()
    if projects:
        from app.projects import service as ps
        rows = []
        logs = (await session.execute(select(ProjectLog).where(ProjectLog.business_id == bid, ProjectLog.voided.is_(False),
                                                               ProjectLog.created_at >= a, ProjectLog.created_at < b))).scalars().all()
        for p in projects:
            mine = [lg for lg in logs if lg.project_id == p.id]
            snap = await ps.snapshot(session, business, p, items)
            prog = [lg for lg in mine if lg.kind == "progress" and lg.progress is not None]
            start_prog = min((f(lg.progress) for lg in prog), default=snap["progress"])
            rows.append({"id": str(p.id), "name": p.name, "progress": snap["progress"], "progress_gain": round(snap["progress"] - start_prog) if prog else 0,
                         "material": round(sum(f(lg.amount) for lg in mine if lg.kind == "use")),
                         "labour": round(sum(f(lg.amount) for lg in mine if lg.kind == "labour")),
                         "workers_days": round(sum(f(lg.qty) for lg in mine if lg.kind == "labour")),
                         "budget": snap["budget"], "projected": snap["projected_cost"], "spent": snap["spent"],
                         "pace": snap["pace"], "alerts": len(snap["alerts"])})
        return {"kind": "projects", "projects": rows,
                "material_month": sum(r["material"] for r in rows), "labour_month": sum(r["labour"] for r in rows)}
    if t == "wholesale":
        orders = (await session.execute(select(Order).where(Order.business_id == bid, Order.created_at >= a, Order.created_at < b))).scalars().all()
        done = [o for o in orders if o.status == "delivered"]
        return {"kind": "orders", "orders": len(orders), "delivered": len(done), "cancelled": len([o for o in orders if o.status == "cancelled"]),
                "fulfilment": round(100 * len(done) / len(orders)) if orders else None,
                "avg_order": round(sum(f(o.total) for o in orders) / len(orders)) if orders else 0}
    if t in ("manufacturing", "textile"):
        made = (await session.execute(select(ProductionLog).where(ProductionLog.business_id == bid, ProductionLog.created_at >= a,
                                                                  ProductionLog.created_at < b))).scalars().all()
        days = {ist_date(m.created_at) for m in made}
        return {"kind": "production", "units": round(sum(f(m.qty) for m in made)), "working_days": len(days),
                "per_day": round(sum(f(m.qty) for m in made) / len(days)) if days else 0}
    if t == "logistics":
        trips = (await session.execute(select(Trip).where(Trip.business_id == bid, Trip.started_at >= a, Trip.started_at < b))).scalars().all()
        return {"kind": "fleet", "trips": len(trips), "delivered": len([x for x in trips if x.status == "delivered"]),
                "freight": round(sum(f(x.freight) for x in trips))}
    if t == "medical":
        soon = []
        for it in items.values():
            exp = (it.meta or {}).get("expiry")
            if exp and f(it.stock_qty) > 0:
                d = date.fromisoformat(exp)
                if d <= today_ist() + timedelta(days=60):
                    soon.append({"item": it.name, "expiry": exp, "value": round(f(it.stock_qty) * f(it.cost_price))})
        return {"kind": "expiry", "items": sorted(soon, key=lambda r: r["expiry"])[:8], "value": sum(r["value"] for r in soon)}
    return {"kind": "shop"}


# ------------------------------------------------------------------ what it means
def insights(r: dict, T: dict, P: dict) -> list[dict]:
    """Plain findings, most important first. Each has a severity, a key the screen translates, its numbers,
    and — where there is one — the sentence the owner can say to act on it."""
    out: list[dict] = []
    sales, prev_sales = T.get("sales", 0), P.get("sales", 0)
    ch = _pct(sales, prev_sales)
    driver = next((i for i in r["top_items"] if i["change"] is not None), None)
    if ch is not None and abs(ch) >= 8:
        lead = (r["top_items"][0]["item"] if r["top_items"] else "") if ch > 0 else (driver or {}).get("item", "")
        if r["special"].get("kind") == "projects" and r["top_customers"]:
            lead = r["top_customers"][0]["name"]          # a builder's sales are bills to clients, not items
        out.append({"key": "ins_sales_up" if ch > 0 else "ins_sales_down", "tone": "good" if ch > 0 else "bad", "weight": abs(ch),
                    "p": {"pct": abs(round(ch)), "item": lead}})
    m_now, m_prev = T.get("margin", 0), P.get("margin", 0)
    if P.get("sales") and abs(m_now - m_prev) >= 2:
        out.append({"key": "ins_margin_up" if m_now > m_prev else "ins_margin_down", "tone": "good" if m_now > m_prev else "bad",
                    "weight": 30 + abs(m_now - m_prev), "p": {"now": m_now, "prev": m_prev}})
    if r["top_customers"] and r["top_customers"][0]["share"] >= 30 and len(r["top_customers"]) > 1:
        c = r["top_customers"][0]
        out.append({"key": "ins_concentration", "tone": "warn", "weight": c["share"], "p": {"name": c["name"], "pct": round(c["share"])}})
    cr = r["credit"]
    old = sum(b["amount"] for b in cr["buckets"] if b["bucket"] in ("31-60", "60+"))
    if old > 0:
        who = cr["chase"][0] if cr["chase"] else None
        out.append({"key": "ins_old_credit", "tone": "bad", "weight": 60 + min(40, old / 10000), "p": {"amount": round(old), "name": who["name"] if who else ""},
                    "say": f"{who['name']} ko reminder bhejo" if who else None, "party_id": who["party_id"] if who else None})
    if cr["collection_efficiency"] is not None and cr["collection_efficiency"] < 60 and T.get("credit_given", 0) > 0:
        out.append({"key": "ins_collection", "tone": "warn", "weight": 50, "p": {"pct": round(cr["collection_efficiency"])}})
    if T.get("credit_given", 0) and sales and T["credit_given"] / sales > 0.5 and r["business"]["type"] not in ("builder", "construction", "wholesale"):
        out.append({"key": "ins_credit_heavy", "tone": "warn", "weight": 40, "p": {"pct": round(100 * T["credit_given"] / sales)}})
    if r["running_out"]:
        x = r["running_out"][0]
        out.append({"key": "ins_running_out", "tone": "warn", "weight": 55, "p": {"item": x["item"], "days": max(1, round(x["days"])), "n": len(r["running_out"])},
                    "say": None})
    slow_value = sum(s["value"] for s in r["slow_movers"])
    if slow_value >= 2000:
        out.append({"key": "ins_slow", "tone": "warn", "weight": 25 + min(25, slow_value / 2000), "p": {"amount": slow_value, "item": r["slow_movers"][0]["item"]}})
    for e in r["expenses"][:3]:
        if e["change"] is not None and e["change"] >= 25 and e["amount"] >= 1000:
            out.append({"key": "ins_expense_up", "tone": "warn", "weight": 20 + min(30, e["change"] / 5), "p": {"category": e["category"], "pct": round(e["change"])}})
            break
    wd = [w for w in r["weekdays"] if w["avg"]]
    if len(wd) >= 5:
        best, worst = max(wd, key=lambda w: w["avg"]), min(wd, key=lambda w: w["avg"])
        if worst["avg"] and best["avg"] / worst["avg"] >= 1.4:
            out.append({"key": "ins_weekday", "tone": "info", "weight": 15, "p": {"best": best["day"], "worst": worst["day"], "x": round(best["avg"] / worst["avg"], 1)}})
    if r["projection"] and r["projection"]["change"] is not None:
        pr = r["projection"]
        out.append({"key": "ins_projection", "tone": "good" if pr["change"] >= 0 else "warn", "weight": 35,
                     "p": {"amount": pr["sales"], "pct": abs(round(pr["change"])), "dir": "up" if pr["change"] >= 0 else "down"}})
    sp = r["special"]
    if sp.get("kind") == "projects":
        for p in sp["projects"]:
            if p["budget"] and p["projected"] and p["projected"] > p["budget"]:
                out.append({"key": "ins_site_budget", "tone": "bad", "weight": 70, "p": {"name": p["name"], "pct": round(100 * (p["projected"] / p["budget"] - 1))}})
            if p["pace"] and p["pace"]["behind"] >= 15:
                out.append({"key": "ins_site_behind", "tone": "bad", "weight": 65, "p": {"name": p["name"], "behind": p["pace"]["behind"]}})
        tot = sp["material_month"] + sp["labour_month"]
        if tot:
            out.append({"key": "ins_site_costs", "tone": "info", "weight": 45, "p": {"material": sp["material_month"], "labour": sp["labour_month"],
                                                                                   "pct": round(100 * sp["labour_month"] / tot)}})
    if sp.get("kind") == "orders" and sp.get("fulfilment") is not None and sp["fulfilment"] < 85:
        out.append({"key": "ins_fulfilment", "tone": "warn", "weight": 45, "p": {"pct": sp["fulfilment"]}})
    if sp.get("kind") == "expiry" and sp.get("value"):
        out.append({"key": "ins_expiry", "tone": "warn", "weight": 50, "p": {"amount": sp["value"], "n": len(sp["items"])}})
    # rent on the 1st is not a loss: mid-month, judge the month by where it is heading
    final_net = r["projection"]["net_profit"] if r["projection"] else T.get("net_profit", 0)
    if final_net < 0 and sales:
        out.append({"key": "ins_loss", "tone": "bad", "weight": 90, "p": {"amount": abs(round(final_net))}})
    out.sort(key=lambda x: -x["weight"])
    return out[:8]
