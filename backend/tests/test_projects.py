"""Projects and sites: material sent to a site, used there, returned, planned; progress and labour said out loud;
the questions about a site; the guardrail's questions; undo; and the arithmetic behind every alert."""
import pytest

from app.projects.nlu import find_project, parse_site, project_aliases, stage_percent
from tests.conftest import business, login, say

SITES = [{"name": n, "aliases": project_aliases(n, loc)} for n, loc in
         [("Whitefield Villa", "Whitefield"), ("HSR Duplex", "HSR Layout"), ("Hosur Warehouse", "Hosur")]]
CAT = {"cement": "UltraTech Cement 50kg", "sariya": "TMT Steel Bar 12mm", "steel": "TMT Steel Bar 12mm", "sand": "M-Sand",
       "bricks": "Red Bricks", "eent": "Red Bricks"}


# ------------------------------------------------------------------ reading a sentence
@pytest.mark.parametrize("text,direction,project,item,qty", [
    ("Send 50 bags cement to Whitefield site", "send", "Whitefield Villa", "cement", 50),
    ("Whitefield site ko pachas bori cement bhejo", "send", "Whitefield Villa", "cement", 50),
    ("व्हाइटफील्ड साइट पर 50 बोरी सीमेंट भेजा", "send", "Whitefield Villa", "cement", 50),
    ("Hosur warehouse 2000 eent bheja", "send", "Hosur Warehouse", "brick", 2000),
    ("Whitefield mein aaj 20 bori cement laga", "use", "Whitefield Villa", "cement", 20),
    ("Whitefield used 3 ton sand and 200 kg sariya", "use", "Whitefield Villa", "sand", 3),
    ("10 bags cement came back from HSR", "return", "HSR Duplex", "cement", 10),
    ("HSR duplex ke liye 500 bori cement chahiye", "plan", "HSR Duplex", "cement", 500),
])
def test_movements(text, direction, project, item, qty):
    a = parse_site(text, SITES, CAT).actions[-1]
    assert (a.type, a.direction, a.reference) == ("site", direction, project)
    assert item in a.items[0].name.lower() and a.items[0].qty == qty


@pytest.mark.parametrize("text,pct,stage", [
    ("Whitefield ka kaam 60 percent ho gaya", 60, None),
    ("Whitefield 40%", 40, None),
    ("Whitefield slab done", None, "slab"),
    ("Whitefield ka plaster ho gaya", None, "plastering"),
])
def test_progress(text, pct, stage):
    a = parse_site(text, SITES, CAT).actions[0]
    assert a.direction == "progress" and a.amount == pct and a.status == stage


def test_stage_means_a_percentage():
    assert stage_percent("slab") == 45 and stage_percent("handover") == 100 and stage_percent("nonsense") is None


def test_labour_is_a_daily_wage_each():
    a = parse_site("HSR 8 mazdoor 700 rupaye", SITES, CAT).actions[0]
    assert a.direction == "labour" and a.amount == 5600 and a.items[0].qty == 8


def test_a_new_project_with_client_and_budget():
    a = parse_site("new project Electronic City villa for Patil budget 25 lakh", SITES, CAT).actions[0]
    assert a.direction == "create" and a.reference == "Electronic City Villa" and a.party == "Patil" and a.amount == 2500000


def test_questions_about_sites():
    assert parse_site("Whitefield mein kitna cement bacha hai?", SITES, CAT).actions[0].subject == "UltraTech Cement 50kg"
    assert parse_site("HSR status?", SITES, CAT).actions[0].direction == "status"
    overview = parse_site("sites ka hisaab", SITES, CAT).actions[0]
    assert overview.direction == "status" and overview.reference is None


def test_bought_straight_for_a_site_is_a_purchase_and_a_send():
    u = parse_site("bought 100 bags cement from Karnataka Cement for HSR for 38500", SITES, CAT)
    assert [a.type for a in u.actions] == ["purchase", "site"]
    assert u.actions[0].amount == 38500 and u.actions[1].direction == "send" and u.actions[1].items[0].qty == 100


@pytest.mark.parametrize("text", ["sold 2 kg sugar for 100", "Ramesh paid 500", "Patil paid 50000 for HSR",
                                  "aaj kitna sale hua?", "Ramesh ko 2 kilo cheeni udhaar"])
def test_leaves_everything_else_alone(text):
    assert parse_site(text, SITES, CAT) is None


def test_a_site_said_in_another_script_is_still_found():
    hit, _ = find_project("व्हाइटफील्ड", SITES)
    assert hit and hit["name"] == "Whitefield Villa"


# ------------------------------------------------------------------ the whole pipeline, as a builder
async def _builder(client, phone):
    tok = (await login(client, phone))["access_token"]
    h = await business(client, tok, "builder", "Dee Test Constructions", sample=False)
    r = await client.post("/v1/inventory/items", json={"name": "Cement", "unit": "bag", "cost_price": 385, "sale_price": 400,
                                                       "stock": 200}, headers=h)
    assert r.status_code in (200, 201), r.text
    return h


async def test_a_site_from_start_to_finish(client):
    h = await _builder(client, "9999911001")
    r = await say(client, h, "new project Whitefield Villa for Patil budget 40 lakh")
    assert r["status"] == "executed", r
    r = await say(client, h, "Send 50 bags cement to Whitefield site")
    assert r["status"] == "executed", r
    assert "Whitefield Villa" in r["reply"]["text"] and "150" in r["reply"]["text"]      # godown 200 -> 150
    r = await say(client, h, "Whitefield used 20 bags cement")
    assert r["status"] == "executed" and "30" in r["reply"]["text"]                       # 50 at site -> 30
    r = await say(client, h, "Whitefield mein kitna cement bacha hai?")
    assert r["status"] == "answered" and "30" in r["reply"]["text"]
    r = await say(client, h, "10 bags cement came back from Whitefield")
    assert r["status"] == "executed"
    r = await say(client, h, "Whitefield slab done")
    assert r["status"] == "executed" and "45" in r["reply"]["text"]
    ov = (await client.get("/v1/projects", headers=h)).json()
    p = ov["projects"][0]
    line = next(ln for ln in p["lines"] if "Cement" in ln["item"])
    assert (line["sent"], line["used"], line["returned"], line["at_site"]) == (50, 20, 10, 20)
    assert p["progress"] == 45 and p["stage"] == "slab" and p["budget"] == 4000000
    inv = (await client.get("/v1/inventory", headers=h)).json()
    cement = next(i for i in inv["items"] if "Cement" in i["name"])
    assert cement["stock"] == 160                                                          # 200 - 50 + 10


async def test_undo_puts_the_site_and_the_godown_back(client):
    h = await _builder(client, "9999911002")
    await say(client, h, "new project HSR Duplex")
    await say(client, h, "Send 40 bags cement to HSR site")
    r = await say(client, h, "undo")
    assert r["status"] == "undone"
    p = (await client.get("/v1/projects", headers=h)).json()["projects"][0]
    assert all(ln["sent"] == 0 for ln in p["lines"])
    inv = (await client.get("/v1/inventory", headers=h)).json()
    assert next(i for i in inv["items"] if "Cement" in i["name"])["stock"] == 200


async def test_an_unknown_site_is_asked_about_then_started(client):
    h = await _builder(client, "9999911003")
    r = await say(client, h, "Send 30 bags cement to Koramangala site")
    assert r["status"] == "needs_confirmation" and "Koramangala" in r["reply"]["text"]
    r = await say(client, h, "yes")
    assert r["status"] == "executed"
    names = [p["name"] for p in (await client.get("/v1/projects", headers=h)).json()["projects"]]
    assert names == ["Koramangala"]


async def test_a_missing_quantity_is_asked_for(client):
    h = await _builder(client, "9999911004")
    await say(client, h, "new project Hosur Warehouse")
    r = await say(client, h, "Send cement to Hosur")
    assert r["status"] == "needs_confirmation"
    r = await say(client, h, "40")
    assert r["status"] == "executed" and "40" in r["reply"]["text"]


async def test_using_more_than_the_site_holds_needs_a_yes(client):
    h = await _builder(client, "9999911005")
    await say(client, h, "new project Whitefield Villa")
    await say(client, h, "Send 10 bags cement to Whitefield site")
    r = await say(client, h, "Whitefield used 500 bags cement")
    assert r["status"] == "needs_confirmation"
    r = await say(client, h, "no")
    assert r["status"] == "cancelled"


async def test_labour_is_booked_as_an_expense(client):
    h = await _builder(client, "9999911006")
    await say(client, h, "new project Whitefield Villa")
    r = await say(client, h, "Whitefield 8 mazdoor 750 rupaye")
    assert r["status"] == "executed" and "6,000" in r["reply"]["text"]
    p = (await client.get("/v1/projects", headers=h)).json()["projects"][0]
    assert p["labour"] == 6000


async def test_the_demo_builder_tells_a_true_story(client):
    tok = (await login(client, "9999911007"))["access_token"]
    r = await client.post("/v1/demo/bootstrap", json={"types": ["builder"]}, headers={"Authorization": f"Bearer {tok}"})
    bid = r.json()["created"][0]["id"]
    h = {"Authorization": f"Bearer {tok}", "X-Business-Id": bid}
    ov = (await client.get("/v1/projects", headers=h)).json()
    assert ov["totals"]["active"] == 3
    kinds = {a["kind"] for a in ov["alerts"]}
    assert {"site_low", "behind", "over_plan"} <= kinds
    low = next(a for a in ov["alerts"] if a["kind"] == "site_low")
    assert low["project"] == "Whitefield Villa" and low["days_left"] < 3 and low["top_up"] > 0
    # the screen's button and her "yes" both act on the offer
    r = await say(client, h, "Whitefield used 5 bags cement")
    offer = [c for c in r["cards"] if c["kind"] == "site_alert"]
    assert offer, r["cards"]
    r = await say(client, h, "haan")
    assert r["status"] in ("executed", "needs_confirmation"), r


async def test_new_project_without_a_name_asks_for_one(client):
    h = await _builder(client, "9999911008")
    r = await say(client, h, "new project")
    assert r["status"] == "needs_confirmation", r          # found by scan/offscript.py: this used to crash
    r = await say(client, h, "Jayanagar House")
    assert r["status"] == "executed", r
    assert [p["name"] for p in (await client.get("/v1/projects", headers=h)).json()["projects"]] == ["Jayanagar House"]
