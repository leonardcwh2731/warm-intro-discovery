"""Per-client targeting for the ex-colleague playbook.

A targeting config is an ordered list of search passes. Each pass costs a search, so
the ORDER is the priority: the runner stops as soon as the open slots are filled.
Real client configs are private; `examples/targeting/` holds two fictional archetypes.
Values use Prospeo's own enumerations (seniorities, company subtypes, headcount buckets).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List


@dataclass
class SearchPass:
    """One people-search pass: provider filters plus a local title screen."""

    name: str
    seniorities: List[str] = field(default_factory=list)
    departments: List[str] = field(default_factory=list)
    title_stems: List[str] = field(default_factory=list)
    exclude_title_words: List[str] = field(default_factory=list)
    headcount_ranges: List[str] = field(default_factory=list)


@dataclass
class Targeting:
    """A client's full ex-colleague targeting."""

    client: str
    include_company_types: List[str] = field(default_factory=list)
    exclude_company_types: List[str] = field(default_factory=list)
    passes: List[SearchPass] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> Targeting:
        return cls(
            client=d["client"],
            include_company_types=list(d.get("include_company_types", [])),
            exclude_company_types=list(d.get("exclude_company_types", [])),
            passes=[SearchPass(**p) for p in d.get("passes", [])],
        )

    @classmethod
    def load(cls, path: Path) -> Targeting:
        """Load a targeting config from a JSON file."""
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


def title_matches(title: str, stems: List[str]) -> bool:
    """True when the title contains any of the pass's title stems (substring, case-blind)."""
    t = (title or "").lower()
    return bool(t) and any(s.strip().lower() in t for s in stems if s.strip())


def title_excluded(title: str, banned: List[str]) -> bool:
    """True when the title carries a word this pass refuses (e.g. 'operations')."""
    t = (title or "").lower()
    return bool(t) and any(w.strip().lower() in t for w in banned if w.strip())
