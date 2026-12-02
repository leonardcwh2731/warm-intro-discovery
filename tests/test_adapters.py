"""Real adapters, exercised through injected transports. No network in tests."""

from __future__ import annotations

from warm_intros.adapters.prospeo import ProspeoPeopleSearch, build_search_body, parse_hit
from warm_intros.adapters.rapidapi_linkedin import RapidAPILinkedIn
from warm_intros.providers import SearchFilters, accept_location


def test_search_body_matches_the_provider_filter_shapes():
    body = build_search_body(SearchFilters(
        past_company_id="c1", seniorities=["Vice President", "Intern"], departments=["Marketing"],
        title_stems=["brand"], exclude_company_types=["Agency"], headcount_ranges=["201-500"],
        location="Portland, Oregon, United States"))
    f = body["filters"]
    assert f["person_past_company"] == {"company_oids": ["c1"], "combine_with_current": "OR"}
    assert f["person_seniority"] == {"include": ["Vice President"]}  # Intern always dropped
    assert f["person_department"] == {"include": ["Marketing"]}
    assert f["person_job_title"]["match_mode"] == "CONTAINS"
    assert f["company_headcount_range"] == ["201-500"]  # flat array
    assert f["company_type"] == {"subtypes": {"exclude": ["Agency"]}}
    assert "include" not in f["company_type"]["subtypes"]  # empty include is omitted


def test_no_seniority_include_means_entry_and_intern_are_excluded():
    f = build_search_body(SearchFilters(past_company_id="c1"))["filters"]
    assert f["person_seniority"] == {"exclude": ["Entry", "Intern"]}
    assert "person_department" not in f


def test_enrich_company_reads_record_under_company_and_sends_data_wrapper():
    sent = {}

    def transport(path, body):
        sent[path] = body
        return {"error": False, "free_enrichment": False,
                "company": {"company_id": "cid_9", "name": "Acme Studio"}}
    ps = ProspeoPeopleSearch(transport=transport)
    assert ps.resolve_company("u/company/acme") == {"company_id": "cid_9", "name": "Acme Studio"}
    assert sent["/enrich-company"] == {"data": {"company_linkedin_url": "u/company/acme"}}
    assert ps.meter.calls["company_lookup"] == 1


def test_no_match_is_not_billed():
    ps = ProspeoPeopleSearch(transport=lambda p, b: {"error": True, "error_code": "NO_MATCH"})
    assert ps.resolve_company("u/company/none") is None
    assert ps.meter.total == 0


def test_current_job_title_is_read_first():
    hit = parse_hit({"person": {"full_name": "A B", "job_title": None,
                                "current_job_title": "Head of Brand"}, "company": {}})
    assert hit.current_title == "Head of Brand"


def test_location_suggestion_needs_a_shared_place_word():
    sugg = {"Greater Portland Area": ["Portsmouth, New Hampshire, United States",
                                      "Portland, Oregon, United States"],
            "Atlantis": ["Atlanta, Georgia, United States"]}
    look = lambda q: sugg.get(q, [])  # noqa: E731
    assert accept_location(["Greater Portland Area"], look) == "Portland, Oregon, United States"
    assert accept_location(["Atlantis"], look) == ""  # fuzzy wrong place -> no filter


def test_rapidapi_recommendations_and_commenters_parse():
    def transport(path, params):
        if path == "/get-received-recommendations":
            return [{"recommender": {"firstName": "A", "lastName": "B", "url": "u/in/ab"}}]
        if path == "/get-given-recommendations":
            return []
        return {"comments": [{"author": {"firstName": "C", "lastName": "D",
                                         "username": "cd", "title": "Brand Lead"}}]}
    src = RapidAPILinkedIn(transport=transport)
    recs = src.recommendations("https://network.example.com/in/me")
    assert recs["received"][0]["name"] == "A B" and recs["given"] == []
    assert src.post_commenters("123")[0]["headline"] == "Brand Lead"
