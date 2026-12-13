import asyncio
import os
HERE = os.path.dirname(os.path.abspath(__file__))   # results land next to the script
from playwright.async_api import async_playwright
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=os.environ.get("BOS_CHROME") or None, args=["--no-sandbox"])
        ctx = await b.new_context(viewport={"width":390,"height":844}, device_scale_factor=2, is_mobile=True, has_touch=True)
        pg = await ctx.new_page()
        await pg.goto("http://127.0.0.1:8080/app/"); await pg.wait_for_timeout(1200)
        await pg.click('[data-l="en"]'); await pg.click("#obNext"); await pg.wait_for_timeout(400)
        await pg.click("#pDemo")
        await pg.wait_for_function("typeof S !== 'undefined' && S.token && document.querySelector('.mesh')", timeout=60000)
        await pg.wait_for_timeout(2500)
        print(await pg.evaluate("""(() => {
          const rr=[]; for (const el of document.querySelectorAll('.fix,.warn,.bad,.good,.pill,.tag,.st,.chip,.badge,.stat,.sub')) {
            const s=getComputedStyle(el); const txt=(el.textContent||'').trim().slice(0,22);
            if (txt) rr.push([txt, s.color, s.backgroundColor, s.fontSize]); }
          window.__cc = rr.slice(0,14); return window.__cc; })()"""))
        print("---")
        print(await pg.evaluate("""(() => {
          const r = [];
          for (const sel of ['.chip','.tag','.pill','.badge','.st','.gtab']) {
            const e = document.querySelector(sel);
            if (e) { const s = getComputedStyle(e); r.push([sel, e.textContent.trim().slice(0,20), s.color, s.backgroundColor]); }
          }
          // the thing reported as offscreen
          const off = [...document.querySelectorAll('*')].find(x => (x.textContent||'').includes('paid 2000 by UPI') && x.children.length===0);
          if (off) { let n = off, chain = [];
            for (let i=0;i<4 && n;i++){ const s=getComputedStyle(n); chain.push(`${n.tagName}.${n.className}`.slice(0,40)+` ovx=${s.overflowX} w=${Math.round(n.getBoundingClientRect().width)} sw=${n.scrollWidth}`); n=n.parentElement; }
            r.push(['OFFSCREEN-CHAIN', chain]); }
          return r; })()"""))
        await pg.screenshot(path=HERE + "/home_en.png")
        await pg.evaluate("go('gst')"); await pg.wait_for_timeout(1600)
        await pg.screenshot(path=HERE + "/gst_en.png")
        await pg.evaluate("go('dues')"); await pg.wait_for_timeout(1500)
        await pg.screenshot(path=HERE + "/dues_en.png")
        await b.close()
asyncio.run(main())
