# Design decisions

## 1. Separate playbooks, shared judge

**Decision.** Each playbook is its own run, and every pick stores the playbook that found it.
All playbooks hand their candidates to one `judge()` function.

**Why.** A blended sweep produced good suggestions that nobody could trace, so it was hard to
tell which method was worth paying for. Splitting the runs fixes provenance, and sharing the
judge means a person found by two playbooks gets the same verdict from both.

**Trade-off.** The operator clicks more buttons. An unknown playbook name still falls back to
a combined network sweep rather than returning nothing, because an empty list reads as
"this contact has no intros".

## 2. Overlap proven on company id, never assumed

**Decision.** "Worked with" is only claimed when both stints have dates at the same company id
and the windows intersect. An open-ended role runs to today. A missing month widens the
window (January for starts, December for ends). Without dates the candidate is kept and the
note says "Also worked at …" instead.

**Why.** Same employer is not the same as having met: two people a decade apart at a large
company never crossed paths. Matching on company id avoids name variants. Widening missing
months avoids turning missing data into a rejection.

**Trade-off.** Some real colleagues get the weaker wording. We accept that over ever making a
false claim in a client-facing note.

## 3. Provider filter first, then our own title screen

**Decision.** Each search pass runs with the provider's department filter, then again without
it, keeping only extra people whose title matches the pass stems. Exclude words apply to both.

**Why.** The provider often has no department for a person, and its filter treats "unknown"
as "no". Good candidates vanished silently. Title stems also over-match (for example
"content" matches an operations title), so passes carry exclude words, and a lower-priority
pass can pick those people up later.

**Trade-off.** One extra search per pass. Only run when the pass has a department filter and
slots are still open.

## 4. The model proposes, code verifies

**Decision.** Referral extraction uses an LLM to read the thread, then `validate()` checks
every item against the mail: verbatim quote in the cited message, sender is the referrer,
name and address present in the mail, not logistics-only. Internal vs external is decided by
work domain or company name in code, not by the model.

**Why.** Models paraphrase quotes, invent addresses and label an assistant as an opportunity.
Each of those would create a wrong contact and a wrong win count.

**Trade-off.** Some true referrals are lost when the model misquotes. Precision matters more
here than recall, because each referral becomes a tracked contact and a reported result.

## 5. Count the referee, once

**Decision.** The referrals ledger is keyed by referred person (address, else normalised name)
and the count is distinct referred people. Credit is stored on the referee (`referred_by`),
not on the referrer.

**Why.** Two contacts can refer the same person; that is one new relationship. And the person
who was introduced is the new opportunity, not the person who made the introduction.

**Trade-off.** Name-only keys can merge two people with the same name at different companies.
An address, when present, always wins.

## 6. Blank slots only, positions kept

**Decision.** A run fills only blank slots, excludes anyone already in a slot, and keeps an
interior hole in place.

**Why.** Operators arrange and edit slots by hand. Moving Contact 2 into Contact 1, or
re-proposing a person already chosen, would throw that work away. Using the blank count as
the early-exit target also avoids paying for candidates there is no room for.
