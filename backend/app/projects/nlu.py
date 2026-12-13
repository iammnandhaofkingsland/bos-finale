"""Understanding a sentence about a site.

Runs before the general rules engine, and only claims a sentence when it is clearly about a project: it names a
project this business already runs, or it says "site" / "project" in one of eight languages. Everything else
goes on to the ordinary parser untouched, so a kirana owner saying "sold 2 kg sugar" never meets this code.

The output is an ordinary ParsedAction of type "site", so the rest of the pipeline — resolve, the guardrail,
the agents, undo — treats a site entry exactly like a sale."""
from __future__ import annotations

import re

from app.nlu import rules
from app.nlu.numbers import normalize_numbers
from app.nlu.schema import ParsedAction, ParsedItem, Understanding

SITE_WORDS = {"site", "sites", "project", "projects", "sait", "saait", "saiṭ", "prajekt", "projekt",
              "साइट", "प्रोजेक्ट", "प्रोजेक्ट्स", "ಸೈಟ್", "ಪ್ರಾಜೆಕ್ಟ್", "சைட்", "சைட்டு", "ப்ராஜெக்ட்", "திட்டம்",
              "సైట్", "ప్రాజెక్ట్", "സൈറ്റ്", "പ്രോജക്ട്", "साईट", "প্রজেক্ট", "সাইট"}
SEND = {"send", "sent", "sending", "dispatch", "dispatched", "bhejo", "bheja", "bheje", "bheji", "bhej", "bhijwa", "bhijwao",
        "pahunchao", "pahunchaya", "transfer", "transferred", "shift", "shifted", "issue", "issued", "deliver", "delivered",
        "भेजो", "भेजा", "भेजे", "भेजी", "भिजवाया", "ಕಳುಹಿಸಿ", "ಕಳುಹಿಸಿದೆ", "ಕಳಿಸಿದೆ", "ಕಳಿಸು", "அனுப்பு", "அனுப்பினேன்",
        "அனுப்பினோம்", "அனுப்பியாச்சு", "పంపు", "పంపాను", "పంపించాను", "അയച്ചു", "അയക്കൂ", "पाठवले", "पाठवा", "পাঠাও", "পাঠালাম"}
USE = {"used", "use", "using", "consumed", "consume", "laga", "lagi", "lage", "lag", "lagaya", "lagaye", "istemal",
       "khapat", "khapa", "khatam", "kharch", "upyog", "utilised", "utilized", "poured",
       "लगा", "लगी", "लगे", "लगाया", "इस्तेमाल", "खपत", "खत्म", "ಬಳಸಿದೆ", "ಬಳಸಿದ್ದೇವೆ", "ಖರ್ಚಾಯಿತು", "பயன்படுத்தினோம்",
       "பயன்படுத்தினேன்", "செலவானது", "ఉపయోగించాం", "వాడాము", "వాడాం", "ഉപയോഗിച്ചു", "वापरले", "वापरला", "ব্যবহার", "লাগল"}
RETURN = {"returned", "return", "back", "wapas", "vapas", "wapis", "vapis", "lautaya", "laut", "वापस", "लौटाया",
          "ಹಿಂತಿರುಗಿ", "ವಾಪಸ್", "திரும்ப", "திரும்பி", "తిరిగి", "വാപസ്", "തിരികെ", "परत", "ফেরত"}
PLAN = {"need", "needs", "needed", "require", "required", "requirement", "estimate", "estimated", "budget", "chahiye",
        "chaahiye", "lagega", "lagegi", "lagenge", "चाहिए", "लगेगा", "लगेगी", "लगेंगे", "ಬೇಕು", "ಬೇಕಾಗುತ್ತದೆ", "வேண்டும்",
        "தேவை", "కావాలి", "అవసరం", "വേണം", "ആവശ്യം", "हवे", "हवा", "लागेल", "লাগবে", "দরকার"}
NEW = {"new", "naya", "nayi", "naye", "start", "started", "starting", "shuru", "open", "begin", "नया", "नई", "शुरू",
       "ಹೊಸ", "புதிய", "புது", "కొత్త", "പുതിയ", "नवीन", "নতুন"}
LABOUR = {"labour", "labor", "labours", "labourers", "mazdoor", "majdoor", "mazdur", "majdur", "mistri", "mason", "masons",
          "worker", "workers", "karigar", "helper", "helpers", "coolie", "मजदूर", "मज़दूर", "मिस्त्री", "कारीगर",
          "ಕಾರ್ಮಿಕರು", "ಕೂಲಿ", "கூலி", "தொழிலாளர்", "కూలీలు", "కార్మికులు", "തൊഴിലാളി", "मजूर", "শ্রমিক", "মজুর"}
STATUS = {"status", "hisaab", "hisab", "report", "update", "kitna", "kitni", "kitne", "kya", "how", "what", "bacha",
          "bachi", "bache", "left", "remaining", "balance", "progress", "show", "batao", "हिसाब", "कितना", "बचा", "स्थिति",
          "ಎಷ್ಟು", "ಉಳಿದಿದೆ", "எவ்வளவு", "மீதி", "ఎంత", "మిగిలింది", "എത്ര", "ബാക്കി", "किती", "কত", "বাকি",
          "ಸ್ಥಿತಿ", "ಹೇಗಿದೆ", "நிலை", "நிலைமை", "எப்படி", "స్థితి", "ఎలా", "നില", "എങ്ങനെ", "स्थिती", "कसे", "অবস্থা", "কেমন",
          "kaisa", "kaisi", "kaise", "कैसा", "कैसी", "haal", "हाल"}
OVERVIEW_ONLY = {"all", "sab", "saare", "sare", "saari", "my", "mere", "meri", "mera", "our", "hamare", "the", "sabhi",
                 "सब", "सारे", "सभी", "मेरे", "ಎಲ್ಲಾ", "எல்லா", "అన్ని", "എല്ലാ", "सगळ्या", "সব"}
DONE = {"complete", "completed", "done", "finished", "finish", "ho", "hogaya", "hua", "hui", "pura", "poora", "khatam",
        "पूरा", "हो", "हुआ", "हुई", "ಮುಗಿದಿದೆ", "ಆಯಿತು", "முடிந்தது", "ஆச்சு", "పూర్తయింది", "అయింది", "കഴിഞ്ഞു",
        "पूर्ण", "झाले", "শেষ", "হয়েছে"}
PERCENT = {"percent", "pct", "per", "%", "pratishat", "प्रतिशत", "परसेंट", "ಶೇಕಡ", "சதவீதம்", "శాతం", "ശതമാനം", "टक्के", "শতাংশ"}
# a construction job's milestones and roughly how far along each one means the job is
STAGES: list[tuple[str, int, tuple[str, ...]]] = [
    ("excavation", 5, ("excavation", "digging", "khudai", "खुदाई")),
    ("foundation", 15, ("foundation", "neev", "neenv", "नींव", "ಅಡಿಪಾಯ", "அஸ்திவாரம்", "పునాది", "അടിത്തറ", "पाया", "ভিত")),
    ("plinth", 20, ("plinth", "plinth beam", "प्लिंथ")),
    ("columns", 30, ("column", "columns", "pillar", "pillars", "कॉलम", "खंभे")),
    ("slab", 45, ("slab", "roof", "chhat", "chat", "lenter", "lintel", "स्लैब", "छत", "ಸ್ಲ್ಯಾಬ್", "ಛಾವಣಿ", "ஸ்லாப்", "கூரை",
                  "స్లాబ్", "పైకప్పు", "സ്ലാബ്", "മേൽക്കൂര", "स्लॅब", "ছাদ")),
    ("brickwork", 55, ("brickwork", "masonry", "chinai", "chunai", "जुड़ाई", "चिनाई", "walls")),
    ("plastering", 70, ("plaster", "plastering", "plastered", "palster", "प्लास्टर", "ಪ್ಲಾಸ್ಟರ್", "பூச்சு", "ప్లాస్టరింగ్", "പ്ലാസ്റ്ററിംഗ്")),
    ("electrical", 75, ("electrical", "wiring", "वायरिंग")),
    ("plumbing", 78, ("plumbing", "pipeline", "प्लंबिंग")),
    ("flooring", 85, ("flooring", "tiling", "tiles", "floor", "फ़्लोरिंग", "फर्श", "टाइल")),
    ("painting", 93, ("painting", "paint", "rang", "पेंटिंग", "रंग", "ಪೇಂಟಿಂಗ್", "பெயிண்டிங்", "పెయింటింగ్", "പെയിന്റിംഗ്")),
    ("handover", 100, ("handover", "handed", "possession", "हैंडओवर")),
]
GENERIC_PROJECT_WORDS = {"site", "project", "villa", "house", "home", "duplex", "building", "apartment", "apartments", "flat",
                         "flats", "office", "warehouse", "godown", "shop", "complex", "tower", "towers", "phase", "block",
                         "the", "new", "naya", "residence", "bungalow", "renovation", "event"}
_WORD = re.compile(r"[\wऀ-෿%]+", re.UNICODE)


def project_aliases(name: str, location: str | None = None) -> list[str]:
    """The ways an owner says a project: its whole name, its first distinctive word ('Whitefield' for
    'Whitefield Villa'), and its location."""
    out = [name.lower().strip()]
    words = [w for w in _WORD.findall(name.lower()) if w not in GENERIC_PROJECT_WORDS and len(w) >= 3]
    if words:
        out.append(words[0])
    if location:
        out.append(location.lower().strip())
    return list(dict.fromkeys(a for a in out if a))


FILLERS = {"to", "from", "at", "in", "on", "for", "of", "the", "a", "came", "come", "comes", "went", "gone", "go", "got",
           "ko", "se", "me", "mein", "pe", "par", "ke", "ka", "ki", "liye", "wala", "wali", "aaj", "today", "aur", "and",
           "hai", "hain", "tha", "thi", "gaya", "gayi", "gaye", "diya", "kar", "karo", "kiya", "please", "pls",
           "को", "से", "में", "पे", "पर", "के", "का", "की", "लिए", "आज", "है", "हैं", "गया", "गई", "गए", "किया", "करो"}


def _latin(text: str) -> str:
    """The sentence with Indian-script words also spelled in Latin letters, so 'व्हाइटफील्ड' finds Whitefield."""
    from app.nlu.translit import to_latin
    out = []
    for w in _WORD.findall(text):
        out.append(w)
        if not w.isascii():
            try:
                lat = to_latin(w)
                if lat and lat.isascii():
                    out.append(lat.lower())
            except Exception:  # noqa: BLE001 - a word we cannot spell is simply not matched
                pass
    return " ".join(out)


def _sounds_like(a: str, b: str) -> bool:
    """'vhaitphild' ~ 'whitefield': same consonant skeleton, ignoring vowels and w/v, f/ph."""
    def skel(x: str) -> str:
        x = x.lower().replace("ph", "f").replace("w", "v").replace("ee", "i").replace("sh", "s")
        return re.sub(r"[aeiouyh]", "", x)
    sa, sb = skel(a), skel(b)
    return len(sa) >= 3 and (sa == sb or (len(sa) >= 4 and (sa.startswith(sb) or sb.startswith(sa))))


def find_project(text: str, projects: list[dict]) -> tuple[dict | None, str | None]:
    """The project the sentence names, by its longest alias. Returns (project, the words that named it)."""
    low = " " + " ".join(_WORD.findall(_latin(text).lower())) + " "
    best, said = None, None
    for p in projects:
        for a in [p["name"].lower(), *(p.get("aliases") or [])]:
            a = " ".join(_WORD.findall(a))
            if len(a) >= 3 and f" {a} " in low and (said is None or len(a) > len(said)):
                best, said = p, a
    if best is None:
        # an Indian-script spelling: compare sounds word by word ("व्हाइटफील्ड" -> vhaitphild -> Whitefield)
        spoken = [w for w in low.split() if w.isascii() and len(w) >= 4]
        for p in projects:
            for a in [p["name"].lower(), *(p.get("aliases") or [])]:
                first = (_WORD.findall(a) or [""])[0]
                for w in spoken:
                    if first not in GENERIC_PROJECT_WORDS and _sounds_like(w, first):
                        return p, w
    return best, said


def _new_project_name(tokens: list[str], low_tokens: list[str]) -> str | None:
    """'new project Whitefield villa for Patil' -> 'Whitefield Villa'."""
    try:
        i = next(k for k, w in enumerate(low_tokens) if w in {"project", "site", "प्रोजेक्ट", "साइट", "event"})
    except StopIteration:
        return None
    stop = {"for", "ke", "ka", "ki", "ko", "at", "in", "budget", "client", "with", "of", "से", "के", "का", "की", "को", "शुरू",
            "start", "started", "shuru", "karo", "kiya", "करो", "किया", "hai", "है"}
    after = []
    for w, lw in zip(tokens[i + 1:], low_tokens[i + 1:], strict=True):
        if lw in stop or re.match(r"^\d", lw):
            break
        after.append(w)
    before = []
    if not after:
        for w, lw in zip(reversed(tokens[:i]), reversed(low_tokens[:i]), strict=True):
            if lw in NEW or lw in stop:
                break
            before.insert(0, w)
    words = after or before
    if not words:
        return None
    return " ".join(w[:1].upper() + w[1:] for w in words[:4])


def parse_site(text: str, projects: list[dict], catalog: dict[str, str] | None = None,
               preferred_language: str = "en") -> Understanding | None:
    """An Understanding with one 'site' action, or None when the sentence is not about a project."""
    from app.i18n.languages import detect_language
    from app.nlu.indic import canonicalize

    lang = detect_language(text, preferred_language)
    norm = normalize_numbers(canonicalize(text, catalog or {}), hinglish=lang.get("romanized", False))
    tokens = [t for t in _WORD.findall(norm)]
    low = [t.lower() for t in tokens]
    words = set(low)
    project, said = find_project(norm, projects)
    site_word = bool(words & SITE_WORDS)
    creating = bool(words & NEW) and site_word and not project
    if words & NEW and site_word and project and not (words & (SEND | USE | RETURN | PLAN | LABOUR)):
        return _u(lang, norm, ParsedAction(type="site", direction="status", reference=project["name"], confidence=0.85))
    if not project and not site_word:
        return None
    spoken_name = None
    if not project and not creating:
        # "site" said, but no project we know: only claim it when it is clearly a site movement, or a question
        # about the sites ("sites ka hisaab")
        if (words & STATUS or words <= SITE_WORDS | OVERVIEW_ONLY | FILLERS) and not (words & (SEND | USE | RETURN | PLAN | LABOUR)):
            return _u(lang, norm, ParsedAction(type="site", direction="status", reference=None, confidence=0.85))
        if not (words & (SEND | USE | RETURN | PLAN | LABOUR)) and not _stage(words, norm.lower()):
            return None
        spoken_name = _name_by_site_word(tokens, low)
        said = (spoken_name or "").lower() or None

    # bought for a site: the supplier delivers straight there. Book the purchase, then send it on.
    if project and words & rules.PURCHASE_VERBS and not words & (RETURN | USE):   # "HSR se 10 bori wapas aaya" is a return
        stripped = re.sub(r"(?i)\b(?:for|to|at|ke liye|ko|site)?\s*" + re.escape(said or "") + r"\b(?:\s+(?:site|ke liye|ko))?", " ", text) \
            if said else text
        base = rules.parse(stripped, preferred_language, None, catalog or {})
        bought = [a for a in base.actions if a.type == "purchase" and a.items]
        if not bought:
            return None
        onward = ParsedAction(type="site", direction="send", reference=project["name"], confidence=bought[0].confidence,
                              items=[ParsedItem(name=i.name, qty=i.qty, unit=i.unit) for i in bought[0].items])
        return Understanding(language=lang["language"], actions=[*bought, onward], engine="rules", normalized=norm)

    # the items, with the project's own words taken out so "Whitefield 20 bags" is not an item called Whitefield
    said_tokens = set((said or "").split())
    noise = SITE_WORDS | {"kaam", "काम"} | SEND | USE | RETURN | PLAN | NEW | STATUS | DONE | FILLERS | {"back", "each", "per", "har", "daily", "roz"}
    latin_of = {w: _latin(w).split()[-1] for w in tokens if not w.isascii()}
    item_tokens = [t for t, lt in zip(tokens, low, strict=True)
                   if lt not in said_tokens and latin_of.get(t, "").lower() not in said_tokens and lt not in noise]
    items, amounts, _used = rules.extract_items_and_amounts(item_tokens)
    items = [i for i in items if i.name and i.name.lower() not in GENERIC_PROJECT_WORDS]
    rules.prefer_catalog(items, catalog)
    amount = next((v for v, tag in amounts if tag in ("total", "amount")), None)
    pct = _percent(low)
    stage = _stage(words, norm.lower())

    if creating:
        name = _new_project_name(tokens, low)
        budget = next((v for v, tag in amounts if tag in ("total", "amount")), None)
        client = rules.extract_party(norm, tokens, "customer")
        m = re.search(r"(?i)\b([A-Za-z][\w.'-]*)\s+(?:ke\s+liye|ke\s+lie|के\s+लिए)\b", norm)
        if m and name and name.lower().endswith(" " + m.group(1).lower()):
            client = m.group(1)[:1].upper() + m.group(1)[1:]     # "… villa Patil ke liye": Patil is the client
            name = name[: -len(client)].strip()
        elif client and name and client.lower() in name.lower():
            client = None
        if client and name and name.lower().endswith(" " + client.lower()) \
                and re.search(rf"(?i)\b{re.escape(client)}\s+(?:ke\s+liye|ka|ki|ke|के\s+लिए|का|की|के)\b", norm):
            name = name[: -len(client)].strip()          # "Electronic City villa Patil ke liye": Patil is the client
        if not name and client:
            name = client.title() if client.islower() else client
        return _u(lang, norm, ParsedAction(type="site", direction="create", reference=name, amount=budget,
                                           party=client, confidence=0.9 if name else 0.5))

    ref = project["name"] if project else spoken_name
    if words & LABOUR:
        heads = next((i.qty for i in items if i.qty), None)
        rate = next((v for v, tag in amounts if tag == "rate"), None)
        total = amount
        if total is None and heads and rate:
            total = heads * rate
        elif total is not None and heads and heads > 1 and total <= 2500:
            total = heads * total            # "8 mazdoor 700": a day's wage each, not ₹700 for the lot
        if total is None:
            nums = [float(t) for t in low if re.fullmatch(r"\d+(?:\.\d+)?", t)]
            if len(nums) >= 2:
                heads = heads or nums[0]
                total = nums[0] * nums[1]
            elif nums:
                total = nums[0]
        return _u(lang, norm, ParsedAction(type="site", direction="labour", reference=ref, amount=total,
                                           items=[ParsedItem(name="labour", qty=heads, unit="person")] if heads else [],
                                           confidence=0.85 if total else 0.5))
    if pct is not None or (stage and (words & DONE or not items)):
        return _u(lang, norm, ParsedAction(type="site", direction="progress", reference=ref,
                                           status=stage, amount=pct, confidence=0.9))
    if not items and words & (SEND | USE | RETURN | PLAN):
        mention = rules._catalog_mention(" ".join(item_tokens), catalog or {})
        if mention:
            items = [ParsedItem(name=mention, qty=None)]
    if words & RETURN and items:
        kind = "return"
    elif words & PLAN and items:
        kind = "plan"
    elif words & USE and items:
        kind = "use"
    elif words & SEND and items:
        kind = "send"
    elif items and not (words & STATUS):
        # "Whitefield 20 bags cement" with no verb: material going to the site is the common case
        kind = "send"
    else:
        kind = "status"
    if kind == "status":
        money_words = rules.PAYMENT_WORDS | rules.SALE_VERBS | rules.PURCHASE_VERBS | rules.EXPENSE_WORDS
        asked = bool(words & STATUS) or "?" in text or len([w for w in low if w not in said_tokens]) <= 2
        if (words & money_words) or not asked:
            return None            # "Patil paid 50000 for HSR" is a payment; let the ledger have it
        subject = items[0].name if items else rules._catalog_mention(norm, catalog or {})
        return _u(lang, norm, ParsedAction(type="site", direction="status", reference=ref, subject=subject, confidence=0.9))
    return _u(lang, norm, ParsedAction(type="site", direction=kind, reference=ref, items=items,
                                       confidence=0.9 if all(i.qty for i in items) else 0.6))


def _name_by_site_word(tokens: list[str], low: list[str]) -> str | None:
    """'send 30 bags to Koramangala site' -> 'Koramangala': the words just before 'site', or just after it."""
    stop = SEND | USE | RETURN | PLAN | NEW | FILLERS | STATUS | DONE | LABOUR | {"bags", "bag", "bori"}
    for k, w in enumerate(low):
        if w in SITE_WORDS:
            before = []
            for t, lt in zip(reversed(tokens[:k]), reversed(low[:k]), strict=True):
                if lt in stop or re.match(r"^\d", lt) or lt in rules.UNITS:
                    break
                before.insert(0, t)
            after = []
            for t, lt in zip(tokens[k + 1:], low[k + 1:], strict=True):
                if lt in stop or re.match(r"^\d", lt):
                    break
                after.append(t)
            words = before[-2:] or after[:2]
            if words:
                return " ".join(w[:1].upper() + w[1:] for w in words)
    return None


def _percent(low: list[str]) -> float | None:
    for k, w in enumerate(low):
        if w.endswith("%") and re.fullmatch(r"\d+(?:\.\d+)?%", w):
            return float(w[:-1])
        if re.fullmatch(r"\d+(?:\.\d+)?", w) and k + 1 < len(low) and low[k + 1] in PERCENT:
            return float(w)
    return None


def _stage(words: set[str], low: str) -> str | None:
    found = None
    for name, _pct, keys in STAGES:
        if any((f" {k} " in f" {low} ") if " " in k else (k in words) for k in keys):
            found = name               # later stages win: "slab done, brickwork started" is at brickwork
    return found


def stage_percent(stage: str | None) -> float | None:
    return next((float(p) for n, p, _k in STAGES if n == stage), None)


def _u(lang: dict, norm: str, a: ParsedAction) -> Understanding:
    return Understanding(language=lang["language"], actions=[a], engine="rules", normalized=norm)
