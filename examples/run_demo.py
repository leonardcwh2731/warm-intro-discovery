"""End-to-end demo on synthetic fixtures. No API keys needed.

Uses the mock Prospeo, RapidAPI LinkedIn and Claude adapters (fixture JSON).

1. Run each playbook on its own, against empty slots, and show the picks + provenance.
2. Show slots stacking: one playbook fills slot 1, a second fills only the blank slot 2.
3. Read four email threads and turn proven referrals into a ledger.

Run: python examples/run_demo.py
"""

from __future__ import annotations

import json
import textwrap
from datetime import date
from pathlib import Path

from warm_intros import EX_COLLEAGUE, POST_ENGAGEMENT, RECOMMENDATION, Context, Store, detect
from warm_intros.llm import MockLLM
from warm_intros.models import ClientProfile
from warm_intros.playbooks import PLAYBOOK_LABELS, run_playbook
from warm_intros.providers import CallMeter, MockPeopleSearch, MockProfileSource
from warm_intros.targeting import Targeting

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "sample"


def load(name: str):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def make_context() -> Context:
    meter = CallMeter()
    return Context(
        profiles=MockProfileSource(DATA, meter),
        people=MockPeopleSearch(DATA, meter),
        client=ClientProfile.from_dict(load("client_profile.json")),
        targeting=Targeting.load(ROOT / "examples" / "targeting" / "brand_side_client.json"),
        today=date.fromisoformat(load("meta.json")["as_of"]),
        meter=meter,
    )


def show_slots(slots) -> None:
    for i, s in enumerate(slots, 1):
        if not s:
            print(f"  Contact {i}: (blank)")
            continue
        path = s["path"] + (f" + {s['path2']}" if s.get("path2") else "")
        print(f"  Contact {i}: {s['name']}, {s['role']} at {s['company']}")
        print(f"             path: {path}   playbook: {s['playbook']}   icp: {s['icp']}")
        for line in textwrap.wrap(s["notes"], 76):
            print(f"             {line}")


def show_report(rep) -> None:
    rejected = ", ".join(f"{k} {v}" for k, v in sorted(rep.rejected.items())) or "none"
    print(f"  seen {rep.candidates_seen} candidate(s); rejected: {rejected}")
    if rep.employer_used:
        print(f"  location filter: {rep.location}")
        print(f"  employers searched: {'; '.join(rep.employer_used)}")
        print(f"  passes run: {'; '.join(rep.passes_run)}; "
              f"recovered by title screen: {rep.title_screened}")
    print(f"  spend: {rep.calls}")
    if rep.note:
        print(f"  note: {rep.note}")


def main() -> None:
    contact_url = load("meta.json")["contact_url"]
    contact = make_context().profiles.get_profile(contact_url)
    print(f"Contact: {contact.name}, {contact.current.title} at {contact.current.company}")
    print("Client:  brand-side agency client, a fictional archetype (agencies are anti-ICP)\n")

    print("=" * 78)
    print("1. Each playbook on its own (empty slots)")
    print("=" * 78)
    for pb in (EX_COLLEAGUE, RECOMMENDATION, POST_ENGAGEMENT):
        slots, rep = run_playbook(make_context(), pb, contact_url, [])
        print(f"\n[{PLAYBOOK_LABELS[pb]}]")
        show_slots(slots)
        show_report(rep)

    print("\n" + "=" * 78)
    print("2. Stacking playbooks on one contact's slots")
    print("=" * 78)
    store = Store()
    ctx = make_context()
    slots, _ = run_playbook(ctx, RECOMMENDATION, contact_url, [{}, {}], max_slots=2)
    slots = [slots[0], {}]  # operator keeps Contact 1, clears Contact 2
    store.save_slots(contact_url, slots)
    print("\nAfter Recommendation, operator kept Contact 1 and cleared Contact 2:")
    show_slots(store.load_slots(contact_url))
    slots, rep = run_playbook(ctx, EX_COLLEAGUE, contact_url, store.load_slots(contact_url))
    store.save_slots(contact_url, slots)
    print("\nThen Ex-colleague fills only the blank slot:")
    show_slots(store.load_slots(contact_url))
    slots, rep = run_playbook(ctx, POST_ENGAGEMENT, contact_url, store.load_slots(contact_url))
    print(f"\nThen Post engagement: {rep.note}")

    print("\n" + "=" * 78)
    print("3. Referral discovery from email threads")
    print("=" * 78)
    client = load("client.json")
    llm = MockLLM(load("llm_responses.json"))
    for tid, t in load("threads.json").items():
        drops: list = []
        refs = detect(t["messages"], t["referrer"], client, llm, thread_id=tid, drops=drops)
        proposed = len(load("llm_responses.json").get(tid, {}).get("referrals", []))
        store.record_referrals(client["email"], t["referrer"]["id"],
                               t["referrer"]["full_name"], refs)
        kept = ", ".join(f"{r.name} ({r.kind})" for r in refs) or "none"
        print(f"Thread {tid} from {t['referrer']['full_name']}: "
              f"model proposed {proposed}, proven {len(refs)} -> {kept}")
        for who, why in drops:
            print(f"  dropped {who}: {why}")
    print(f"\nReferrals counted: {store.referral_count(client['email'])} distinct people")
    for row in store.referrals_section(client["email"]):
        by = "; ".join(f"{b['referrer_name']} on {b['on']} ({b['kind']})"
                       for b in row["referred_by"])
        print(f"  {row['name']}  <- referred by {by}")


if __name__ == "__main__":
    main()
