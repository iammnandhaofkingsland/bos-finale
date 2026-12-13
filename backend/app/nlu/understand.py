"""Pick the understanding engine: Claude first, deterministic rules as the safety net."""
from __future__ import annotations

import logging
import time

from app.agents.context import Vocabulary
from app.config import Settings
from app.i18n.languages import LANGUAGES, detect_language
from app.nlu import llm, rules
from app.nlu.numbers import normalize_numbers
from app.nlu.repair import repair
from app.nlu.schema import Understanding

log = logging.getLogger("bos.nlu")


async def understand(text: str, vocab: Vocabulary, preferred_language: str, settings: Settings) -> tuple[Understanding, dict]:
    # what the microphone heard is repaired against this shop's own names before anything reads it
    heard = text
    try:
        text = repair(text, vocab)
    except Exception:                                          # a repair must never cost us the sentence
        text = heard
    detected = detect_language(text, preferred_language)
    info: dict = {"detected": detected, "engine": "rules", "fallback_reason": None}
    if text != heard:
        info["repaired"] = text
    t0 = time.perf_counter()
    catalog = {}
    for it in vocab.items:
        catalog[it["name"].lower()] = it["name"]
        for a in it.get("aliases") or []:
            catalog.setdefault(a.lower(), it["name"])
    # an operator at a machine: the floor reader goes first, so "press 2 se tel tapak raha hai" is never a sale
    if vocab.machines:
        from app.floor.nlu import parse_issue
        issue_u = parse_issue(text, vocab.machines, preferred_language)
        if issue_u is not None:
            from app.i18n.languages import detect_language as _dl
            issue_u.language = _dl(text, preferred_language)["language"]
            info.update(engine="rules", floor=True, rules_ms=int((time.perf_counter() - t0) * 1000))
            return _finish(issue_u, detected), info
    # a sentence about a site goes to the site reader first: "send 50 bags to Whitefield", "Whitefield 60% done"
    site_u = None
    if vocab.projects or vocab.business_type == "builder" or _mentions_site(text):
        from app.projects.nlu import parse_site
        site_u = parse_site(text, vocab.projects, catalog, preferred_language)
    if site_u is not None:
        info.update(engine="rules", site=True, rules_ms=int((time.perf_counter() - t0) * 1000))
        return _finish(site_u, detected), info
    rules_u = rules.parse(text, preferred_language, vocab.business_type, catalog)
    rules_ms = int((time.perf_counter() - t0) * 1000)
    if settings.llm_available:
        try:
            u, meta = await llm.extract(text, vocab, preferred_language, settings)
            if not u.actions or all(a.type == "unknown" for a in u.actions):
                if any(a.type != "unknown" and a.confidence >= 0.8 for a in rules_u.actions):
                    info.update(engine="rules", fallback_reason="claude_unknown_rules_confident", llm=meta)
                    rules_u.normalized = rules_u.normalized or normalize_numbers(text)
                    return _finish(rules_u, detected), info
            u.normalized = rules_u.normalized or normalize_numbers(text)
            info.update(engine="claude", llm=meta)
            return _finish(u, detected), info
        except Exception as e:  # network, timeout, schema, auth — never let the user see a crash
            log.warning("Claude understanding failed, using rules: %s", e)
            info["fallback_reason"] = f"{type(e).__name__}"
    info["rules_ms"] = rules_ms
    return _finish(rules_u, detected), info


def _mentions_site(text: str) -> bool:
    from app.projects.nlu import SITE_WORDS
    low = text.lower()
    return any(w in low.split() for w in SITE_WORDS if w.isascii()) or any(w in text for w in SITE_WORDS if not w.isascii())


def _finish(u: Understanding, detected: dict) -> Understanding:
    # trust script detection over the model for native scripts; trust the model for romanised speech
    if detected.get("script") != "Latn" or u.language not in LANGUAGES:
        u.language = detected["language"]
    return u
