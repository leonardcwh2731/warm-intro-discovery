"""Regenerate the synthetic fixtures in data/sample/.

Every person name comes from Faker with a fixed seed; every company is invented; every
address is under example.com. The *structure* is hand-designed so each rule in the
playbooks has a case to show: proven and unproven overlaps, a widened missing month, a
current colleague, a freelancer, an anti-ICP agency, a repost, an old post, a stage-2
title-screen recovery, an excluded title word, an intern, and an executive assistant
looped in only to schedule.

Run: python scripts/make_sample_data.py
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

from faker import Faker

SEED = 2731
AS_OF = "2026-11-30"
OUT = Path(__file__).resolve().parents[1] / "data" / "sample"

fake = Faker("en_US")
Faker.seed(SEED)

COMPANIES = {
    "harbor": ("co_1001", "Harbor & Pine Studios", "Media Production", "Media/Publisher", 180),
    "copper": ("co_1002", "Copperline Media", "Media Production", "Media/Publisher", 90),
    "salt": ("co_1003", "Saltmarsh Creative", "Advertising", "Agency", 40),
    "orchard": ("co_2001", "Orchard Lane Foods", "Food & Beverage", "Food & Beverage", 2400),
    "kestrel": ("co_2002", "Kestrel Outdoor", "Retail", "Retail", 650),
    "lattice": ("co_2003", "Lattice Agency", "Advertising", "Agency", 120),
    "meadow": ("co_2004", "Meadowbrook Retail", "Retail", "Retail", 900),
    "ridge": ("co_2005", "Ridgeview Logistics", "Logistics", "Logistics", 300),
    "summit": ("co_2006", "Summit Beverage Co", "Food & Beverage", "Food & Beverage", 1200),
    "pinecrest": ("co_2007", "Pinecrest Home", "Retail", "Retail", 700),
    "northgate": ("co_2008", "Northgate Grocers", "Retail", "Retail", 5000),
    "willow": ("co_2009", "Willowmere Snacks", "Food & Beverage", "Food & Beverage", 400),
}
NETWORK = "https://network.example.com"
BUCKETS = ((10, "1-10"), (20, "11-20"), (50, "21-50"), (100, "51-100"), (200, "101-200"),
           (500, "201-500"), (1000, "501-1000"), (2000, "1001-2000"), (5000, "2001-5000"),
           (10000, "5001-10000"))
CONTACT_CITY = "Greater Portland Area"
PEOPLE_LOCATION = "Portland, Oregon, United States"


def bucket(staff: int) -> str:
    """Staff count -> the people-search headcount bucket."""
    for top, label in BUCKETS:
        if staff <= top:
            return label
    return "10000+"


def page(key: str) -> str:
    return f"{NETWORK}/company/{COMPANIES[key][1].lower().replace(' & ', '-').replace(' ', '-')}"


def person_url(name: str) -> str:
    return f"{NETWORK}/in/{name.lower().replace(' ', '-')}-{fake.hexify('^^^^')}"


def pos(key: str, title: str, start: str, end: str = "", emp: str = "Full-time",
        with_page: bool = True, company_name: Optional[str] = None) -> Dict[str, str]:
    cid, name, *_ = COMPANIES.get(key, ("", company_name or key, "", "", 0))
    return {"company": company_name or name, "company_id": cid if with_page else "",
            "company_page": page(key) if with_page else "", "title": title,
            "start": start, "end": end, "employment_type": emp}


def profile(name: str, now_key: str, positions: List[Dict[str, str]],
            url: Optional[str] = None) -> Dict[str, Any]:
    _, _, industry, ctype, _ = COMPANIES.get(now_key, ("", "", "", "", 0))
    return {"profile_url": url or person_url(name), "name": name,
            "headline": positions[0]["title"] if positions else "",
            "industry": industry, "company_type": ctype, "positions": positions}


def stint(key: str, sy: int, sm: int = 0, ey: int = 0, em: int = 0) -> Dict[str, int]:
    out: Dict[str, Any] = {"company_id": COMPANIES[key][0], "start_year": sy}
    if sm:
        out["start_month"] = sm
    if ey:
        out["end_year"] = ey
    if em:
        out["end_month"] = em
    return out


def unique_names(count: int) -> List[str]:
    """Plain 'First Last' names, unique by first and last name."""
    out: List[str] = []
    firsts, lasts = set(), set()
    while len(out) < count:
        first, last = fake.first_name(), fake.last_name()
        if first in firsts or last in lasts:
            continue
        firsts.add(first)
        lasts.add(last)
        out.append(f"{first} {last}")
    return out


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    n = unique_names(26)

    # The contact we want introductions through.
    contact = profile(n[0], "harbor", [
        pos("harbor", "Senior Producer", "2021-03"),
        pos("harbor", "Advisory Board Member", "2022-06"),
        pos("copper", "Producer", "2016-01", "2021-02"),
        pos("salt", "Production Intern", "2014-06", "2014-09", "Internship"),
        pos("bluefern", "Coordinator", "2014-10", "2015-12", with_page=False,
            company_name="Blue Fern Agency"),
    ])
    contact.update(city=CONTACT_CITY, state="Oregon", country="United States")
    profiles = [contact]

    def add(name: str, now_key: str, positions: List[Dict[str, str]]) -> Dict[str, Any]:
        p = profile(name, now_key, positions)
        profiles.append(p)
        return {"profile_url": p["profile_url"], "name": name, "headline": p["headline"]}

    # Recommendation playbook cases.
    r1 = add(n[1], "orchard", [pos("orchard", "Brand Director", "2020-01"),
                               pos("copper", "Account Lead", "2015-06", "2019-12")])
    r2 = add(n[2], "harbor", [pos("harbor", "Head of Post-Production", "2019-05")])
    r3 = add(n[3], "kestrel", [pos("kestrel", "Freelance Brand Consultant", "2023-01",
                                   emp="Freelance")])
    r4 = add(n[4], "kestrel", [pos("kestrel", "Marketing Manager", "2018-02"),
                               pos("copper", "Junior Editor", "2010-05", "2014-11")])
    recommendations = {contact["profile_url"]: {"received": [r1, r3], "given": [r2, r4]}}

    # Post engagement cases.
    e1 = add(n[5], "lattice", [pos("lattice", "Creative Director", "2019-09")])
    e2 = add(n[6], "meadow", [pos("meadow", "Head of Content", "2022-04")])
    e3 = add(n[7], "ridge", [pos("ridge", "Operations Analyst", "2021-08")])
    e4 = add(n[8], "stealth", [pos("stealth", "Founder", "2025-01", with_page=False,
                                   company_name="Stealth Startup")])
    x1 = add(n[9], "meadow", [pos("meadow", "Brand Manager", "2020-01")])
    x2 = add(n[10], "summit", [pos("summit", "Marketing Director", "2017-01")])
    x3 = add(n[11], "pinecrest", [pos("pinecrest", "Brand Lead", "2019-01")])

    posts, comments = [], {}
    days_ago = [10, 40, 20, 120, 5, 15, 25, 33, 47, 55, 61, 70, 84]
    as_of = date.fromisoformat(AS_OF)
    for i, d in enumerate(days_ago):
        pid = f"post_{i + 1:02d}"
        posts.append({"post_id": pid, "posted_on": (as_of - timedelta(days=d)).isoformat(),
                      "is_repost": pid == "post_03"})
        comments[pid] = []
    comments["post_01"] = [r1, e1, e2]
    comments["post_02"] = [e3, e4]
    comments["post_03"] = [x1]       # a repost: not the contact's audience
    comments["post_04"] = [x2]       # older than the look-back window
    comments["post_13"] = [x3]       # 11th-newest post: beyond the post cap
    comments["post_05"] = [{"profile_url": contact["profile_url"], "name": contact["name"],
                            "headline": ""}]  # the contact replying on their own post

    # Ex-colleague people search. Profiles mirror the job histories.
    people: List[Dict[str, Any]] = []

    def hit(name: str, now_key: str, title: str, seniority: str, depts: List[str],
            history: List[Dict[str, int]], positions: List[Dict[str, str]]) -> None:
        a = add(name, now_key, positions)
        _, cname, _, ctype, staff = COMPANIES[now_key]
        people.append({"profile_url": a["profile_url"], "name": name, "current_title": title,
                       "current_company": cname, "company_type": ctype,
                       "headcount_range": bucket(staff), "location": PEOPLE_LOCATION,
                       "seniority": seniority, "departments": depts, "job_history": history})

    hit(n[12], "summit", "VP Brand Marketing", "Vice President", ["Marketing"],
        [stint("summit", 2023, 9), stint("harbor", 2019, 1, 2023, 8)],
        [pos("summit", "VP Brand Marketing", "2023-09"),
         pos("harbor", "Marketing Lead", "2019-01", "2023-08")])
    hit(n[13], "summit", "VP, Content Operations", "Vice President", ["Marketing"],
        [stint("summit", 2022, 1), stint("harbor", 2020, 2, 2021, 12)],
        [pos("summit", "VP, Content Operations", "2022-01"),
         pos("harbor", "Content Manager", "2020-02", "2021-12")])
    hit(n[14], "harbor", "Head of Marketing", "Head", ["Marketing"],
        [stint("harbor", 2024, 5)],
        [pos("harbor", "Head of Marketing", "2024-05")])
    hit(n[15], "northgate", "Head of Brand Partnerships", "Head", [],
        [stint("northgate", 2022), stint("harbor", 2018, 0, 2021, 0)],
        [pos("northgate", "Head of Brand Partnerships", "2022"),
         pos("harbor", "Partnerships Manager", "2018", "2021")])
    hit(n[16], "pinecrest", "Director of Marketing", "Director", ["Marketing"],
        [stint("pinecrest", 2019, 3), stint("harbor", 2015, 1, 2018, 12)],
        [pos("pinecrest", "Director of Marketing", "2019-03"),
         pos("harbor", "Marketing Coordinator", "2015-01", "2018-12")])
    hit(n[17], "meadow", "Marketing Intern", "Intern", ["Marketing"],
        [stint("meadow", 2026, 6), stint("harbor", 2025, 6, 2025, 8)],
        [pos("meadow", "Marketing Intern", "2026-06", emp="Internship"),
         pos("harbor", "Intern", "2025-06", "2025-08", emp="Internship")])
    hit(n[18], "willow", "Brand Director", "Director", ["Marketing"],
        [stint("willow", 2020, 1), stint("copper", 2017, 4, 2019, 10)],
        [pos("willow", "Brand Director", "2020-01"),
         pos("copper", "Producer", "2017-04", "2019-10")])

    search = {"companies": {page(k): {"company_id": COMPANIES[k][0], "name": COMPANIES[k][1]}
                            for k in ("harbor", "copper")},
              "people": people,
              # Fuzzy suggestions: the first one shares no place word and must be refused.
              "location_suggestions": {CONTACT_CITY: ["Portsmouth, New Hampshire, United States",
                                                      PEOPLE_LOCATION]}}

    # Client and referral threads.
    client_name = n[19]
    client = {"name": client_name, "email": "owner@northwind.example.com",
              "company": "Brand-side agency client (fictional)"}

    def email_of(name: str, dom: str) -> str:
        return f"{name.split()[0].lower()}.{name.split()[-1].lower()}@{dom}.example.com"

    dana_email = email_of(contact["name"], "harborpine")
    colleague, assistant, prospect = n[20], n[21], n[22]
    ref_b, ref_c = n[23], n[24]
    colleague_email = email_of(colleague, "harborpine")
    assistant_email = email_of(assistant, "harborpine")
    prospect_email = email_of(prospect, "orchardlane")
    ref_b_email = email_of(ref_b, "copperline")
    ref_c_email = email_of(ref_c, "kestrel")
    c_first = client_name.split()[0]

    def msg(i: str, tid: str, day: str, frm: str, to: str, body: str, cc: str = "") -> Dict:
        return {"id": i, "thread_id": tid, "sent_on": day, "from": frm, "to": to, "cc": cc,
                "subject": "Catching up", "body": body}

    threads = {
        "t1": {"referrer": {"id": "ref_contact", "full_name": contact["name"],
                            "company": "Harbor & Pine Studios", "emails": [dana_email]},
               "messages": [
                   msg("m1", "t1", "2026-10-02", client["email"], dana_email,
                       f"Hi {contact['name'].split()[0]}, it has been a while. We just wrapped "
                       "a series for a food brand and I thought of you."),
                   msg("m2", "t1", "2026-10-03", dana_email, client["email"],
                       f"Great to hear from you, {c_first}! Looping in my colleague {colleague}, "
                       "who runs brand partnerships and owns the budget for our spring launch. "
                       f"I've also copied {assistant}, my executive assistant, who can find "
                       "some time for the three of us next week.",
                       cc=f"{colleague_email}, {assistant_email}"),
                   msg("m3", "t1", "2026-10-03", client["email"], dana_email,
                       "Thank you, looking forward to it.")]},
        "t2": {"referrer": {"id": "ref_b", "full_name": ref_b, "company": "Copperline Media",
                            "emails": [ref_b_email]},
               "messages": [
                   msg("m4", "t2", "2026-10-14", ref_b_email, client["email"],
                       f"You should talk to {prospect} at Orchard Lane Foods, {prospect_email}. "
                       "They are hiring a video partner for a new campaign.")]},
        "t3": {"referrer": {"id": "ref_c", "full_name": ref_c, "company": "Kestrel Outdoor",
                            "emails": [ref_c_email]},
               "messages": [
                   msg("m5", "t3", "2026-10-21", ref_c_email, client["email"],
                       f"Have you met {prospect} at Orchard Lane Foods? {prospect_email} is "
                       "planning their spring campaign and asked me for names.")]},
        "t4": {"referrer": {"id": "ref_b", "full_name": ref_b, "company": "Copperline Media",
                            "emails": [ref_b_email]},
               "messages": [
                   msg("m6", "t4", "2026-11-02", ref_b_email, client["email"],
                       "Congrats on the award. Hope the family is well.")]},
    }

    # What a model might answer, mistakes included, so validation has work to do.
    llm = {
        "t1": {"referrals": [
            {"name": colleague, "email": colleague_email, "job_title": "", "company": "",
             "message_index": 1, "role": "opportunity",
             "evidence": f"Looping in my colleague {colleague}, who runs brand partnerships "
                         "and owns the budget for our spring launch."},
            {"name": assistant, "email": assistant_email, "job_title": "Executive Assistant",
             "company": "Harbor & Pine Studios", "message_index": 1, "role": "opportunity",
             "evidence": f"I've also copied {assistant}, my executive assistant, who can find "
                         "some time for the three of us next week."},
            {"name": "Morgan Vale", "email": "morgan.vale@harborpine.example.com",
             "job_title": "Head of Video", "company": "Harbor & Pine Studios",
             "message_index": 1, "role": "opportunity",
             "evidence": "Morgan also controls our video budget for next year."}]},
        "t2": {"referrals": [
            {"name": prospect, "email": prospect_email, "job_title": "VP Marketing",
             "company": "Orchard Lane Foods", "message_index": 0, "role": "opportunity",
             "evidence": f"You should talk to {prospect} at Orchard Lane Foods"}]},
        "t3": {"referrals": [
            {"name": prospect, "email": prospect_email, "job_title": "",
             "company": "Orchard Lane Foods", "message_index": 0, "role": "opportunity",
             "evidence": f"Have you met {prospect} at Orchard Lane Foods?"}]},
    }

    client_profile = {"name": "Brand-side agency client (fictional archetype)",
                      "target_industries": ["Food & Beverage", "Retail", "Consumer Goods"],
                      "target_title_words": ["marketing", "brand", "content", "creative"],
                      "anti_icp_company_types": ["Agency"]}

    files = {
        "meta.json": {"as_of": AS_OF, "contact_url": contact["profile_url"],
                      "seed": SEED, "note": "Synthetic data. No real people or companies."},
        "profiles.json": profiles,
        "recommendations.json": recommendations,
        "posts.json": {"posts": {contact["profile_url"]: posts}, "comments": comments},
        "people_search.json": search,
        "client_profile.json": client_profile,
        "client.json": client,
        "threads.json": threads,
        "llm_responses.json": llm,
    }
    for name, data in files.items():
        (OUT / name).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(files)} files to {OUT}")


if __name__ == "__main__":
    main()
