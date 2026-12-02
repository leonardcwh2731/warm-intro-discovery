# Changelog

Anonymised notes on what changed in the production version and why. Dates are when the change
shipped.

## 2026-11-02 — Logistics-only people are not referrals
A contact's executive assistant, looped in only to schedule a call, was counted as a referral
and added as a new contact. Referral validation now drops anyone with an assistant or
scheduler title, and anyone whose introduction is only about finding a time with no business
reason. The prompt asks the model to label those people "logistics", but the code check runs
either way.

## 2026-10-24 — Credit the person who was referred
The referrer was showing up in the referrals list instead of the person they introduced.
Credit now lives on the referee, and the count is distinct referred people, so two contacts
referring the same person count once.

## 2026-10-23 — Referral discovery from email threads
Introductions made inside threads were being lost. A model now lists referrals from the
referrer's own messages, and code accepts a name, address or quote only if it appears in the
mail. Internal vs external is decided in code, by work domain or company name.

## 2026-08-20 — Current employer first, then two-stage search
The ex-colleague playbook only searched past employers, which skipped the biggest door most
contacts have. It now tries the current employer first. A people-search department filter
also treated "no department" as a mismatch and silently dropped strong candidates, so each
pass now re-asks without it and screens titles locally. People whose dates prove an overlap now
rank first, longer overlaps before shorter.

## 2026-08-19 — One button per playbook, provenance on every pick
A single combined search could not say which method found a suggestion. It was split into
Ex-colleague, Recommendation and Post engagement runs that fill only blank slots and store
their name on each pick. All three share one judge.

## 2026-08-19 — Claim only proven overlaps
Notes said "worked with" whenever two people shared an employer. Overlap is now computed on
the exact company id with dated windows; unproven overlaps keep the candidate with softer
wording.

## 2026-08-13 — Profile in batches and stop early
Profiling every commenter on a busy post cost one call each while only two slots exist.
Candidates are now ranked first and profiled ten at a time, stopping once enough qualify.
