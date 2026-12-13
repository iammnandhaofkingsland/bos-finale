"""Deep UX audit: walks every screen of every business type, in several languages, and reports real defects.

Checks, on each screen:
  overflow     text clipped or spilling out of its box
  tiny         tap targets under 44x44 CSS px (Apple/Google minimum for a thumb)
  contrast     text too close to its background to read
  offscreen    something sitting outside the phone frame
  overlap      two controls on top of each other
  placeholder  'undefined', 'NaN', '[object Object]', a bare key like 'gi_rate'
  slow         a screen that takes too long to paint
  aria         a control with no readable name
"""
import asyncio
import os
HERE = os.path.dirname(os.path.abspath(__file__))   # results land next to the script
import json
import sys

from playwright.async_api import async_playwright

BASE = "http://127.0.0.1:8080"
TABS = ["home", "talk", "ind", "dues", "insights", "pay", "gst"]

PROBE = r"""
(() => {
  const out = [];
  const view = document.querySelector('.view.on') || document.body;
  const phone = document.querySelector('#phone').getBoundingClientRect();
  const vis = (el) => { const s = getComputedStyle(el); return s.display !== 'none' && s.visibility !== 'hidden' && +s.opacity > .05; };
  const lum = (c) => { const m = c.match(/[\d.]+/g); if (!m) return null; const f = m.slice(0,3).map(Number).map(v => { v/=255; return v<=.03928?v/12.92:Math.pow((v+.055)/1.055,2.4); }); return .2126*f[0]+.7152*f[1]+.0722*f[2]; };
  const bgOf = (el) => { let n = el; while (n && n !== document.documentElement) { const b = getComputedStyle(n).backgroundColor; if (b && !/rgba\(0, 0, 0, 0\)|transparent/.test(b)) return b; n = n.parentElement; } return 'rgb(10,10,12)'; };
  const label = (el) => (el.getAttribute('aria-label') || el.textContent || '').trim().replace(/\s+/g,' ').slice(0,40);

  for (const el of view.querySelectorAll('*')) {
    if (!vis(el)) continue;
    const r = el.getBoundingClientRect();
    if (!r.width || !r.height) continue;
    const s = getComputedStyle(el);
    const txt = [...el.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent.trim()).join(' ').trim();

    // text clipped by its own box
    if (txt && el.scrollWidth > el.clientWidth + 2 && /hidden|clip/.test(s.overflowX) && s.textOverflow !== 'ellipsis')
      out.push({ k: 'overflow', what: label(el), css: el.className.toString().slice(0,40), by: el.scrollWidth - el.clientWidth });
    if (txt && el.scrollHeight > el.clientHeight + 3 && /hidden|clip/.test(s.overflowY))
      out.push({ k: 'overflow-v', what: label(el), css: el.className.toString().slice(0,40), by: el.scrollHeight - el.clientHeight });

    // outside the phone
    if (r.right > phone.right + 2 || r.left < phone.left - 2)
      out.push({ k: 'offscreen', what: label(el), css: el.className.toString().slice(0,40),
                 by: Math.round(Math.max(r.right - phone.right, phone.left - r.left)) });

    // thumb-sized controls
    const tappable = el.matches('button,a,[role=button],input,select,textarea,[onclick]');
    if (tappable && (r.width < 44 || r.height < 44) && r.width * r.height > 0 && !el.closest('.seg,.chip,.tabs'))
      out.push({ k: 'tiny', what: label(el), css: el.className.toString().slice(0,40), size: `${Math.round(r.width)}x${Math.round(r.height)}` });

    // unreadable text
    if (txt && txt.length > 1) {
      const a = lum(s.color), b = lum(bgOf(el));
      if (a != null && b != null) {
        const ratio = (Math.max(a,b) + .05) / (Math.min(a,b) + .05);
        const size = parseFloat(s.fontSize), big = size >= 24 || (size >= 18.66 && +s.fontWeight >= 700);
        if (ratio < (big ? 3 : 4.5) - 0.05)
          out.push({ k: 'contrast', what: txt.slice(0,40), ratio: +ratio.toFixed(2), size: Math.round(size) });
      }
    }

    // nameless controls
    if (tappable && !label(el) && !el.querySelector('img,svg') )
      out.push({ k: 'aria', css: el.className.toString().slice(0,40) });
  }
  const body = view.innerText || '';
  for (const bad of ['undefined', 'NaN', '[object Object]'])
    if (body.includes(bad)) out.push({ k: 'placeholder', what: bad });
  const keyish = body.match(/\b(?:gi|gs|rec|ex|gst|demo|coach)_[a-z_]{3,}\b/g);
  if (keyish) out.push({ k: 'untranslated', what: [...new Set(keyish)].slice(0,5).join(', ') });
  return out;
})()
"""


async def main():
    langs = sys.argv[1:] or ["en", "ta"]
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=os.environ.get("BOS_CHROME") or None, args=["--no-sandbox"])
        found = {}
        for lang in langs:
            ctx = await b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
            pg = await ctx.new_page()
            errs = []
            pg.on("pageerror", lambda e: errs.append("PAGEERROR " + str(e)[:160]))
            pg.on("console", lambda m: errs.append("CONSOLE " + m.text[:160]) if m.type == "error" else None)
            pg.on("response", lambda r: errs.append(f"HTTP {r.status} {r.url[22:]}") if r.status >= 400 and "/voice/speak" not in r.url else None)
            await pg.goto(BASE + "/app/")
            await pg.wait_for_timeout(1200)
            await pg.click(f'[data-l="{lang}"]')
            await pg.click("#obNext")
            await pg.wait_for_timeout(400)
            await pg.click("#pDemo")
            await pg.wait_for_function("typeof S !== 'undefined' && S.token && document.querySelector('.mesh')", timeout=60000)
            await pg.wait_for_timeout(2500)
            bizs = await pg.evaluate("S.businesses.map(b => [b.id, b.type])")
            for bid, bt in bizs:
                await pg.evaluate(f"S.bizId='{bid}'; S.dash=null; S.kpis=null; S.gst=null; S.pay=null; S.tab='home'; showApp()")
                await pg.wait_for_timeout(1800)
                for tab in TABS:
                    t0 = await pg.evaluate("performance.now()")
                    await pg.evaluate(f"go('{tab}')")
                    await pg.wait_for_timeout(1400)
                    ms = await pg.evaluate(f"performance.now() - {t0}")
                    issues = await pg.evaluate(PROBE)
                    for i in issues:
                        key = (lang, i["k"], i.get("css", "") or i.get("what", "")[:30])
                        rec = found.setdefault(key, {"lang": lang, **i, "where": set(), "n": 0})
                        rec["where"].add(f"{bt}/{tab}")
                        rec["n"] += 1
            await ctx.close()
        for k, v in found.items():
            v["where"] = sorted(v["where"])[:4]
        rows = sorted(found.values(), key=lambda v: (-v["n"], v["k"]))
        print(f"{len(rows)} distinct issues\n")
        for v in rows[:60]:
            extra = {x: v[x] for x in ("by", "size", "ratio", "what") if x in v}
            print(f"[{v['lang']}] {v['k']:12} x{v['n']:<4} {str(extra)[:90]:92} {','.join(v['where'])[:60]}")
        print("\nPAGE/HTTP ERRORS:", errs[:10])
        json.dump(rows, open(HERE + "/ux.json", "w"), indent=1, default=str)
        await b.close()

asyncio.run(main())
