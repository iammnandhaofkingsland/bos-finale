"""Reading an operator's sentence about a machine: which machine, what kind of problem, how bad, or that it is fixed.

Operators speak in a hurry, in noise, in their own words: "M7 mein khat khat awaaz", "press 2 se tel tapak raha hai",
"boiler ke paas dhuan", "line A ki machine band". This reader is rules only (no model call), so it is instant and
works with no network beyond the app's own.
"""
from __future__ import annotations

import re

from app.nlu.schema import ParsedAction, Understanding

# category -> words, most specific first. Order matters: safety beats everything.
CATEGORIES: list[tuple[str, tuple[str, ...]]] = [
    ("safety", ("fire", "aag", "आग", "smoke", "dhuan", "dhuaan", "dhua", "धुआं", "धुआँ", "धुंआ", "injury", "injured", "chot", "चोट",
                "accident", "haadsa", "हादसा", "shock", "current laga", "gas leak", "gas ki smell", "ಬೆಂಕಿ", "ಹೊಗೆ", "தீ", "புகை",
                "మంటలు", "పొగ", "തീ", "പുക", "धूर", "আগুন", "ধোঁয়া", "emergency")),
    ("electrical", ("spark", "short circuit", "short", "trip", "tripped", "bijli", "बिजली", "wire", "wiring", "panel", "motor jal",
                    "burning smell", "jalne ki", "जलने की", "current nahi", "power nahi", "ಕರೆಂಟ್", "கரண்ட்", "కరెంట్", "കറന്റ്")),
    ("breakdown", ("stopped", "stop ho", "band ho", "band hai", "बंद", "ruk gaya", "ruk gayi", "ruk gai", "रुक", "jam", "jammed",
                   "atak", "atka", "अटक", "breakdown", "not working", "chal nahi", "chalu nahi", "start nahi", "kharab ho", "खराब हो",
                   "tut gaya", "toot gaya", "टूट", "broken", "ನಿಂತಿದೆ", "நின்றுவிட்டது", "நின்று", "ఆగిపోయింది", "നിന്നു", "बंद पडले", "বন্ধ")),
    ("leak", ("leak", "leakage", "leaking", "tapak", "टपक", "tel nikal", "oil nikal", "पानी निकल", "pani nikal", "hydraulic",
              "ಸೋರಿಕೆ", "கசிவு", "లీక్", "ചോർച്ച", "गळती", "লিক")),
    ("heat", ("overheat", "overheating", "garam", "गरम", "too hot", "very hot", "temperature", "temp high", "heating",
              "ಬಿಸಿ", "சூடு", "వేడి", "ചൂട്", "गरम झाले", "গরম")),
    ("noise", ("noise", "awaaz", "aawaz", "awaz", "आवाज़", "आवाज", "sound", "vibration", "vibrate", "hil raha", "khat khat",
               "khad khad", "ghis", "grinding", "ಶಬ್ದ", "சத்தம்", "శబ్దం", "ശബ്ദം", "आवाज येत", "শব্দ")),
    ("quality", ("defect", "reject", "rejection", "kharab maal", "kharab piece", "galat size", "size galat", "dimension", "burr",
                 "quality", "खराब माल")),
    ("material", ("material khatam", "raw material", "maal khatam", "coil khatam", "sheet khatam", "material nahi", "माल खत्म")),
]
BASE_SEVERITY = {"safety": "critical", "electrical": "high", "breakdown": "high", "leak": "medium", "heat": "medium",
                 "noise": "medium", "quality": "medium", "material": "low", "other": "medium"}
ORDER = ["low", "medium", "high", "critical"]
URGENT = ("urgent", "jaldi", "जल्दी", "turant", "तुरंत", "fauran", "bahut", "बहुत", "zyada", "ज़्यादा", "heavy", "badly", "immediately")
MACHINE_WORDS = ("machine", "mashin", "machin", "मशीन", "ಯಂತ್ರ", "மெஷின்", "இயந்திரம்", "మెషిన్", "യന്ത്രം", "যন্ত্র", "मशिन")
FIXED = ("fixed", "repaired", "resolved", "theek ho", "thik ho", "ठीक हो", "theek hai", "chal gaya", "chal gayi", "chalu ho",
         "chalne laga", "शुरू हो", "चालू हो", "repair ho", "sahi ho", "सही हो", "working now", "back up", "running now", "ಸರಿಯಾಯಿತು",
         "சரியானது", "సరిచేశాం", "ശരിയായി", "दुरुस्त", "ঠিক হয়েছে")
ON_IT = ("on it", "coming", "aa raha hoon", "aa rahi hoon", "aata hoon", "आ रहा हूँ", "dekh raha", "dekh rahi", "देख रहा", "pahunch gaya", "reached",
         "looking at it", "acknowledged", "ack")
NEGATION = ("nahi", "nahin", "नहीं", "not", "no longer", "illa", "ಇಲ್ಲ", "இல்லை", "లేదు", "ഇല്ല", "নেই", "नाही")
STATUS_WORDS = ("status", "haal", "हाल", "kaunsi", "kaun si", "कौनसी", "कौन सी", "which", "kitni", "open issues", "issues",
                "problems", "floor", "breakdowns", "down", "kya chal", "report")
ALL_CLEAR = re.compile(r"\b(?:no|koi)\s+(?:leak|leakage|smoke|fire|spark|noise|problem|issue|dikkat|kharabi|awaaz)\b"
                       r"|\ball (?:good|ok|okay|clear|fine)\b|\bsab (?:theek|thik|badhiya)\b|सब ठीक|कोई (?:दिक्कत|समस्या) नहीं", re.I)
MONEY = ("paid", "pay", "bill", "rupaye", "rupees", "₹", "kharida", "bought", "diye", "becha", "sold")
CODE = re.compile(r"\b(?:m|mc|machine|mashin|machin|मशीन)\s*[-#. ]?\s*(?:no\.?\s*|number\s*|नंबर\s*)?(\d{1,3})\b", re.I)
ISSUE_NO = re.compile(r"\b(?:iss|issue)\s*[-#]?\s*(\d{1,4})\b", re.I)
_NUM_WORDS = {"ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhe": 6, "che": 6, "saat": 7,
              "aath": 8, "nau": 9, "das": 10, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
              "eight": 8, "nine": 9, "ten": 10}


def _low(text: str) -> str:
    low = " " + re.sub(r"[!.,;:()\"'’“”]", " ", text.lower().replace("-", " ")) + " "
    for w, n in _NUM_WORDS.items():          # "machine saat", "press do"
        low = re.sub(rf"(?<=\s)(machine|mashin|press|lathe|cnc|line|m)\s+{w}(?=\s)", rf"\1 {n}", low)
    return re.sub(r"\s+", " ", low)


def has(low: str, words) -> bool:
    return any((f" {w} " in low) if w.isascii() and " " not in w and len(w) <= 4 else (w in low) for w in words)


def find_machine(text: str, machines: list[dict]) -> dict | None:
    """By code painted on it ("M7", "machine 7") or by name ("press 2", "boiler"); the longest name wins."""
    low = _low(text)
    m = CODE.search(low)
    if m:
        n = int(m.group(1))
        for mc in machines:
            digits = re.sub(r"\D", "", mc["code"])
            if digits and int(digits) == n:
                return mc
    best, size = None, 0
    for mc in machines:
        for a in [mc["name"], mc["code"], *(mc.get("aliases") or [])]:
            a = _low(a).strip()
            if a and re.search(rf"(?<![\w]){re.escape(a)}(?![\w])", low) and len(a) > size:
                best, size = mc, len(a)
    return best


def category_of(low: str) -> str | None:
    for cat, words in CATEGORIES:
        if has(low, words):
            return cat
    return None


def severity_of(cat: str, low: str) -> str:
    sev = BASE_SEVERITY.get(cat, "medium")
    if has(low, URGENT) and sev not in ("critical",):
        sev = ORDER[min(ORDER.index(sev) + 1, ORDER.index("high"))]   # urgency raises a level, never past high
    return sev


def parse_issue(text: str, machines: list[dict], lang: str = "en") -> Understanding | None:
    """One issue action, or None so the sentence goes on to the ordinary readers."""
    low = _low(text)
    if has(low, MONEY):
        return None                                          # "bijli ka bill 6000 diya" is an expense, not a spark
    mc = find_machine(text, machines)
    issue_no = ISSUE_NO.search(low)
    machine_said = mc is not None or has(low, MACHINE_WORDS)
    negated = has(low, NEGATION)
    if (mc or issue_no) and has(low, FIXED) and not negated:
        return Understanding(language=lang, actions=[ParsedAction(type="issue", direction="resolve", reference=mc["name"] if mc else None,
                                                                  subject=issue_no.group(1) if issue_no else None, confidence=0.9)])
    cat = category_of(low)
    if (mc or issue_no) and has(low, ON_IT) and not cat:
        return Understanding(language=lang, actions=[ParsedAction(type="issue", direction="ack", reference=mc["name"] if mc else None,
                                                                  subject=issue_no.group(1) if issue_no else None, confidence=0.9)])
    if cat and ALL_CLEAR.search(low) and cat != "safety":
        return None                                   # "no leak on press 1, all good" is a check, not a fault
    if cat and (machine_said or cat == "safety"):
        return Understanding(language=lang, actions=[ParsedAction(type="issue", direction="report", reference=mc["name"] if mc else None,
                                                                  category=cat, status=severity_of(cat, low), subject=text.strip()[:400],
                                                                  confidence=0.9)])
    if machine_said and not mc and has(low, STATUS_WORDS) or (has(low, ("floor", "machines", "मशीनों", "breakdowns")) and has(low, STATUS_WORDS)):
        return Understanding(language=lang, actions=[ParsedAction(type="issue", direction="status", confidence=0.85)])
    if mc and has(low, STATUS_WORDS + ("?", "kya", "what", "how")):
        return Understanding(language=lang, actions=[ParsedAction(type="issue", direction="status", reference=mc["name"], confidence=0.85)])
    return None
