"""The purchase list: what is running low, how much to order, and who to order it from — ready to send.

Quantities come from the last fortnight's real usage (sales, and for a builder, material sent to sites), sized to
last ten days and rounded to the pack the supplier sells. The supplier is whoever she last bought that item from,
so one tap sends each supplier his own list on WhatsApp, in her language."""
from __future__ import annotations

import uuid
from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.i18n.replies import fmt_qty
from app.models import Business, Party, Transaction
from app.services import kpis

ORDER_MSG = {
    "en": "Namaste {supplier}, order from {business}: {lines}. Please confirm when you can deliver. Thank you!",
    "hi": "नमस्ते {supplier} जी, {business} से ऑर्डर: {lines}। कब तक भेज सकते हैं, बताइए। धन्यवाद!",
    "kn": "ನಮಸ್ಕಾರ {supplier}, {business} ಕಡೆಯಿಂದ ಆರ್ಡರ್: {lines}. ಯಾವಾಗ ಕಳುಹಿಸಬಹುದು ತಿಳಿಸಿ. ಧನ್ಯವಾದಗಳು!",
    "ta": "வணக்கம் {supplier}, {business} ஆர்டர்: {lines}. எப்போது அனுப்ப முடியும் என்று சொல்லுங்கள். நன்றி!",
    "te": "నమస్తే {supplier}, {business} నుండి ఆర్డర్: {lines}. ఎప్పుడు పంపగలరో చెప్పండి. ధన్యవాదాలు!",
    "ml": "നമസ്കാരം {supplier}, {business}-ൽ നിന്ന് ഓർഡർ: {lines}. എപ്പോൾ എത്തിക്കാനാകുമെന്ന് അറിയിക്കൂ. നന്ദി!",
    "mr": "नमस्कार {supplier}, {business} कडून ऑर्डर: {lines}. कधी पाठवू शकाल ते सांगा. धन्यवाद!",
    "bn": "নমস্কার {supplier}, {business} থেকে অর্ডার: {lines}। কবে পাঠাতে পারবেন জানাবেন। ধন্যবাদ!",
}


def _unit(unit: str, qty: float, lang: str) -> str:
    """The supplier reads the unit as she would say it: "250 bags", "250 बोरी"; pieces need no word."""
    from app.i18n.lexicon import unit_label
    if unit in ("pcs", "job", "trip"):
        return ""
    u = unit_label(unit, lang)
    if lang == "en" and qty != 1:
        u = {"bag": "bags", "box": "boxes", "packet": "packets", "bottle": "bottles", "carton": "cartons", "crate": "crates",
             "strip": "strips"}.get(u, u)
    return u


async def purchase_list(session: AsyncSession, business: Business, lang: str = "en") -> dict:
    bid = business.id
    stock = [s for s in await kpis.stock_view(session, bid) if s["status"] in ("low", "out") and not s["service"]]
    last_from: dict[str, uuid.UUID] = {}
    rows = (await session.execute(select(Transaction).where(Transaction.business_id == bid, Transaction.kind == "purchase",
                                                            Transaction.status == "posted").order_by(Transaction.created_at))).scalars().all()
    for x in rows:
        for ln in x.lines:
            if ln.item_id and x.party_id:
                last_from[str(ln.item_id)] = x.party_id
    suppliers = {p.id: p for p in (await session.execute(select(Party).where(Party.business_id == bid, Party.kind == "supplier"))).scalars().all()}
    groups: dict[str, dict] = defaultdict(lambda: {"lines": [], "total": 0.0})
    for s in stock:
        qty = s["suggested_reorder"] or max(1.0, s["reorder_level"])
        sup = suppliers.get(last_from.get(s["id"])) if last_from.get(s["id"]) else None
        key = str(sup.id) if sup else "none"
        g = groups[key]
        g["supplier"] = sup.name if sup else None
        g["phone"] = sup.phone if sup else None
        g["supplier_id"] = str(sup.id) if sup else None
        cost = qty * (s["cost_price"] or 0)
        g["lines"].append({"item": s["name"], "unit": s["unit"], "qty": qty, "stock": s["available"], "status": s["status"],
                           "days_of_cover": s["days_of_cover"], "per_day": s["daily_usage"], "cost": round(cost)})
        g["total"] += cost
    out = []
    for g in groups.values():
        lines = ", ".join(f"{fmt_qty(ln['qty'])} {_unit(ln['unit'], ln['qty'], lang)} {ln['item']}".replace("  ", " ") for ln in g["lines"])
        msg = ORDER_MSG.get(lang, ORDER_MSG["en"]).format(supplier=g["supplier"] or "", business=business.name, lines=lines)
        out.append({**g, "total": round(g["total"]), "message": msg, "whatsapp": kpis.whatsapp_link(g["phone"], msg)})
    out.sort(key=lambda g: (g["supplier"] is None, -g["total"]))
    return {"groups": out, "items": sum(len(g["lines"]) for g in out), "total": sum(g["total"] for g in out)}
