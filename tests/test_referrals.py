from __future__ import annotations

import json

from warm_intros.llm import MockLLM, last_json_object
from warm_intros.referrals import (
    Referral,
    classify_kind,
    detect,
    evidence_in,
    is_logistics_only,
    validate,
)
from warm_intros.store import REJECTED, Store

CLIENT = {"name": "Client", "email": "owner@northwind.example.com"}
REFERRER = {"id": "r1", "full_name": "Ada Brook", "company": "Harbor Studios",
            "emails": ["ada@harbor.example.com"]}
BODY = ("Great to hear from you! Looping in my colleague Sam Lee, who runs brand partnerships. "
        "I've also copied Kim Day, my executive assistant, who can find some time next week.")
MSGS = [
    {"id": "m0", "sent_on": "2026-10-01", "from": "owner@northwind.example.com",
     "to": "ada@harbor.example.com", "cc": "", "body": "Hi Ada, long time."},
    {"id": "m1", "sent_on": "2026-10-02", "from": "Ada Brook <ada@harbor.example.com>",
     "to": "owner@northwind.example.com",
     "cc": "sam.lee@harbor.example.com, kim.day@harbor.example.com", "body": BODY},
]


def item(**kw):
    base = {"name": "Sam Lee", "email": "sam.lee@harbor.example.com", "job_title": "",
            "company": "", "message_index": 1, "role": "opportunity",
            "evidence": "Looping in my colleague Sam Lee, who runs brand partnerships."}
    base.update(kw)
    return base


def test_verbatim_quote_is_accepted_and_paraphrase_is_rejected():
    assert evidence_in("Looping in my colleague Sam Lee, who runs brand partnerships.", BODY)
    assert not evidence_in("Sam Lee controls our whole video budget.", BODY)


def test_quote_may_join_two_sentences_of_the_same_message():
    joined = ("Looping in my colleague Sam Lee, who runs brand partnerships. "
              "I've also copied Kim Day, my executive assistant")
    assert evidence_in(joined, BODY)


def test_executive_assistant_is_not_a_referral_even_if_the_model_says_so():
    drops = []
    ea = item(name="Kim Day", email="kim.day@harbor.example.com",
              job_title="Executive Assistant",
              evidence="I've also copied Kim Day, my executive assistant, who can find some "
                       "time next week.")
    assert validate([ea], MSGS, REFERRER, CLIENT, drops) == []
    assert "logistics" in drops[0][1]


def test_logistics_rules():
    assert is_logistics_only("Executive Assistant", "")
    assert is_logistics_only("", "cc'ing Jo who can find some time for us")
    assert not is_logistics_only("", "Jo can find some time; she owns the campaign budget")
    assert not is_logistics_only("VP Marketing", "she can find some time")


def test_internal_vs_external_is_decided_by_domain(monkeypatch):
    assert classify_kind("sam@harbor.example.com", "", REFERRER) == "internal"
    assert classify_kind("pat@orchard.example.com", "", REFERRER) == "external"
    # A shared free-mail domain never makes two people colleagues.
    monkeypatch.setattr("warm_intros.referrals.FREE_MAIL", frozenset({"webmail.example.com"}))
    free_ref = {**REFERRER, "emails": ["ada@webmail.example.com"], "company": ""}
    assert classify_kind("pat@webmail.example.com", "", free_ref) == "external"


def test_invented_address_and_title_are_blanked():
    out = validate([item(email="sam@invented.example.com", job_title="Chief Brand Officer")],
                   MSGS, REFERRER, CLIENT)
    assert out[0].email == "" and out[0].job_title == ""
    assert out[0].referred_key == "name:sam lee"


def test_message_not_sent_by_referrer_is_refused():
    drops = []
    assert validate([item(message_index=0, evidence="Hi Ada, long time.")],
                    MSGS, REFERRER, CLIENT, drops) == []


def test_referrer_and_client_side_people_are_refused():
    me = item(name="Ada Brook", email="ada@harbor.example.com")
    client_side = item(name="Sam Lee", email="owner@northwind.example.com")
    assert validate([me, client_side], MSGS, REFERRER, CLIENT) == []


def test_no_model_call_when_nothing_looks_like_a_referral():
    class Boom:
        def complete(self, *a, **k):
            raise AssertionError("model should not be called")
    quiet = [{**MSGS[1], "cc": "", "body": "Congrats on the award."}]
    assert detect(quiet, REFERRER, CLIENT, Boom()) == []


def test_detect_end_to_end_with_mock_llm():
    llm = MockLLM({"t": {"referrals": [item()]}})
    refs = detect(MSGS, REFERRER, CLIENT, llm, thread_id="t")
    assert [(r.name, r.kind) for r in refs] == [("Sam Lee", "internal")]


def test_last_json_object_wins_after_a_reconsideration():
    reply = ('{"referrals": [{"name": "A"}]} Wait, let me reconsider. '
             '{"referrals": [{"name": "B", "x": {"y": 1}}]}')
    assert last_json_object(reply)["referrals"][0]["name"] == "B"
    assert json.loads(json.dumps(last_json_object("no json"))) == {}


def ref(key: str, on: str) -> Referral:
    return Referral(key, "Pat Ng", key, "", "Orchard", "external", "q", "m", on)


def test_referred_person_counted_once_and_credited_not_the_referrer():
    s = Store()
    s.record_referrals("c", "r1", "Ada Brook", [ref("pat@orchard.example.com", "2026-10-14")])
    s.record_referrals("c", "r2", "Bo Chan", [ref("pat@orchard.example.com", "2026-10-21")])
    assert s.referral_count("c") == 1
    section = s.referrals_section("c")
    assert [r["name"] for r in section] == ["Pat Ng"]
    assert [b["referrer_name"] for b in section[0]["referred_by"]] == ["Ada Brook", "Bo Chan"]


def test_ruled_out_referral_is_never_revived():
    s = Store()
    s.record_referrals("c", "r1", "Ada", [ref("pat@orchard.example.com", "2026-10-14")])
    s.set_status("c", "pat@orchard.example.com", REJECTED)
    s.record_referrals("c", "r1", "Ada", [ref("pat@orchard.example.com", "2026-10-14")])
    assert s.referral_count("c") == 0


def test_slots_round_trip_keeps_holes_and_provenance():
    s = Store()
    slots = [{}, {"profile_url": "u/a", "playbook": "ex_colleague"}]
    s.save_slots("u/contact", slots)
    assert s.load_slots("u/contact") == slots
