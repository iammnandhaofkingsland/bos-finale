"""The machine floor: an operator's sentence becomes a logged, routed, escalated and closed issue."""
import pytest

from app.floor.nlu import parse_issue
from app.floor.seed import MACHINES
from tests.conftest import business, login, say

MC = [{"id": str(i), "code": c, "name": n, "aliases": al} for i, (c, n, _k, _z, _x, _y, al) in enumerate(MACHINES)]


@pytest.mark.parametrize("text,machine,cat,sev", [
    ("Press 2 se tel tapak raha hai", "Power Press 2", "leak", "medium"),
    ("M7 mein khat khat awaaz aa rahi hai", "Cutting Machine", "noise", "medium"),
    ("machine 4 band ho gaya", "CNC Lathe 1", "breakdown", "high"),
    ("Boiler ke paas dhuan aa raha hai", "Boiler", "safety", "critical"),
    ("compressor bahut garam ho raha hai jaldi aao", "Air Compressor", "heat", "high"),
    ("DG set trip ho gaya", "DG Set", "electrical", "high"),
    ("Line A se kharab maal aa raha hai", "Stitching Line A", "quality", "medium"),
    ("आग लगी है", None, "safety", "critical"),
    ("CNC 2 is leaking coolant", "CNC Lathe 2", "leak", "medium"),
])
def test_an_operator_report_is_read(text, machine, cat, sev):
    a = parse_issue(text, MC).actions[0]
    assert (a.type, a.direction, a.reference, a.category, a.status) == ("issue", "report", machine, cat, sev)


@pytest.mark.parametrize("text,direction", [("press 2 theek ho gaya", "resolve"), ("M2 fixed", "resolve"),
                                            ("press 2 dekh raha hoon", "ack"), ("machines ka haal batao", "status"),
                                            ("which machines are down", "status")])
def test_fixed_on_it_and_status(text, direction):
    assert parse_issue(text, MC).actions[0].direction == direction


@pytest.mark.parametrize("text", ["bijli ka bill 6000 diya", "Completed 500 shirts for the export order", "press 2 chal nahi raha theek"])
def test_ordinary_sentences_are_left_alone(text):
    u = parse_issue(text, MC)
    assert u is None or u.actions[0].direction != "resolve"


async def _factory(client, phone):
    tok = (await login(client, phone, language="hi"))["access_token"]
    return await business(client, tok, "manufacturing", "Test Works")


async def test_report_route_fix_and_undo(client):
    h = await _factory(client, "9999913001")
    fl = (await client.get("/v1/floor", headers=h)).json()
    assert fl["totals"]["machines"] == 12 and fl["totals"]["open"] == 1
    r = await say(client, h, "Press 2 se tel tapak raha hai")
    assert r["status"] == "executed" and "ISS-" in r["reply"]["text"] and "Ravi" in r["reply"]["text"], r
    fl = (await client.get("/v1/floor", headers=h)).json()
    m = next(x for x in fl["machines"] if x["code"] == "M-02")
    assert m["status"] == "warning" and m["severity"] == "medium"
    r = await say(client, h, "press 2 theek ho gaya")
    assert r["status"] == "executed" and "M-02" not in [x["code"] for x in (await client.get("/v1/floor", headers=h)).json()["open"]]
    r = await say(client, h, "machine 4 band ho gaya")
    assert r["status"] == "executed"
    await say(client, h, "undo")
    fl = (await client.get("/v1/floor", headers=h)).json()
    assert next(x for x in fl["machines"] if x["code"] == "M-04")["status"] == "running"


async def test_a_fire_tells_the_plant_head_and_safety_at_once(client):
    h = await _factory(client, "9999913002")
    r = await say(client, h, "Boiler ke paas dhuan aa raha hai")
    assert r["status"] == "executed", r
    told = {p["role"] for p in r["cards"][0]["meta"]["told"]}
    assert {"plant_head", "safety", "supervisor"} <= told
    fl = (await client.get("/v1/floor", headers=h)).json()
    assert fl["open"][0]["severity"] == "critical" and next(x for x in fl["machines"] if x["code"] == "M-11")["status"] == "down"


async def test_nobody_answers_so_it_escalates(client):
    h = await _factory(client, "9999913003")
    await say(client, h, "CNC 2 band ho gaya")
    fl = (await client.get("/v1/floor", headers=h)).json()
    iss = next(x for x in fl["open"] if x["code"] == "M-05")
    assert iss["level"] == 0
    fl = (await client.post(f"/v1/floor/issues/{iss['id']}/escalate", headers=h)).json()
    iss = next(x for x in fl["open"] if x["code"] == "M-05")
    assert iss["level"] == 1 and any(e["kind"] == "escalated" for e in iss["events"])
    assert any(e["kind"] == "notified" and e["role"] == "plant_head" for e in iss["events"])
    fl = (await client.post(f"/v1/floor/issues/{iss['id']}/ack", headers=h)).json()
    assert next(x for x in fl["open"] if x["code"] == "M-05")["status"] == "acknowledged"


async def test_floor_status_by_voice(client):
    h = await _factory(client, "9999913004")
    r = await say(client, h, "machines ka haal batao")
    assert r["status"] == "answered" and "12" in r["reply"]["text"], r


async def test_floor_labels_follow_the_language(client):
    h = await _factory(client, "9999913005")
    fl = (await client.get("/v1/floor?lang=hi", headers=h)).json()
    assert fl["labels"]["role"]["plant_head"] == "प्लांट हेड" and "notified" in fl["labels"]["event"]


async def test_a_story_opens_the_demo_of_its_trade(client):
    tok = (await login(client, "9999913006"))["access_token"]
    r = await client.post("/v1/demo/open?type=manufacturing", headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 200 and r.json()["business"]["type"] == "manufacturing"
    again = await client.post("/v1/demo/open?type=manufacturing", headers={"Authorization": f"Bearer {tok}"})
    assert again.json()["business"]["id"] == r.json()["business"]["id"]
    odd = await client.post("/v1/demo/open?type=spaceship", headers={"Authorization": f"Bearer {tok}"})
    assert odd.json()["business"]["type"] == "kirana"


@pytest.mark.parametrize("text", ["no leak on press 1, all good", "press 2 mein koi problem nahi, sab theek", "boiler all ok, no noise"])
def test_an_all_clear_round_is_not_a_fault(text):
    assert parse_issue(text, MC) is None


def test_the_microphone_is_repaired_against_the_shop_s_own_words():
    from app.nlu.repair import repair

    class V:
        parties = [{"name": "Ravi Traders"}, {"name": "Ramesh Kumar"}]
        items = [{"name": "Rice", "aliases": ["chawal"]}, {"name": "Sugar", "aliases": ["chini"]}]
        machines = []
        projects = []

    v = V()
    assert repair("ten kgs of rise and 10 k g of suger", v) == "10 kg of Rice and 10 kg of Sugar"
    assert repair("Ramesh ne paanch sau rupees diye", v) == "Ramesh ne 500 rupees diye"
    assert repair("rameshh kumar paid 500", v).startswith("Ramesh")
