from __future__ import annotations

from datetime import date

from warm_intros.overlap import intersect, month_index, parse_ym, window

TODAY = date(2026, 11, 30)


def w(start: str, end: str = ""):
    return window(parse_ym(start), parse_ym(end), open_ended=not end, today=TODAY)


def test_open_ended_role_runs_to_today():
    o = intersect(w("2025-01"), w("2026-06", "2026-08"))
    assert o.proven and (o.start_year, o.end_year) == (2026, 2026)


def test_missing_month_widens_the_window():
    # Start with no month counts from January; end with no month counts to December.
    assert month_index(2018, 0, default_month=1) == 2018 * 12 + 1
    assert month_index(2021, 0, default_month=12) == 2021 * 12 + 12
    o = intersect(w("2018", "2021"), w("2021-11", "2023-01"))
    assert o.proven


def test_unknown_year_is_unproven_not_assumed():
    assert not intersect(w(""), w("2020-01", "2022-01")).proven
    assert not intersect(None, w("2020-01")).proven


def test_disjoint_windows_do_not_overlap():
    assert not intersect(w("2015-01", "2018-12"), w("2019-01", "2020-12")).proven


def test_span_label_and_years():
    o = intersect(w("2016-01", "2021-02"), w("2015-06", "2019-12"))
    assert o.span_label() == "2016-2019"
    assert o.years == 4
