"""RapidAPI LinkedIn-data adapter for the `ProfileSource` interface.

Used by the Recommendation and Post engagement playbooks, and to fetch each candidate's
profile before judging. Reads RAPIDAPI_KEY and RAPIDAPI_HOST from the environment.
Billing model: one call per request.
"""

from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

from ..models import Position, Profile

Transport = Callable[[str, Dict[str, str]], Any]


def _http_get(path: str, params: Dict[str, str]) -> Any:
    host = os.environ["RAPIDAPI_HOST"]
    url = f"https://{host}{path}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"x-rapidapi-key": os.environ["RAPIDAPI_KEY"],
                                               "x-rapidapi-host": host})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 - https host
            body = json.loads(resp.read().decode())
    except Exception:  # noqa: BLE001
        return None
    return body.get("data", body) if isinstance(body, dict) else body


def username(profile_url: str) -> str:
    """'https://.../in/jane-doe/' -> 'jane-doe'."""
    return profile_url.rstrip("/").rsplit("/in/", 1)[-1] if "/in/" in profile_url else ""


def _ym(d: Dict[str, Any]) -> str:
    y, m = (d or {}).get("year") or 0, (d or {}).get("month") or 0
    return f"{y:04d}-{m:02d}" if y and m else (f"{y:04d}" if y else "")


def parse_profile(url: str, raw: Dict[str, Any]) -> Profile:
    """Profile payload -> Profile. Company id and page come from each position's company."""
    positions = []
    for p in raw.get("position") or []:
        username_ = (p.get("companyUsername") or "").strip()
        positions.append(Position(
            company=(p.get("companyName") or "").strip(),
            company_id=str(p.get("companyId") or ""),
            company_page=f"https://www.linkedin.com/company/{username_}" if username_ else "",
            title=(p.get("title") or "").strip(),
            start=_ym(p.get("start") or {}),
            end=_ym(p.get("end") or {}),
            employment_type=(p.get("employmentType") or "").strip(),
        ))
    name = " ".join(x for x in (raw.get("firstName"), raw.get("lastName")) if x)
    return Profile(profile_url=url, name=name, headline=raw.get("headline") or "",
                   industry=(raw.get("industry") or ""), positions=positions)


class RapidAPILinkedIn:
    """`ProfileSource` backed by a RapidAPI LinkedIn-data API."""

    def __init__(self, transport: Optional[Transport] = None) -> None:
        self._get = transport or _http_get

    def get_profile(self, profile_url: str) -> Optional[Profile]:
        raw = self._get("/get-profile-data-by-url", {"url": profile_url})
        return parse_profile(profile_url, raw) if isinstance(raw, dict) and raw else None

    def recommendations(self, profile_url: str) -> Dict[str, List[Dict[str, str]]]:
        out: Dict[str, List[Dict[str, str]]] = {"given": [], "received": []}
        for key, path, who in (("given", "/get-given-recommendations", "recommendee"),
                               ("received", "/get-received-recommendations", "recommender")):
            for entry in self._get(path, {"username": username(profile_url)}) or []:
                p = (entry or {}).get(who) or {}
                if p.get("url"):
                    out[key].append({"profile_url": p["url"], "headline": p.get("headline", ""),
                                     "name": " ".join(x for x in (p.get("firstName"),
                                                                  p.get("lastName")) if x)})
        return out

    def recent_posts(self, profile_url: str) -> List[Dict[str, Any]]:
        out = []
        for p in self._get("/get-profile-posts", {"username": username(profile_url)}) or []:
            ts = (p or {}).get("postedDateTimestamp")
            if not ts:
                continue
            day = datetime.fromtimestamp(ts / 1000, timezone.utc).date().isoformat()
            out.append({"post_id": str(p.get("urn") or ""), "posted_on": day,
                        "is_repost": bool(p.get("reposted"))})
        return out

    def post_commenters(self, post_id: str) -> List[Dict[str, str]]:
        data = self._get("/get-profile-post-and-comments", {"urn": post_id}) or {}
        out = []
        for c in data.get("comments") or []:
            a = (c or {}).get("author") or {}
            if a.get("username"):
                out.append({"profile_url": f"https://www.linkedin.com/in/{a['username']}",
                            "name": " ".join(x for x in (a.get("firstName"),
                                                         a.get("lastName")) if x),
                            "headline": a.get("title") or ""})
        return out
