"""Tenure overlap: did two people hold roles at the same company at the same time?

Two rules keep this honest:

* An open-ended role (no end date) runs to *today*. "Still there" is a fact about the
  window, not a gap in it.
* A missing month widens the window: a start with no month counts from January, an end
  with no month counts to December. Narrowing on a month nobody told us would invent a
  rejection out of missing data.

When either side has no year at all the overlap is *unproven*, never assumed.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Iterable, Optional, Tuple

Month = int  # absolute month index: year * 12 + month


def month_index(year: Optional[int], month: Optional[int], *, default_month: int) -> Month:
    """Turn a year and optional month into an absolute month index; 0 when the year is unknown."""
    y = int(year or 0)
    if not y:
        return 0
    m = int(month or 0) or default_month
    return y * 12 + max(1, min(12, m))


def parse_ym(text: str) -> Tuple[int, int]:
    """Parse 'YYYY-MM' or 'YYYY' into (year, month); (0, 0) when absent."""
    s = (text or "").strip()
    year = int(s[:4]) if len(s) >= 4 and s[:4].isdigit() else 0
    month = int(s[5:7]) if len(s) >= 7 and s[5:7].isdigit() else 0
    return year, month


def window(
    start: Tuple[int, int], end: Tuple[int, int], *, open_ended: bool, today: date
) -> Optional[Tuple[Month, Month]]:
    """A (start, end) month window, or None when the start year is unknown.

    `open_ended` means the role has no end date, so it runs to `today`.
    """
    lo = month_index(start[0], start[1], default_month=1)
    if not lo:
        return None
    if open_ended:
        hi = today.year * 12 + today.month
    else:
        hi = month_index(end[0], end[1], default_month=12)
        if not hi:
            return None
    return lo, hi


@dataclass(frozen=True)
class Overlap:
    """Result of an overlap check. Years are filled only when `proven`."""

    proven: bool
    start_year: int = 0
    end_year: int = 0

    @property
    def years(self) -> int:
        """Length of the proven overlap in whole years (inclusive), 0 when unproven."""
        return self.end_year - self.start_year + 1 if self.proven else 0

    def span_label(self) -> str:
        """'2019-2022', '2021', or '' when unproven."""
        if not self.proven:
            return ""
        if self.start_year == self.end_year:
            return str(self.start_year)
        return f"{self.start_year}-{self.end_year}"


def intersect(
    a: Optional[Tuple[Month, Month]], b: Optional[Tuple[Month, Month]]
) -> Overlap:
    """Intersect two windows. Unknown on either side means unproven."""
    if not a or not b:
        return Overlap(False)
    lo, hi = max(a[0], b[0]), min(a[1], b[1])
    if lo > hi:
        return Overlap(False)
    return Overlap(True, (lo - 1) // 12, (hi - 1) // 12)


def best_overlap(
    contact_window: Optional[Tuple[Month, Month]],
    candidate_windows: Iterable[Optional[Tuple[Month, Month]]],
) -> Overlap:
    """The longest proven overlap between one contact window and several candidate stints."""
    best = Overlap(False)
    for w in candidate_windows:
        o = intersect(contact_window, w)
        if o.proven and o.years > best.years:
            best = o
    return best
