"""Referral discovery: turn an introduction inside an email thread into a tracked contact.

When a contact writes "looping in my colleague, she owns the budget", that colleague is a
new relationship and a win the contact made happen. A model reads the thread and lists
who was referred; then code proves each item against the mail before anything is kept:

* the quote must appear in the message it cites, sentence by sentence;
* the message must have been sent by the referrer;
* an address is kept only if it appears in the mail; a job title or company only if
  its text appears in the mail;
* the person's surname must appear in the mail;
* internal vs external is decided in code, from the email domain or company name;
* people brought in only for logistics (assistants, schedulers) are not referrals.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from .llm import LLM, last_json_object

FREE_MAIL = frozenset({"gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "icloud.com"})
ROLE_LOCALPARTS = frozenset({"info", "hello", "team", "support", "admin", "noreply", "no-reply",
                             "billing", "office", "contact", "sales"})
_ADDR = re.compile(r"[\w.+%-]+@[\w-]+(?:\.[\w-]+)+")

_INTRO = re.compile(
    r"\b(introduc\w*|loop(?:ing|ed)? in|meet |have you met|talk to|speak with|reach out to|"
    r"in touch with|take (?:this|it) from here|right person|best person)\b", re.I)

# Logistics: who they are (title) or why they were brought in (evidence).
_LOGISTICS_TITLE = re.compile(
    r"\b(executive assistant|personal assistant|administrative assistant|assistant to|"
    r"scheduler|scheduling|receptionist|office manager|secretary|\bea\b|\bpa\b)\b", re.I)
_LOGISTICS_REASON = re.compile(
    r"\b(find (?:some )?time|schedul\w*|calendar|diary|availability|book (?:a )?(?:call|time|"
    r"meeting|slot)|times? (?:that )?work)\b", re.I)
_BUSINESS_REASON = re.compile(
    r"\b(project|brief|budget|campaign|scope|proposal|partner\w*|hiring|owns?|runs?|"
    r"leads?|head of|in charge|responsible|decision|launch\w*|strateg\w*)\b", re.I)

# example prompt, simplified
SYSTEM_PROMPT = """Read this email thread between a CLIENT and their contact, the REFERRER.
List every person the REFERRER introduced the client to, in a message the REFERRER sent.
A referral must be a business opportunity for the client (someone who could buy, sponsor or
decide on the client's work). Someone looped in only to schedule or handle logistics is NOT
a referral. Never invent an address, title or company: use "" when the mail does not say.
Return JSON: {"referrals": [{"name": "", "email": "", "job_title": "", "company": "",
"message_index": 0, "evidence": "<verbatim quote>", "role": "opportunity" | "logistics"}]}"""


@dataclass
class Referral:
    """One proven referral, ready for the ledger."""

    referred_key: str
    name: str
    email: str
    job_title: str
    company: str
    kind: str
    evidence: str
    message_id: str
    referred_on: str


def domain_of(addr: str) -> str:
    return addr.rsplit("@", 1)[-1].lower() if "@" in (addr or "") else ""


def norm_text(s: str) -> str:
    s = (s or "").lower().replace("’", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", s).strip()


def norm_name(s: str) -> str:
    return re.sub(r"[^a-z ]", "", (s or "").lower()).strip()


def company_key(s: str) -> str:
    s = re.sub(r"[^a-z0-9 ]", "", (s or "").lower())
    return re.sub(r"\s+", "", re.sub(r"\b(inc|llc|ltd|co|corp|group|the)\b", "", s))


def referred_key(email: str, name: str) -> str:
    """Ledger identity: the address when known, else the normalised name."""
    if email:
        return email.lower()
    n = norm_name(name)
    return f"name:{n}" if n else ""


def is_logistics_only(job_title: str, evidence: str) -> bool:
    """True when the person was brought in for logistics, not as a business opportunity.

    An assistant or scheduler title is enough. Without a title, an introduction that is
    only about finding a time, with no business reason, also counts as logistics.
    """
    if job_title and _LOGISTICS_TITLE.search(job_title):
        return True
    return bool(_LOGISTICS_REASON.search(evidence or "")) and not _BUSINESS_REASON.search(
        evidence or ""
    ) and not job_title


def evidence_in(quote: str, text: str) -> bool:
    """The quote is in the message, verbatim after whitespace/quote normalisation.

    Models often join two sentences of one message and skip the line between them, so
    each sentence of the quote must appear; one contiguous match is not required.
    """
    q, t = norm_text(quote).strip(' "\''), norm_text(text)
    if len(q) < 12:
        return False
    if q in t:
        return True
    parts = [p.strip(' "\'.') for p in re.split(r"(?<=[.!?])\s+|\.\.\.|…", q)]
    parts = [p for p in parts if len(p) >= 12]
    return bool(parts) and all(p in t for p in parts)


def _sender(m: Dict[str, Any]) -> str:
    found = _ADDR.findall((m.get("from") or "").lower())
    return found[0] if found else ""


def _msg_text(m: Dict[str, Any]) -> str:
    return " ".join(m.get(k) or "" for k in ("from", "to", "cc", "subject", "body"))


def _is_role_address(addr: str) -> bool:
    return addr.split("@", 1)[0].lower() in ROLE_LOCALPARTS


def classify_kind(email: str, company: str, referrer: Dict[str, Any]) -> str:
    """'internal' when the referred person works where the referrer works, else 'external'.

    Decided in code from the email domain (free-mail domains never count), falling back
    to the company name.
    """
    d = domain_of(email)
    ref_domains = {domain_of(e) for e in referrer.get("emails", [])} - FREE_MAIL
    if d and d not in FREE_MAIL and d in ref_domains:
        return "internal"
    ck = company_key(company)
    if ck and ck == company_key(referrer.get("company", "")):
        return "internal"
    return "external"


def worth_asking(msgs: List[Dict[str, Any]], referrer_emails: Set[str], client_domain: str) -> bool:
    """Cheap pre-filter before paying for a model call.

    True when a message the referrer sent copies in an outside person, or uses
    introduction phrasing.
    """
    for m in msgs:
        if _sender(m) not in referrer_emails:
            continue
        for a in _ADDR.findall(f"{m.get('to', '')} {m.get('cc', '')}".lower()):
            if a in referrer_emails or domain_of(a) == client_domain or _is_role_address(a):
                continue
            return True
        if _INTRO.search(m.get("body") or ""):
            return True
    return False


def render_thread(
    msgs: List[Dict[str, Any]], referrer: Dict[str, Any], client: Dict[str, Any]
) -> str:
    """The user message for the model: who is who, then each message with its index."""
    lines = [f"CLIENT: {client['name']} <{client['email']}>",
             f"REFERRER: {referrer['full_name']} ({referrer.get('company', '')})", ""]
    for i, m in enumerate(msgs):
        lines.append(f"[{i}] {m.get('sent_on', '')}\nFrom: {m.get('from', '')}\n"
                     f"To: {m.get('to', '')}\nCc: {m.get('cc', '')}\n{m.get('body', '')}\n")
    return "\n".join(lines)


def validate(
    raw: Iterable[Dict[str, Any]],
    msgs: List[Dict[str, Any]],
    referrer: Dict[str, Any],
    client: Dict[str, Any],
    drops: Optional[List[Tuple[str, str]]] = None,
) -> List[Referral]:
    """Keep only referrals the mail itself proves.

    Pass a list as `drops` to collect (name, reason) for every item that was refused.
    """
    drops = drops if drops is not None else []
    referrer_emails = {e.lower() for e in referrer.get("emails", [])}
    client_domain = domain_of(client["email"])
    all_text = norm_text(" ".join(_msg_text(m) for m in msgs))
    ref_tokens = norm_name(referrer.get("full_name", "")).split()
    out: List[Referral] = []
    seen: Set[str] = set()
    for r in raw:
        if not isinstance(r, dict):
            continue
        who = str(r.get("name") or r.get("email") or "?")
        title, evidence = str(r.get("job_title") or ""), str(r.get("evidence") or "")
        if str(r.get("role", "")).lower() == "logistics" or is_logistics_only(title, evidence):
            drops.append((who, "logistics only, not a business opportunity"))
            continue
        try:
            idx = int(r.get("message_index"))
        except (TypeError, ValueError):
            drops.append((who, "no message index"))
            continue
        if not 0 <= idx < len(msgs) or _sender(msgs[idx]) not in referrer_emails:
            drops.append((who, "cited message was not sent by the referrer"))
            continue
        if not evidence_in(evidence, _msg_text(msgs[idx])):
            drops.append((who, "quote not found verbatim in the message"))
            continue
        name = re.sub(r"\s+", " ", str(r.get("name") or "")).strip()
        email = str(r.get("email") or "").strip().lower()
        if email and (not _ADDR.fullmatch(email) or email not in all_text):
            email = ""  # an address the mail never shows is invented
        if email and (email in referrer_emails or email == client["email"].lower()
                      or domain_of(email) == client_domain or _is_role_address(email)):
            drops.append((who, "referrer, client side, or a shared mailbox"))
            continue
        tokens = [t for t in norm_name(name).split() if len(t) > 1]
        if (not tokens and not email) or (tokens and tokens[-1] not in all_text):
            drops.append((who, "name not found in the mail"))
            continue
        if tokens and tokens == ref_tokens:
            drops.append((who, "the referrer themself"))
            continue
        key = referred_key(email, name)
        if not key or key in seen:
            continue
        seen.add(key)
        company = str(r.get("company") or "")
        out.append(Referral(
            referred_key=key,
            name=name,
            email=email,
            job_title=title if title and norm_text(title) in all_text else "",
            company=company if company and norm_text(company) in all_text else "",
            kind=classify_kind(email, company, referrer),
            evidence=evidence[:300],
            message_id=str(msgs[idx].get("id", "")),
            referred_on=str(msgs[idx].get("sent_on", ""))[:10],
        ))
    return out


def detect(
    msgs: List[Dict[str, Any]],
    referrer: Dict[str, Any],
    client: Dict[str, Any],
    llm: LLM,
    thread_id: str = "",
    drops: Optional[List[Tuple[str, str]]] = None,
) -> List[Referral]:
    """Find the referrals a thread proves. Fail-soft: any error returns [].

    The model is only asked when `worth_asking` finds something a referral could be made of.
    """
    try:
        referrer_emails = {e.lower() for e in referrer.get("emails", [])}
        if not worth_asking(msgs, referrer_emails, domain_of(client["email"])):
            return []
        reply = llm.complete(SYSTEM_PROMPT, render_thread(msgs, referrer, client), thread_id)
        raw = last_json_object(reply).get("referrals") or []
        return validate(raw, msgs, referrer, client, drops)
    except Exception:  # noqa: BLE001 - a scan must never break on one thread
        return []
