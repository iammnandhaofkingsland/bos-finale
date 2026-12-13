"""Repairs what the microphone heard before anything tries to understand it.

Speech engines are good at English and poor at a shop's own nouns. "Ravi" comes back as "Robbie",
"chini" as "cheeni", "kg" as "k g", "ten" stays a word. None of that is the speaker's fault, and all of
it is fixable, because a shop has a small, known vocabulary: its customers, its suppliers, its items,
its sites and its machines. This module snaps what was heard onto that vocabulary, and leaves anything
it is not confident about exactly as it was.
"""
from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher

# Units, written every way an engine writes them.
UNITS = {
    r"\bk\s*gs?\b": "kg", r"\bkilo(?:gram)?s?\b": "kg", r"\bkilos\b": "kg", r"\bके\s*जी\b": "kg",
    r"\bgms?\b": "g", r"\bgrams?\b": "g",
    r"\blit(?:re|er)s?\b": "l", r"\bltrs?\b": "l",
    r"\bpcs?\b": "pcs", r"\bpieces?\b": "pcs", r"\bnos\.?\b": "pcs",
    r"\bbags?\b": "bag", r"\bboris?\b": "bag", r"\bbora\b": "bag",
    r"\bpkts?\b": "packet", r"\bpackets?\b": "packet",
    r"\bdozens?\b": "dozen", r"\bquintals?\b": "quintal",
}
# Money and filler the engines add.
NOISE = {
    r"\brupees?\b": "rupees", r"\brs\.?\b": "rupees", r"\binr\b": "rupees", r"\b₹": "rupees ",
    r"\bruppees?\b": "rupees", r"\brupay[ae]?\b": "rupaye",
}
WORD_NUM = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "twentyfive": 25, "thirty": 30, "forty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100, "thousand": 1000,
    "ek": 1, "do": 2, "teen": 3, "char": 4, "paanch": 5, "panch": 5, "chah": 6, "chhe": 6, "saat": 7, "aath": 8,
    "nau": 9, "das": 10, "bees": 20, "pachas": 50, "sau": 100, "hazar": 1000, "hazaar": 1000,
}
# Words that must never be mistaken for a customer or an item, however they sound.
KEEP = {
    "and", "the", "for", "from", "to", "of", "on", "at", "in", "is", "was", "has", "have", "with", "by", "paid",
    "sold", "bought", "took", "gave", "cash", "credit", "upi", "today", "yesterday", "kg", "g", "l", "ml", "pcs",
    "bag", "packet", "dozen", "quintal", "rupees", "rupaye", "each", "per", "total", "please", "ok", "okay", "yes",
    "no", "undo", "stock", "order", "bill", "gst", "report", "list", "ko", "ne", "se", "ka", "ki", "ke", "liya",
    "diya", "hai", "mein", "aur", "bhi", "wala", "sale", "purchase", "payment", "customer", "supplier", "site",
    "machine", "press", "boiler", "listen", "always", "stop", "start",
}


def _fold(s: str) -> str:
    """A rough sound of the word: lower case, no accents, no doubled letters, vowels thinned."""
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^a-z]", "", s)
    s = re.sub(r"(.)\1+", r"\1", s)
    for a, b in (("ph", "f"), ("gh", "g"), ("kh", "k"), ("th", "t"), ("dh", "d"), ("bh", "b"), ("ck", "k"),
                 ("ce", "se"), ("ci", "si"), ("cy", "si"), ("qu", "k"), ("x", "ks"), ("z", "s"), ("v", "w"),
                 ("ee", "i"), ("oo", "u"), ("c", "k")):
        s = s.replace(a, b)
    return s


def _close(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    fa, fb = _fold(a), _fold(b)
    if fa == fb:
        return 1.0
    if abs(len(fa) - len(fb)) > 3:
        return 0.0
    # a speech engine mangles vowels far more often than consonants: "suger" for "sugar", "chinni" for "chini"
    ca, cb = re.sub(r"[aeiou]", "", fa), re.sub(r"[aeiou]", "", fb)
    if ca and ca == cb and len(ca) >= 2 and fa[0] == fb[0]:
        return 0.95
    return SequenceMatcher(None, fa, fb).ratio()


def _names(vocab) -> list[str]:
    out: list[str] = []
    for p in getattr(vocab, "parties", []) or []:
        n = (p.get("name") or "").strip()
        if not n:
            continue
        out.append(n)
        first = n.split()[0]
        # a shop calls Ramesh Kumar "Ramesh": the first name must be snappable on its own
        if len(first) > 3 and first.lower() not in KEEP:
            out.append(first)
    return out


def _place_names(vocab) -> list[str]:
    """Sites and machines: the other nouns a shop says out loud."""
    out: list[str] = []
    for m in (getattr(vocab, "machines", []) or []):
        for v in (m.get("name"), m.get("code")):
            if v:
                out.append(v)
        out += [a for a in (m.get("aliases") or []) if a]
    for pr in (getattr(vocab, "projects", []) or []):
        n = (pr.get("name") or "").strip()
        if n:
            out.append(n)
            first = n.split()[0]
            if len(first) > 3:
                out.append(first)
    return out


def _item_names(vocab) -> list[str]:
    out: list[str] = []
    for it in getattr(vocab, "items", []) or []:
        n = (it.get("name") or "").strip()
        if n:
            out.append(n)
        for a in it.get("aliases") or []:
            if a:
                out.append(a)
    return out


def _snap(text: str, known: list[str], floor: float) -> str:
    """Replace a heard word with the known word it is clearly trying to be."""
    if not known:
        return text
    single = [k for k in known if " " not in k]
    multi = [k for k in known if " " in k]
    # two-word names first, so "Ramesh Kumar" is not half-corrected
    for k in multi:
        pat = re.compile(r"\b" + r"\s+".join(re.escape(w) for w in k.split()) + r"\b", re.I)
        text = pat.sub(k, text)

    def one(m: re.Match) -> str:
        w = m.group(0)
        if w.lower() in KEEP or w.isdigit() or len(w) < 3:
            return w
        best, score = None, 0.0
        for k in single:
            r = _close(w, k)
            if r > score:
                best, score = k, r
        if best and score >= floor and best.lower() != w.lower():
            return best
        return w

    return re.sub(r"[A-Za-z][A-Za-z'’.-]*", one, text)


def repair(text: str, vocab=None) -> str:
    """Clean up a heard sentence. Returns the text unchanged when there is nothing safe to do."""
    if not text:
        return text
    t = " " + text.strip() + " "
    for pat, rep in NOISE.items():
        t = re.sub(pat, rep, t, flags=re.I)
    for pat, rep in UNITS.items():
        t = re.sub(pat, rep, t, flags=re.I)
    # "10 k g" and "10kg" both become "10 kg"; "2kg" keeps its number
    t = re.sub(r"(?<=\d)\s*(kg|g|l|ml|pcs|bag|packet|dozen|quintal)\b", r" \1", t, flags=re.I)
    # "paanch sau", "two hundred", "teen hazaar" -> the multiplied figure, before single words become digits
    def mult(m: re.Match) -> str:
        n = m.group(1).lower()
        base = WORD_NUM.get(n, 0) or int(n) if (n.isdigit() or n in WORD_NUM) else 0
        return str(base * (100 if m.group(2).lower() in ("hundred", "sau") else 1000))
    t = re.sub(r"\b(\d+|" + "|".join(WORD_NUM) + r")\s+(hundred|sau|thousand|hazar|hazaar)\b", mult, t, flags=re.I)

    # number words, only where a quantity can stand
    def num(m: re.Match) -> str:
        return str(WORD_NUM[m.group(0).lower()])
    t = re.sub(r"\b(" + "|".join(WORD_NUM) + r")\b(?=\s+(?:kg|g|l|ml|pcs|bag|packet|dozen|quintal|rupees|rupaye|hundred|sau|thousand|hazar|hazaar)\b)", num, t, flags=re.I)
    # "two hundred rupees", "paanch sau"
    if vocab is not None:
        t = _snap(t, _names(vocab), 0.86)
        t = _snap(t, _item_names(vocab), 0.88)
        t = _snap(t, _place_names(vocab), 0.9)
    return re.sub(r"\s+", " ", t).strip()


def pick_alternative(alts: list[str], vocab=None) -> str:
    """Choose, from what the engine offered, the wording that best matches this shop's own words."""
    if not alts:
        return ""
    known = [w.lower() for n in _names(vocab or object()) + _item_names(vocab or object()) for w in n.split()]
    best, score = alts[0], -1.0
    for a in alts:
        s = sum(1.0 for w in re.findall(r"[a-z]+", a.lower()) if w in known)
        s += 0.5 * len(re.findall(r"\d+", a))          # a sentence with numbers in it is usually the business one
        if s > score:
            best, score = a, s
    return best
