from __future__ import annotations

from conftest import TODAY, person, role

from warm_intros.playbooks import (
    COMBINED,
    EX_COLLEAGUE,
    POST_ENGAGEMENT,
    RECOMMENDATION,
    RunReport,
    employer_order,
    network_playbook,
    rank_by_overlap,
    resolve_playbook,
    run_playbook,
)
from warm_intros.providers import PersonHit
from warm_intros.sources import engagement_people, rank_candidates


def test_employer_order_current_first_then_past_newest_first():
    contact = person(
        "Dana",
        role("Old", "co_old", "2010-01", "2012-01"),
        role("Harbor", "co_h", "2022-06", title="Advisor"),
        role("Harbor", "co_h", "2021-03", title="Producer"),
        role("Mid", "co_mid", "2013-01", "2020-12"),
        role("Intern Co", "co_i", "2009-06", "2009-08", title="Production Intern"),
        role("No Page", "", "2012-02", "2012-12", page=False),
    )
    order = employer_order(contact)
    assert [p.company for p in order] == ["Harbor", "Mid", "Old"]
    assert order[0].start == "2021-03"  # concurrent titles collapse to the earliest start


def test_ex_colleague_ranks_proven_first_and_longer_first():
    pos = role("Harbor", "co_h", "2021-03")
    short = PersonHit("u/short", "Short", job_history=[
        {"company_id": "co_h", "start_year": 2023, "start_month": 1, "end_year": 2023}])
    long_ = PersonHit("u/long", "Long", job_history=[
        {"company_id": "co_h", "start_year": 2019, "end_year": 2024}])
    unproven = PersonHit("u/none", "None", job_history=[{"company_id": "co_h"}])
    out = rank_by_overlap([unproven, short, long_], pos, "co_h", TODAY)
    assert [h.name for h in out] == ["Long", "Short", "None"]


def test_unproven_overlap_is_kept_not_dropped():
    pos = role("Harbor", "co_h", "2021-03")
    unproven = PersonHit("u/none", "None", job_history=[{"company_id": "co_h"}])
    assert len(rank_by_overlap([unproven], pos, "co_h", TODAY)) == 1


def test_overlap_matches_on_exact_company_id_not_name():
    pos = role("Harbor", "co_h", "2021-03")
    other = PersonHit("u/x", "X", job_history=[
        {"company_id": "co_other", "start_year": 2021, "end_year": 2024}])
    proven = PersonHit("u/y", "Y", job_history=[
        {"company_id": "co_h", "start_year": 2022, "end_year": 2022}])
    assert [h.name for h in rank_by_overlap([other, proven], pos, "co_h", TODAY)] == ["Y", "X"]


def test_ex_colleague_two_stage_search_and_exclude_words(ctx, contact_url):
    slots, rep = run_playbook(ctx, EX_COLLEAGUE, contact_url, [])
    assert rep.title_screened == 1  # recovered by the local title screen
    titles = [s["role"] for s in slots]
    assert "Head of Brand Partnerships" in titles
    assert all("Operations" not in t for t in titles)
    assert rep.rejected["same_company"] == 1
    assert rep.employer_used[0].endswith("(current)")


def test_every_pick_carries_its_playbook(ctx, contact_url):
    for pb in (EX_COLLEAGUE, RECOMMENDATION, POST_ENGAGEMENT):
        slots, _ = run_playbook(ctx, pb, contact_url, [])
        assert slots and all(s["playbook"] == pb for s in slots)


def test_unknown_playbook_falls_back_to_combined_sweep(ctx, contact_url):
    assert resolve_playbook("typo") == COMBINED
    slots, rep = run_playbook(ctx, "typo", contact_url, [])
    assert rep.playbook == COMBINED and slots


def test_full_slots_spend_nothing(ctx, contact_url):
    full = [{"profile_url": "u/a"}, {"profile_url": "u/b"}]
    slots, rep = run_playbook(ctx, RECOMMENDATION, contact_url, full)
    assert slots == full and rep.added == 0
    assert ctx.meter.calls.get("recommendations", 0) == 0


def test_already_picked_people_are_excluded(ctx, contact_url):
    first, _ = run_playbook(ctx, RECOMMENDATION, contact_url, [])
    kept = [first[0], {}]
    second, _ = run_playbook(ctx, POST_ENGAGEMENT, contact_url, kept)
    assert second[0] == first[0]
    assert second[1]["profile_url"] != first[0]["profile_url"]


def test_recent_posts_skip_reposts_old_posts_and_cap(ctx, contact_url):
    people = engagement_people(ctx.profiles, contact_url, TODAY)
    names = {p["name"] for p in people}
    assert ctx.meter.calls["comments"] == 10  # only the 10 newest recent posts
    for fixture_post in ("post_03", "post_04", "post_13"):  # repost, too old, past the cap
        for c in ctx.profiles._comments[fixture_post]:
            assert c["name"] not in names


def test_corroboration_bonus_and_contact_never_proposed():
    people = [
        {"profile_url": "u/a", "name": "A", "source": "post_engagement"},
        {"profile_url": "u/a", "name": "A", "source": "recommendation_given"},
        {"profile_url": "u/b", "name": "B", "source": "recommendation_received"},
        {"profile_url": "u/me", "name": "Me", "source": "post_engagement"},
    ]
    out = rank_candidates(people, "u/me")
    assert [c.profile_url for c in out] == ["u/a", "u/b"]
    assert out[0].source == "recommendation_given" and out[0].rank == 90 + 15


def test_batches_stop_early_once_enough_qualify(ctx, monkeypatch):
    contact = person("Dana", role("Harbor", "co_h", "2021-03"))
    fit = person("Fit", role("Shop", "co_s", "2020-01", title="Marketing Director"),
                 industry="Food & Beverage")
    many = [{"profile_url": f"u/{i}", "name": f"P{i}", "source": "post_engagement"}
            for i in range(25)]
    monkeypatch.setattr("warm_intros.playbooks.engagement_people", lambda *a: many)
    calls = []

    def fake_profile(url):
        calls.append(url)
        return fit
    monkeypatch.setattr(ctx.profiles, "get_profile", fake_profile)
    rep = RunReport(POST_ENGAGEMENT, POST_ENGAGEMENT, 2)
    picks = network_playbook(ctx, contact, POST_ENGAGEMENT, 2, set(), rep)
    assert len(calls) == 10  # one batch, then the early exit
    assert len(picks) == 10
