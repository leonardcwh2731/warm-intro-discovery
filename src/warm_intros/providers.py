"""Interfaces to the outside world, plus mock adapters that read fixture JSON.

Two interfaces cover every lookup the playbooks need:

* `ProfileSource`: profiles, recommendations, recent posts and their commenters.
  Real adapter: `adapters/rapidapi_linkedin.py` (RapidAPI LinkedIn data).
* `PeopleSearch`: a people-search database that filters by past employer, seniority,
  department and title, and returns each person's dated job history.
  Real adapter: `adapters/prospeo.py` (Prospeo).

The mocks below read fixture JSON and are the default everywhere.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Protocol

from .models import Profile

# Production rule: seniority levels never searched, whatever a targeting config asks for.
EXCLUDED_SENIORITIES = frozenset({"Entry", "Intern"})

_METRO_NOISE = ("greater", "metropolitan area", "metro area", "metropolitan", "metro",
                "area", "region")


def place_tokens(text: str) -> set:
    """Meaningful place words: 'Greater Portland Area' -> {'portland'}."""
    t = (text or "").lower()
    for noise in _METRO_NOISE:
        t = t.replace(noise, " ")
    return {w for w in "".join(c if c.isalnum() else " " for c in t).split() if len(w) >= 3}


def accept_location(places: Iterable[str], suggest: Callable[[str], List[str]]) -> str:
    """Resolve a contact's location to one exact filter string, or '' (no filter).

    Tries city, then state, then country. A suggestion is accepted only when it shares a
    place word with the query: suggestion search is fuzzy and returns a wrong place rather
    than nothing, and a wrongly filtered search looks exactly like "no ex-colleagues".
    """
    for place in places:
        want = place_tokens(place)
        if not want:
            continue
        for hit in suggest(place):
            if want & place_tokens(hit):
                return hit
    return ""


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
    headcount_range: str = ""
    seniority: str = ""
    location: str = ""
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
    headcount_ranges: List[str] = field(default_factory=list)
    location: str = ""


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

    def resolve_location(self, city: str, state: str = "", country: str = "") -> str: ...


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
        self._suggestions: Dict[str, List[str]] = raw.get("location_suggestions", {})

    def resolve_company(self, company_page: str) -> Optional[Dict[str, str]]:
        self.meter.add("company_lookup")
        return self._companies.get(company_page)

    def search(self, filters: SearchFilters) -> List[PersonHit]:
        self.meter.add("search")
        return [p for p in self._people if _matches(p, filters)]

    def resolve_location(self, city: str, state: str = "", country: str = "") -> str:
        return accept_location((city, state, country), lambda q: self._suggestions.get(q, []))


def _matches(p: PersonHit, f: SearchFilters) -> bool:
    if not any(j.get("company_id") == f.past_company_id for j in p.job_history):
        return False
    if p.seniority in EXCLUDED_SENIORITIES:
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
    if f.headcount_ranges and p.headcount_range not in f.headcount_ranges:
        return False
    if f.location and p.location != f.location:
        return False
    return True
