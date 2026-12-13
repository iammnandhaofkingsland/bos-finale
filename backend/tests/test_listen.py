"""Always-on listening, and the hearing repairs that make it usable.

A crowded shop talks about everything at once. The test that matters is not that a sale is written —
it is that the chatter around it is not."""
import pytest

from app.nlu.repair import repair
from app.nlu.rules import parse


class V:
    business_name = "Lakshmi Kirana Stores"
    business_type = "kirana"
    business_label = "Kirana"
    city = "Bengaluru"
    parties = [{"name": "Ravi Traders"}, {"name": "Ramesh Kumar"}, {"name": "Anita Sharma"}]
    items = [{"name": "Rice", "aliases": ["chawal"]}, {"name": "Sugar", "aliases": ["chini"]}]
    vehicles: list = []
    production_refs: list = []
    projects: list = []
    machines: list = []


@pytest.mark.parametrize("heard,want", [
    ("ten kgs of rise and 10 k g of suger", "10 kg of Rice and 10 kg of Sugar"),
    ("Ramesh ne paanch sau rupees diye", "Ramesh ne 500 rupees diye"),
    ("two hundred rupees cash", "200 rupees cash"),
    ("5 kilo chawal", "5 kg chawal"),
])
def test_the_microphone_is_repaired_against_the_shop_s_words(heard, want):
    assert repair(heard, V()) == want


def test_a_name_heard_wrong_snaps_to_the_customer():
    assert repair("rameshh kumar paid 500", V()).startswith("Ramesh")
    assert repair("aneeta took 3 kg chawal", V()).startswith("Anita")


def test_a_word_it_does_not_know_is_left_exactly_as_heard():
    assert "Robbie" in repair("Robbie bought 2 kg Rice", V())


@pytest.mark.parametrize("text,kind", [
    ("Ravi bought 10 kg of rice", "sale"),            # Ravi is the buyer
    ("Ramesh took 2 kg sugar on credit", "sale"),
    ("bought 50 kg rice from Ravi Traders", "purchase"),
    ("Ravi Traders se 50 kg chawal kharida", "purchase"),
])
def test_who_bought_decides_the_direction(text, kind):
    u = parse(text, "en", "kirana", {"rice": "Rice", "chawal": "Rice", "sugar": "Sugar"})
    assert u.actions and u.actions[0].type == kind


async def test_always_on_writes_the_business_and_leaves_the_talk_alone(client):
    tok = (await client.post("/v1/demo/guest", json={"language": "en"})).json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    bs = (await client.get("/v1/businesses", headers=h)).json()
    bs = bs.get("businesses", bs)
    b = next(x for x in bs if x["type"] == "kirana")
    h["X-Business-Id"] = b["id"]
    r = await client.post("/v1/listen", headers=h, json={
        "text": "Ramesh ko 2 kilo chini sau rupaye udhaar. Haan beta school kaisa tha. "
                "Anita ne 500 rupaye diye. Arre thoda side mein ho jao. Kitna hua aaj ka sale",
        "language": "en"})
    assert r.status_code == 200
    out = r.json()
    kinds = [x["triage"] for x in out["results"]]
    assert kinds == ["logged", "chatter", "logged", "chatter", "skipped"]
    assert out["logged"] == 2 and out["ignored"] == 3
    assert all(x.get("reply") for x in out["results"] if x["triage"] == "logged")


async def test_a_quiet_room_writes_nothing(client):
    tok = (await client.post("/v1/demo/guest", json={"language": "en"})).json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    bs = (await client.get("/v1/businesses", headers=h)).json()
    bs = bs.get("businesses", bs)
    b = next(x for x in bs if x["type"] == "kirana")
    h["X-Business-Id"] = b["id"]
    out = (await client.post("/v1/listen", headers=h, json={"text": "ok. haan. achha theek hai. kal milte hain"})).json()
    assert out["logged"] == 0
