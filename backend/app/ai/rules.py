"""Deterministic red-flag layer.

The LLM is never the only safety net: these rules can only RAISE urgency, never lower it.
Patterns are intentionally conservative (we prefer over-triage to under-triage).
Known limits: English only, regex based, simple negation handling ("no chest pain").
"""
import os
import re
from dataclasses import dataclass
from typing import List, Tuple

from app.ai.schemas import Urgency, URGENCY_RANK

EMERGENCY_NUMBER = os.getenv("EMERGENCY_NUMBER", "112")
AMBULANCE_NUMBER = os.getenv("AMBULANCE_NUMBER", "108")
CRISIS_LINE = os.getenv("CRISIS_LINE", "Tele-MANAS 14416")


@dataclass(frozen=True)
class Rule:
    name: str
    pattern: re.Pattern
    urgency: Urgency
    specialty_hint: str | None = None


def _r(name, pattern, urgency, specialty=None):
    return Rule(name, re.compile(pattern, re.I), urgency, specialty)


RULES: List[Rule] = [
    _r("possible cardiac event", r"chest\s*(pain|pressure|tightness)|crushing\s+pain|pain\s+(spreading|radiating)\s+to\s+(my\s+)?(left\s+)?(arm|jaw)", Urgency.EMERGENCY, "Cardiology"),
    _r("possible stroke", r"face\s+(is\s+)?drooping|facial\s+droop|slurred\s+speech|sudden(ly)?\s+(weakness|numbness|confusion|loss\s+of\s+vision|vision\s+loss)|can'?t\s+speak|unable\s+to\s+speak", Urgency.EMERGENCY, "Neurology"),
    _r("severe breathing difficulty", r"can'?t\s+breathe|cannot\s+breathe|unable\s+to\s+breathe|gasping|lips\s+(are\s+)?(turning\s+)?blue|struggling\s+to\s+breathe", Urgency.EMERGENCY, "General Medicine"),
    _r("breathing difficulty", r"shortness\s+of\s+breath|difficulty\s+breathing|breathless(ness)?|trouble\s+breathing", Urgency.HIGH, None),
    _r("possible anaphylaxis", r"(throat|tongue|lips?)\s+(is\s+|are\s+)?(swelling|swollen|closing)|swollen\s+(tongue|throat)|allergic\s+reaction.{0,40}(breath|swallow)", Urgency.EMERGENCY, "General Medicine"),
    _r("serious bleeding", r"vomiting\s+blood|coughing\s+(up\s+)?blood|bleeding\s+(that\s+)?(won'?t|will\s+not|does\s+not)\s+stop|heavy\s+bleeding|blood\s+in\s+(my\s+)?(vomit|stool)", Urgency.EMERGENCY, "Gastroenterology"),
    _r("thunderclap headache", r"worst\s+headache\s+of\s+my\s+life|thunderclap", Urgency.EMERGENCY, "Neurology"),
    _r("seizure or unresponsive", r"seizure|convulsion|unconscious|unresponsive|not\s+waking\s+up", Urgency.EMERGENCY, "Neurology"),
    _r("suicidal ideation / self-harm", r"suicid|kill\s+myself|end\s+my\s+life|want\s+to\s+die|self[-\s]?harm|hurt\s+myself", Urgency.EMERGENCY, "Psychiatry"),
    _r("overdose or poisoning", r"overdos|swallowed\s+(poison|bleach|pills)|poisoning", Urgency.EMERGENCY, None),
    _r("syncope", r"fainted|passed\s+out|blacked\s+out|loss\s+of\s+consciousness", Urgency.HIGH, "Cardiology"),
    _r("very high fever", r"(10[3-9]|1[1-9]\d)\s*°?\s*f\b|(39\.[5-9]|4\d(\.\d)?)\s*°?\s*c\b", Urgency.HIGH, "General Medicine"),
]

_NEGATIONS = re.compile(r"\b(no|not|without|denies|denied|never|free\s+of|negative\s+for)\b[^.;!?\n]{0,40}$", re.I)


def _is_negated(text: str, start: int) -> bool:
    """True if the match is preceded (within the same clause) by a negation word."""
    window = text[max(0, start - 50):start]
    return bool(_NEGATIONS.search(window))


def scan_red_flags(text: str) -> Tuple[Urgency, List[str], str | None]:
    """Return (highest urgency found, flag names, specialty hint of the top flag)."""
    urgency = Urgency.LOW
    flags: List[str] = []
    hint = None
    for rule in RULES:
        for m in rule.pattern.finditer(text):
            if _is_negated(text, m.start()):
                continue
            if rule.name not in flags:
                flags.append(rule.name)
            if URGENCY_RANK[rule.urgency] > URGENCY_RANK[urgency]:
                urgency = rule.urgency
                hint = rule.specialty_hint
            break
    return urgency, flags, hint


def emergency_message(flags: List[str]) -> str:
    base = (
        f"Your symptoms may need emergency care. Call {EMERGENCY_NUMBER} "
        f"(ambulance: {AMBULANCE_NUMBER}) or go to the nearest emergency department now. "
        "Do not wait for your booked appointment."
    )
    if any("suicid" in f for f in flags):
        base += f" If you are thinking about harming yourself, you can also reach {CRISIS_LINE} (24x7) right now."
    return base
