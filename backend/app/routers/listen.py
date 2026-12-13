"""Always-on listening: the crowded-day mode.

On a busy day nobody has a hand free to press a button before every sentence. The shop says
"listen always", puts the phone down beside the till, and keeps talking. Everything the microphone
hears comes here, one utterance at a time. This endpoint decides, for each one, whether it is
business or ordinary talk — and only business is written down. Ordinary talk is returned so the
person can see what was ignored, and is never stored.
"""
from __future__ import annotations

import re

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents import runner
from app.agents.context import load_vocabulary
from app.agents.resolve import WRITE_TYPES
from app.config import get_settings
from app.db import get_session
from app.nlu import rules
from app.nlu.repair import repair
from app.schemas import ListenIn
from app.security import BusinessCtx, business_ctx

router = APIRouter(prefix="/v1/listen", tags=["listen"])

# Asking a question in the middle of a rush is fine, but BOS does not answer out loud: it would
# talk over the next customer. These are logged as heard and skipped.
ASK_TYPES = {"query", "report", "analytics", "question", "help"}
# Said to the room, not to BOS. Cheap to catch, and it keeps the feed honest.
SPLIT = re.compile(r"(?<=[.!?।])\s+|\s{2,}|\s+(?:phir|then|uske baad|aur haan)\s+", re.I)
MIN_WORDS = 2


def _utterances(text: str) -> list[str]:
    out = []
    for part in SPLIT.split(text or ""):
        part = (part or "").strip(" ,;")
        if part and len(part.split()) >= MIN_WORDS:
            out.append(part)
    return out[:12]                       # one burst of speech; anything longer is a stuck microphone


@router.post("")
async def listen(body: ListenIn, ctx: BusinessCtx = Depends(business_ctx),
                 session: AsyncSession = Depends(get_session)):
    settings = get_settings()
    vocab = await load_vocabulary(session, ctx.business)
    lang = body.language or ctx.user.preferred_language or ctx.business.language or "en"
    catalog: dict[str, str] = {}
    for it in vocab.items:
        catalog[it["name"].lower()] = it["name"]
        for a in it.get("aliases") or []:
            catalog.setdefault(a.lower(), it["name"])
    results = []
    for utt in _utterances(body.text):
        clean = repair(utt, vocab)
        kind, why = "chatter", "not_business"
        if vocab.machines:
            from app.floor.nlu import parse_issue
            if parse_issue(clean, vocab.machines, lang) is not None:
                kind, why = "business", "issue"
        if kind == "chatter":
            acts = (rules.parse(clean, lang, vocab.business_type, catalog)).actions or []
            writes = [a for a in acts if a.type in WRITE_TYPES
                      and float(a.confidence or 0) >= float(settings.listen_min_confidence)]
            if writes:
                kind, why = "business", writes[0].type
            elif any(a.type in ASK_TYPES for a in acts):
                kind, why = "skipped", "question"
        if kind == "business":
            res = await runner.handle(session, ctx, clean, channel="always_on", language_hint=lang)
            results.append({"triage": "logged", "heard": utt, "text": clean, "why": why,
                            "command": res.get("command_id"), "status": res.get("status"),
                            "reply": (res.get("reply") or {}).get("text") if isinstance(res.get("reply"), dict) else res.get("reply"),
                            "cards": res.get("cards") or []})
        else:
            results.append({"triage": kind, "heard": utt, "text": clean, "why": why})
    return {"results": results,
            "logged": sum(1 for r in results if r["triage"] == "logged"),
            "ignored": sum(1 for r in results if r["triage"] != "logged")}
