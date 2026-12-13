"""The machine floor: the floor plan with every machine's state, open issues with their timelines, and the two
taps a technician needs (on it, fixed). Reporting is done by speaking through /v1/commands."""
from __future__ import annotations

import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.floor import service
from app.models import MachineIssue
from app.security import BusinessCtx, business_ctx

router = APIRouter(prefix="/v1", tags=["floor"])


@router.get("/floor")
async def floor(lang: str = "en", ctx: BusinessCtx = Depends(business_ctx), session: AsyncSession = Depends(get_session)):
    from app.floor.replies import labels
    out = await service.overview(session, ctx.business)
    if not out["machines"] and ctx.business.is_demo and ctx.business.type == "manufacturing":
        from app.floor.seed import seed_floor  # a sample factory made before the floor existed gets its machines
        await seed_floor(session, ctx.business)
        await session.flush()
        out = await service.overview(session, ctx.business)
    out["labels"] = labels(lang)
    await session.commit()                      # escalations found while reading are kept
    return out


async def _issue(session, ctx, issue_id: str) -> MachineIssue:
    try:
        i = await session.get(MachineIssue, uuid.UUID(issue_id))
    except ValueError:
        i = None
    if i is None or i.business_id != ctx.business.id:
        raise HTTPException(404, "issue not found")
    return i


@router.post("/floor/issues/{issue_id}/ack")
async def ack(issue_id: str, ctx: BusinessCtx = Depends(business_ctx), session: AsyncSession = Depends(get_session)):
    i = await _issue(session, ctx, issue_id)
    if i.status in ("open", "acknowledged"):
        await service.acknowledge(session, i, ctx.user.name)
    await session.commit()
    return await service.overview(session, ctx.business)


@router.post("/floor/issues/{issue_id}/resolve")
async def resolve(issue_id: str, ctx: BusinessCtx = Depends(business_ctx), session: AsyncSession = Depends(get_session)):
    i = await _issue(session, ctx, issue_id)
    if i.status in ("open", "acknowledged"):
        await service.resolve(session, i, ctx.user.name)
    await session.commit()
    return await service.overview(session, ctx.business)


@router.post("/floor/issues/{issue_id}/escalate")
async def escalate(issue_id: str, ctx: BusinessCtx = Depends(business_ctx), session: AsyncSession = Depends(get_session)):
    """Moves the issue's clock past its deadline and runs the escalation, exactly as the minute-by-minute check would.
    Used by the demo ("what if nobody answers?") and by a supervisor who wants it escalated now."""
    i = await _issue(session, ctx, issue_id)
    if i.status == "open":
        await service.escalate_due(session, ctx.business.id, at=service.now() + timedelta(minutes=i.sla_minutes))
    await session.commit()
    return await service.overview(session, ctx.business)


@router.post("/floor/escalate-due")
async def escalate_due(ctx: BusinessCtx = Depends(business_ctx), session: AsyncSession = Depends(get_session)):
    done = await service.escalate_due(session, ctx.business.id)
    await session.commit()
    return {"escalated": [i.number for i in done]}
