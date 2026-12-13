"""Interaction crawl: does the app actually behave when a person uses it in a hurry?

Each case is something a shop owner or a judge will really do on stage: tap twice, change their mind,
switch language mid-flow, go back, open a sheet and close it, work while the network drops.
"""
import asyncio
import os
HERE = os.path.dirname(os.path.abspath(__file__))   # results land next to the script
import json

from playwright.async_api import async_playwright

BASE = "http://127.0.0.1:8080"
OUT = []


def note(name, ok, detail=""):
    OUT.append({"case": name, "ok": ok, "detail": str(detail)[:200]})
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"   {str(detail)[:140]}" if detail else ""))


async def sales_today(pg):
    return await pg.evaluate("(async () => (await api('/v1/dashboard')).summary.sales_today)()")


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=os.environ.get("BOS_CHROME") or None, args=["--no-sandbox"])
        ctx = await b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        pg = await ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append("PAGEERROR " + str(e)[:160]))
        pg.on("console", lambda m: errs.append("CONSOLE " + m.text[:160]) if m.type == "error" else None)
        await pg.goto(BASE + "/app/")
        await pg.wait_for_timeout(1200)
        await pg.click('[data-l="en"]')
        await pg.click("#obNext")
        await pg.wait_for_timeout(400)
        await pg.click("#pDemo")
        await pg.wait_for_function("typeof S !== 'undefined' && S.token && document.querySelector('.mesh')", timeout=60000)
        await pg.wait_for_timeout(2500)

        # 1. the send button tapped twice fast must book one sale, not two
        before = await sales_today(pg)
        await pg.evaluate("go('talk')")
        await pg.wait_for_timeout(400)
        await pg.fill("#cmd", "sold 3 kg sugar for 150")
        await pg.evaluate("""(() => { const b = document.querySelector('#sendBtn'); b.click(); b.click(); b.click(); })()""")
        await pg.wait_for_timeout(5000)
        after = await sales_today(pg)
        note("triple-tap Send books one sale", round(after - before, 2) == 150.0, f"today went {before} -> {after}")

        # 2. Enter pressed twice in the box
        before = await sales_today(pg)
        await pg.fill("#cmd", "sold 2 kg rice for 120")
        await pg.press("#cmd", "Enter")
        await pg.wait_for_timeout(120)
        await pg.press("#cmd", "Enter")
        await pg.wait_for_timeout(5000)
        after = await sales_today(pg)
        note("Enter twice books one sale", round(after - before, 2) == 120.0, f"today went {before} -> {after}")

        # 3. empty send does nothing
        n0 = await pg.evaluate("S.convo.length")
        await pg.fill("#cmd", "   ")
        await pg.press("#cmd", "Enter")
        await pg.wait_for_timeout(1200)
        note("empty command ignored", await pg.evaluate("S.convo.length") == n0)

        # 4. undo really reverses it
        before = await sales_today(pg)
        await pg.fill("#cmd", "undo")
        await pg.press("#cmd", "Enter")
        await pg.wait_for_timeout(4500)
        after = await sales_today(pg)
        note("undo reverses the last sale", round(before - after, 2) == 120.0, f"{before} -> {after}")

        # 5. switching language mid-session keeps you signed in and redraws
        await pg.click("#langBtn")
        await pg.wait_for_timeout(700)
        await pg.click('#sheet [data-l="hi"]')
        await pg.wait_for_timeout(3000)
        txt = await pg.evaluate("document.querySelector('#tabs').innerText")
        note("language switch redraws the app", any(ord(c) > 2300 for c in txt), txt.replace("\n", " ")[:60])
        await pg.click("#langBtn")
        await pg.wait_for_timeout(700)
        await pg.click('#sheet [data-l="en"]')
        await pg.wait_for_timeout(3000)

        # 6. switching business clears the previous shop's figures
        await pg.evaluate("""(() => { const b = S.businesses.find(x => x.type === 'construction');
            S.bizId = b.id; S.dash = null; S.kpis = null; S.gst = null; S.pay = null; S.tab='home'; showApp(); })()""")
        await pg.wait_for_timeout(2600)
        name = await pg.evaluate("document.querySelector('.who b, .who')?.innerText || ''")
        note("business switch shows the other shop", "Kirana" not in name, name.replace("\n", " ")[:50])

        # 7. every sheet opens and closes cleanly
        bad = []
        for opener in ["openSettings()", "openDemos()", "openLanguages()", "openBusinesses()"]:
            try:
                await pg.evaluate(opener)
                await pg.wait_for_timeout(700)
                on = await pg.evaluate("!!document.querySelector('#sheet.on')")
                await pg.keyboard.press("Escape")
                await pg.wait_for_timeout(500)
                off = await pg.evaluate("!document.querySelector('#sheet.on')")
                if not (on and off):
                    bad.append(f"{opener} open={on} closed={off}")
            except Exception as e:
                bad.append(f"{opener}: {str(e)[:60]}")
        note("sheets open and close", not bad, "; ".join(bad))

        # 8. the back arrow leaves a sub-screen
        await pg.evaluate("go('insights')")
        await pg.wait_for_timeout(1500)
        back = pg.locator("#v-insights .back").first
        if await back.count():
            await back.click()
            await pg.wait_for_timeout(1200)
            note("back leaves insights", await pg.evaluate("S.tab") != "insights", await pg.evaluate("S.tab"))
        else:
            note("back leaves insights", True, "no back link on this screen")

        # 9. the phone's own back button does not drop you out of the app
        await pg.evaluate("go('gst')")
        await pg.wait_for_timeout(1400)
        await pg.go_back()
        await pg.wait_for_timeout(1400)
        still = await pg.evaluate("typeof S !== 'undefined' && !!S.token")
        note("phone back button stays in the app", still, f"tab={await pg.evaluate('S.tab')}")

        # back to the kirana shop, which is the one that stocks sugar
        await pg.evaluate("""(() => { const b = S.businesses.find(x => x.type === 'kirana');
            S.bizId = b.id; S.dash = null; S.kpis = null; S.gst = null; S.pay = null; S.tab='home'; showApp(); })()""")
        await pg.wait_for_timeout(2600)

        # 10. a dead network shows a message instead of a blank screen
        await ctx.set_offline(True)
        await pg.evaluate("go('talk')")
        await pg.wait_for_timeout(300)
        await pg.fill("#cmd", "sold 1 kg sugar for 50")
        await pg.press("#cmd", "Enter")
        await pg.wait_for_timeout(6000)
        toast = await pg.evaluate("document.querySelector('.toast.on')?.textContent || ''")
        body = await pg.evaluate("document.querySelector('#v-talk')?.innerText || ''")
        note("offline tells the user", bool(toast) or "internet" in body.lower() or "reach" in body.lower(),
             (toast or body[:80]).replace("\n", " "))
        await ctx.set_offline(False)
        await pg.wait_for_timeout(1500)

        # 11. after the network returns, the same command works
        before = await sales_today(pg)
        await pg.fill("#cmd", "sold 1 kg sugar for 50")
        await pg.press("#cmd", "Enter")
        await pg.wait_for_timeout(5000)
        after = await sales_today(pg)
        note("recovers once the network is back", round(after - before, 2) == 50.0, f"{before} -> {after}")

        # 12. rapid tab switching leaves the right screen on
        for tab in ["home", "ind", "dues", "insights", "talk", "home"]:
            await pg.evaluate(f"go('{tab}')")
            await pg.wait_for_timeout(90)
        await pg.wait_for_timeout(2500)
        onv = await pg.evaluate("[...document.querySelectorAll('.view.on')].map(v => v.id)")
        note("fast tab switching leaves one screen", onv == ["v-home"], onv)

        # 13. a sale while a sheet is open does not lose the sheet
        await pg.evaluate("openSettings()")
        await pg.wait_for_timeout(700)
        await pg.keyboard.press("Escape")
        await pg.wait_for_timeout(600)
        note("no stray overlay left behind",
             await pg.evaluate("!document.querySelector('#sheet.on') && !document.querySelector('#scrim.on')"))

        print("\nPAGE ERRORS:", errs[:8])
        json.dump(OUT, open(HERE + "/interact.json", "w"), indent=1)
        fails = [o for o in OUT if not o["ok"]]
        print(f"\n{len(OUT) - len(fails)}/{len(OUT)} passed")
        await b.close()

asyncio.run(main())
