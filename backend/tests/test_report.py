"""The monthly report, its spoken summary, and the purchase list: numbers checked against what was booked."""
from datetime import date

import pytest

from app.report.service import _pct, month_bounds
from app.report.spoken import S as SPOKEN
from app.report.spoken import month_name
from tests.conftest import business, login, say


def test_month_bounds_and_change():
    assert month_bounds(date(2026, 2, 14)) == (date(2026, 2, 1), date(2026, 2, 28))
    assert month_bounds(date(2024, 2, 3))[1] == date(2024, 2, 29)
    assert _pct(110, 100) == 10.0 and _pct(90, 100) == -10.0 and _pct(5, 0) is None


@pytest.mark.parametrize("lang", list(SPOKEN))
def test_every_language_has_every_sentence(lang):
    assert set(SPOKEN[lang]) == set(SPOKEN["en"])
    assert month_name("2026-12", lang).endswith("2026")


async def test_report_of_a_shop_with_a_month_of_history(client):
    tok = (await login(client, "9999922001"))["access_token"]
    h = await business(client, tok, "kirana", "Report Test Kirana")
    r = (await client.get("/v1/report?lang=hi", headers=h)).json()
    keys = [x["key"] for x in r["headline"]]
    assert keys[:3] == ["sales", "gross_profit", "margin"]
    assert r["series"] and r["series"][0]["day"] == 1 and len(r["series"]) == r["days_total"]
    assert r["spoken"] and "₹" in r["spoken"]
    assert r["available_months"][0] == r["month"]
    for ins in r["insights"]:
        assert ins["key"].startswith("ins_") and ins["tone"] in ("good", "bad", "warn", "info")


async def test_a_sale_said_today_shows_in_this_months_report(client):
    tok = (await login(client, "9999922002"))["access_token"]
    h = await business(client, tok, "kirana", "Empty Kirana", sample=False)
    before = (await client.get("/v1/report", headers=h)).json()
    r = await say(client, h, "sold 2 kg sugar for 100")
    if r["status"] == "needs_confirmation":          # a new item in an empty shop: BOS asks first
        r = await say(client, h, "yes")
    assert r["status"] == "executed", r
    after = (await client.get("/v1/report", headers=h)).json()
    s0 = next(x for x in before["headline"] if x["key"] == "sales")["value"]
    s1 = next(x for x in after["headline"] if x["key"] == "sales")["value"]
    assert s1 - s0 == 100


async def test_the_report_can_be_asked_for_out_loud(client):
    tok = (await login(client, "9999922003"))["access_token"]
    h = await business(client, tok, "kirana", "Voice Report Kirana")
    r = await say(client, h, "is mahine ka report")
    assert r["status"] == "answered" and r["reply"]["text"]
    assert any(c.get("meta", {}).get("open") == "report" for c in r["cards"])


async def test_a_bad_month_is_refused_politely(client):
    tok = (await login(client, "9999922004"))["access_token"]
    h = await business(client, tok, "kirana", "Bad Month Kirana", sample=False)
    assert (await client.get("/v1/report?month=december", headers=h)).status_code == 422


async def test_purchase_list_groups_by_supplier_with_a_whatsapp_order(client):
    tok = (await login(client, "9999922005"))["access_token"]
    h = await business(client, tok, "kirana", "Purchase Kirana")
    d = (await client.get("/v1/purchase-list?lang=hi", headers=h)).json()
    assert d["items"] == sum(len(g["lines"]) for g in d["groups"])
    for g in d["groups"]:
        assert all(ln["qty"] > 0 for ln in g["lines"])
        if g["phone"]:
            assert g["whatsapp"].startswith("https://wa.me/91") and g["supplier"] in g["message"]
    r = await say(client, h, "kya mangwana hai?")
    assert r["status"] == "answered"
