"""Plain data types shared by every playbook.

Everything is a small dataclass built from fixture dicts, so the same objects flow
through the mock adapters in the demo and any real adapter you plug in later.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

# Production rule. Employment types that are not a seat inside an account. A freelancer
# passing through cannot open the door a target-account suggestion promises.
NOT_A_SEAT = frozenset({"freelance", "contract", "self-employed", "internship", "apprenticeship"})


@dataclass
class Position:
    """One role on a person's history. Dates are 'YYYY-MM' or 'YYYY'; empty end = still there."""

    company: str
    company_id: str = ""
    company_page: str = ""
    title: str = ""
    start: str = ""
    end: str = ""
    employment_type: str = ""

    @property
    def is_current(self) -> bool:
        return not self.end

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> Position:
        return cls(**{k: d.get(k) or "" for k in cls.__dataclass_fields__})


@dataclass
class Profile:
    """A person's profile as a profile source returns it."""

    profile_url: str
    name: str
    headline: str = ""
    industry: str = ""
    company_type: str = ""
    city: str = ""
    state: str = ""
    country: str = ""
    positions: List[Position] = field(default_factory=list)

    @property
    def current(self) -> Optional[Position]:
        """The primary current role (first open-ended position), if any."""
        for p in self.positions:
            if p.is_current:
                return p
        return None

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> Profile:
        return cls(
            profile_url=d["profile_url"],
            name=d.get("name", ""),
            headline=d.get("headline", ""),
            industry=d.get("industry", ""),
            company_type=d.get("company_type", ""),
            city=d.get("city", ""),
            state=d.get("state", ""),
            country=d.get("country", ""),
            positions=[Position.from_dict(p) for p in d.get("positions", [])],
        )


@dataclass
class Candidate:
    """Someone a playbook surfaced, before judging. `sources` records how we found them."""

    profile_url: str
    name: str = ""
    headline: str = ""
    source: str = ""
    sources: List[str] = field(default_factory=list)
    rank: int = 0


@dataclass
class Pick:
    """A warm-intro suggestion that fills one slot. `playbook` is the provenance."""

    profile_url: str
    name: str
    role: str
    company: str
    path: str
    path2: str
    relationship: str
    notes: str
    playbook: str
    target_account: str = ""
    overlap_proven: bool = False
    icp: bool = False
    score: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ClientProfile:
    """What the client wants to meet. Used for ICP scoring of every candidate."""

    name: str
    target_industries: List[str] = field(default_factory=list)
    target_title_words: List[str] = field(default_factory=list)
    anti_icp_company_types: List[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> ClientProfile:
        return cls(
            name=d["name"],
            target_industries=list(d.get("target_industries", [])),
            target_title_words=list(d.get("target_title_words", [])),
            anti_icp_company_types=list(d.get("anti_icp_company_types", [])),
        )
