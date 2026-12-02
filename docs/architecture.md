# Architecture

```mermaid
flowchart TD
    subgraph Inputs
        CT[Contact profile + saved slots]
        CP[Client profile: ICP + anti-ICP]
        TG[Targeting config: ordered search passes]
        TH[Email threads]
    end

    subgraph Playbooks["playbooks.py: one run = one playbook"]
        EX[Ex-colleague<br/>employer_order -> resolve company id<br/>-> search_pass per pass]
        RC[Recommendation<br/>given + received]
        PE[Post engagement<br/>own posts, last 90 days, newest 10]
    end

    subgraph Judge["judging.py: shared by all playbooks"]
        CR[cheap_reject<br/>same company / no page / not a seat / anti-ICP]
        CL[classify_relationship<br/>employment tie beats source; source -> path2]
        IC[score_icp<br/>fit ranks up, miss ranks down]
    end

    CT --> EX & RC & PE
    TG --> EX
    EX -->|ranked by proven overlap| CR
    RC -->|ranked by tie strength| CR
    PE -->|ranked by tie strength| CR
    CR --> CL --> IC --> SL[slots.fill_slots<br/>blank slots only]
    CP --> CR & IC
    SL --> ST[(store.py SQLite<br/>intro_slots)]

    TH --> WA[worth_asking<br/>cheap pre-filter] --> LLM[LLM: list referrals] --> VA[validate<br/>verbatim quote, sender, name, address,<br/>logistics screen, internal vs external]
    VA --> LG[(store.py SQLite<br/>referral ledger)]
    LG --> CNT[referral_count: distinct referred people<br/>referred_by: credit goes to the referee]
```

## Data flow

### Ex-colleague

1. `employer_order(contact)` lists doors to try: current employer first (several titles at one
   employer collapse to one door with the earliest start), then past employers newest first.
   Internships and employers with no company page are skipped.
2. `PeopleSearch.resolve_company(page)` turns a company page into the provider's company id.
3. For each targeting pass, in order (order is the priority, since passes stop once slots fill):
   - **Stage 1:** search with seniority, department, title stems and company-type filters.
   - **Stage 2:** search again without the department filter. Keep only new people whose
     current title contains a pass stem. The provider treats an empty department list as a
     mismatch, so stage 1 alone silently drops good people.
   - Exclude words (e.g. "operations") are applied to both stages. Entry and intern
     seniority are never returned.
4. `rank_by_overlap` sorts hits: proven overlap first, longer overlap first, then the
   provider's order. Overlap is computed on the exact company id from the hit's dated job
   history. It never drops an unproven hit.
5. Each hit's profile is fetched and judged.

### Recommendation and Post engagement

1. `sources.py` gathers people: recommendations given and received, or commenters on the
   contact's own posts from the last 90 days (newest 10 posts, reposts excluded).
2. `rank_candidates` dedupes by profile URL. A person found by two sources keeps the stronger
   label and gets a corroboration bonus. The contact is never proposed as their own intro.
3. Candidates are profiled in batches of 10. Between batches, the run stops once enough
   ICP-qualifying people have been found to fill the blank slots.

### Shared judge

`judge()` is the only place a candidate is kept or rejected. It returns the relationship
(path, optional second path, overlap) and an ICP score. Example weights live at the top of
`judging.py` and `sources.py`, marked as example values.

### Slots

Slots are positional (`Contact 1`, `Contact 2`). `fill_slots` writes picks into blank slots
only, keeps an interior hole as `{}`, and trims trailing blanks. `blank_count` is also the
early-exit target, so refilling one slot stops after one good candidate.

### Referrals

1. `worth_asking` checks, without a model call, whether a message from the referrer copies
   in an outside address or uses introduction phrasing.
2. The model reads the thread and returns candidates with a message index and a quote.
3. `validate` keeps an item only if: the cited message was sent by the referrer; the quote is
   in that message (sentence by sentence); the surname appears in the mail; any address
   appears in the mail; it is not the referrer, the client side or a shared mailbox; and it
   is not logistics only (assistant/scheduler title, or a scheduling-only reason).
4. Internal vs external is decided in code: same non-free-mail domain (or same company name)
   as the referrer means internal.
5. The ledger is keyed by (client, referrer, referred person). Counts use distinct referred
   people, and `referred_by` credits the referee. A referral ruled out by the operator is
   never revived by a later scan.

## Adapters

| Interface | Mock (default) | Real |
|---|---|---|
| `ProfileSource` | `MockProfileSource` reads `profiles.json`, `recommendations.json`, `posts.json` | implement the four methods against your profile API |
| `PeopleSearch` | `MockPeopleSearch` reads `people_search.json` | implement `resolve_company` + `search` |
| `LLM` | `MockLLM` reads `llm_responses.json` | `AnthropicLLM` when `ANTHROPIC_API_KEY` is set |
