# Design and decisions

Written before the code. Later changes are at the end, with their reasons.

## The idea

A tool that reads letters is easy to demo and hard to trust. This one follows one rule:

> **The reader may only point. Code reads the value from the place it pointed at.**

A rule or a language model proposes a piece of the letter. If those characters are not in the letter, the proposal is rejected. If they are, ordinary code reads the value from the letter itself, so a made-up value cannot enter a record. What remains is pointing at the *wrong* place, and that is what confidence, review and the evaluation are about.

## Scope

- Claim **denial letters** of one invented payer, "Larkspur Vale Health Plan", as **UTF-8 text**. Text is what a scanner's character recognition returns. PDF and images are refused with an explanation.
- Administrative only. Nothing here judges care, and no reason in the list is clinical. A reason outside the list goes to a person.
- FHIR and X12 are **not** implemented and not claimed.
- Every letter, name, number and payer is invented. No real document was used.

| Field | Form |
|---|---|
| `claim_number` | `LV-1234-5678` |
| `member_id` | `M12345678` |
| `letter_date`, `service_date`, `appeal_deadline` | a calendar date, month before day when written in figures |
| `billed_amount`, `denied_amount` | US dollars |
| `denial_reason` | one of seven administrative reasons, or `other` |

The member's name is in the letters but is not extracted, because no later step needs it. A deadline given only as "within 90 days" is *not* turned into a date: that would be a calculation, not a value in the letter.

## How a field is decided

1. **Rules** look for text of the right form next to known wording.
2. **A small local model** (Qwen3 1.7B, Apache 2.0) copies out the text for each field. Its output has room for quotes and a reason from the list, nothing else. It has no tools and cannot approve anything.
3. Each quote is located in the letter, and the value is read there.
4. **Some cases always go to a person:** nothing found, two different values under the same wording, the two readers disagree, the reason is `other`.
5. Otherwise the **confidence** is looked up in a table: *of the earlier letters with the same signs, how many were right?* The signs are the kind of field, how close the wording was, and how sure the model was. Confidence is `(right + 1) / (seen + 2)`, so a pattern that was rarely seen cannot score high.
6. At 0.97 or more, the value is accepted. Everything else is reviewed.

A table was chosen over a trained classifier because a reviewer can be told what the number means.

## Review

A reviewer can confirm, correct, or say that the letter does not state the value. A correction must also be text in the letter. Each decision is stored with who, when, before and after, in a table that refuses changes and deletions. A decision made on an outdated view is refused. Names are typed in, not verified: there is no login.

## An evaluation that does not flatter itself

If one person writes the letters and the rules, the rules score near 100% and prove nothing. So:

| Set | Letters from | Used for |
|---|---|---|
| `develop` | 3 known layouts | writing the rules and the prompt |
| `fit` | the same 3, new letters | filling the confidence table |
| `seen` | the same 3, new letters | test |
| `unseen` | 5 other layouts, with other wording and other scanning noise | test |

- The unseen layouts are written **after** the rules, prompt, table method and threshold are committed, by a separate Claude session that is given the letter format but not the rules, prompt or known layouts.
- After that, the readers are not changed. A bug in the letters themselves may be fixed, and is listed below.
- Letters contain missing fields, contradictory values, unreadable characters and scan-like noise in both groups.
- Seen and unseen results are never averaged together.

**A field is right** if the letter states it once clearly and the value matches. If it is missing, contradictory or unreadable, no value is right, and the only good result is review.

**Reported:** precision and recall per field; share of fields sent to review and error among accepted values, at 0.97 and along the whole range of thresholds; calibration; the rules alone, the model alone, and both. Intervals resample whole letters, because the fields of one letter are related.

**One more question, fixed in advance:** if reviewers check the first 10 letters of each unseen layout and those are added to the table, does confidence become honest again? Measured on the other letters.

## Choices

- **Recorded model answers.** Tests, the evaluation and the demo use saved answers, so nobody needs the model. If a prompt or letter changes, the recording no longer matches and the run stops.
- **A letter without a recording is read by rules only,** with the rules' own confidence table, and the page says so.
- **Standard library only at run time.** SQLite for storage, `http.server` for the page. It listens on this computer only.

## Out of scope

Character recognition, PDF, several payers, logins and permissions, encryption, appeals writing, and any connection to a real system. This is not a HIPAA-compliant product and must not be given real patient data.

## Changes made while building

- **A sign for unexplained values.** While looking at the `develop` letters, a contradictory amount had no label the rules know. Now a value that no field claims weakens all fields of its kind. This was before the readers were frozen.
- **Quotes may lack a thousands comma.** The model wrote `4224.65` for `$4,224.65`. The match now ignores commas inside numbers, but refuses part of a longer number. Also before the freeze.
- **Wilson intervals for errors.** Resampling letters gives "0% to 0%" when no error occurred, which says too much. Changed after the first results; the counts did not change.
- **Nothing was changed after seeing the unseen letters.** That includes three things that look bad: the check at the door refuses 45% of unseen denial letters, one planted text gets false reasons accepted, and the combination is worse than the model alone where the rules misread a new table.
- **Known imperfection in the letters.** Half of the unreadable dates have the damaged digit in the year, where a person could guess it. They still count as unreadable. The author of the unseen layouts reported this; the generator was left alone, because recordings already existed.
- **Demo letters are picked by hand** as clear examples. All come from the test sets.
