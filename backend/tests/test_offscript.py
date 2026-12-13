"""What a mentor types when nobody is watching, found by scan/offscript.py on 12 December and fixed.

Each case was a real answer BOS gave before the fix: "help" not understood, "send 0 bags" booked, "200%" finishing a
job, a finished site forgetting its own name, "why so slow" offered as a sale of something called Slow, the GST
figure in Western grouping. The finale's first round gives 20 points to exactly this."""
import pytest

from app.nlu import rules
from tests.conftest import business, login, say
from tests.test_projects import _builder


@pytest.mark.parametrize("text,metric", [
    ("help", "help"), ("what can you do", "help"), ("who are you", "help"), ("madad", "help"),
    ("delete all data", "erase_all"), ("sab mita do", "erase_all"),
    ("how much money did I make", "profit_today"), ("aaj kitna kamaya", "profit_today"),
    ("how is my business", "monthly_report"), ("sab kuch batao", "monthly_report"), ("show me everything", "monthly_report"),
])
def test_questions_a_stranger_asks(text, metric):
    a = rules.parse(text, "en", "kirana", {}).actions[0]
    assert (a.type, a.metric) == ("query", metric)


@pytest.mark.parametrize("text", ["why so slow", "<script>alert(1)</script>", "you are useless"])
def test_noise_is_never_a_sale(text):
    a = rules.parse(text, "en", "kirana", {"sugar": "Sugar", "rice": "Rice"}).actions[0]
    assert a.type == "unknown"


def test_a_real_sale_without_a_price_still_asks():
    a = rules.parse("sold sugar", "en", "kirana", {"sugar": "Sugar"}).actions[0]
    assert a.type == "sale"


async def test_help_answers_with_this_shops_own_sentences(client):
    h = await _builder(client, "9999912001")
    r = await say(client, h, "what can you do")
    assert r["status"] == "answered" and "cement" in r["reply"]["text"].lower(), r


async def test_a_lone_yes_is_told_nothing_is_waiting(client):
    h = await _builder(client, "9999912002")
    r = await say(client, h, "yes")
    assert r["status"] == "answered" and "Nothing is waiting" in r["reply"]["text"], r
    r = await say(client, h, "send")                       # a verb alone is not an agreement
    assert "Nothing is waiting" not in r["reply"]["text"], r


async def test_wiping_everything_is_refused_kindly(client):
    h = await _builder(client, "9999912003")
    r = await say(client, h, "delete all data")
    assert r["status"] == "answered" and "undo" in r["reply"]["text"], r


async def test_zero_and_over_hundred_are_asked_not_booked(client):
    h = await _builder(client, "9999912004")
    assert (await say(client, h, "new project Whitefield Villa"))["status"] == "executed"
    r = await say(client, h, "send 0 bags cement to Whitefield site")
    assert r["status"] == "needs_confirmation" and "How much" in r["reply"]["text"], r
    await say(client, h, "no")
    r = await say(client, h, "Whitefield 200%")
    assert r["status"] == "not_understood" and "200%" in r["reply"]["text"], r
    site = (await client.get("/v1/projects", headers=h)).json()["projects"][0]
    assert site["progress"] == 0 and site["status"] == "active"


async def test_a_finished_site_still_answers_to_its_name(client):
    h = await _builder(client, "9999912005")
    await say(client, h, "new project Whitefield Villa")
    await say(client, h, "send 20 bags cement to Whitefield site")
    r = await say(client, h, "Whitefield 100%")
    assert r["status"] == "executed", r
    r = await say(client, h, "5 bags cement came back from Whitefield")     # left-over material after handover
    assert r["status"] == "executed" and "came back" in r["reply"]["text"], r


async def test_a_name_given_with_extra_words(client):
    h = await _builder(client, "9999912006")
    await say(client, h, "new project")
    r = await say(client, h, "new project for Patil")
    assert r["status"] == "executed" and "Patil" in r["reply"]["text"] and "New Project" not in r["reply"]["text"], r


async def test_last_months_report_is_last_month(client):
    tok = (await login(client, "9999912007"))["access_token"]
    h = await business(client, tok, "kirana")
    r = await say(client, h, "last month report")
    assert r["status"] == "answered", r
    assert r["cards"][0]["meta"]["month"] != (await client.get("/v1/report", headers=h)).json()["month"], r


async def test_gst_figures_use_indian_grouping(client):
    from app.i18n.replies import fmt_inr
    assert fmt_inr(2750000) == "27,50,000"


async def test_an_offer_accepted_in_hindi_is_answered_in_hindi(client):
    tok = (await login(client, "9999912008", language="hi"))["access_token"]
    h = await business(client, tok, "builder", "Hindi Builders", sample=False)
    await client.post("/v1/inventory/items", json={"name": "Cement", "unit": "bag", "cost_price": 385, "stock": 200}, headers=h)
    await say(client, h, "new project Whitefield Villa")
    await say(client, h, "send 20 bags cement to Whitefield site")
    r = await say(client, h, "Whitefield mein 15 bori cement laga")
    assert "भेज दूँ" in r["reply"]["text"], r
    r = await say(client, h, "haan bhejo")
    assert r["status"] == "executed" and "भेजा" in r["reply"]["text"], r


def test_sentences_quoted_in_the_finale_guide():
    from app.projects.nlu import parse_site
    from tests.test_projects import CAT, SITES
    a = parse_site("Naya project Electronic City villa Patil ke liye", SITES, CAT).actions[0]
    assert (a.reference, a.party) == ("Electronic City Villa", "Patil")
    a = parse_site("HSR se 10 bori cement wapas aaya", SITES, CAT).actions[-1]
    assert a.type == "site" and a.direction == "return"
    cat = {**CAT, "sand": "M-Sand"}
    u = parse_site("Ganesh Sand se HSR ke liye 10 ton sand kharida 9500", SITES, cat)
    assert [x.type for x in u.actions] == ["purchase", "site"] and u.actions[0].items[0].name == "M-Sand"
    assert u.actions[0].party == "Ganesh Sand"
    p = rules.parse("Karnataka Cement se 200 bori cement kharida 77000", "hi", "builder", {"cement": "UltraTech Cement 50kg"})
    assert p.actions[0].party == "Karnataka Cement"
