from __future__ import annotations

from conftest import TODAY, person, role

from warm_intros.judging import classify_relationship, judge, write_note

CONTACT = person(
    "Dana",
    role("Harbor", "co_h", "2021-03", title="Producer"),
    role("Copper", "co_c", "2016-01", "2021-02", title="Producer"),
)


def test_current_colleague_is_rejected(client_profile):
    cand = person("Lee", role("Harbor", "co_h", "2024-05"))
    assert judge(CONTACT, cand, "post_engagement", client_profile, TODAY).rejected == "same_company"


def test_no_company_page_is_rejected(client_profile):
    cand = person("Lee", role("Stealth", "", "2025-01", page=False))
    assert judge(CONTACT, cand, "post_engagement", client_profile, TODAY).rejected == (
        "no_company_page"
    )


def test_freelance_is_rejected_but_unknown_employment_type_is_kept(client_profile):
    free = person("Lee", role("Kestrel", "co_k", "2023-01", emp="Freelance"))
    unknown = person("Kim", role("Kestrel", "co_k", "2023-01", emp=""))
    assert judge(CONTACT, free, "post_engagement", client_profile, TODAY).rejected == "not_a_seat"
    assert judge(CONTACT, unknown, "post_engagement", client_profile, TODAY).kept


def test_anti_icp_company_type_is_rejected(client_profile):
    cand = person("Lee", role("Lattice", "co_l", "2019-01"), company_type="Agency")
    assert judge(CONTACT, cand, "post_engagement", client_profile, TODAY).rejected == "anti_icp"


def test_icp_miss_ranks_down_but_is_kept(client_profile):
    fit = person("Fit", role("Meadow", "co_m", "2020-01", title="Head of Marketing"))
    miss = person("Miss", role("Ridge", "co_r", "2020-01", title="Analyst"),
                  industry="Logistics")
    j_fit = judge(CONTACT, fit, "post_engagement", client_profile, TODAY)
    j_miss = judge(CONTACT, miss, "post_engagement", client_profile, TODAY)
    assert j_miss.kept and j_fit.score > j_miss.score
    assert j_fit.icp.icp and not j_miss.icp.icp


def test_employment_tie_outranks_source_and_source_becomes_path2():
    cand = person("Ex", role("Orchard", "co_o", "2020-01"),
                  role("Copper", "co_c", "2015-06", "2019-12"))
    rel = classify_relationship(CONTACT, cand, "recommendation_received", TODAY)
    assert rel.path == "ex_colleague"
    assert rel.path2 == "recommendation_received"
    assert rel.crossed_paths


def test_same_person_is_judged_identically_by_every_playbook(client_profile):
    cand = person("Ex", role("Orchard", "co_o", "2020-01"),
                  role("Copper", "co_c", "2015-06", "2019-12"))
    verdicts = {
        src: judge(CONTACT, cand, src, client_profile, TODAY)
        for src in ("people_search", "recommendation_given", "post_engagement")
    }
    assert {v.rejected for v in verdicts.values()} == {""}
    assert len({v.icp.bonus for v in verdicts.values()}) == 1
    assert len({v.relationship.path for v in verdicts.values()}) == 1
    assert len({v.relationship.overlap for v in verdicts.values()}) == 1


def test_note_claims_worked_with_only_when_overlap_is_proven():
    proven = person("P", role("Orchard", "co_o", "2020-01"),
                    role("Copper", "co_c", "2015-06", "2019-12"))
    before = person("U", role("Kestrel", "co_k", "2018-02"),
                    role("Copper", "co_c", "2010-05", "2014-11"))
    n1 = write_note(CONTACT, proven, classify_relationship(CONTACT, proven, "x", TODAY), "Test")
    n2 = write_note(CONTACT, before, classify_relationship(CONTACT, before, "x", TODAY), "Test")
    assert n1.startswith("Worked with Dana at Copper (2016-2019).")
    assert n2.startswith("Also worked at Copper; Dana was there 2016-2021.")
    assert "Worked with" not in n2
