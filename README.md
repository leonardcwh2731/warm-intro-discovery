# Warm Intro Discovery: find who can introduce you, and know where every suggestion came from

> Part of Relationship Digest, a system I built and run in production for B2B creative agencies. See the [hub repo](https://github.com/leonardcwh2731/relationship-digest).
>
> **Status: an experiment that did not work.** Finding who can introduce you (the Prospeo-powered playbooks below) was tested with clients and dropped. The Prospeo ex-colleague search ran with clients for one to two weeks before we switched it off, and we stopped the whole feature. What we learned is in [Results in production](#results-in-production).

## The problem

Cold outreach to a new account is weak. An introduction from someone the buyer already knows is strong, but finding that person is manual detective work across employment histories, recommendations and post comments. When several search methods are blended you cannot say where a suggestion came from, and referrals that happen inside email threads get lost: the referred person never becomes a tracked contact and the win is never counted.

## What this does

- Runs three separate **playbooks** per contact (Ex-colleague, Recommendation, Post engagement) and stores the playbook name on every pick, so each suggestion has provenance.
- Judges every candidate with **one shared judge** (cheap rejects, relationship classification, ICP score), so two playbooks never disagree about the same person.
- Proves **tenure overlap** on the exact company id before claiming "worked with", and says less when the dates cannot prove it.
- Fills only the **blank positional slots** for a contact and never re-proposes someone already picked.
- Reads email threads for **referrals**, accepts a name, address or quote only if it appears verbatim in the mail, and credits the referred person once.

## How it works

```mermaid
%%{init: {"htmlLabels": false, "flowchart": {"htmlLabels": false}}}%%
flowchart LR
    C["Contact with<br/>empty slots"] --> P["Run one<br/>playbook"]
    P -->|"Ex-colleague"| X["Find past<br/>coworkers<br/>(Prospeo)"]
    P -->|"Recommen-<br/>dation"| R["Read their<br/>references<br/>(RapidAPI)"]
    P -->|"Post<br/>engagement"| E["Find recent<br/>commenters<br/>(RapidAPI)"]
    X --> O["Sort by<br/>proven<br/>overlap"]
    R --> K["Strongest<br/>ties first"]
    E --> K
    O --> J["Judge each<br/>person the<br/>same way"]
    K --> J
    J --> S["Fill empty<br/>slots, note<br/>the playbook"]
    S --> DB[("Save picks,<br/>referrals")]
    M["Threads that<br/>look like<br/>an intro"] --> L["List the<br/>referrals<br/>(Claude)"]
    L --> V["Prove each<br/>one in the<br/>mail"]
    V --> DB
```

1. **Run one playbook.** A playbook only decides where to look. **Find past coworkers** looks up
   each of the contact's employers in Prospeo, then asks for anyone who ever worked there:
   current employer first, then past employers, newest first. The contact's city is used as a
   filter only when Prospeo's suggestion clearly matches it. **Read their references** and
   **Find recent commenters** read the contact's LinkedIn network through RapidAPI.
2. **Sort by proven overlap.** Each past-coworker search runs twice: once with
   Prospeo's department filter, once without it, keeping only the extra people whose job title
   fits. Entry-level and intern roles are always left out, and excluded words (such as
   "operations") apply both times. People whose dates prove they overlapped with the contact
   come first. For the other two playbooks, the strongest ties come first.
3. **Judge each person the same way.** One shared judge drops clear misfits (current
   colleagues, people with no company page, freelancers, companies the client does not want),
   names the connection, and scores fit to the client.
4. **Fill empty slots, note the playbook.** Picks go into empty slots in order, each marked with
   the playbook that found it. Filled slots and gaps stay where the operator put them.
5. **Prove each referral in the mail.** Email threads that look like an introduction go to
   Claude, which lists who the contact introduced. Code keeps a referral only if the quote, name
   and address really appear in the mail, and drops anyone looped in only to schedule.

More detail: [docs/architecture.md](docs/architecture.md).

**Where this repo simplifies production.** The fit score here maps industry and role words to
three tiers so the demo runs offline; production reuses the per-client ICP rules from the
tiering step. A company type the client does not want is a hard reject here; production gives
it a large penalty that keeps it out of the picks.

## Results in production

**This was one of two experiments that did not work** (the other is the [relationship cleaning game](https://github.com/leonardcwh2731/relationship-cleaning-game)).

The Prospeo ex-colleague search ran with clients for one to two weeks before it was switched off. The playbooks worked technically: they found people who had worked with, recommended, or engaged with a contact, and showed where each suggestion came from. The problem was how agencies actually win referrals:

- **Agencies don't ask for introductions this way.** Asking a contact to introduce you to someone at another company is a big favour, and our suggestions gave the founder a name, not a natural reason to ask.
- **It takes a long time.** An introduction request can sit for weeks or months before anything happens, so the founder couldn't see whether the suggestion was worth it.
- **The people we found were not always the people the contact really knows.** A shared employer or a comment on a post does not mean the contact would vouch for that person. The relationships that lead to an introduction are mostly invisible in public data.

None of this could be fixed by better search, so we stopped the feature altogether. Nothing replaced it.

Tracking referrals that happen inside email threads (the last part of this repo) is still used in production: when a contact introduces the founder to someone, that person is added as a contact and the referral is counted.

## Run it in 2 minutes

```bash
pip install -e . && python examples/run_demo.py
```

Sample output (synthetic data, trimmed):

```text
[Ex-colleague]
  Contact 1: Ronald Villarreal, VP Brand Marketing at Summit Beverage Co
             path: ex_colleague   playbook: ex_colleague   icp: True
             Worked with Diane at Harbor & Pine Studios (2021-2023). Now VP Brand
             Marketing at Summit Beverage Co. Found via the Ex-colleague playbook.
  Contact 2: Julie Davis, Head of Brand Partnerships at Northgate Grocers
             path: ex_colleague   playbook: ex_colleague   icp: True
             Worked with Diane at Harbor & Pine Studios (2021). Now Head of Brand
             Partnerships at Northgate Grocers. Found via the Ex-colleague playbook.
  seen 3 candidate(s); rejected: same_company 1
  location filter: Portland, Oregon, United States
  employers searched: Harbor & Pine Studios (current)
  passes run: Marketing and brand leaders; recovered by title screen: 1
  spend: 7 calls (company_lookup 1, profile 4, search 2)

[Recommendation]
  Contact 1: Christopher Hardin, Brand Director at Orchard Lane Foods
             path: ex_colleague + recommendation_received   playbook: recommendation   icp: True
             Worked with Diane at Copperline Media (2016-2019). Now Brand Director at
             Orchard Lane Foods. Found via the Recommendation playbook.
  Contact 2: Melanie Hampton, Marketing Manager at Kestrel Outdoor
             path: ex_colleague + recommendation_given   playbook: recommendation   icp: True
             Also worked at Copperline Media; Diane was there 2016-2021. Now Marketing
             Manager at Kestrel Outdoor. Found via the Recommendation playbook.
  seen 4 candidate(s); rejected: not_a_seat 1, same_company 1

3. Referral discovery from email threads
Thread t1 from Diane Grant: model proposed 3, proven 1 -> Lauren Castaneda (internal)
  dropped Donald Gray: logistics only, not a business opportunity
  dropped Morgan Vale: quote not found verbatim in the message
Thread t2 from Melissa Avery: model proposed 1, proven 1 -> Damon Garcia (external)
Thread t3 from Jamie Mcdonald: model proposed 1, proven 1 -> Damon Garcia (external)
Thread t4 from Melissa Avery: model proposed 0, proven 0 -> none

Referrals counted: 2 distinct people
  Lauren Castaneda  <- referred by Diane Grant on 2026-10-03 (internal)
  Damon Garcia  <- referred by Melissa Avery on 2026-10-14 (external); Jamie Mcdonald on 2026-10-21 (external)
```

The demo and tests use mock adapters that read fixture JSON. Real adapters live in `src/warm_intros/adapters/` (`prospeo.py`, `rapidapi_linkedin.py`, `anthropic_claude.py`) and read keys from the env names in `.env.example`; tests drive them through injected transports, never the network. Prospeo charges a credit for a company match or a page of people found (nothing on a no-match, and a repeat search within 30 days is free); RapidAPI bills per call.

## Design decisions

- **One button per playbook, no combined run.** Provenance is the point; a blended sweep cannot say which process found a person. The cost is more clicks. See [decisions](docs/decisions.md#1-separate-playbooks-shared-judge).
- **Claim only what the dates prove.** An unproven overlap keeps the candidate but softens the wording, trading a weaker sentence for zero false "worked with" claims. See [decisions](docs/decisions.md#2-overlap-proven-on-company-id-never-assumed).
- **The model proposes, code disposes.** Referral extraction uses an LLM for recall, then verbatim checks in code for precision. See [decisions](docs/decisions.md#4-the-model-proposes-code-verifies).

## What I'd do next

- Add a small labelled set of real-shaped threads to measure referral precision and recall per prompt change.
- Learn per-client pass order from which picks the operator keeps, instead of hand-ordering passes.
- Cache people-search results per company so repeat contacts from one employer cost nothing.

## Stack

Python 3.9+ · Prospeo (people search) · RapidAPI LinkedIn data (profiles, recommendations, posts, comments) · Anthropic Claude Sonnet (referral extraction; production ICP verdicts are per-client rules in code, not a model) · SQLite · Protocol-based adapters with mocks · Faker · pytest · ruff.
