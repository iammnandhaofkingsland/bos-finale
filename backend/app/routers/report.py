"""The monthly report and the purchase list."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.i18n.languages import LANGUAGES
from app.report import purchase, service
from app.report.spoken import summary as spoken_summary
from app.security import BusinessCtx, business_ctx

router = APIRouter(prefix="/v1", tags=["report"])


@router.get("/report")
async def monthly_report(month: str | None = None, lang: str | None = None, ctx: BusinessCtx = Depends(business_ctx),
                         session: AsyncSession = Depends(get_session)):
    m = None
    if month:
        try:
            y, mm = month.split("-")
            m = date(int(y), int(mm), 1)
        except (ValueError, TypeError):
            raise HTTPException(422, "month must look like 2026-12") from None
    lang = lang if lang in LANGUAGES else (ctx.user.preferred_language or "en")
    r = await service.monthly(session, ctx.business, m)
    r["spoken"] = spoken_summary(r, lang)
    return r


@router.get("/purchase-list")
async def purchase_list(lang: str | None = None, ctx: BusinessCtx = Depends(business_ctx), session: AsyncSession = Depends(get_session)):
    lang = lang if lang in LANGUAGES else (ctx.user.preferred_language or "en")
    return await purchase.purchase_list(session, ctx.business, lang)
