"""A believable machine floor for the demo factory: twelve machines on four lines, the people who get told,
and a week of issues already handled, so the averages and the timeline have something true to show."""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.floor import service as svc
from app.models import Business, FloorContact, Machine

MACHINES = [  # code, name, kind, zone, x, y, aliases
    ("M-01", "Power Press 1", "press", "Press shop", 0, 0, ["press 1", "press one"]),
    ("M-02", "Power Press 2", "press", "Press shop", 1, 0, ["press 2", "press two", "press do"]),
    ("M-03", "Hydraulic Press", "press", "Press shop", 2, 0, ["hydraulic press", "hydraulic"]),
    ("M-04", "CNC Lathe 1", "cnc", "Machining", 0, 1, ["cnc 1", "lathe 1", "cnc lathe 1"]),
    ("M-05", "CNC Lathe 2", "cnc", "Machining", 1, 1, ["cnc 2", "lathe 2", "cnc lathe 2"]),
    ("M-06", "VMC Milling", "cnc", "Machining", 2, 1, ["vmc", "milling", "milling machine"]),
    ("M-07", "Cutting Machine", "cutter", "Cutting", 0, 2, ["cutting machine", "cutter", "cutting"]),
    ("M-08", "Stitching Line A", "line", "Stitching", 1, 2, ["line a", "stitching line a", "stitching"]),
    ("M-09", "Steam Press", "press", "Finishing", 2, 2, ["steam press", "ironing"]),
    ("M-10", "Air Compressor", "utility", "Utility", 0, 3, ["compressor", "air compressor"]),
    ("M-11", "Boiler", "utility", "Utility", 1, 3, ["boiler", "boyler"]),
    ("M-12", "DG Set", "utility", "Utility", 2, 3, ["dg", "dg set", "generator", "genset"]),
]
PEOPLE = [  # name, role, phone, skills
    ("Ravi Kumar", "technician", "9600100101", ["mechanical"]),
    ("Imran Pasha", "technician", "9600100102", ["electrical"]),
    ("Lakshmi Devi", "technician", "9600100103", ["quality"]),
    ("Suresh Naik", "supervisor", "9600100104", []),
    ("Anand Rao", "plant_head", "9600100105", []),
    ("Meena Joseph", "safety", "9600100106", ["safety"]),
]
HISTORY = [  # machine code, category, severity, said, days ago, minutes to "on it", minutes to fixed
    ("M-04", "noise", "medium", "CNC 1 mein khat khat awaaz aa rahi hai", 6, 4, 38),
    ("M-10", "heat", "medium", "Compressor bahut garam ho raha hai", 5, 6, 52),
    ("M-02", "breakdown", "high", "Press 2 band ho gaya, chal nahi raha", 4, 3, 71),
    ("M-08", "quality", "medium", "Line A se kharab piece aa rahe hain, stitching galat", 3, 9, 44),
    ("M-12", "electrical", "high", "DG set trip ho gaya", 2, 2, 25),
    ("M-05", "leak", "medium", "CNC 2 se coolant leak ho raha hai", 1, 7, 33),
]


async def seed_floor(session: AsyncSession, business: Business) -> None:
    ms = {}
    for code, name, kind, zone, x, y, al in MACHINES:
        m = Machine(business_id=business.id, code=code, name=name, kind=kind, zone=zone, pos_x=x, pos_y=y, aliases=al, status="running")
        session.add(m)
        ms[code] = m
    for name, role, phone, skills in PEOPLE:
        session.add(FloorContact(business_id=business.id, name=name, role=role, phone=phone, skills=skills, active=True))
    await session.flush()
    for code, cat, sev, said, days, ack, fix in HISTORY:
        at = svc.now() - timedelta(days=days, hours=3)
        issue, _, _ = await svc.report(session, business, ms[code], cat, sev, said, reported_by="Operator", at=at)
        issue.status, issue.acked_at, issue.resolved_at = "resolved", at + timedelta(minutes=ack), at + timedelta(minutes=fix)
        await svc._event(session, issue, "acknowledged", "Ravi Kumar" if cat != "electrical" else "Imran Pasha", "technician", "app", None, issue.acked_at)
        await svc._event(session, issue, "resolved", "Ravi Kumar" if cat != "electrical" else "Imran Pasha", "technician", "voice", None, issue.resolved_at)
    await session.flush()
    for m in ms.values():
        m.status = "running"
    # one open now, so the floor plan has something to show: the hydraulic press is leaking, Ravi is on it
    issue, _, _ = await svc.report(session, business, ms["M-03"], "leak", "medium", "Hydraulic press se tel tapak raha hai",
                                   reported_by="Operator", at=svc.now() - timedelta(minutes=12))
    issue.status, issue.acked_at = "acknowledged", svc.now() - timedelta(minutes=8)
    await svc._event(session, issue, "acknowledged", "Ravi Kumar", "technician", "app", None, issue.acked_at)
    await session.flush()
