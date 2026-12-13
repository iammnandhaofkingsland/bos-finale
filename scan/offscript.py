"""Off-script: what a mentor types when nobody is watching.

The finale's first evaluation gives 20% to live reliability: "mentors use it themselves, off-script, and it
holds up". This throws the sentences a curious stranger actually tries at every kind of shop — half-sentences,
wrong languages, nonsense, numbers alone, rude, emoji, very long — and checks one thing: BOS never crashes. Every
reply must be an answer, a question back, or a polite "I didn't catch that"; never a failure.

Run with the app serving on 127.0.0.1:8080. Writes offscript.json."""
import json
import time
import urllib.request

B = "http://127.0.0.1:8080"
SENTENCES = [
    # half-sentences and fragments
    "sold", "50", "cement", "Whitefield", "send", "undo", "yes", "no", "haan", "?", "...", "ok",
    # ordinary things, said oddly
    "sold sugar", "Ramesh paid", "paid 500", "2 kg", "bheja", "Whitefield 200%", "Whitefield -5 bags cement",
    "send 0 bags cement to Whitefield site", "send 9999999 bags cement to HSR", "Whitefield used cement",
    "new project", "new project for Patil", "site", "sites", "project status", "all projects ka hisaab",
    # mixed languages and scripts
    "व्हाइटफील्ड में सीमेंट कितना है", "ವೈಟ್‌ಫೀಲ್ಡ್ ಸೈಟ್ ಸ್ಥಿತಿ", "Whitefield சைட் நிலை", "HSR ki report", "is mahine ka hisaab",
    "kya mangwana hai", "what should I order", "purchase list bhejo", "monthly report", "last month report",
    # questions a mentor asks to test it
    "what can you do", "who are you", "help", "how much money did I make", "who owes me the most",
    "what is my GST", "aaj kitna sale hua", "sab kuch batao", "show me everything",
    # things that are not business at all
    "tell me a joke", "what's the weather", "asdfgh qwerty", "🙂👍", "1234567890", "<script>alert(1)</script>",
    "'; DROP TABLE projects; --", "a" * 300, "Whitefield " * 40,
    # rude and impatient
    "you are useless", "why so slow", "cancel everything", "delete all data",
]


# Not crashing is the floor. These are the answers that would still lose a mentor's point: each was a real reply
# on 12 December, before the second pass. A reply that contains a "never" phrase is counted as a failure.
NEVER = {
    "help": ["didn't catch"], "what can you do": ["didn't catch"], "how much money did I make": ["didn't catch"],
    "send 0 bags cement to Whitefield site": ["Sent 0", "no project called"], "Whitefield 200%": ["100% complete"],
    "new project for Patil": ["New Project For"], "why so slow": ["is new"], "<script>alert(1)</script>": ["is new"],
    "what is my GST": [",000,"], "yes": ["didn't catch"], "send": ["Nothing is waiting"],
    "delete all data": ["didn't catch"], "last month report": ["so far"],
}


def call(method, path, body, tok, biz):
    req = urllib.request.Request(B + path, method=method, data=json.dumps(body).encode() if body is not None else None)
    req.add_header("Content-Type", "application/json")
    req.add_header("Authorization", "Bearer " + tok)
    req.add_header("X-Business-Id", biz)
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.status, json.loads(r.read())


def main():
    req = urllib.request.Request(B + "/v1/demo/guest", method="POST", data=b"{}")
    req.add_header("Content-Type", "application/json")
    g = json.loads(urllib.request.urlopen(req, timeout=120).read())
    tok = g["access_token"]
    req = urllib.request.Request(B + "/v1/businesses"); req.add_header("Authorization", "Bearer " + tok)
    bl = json.loads(urllib.request.urlopen(req).read())
    bl = bl.get("businesses", bl)
    out, bad = [], 0
    for shop in [b for b in bl if b["type"] in ("builder", "kirana", "wholesale")]:
        for s in SENTENCES:
            t0 = time.time()
            try:
                code, r = call("POST", "/v1/commands", {"text": s, "channel": "text"}, tok, shop["id"])
                status = r.get("status")
                reply = (r.get("reply") or {}).get("text", "")
                ok = code == 200 and status != "failed" and not any(x in reply for x in NEVER.get(s, []))
            except urllib.error.HTTPError as e:
                code, status, reply = e.code, "http_error", e.read()[:120].decode("utf-8", "replace")
                ok = e.code in (400, 422)       # a validation refusal is a polite no, not a crash
            ms = int((time.time() - t0) * 1000)
            bad += 0 if ok else 1
            out.append({"shop": shop["type"], "text": s[:80], "status": status, "ok": ok, "ms": ms, "reply": reply[:140]})
            if not ok:
                print(f"  FAIL [{shop['type']}] {s[:50]!r} -> {status} {reply[:80]}")
    for path in ["/v1/projects", "/v1/report", "/v1/report?month=2026-11", "/v1/report?month=1999-01", "/v1/purchase-list",
                 "/v1/report?lang=xx", "/v1/report?month=2026-13"]:
        for shop in bl:
            try:
                code, _ = call("GET", path, None, tok, shop["id"])
                ok = code == 200
            except urllib.error.HTTPError as e:
                code, ok = e.code, e.code in (400, 404, 422)
            bad += 0 if ok else 1
            out.append({"shop": shop["type"], "text": "GET " + path, "status": code, "ok": ok, "ms": 0, "reply": ""})
            if not ok:
                print(f"  FAIL [{shop['type']}] GET {path} -> {code}")
    json.dump(out, open("offscript.json", "w"), indent=1, ensure_ascii=False)
    slow = sorted(out, key=lambda x: -x["ms"])[:3]
    print(f"{len(out) - bad}/{len(out)} held up · slowest: " + ", ".join(f"{x['text'][:24]!r} {x['ms']}ms" for x in slow))


if __name__ == "__main__":
    main()
