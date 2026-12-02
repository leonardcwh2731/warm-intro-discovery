"""Positional warm-intro slots.

Each contact has a fixed number of slots (Contact 1, Contact 2). Position matters: the
operator arranges them, so a run only fills BLANK slots and never moves or overwrites a
filled one. An interior hole stays a hole (`{}`) so Contact 2 is never promoted into
Contact 1; only trailing blanks are trimmed.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Set

MAX_SLOTS = 2  # production value: slots per contact

Slot = Dict[str, Any]


def is_blank(slot: Slot) -> bool:
    """A slot is blank when it holds no profile URL."""
    return not (slot or {}).get("profile_url")


def normalise(slots: Iterable[Slot], max_slots: int = MAX_SLOTS) -> List[Slot]:
    """Pad or cut to exactly `max_slots` positions."""
    out = [dict(s or {}) for s in list(slots or [])[:max_slots]]
    return out + [{} for _ in range(max_slots - len(out))]


def blank_count(slots: Iterable[Slot], max_slots: int = MAX_SLOTS) -> int:
    """How many slots a run should try to fill. Also the early-exit target."""
    return sum(1 for s in normalise(slots, max_slots) if is_blank(s))


def taken_urls(slots: Iterable[Slot], contact_url: str) -> Set[str]:
    """People who must not be proposed again: already picked, or the contact themself."""
    urls = {(s or {}).get("profile_url", "") for s in slots or []}
    urls.add(contact_url)
    return {u for u in urls if u}


def fill_slots(
    slots: Iterable[Slot], picks: Iterable[Slot], max_slots: int = MAX_SLOTS
) -> List[Slot]:
    """Place picks into blank slots, in order. Filled slots are returned unchanged."""
    out = normalise(slots, max_slots)
    queue = list(picks)
    for i, slot in enumerate(out):
        if is_blank(slot) and queue:
            out[i] = dict(queue.pop(0))
    while out and is_blank(out[-1]):
        out.pop()
    return [s if not is_blank(s) else {} for s in out]
