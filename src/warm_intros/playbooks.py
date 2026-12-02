"""The three playbooks and the run that fills a contact's slots.

* Ex-colleague: people who worked at the contact's employers (current employer first,
  then past employers newest first), found by a people search.
* Recommendation: people the contact recommended, or who recommended the contact.
* Post engagement: people commenting on the contact's recent posts.

A playbook only chooses where to look. Every candidate it finds goes through the same
`judging.judge()`, and every pick it returns carries the playbook's name as provenance.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from .judging import Judgement, judge, position_window, write_note
from .models import ClientProfile, Pick, Position, Profile
from .overlap import Overlap, best_overlap, month_index
from .providers import CallMeter, PeopleSearch, PersonHit, ProfileSource, SearchFilters
from .slots import MAX_SLOTS, blank_count, fill_slots, taken_urls
from .sources import engagement_people, rank_candidates, recommendation_people
from .targeting import Targeting, title_excluded, title_matches

EX_COLLEAGUE = "ex_colleague"
RECOMMENDATION = "recommendation"
POST_ENGAGEMENT = "post_engagement"
COMBINED = "combined"  # fallback only; no button runs it on purpose

PLAYBOOK_LABELS = {
    EX_COLLEAGUE: "Ex-colleague",
    RECOMMENDATION: "Recommendation",
    POST_ENGAGEMENT: "Post engagement",
    COMBINED: "Combined network",
}

PROFILE_BATCH_SIZE = 10  # production value: profile this many, then check for an early exit
MAX_EMPLOYERS_TRIED = 4  # production value
_INTERN_WORDS = ("intern", "trainee", "apprentice")


@dataclass
class Context:
    """Everything a playbook needs. Adapters are swappable; the demo uses mocks."""

    profiles: ProfileSource
    people: PeopleSearch
    client: ClientProfile
    targeting: Optional[Targeting]
    today: date
    meter: CallMeter = field(default_factory=CallMeter)


@dataclass
class RunReport:
    """What a run did, for the operator and for logs."""

    playbook: str
    requested: str
    wanted: int
    added: int = 0
    candidates_seen: int = 0
    rejected: Counter = field(default_factory=Counter)
    employer_used: List[str] = field(default_factory=list)
    passes_run: List[str] = field(default_factory=list)
    title_screened: int = 0
    location: str = ""
    calls: str = ""
    note: str = ""


def _to_pick(contact: Profile, cand: Profile, j: Judgement, playbook: str) -> Pick:
    assert j.relationship and j.icp
    now = cand.current
    return Pick(
        profile_url=cand.profile_url,
        name=cand.name,
        role=now.title if now else "",
        company=now.company if now else "",
        path=j.relationship.path,
        path2=j.relationship.path2,
        relationship=j.relationship.relationship,
        notes=write_note(contact, cand, j.relationship, PLAYBOOK_LABELS[playbook]),
        playbook=playbook,
        target_account=now.company_page if now else "",
        overlap_proven=j.relationship.crossed_paths,
        icp=j.icp.icp,
        score=j.score,
    )


# ── Recommendation + Post engagement ───────────────────────────────────────────────────


def network_playbook(
    ctx: Context, contact: Profile, playbook: str, want: int, taken: Set[str], rep: RunReport
) -> List[Pick]:
    """Gather, rank, then profile candidates in batches and stop early once enough qualify.

    The early exit is checked between batches, never mid-batch, so a weaker tie cannot
    beat a stronger one just by arriving first.
    """
    people: List[Dict[str, str]] = []
    if playbook in (RECOMMENDATION, COMBINED):
        people += recommendation_people(ctx.profiles, contact.profile_url)
    if playbook in (POST_ENGAGEMENT, COMBINED):
        people += engagement_people(ctx.profiles, contact.profile_url, ctx.today)
    candidates = [c for c in rank_candidates(people, contact.profile_url)
                  if c.profile_url not in taken]
    rep.candidates_seen = len(candidates)

    kept: List[Pick] = []
    qualifying = 0
    for start in range(0, len(candidates), PROFILE_BATCH_SIZE):
        for cand in candidates[start:start + PROFILE_BATCH_SIZE]:
            prof = ctx.profiles.get_profile(cand.profile_url)
            if not prof:
                rep.rejected["no_profile"] += 1
                continue
            j = judge(contact, prof, cand.source, ctx.client, ctx.today, cand.rank)
            if not j.kept:
                rep.rejected[j.rejected] += 1
                continue
            kept.append(_to_pick(contact, prof, j, playbook))
            qualifying += int(j.icp.icp) if j.icp else 0
        if qualifying >= max(1, want):
            break
    kept.sort(key=lambda p: -p.score)
    return kept


# ── Ex-colleague ───────────────────────────────────────────────────────────────────────


def _is_intern(p: Position) -> bool:
    return p.employment_type.lower() == "internship" or any(
        w in p.title.lower() for w in _INTERN_WORDS
    )


def employer_order(contact: Profile) -> List[Position]:
    """Employers to search, current first, then past newest first.

    Concurrent titles at one current employer collapse to one door, keeping the earliest
    start (the full tenure decides who overlapped). Internships and employers with no
    company page are skipped.
    """
    usable = [p for p in contact.positions if p.company_page and not _is_intern(p)]
    current: Dict[str, Position] = {}
    for p in usable:
        if p.is_current:
            prev = current.get(p.company_page)
            if prev is None or (p.start and (not prev.start or p.start < prev.start)):
                current[p.company_page] = p
    past = sorted(
        (p for p in usable if not p.is_current and p.company_page not in current),
        key=lambda p: (p.end, p.start),
        reverse=True,
    )
    return sorted(current.values(), key=lambda p: p.start or "9999") + past


def hit_overlap(pos: Position, hit: PersonHit, company_id: str, today: date) -> Overlap:
    """Overlap between the contact's stint and the hit's stints at the exact company id."""
    stints = []
    for j in hit.job_history:
        if j.get("company_id") != company_id:
            continue
        lo = month_index(j.get("start_year"), j.get("start_month"), default_month=1)
        if not lo:
            stints.append(None)
            continue
        if j.get("end_year"):
            hi = month_index(j["end_year"], j.get("end_month"), default_month=12)
        else:
            hi = today.year * 12 + today.month
        stints.append((lo, hi))
    return best_overlap(position_window(pos, today), stints)


def rank_by_overlap(
    hits: List[PersonHit], pos: Position, company_id: str, today: date
) -> List[PersonHit]:
    """Proven overlaps first, longer overlaps first; otherwise keep the provider's order."""
    def key(h: PersonHit) -> Tuple[int, int]:
        o = hit_overlap(pos, h, company_id, today)
        return (0, -o.years) if o.proven else (1, 0)

    return sorted(hits, key=key)


def search_pass(
    ctx: Context, company_id: str, sp: Any, rep: RunReport, location: str = ""
) -> List[PersonHit]:
    """Two-stage search for one pass.

    Stage 1 asks the provider with the department filter. Stage 2 re-asks without it and
    keeps only new people whose title matches the pass's stems, because the provider
    treats an empty department list as a mismatch. Exclude words apply to both stages.
    """
    tgt = ctx.targeting
    assert tgt is not None

    def ask(departments: List[str]) -> List[PersonHit]:
        return ctx.people.search(SearchFilters(
            past_company_id=company_id,
            seniorities=sp.seniorities,
            departments=departments,
            title_stems=sp.title_stems,
            include_company_types=tgt.include_company_types,
            exclude_company_types=tgt.exclude_company_types,
            headcount_ranges=sp.headcount_ranges,
            location=location,
        ))

    def ok(h: PersonHit) -> bool:
        return not title_excluded(h.current_title, sp.exclude_title_words)

    rows = [h for h in ask(sp.departments) if ok(h)]
    if sp.departments:
        seen = {h.profile_url for h in rows}
        for h in ask([]):
            if h.profile_url in seen or not ok(h):
                continue
            if title_matches(h.current_title, sp.title_stems):
                rows.append(h)
                seen.add(h.profile_url)
                rep.title_screened += 1
    return rows


def ex_colleague_playbook(
    ctx: Context, contact: Profile, want: int, taken: Set[str], rep: RunReport
) -> List[Pick]:
    """Search each employer in order, pass by pass, until the open slots are filled."""
    if ctx.targeting is None:
        rep.note = "No ex-colleague targeting is configured for this client."
        return []
    picks: List[Pick] = []
    seen = set(taken)
    location = ctx.people.resolve_location(contact.city, contact.state, contact.country)
    rep.location = location or "(no filter)"
    for pos in employer_order(contact)[:MAX_EMPLOYERS_TRIED]:
        if len(picks) >= want:
            break
        company = ctx.people.resolve_company(pos.company_page)
        if not company:
            continue
        rep.employer_used.append(f"{pos.company} ({'current' if pos.is_current else 'past'})")
        for sp in ctx.targeting.passes:
            if len(picks) >= want:
                break
            rep.passes_run.append(sp.name)
            hits = rank_by_overlap(search_pass(ctx, company["company_id"], sp, rep, location), pos,
                                   company["company_id"], ctx.today)
            rep.candidates_seen += len(hits)
            for hit in hits:
                if len(picks) >= want:
                    break
                if hit.profile_url in seen:
                    continue
                seen.add(hit.profile_url)
                prof = ctx.profiles.get_profile(hit.profile_url)
                if not prof:
                    rep.rejected["no_profile"] += 1
                    continue
                j = judge(contact, prof, "people_search", ctx.client, ctx.today)
                if not j.kept:
                    rep.rejected[j.rejected] += 1
                    continue
                picks.append(_to_pick(contact, prof, j, EX_COLLEAGUE))
    if not picks and not rep.note:
        rep.note = "No past employee at the contact's employers matched the targeting."
    return picks


# ── The run ────────────────────────────────────────────────────────────────────────────

_RUNNERS: Dict[str, Callable[..., List[Pick]]] = {
    EX_COLLEAGUE: ex_colleague_playbook,
    RECOMMENDATION: lambda ctx, c, w, t, r: network_playbook(ctx, c, RECOMMENDATION, w, t, r),
    POST_ENGAGEMENT: lambda ctx, c, w, t, r: network_playbook(ctx, c, POST_ENGAGEMENT, w, t, r),
    COMBINED: lambda ctx, c, w, t, r: network_playbook(ctx, c, COMBINED, w, t, r),
}


def resolve_playbook(name: str) -> str:
    """Map a requested playbook to a runner. An unknown name falls back to the combined
    network sweep, never to nothing: an empty result would read as 'no intros exist'."""
    return name if name in (EX_COLLEAGUE, RECOMMENDATION, POST_ENGAGEMENT) else COMBINED


def run_playbook(
    ctx: Context,
    playbook: str,
    contact_url: str,
    slots: List[Dict[str, Any]],
    max_slots: int = MAX_SLOTS,
) -> Tuple[List[Dict[str, Any]], RunReport]:
    """Run one playbook for one contact and fill only the blank slots.

    Returns the new slot list and a report. Filled slots are untouched, people already
    in a slot are excluded, and the search stops once the blank slots can be filled.
    """
    name = resolve_playbook(playbook)
    want = blank_count(slots, max_slots)
    rep = RunReport(playbook=name, requested=playbook, wanted=want)
    contact = ctx.profiles.get_profile(contact_url)
    if want == 0 or contact is None:
        rep.note = rep.note or ("Every slot is already filled." if want == 0
                                else "Contact profile not found.")
        return fill_slots(slots, [], max_slots), rep
    picks = _RUNNERS[name](ctx, contact, want, taken_urls(slots, contact_url), rep)
    picks = picks[:want]
    rep.added = len(picks)
    rep.calls = ctx.meter.label()
    return fill_slots(slots, [p.to_dict() for p in picks], max_slots), rep
