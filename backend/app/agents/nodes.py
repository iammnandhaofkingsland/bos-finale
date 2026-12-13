"""The BOS agents. Each node is one specialist; together they turn a sentence into books that balance.

Conventions
* Every node reads (session, ctx, settings) from config["configurable"].
* Writes happen in the caller's single DB transaction: either every agent's work lands, or none does.
* Every write appends an 'effect' so the whole command can be undone exactly.
* Every node appends a 'trace' entry so the app can show the agents working, step by step."""
from __future__ import annotations

import re
import time
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from langchain_core.runnables import RunnableConfig
from sqlalchemy import func, select

from app.agents.context import load_vocabulary
from app.agents.resolve import WRITE_TYPES, build_plan, resolve_item, resolve_party
from app.agents.state import BOSState
from app.i18n.languages import LANGUAGES
from app.i18n.lexicon import ALIAS_INDEX, MODE_LABEL, display_name, unit_label
from app.i18n.replies import EXAMPLES, card_title, category_label, fmt_inr, fmt_qty, t, type_label
from app.models import (
    Delivery,
    Item,
    LedgerEntry,
    Order,
    OrderLine,
    Party,
    ProductionLog,
    ProductionOrder,
    Project,
    StockMovement,
    Transaction,
    TransactionLine,
    Trip,
    Vehicle,
)
from app.nlu.schema import ParsedAction
from app.nlu.understand import understand
from app.projects import replies as _project_replies  # noqa: F401  (registers the site replies)
from app.projects import service as projects_svc
from app.projects.replies import stage_label
from app.projects.service import vocabulary as project_vocab
from app.services import kpis
from app.services.catalog import examples_for
from app.services.timeutil import day_bounds, today_ist

D = lambda x: Decimal(str(round(float(x or 0), 3)))  # noqa: E731


def _cfg(config: RunnableConfig):
    c = config["configurable"]
    return c["session"], c["ctx"], c["settings"]


def rs(v) -> str:
    """Rupees for trace and card text: ₹1,295, and −₹706 for a loss."""
    out = fmt_inr(v)
    return f"−₹{out[1:]}" if out.startswith("-") else f"₹{out}"


def _trace(agent: str, title: str, detail: str = "", ms: int = 0, status: str = "done", icon: str = "spark") -> dict:
    return {"agent": agent, "title": title, "detail": detail, "ms": ms, "status": status, "icon": icon}


def _card(kind: str, lang: str, title_key: str, agent: str, subtitle: str = "", amount: float | None = None,
          tone: str = "neutral", icon: str = "check", meta: dict | None = None) -> dict:
    return {"id": uuid.uuid4().hex[:10], "kind": kind, "title": card_title(lang, title_key), "subtitle": subtitle,
            "amount": amount, "tone": tone, "icon": icon, "agent": agent, "meta": meta or {}}


def _lang(state: BOSState) -> str:
    lang = state.get("language") or state.get("preferred_language") or "en"
    return lang if lang in LANGUAGES else "en"


def items_text(lines: list[dict], lang: str) -> str:
    """'10 kg Rice, 5 l Cooking Oil' in English; '10 किलो चावल, 5 लीटर तेल' in Hindi."""
    parts = []
    for ln in lines:
        canon = ALIAS_INDEX.get(ln["name"].lower(), ln["name"])
        name = ln["name"]
        if lang != "en":
            local = display_name(canon, lang)
            name = local if local != canon else ln["name"]
        q = fmt_qty(ln.get("qty"))
        u = unit_label(ln.get("unit"), lang) if (q and ln.get("unit") not in ("pcs", "job", "trip")) else ""
        if lang == "en" and ln.get("qty") not in (None, 1):
            u = _PLURAL.get(u, u)              # "50 bags", not "50 bag"
        parts.append(" ".join(x for x in (q, u, name) if x))
    return ", ".join(parts)


def summary_text(p: dict, lang: str) -> str:
    if p["type"] == "issue":
        return " · ".join(x for x in [(p.get("machine") or {}).get("name"), p.get("category"), p.get("severity")] if x)
    if p["type"] == "site":
        bits = [type_label(lang, "site")]
        if p.get("project") and p["project"].get("name"):
            bits.append(p["project"]["name"])
        if p.get("lines"):
            bits.append(items_text(p["lines"], lang))
        if p.get("direction") == "labour" and p.get("total") is not None:
            bits.append(rs(p["total"]))
        return ", ".join(bits)
    bits = [type_label(lang, "return" if p.get("is_return") else p["type"])]
    if p.get("lines"):
        bits.append(items_text(p["lines"], lang))
    if p.get("party"):
        bits.append(p["party"]["name"])
    if p.get("category") and p["type"] == "expense":
        bits.append(category_label(lang, p["category"]))
    if p.get("total") is not None:
        bits.append(f"{rs(p['total'])}")
    if p.get("discount"):
        bits.append(f"−{rs(p['discount'])}")
    if p.get("days_ago"):
        bits.append(type_label(lang, "yesterday" if p["days_ago"] == 1 else "day_before"))
    if p.get("mode") and p["type"] in ("sale", "purchase", "order"):
        bits.append(MODE_LABEL.get(lang, MODE_LABEL["en"]).get(p["mode"], p["mode"]))
    return ", ".join(bits)


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def _ensure_party(session, bid: uuid.UUID, p: dict, effects: list, cards: list, replies: list, lang: str, agent: str) -> Party | None:
    info = p.get("party")
    if not info:
        return None
    if info.get("id"):
        return await session.get(Party, uuid.UUID(info["id"]))
    party = Party(business_id=bid, name=info["name"], kind=info.get("kind") or "customer",
                  aliases=[a for a in dict.fromkeys([(info.get("spoken") or "").lower(), (info.get("native") or "").lower()]) if a])
    session.add(party)
    await session.flush()
    info["id"], info["new"] = str(party.id), False
    info["created"] = True
    effects.append({"op": "created", "model": "Party", "id": str(party.id)})
    cards.append(_card("party", lang, "new_party", agent, party.name, tone="positive", icon="person_add"))
    if party.kind == "customer":
        replies.append(("new_party", {"party": party.name}))
    return party


async def _ensure_item(session, bid: uuid.UUID, ln: dict, effects: list, for_purchase: bool) -> Item:
    if ln.get("item_id"):
        return await session.get(Item, uuid.UUID(ln["item_id"]))
    price = D(ln.get("unit_price") or 0)
    item = Item(business_id=bid, name=ln["name"], unit=ln.get("unit") or "pcs", aliases=[ln.get("spoken", "").lower()],
                sale_price=None if for_purchase else price, cost_price=price if for_purchase else None,
                stock_qty=Decimal("0") if for_purchase or ln.get("qty") is None else D(ln["qty"]),
                reorder_level=Decimal("0"), meta={"created_by": "voice"})
    session.add(item)
    await session.flush()
    ln["item_id"], ln["new_item"] = str(item.id), False
    effects.append({"op": "created", "model": "Item", "id": str(item.id)})
    return item


async def _ledger(session, bid, party: Party, txn_id, direction: str, amount: float, note: str, effects: list) -> LedgerEntry:
    delta = D(amount) if direction == "debit" else -D(amount)
    party.balance = (party.balance or Decimal("0")) + delta
    party.last_activity_at = _now()
    entry = LedgerEntry(business_id=bid, party_id=party.id, transaction_id=txn_id, direction=direction, amount=D(amount),
                        balance_after=party.balance, note=note)
    session.add(entry)
    await session.flush()
    effects.append({"op": "ledger", "party_id": str(party.id), "delta": float(delta), "entry_id": str(entry.id)})
    return entry


# =========================================================================== 1. Voice agent: understand
async def understand_node(state: BOSState, config: RunnableConfig) -> dict:
    session, ctx, settings = _cfg(config)
    t0 = time.perf_counter()
    vocab = await load_vocabulary(session, ctx.business)
    u, info = await understand(state["text"], vocab, state.get("preferred_language") or ctx.user.preferred_language, settings)
    ms = int((time.perf_counter() - t0) * 1000)
    det = info["detected"]
    lang_name = LANGUAGES.get(u.language, LANGUAGES["en"]).name
    heard = f"Heard {lang_name}" + (" (mixed with English)" if det.get("mixed") else "") + (", romanised" if det.get("romanized") else "")
    engine_name = f"Claude ({info['llm']['model']})" if info["engine"] == "claude" else "BOS rules engine (offline-safe)"
    acts = ", ".join(type_label("en", a.type) if a.type != "query" else f"question: {a.metric}" for a in u.actions)
    detail = f"{heard} · {acts or 'nothing actionable'}"
    if info.get("fallback_reason"):
        detail += f" · Claude unavailable ({info['fallback_reason']}), used rules"
    return {"language": state.get("keep_language") or u.language, "normalized": u.normalized, "engine": info["engine"],
            "understanding": u.model_dump(), "nlu_info": info,
            "trace": [_trace("Voice Agent", f"Understood with {engine_name}", detail, ms, icon="mic")]}


# =========================================================================== 2. Resolver
async def resolve_node(state: BOSState, config: RunnableConfig) -> dict:
    session, ctx, _ = _cfg(config)
    t0 = time.perf_counter()
    actions = [ParsedAction(**a) for a in state["understanding"].get("actions", [])]
    plan = await build_plan(session, ctx.business, actions)
    notes = []
    for p in plan:
        if p.get("party"):
            pi = p["party"]
            if pi["new"]:
                notes.append(f"'{pi['spoken']}' is new → will add {pi['name']}")
            elif pi.get("spoken") and pi["spoken"].lower() != pi["name"].lower():
                notes.append(f"'{pi['spoken']}' → {pi['name']}" + (f" ({rs(pi['balance'])} due)" if pi['balance'] > 0 else ""))
            else:
                notes.append(pi["name"])
        for ln in p.get("lines", []):
            price = f" @ {rs(ln['unit_price'])}/{ln['unit']}" if ln.get("unit_price") else ""
            notes.append(f"'{ln['spoken']}' → {ln['name']}{price}" if not ln["new_item"] else f"'{ln['spoken']}' new item")
        if p.get("vehicle"):
            v = p["vehicle"]
            notes.append(f"{v['reg_no']}" + (f" → open trip to {v['trip_destination']}" if v.get("trip_id") else " (no open trip)"))
        if p["type"] == "production" and p.get("reference"):
            notes.append(f"→ {p['reference']}")
    ms = int((time.perf_counter() - t0) * 1000)
    if not notes:
        if actions and all(a.type == "query" for a in actions):
            who = ", ".join(a.party for a in actions if a.party)
            return {"plan": plan, "trace": [_trace("Resolver", "Question only", f"Analytics will look up {who}" if who else "Nothing to match before answering", ms, icon="link")]}
        return {"plan": plan, "trace": [_trace("Resolver", "No names to match", "", ms, icon="link")]}
    return {"plan": plan, "trace": [_trace("Resolver", "Matched names to your records", " · ".join(notes)[:300], ms, icon="link")]}


# =========================================================================== 3. Guardrail agent
async def gate_node(state: BOSState, config: RunnableConfig) -> dict:
    session, ctx, settings = _cfg(config)
    plan, lang = state.get("plan", []), _lang(state)
    real = [p for p in plan if p["type"] != "unknown"]
    if not real:
        example = (examples_for(ctx.business.type, lang) or [EXAMPLES.get(lang, EXAMPLES["en"])])[0]
        return {"status": "not_understood", "replies": [("not_understood", {"example": example})],
                "trace": [_trace("Guardrail Agent", "Nothing to record", "Asked the user to rephrase", icon="shield")]}
    for p in real:
        if p["type"] in WRITE_TYPES and not ctx.can(p["type"]):
            return {"status": "not_allowed", "replies": [("not_allowed", {})],
                    "trace": [_trace("Guardrail Agent", "Blocked by role", f"{ctx.role} cannot record {p['type']}", icon="shield", status="blocked")]}
    for p in real:
        if p["type"] not in WRITE_TYPES:
            continue
        if p["type"] == "issue":
            continue                 # a problem at a machine is logged at once: never ask an operator "are you sure?"
        if p["type"] == "site":
            stop = await _site_gate(p, state, session, ctx, lang)
            if stop:
                return stop
            continue
        reason, key = None, "confirm"
        if "amount" in p["missing"]:
            reason, key = "missing_amount", "ask_amount"
        elif "party" in p["missing"]:
            reason, key = "missing_party", "ask_party"
        elif "vehicle" in p["missing"]:
            reason, key = "missing_vehicle", "confirm"
        elif p["type"] in ("sale",) and not p.get("is_return") and any((ln.get("item_id") and not ln.get("service") and ln.get("qty") is not None
                                              and ln["qty"] > ln.get("available", 0)) for ln in p["lines"]):
            reason = "insufficient_stock"
        elif p["type"] in ("sale", "order") and any(ln.get("new_item") and not ln.get("service") for ln in p["lines"]) \
                and not state.get("confirmed"):
            reason, key = "unknown_item", "new_item_q"
        elif p["confidence"] < settings.confirm_min_confidence:
            reason = "low_confidence"
        elif (p.get("total") or 0) >= settings.confirm_above_rupees:
            reason = "high_value"
        elif p.get("party") and p["party"].get("ambiguous"):
            reason = "ambiguous_party"
        if reason:
            summ = summary_text(p, lang)
            why = {"missing_amount": "amount not said", "missing_party": "credit needs a name",
                   "low_confidence": f"confidence {p['confidence']:.2f}",
                   "high_value": f"{rs(p.get('total'))} ≥ {rs(settings.confirm_above_rupees)} limit",
                   "ambiguous_party": f"'{(p.get('party') or {}).get('spoken')}' might be {(p.get('party') or {}).get('name')}",
                   "missing_vehicle": "no vehicle number",
                   "insufficient_stock": "selling more than the stock on record",
                   "unknown_item": "an item that is not in the list yet"}[reason]
            extra = []
            if reason == "insufficient_stock":
                ln = next(ln for ln in p["lines"] if ln.get("item_id") and ln.get("qty") is not None and ln["qty"] > ln.get("available", 0))
                extra.append(("oversell", {"item": items_text([{"name": ln["name"], "qty": None}], lang), "available": f"{fmt_qty(max(ln.get('available', 0), 0))} {unit_label(ln['unit'], lang)}".strip()}))
            args = {"summary": summ}
            fresh = [ln["name"] for ln in p["lines"] if ln.get("new_item") and not ln.get("service")]
            if fresh and reason == "missing_amount" and p["type"] in ("sale", "order"):
                extra.append(("new_item_note", {"item": fresh[0]}))
            if reason == "unknown_item":
                args["item"] = next(ln["name"] for ln in p["lines"] if ln.get("new_item"))
            return {"status": "needs_confirmation",
                    "confirm": {"reason": reason, "missing": p["missing"], "idx": p["idx"], "prompt_key": key},
                    "replies": extra + [(key, args)],
                    "cards": [_card("confirm", lang, "confirm", "Guardrail Agent", summ, p.get("total"), "warning", "help")],
                    "trace": [_trace("Guardrail Agent", "Waiting for your OK", why, icon="shield", status="waiting")]}
    writes = [p for p in real if p["type"] in WRITE_TYPES and not (p["type"] in ("site", "issue") and p.get("direction") == "status")]
    if writes:
        top = max((p.get("total") or 0) for p in writes)
        detail = f"confidence ≥ {min(p['confidence'] for p in writes):.2f} · {rs(top)} under {rs(settings.confirm_above_rupees)} auto-limit · role {ctx.role}"
        return {"status": "executing", "trace": [_trace("Guardrail Agent", "Auto-approved", detail, icon="shield")]}
    return {"status": "answering", "trace": [_trace("Guardrail Agent", "Read-only question", "No records will change", icon="shield")]}


async def _site_gate(p: dict, state: BOSState, session, ctx, lang: str) -> dict | None:
    """What the guardrail must ask before a site entry is written. None when it can go straight through."""
    d = p.get("direction")
    if d == "status":
        return None
    confirmed = bool(state.get("confirmed"))
    reason, key, args, extra = None, "confirm", {"summary": summary_text(p, lang)}, []
    if d == "progress" and (p.get("progress") or 0) > 100:
        # "Whitefield 200%" is a slip of the tongue, not a finished job: ask, and write nothing
        return {"status": "not_understood", "replies": [("site_bad_pct", {"pct": fmt_qty(p["progress"]),
                                                                          "project": (p.get("project") or {}).get("name") or ""})],
                "trace": [_trace("Guardrail Agent", "Asked again", "a progress figure over 100%", icon="shield", status="waiting")]}
    if "project" in p["missing"]:
        names = [v["name"] for v in await project_vocab(session, ctx.business.id)][:2]
        reason, key, args = "missing_project", "ask_project", {"example": " / ".join(names) or "Whitefield"}
    elif "qty" in p["missing"]:
        first = next((ln for ln in p["lines"] if ln.get("qty") is None), None)
        reason, key, args = "missing_site_qty", "ask_site_qty", {"item": _say_name(first["name"]) if first else ""}
    elif "amount" in p["missing"]:
        reason, key = "missing_amount", "ask_amount"
    elif p.get("project") and p["project"]["new"] and d != "create" and not confirmed:
        reason, key, args = "unknown_project", "new_project_q", {"project": p["project"]["name"]}
    elif d in ("send", "use", "return", "plan") and any(ln.get("new_item") for ln in p["lines"]) and not confirmed:
        reason, key = "unknown_item", "new_item_q"
        args["item"] = next(ln["name"] for ln in p["lines"] if ln.get("new_item"))
    elif d == "send" and not confirmed and any(ln.get("item_id") and ln["qty"] > ln.get("available", 0) + 1e-6 for ln in p["lines"]):
        ln = next(ln for ln in p["lines"] if ln.get("item_id") and ln["qty"] > ln.get("available", 0) + 1e-6)
        reason, key = "godown_short", "site_godown_short"
        args = {"item": ln["name"], "available": f"{fmt_qty(max(ln.get('available', 0), 0))} {unit_label(ln['unit'], lang)}".strip()}
    elif d == "use" and not confirmed and p.get("project") and not p["project"]["new"] \
            and any(ln.get("item_id") and ln["qty"] > ln.get("at_site", 0) + 1e-6 for ln in p["lines"]):
        ln = next(ln for ln in p["lines"] if ln.get("item_id") and ln["qty"] > ln.get("at_site", 0) + 1e-6)
        reason, key = "site_over_use", "site_over_use"
        args = {"item": ln["name"], "project": p["project"]["name"],
                "available": f"{fmt_qty(max(ln.get('at_site', 0), 0))} {unit_label(ln['unit'], lang)}".strip()}
    if not reason:
        return None
    why = {"missing_project": "which site was not said", "missing_site_qty": "how much was not said",
           "missing_amount": "amount not said", "unknown_project": f"no project called '{(p.get('project') or {}).get('name')}' yet",
           "unknown_item": "an item that is not in the list yet", "godown_short": "sending more than the godown holds",
           "site_over_use": "using more than the site holds on record"}[reason]
    return {"status": "needs_confirmation",
            "confirm": {"reason": reason, "missing": p["missing"], "idx": p["idx"], "prompt_key": key},
            "replies": extra + [(key, args)],
            "cards": [_card("confirm", lang, "confirm", "Guardrail Agent", summary_text(p, lang), p.get("total"), "warning", "help")],
            "trace": [_trace("Guardrail Agent", "Waiting for your OK", why, icon="shield", status="waiting")]}


def route_after_gate(state: BOSState) -> str:
    s = state.get("status")
    if s in ("needs_confirmation", "not_understood", "not_allowed"):
        return "stop"
    return "execute" if s == "executing" else "answer"


def route_start(state: BOSState) -> str:
    return "execute" if state.get("confirmed") else "understand"


# =========================================================================== 4. Orders agent (wholesale)
async def orders_node(state: BOSState, config: RunnableConfig) -> dict:
    session, ctx, _ = _cfg(config)
    plan, lang = state["plan"], _lang(state)
    targets = [p for p in plan if p["type"] == "order"]
    if not targets:
        return {}
    t0 = time.perf_counter()
    effects, cards, replies, details = [], [], [], []
    bid = ctx.business.id
    for p in targets:
        party = await _ensure_party(session, bid, p, effects, cards, replies, lang, "Orders Agent")
        today = today_ist()
        start, end = day_bounds(today)
        n_today = (await session.execute(select(func.count()).select_from(Order).where(
            Order.business_id == bid, Order.created_at >= start, Order.created_at < end))).scalar() or 0
        number = f"SO-{today.strftime('%y%m%d')}-{n_today + 1:03d}"
        order = Order(business_id=bid, party_id=party.id if party else None, number=number, invoice_number=number.replace("SO", "INV"),
                      status="confirmed", total=D(p["total"] or 0), command_id=uuid.UUID(state["command_id"]))
        for ln in p["lines"]:
            item = await _ensure_item(session, bid, ln, effects, for_purchase=False)
            order.lines.append(OrderLine(item_id=item.id, description=item.name, qty=D(ln["qty"]), unit=ln["unit"],
                                         unit_price=D(ln.get("unit_price") or 0), amount=D(ln.get("amount") or 0)))
        session.add(order)
        await session.flush()
        queued = (await session.execute(select(func.count()).select_from(Delivery).where(
            Delivery.business_id == bid, Delivery.status != "delivered"))).scalar() or 0
        delivery = Delivery(business_id=bid, order_id=order.id, status="queued", sequence=queued + 1)
        session.add(delivery)
        await session.flush()
        effects.append({"op": "order", "id": str(order.id), "delivery_id": str(delivery.id)})
        p["ctx"].update({"order_id": str(order.id), "order_number": number, "invoice": order.invoice_number,
                         "queue_position": queued + 1})
        pname = party.name if party else "—"
        cards += [_card("order", lang, "order", "Orders Agent", f"{number} · {pname} · {items_text(p['lines'], lang)}", p["total"], "positive", "receipt_long"),
                  _card("invoice", lang, "invoice", "Orders Agent", f"{order.invoice_number} · {rs(p['total'])}", p["total"], "neutral", "description"),
                  _card("delivery", lang, "delivery", "Orders Agent", f"#{queued + 1} in queue", None, "neutral", "local_shipping")]
        replies.append(("order", {"number": number, "party": pname, "items": items_text(p["lines"], lang),
                                  "amount": fmt_inr(p["total"]), "invoice": order.invoice_number}))
        details.append(f"{number} for {pname}, {len(p['lines'])} lines, {rs(p['total'])}; invoice {order.invoice_number}; delivery #{queued + 1}")
    ms = int((time.perf_counter() - t0) * 1000)
    return {"plan": plan, "effects": effects, "cards": cards, "replies": replies,
            "trace": [_trace("Orders Agent", "Order, invoice and delivery slot created", " | ".join(details), ms, icon="receipt")]}


# =========================================================================== 5. Production agent
async def production_node(state: BOSState, config: RunnableConfig) -> dict:
    session, ctx, _ = _cfg(config)
    plan, lang = state["plan"], _lang(state)
    targets = [p for p in plan if p["type"] == "production"]
    if not targets:
        return {}
    t0 = time.perf_counter()
    effects, cards, replies, details = [], [], [], []
    bid = ctx.business.id
    for p in targets:
        ln = p["lines"][0] if p["lines"] else {"name": "Units", "qty": 0, "unit": "pcs", "item_id": None, "spoken": "units"}
        item = await _ensure_item(session, bid, ln, effects, for_purchase=False) if p["lines"] else None
        po = await session.get(ProductionOrder, uuid.UUID(p["ctx"]["production_order_id"])) if p["ctx"].get("production_order_id") else None
        if po is None:
            po = ProductionOrder(business_id=bid, reference=p.get("reference") or "General production", item_id=item.id if item else None,
                                 target_qty=Decimal("0"), completed_qty=Decimal("0"))
            session.add(po)
            await session.flush()
            effects.append({"op": "created", "model": "ProductionOrder", "id": str(po.id)})
        before_status = po.status
        qty = D(ln["qty"])
        log = ProductionLog(business_id=bid, production_order_id=po.id, qty=qty, command_id=uuid.UUID(state["command_id"]))
        session.add(log)
        po.completed_qty = (po.completed_qty or Decimal("0")) + qty
        if po.target_qty and po.completed_qty >= po.target_qty:
            po.status = "completed"
        await session.flush()
        effects.append({"op": "production_log", "id": str(log.id), "po_id": str(po.id), "qty": float(qty), "before_status": before_status})
        start, end = day_bounds(today_ist())
        today_total = (await session.execute(select(func.sum(ProductionLog.qty)).where(
            ProductionLog.production_order_id == po.id, ProductionLog.created_at >= start, ProductionLog.created_at < end))).scalar() or 0
        target, done = float(po.target_qty or 0), float(po.completed_qty or 0)
        pct = round(100 * done / target) if target else None
        p["ctx"].update({"production_order_id": str(po.id), "done": done, "target": target, "pct": pct,
                         "today": float(today_total), "daily_target": float(po.daily_target or 0), "item_id": str(item.id) if item else None})
        prod_today = f"today {fmt_qty(today_total)}" + (f" / {fmt_qty(po.daily_target)} target ({round(100 * float(today_total) / float(po.daily_target))}%)" if po.daily_target else "")
        cards.append(_card("production", lang, "production", "Production Agent",
                           f"{po.reference} · {fmt_qty(done)}" + (f" / {fmt_qty(target)} ({pct}%)" if target else "") + f" · {prod_today}",
                           None, "positive", "factory", {"pct": pct, "done": done, "target": target}))
        name = items_text([{**ln, "qty": None}], lang).strip() if p["lines"] else ""
        if target:
            replies.append(("production", {"qty": fmt_qty(qty), "item": name, "reference": po.reference, "done": fmt_qty(done),
                                           "target": fmt_qty(target), "pct": pct}))
        else:
            replies.append(("production_open", {"qty": fmt_qty(qty), "item": name, "reference": po.reference, "done": fmt_qty(done)}))
        details.append(f"{fmt_qty(qty)} {ln['name']} → {po.reference}: {fmt_qty(done)}" + (f"/{fmt_qty(target)} ({pct}%)" if target else "") + f"; {prod_today}")
    ms = int((time.perf_counter() - t0) * 1000)
    return {"plan": plan, "effects": effects, "cards": cards, "replies": replies,
            "trace": [_trace("Production Agent", "Production progress updated", " | ".join(details), ms, icon="factory")]}


# =========================================================================== 6. Logistics agent
async def logistics_node(state: BOSState, config: RunnableConfig) -> dict:
    session, ctx, _ = _cfg(config)
    plan, lang = state["plan"], _lang(state)
    targets = [p for p in plan if p["type"] == "shipment"]
    if not targets:
        return {}
    t0 = time.perf_counter()
    effects, cards, replies, details = [], [], [], []
    bid = ctx.business.id
    for p in targets:
        v = p["vehicle"]
        vehicle = await session.get(Vehicle, uuid.UUID(v["id"])) if v.get("id") else None
        if vehicle is None:
            vehicle = Vehicle(business_id=bid, reg_no=v["reg_no"], kind="truck")
            session.add(vehicle)
            await session.flush()
            effects.append({"op": "created", "model": "Vehicle", "id": str(vehicle.id)})
        trip = await session.get(Trip, uuid.UUID(v["trip_id"])) if v.get("trip_id") else None
        delivered = (p.get("status") or "delivered") != "dispatched"
        if trip is None:
            trip = Trip(business_id=bid, vehicle_id=vehicle.id, destination=p.get("location"), status="in_transit", started_at=_now())
            session.add(trip)
            await session.flush()
            effects.append({"op": "trip_created", "id": str(trip.id)})
        else:
            effects.append({"op": "trip", "id": str(trip.id), "before": {"status": trip.status,
                            "completed_at": trip.completed_at.isoformat() if trip.completed_at else None, "destination": trip.destination}})
        if delivered:
            trip.status, trip.completed_at = "delivered", _now()
            if p.get("location"):
                trip.destination = p["location"]
            if trip.order_id:
                order = await session.get(Order, trip.order_id)
                effects.append({"op": "order_status", "id": str(order.id), "before": order.status})
                order.status = "delivered"
                p["ctx"]["order_id_delivered"] = str(order.id)
            if trip.freight and trip.party_id:
                p["ctx"]["freight_invoice"] = {"party_id": str(trip.party_id), "amount": float(trip.freight), "trip_id": str(trip.id)}
        else:
            trip.status, trip.started_at = "in_transit", trip.started_at or _now()
        await session.flush()
        start, _end = day_bounds(today_ist())
        total_v = (await session.execute(select(func.count()).select_from(Vehicle).where(Vehicle.business_id == bid))).scalar() or 1
        trips_today = (await session.execute(select(func.count()).select_from(Trip).where(
            Trip.business_id == bid, Trip.status == "delivered", Trip.completed_at >= start))).scalar() or 0
        busy = (await session.execute(select(func.count(func.distinct(Trip.vehicle_id))).where(
            Trip.business_id == bid, (Trip.status == "in_transit") | (Trip.completed_at >= start)))).scalar() or 0
        util = round(100 * busy / total_v)
        p["ctx"].update({"trip_id": str(trip.id), "trips_today": trips_today, "utilization": util})
        loc = trip.destination or p.get("location") or "—"
        cards.append(_card("trip", lang, "trip", "Logistics Agent",
                           f"{vehicle.reg_no} · {trip.origin + ' → ' if trip.origin else ''}{loc} · trips today {trips_today} · {util}% fleet in use",
                           None, "positive", "local_shipping", {"utilization": util}))
        if delivered:
            replies.append(("shipment" if loc != "—" else "shipment_noloc", {"vehicle": vehicle.reg_no, "location": loc, "done": trips_today, "util": util}))
        else:
            replies.append(("shipment_dispatched", {"vehicle": vehicle.reg_no}))
        details.append(f"{vehicle.reg_no} {'delivered at' if delivered else 'dispatched to'} {loc}; trips today {trips_today}; utilisation {util}%"
                       + ("; freight invoice queued" if p["ctx"].get("freight_invoice") else ""))
    ms = int((time.perf_counter() - t0) * 1000)
    return {"plan": plan, "effects": effects, "cards": cards, "replies": replies,
            "trace": [_trace("Logistics Agent", "Trip and order status updated", " | ".join(details), ms, icon="truck")]}


# =========================================================================== 7. Ledger agent
def _back(days: int) -> datetime:
    """The same time of day, n days ago: 'yesterday I sold…' lands in yesterday's books."""
    return _now() - timedelta(days=int(days))


async def _book_return(session, ctx, p: dict, cmd_id, effects: list, cards: list, replies: list, details: list, lang: str) -> None:
    """Goods back from a customer: a sale booked in reverse. Sales, profit and stock go back; the money is taken
    off the customer's khata (credit) or handed back (cash/UPI)."""
    bid, uid = ctx.business.id, ctx.user.id
    party = await _ensure_party(session, bid, p, effects, cards, replies, lang, "Ledger Agent")
    value = D(p["total"])
    on_khata = bool(party) and (p["mode"] == "credit" or float(party.balance or 0) > 0)
    txn = Transaction(business_id=bid, kind="sale", party_id=party.id if party else None, mode="credit" if on_khata else p["mode"],
                      total=-value, paid=Decimal("0") if on_khata else -value, command_id=cmd_id, created_by=uid,
                      note="Return" + (f": {p['note']}" if p.get("note") else ""))
    if p.get("days_ago"):
        txn.created_at = _back(p["days_ago"])
    cost_total = Decimal("0")
    for ln in p["lines"]:
        item = await _ensure_item(session, bid, ln, effects, for_purchase=False)
        q = -abs(D(ln["qty"] if ln.get("qty") is not None else 1))
        cost = q * (item.cost_price or Decimal("0"))
        cost_total += cost
        txn.lines.append(TransactionLine(item_id=item.id, description=item.name, qty=q, unit=ln["unit"],
                                         unit_price=D(ln.get("unit_price") or 0), amount=-abs(D(ln.get("amount") or 0)),
                                         cost_amount=cost, hsn=item.hsn, gst_rate=item.gst_rate))
    if not p["lines"]:
        txn.lines.append(TransactionLine(description="Return", qty=Decimal("-1"), unit_price=value, amount=-value))
    txn.cost_total = cost_total
    from app.gst.service import next_credit_note_no
    txn.invoice_no = next_credit_note_no(ctx.business, txn)
    session.add(txn)
    await session.flush()
    effects.append({"op": "void_txn", "id": str(txn.id)})
    p["ctx"]["txn_id"] = str(txn.id)
    itxt = items_text(p["lines"], lang) if p["lines"] else type_label(lang, "sale")
    if on_khata:
        await _ledger(session, bid, party, txn.id, "credit", float(value), "Goods returned", effects)
        p["ctx"]["balance"] = float(party.balance)
        replies.append(("return_credit", {"items": itxt, "amount": fmt_inr(p["total"]), "party": party.name,
                                          "balance": fmt_inr(max(float(party.balance), 0))}))
    else:
        replies.append(("return_cash", {"items": itxt, "amount": fmt_inr(p["total"])}))
    cards.append(_card("return", lang, "return", "Ledger Agent", f"{party.name + ' · ' if party else ''}{itxt}", -float(value),
                       "negative", "undo", {"txn_id": str(txn.id)}))
    details.append(f"Return {rs(p['total'])}{' → ' + party.name + ' khata −₹' + fmt_inr(p['total']) if on_khata else ' refunded'}")


async def ledger_node(state: BOSState, config: RunnableConfig) -> dict:
    session, ctx, _ = _cfg(config)
    plan, lang = state["plan"], _lang(state)
    bid, uid = ctx.business.id, ctx.user.id
    cmd_id = uuid.UUID(state["command_id"])
    effects, cards, replies, details = [], [], [], []
    t0 = time.perf_counter()
    mode_l = MODE_LABEL.get(lang, MODE_LABEL["en"])
    touched = False
    for p in plan:
        kind = p["type"]
        if kind == "sale" and p.get("is_return"):
            touched = True
            await _book_return(session, ctx, p, cmd_id, effects, cards, replies, details, lang)
            continue
        if kind in ("sale", "purchase"):
            touched = True
            party = await _ensure_party(session, bid, p, effects, cards, replies, lang, "Ledger Agent")
            txn = Transaction(business_id=bid, kind=kind, party_id=party.id if party else None, mode=p["mode"],
                              total=D(p["total"]), paid=D(p["paid"]), command_id=cmd_id, created_by=uid, note=p.get("note"))
            if p.get("days_ago"):
                txn.created_at = _back(p["days_ago"])
            cost_total = Decimal("0")
            if p["lines"]:
                for ln in p["lines"]:
                    item = await _ensure_item(session, bid, ln, effects, for_purchase=(kind == "purchase"))
                    cost = D(ln["qty"]) * (item.cost_price or Decimal("0")) if kind == "sale" else Decimal("0")
                    cost_total += cost
                    txn.lines.append(TransactionLine(item_id=item.id, description=item.name, qty=D(ln["qty"]), unit=ln["unit"],
                                                     unit_price=D(ln.get("unit_price") or 0), amount=D(ln.get("amount") or 0), cost_amount=cost,
                                                     hsn=item.hsn, gst_rate=item.gst_rate))   # GST as at the sale
            else:
                txn.lines.append(TransactionLine(description=type_label("en", kind).title(), qty=Decimal("1"),
                                                 unit_price=D(p["total"]), amount=D(p["total"])))
            txn.cost_total = cost_total
            if kind == "sale":
                from app.gst.service import next_invoice_no  # late import: gst uses the graph's models only
                txn.invoice_no = next_invoice_no(ctx.business, txn)
            session.add(txn)
            await session.flush()
            effects.append({"op": "void_txn", "id": str(txn.id)})
            p["ctx"]["txn_id"] = str(txn.id)
            due = round((p["total"] or 0) - (p["paid"] or 0), 2)
            itxt = items_text(p["lines"], lang) if p["lines"] else type_label(lang, kind)
            if kind == "sale":
                if party and due > 0:
                    await _ledger(session, bid, party, txn.id, "debit", due, "Credit sale", effects)
                    p["ctx"]["balance"] = float(party.balance)
                if due > 0 and party and (p["paid"] or 0) > 0:
                    replies.append(("sale_partial", {"items": itxt, "amount": fmt_inr(p["total"]), "paid": fmt_inr(p["paid"]),
                                                     "due": fmt_inr(due), "party": party.name}))
                elif due > 0 and party:
                    replies.append(("sale_credit", {"items": itxt, "party": party.name, "amount": fmt_inr(p["total"]),
                                                    "balance": fmt_inr(party.balance)}))
                else:
                    replies.append(("sale_paid", {"items": itxt, "amount": fmt_inr(p["total"]), "mode": mode_l.get(p["mode"], p["mode"])}))
                if p.get("discount"):
                    replies.append(("discount_note", {"amount": fmt_inr(p["discount"])}))
                cards.append(_card("sale", lang, "credit_sale" if due > 0 else "sale", "Ledger Agent",
                                   f"{party.name + ' · ' if party else ''}{itxt}", p["total"], "positive", "point_of_sale",
                                   {"mode": p["mode"], "txn_id": str(txn.id)}))
                if party and due > 0:
                    cards.append(_card("ledger", lang, "ledger", "Ledger Agent", f"{party.name} · +{rs(due)} → {rs(party.balance)} due",
                                       float(party.balance), "warning", "menu_book", {"party_id": str(party.id)}))
                details.append(f"Sale {rs(p['total'])} ({p['mode']}){' → ' + party.name + ' khata +₹' + fmt_inr(due) if party and due > 0 else ''}")
            else:
                if party and due > 0:
                    await _ledger(session, bid, party, txn.id, "credit", due, "Credit purchase", effects)
                replies.append(("purchase", {"items": itxt, "party": party.name if party else "—", "amount": fmt_inr(p["total"]),
                                             "mode": mode_l.get(p["mode"], p["mode"])}))
                if party and due > 0:
                    replies.append(("purchase_payable", {"party": party.name, "payable": fmt_inr(abs(float(party.balance)))}))
                cards.append(_card("purchase", lang, "purchase", "Ledger Agent", f"{party.name + ' · ' if party else ''}{itxt}",
                                   p["total"], "negative", "shopping_cart", {"mode": p["mode"]}))
                details.append(f"Purchase {rs(p['total'])} from {party.name if party else '—'} ({p['mode']})")
        elif kind == "expense":
            touched = True
            cat = p.get("category") or "other"
            txn = Transaction(business_id=bid, kind="expense", total=D(p["total"]), paid=D(p["total"]), mode=p["mode"],
                              category=cat, command_id=cmd_id, created_by=uid, note=state.get("text"))
            if p.get("days_ago"):
                txn.created_at = _back(p["days_ago"])
            session.add(txn)
            await session.flush()
            effects.append({"op": "void_txn", "id": str(txn.id)})
            replies.append(("expense", {"category": category_label(lang, cat), "amount": fmt_inr(p["total"])}))
            cards.append(_card("expense", lang, "expense", "Ledger Agent", category_label(lang, cat), p["total"], "negative", "receipt"))
            details.append(f"Expense {cat} {rs(p['total'])}")
        elif kind in ("payment_in", "payment_out"):
            touched = True
            party = await _ensure_party(session, bid, p, effects, cards, replies, lang, "Ledger Agent")
            txn = Transaction(business_id=bid, kind=kind, party_id=party.id if party else None, total=D(p["total"]), paid=D(p["total"]),
                              mode=p["mode"], command_id=cmd_id, created_by=uid, note=p.get("note"))
            if p.get("days_ago"):
                txn.created_at = _back(p["days_ago"])
            session.add(txn)
            await session.flush()
            effects.append({"op": "void_txn", "id": str(txn.id)})
            if party:
                await _ledger(session, bid, party, txn.id, "credit" if kind == "payment_in" else "debit", p["total"],
                              "Payment received" if kind == "payment_in" else "Payment made", effects)
            if kind == "payment_in":
                bal = float(party.balance) if party else 0.0
                p["ctx"]["balance"] = bal
                key = "payment_in" if bal > 0 else "payment_in_clear"
                replies.append((key, {"amount": fmt_inr(p["total"]), "party": party.name if party else "—", "balance": fmt_inr(max(bal, 0))}))
                cards.append(_card("payment", lang, "payment_in", "Ledger Agent", f"{party.name if party else ''} · {mode_l.get(p['mode'], p['mode'])}",
                                   p["total"], "positive", "payments", {"balance": bal}))
            else:
                replies.append(("payment_out", {"amount": fmt_inr(p["total"]), "party": party.name if party else "—"}))
                cards.append(_card("payment", lang, "payment_out", "Ledger Agent", f"{party.name if party else ''} · {mode_l.get(p['mode'], p['mode'])}",
                                   p["total"], "negative", "payments"))
            details.append(f"{'Received' if kind == 'payment_in' else 'Paid'} {rs(p['total'])} {'from' if kind == 'payment_in' else 'to'} {party.name if party else '—'}")
        elif kind == "order" and p["ctx"].get("order_id"):
            touched = True
            order = await session.get(Order, uuid.UUID(p["ctx"]["order_id"]))
            party = await session.get(Party, order.party_id) if order.party_id else None
            cost = Decimal("0")
            tlines = []
            for ol in order.lines:
                it = await session.get(Item, ol.item_id) if ol.item_id else None
                lc = ol.qty * (it.cost_price or Decimal("0")) if it else Decimal("0")
                cost += lc
                # the invoice keeps its goods: GST needs each line's HSN, rate and value
                tlines.append(TransactionLine(item_id=ol.item_id, description=ol.description, qty=ol.qty, unit=ol.unit, unit_price=ol.unit_price,
                                              amount=ol.amount, cost_amount=lc, hsn=it.hsn if it else None, gst_rate=it.gst_rate if it else None))
            paid = D(p["total"]) if p["mode"] in ("cash", "upi", "bank") else Decimal("0")
            txn = Transaction(business_id=bid, kind="sale", party_id=order.party_id, mode=p["mode"], total=order.total, paid=paid,
                              cost_total=cost, command_id=cmd_id, created_by=uid, note=f"Invoice {order.invoice_number}")
            txn.lines.extend(tlines)
            from app.gst.service import next_invoice_no
            txn.invoice_no = next_invoice_no(ctx.business, txn)
            session.add(txn)
            await session.flush()
            effects.append({"op": "void_txn", "id": str(txn.id)})
            order.transaction_id = txn.id
            if party and order.total - paid > 0:
                await _ledger(session, bid, party, txn.id, "debit", float(order.total - paid), f"Invoice {order.invoice_number}", effects)
                cards.append(_card("ledger", lang, "ledger", "Ledger Agent", f"{party.name} · +{rs(order.total - paid)} → {rs(party.balance)} due",
                                   float(party.balance), "warning", "menu_book", {"party_id": str(party.id)}))
            details.append(f"Invoice {order.invoice_number} posted {rs(order.total)}")
        elif kind == "shipment" and p["ctx"].get("freight_invoice"):
            touched = True
            fi = p["ctx"]["freight_invoice"]
            party = await session.get(Party, uuid.UUID(fi["party_id"]))
            txn = Transaction(business_id=bid, kind="sale", party_id=party.id, mode="credit", total=D(fi["amount"]), paid=Decimal("0"),
                              command_id=cmd_id, created_by=uid, note="Freight invoice")
            txn.lines.append(TransactionLine(description="Freight", qty=Decimal("1"), unit="trip", unit_price=D(fi["amount"]), amount=D(fi["amount"])))
            session.add(txn)
            await session.flush()
            effects.append({"op": "void_txn", "id": str(txn.id)})
            await _ledger(session, bid, party, txn.id, "debit", fi["amount"], "Freight invoice", effects)
            cards.append(_card("invoice", lang, "invoice", "Ledger Agent", f"Freight · {party.name}", fi["amount"], "positive", "description"))
            details.append(f"Freight invoice {rs(fi['amount'])} to {party.name}")
    if not touched:
        return {"plan": plan}
    back = max((p.get("days_ago") or 0) for p in plan)
    if back:
        when = (_now() + timedelta(hours=5, minutes=30) - timedelta(days=back)).date()
        replies.append(("on_day", {"day": f"{type_label(lang, 'yesterday' if back == 1 else 'day_before')} ({when.day}/{when.month})"}))
    ms = int((time.perf_counter() - t0) * 1000)
    return {"plan": plan, "effects": effects, "cards": cards, "replies": replies,
            "trace": [_trace("Ledger Agent", "Books updated", " | ".join(details), ms, icon="book")]}


# =========================================================================== 8. Inventory agent
async def inventory_node(state: BOSState, config: RunnableConfig) -> dict:
    session, ctx, _ = _cfg(config)
    plan, lang = state["plan"], _lang(state)
    bid = ctx.business.id
    effects, cards, replies, details = [], [], [], []
    touched_items: dict[str, Item] = {}
    t0 = time.perf_counter()

    async def move(item: Item, delta: Decimal, kind: str, txn_id=None, ref_id=None) -> None:
        before = item.stock_qty or Decimal("0")
        item.stock_qty = before + delta
        session.add(StockMovement(business_id=bid, item_id=item.id, qty_delta=delta, kind=kind,
                                  transaction_id=uuid.UUID(txn_id) if txn_id else None, ref_id=ref_id, stock_after=item.stock_qty))
        effects.append({"op": "stock", "item_id": str(item.id), "delta": float(delta)})
        touched_items[str(item.id)] = item
        details.append(f"{item.name} {fmt_qty(before)}→{fmt_qty(item.stock_qty)} {item.unit}")

    for p in plan:
        kind = p["type"]
        if kind in ("sale", "purchase", "stock_adjust"):
            for ln in p["lines"]:
                if ln.get("service"):
                    continue
                item = await _ensure_item(session, bid, ln, effects, for_purchase=(kind != "sale"))
                if (item.meta or {}).get("service"):
                    continue
                q = D(ln["qty"])
                if kind == "sale" and p.get("is_return"):
                    await move(item, abs(q), "return", p["ctx"].get("txn_id"))       # goods back on the shelf
                elif kind == "sale" or (kind == "stock_adjust" and p.get("direction") == "out"):
                    await move(item, -q, "sale" if kind == "sale" else "adjust", p["ctx"].get("txn_id"))
                else:
                    await move(item, q, "purchase" if kind == "purchase" else "adjust", p["ctx"].get("txn_id"))
            if kind == "stock_adjust":
                key = "stock_out" if p.get("direction") == "out" else "stock_in"
                replies.append((key, {"items": items_text(p["lines"], lang)}))
                cards.append(_card("stock", lang, key, "Inventory Agent", items_text(p["lines"], lang), None,
                                   "negative" if key == "stock_out" else "positive", "inventory"))
        elif kind == "order" and p["ctx"].get("order_id"):
            order = await session.get(Order, uuid.UUID(p["ctx"]["order_id"]))
            short_lines = []
            for ol in order.lines:
                item = await session.get(Item, ol.item_id)
                avail = (item.stock_qty or 0) - (item.reserved_qty or 0)
                take = max(Decimal("0"), min(ol.qty, avail))
                item.reserved_qty = (item.reserved_qty or 0) + take
                ol.short_qty = ol.qty - take
                effects.append({"op": "reserve", "item_id": str(item.id), "delta": float(take)})
                touched_items[str(item.id)] = item
                details.append(f"reserved {fmt_qty(take)} {item.unit} {item.name}" + (f" (short {fmt_qty(ol.short_qty)})" if ol.short_qty > 0 else ""))
                if ol.short_qty > 0:
                    short_lines.append({"name": item.name, "qty": float(ol.short_qty), "unit": item.unit})
            cards.append(_card("stock", lang, "reserved", "Inventory Agent", items_text(p["lines"], lang), None, "neutral", "inventory"))
            if short_lines:
                replies.append(("order_short", {"items": items_text(short_lines, lang)}))
        elif kind == "production" and p["ctx"].get("item_id"):
            item = await session.get(Item, uuid.UUID(p["ctx"]["item_id"]))
            if item and p["lines"]:
                await move(item, D(p["lines"][0]["qty"]), "production", ref_id=uuid.UUID(p["ctx"]["production_order_id"]))
        elif kind == "shipment" and p["ctx"].get("order_id_delivered"):
            order = await session.get(Order, uuid.UUID(p["ctx"]["order_id_delivered"]))
            for ol in order.lines:
                item = await session.get(Item, ol.item_id)
                shipped = ol.qty - (ol.short_qty or 0)
                item.reserved_qty = max(Decimal("0"), (item.reserved_qty or 0) - shipped)
                effects.append({"op": "reserve", "item_id": str(item.id), "delta": float(-shipped)})
                await move(item, -shipped, "delivery", ref_id=order.id)
    if not details:
        return {"plan": plan}
    await session.flush()
    low = []
    for item in touched_items.values():
        avail = float((item.stock_qty or 0) - (item.reserved_qty or 0))
        if float(item.reorder_level or 0) > 0 and avail <= float(item.reorder_level):
            low.append({"name": item.name, "qty": avail, "unit": item.unit})
    returns_only = all(p.get("is_return") for p in plan if p["type"] == "sale") and any(p["type"] == "sale" for p in plan)
    if low and not returns_only:          # goods coming back never make stock lower: no reorder alert for a return
        cards.append(_card("alert", lang, "low_stock", "Inventory Agent",
                           ", ".join(f"{x['name']} {fmt_qty(x['qty'])} {x['unit']} left" for x in low), None, "warning", "warning"))
        replies.append(("low_stock", {"items": items_text([{**x, "qty": None} for x in low], lang).strip()}))
    if any(p["type"] == "sale" for p in plan):
        cards.append(_card("stock", lang, "stock_in" if returns_only else "stock_out", "Inventory Agent", " · ".join(details[:4]), None,
                           "positive" if returns_only else "neutral", "inventory"))
    ms = int((time.perf_counter() - t0) * 1000)
    return {"plan": plan, "effects": effects, "cards": cards, "replies": replies,
            "trace": [_trace("Inventory Agent", "Stock updated" + (" · reorder alert" if low else ""), " · ".join(details), ms, icon="box")]}


# =========================================================================== 9. Collections agent
async def collections_node(state: BOSState, config: RunnableConfig) -> dict:
    session, ctx, _ = _cfg(config)
    plan, lang = state["plan"], _lang(state)
    party_ids = set()
    for p in plan:
        if p.get("party") and p["party"].get("id") and p["type"] in ("sale", "order", "payment_in") and p["party"].get("kind", "customer") == "customer":
            party_ids.add(p["party"]["id"])
        if p["ctx"].get("freight_invoice"):
            party_ids.add(p["ctx"]["freight_invoice"]["party_id"])
    if not party_ids:
        return {}
    t0 = time.perf_counter()
    rec = {r["party_id"]: r for r in await kpis.receivables(session, ctx.business.id)}
    cards, details = [], []
    for pid in party_ids:
        party = await session.get(Party, uuid.UUID(pid))
        r = rec.get(pid)
        if not r:
            cards.append(_card("collection", lang, "collection", "Collections Agent", f"{party.name} · settled", 0.0, "positive", "verified"))
            details.append(f"{party.name}: settled")
            continue
        advice = "Send a WhatsApp reminder" if r["days"] > 7 else "Within normal credit period"
        if r["days"] > 30:
            advice = "High risk: collect before giving more credit"
        if party.credit_limit and r["balance"] > float(party.credit_limit):
            advice = f"Over credit limit {rs(party.credit_limit)}"
        reminder = kpis.reminder_text(lang, ctx.business.name, party.name, r["balance"], r["days"])
        cards.append(_card("collection", lang, "collection", "Collections Agent",
                           f"{party.name} · {rs(r['balance'])} · {r['days']} days · {advice}", r["balance"],
                           "warning" if r["days"] > 7 else "neutral", "notifications",
                           {"party_id": pid, "days": r["days"], "risk": r["risk"], "whatsapp": kpis.whatsapp_link(party.phone, reminder)}))
        details.append(f"{party.name}: {rs(r['balance'])} for {r['days']} days, risk {r['risk']} → {advice}")
    ms = int((time.perf_counter() - t0) * 1000)
    return {"cards": cards, "trace": [_trace("Collections Agent", "Receivables re-checked", " | ".join(details), ms, icon="bell")]}


# =========================================================================== 9b. Projects agent (sites)
def _qty_text(q: float, unit: str, name: str, lang: str) -> str:
    return items_text([{"name": name, "qty": q, "unit": unit}], lang)


_PACK = re.compile(r"\s+\d+(?:\.\d+)?\s*(?:kg|g|gm|ml|l|ltr|mm|cm|m|in|inch)\b", re.I)


def _say_name(name: str) -> str:
    """How an owner says an item: 'UltraTech Cement 50kg' is 'UltraTech Cement' out loud."""
    return _PACK.sub("", name or "").strip() or name


_PLURAL = {"bag": "bags", "box": "boxes", "packet": "packets", "bottle": "bottles", "carton": "cartons", "crate": "crates", "strip": "strips"}


def _qty_only(q: float, unit: str, lang: str) -> str:
    """'56 बोरी', '56 bags' — the amount alone, for a sentence that already names the item."""
    u = unit_label(unit, lang) if unit not in ("pcs", "job", "trip") else ""
    if lang == "en" and q != 1:
        u = _PLURAL.get(u, u)
    return f"{fmt_qty(q)} {u}".strip()


def _left_text(changed: list[dict], key: str, lang: str) -> str:
    """One item: just the amount. Several: each with its name."""
    if len(changed) == 1:
        return _qty_only(max(changed[0][key], 0), changed[0]["unit"], lang)
    return ", ".join(_qty_text(max(c[key], 0), c["unit"], c["item"], lang) for c in changed)


async def projects_node(state: BOSState, config: RunnableConfig) -> dict:
    """Material to and from sites, progress, labour. Everything the owner says about a project lands here."""
    session, ctx, _ = _cfg(config)
    plan, lang = state["plan"], _lang(state)
    sites = [p for p in plan if p["type"] == "site" and p.get("direction") != "status"]
    if not sites:
        return {}
    bid = ctx.business.id
    cmd_id = uuid.UUID(state["command_id"]) if state.get("command_id") else None
    t0 = time.perf_counter()
    effects, cards, replies, details = [], [], [], []
    for p in sites:
        d = p["direction"]
        proj = None
        if p.get("project") and p["project"].get("id"):
            proj = await session.get(Project, uuid.UUID(p["project"]["id"]))
        if d == "create" or proj is None:
            client = None
            if p.get("party"):
                client = await _ensure_party(session, bid, p["party"], effects, cards, replies, lang, "Projects Agent")
            name = (p.get("project") or {}).get("name") or "New project"
            proj, eff = await projects_svc.create(session, bid, name, client=client,
                                                  budget=p.get("total") if d == "create" else None, cmd_id=cmd_id)
            effects += eff
            p["project"] = {"id": str(proj.id), "name": proj.name, "new": False}
            replies.append(("site_created", {"project": proj.name}))
            cards.append(_card("site", lang, "project_new", "Projects Agent", proj.name + (f" · {client.name}" if client else ""),
                               p.get("total") if d == "create" else None, "positive", "construction", {"project_id": str(proj.id)}))
            details.append(f"started {proj.name}")
            if d == "create":
                continue
        if d in ("send", "use", "return", "plan"):
            changed = []
            for ln in p["lines"]:
                if ln.get("qty") is None:
                    continue
                item = await _ensure_item(session, bid, ln, effects, for_purchase=True)
                res, eff = await projects_svc.move(session, bid, proj, item, ln["qty"], d, cmd_id=cmd_id, when=_back(p["days_ago"]) if p.get("days_ago") else None)
                effects += eff
                changed.append(res)
                details.append(f"{d} {fmt_qty(res['qty'])} {item.unit} {item.name}: site {fmt_qty(res['before'])}→{fmt_qty(res['at_site'])}"
                               + (f", godown {fmt_qty(res['godown'])}" if d in ("send", "return") else ""))
            if not changed:
                continue
            for c in changed:
                c["item"] = _say_name(c["item"])
            said = items_text([{"name": c["item"], "qty": c["qty"], "unit": c["unit"]} for c in changed], lang)
            if d == "send":
                replies.append(("site_sent", {"items": said, "project": proj.name,
                                              "godown": _left_text(changed, "godown", lang)}))
            elif d == "use":
                replies.append(("site_used", {"items": said, "project": proj.name,
                                              "left": _left_text(changed, "at_site", lang)}))
            elif d == "return":
                replies.append(("site_returned", {"items": said, "project": proj.name}))
            else:
                replies.append(("site_planned", {"items": said, "project": proj.name,
                                                 "to_send": ", ".join(_qty_text(max(c["planned"] - c["sent"], 0), c["unit"], c["item"], lang) for c in changed)}))
            cards.append(_card("site", lang, "site", "Projects Agent", f"{proj.name} · {said}", None,
                               "negative" if d == "use" else "neutral", "construction", {"project_id": str(proj.id), "direction": d}))
        elif d == "progress":
            res, eff = await projects_svc.set_progress(session, bid, proj, p.get("progress"), p.get("stage"), cmd_id=cmd_id)
            effects += eff
            pct = int(round(res["progress"]))
            if p.get("stage"):
                replies.append(("site_stage", {"project": proj.name, "stage": stage_label(lang, p["stage"]), "pct": pct}))
            else:
                replies.append(("site_progress", {"project": proj.name, "pct": pct}))
            cards.append(_card("site", lang, "site", "Projects Agent", f"{proj.name} · {pct}%" + (f" · {stage_label(lang, p['stage'])}" if p.get("stage") else ""),
                               None, "positive", "construction", {"project_id": str(proj.id), "progress": pct}))
            details.append(f"{proj.name} {res['before']:.0f}%→{pct}%")
        elif d == "labour":
            amt = float(p.get("total") or 0)
            res, eff = await projects_svc.labour(session, bid, proj, amt, p.get("heads"), cmd_id=cmd_id)
            effects += eff
            txn = Transaction(business_id=bid, kind="expense", total=D(amt), paid=D(amt), mode="cash", category="labour",
                              note=f"Labour · {proj.name}", command_id=cmd_id, created_by=ctx.user.id)
            session.add(txn)
            await session.flush()
            effects.append({"op": "void_txn", "id": str(txn.id)})
            heads = t(lang, "site_labour_heads", n=int(p["heads"])) if p.get("heads") else ""
            replies.append(("site_labour", {"project": proj.name, "amount": fmt_inr(amt), "heads": heads}))
            cards.append(_card("site", lang, "site", "Projects Agent", f"{proj.name} · {heads.strip(' ,') or ''}".strip(" ·"), amt,
                               "negative", "construction", {"project_id": str(proj.id)}))
            details.append(f"labour {rs(amt)} at {proj.name}")
        # the automation: after any change, tell her what this site will run short of before it does
        snap = await projects_svc.snapshot(session, ctx.business, proj)
        touched = {ln.get("name") for ln in p.get("lines", [])}
        for a in snap["alerts"]:
            if a["kind"] != "site_low" or (touched and a["item"] not in touched and d in ("send", "use", "return")):
                continue
            key, args, card = _low_alert(a, proj.name, str(proj.id), lang)
            replies.append((key, args))
            cards.append(card)
            break
    ms = int((time.perf_counter() - t0) * 1000)
    return {"effects": effects, "cards": cards, "replies": replies,
            "trace": [_trace("Projects Agent", "Site books updated", " · ".join(details)[:300], ms, icon="construction")]}


async def floor_node(state: BOSState, config: RunnableConfig) -> dict:
    """The floor agent: log what the operator said, set severity, tell the right people, give the first safe step;
    or mark an issue as being handled, or fixed. Routing and escalation rules live in app/floor/service.py."""
    from app.floor import service as floor_svc
    from app.floor.replies import CATEGORY, FLOOR_WORD, SEVERITY, STEP, lab, people_text
    from app.models import FloorContact, Machine
    session, ctx, _ = _cfg(config)
    plan, lang = state["plan"], _lang(state)
    todo = [p for p in plan if p["type"] == "issue" and p.get("direction") != "status"]
    if not todo:
        return {}
    cmd_id = uuid.UUID(state["command_id"]) if state.get("command_id") else None
    t0 = time.perf_counter()
    effects, cards, replies, details = [], [], [], []
    for p in todo:
        mc = p.get("machine")
        machine = await session.get(Machine, uuid.UUID(mc["id"])) if mc else None
        mname = machine.name if machine else FLOOR_WORD.get(lang, "the floor")
        if p["direction"] == "report":
            cat, sev = p.get("category") or "other", p.get("severity") or "medium"
            issue, people, eff = await floor_svc.report(session, ctx.business, machine, cat, sev, p.get("text") or "",
                                                        reported_by=ctx.user.name or "Operator", cmd_id=cmd_id)
            effects += eff
            names = [x.name.split()[0] for x in people]
            replies.append(("issue_logged", {"number": issue.number, "machine": mname, "category": lab(CATEGORY, lang, cat),
                                             "severity": lab(SEVERITY, lang, sev), "people": people_text(names, lang),
                                             "step": lab(STEP, lang, cat)}))
            cards.append(_card("issue", lang, "issue", "Floor Agent", f"{issue.number} · {mname} · {lab(CATEGORY, lang, cat)}", None,
                               "negative" if sev in ("critical", "high") else "warning", "warning",
                               {"issue_id": str(issue.id), "severity": sev, "open": "ind",
                                "told": [{"name": x.name, "role": x.role, "phone": x.phone} for x in people]}))
            details.append(f"{issue.number} {cat}/{sev} → {', '.join(x.name for x in people)}")
        else:
            issue = await floor_svc.find_open(session, ctx.business.id, mc["id"] if mc else None, p.get("issue_no"))
            if issue is None:
                replies.append(("issue_none", {"machine": mname}))
                continue
            if machine is None and issue.machine_id:
                machine = await session.get(Machine, issue.machine_id)
                mname = machine.name if machine else mname
            if p["direction"] == "ack":
                effects += await floor_svc.acknowledge(session, issue, ctx.user.name)
                tech = await session.get(FloorContact, issue.assigned_id) if issue.assigned_id else None
                who = ctx.user.name or (tech.name if tech else "")
                replies.append(("issue_ack", {"number": issue.number, "who": who}))
                cards.append(_card("issue", lang, "issue_ack", "Floor Agent", f"{issue.number} · {mname}", None, "neutral", "check",
                                   {"issue_id": str(issue.id), "open": "ind"}))
                details.append(f"{issue.number} acknowledged")
            else:
                mins, eff = await floor_svc.resolve(session, issue, ctx.user.name)
                effects += eff
                replies.append(("issue_resolved", {"number": issue.number, "machine": mname, "mins": mins}))
                cards.append(_card("issue", lang, "issue_fixed", "Floor Agent", f"{issue.number} · {mname} · {mins} min", None, "positive", "check",
                                   {"issue_id": str(issue.id), "open": "ind"}))
                details.append(f"{issue.number} fixed in {mins} min")
    ms = int((time.perf_counter() - t0) * 1000)
    return {"effects": effects, "cards": cards, "replies": replies,
            "trace": [_trace("Floor Agent", "Issue routed", " · ".join(details)[:300], ms, icon="warning")]}


async def _floor_answer(session, ctx, p: dict, lang: str) -> tuple[list, list, str]:
    from app.floor import service as floor_svc
    from app.floor.replies import CATEGORY, STATE, lab
    ov = await floor_svc.overview(session, ctx.business)
    mc = p.get("machine")
    if mc:
        m = next((x for x in ov["machines"] if x["id"] == mc["id"]), None)
        return [("machine_state", {"machine": mc["name"], "state": lab(STATE, lang, (m or {}).get("status") or "running")})], \
            [_card("issue", lang, "floor", "Floor Agent", mc["name"], None, "neutral", "warning", {"open": "ind"})], f"status of {mc['name']}"
    tt = ov["totals"]
    if not ov["open"]:
        return [("floor_clear", {"total": tt["machines"]})], [_card("issue", lang, "floor", "Floor Agent", "", None, "positive", "check", {"open": "ind"})], "floor clear"
    top = ov["open"][0]
    return [("floor_status", {"running": tt["running"], "total": tt["machines"], "open": tt["open"], "machine": top["machine"] or "",
                              "category": lab(CATEGORY, lang, top["category"])})], \
        [_card("issue", lang, "floor", "Floor Agent", f"{tt['open']} · {top['number']}", None, "warning", "warning", {"open": "ind"})], "floor status"


def _low_alert(a: dict, project: str, project_id: str, lang: str) -> tuple[str, dict, dict]:
    """A site about to run short, said one way everywhere: an offer to send when the godown can cover it (and a card
    whose 'say' a plain "haan" carries out), or a nudge to order when it cannot."""
    item, days = _say_name(a["item"]), max(1, round(a["days_left"]))
    meta = {"project_id": project_id, "item": a["item"], "top_up": a["top_up"], "unit": a["unit"]}
    if a["top_up"] and a["godown"] < a["top_up"]:
        return ("site_low_order", {"project": project, "item": item, "days": days,
                                   "godown": _qty_only(max(a["godown"], 0), a["unit"], lang)},
                _card("site_alert", lang, "site_alert", "Projects Agent", f"{project} · {a['item']} · {a['days_left']} d",
                      None, "warning", "warning", {**meta, "order": True}))
    qty = _qty_only(a["top_up"], a["unit"], lang) if a["top_up"] else ""
    meta["say"] = f"send {fmt_qty(a['top_up'])} {a['unit']} {item} to {project} site" if a["top_up"] else None
    key = "site_low_now" if a["at_site"] <= 0 else "site_low"
    return (key, {"project": project, "item": item, "days": days, "qty": qty},
            _card("site_alert", lang, "site_alert", "Projects Agent", f"{project} · {a['item']} · {a['days_left']} d",
                  None, "warning", "warning", meta))


async def _site_answer(session, ctx, p: dict, lang: str) -> tuple[list, list, str]:
    """A spoken answer about one site, or about all of them."""
    replies, cards = [], []
    if p.get("project") and p["project"].get("id"):
        proj = await session.get(Project, uuid.UUID(p["project"]["id"]))
        snap = await projects_svc.snapshot(session, ctx.business, proj)
        subject = (p.get("subject") or "").lower()
        line = next((ln for ln in snap["lines"] if subject and (subject in ln["item"].lower() or ln["item"].lower() in subject)), None)
        if line:
            q = _qty_only(max(line["at_site"], 0), line["unit"], lang)
            if line["days_left"] is not None:
                replies.append(("site_status_item", {"project": proj.name, "item": _say_name(display_name(line["item"], lang)), "qty": q, "days": max(1, round(line["days_left"]))}))
            else:
                replies.append(("site_status_item_nodays", {"project": proj.name, "item": _say_name(display_name(line["item"], lang)), "qty": q}))
        elif snap["lines"]:
            top = [ln for ln in snap["lines"] if ln["at_site"] > 0][:3]
            replies.append(("site_status", {"project": proj.name, "pct": snap["progress"],
                                            "lines": ", ".join(_qty_text(ln["at_site"], ln["unit"], ln["item"], lang) for ln in top) or "—"}))
        else:
            replies.append(("site_status_empty", {"project": proj.name, "pct": snap["progress"]}))
        cards.append(_card("site", lang, "site_status", "Projects Agent", f"{proj.name} · {snap['progress']}%", snap["spent"], "neutral",
                           "construction", {"project_id": str(proj.id)}))
        return replies, cards, f"{proj.name}: {snap['progress']}%, {len(snap['lines'])} materials"
    ov = await projects_svc.overview(session, ctx.business)
    if not ov["totals"]["active"]:
        return [("projects_none", {})], [], "no projects"
    low = next((a for a in ov["alerts"] if a["kind"] == "site_low"), None)
    alert = ""
    if low:
        key, args, card = _low_alert(low, low["project"], low["project_id"], lang)
        alert = t(lang, key, **args)
        cards.append(card)
    replies.append(("sites_overview", {"n": ov["totals"]["active"], "avg": ov["totals"]["avg_progress"], "alert": alert}))
    return replies, cards, f"{ov['totals']['active']} active sites"


# =========================================================================== 10. Analytics agent (+ answers questions)
LAST_MONTH = re.compile(r"(?i)\b(?:last|previous|pichle|pichhle|pichla|pichhla)\s+(?:month|mahin[ea]?)\b|पिछले\s*महीने|पिछला\s*महीना|"
                        r"ಹಿಂದಿನ\s*ತಿಂಗಳ|ಕಳೆದ\s*ತಿಂಗಳ|கடந்த\s*மாத|போன\s*மாத|గత\s*నెల|కిందటి\s*నెల|കഴിഞ്ഞ\s*മാസ|"
                        r"मागच्या\s*महिन्या|गेल्या\s*महिन्या|গত\s*মাস")


ONE = {"en": [("Order 1 items", "Order 1 item"), ("1 active sites", "1 active site"), ("about 1 days", "about 1 day")],
       "hi": [("1 चीज़ें मंगवानी हैं", "1 चीज़ मंगवानी है"), ("1 साइट चालू हैं", "1 साइट चालू है")]}


def _one(lang: str, text: str) -> str:
    """'Order 1 items' reads like a machine; the few count sentences that can say one are put right here."""
    for a, b in ONE.get(lang, []):
        text = text.replace(a, b)
    return text


async def analytics_node(state: BOSState, config: RunnableConfig) -> dict:
    session, ctx, _ = _cfg(config)
    plan, lang = state.get("plan", []), _lang(state)
    bid = ctx.business.id
    t0 = time.perf_counter()
    await kpis.invalidate(bid)
    replies, cards, details = [], [], []
    for p in plan:
        if p["type"] == "issue" and p.get("direction") == "status":
            r, c, d = await _floor_answer(session, ctx, p, lang)
            replies += r
            cards += c
            details.append(d)
            continue
        if p["type"] == "site" and p.get("direction") == "status":
            r, c, d = await _site_answer(session, ctx, p, lang)
            replies += r
            cards += c
            details.append(d)
            continue
        if p["type"] != "query":
            continue
        m = p.get("metric") or "sales_today"
        if m == "help":
            from app.services.catalog import examples_for
            ex = examples_for(ctx.business.type, lang) or [""]
            replies.append(("help", {"ex1": ex[0], "ex2": ex[1] if len(ex) > 1 else ex[0], "ex3": ex[-1]}))
            details.append("help")
            continue
        if m == "erase_all":
            replies.append(("erase_all", {}))
            details.append("refused to wipe the books")
            continue
        if m == "monthly_report":
            from app.report.service import monthly
            from app.report.spoken import summary as month_summary
            month = None
            if LAST_MONTH.search(state.get("text") or ""):
                month = (today_ist().replace(day=1) - timedelta(days=1)).replace(day=1)
            rep = await monthly(session, ctx.business, month)
            replies.append(("raw", {"text": month_summary(rep, lang)}))
            h = {x["key"]: x for x in rep["headline"]}
            cards.append(_card("answer", lang, "report", "Analytics Agent", f"{rep['label']} · {len(rep['insights'])} insights",
                               h["sales"]["value"], "neutral", "chart", {"open": "report", "month": rep["month"]}))
            details.append(f"monthly report {rep['month']}: {len(rep['insights'])} insights")
            continue
        if m == "reorder_list":
            from app.report.purchase import purchase_list
            pl = await purchase_list(session, ctx.business, lang)
            if pl["items"]:
                lines = [ln for g in pl["groups"] for ln in g["lines"]][:4]
                replies.append(("reorder_list", {"n": pl["items"], "total": fmt_inr(pl["total"]),
                                                 "lines": ", ".join(f"{_qty_only(ln['qty'], ln['unit'], lang)} {_say_name(ln['item'])}" for ln in lines)}))
                cards.append(_card("answer", lang, "purchase", "Inventory Agent", f"{pl['items']} items · {len(pl['groups'])} suppliers",
                                   pl["total"], "warning", "cart", {"open": "purchase"}))
            else:
                replies.append(("reorder_none", {}))
            details.append(f"purchase list: {pl['items']} items")
            continue
        if m == "gst_month":
            from app.gst.service import spoken as gst_spoken
            key, params = await gst_spoken(session, ctx.business)
            replies.append((key, params))
            if params:
                cards.append(_card("answer", lang, "answer", "GST Agent", f"GST {params['period']} · ₹{params['tax']}", None, "neutral", "receipt"))
            continue
        if m == "upi_today":
            from app.payments.service import spoken_today  # late import: payments uses the graph too
            key, params, got = await spoken_today(session, ctx.business, lang)
            replies.append((key, params))
            cards.append(_card("answer", lang, "answer", "Payments Agent", f"UPI {params.get('count', 0)} · {rs(got)}", got, "positive", "qr_code"))
            continue
        if m in ("sales_today", "top_items"):
            d = await kpis.day_totals(session, bid, today_ist())
            replies.append(("q_sales_today", {"amount": fmt_inr(d["sales"]), "count": d["bills"], "profit": fmt_inr(d["profit"])}))
            cards.append(_card("answer", lang, "answer", "Analytics Agent", f"{d['bills']} bills · profit {rs(d['profit'])}", d["sales"], "positive", "insights"))
        elif m == "profit_today":
            d = await kpis.day_totals(session, bid, today_ist())
            replies.append(("q_profit_today", {"amount": fmt_inr(d["profit"]), "sales": fmt_inr(d["sales"])}))
            cards.append(_card("answer", lang, "answer", "Analytics Agent", f"sales {rs(d['sales'])} · expenses {rs(d['expenses'])}", d["profit"], "positive", "insights"))
        elif m == "cash_today":
            d = await kpis.day_totals(session, bid, today_ist())
            replies.append(("q_cash_today", {"cash_in": fmt_inr(d["cash_in"]), "cash_out": fmt_inr(d["cash_out"])}))
            cards.append(_card("answer", lang, "answer", "Analytics Agent", f"in {rs(d['cash_in'])} · out {rs(d['cash_out'])}", d["cash_in"] - d["cash_out"], "neutral", "account_balance_wallet"))
        elif m == "expenses_today":
            d = await kpis.day_totals(session, bid, today_ist())
            replies.append(("q_expenses_today", {"amount": fmt_inr(d["expenses"])}))
            cards.append(_card("answer", lang, "answer", "Analytics Agent", "expenses today", d["expenses"], "negative", "receipt"))
        elif m == "outstanding":
            rec = await kpis.receivables(session, bid)
            if rec:
                total = sum(r["balance"] for r in rec)
                top = f"{rec[0]['name']} {rs(rec[0]['balance'])}"
                replies.append(("q_outstanding", {"amount": fmt_inr(total), "count": len(rec), "top": top}))
                cards.append(_card("answer", lang, "answer", "Collections Agent", f"{len(rec)} customers · top: {top}", total, "warning", "account_balance"))
            else:
                replies.append(("q_outstanding_none", {}))
        elif m == "party_balance":
            info = await resolve_party(session, bid, p.get("subject"), "customer")
            if info and info.get("id"):
                party = await session.get(Party, uuid.UUID(info["id"]))
                bal = float(party.balance or 0)
                if bal > 0:
                    replies.append(("q_party_balance", {"party": party.name, "amount": fmt_inr(bal)}))
                    rec = {r["party_id"]: r for r in await kpis.receivables(session, bid)}
                    r = rec.get(str(party.id))
                    reminder = kpis.reminder_text(lang, ctx.business.name, party.name, bal, r["days"] if r else 0)
                    cards.append(_card("answer", lang, "answer", "Collections Agent",
                                       f"{party.name}" + (f" · {r['days']} days" if r else ""), bal, "warning", "person",
                                       {"party_id": str(party.id), "whatsapp": kpis.whatsapp_link(party.phone, reminder)}))
                else:
                    replies.append(("q_party_clear", {"party": party.name}))
            else:
                replies.append(("q_party_clear", {"party": (info or {}).get("name") or p.get("subject") or "—"}))
        elif m == "low_stock":
            stock = [s for s in await kpis.stock_view(session, bid) if s["status"] in ("low", "out")]
            if stock:
                lines = [{"name": s["name"], "qty": None, "unit": s["unit"]} for s in stock[:6]]
                replies.append(("q_low_stock", {"items": items_text(lines, lang).strip()}))
                cards.append(_card("answer", lang, "low_stock", "Inventory Agent",
                                   ", ".join(f"{s['name']} {fmt_qty(s['available'])} {s['unit']}" for s in stock[:6]), None, "warning", "warning"))
            else:
                replies.append(("q_low_stock_none", {}))
        elif m == "stock_level":
            items = [i for i in (await session.execute(select(Item).where(Item.business_id == bid))).scalars().all()
                     if not (i.meta or {}).get("hidden")]
            item, _ = await resolve_item(items, p.get("subject") or "", None)
            if item:
                avail = float((item.stock_qty or 0) - (item.reserved_qty or 0))
                replies.append(("q_stock_level", {"item": items_text([{"name": item.name, "qty": None, "unit": item.unit}], lang).strip(),
                                                  "qty": f"{fmt_qty(avail)} {unit_label(item.unit, lang)}"}))
                cards.append(_card("answer", lang, "answer", "Inventory Agent", f"{item.name} · {fmt_qty(avail)} {item.unit}", None, "neutral", "inventory"))
            else:
                replies.append(("q_low_stock_none", {}))
        elif m == "expiring":
            exp = sorted([s_ for s_ in await kpis.stock_view(session, bid) if s_["days_to_expiry"] is not None and s_["days_to_expiry"] <= 60],
                         key=lambda x: x["days_to_expiry"])
            if exp:
                replies.append(("q_expiring", {"items": ", ".join(f"{x['name']} ({x['days_to_expiry']}d)" for x in exp)}))
                cards.append(_card("answer", lang, "answer", "Inventory Agent",
                                   ", ".join(f"{x['name']} · {x['days_to_expiry']} days · {fmt_qty(x['available'])} {x['unit']}" for x in exp), None, "warning", "event"))
            else:
                replies.append(("q_expiring_none", {}))
        elif m == "orders_pending":
            ops = await kpis.operations(session, bid)
            pend = ops.get("orders_pending", [])
            replies.append(("q_orders_pending", {"count": len(pend), "amount": fmt_inr(sum(o["total"] for o in pend))}))
            cards.append(_card("answer", lang, "answer", "Orders Agent", f"{len(pend)} orders in delivery queue", sum(o["total"] for o in pend), "neutral", "local_shipping"))
        elif m == "production_status":
            ops = await kpis.operations(session, bid)
            pos = [x for x in ops.get("production", []) if x["status"] != "completed"]
            subj = (p.get("subject") or "").lower()
            pos.sort(key=lambda x: (subj and subj in (x["reference"] or "").lower()) is False and 1 or 0)   # the one they named first
            if pos:
                x = pos[0]
                pct = round(x["pct"] or 0)
                if x["target"]:
                    replies.append(("q_production", {"reference": x["reference"], "done": fmt_qty(x["done"]), "target": fmt_qty(x["target"]), "pct": pct}))
                else:           # logged without a target: say how many, not "0 of 2280"
                    replies.append(("q_production_open", {"reference": x["reference"], "done": fmt_qty(x["done"])}))
                left = f" · {x['days_left']} days left" if x.get("days_left") is not None else ""
                cards.append(_card("answer", lang, "answer", "Production Agent", f"{x['reference']} · {pct}%{left}", None, "neutral", "factory"))
            else:
                replies.append(("q_production_none", {}))
        elif m == "fleet_status":
            ops = await kpis.operations(session, bid)
            fl = ops.get("fleet") or {"on_road": 0, "trips_today": 0}
            replies.append(("q_fleet", {"active": fl["on_road"], "done": fl["trips_today"]}))
            cards.append(_card("answer", lang, "answer", "Logistics Agent", f"{fl['on_road']} on road · trips today {fl['trips_today']} · {fl['utilization']}% in use", None, "neutral", "local_shipping"))
        details.append(f"answered {m}")
    summary = await kpis.summary(session, bid, use_cache=False)
    details.append(f"sales today {rs(summary['sales_today'])} · profit {rs(summary['profit_today'])} · "
                   f"outstanding {rs(summary['outstanding'])} · low stock {summary['low_stock_count']}")
    ms = int((time.perf_counter() - t0) * 1000)
    return {"kpis": summary, "replies": replies, "cards": cards,
            "trace": [_trace("Analytics Agent", "Dashboard refreshed" if any(p["type"] != "query" for p in plan) else "Answered from your books",
                             " · ".join(details), ms, icon="chart")]}


# =========================================================================== 11. Voice agent: reply
async def respond_node(state: BOSState, config: RunnableConfig) -> dict:
    lang = _lang(state)
    text = _one(lang, " ".join(t(lang, k, **params) for k, params in state.get("replies", [])))
    status = {"executing": "executed", "answering": "answered"}.get(state.get("status", ""), state.get("status", "failed"))
    name = LANGUAGES[lang].name
    return {"reply_text": text, "reply_language": lang, "status": status,
            "trace": [_trace("Voice Agent", f"Replied in {name}", text[:160], 0, icon="volume")]}
