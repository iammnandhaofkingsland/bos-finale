"""Projects and sites: every site at once, one site in detail, and starting or closing a project from the screen.
Moving material is done by speaking — the screen's buttons send the same sentence an owner would say."""
from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app import audit
from app.db import get_session
from app.models import Project
from app.projects import service
from app.security import BusinessCtx, business_ctx
from app.services import kpis

router = APIRouter(prefix="/v1", tags=["projects"])


class ProjectIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    location: str | None = Field(default=None, max_length=120)
    client: str | None = Field(default=None, max_length=160)
    budget: float | None = Field(default=None, ge=0, le=1e11)
    due_date: date | None = None


class ProjectPatch(BaseModel):
    status: str | None = Field(default=None, pattern="^(active|on_hold|completed)$")
    budget: float | None = Field(default=None, ge=0, le=1e11)
    due_date: date | None = None
    location: str | None = Field(default=None, max_length=120)


@router.get("/projects")
async def list_projects(ctx: BusinessCtx = Depends(business_ctx), session: AsyncSession = Depends(get_session)):
    return await service.overview(session, ctx.business)


@router.get("/projects/{project_id}")
async def one_project(project_id: uuid.UUID, ctx: BusinessCtx = Depends(business_ctx), session: AsyncSession = Depends(get_session)):
    p = await session.get(Project, project_id)
    if not p or p.business_id != ctx.business.id:
        raise HTTPException(404, "No such project")
    return await service.snapshot(session, ctx.business, p)


@router.post("/projects")
async def new_project(body: ProjectIn, ctx: BusinessCtx = Depends(business_ctx), session: AsyncSession = Depends(get_session)):
    if not ctx.can("site"):
        raise HTTPException(403, "Your role cannot start projects")
    from app.agents.resolve import resolve_party
    client = None
    if body.client:
        info = await resolve_party(session, ctx.business.id, body.client, "customer")
        if info and info.get("id"):
            from app.models import Party
            client = await session.get(Party, uuid.UUID(info["id"]))
    p, _ = await service.create(session, ctx.business.id, body.name.strip(), client=client, budget=body.budget,
                                location=body.location, due=body.due_date)
    await audit.append(session, ctx.business.id, ctx.user.id, "project.created", "project", str(p.id), {"name": p.name})
    await session.commit()
    return await service.snapshot(session, ctx.business, p)


@router.patch("/projects/{project_id}")
async def edit_project(project_id: uuid.UUID, body: ProjectPatch, ctx: BusinessCtx = Depends(business_ctx),
                       session: AsyncSession = Depends(get_session)):
    p = await session.get(Project, project_id)
    if not p or p.business_id != ctx.business.id:
        raise HTTPException(404, "No such project")
    if not ctx.can("site"):
        raise HTTPException(403, "Your role cannot change projects")
    changes = body.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(p, k, v)
    if changes.get("status") == "completed":
        from datetime import datetime, timezone
        p.completed_at = datetime.now(timezone.utc)
    await audit.append(session, ctx.business.id, ctx.user.id, "project.updated", "project", str(p.id),
                       {k: str(v) for k, v in changes.items()})
    await kpis.invalidate(ctx.business.id)
    await session.commit()
    return await service.snapshot(session, ctx.business, p)
