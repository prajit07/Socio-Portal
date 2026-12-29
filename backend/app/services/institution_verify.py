"""Is this e-mail address really the official address of this college?

There is no public API that answers that, so it is checked in layers (strongest first):

1. The domain is one the registry knows for the college            -> "verified"
2. Otherwise the domain is a restricted education domain (.ac.in, .edu.in, ...), can
   receive mail, and its name resembles the college's name          -> "provisional"
   (the head still has to enter the code sent to the address, and a reviewer approves the college)
3. Anything else (Gmail, a company domain, a different college)     -> "rejected"

Reaching the mailbox is proved separately by the one-time code (see auth.py).
"""
import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Optional

FREE_MAIL = frozenset(
    "gmail.com googlemail.com yahoo.com yahoo.in yahoo.co.in ymail.com outlook.com hotmail.com live.com msn.com "
    "rediffmail.com rediff.com aol.com icloud.com me.com proton.me protonmail.com mail.com gmx.com zoho.com "
    "yandex.com tutanota.com inbox.com".split()
)
DISPOSABLE = frozenset("mailinator.com guerrillamail.com 10minutemail.com tempmail.com trashmail.com yopmail.com sharklasers.com throwawaymail.com".split())
# Registered only to educational institutions (ERNET / NIXI rules), so they carry weight on their own.
ACADEMIC_SUFFIXES = (".ac.in", ".edu.in", ".res.in", ".ernet.in", ".edu")
_GENERIC = frozenset(
    "college colleges of the and for in at arts science sciences engineering technology technological institute institutions "
    "institution university universities women womens men mens autonomous polytechnic school education higher research "
    "academy centre center campus govt government aided self financing private ltd trust memorial".split()
)


@dataclass
class Assessment:
    level: str  # verified | provisional | rejected
    reasons: list[str] = field(default_factory=list)
    domain: str = ""


def domain_of(email: str) -> str:
    return (email or "").strip().lower().rpartition("@")[2]


def _same_or_sub(domain: str, known: str) -> bool:
    known = known.lower().strip().lstrip(".")
    return domain == known or domain.endswith("." + known)


def is_academic_domain(domain: str) -> bool:
    return any(domain.endswith(s) for s in ACADEMIC_SUFFIXES)


def domain_can_receive_mail(domain: str) -> bool:
    """True when the domain has a mail server (MX) or at least an address. Patched in tests."""
    try:
        import dns.resolver

        try:
            return bool(list(dns.resolver.resolve(domain, "MX", lifetime=4)))
        except (dns.resolver.NoAnswer, dns.resolver.NXDOMAIN):
            return bool(list(dns.resolver.resolve(domain, "A", lifetime=4)))
    except Exception:
        return False


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (s or "").lower())


def name_resembles_domain(name: str, domain: str) -> bool:
    """A loose check that the domain's own label looks like the college ("rmkcet.ac.in" ~ RMK College of Engineering and Technology)."""
    label = _norm(domain.split(".")[0] if not domain.startswith(("mail.", "www.")) else domain.split(".")[1])
    words = [w for w in re.findall(r"[a-z0-9]+", (name or "").lower()) if w]
    if len(label) < 3 or not words:
        return False
    strong = [w for w in words if w not in _GENERIC and len(w) >= 3]
    if any(w in label for w in strong):
        return True
    initials = "".join(w[0] for w in words if w not in ("of", "the", "and", "for", "in"))
    squashed = "".join(strong) or "".join(words)
    return (
        SequenceMatcher(None, label, initials).ratio() >= 0.75
        or SequenceMatcher(None, label, squashed).ratio() >= 0.7
        or (len(label) >= 3 and label in initials)
    )


def assess(institution, email: str) -> Assessment:
    d = domain_of(email)
    if not d or "." not in d:
        return Assessment("rejected", ["That is not a valid e-mail address."], d)
    if d in FREE_MAIL or d in DISPOSABLE:
        return Assessment("rejected", ["Use your college's official e-mail address, not a personal or temporary one."], d)
    known = [k for k in (institution.domains or []) if k]
    if known:
        if any(_same_or_sub(d, k) for k in known):
            return Assessment("verified", [f"{d} is a known official domain of {institution.name}."], d)
        return Assessment("rejected", [f"{d} is not an official domain of {institution.name}. Expected: {', '.join(known)}."], d)
    # The registry has no domain for this college: judge the domain itself.
    reasons = []
    if not is_academic_domain(d):
        return Assessment("rejected", [f"{d} is not an education domain (for example .ac.in or .edu.in)."], d)
    if not domain_can_receive_mail(d):
        return Assessment("rejected", [f"{d} cannot receive e-mail."], d)
    if not name_resembles_domain(institution.name, d):
        return Assessment("rejected", [f"{d} does not look like the domain of {institution.name}."], d)
    reasons.append(f"{d} is an education domain that resembles the college name; a reviewer will confirm it.")
    return Assessment("provisional", reasons, d)
