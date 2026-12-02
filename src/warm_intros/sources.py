"""Candidate gathering for the two network playbooks: Recommendation and Post engagement.

Gathering is cheap (a few list calls). Profiling each candidate is the expensive part,
so candidates are ranked here by tie strength before anyone is profiled.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Dict, Iterable, List

from .models import Candidate
from .providers import ProfileSource

# production values: tie strength per source, highest first
SOURCE_RANK = {
    "recommendation_received": 100,
    "recommendation_given": 90,
    "post_engagement": 60,
}
CORROBORATION_BONUS = 15  # production value: found by two independent sources

# production values: how far back the post-engagement playbook looks
RECENT_POST_DAYS = 90
MAX_POSTS = 10


def recommendation_people(source: ProfileSource, contact_url: str) -> List[Dict[str, str]]:
    """Everyone the contact recommended or was recommended by, tagged with direction."""
    recs = source.recommendations(contact_url)
    out = [{**p, "source": "recommendation_received"} for p in recs.get("received", [])]
    out += [{**p, "source": "recommendation_given"} for p in recs.get("given", [])]
    return out


def engagement_people(
    source: ProfileSource, contact_url: str, today: date
) -> List[Dict[str, str]]:
    """Commenters on the contact's own recent posts (reposts excluded).

    A repost's comments belong to someone else's audience, so they would present
    strangers as the contact's network.
    """
    posts = []
    for p in source.recent_posts(contact_url):
        if p.get("is_repost"):
            continue
        posted = datetime.strptime(p["posted_on"], "%Y-%m-%d").date()
        if (today - posted).days <= RECENT_POST_DAYS:
            posts.append((posted, p["post_id"]))
    posts.sort(reverse=True)
    out: List[Dict[str, str]] = []
    for _, post_id in posts[:MAX_POSTS]:
        for c in source.post_commenters(post_id):
            out.append({**c, "source": "post_engagement"})
    return out


def rank_candidates(people: Iterable[Dict[str, str]], contact_url: str) -> List[Candidate]:
    """Deduplicate by profile URL and rank by tie strength.

    A person found by several sources keeps the strongest one as their label and gains a
    corroboration bonus. The contact is never proposed as their own intro.
    """
    found: Dict[str, Candidate] = {}
    for p in people:
        url = (p.get("profile_url") or "").strip()
        if not url or url == contact_url:
            continue
        src = p["source"]
        prev = found.get(url)
        if prev:
            if src not in prev.sources:
                prev.sources.append(src)
                prev.rank = max(prev.rank, SOURCE_RANK.get(src, 0)) + CORROBORATION_BONUS
            continue
        found[url] = Candidate(
            profile_url=url,
            name=p.get("name", ""),
            headline=p.get("headline", ""),
            source=src,
            sources=[src],
            rank=SOURCE_RANK.get(src, 0),
        )
    out = sorted(found.values(), key=lambda c: -c.rank)
    for c in out:
        c.source = max(c.sources, key=lambda s: SOURCE_RANK.get(s, 0))
    return out
