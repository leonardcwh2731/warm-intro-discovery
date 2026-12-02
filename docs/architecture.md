# Architecture

```mermaid
%%{init: {"htmlLabels": false, "flowchart": {"htmlLabels": false}}}%%
flowchart TD
    subgraph Inputs["What goes in"]
        CT["Contact and<br/>saved slots"]
        CP["Who the<br/>client wants"]
        TG["Search plan,<br/>in order"]
        TH["Email<br/>threads"]
    end

    subgraph Playbooks["One run, one<br/>playbook"]
        EX["Find past<br/>coworkers<br/>(Prospeo)"]
        RC["Read their<br/>references<br/>(RapidAPI)"]
        PE["Find recent<br/>commenters<br/>(RapidAPI)"]
    end

    subgraph Judge["Same judge<br/>for every<br/>playbook"]
        CR["Drop clear<br/>misfits"]
        CL["Name the<br/>connection"]
        IC["Score fit to<br/>the client"]
    end

    CT --> EX & RC & PE
    TG --> EX
    EX -->|"proven<br/>overlap<br/>first"| CR
    RC -->|"strongest<br/>ties first"| CR
    PE -->|"strongest<br/>ties first"| CR
    CR --> CL --> IC --> SL["Fill empty<br/>slots only"]
    CP --> CR & IC
    SL --> ST[("Save the<br/>picks")]

    TH --> WA["Skip threads<br/>with no<br/>intro"] --> LLM["List the<br/>referrals<br/>(Claude)"] --> VA["Prove each<br/>one in the<br/>mail"]
    VA --> LG[("Save the<br/>referrals")]
    LG --> CNT["Count each<br/>referred<br/>person once"]
```

## Data flow

### Find past coworkers (Prospeo)

1. List the employers to try: current employer first (several titles at one employer count as
   one, with the earliest start date), then past employers, newest first. Internships and
   employers with no company page are skipped.
2. Look each employer up in Prospeo to get its company id.
3. Run each step of the search plan, in order (order is the priority, since the run stops once
   the slots are full):
   - **First search:** filter by seniority, department, job-title words and company type.
   - **Second search:** search again without the department filter, keeping only new people
     whose current title contains one of the job-title words. Prospeo treats an empty
     department as a mismatch, so the first search alone silently misses good people.
   - Excluded words (such as "operations") apply to both searches. Entry-level and intern
     roles are never returned.
4. Put **proven overlap first**: people whose dated job history proves they overlapped with the
   contact at the same company id come first, longer overlaps before shorter, then Prospeo's own
   order. Nobody is dropped for an unproven overlap.
5. Fetch each person's profile and send them to the judge.

### Read their references and find recent commenters (RapidAPI)

1. Gather people: recommendations the contact gave and received, or people who commented on
   the contact's own posts from the last 90 days (newest 10 posts, reposts left out).
2. Put the **strongest ties first**: each person is listed once, someone found by both sources
   keeps the stronger label and gets a bonus, and the contact is never proposed as their own
   intro.
3. Profile people in batches of 10. Between batches, the run stops once enough good-fit people
   have been found to fill the empty slots.

### Same judge for every playbook

The judge is the only place a person is kept or dropped. It **drops clear misfits**, **names
the connection** (with an optional second reason and the overlap) and **scores fit to the
client**. Example weights sit at the top of `judging.py` and `sources.py`, marked as production
values; the tier mapping in the offline fit stand-in is illustrative.

### Fill empty slots only

Slots have fixed positions (Contact 1, Contact 2). New picks go into empty slots only, a gap
between filled slots stays a gap, and empty slots at the end are trimmed. The number of empty
slots is also when the run stops, so refilling one slot stops after one good person.

### Prove each referral in the mail

1. **Skip threads with no intro:** without calling a model, check whether a message from the
   contact copies in an outside address or uses introduction wording.
2. **List the referrals (Claude):** the model reads the thread and returns each person with the
   message it came from and a quote.
3. **Prove each one in the mail:** keep a referral only if the cited message was sent by the
   contact, the quote is in that message (sentence by sentence), the surname appears in the
   mail, any address appears in the mail, it is not the contact, the client side or a shared
   inbox, and it is not logistics only (an assistant or scheduler, or a scheduling-only reason).
4. Same company (same work domain or company name) as the contact means internal; otherwise
   external. Code decides this, not the model.
5. **Save the referrals** once per client, contact and referred person. **Count each referred
   person once**, and credit goes to the person who was referred. A referral the operator ruled
   out is never brought back by a later scan.

## Adapters

| Interface | Mock (default) | Real |
|---|---|---|
| `ProfileSource` | `MockProfileSource` reads `profiles.json`, `recommendations.json`, `posts.json` | `adapters/rapidapi_linkedin.py` (`RAPIDAPI_KEY`, `RAPIDAPI_HOST`) |
| `PeopleSearch` | `MockPeopleSearch` reads `people_search.json` | `adapters/prospeo.py` (`PROSPEO_API_KEY`) |
| `LLM` | `MockLLM` reads `llm_responses.json` | `adapters/anthropic_claude.py` (Claude Sonnet, `ANTHROPIC_API_KEY`) |

Mocks are the default. Real adapters take an injectable transport, so tests check request
shapes and response parsing offline.

### Prospeo request shapes

- `/enrich-company`: body `{"data": {"company_linkedin_url": ...}}`; the record is under
  `company`. A no-match costs nothing and the playbook moves to the next employer.
- `/search-person`: `person_past_company.company_oids` and `company_headcount_range` are flat
  arrays; seniority, department, job title (`match_mode: CONTAINS`), location and
  `company_type.subtypes` are include/exclude objects. `combine_with_current` is the string
  `"OR"`. Seniority cannot carry include and exclude together, so with no include list the
  request sends `exclude: [Entry, Intern]`. Empty includes are omitted.
- `/search-suggestions`: free; the returned location string is used only when it shares a
  place word with the contact's city, state or country.
