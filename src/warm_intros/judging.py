"""Shared judging. Every playbook sends every candidate through `judge()`.

A playbook only decides *where we look*. Whether a person is kept, how they relate to
the contact, and how well they fit the client are decided here, once, so two playbooks
can never disagree about the same person.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import List, Optional, Tuple

from .models import NOT_A_SEAT, ClientProfile, Position, Profile
from .overlap import Overlap, intersect, parse_ym, window

# production values: tie bonuses, ICP tier bonuses and the ICP miss penalty
TIE_BONUS_PROVEN = 60
TIE_BONUS_SAME_EMPLOYER = 30
ICP_TIER_BONUS = {1: 120, 2: 70, 3: 40}
ICP_MISS_PENALTY = -25

# How each discovery source maps to an intro path when no employment tie exists.
SOURCE_PATH = {
    "recommendation_received": "recommendation_received",
    "recommendation_given": "recommendation_given",
    "post_engagement": "post_engagement",
    "people_search": "ex_colleague",
}
SOURCE_LABEL = {
    "recommendation_received": "Wrote the contact a public recommendation",
    "recommendation_given": "The contact wrote them a public recommendation",
    "post_engagement": "Comments on the contact's recent posts",
    "people_search": "Past employee of one of the contact's employers",
}

_COMPANY_NOISE = re.compile(r"\b(inc|llc|ltd|co|corp|company|group|the)\b")


def norm_company(name: str) -> str:
    """Normalise a company name for fallback matching ('The Acme Co.' -> 'acme')."""
    s = re.sub(r"[^a-z0-9 ]", " ", (name or "").lower())
    return re.sub(r"\s+", "", _COMPANY_NOISE.sub(" ", s))


def company_key(p: Position) -> str:
    """Stable company identity: the provider's company id, else the normalised name."""
    return f"id:{p.company_id}" if p.company_id else f"name:{norm_company(p.company)}"


def position_window(p: Position, today: date) -> Optional[Tuple[int, int]]:
    return window(parse_ym(p.start), parse_ym(p.end), open_ended=p.is_current, today=today)


@dataclass
class Relationship:
    """How a candidate relates to the contact."""

    path: str
    path2: str
    relationship: str
    shared_company: str
    overlap: Overlap

    @property
    def crossed_paths(self) -> bool:
        return self.overlap.proven


@dataclass
class IcpScore:
    """How well a candidate fits the client's ideal customer profile."""

    bonus: int
    icp: bool
    reason: str


@dataclass
class Judgement:
    """The single verdict a playbook acts on."""

    rejected: str
    relationship: Optional[Relationship] = None
    icp: Optional[IcpScore] = None
    score: int = 0

    @property
    def kept(self) -> bool:
        return not self.rejected


def cheap_reject(contact: Profile, cand: Profile, client: ClientProfile) -> str:
    """The rejects that need no scoring. Returns a reason, or '' to keep the candidate.

    * same_company: a current colleague opens the same door the contact already is.
    * no_company_page: no current employer page means no target account to point at.
    * not_a_seat: freelance or contract roles do not sit inside the account. An unknown
      employment type is kept, because missing data is not evidence.
    * anti_icp: the client said they do not want this kind of company.
    """
    c_now, k_now = contact.current, cand.current
    if c_now and k_now and company_key(c_now) == company_key(k_now):
        return "same_company"
    if not k_now or not k_now.company_page:
        return "no_company_page"
    if k_now.employment_type.lower() in NOT_A_SEAT:
        return "not_a_seat"
    if cand.company_type and cand.company_type in client.anti_icp_company_types:
        return "anti_icp"
    return ""


def classify_relationship(
    contact: Profile, cand: Profile, source: str, today: date
) -> Relationship:
    """Intersect two employment histories; fall back to the discovery source.

    An employment tie outranks the source (it is the stronger reason to ask), and the
    source rides along as `path2` so neither proof is lost.
    """
    best: Optional[Tuple[Position, Overlap]] = None
    for a in contact.positions:
        for b in cand.positions:
            if company_key(a) != company_key(b):
                continue
            o = intersect(position_window(a, today), position_window(b, today))
            if best is None or o.years > best[1].years:
                best = (a, o)
    src_path = SOURCE_PATH.get(source, "post_engagement")
    if best:
        pos, o = best
        verb = "Worked with the contact at" if o.proven else "Also worked at"
        return Relationship(
            path="ex_colleague",
            path2=src_path if src_path != "ex_colleague" else "",
            relationship=f"{verb} {pos.company}",
            shared_company=pos.company,
            overlap=o,
        )
    return Relationship(src_path, "", SOURCE_LABEL.get(source, "Connected"), "", Overlap(False))


def score_icp(cand: Profile, client: ClientProfile) -> IcpScore:
    """Score fit with the client's ICP. A miss ranks down; it never removes the candidate.

    Production reuses the per-client ICP rules from the tiering step (rules in code, no model)
    for an ICP tier 1-3; the bonuses per tier are the production values. This stand-in maps
    industry + role to tiers so the demo runs offline: both -> 1, role only -> 2,
    industry only -> 3 (an illustrative mapping, not the production rule).
    """
    title = (cand.current.title if cand.current else cand.headline).lower()
    industry_hit = cand.industry in client.target_industries
    title_hit = any(w.lower() in title for w in client.target_title_words)
    if industry_hit and title_hit:
        return IcpScore(ICP_TIER_BONUS[1], True, "ICP tier 1: target industry and role")
    if title_hit:
        return IcpScore(ICP_TIER_BONUS[2], True, "ICP tier 2: target role")
    if industry_hit:
        return IcpScore(ICP_TIER_BONUS[3], True, "ICP tier 3: target industry")
    return IcpScore(ICP_MISS_PENALTY, False, "outside the ICP")


def judge(
    contact: Profile,
    cand: Profile,
    source: str,
    client: ClientProfile,
    today: date,
    base_rank: int = 0,
) -> Judgement:
    """The one verdict every playbook uses: reject, or classify, score and rank."""
    reason = cheap_reject(contact, cand, client)
    if reason:
        return Judgement(rejected=reason)
    rel = classify_relationship(contact, cand, source, today)
    icp = score_icp(cand, client)
    tie = TIE_BONUS_PROVEN if rel.crossed_paths else (
        TIE_BONUS_SAME_EMPLOYER if rel.shared_company else 0
    )
    return Judgement("", rel, icp, base_rank + tie + icp.bonus)


def contact_window_label(contact: Profile, company: str, first_name: str) -> str:
    """'; Dana was there 2016-2021' for the contact's stint at `company`, or ''."""
    for p in contact.positions:
        if norm_company(p.company) != norm_company(company):
            continue
        s, _ = parse_ym(p.start)
        e, _ = parse_ym(p.end)
        if s and e:
            return f"; {first_name} was there {s}-{e}"
        if s:
            return f"; {first_name} has been there since {s}"
    return ""


def write_note(
    contact: Profile, cand: Profile, rel: Relationship, playbook_label: str
) -> str:
    """The research note for a pick. Claims only what the dates prove.

    Proven overlap -> 'Worked with Dana at Acme (2019-2021).'
    Unproven       -> 'Also worked at Acme; Dana was there 2018-2025.'
    """
    first = (contact.name.split() or ["the contact"])[0]
    bits: List[str] = []
    if rel.crossed_paths:
        span = rel.overlap.span_label()
        bits.append(f"Worked with {first} at {rel.shared_company} ({span}).")
    elif rel.shared_company:
        when = contact_window_label(contact, rel.shared_company, first)
        bits.append(f"Also worked at {rel.shared_company}{when}.")
    else:
        bits.append(f"{rel.relationship}.")
    now = cand.current
    if now:
        bits.append(f"Now {now.title} at {now.company}." if now.title else f"Now at {now.company}.")
    bits.append(f"Found via the {playbook_label} playbook.")
    return " ".join(bits)
