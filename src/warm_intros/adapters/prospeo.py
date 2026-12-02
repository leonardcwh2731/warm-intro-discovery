"""Prospeo adapter for the ex-colleague playbook's `PeopleSearch` interface.

Endpoints used (POST, header `X-KEY`, base https://api.prospeo.io):

* `/enrich-company`: company page URL -> company id. The payload is wrapped in `data`
  and the record comes back under `company`. Billing model: no charge on a no-match.
* `/search-person`: people who were EVER at a company (`person_past_company` with
  `combine_with_current: "OR"`). Billing model: a repeated result set is returned free.
* `/search-suggestions`: free text -> the exact location strings the filter accepts.
  Free. A suggestion is accepted only when it shares a place word with the query.
"""

from __future__ import annotations

import json
import os
import urllib.request
from typing import Any, Callable, Dict, List, Optional

from ..providers import (
    EXCLUDED_SENIORITIES,
    CallMeter,
    PersonHit,
    SearchFilters,
    accept_location,
)

BASE_URL = "https://api.prospeo.io"
Transport = Callable[[str, Dict[str, Any]], Optional[Dict[str, Any]]]


def _http_post(path: str, body: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    req = urllib.request.Request(
        BASE_URL + path,
        data=json.dumps(body).encode(),
        headers={"X-KEY": os.environ["PROSPEO_API_KEY"], "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 - fixed https host
            return json.loads(resp.read().decode())
    except Exception:  # noqa: BLE001 - a 400 NO_MATCH is a normal outcome
        return None


def build_search_body(f: SearchFilters, page: int = 1) -> Dict[str, Any]:
    """The `/search-person` request body for one pass.

    Shapes follow the provider's filter docs: past company and headcount are FLAT arrays,
    the rest are include/exclude objects, and `combine_with_current` is the STRING "OR".
    Entry and Intern seniorities are always excluded. An empty include list is omitted,
    never sent, because an empty include can match nothing.
    """
    filters: Dict[str, Any] = {
        "person_past_company": {"company_oids": [f.past_company_id], "combine_with_current": "OR"},
    }
    sens = [s for s in f.seniorities if s not in EXCLUDED_SENIORITIES]
    # The provider refuses include and exclude together on seniority; an include list
    # already leaves out what it omits.
    filters["person_seniority"] = (
        {"include": sens} if sens else {"exclude": sorted(EXCLUDED_SENIORITIES)}
    )
    if f.departments:
        filters["person_department"] = {"include": list(f.departments)}
    if f.title_stems:
        filters["person_job_title"] = {"include": list(f.title_stems), "match_mode": "CONTAINS"}
    if f.headcount_ranges:
        filters["company_headcount_range"] = list(f.headcount_ranges)
    sub: Dict[str, List[str]] = {}
    if f.include_company_types:
        sub["include"] = list(f.include_company_types)
    if f.exclude_company_types:
        sub["exclude"] = list(f.exclude_company_types)
    if sub:
        filters["company_type"] = {"subtypes": sub}
    if f.location:
        filters["person_location_search"] = {"include": [f.location]}
    return {"page": max(1, page), "filters": filters}


def parse_hit(row: Dict[str, Any]) -> PersonHit:
    """One search row -> PersonHit. Reads `current_job_title` first: on wide searches the
    plain `job_title` field often comes back empty."""
    p, c = row.get("person") or {}, row.get("company") or {}
    loc = p.get("location") or {}
    return PersonHit(
        profile_url=(p.get("linkedin_url") or "").strip(),
        name=(p.get("full_name") or p.get("name") or "").strip(),
        current_title=(p.get("current_job_title") or p.get("job_title") or "").strip(),
        current_company=(c.get("name") or "").strip(),
        company_type=(c.get("type") or "").strip(),
        headcount_range=(c.get("employee_range") or "").strip(),
        seniority=(p.get("seniority") or "").strip(),
        departments=list(p.get("departments") or []),
        location=(loc.get("name") if isinstance(loc, dict) else str(loc or "")),
        job_history=[j for j in (p.get("job_history") or []) if isinstance(j, dict)],
    )


class ProspeoPeopleSearch:
    """`PeopleSearch` backed by Prospeo. Requires PROSPEO_API_KEY unless a transport is given."""

    def __init__(self, transport: Optional[Transport] = None,
                 meter: Optional[CallMeter] = None) -> None:
        self._post = transport or _http_post
        self.meter = meter or CallMeter()

    def resolve_company(self, company_page: str) -> Optional[Dict[str, str]]:
        body = self._post("/enrich-company", {"data": {"company_linkedin_url": company_page}})
        if not body or body.get("error"):
            return None  # NO_MATCH: not billed, try the next employer
        rec = body.get("company") or {}
        cid = (rec.get("company_id") or "").strip()
        if not cid:
            return None
        if not body.get("free_enrichment"):
            self.meter.add("company_lookup")
        return {"company_id": cid, "name": (rec.get("name") or "").strip()}

    def search(self, filters: SearchFilters) -> List[PersonHit]:
        body = self._post("/search-person", build_search_body(filters))
        if not body or body.get("error"):
            return []
        rows = body.get("results") or []
        if rows and not body.get("free"):
            self.meter.add("search")
        return [parse_hit(r) for r in rows]

    def suggest_locations(self, query: str) -> List[str]:
        body = self._post("/search-suggestions", {"location_search": query}) or {}
        raw = body.get("location_suggestions") or body.get("suggestions") or []
        return [(r.get("name") if isinstance(r, dict) else r) or "" for r in raw]

    def resolve_location(self, city: str, state: str = "", country: str = "") -> str:
        return accept_location((city, state, country), self.suggest_locations)
