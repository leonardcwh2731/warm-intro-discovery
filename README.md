# Warm Intro Discovery: find who can introduce you, and know where every suggestion came from

> Part of Relationship Digest, a system I built and run in production for B2B creative agencies. See the [hub repo](https://github.com/leonardcwh2731/relationship-digest).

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
flowchart LR
    C[Contact + open slots] --> P{Playbook}
    P -->|Ex-colleague| X["Prospeo<br/>/enrich-company +<br/>/search-person<br/>current employer,<br/>then past"]
    P -->|Recommendation| R["RapidAPI LinkedIn<br/>recommendations<br/>given + received"]
    P -->|Post engagement| E["RapidAPI LinkedIn<br/>commenters, 90 days<br/>/ 10 posts"]
    X --> X2["Stage 1: Prospeo<br/>department filter<br/>Stage 2: no<br/>department, local<br/>title screen"]
    X2 --> O["Rank: proven overlap<br/>first,<br/>longer overlap first"]
    R --> K[Rank by tie strength]
    E --> K
    O --> J["Shared judge:<br/>cheap rejects,<br/>relationship, ICP"]
    K --> J
    J --> S["Fill blank slots<br/>only<br/>pick.playbook =<br/>provenance"]
    S --> DB[(SQLite)]
    M[Email threads] --> F[Pre-filter] --> L["Claude Sonnet lists<br/>referrals"]
    L --> V[Code proves each one<br/>against the mail]
    V --> DB
```

1. **Choose where to look.** A playbook only decides the source. Ex-colleague resolves each employer to a company id with Prospeo `/enrich-company`, then asks `/search-person` for anyone who was ever there (`person_past_company` with `combine_with_current: "OR"`), current employer first, then past employers newest first. The contact's location is resolved with `/search-suggestions` and used only if the suggestion shares a place word with the query. Recommendation and Post engagement read the contact's network through a RapidAPI LinkedIn-data API.
2. **Narrow, then screen.** Each ex-colleague pass runs twice: once with Prospeo's department filter, once without it, keeping only extra people whose `current_job_title` matches the pass stems. Entry and Intern seniorities are always excluded, and exclude words (e.g. "operations") apply to both stages.
3. **Judge once.** Every candidate goes through `judging.judge()`: reject current colleagues, people with no company page, freelancers and anti-ICP companies; classify the relationship; score ICP fit.
4. **Fill slots.** Picks go into blank slots in order. Filled slots and holes stay where the operator put them.
5. **Prove referrals.** Claude Sonnet lists who the contact introduced; code keeps an item only if the quote, name and address are in the mail, and drops anyone looped in only to schedule.

More detail: [docs/architecture.md](docs/architecture.md).

## Results in production

These playbooks replaced a manual search the operator did per contact before each digest. The split into separate playbooks means every suggested introduction now shows which process found it, and referrals made inside threads are now added as contacts and counted for the person who was referred. No production figures are published for this module.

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

The demo and tests use mock adapters that read fixture JSON. Real adapters live in `src/warm_intros/adapters/` (`prospeo.py`, `rapidapi_linkedin.py`, `anthropic_claude.py`) and read keys from the env names in `.env.example`; tests drive them through injected transports, never the network. Prospeo bills per match (no charge on a no-match or a repeated search); RapidAPI bills per call.

## Design decisions

- **One button per playbook, no combined run.** Provenance is the point; a blended sweep cannot say which process found a person. The cost is more clicks. See [decisions](docs/decisions.md#1-separate-playbooks-shared-judge).
- **Claim only what the dates prove.** An unproven overlap keeps the candidate but softens the wording, trading a weaker sentence for zero false "worked with" claims. See [decisions](docs/decisions.md#2-overlap-proven-on-company-id-never-assumed).
- **The model proposes, code disposes.** Referral extraction uses an LLM for recall, then verbatim checks in code for precision. See [decisions](docs/decisions.md#4-the-model-proposes-code-verifies).

## What I'd do next

- Add a small labelled set of real-shaped threads to measure referral precision and recall per prompt change.
- Learn per-client pass order from which picks the operator keeps, instead of hand-ordering passes.
- Cache people-search results per company so repeat contacts from one employer cost nothing.

## Stack

Python 3.9+ · Prospeo (people search) · RapidAPI LinkedIn data (profiles, recommendations, posts, comments) · Anthropic Claude Sonnet (referral extraction; ICP verdicts in production) · SQLite · Protocol-based adapters with mocks · Faker · pytest · ruff.
