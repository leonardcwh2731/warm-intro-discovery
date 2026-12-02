"""Interfaces to the outside world, plus mock adapters that read fixture JSON.

Two interfaces cover every lookup the playbooks need:

* `ProfileSource`: a professional-network profile API (profiles, recommendations,
  recent posts and their commenters).
* `PeopleSearch`: a generic people-search database that can filter by past employer,
  seniority, department and title, and returns each person's dated job history.

No real vendor is wired in. A real adapter only has to implement these methods.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Protocol

from .models import Profile

# Seniority levels the search never returns, whatever a targeting config asks for.
EXCLUDED_SENIORITIES = frozenset({"entry", "intern"})


class CallMeter:
    """Counts outbound calls by kind so a run can report what it spent."""

    def __init__(self) -> None:
        self.calls: Counter = Counter()

    def add(self, kind: str, n: int = 1) -> None:
        self.calls[kind] += n

    @property
    def total(self) -> int:
        return sum(self.calls.values())

    def label(self) -> str:
        """Human-readable summary, e.g. '7 calls (profile 5, search 2)'."""
        if not self.calls:
            return "0 calls"
        parts = ", ".join(f"{k} {v}" for k, v in sorted(self.calls.items()))
        return f"{self.total} calls ({parts})"


@dataclass
class PersonHit:
    """One row from a people search: current role plus dated job history."""

    profile_url: str
    name: str
    current_title: str = ""
    current_company: str = ""
    company_type: str = ""
    headcount: int = 0
    seniority: str = ""
    departments: List[str] = field(default_factory=list)
    job_history: List[Dict[str, Any]] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> PersonHit:
        return cls(**{k: d[k] for k in cls.__dataclass_fields__ if k in d})


@dataclass
class SearchFilters:
    """Filters for a past-employer people search."""

    past_company_id: str
    seniorities: List[str] = field(default_factory=list)
    departments: List[str] = field(default_factory=list)
    title_stems: List[str] = field(default_factory=list)
    include_company_types: List[str] = field(default_factory=list)
    exclude_company_types: List[str] = field(default_factory=list)
    headcount_min: int = 0
    headcount_max: int = 0


class ProfileSource(Protocol):
    """Read-only access to a professional-network profile API."""

    def get_profile(self, profile_url: str) -> Optional[Profile]: ...

    def recommendations(self, profile_url: str) -> Dict[str, List[Dict[str, str]]]: ...

    def recent_posts(self, profile_url: str) -> List[Dict[str, Any]]: ...

    def post_commenters(self, post_id: str) -> List[Dict[str, str]]: ...


class PeopleSearch(Protocol):
    """A generic people-search database."""

    def resolve_company(self, company_page: str) -> Optional[Dict[str, str]]: ...

    def search(self, filters: SearchFilters) -> List[PersonHit]: ...


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


class MockProfileSource:
    """Profile source backed by `profiles.json`, `recommendations.json` and `posts.json`."""

    def __init__(self, data_dir: Path, meter: Optional[CallMeter] = None) -> None:
        self.meter = meter or CallMeter()
        self._profiles = {p["profile_url"]: p for p in _load(data_dir / "profiles.json")}
        self._recs = _load(data_dir / "recommendations.json")
        posts = _load(data_dir / "posts.json")
        self._posts = posts["posts"]
        self._comments = posts["comments"]

    def get_profile(self, profile_url: str) -> Optional[Profile]:
        self.meter.add("profile")
        raw = self._profiles.get(profile_url)
        return Profile.from_dict(raw) if raw else None

    def recommendations(self, profile_url: str) -> Dict[str, List[Dict[str, str]]]:
        self.meter.add("recommendations")
        return self._recs.get(profile_url, {"given": [], "received": []})

    def recent_posts(self, profile_url: str) -> List[Dict[str, Any]]:
        self.meter.add("posts")
        return list(self._posts.get(profile_url, []))

    def post_commenters(self, post_id: str) -> List[Dict[str, str]]:
        self.meter.add("comments")
        return list(self._comments.get(post_id, []))


class MockPeopleSearch:
    """People search backed by `people_search.json`.

    It reproduces one real provider quirk on purpose: a department filter treats a person
    whose department list is EMPTY as a mismatch, not as unknown. That is why the
    ex-colleague playbook re-asks without the department filter and screens titles itself.
    """

    def __init__(self, data_dir: Path, meter: Optional[CallMeter] = None) -> None:
        self.meter = meter or CallMeter()
        raw = _load(data_dir / "people_search.json")
        self._companies: Dict[str, Dict[str, str]] = raw["companies"]
        self._people = [PersonHit.from_dict(p) for p in raw["people"]]

    def resolve_company(self, company_page: str) -> Optional[Dict[str, str]]:
        self.meter.add("company_lookup")
        return self._companies.get(company_page)

    def search(self, filters: SearchFilters) -> List[PersonHit]:
        self.meter.add("search")
        return [p for p in self._people if _matches(p, filters)]


def _matches(p: PersonHit, f: SearchFilters) -> bool:
    if not any(j.get("company_id") == f.past_company_id for j in p.job_history):
        return False
    if p.seniority.lower() in EXCLUDED_SENIORITIES:
        return False
    if f.seniorities and p.seniority not in f.seniorities:
        return False
    if f.departments and not set(p.departments) & set(f.departments):
        return False
    title = p.current_title.lower()
    if f.title_stems and not any(s.lower() in title for s in f.title_stems):
        return False
    if f.include_company_types and p.company_type not in f.include_company_types:
        return False
    if p.company_type in f.exclude_company_types:
        return False
    if f.headcount_min and p.headcount < f.headcount_min:
        return False
    if f.headcount_max and p.headcount > f.headcount_max:
        return False
    return True
