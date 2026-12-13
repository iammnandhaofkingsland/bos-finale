"""Voice recorder lab: a fake SpeechRecognition that behaves like the real ones, including the awkward parts.

Real Chrome/Edge: continuous mode ends by itself after a few seconds of quiet; the restart gap drops audio;
interim text can be replaced wholesale by the final; errors (no-speech, network, aborted) fire before onend.
Safari/iOS: continuous is ignored, the session ends after one phrase.
Each scenario below is something a shop owner actually does.
"""
import asyncio
import os
HERE = os.path.dirname(os.path.abspath(__file__))   # results land next to the script
import json
import sys

from playwright.async_api import async_playwright

BASE = "http://127.0.0.1:8080"

# A fake recogniser driven by a per-test script. Each step: [kind, afterMs, payload]
#   say   : a final phrase
#   mid   : an interim (not final) phrase
#   end   : the engine stops by itself (Chrome does this on quiet)
#   err   : fires onerror with payload, then onend
#   stall : silence, nothing fires
FAKE = r"""
(() => {
  window.__log = []; window.__sent = null; window.__mics = 0;
  const log = (s) => window.__log.push(`${Date.now() - window.__t0}ms ${s}`);
  window.__t0 = Date.now();
  class FakeSR {
    constructor() { this.continuous = false; this.interimResults = false; this.lang = ""; this.maxAlternatives = 1;
                    this._i = 0; this._res = []; this._timers = []; FakeSR.made = (FakeSR.made || 0) + 1; }
    start() {
      log(`start #${FakeSR.made} lang=${this.lang} cont=${this.continuous}`);
      if (FakeSR.live) { const e = new Error("already started"); e.name = "InvalidStateError"; throw e; }
      FakeSR.live = this; this._dead = false; this._res = [];
      let t = 0;
      const plan = (window.__plan || []).slice(window.__pos || 0);
      for (const [kind, gap, payload] of plan) {
        t += gap;
        this._timers.push(setTimeout(() => {
          if (this._dead) return;
          window.__pos = (window.__pos || 0) + 1;
          if (kind === "say" || kind === "mid") {
            const isFinal = kind === "say";
            if (this._res.length && !this._res[this._res.length - 1].isFinal) this._res.pop();
            this._res.push(Object.assign([{ transcript: payload }], { isFinal }));
            log(`${kind} "${payload}"`);
            this.onresult && this.onresult({ results: this._res });
          } else if (kind === "end") {
            log("engine ended by itself"); this._stop();
          } else if (kind === "err") {
            log(`error ${payload}`);
            this.onerror && this.onerror({ error: payload });
            this._stop();
          }
        }, t));
      }
    }
    _stop() { if (this._dead) return; this._dead = true; FakeSR.live = null;
              this._timers.forEach(clearTimeout); setTimeout(() => this.onend && this.onend(), 10); }
    stop() { log("stop() called"); this._stop(); }
    abort() { log("abort() called"); this._stop(); }
  }
  window.SpeechRecognition = window.webkitSpeechRecognition = FakeSR;
  // the meter asks for the mic separately: count the asks, and let a test deny them
  const realGUM = navigator.mediaDevices && navigator.mediaDevices.getUserMedia;
  navigator.mediaDevices.getUserMedia = (c) => {
    window.__mics++; log("getUserMedia #" + window.__mics);
    if (window.__denyMic) return Promise.reject(new DOMException("Permission denied", "NotAllowedError"));
    return Promise.reject(new DOMException("no mic in lab", "NotFoundError"));
  };
  const ss = window.speechSynthesis;
  if (ss) { ss.getVoices = () => [{ name: "Test en", lang: "en-IN" }]; ss.speak = (u) => setTimeout(() => u.onend && u.onend(), 20); }
})();
"""

SCENARIOS = [
    # name, plan, pause setting, what should happen
    ("one short phrase", [["say", 500, "sold 2 kg sugar for 100"]], "normal",
     "sends 'sold 2 kg sugar for 100'"),
    ("thinks mid-sentence (2s gap)", [["mid", 400, "sold 2 kg"], ["say", 400, "sold 2 kg sugar"],
                                      ["stall", 2000, ""], ["say", 300, "sold 2 kg sugar for 100"]], "normal",
     "waits through the pause, sends the whole sentence"),
    ("engine quits mid-sentence (Chrome)", [["say", 400, "sold 2 kg sugar"], ["end", 300, ""],
                                            ["say", 600, "for 100 rupees"]], "normal",
     "restarts and keeps both halves"),
    ("interim never finalised before restart", [["mid", 400, "sold 2 kg sugar for"], ["end", 300, ""],
                                                ["say", 500, "one hundred"]], "normal",
     "keeps the interim words, no duplication"),
    ("no-speech error then speaks", [["err", 600, "no-speech"], ["say", 700, "Ramesh paid 500"]], "normal",
     "recovers and sends"),
    ("network drops", [["err", 500, "network"]], "normal", "says the network failed, does not hang"),
    ("mic blocked", [["err", 400, "not-allowed"]], "normal", "says the mic is blocked, closes"),
    ("long dictation, several engine stops", [["say", 400, "sold 2 kg sugar 100"], ["end", 200, ""],
                                              ["say", 500, "and 1 kg dal 120"], ["end", 200, ""],
                                              ["say", 500, "to Ramesh on credit"]], "normal",
     "all three parts kept in order"),
    ("silence only", [["stall", 3000, ""]], "normal", "closes and says it heard nothing"),
    ("slow speaker, short pause setting", [["say", 400, "sold"], ["stall", 1800, ""], ["say", 200, "sold 2 kg sugar for 100"]],
     "short", "must not book the fragment 'sold'"),
    ("long thinking pause mid-sentence", [["say", 400, "sold 2 kg sugar for"], ["stall", 4200, ""],
                                          ["say", 300, "sold 2 kg sugar for 100"]], "normal",
     "waits because the sentence ends on 'for', then sends the whole thing"),
    ("engine restates the whole sentence", [["say", 400, "Ramesh ko 2 kilo"], ["say", 600, "Ramesh ko 2 kilo cheeni"],
                                            ["say", 600, "Ramesh ko 2 kilo cheeni 100 rupaye udhaar"]], "normal",
     "no duplicated words"),
    ("trailing bare number", [["say", 400, "sold 2 kg sugar 1"], ["stall", 3400, ""],
                              ["say", 300, "sold 2 kg sugar 150"]], "normal",
     "a half-said amount waits"),
]


async def run(pg, name, plan, pause, expect):
    await pg.evaluate("window.__log = []; window.__pos = 0; window.__t0 = Date.now(); window.__sent = null;")
    await pg.evaluate(f"window.__plan = {json.dumps(plan)}")
    await pg.evaluate(f"S.pause = {json.dumps(pause)}")
    await pg.evaluate("window.go('talk')")
    await pg.wait_for_timeout(300)
    await pg.evaluate("window.startListening(null, {})")
    total = sum(s[1] for s in plan) + 12000
    await pg.wait_for_timeout(total)
    sent = await pg.evaluate("window.__sent")
    open_ = await pg.evaluate("!!document.querySelector('#listen.on')")
    stuck = await pg.evaluate("!!(typeof LS !== 'undefined' && LS && !LS.done)")
    toast = await pg.evaluate("document.querySelector('.toast.on')?.textContent || ''")
    log = await pg.evaluate("window.__log")
    mics = await pg.evaluate("window.__mics")
    return {"name": name, "expect": expect, "sent": sent, "still_open": open_, "stuck": stuck,
            "toast": toast, "mics": mics, "log": log}


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=os.environ.get("BOS_CHROME") or None, args=["--no-sandbox"])
        ctx = await b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        await ctx.add_init_script(FAKE)
        pg = await ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append("PAGEERROR " + str(e)[:200]))
        pg.on("console", lambda m: errs.append("CONSOLE " + m.text[:200]) if m.type == "error" else None)
        await pg.goto(BASE + "/app/")
        await pg.wait_for_timeout(1200)
        await pg.click('[data-l="en"]')
        await pg.click("#obNext")
        await pg.wait_for_timeout(400)
        await pg.click("#pDemo")
        await pg.wait_for_function("typeof S !== 'undefined' && S.token && document.querySelector('.mesh')", timeout=60000)
        await pg.wait_for_timeout(2000)
        # capture what gets sent instead of really sending
        await pg.evaluate("window.__origSend = window.send; window.send = (t, ch) => { window.__sent = t; };")
        out = []
        for name, plan, pause, expect in SCENARIOS:
            r = await run(pg, name, plan, pause, expect)
            out.append(r)
            flag = "STUCK" if r["stuck"] else ("OPEN" if r["still_open"] else "ok")
            print(f"\n=== {name}  [{flag}]")
            print(f"    expect: {expect}")
            print(f"    sent:   {r['sent']!r}   toast: {r['toast'][:60]!r}   mic asks: {r['mics']}")
            for line in r["log"][:14]:
                print("      " + line)
            # reset between runs
            await pg.evaluate("try{document.querySelector('#recCancel')?.click()}catch(e){}; try{LS=null}catch(e){};")
            await pg.wait_for_timeout(500)
            await pg.evaluate("window.__mics = 0")
        print("\nPAGE ERRORS:", errs[:10])
        json.dump(out, open(HERE + "/voicelab.json", "w"), indent=1)
        await b.close()

asyncio.run(main())
