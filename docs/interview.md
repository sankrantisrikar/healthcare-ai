# Interview notes

## Explain it in 60 seconds

A payer's denial letter has to be typed into a system: claim number, amounts, deadline, reason. A language model can read it, but it can also make up a value that looks right. In my tool the model may only quote. Code looks for the quote in the letter and reads the value there, so an invented value cannot get in. What can still go wrong is a quote from the wrong place. So fixed rules read the letter too, and confidence is a count of how often the same signs were right before. Uncertain values go to a person, and each decision is kept. I tested it on layouts written by someone who had not seen the rules. The rules fell from 98% to 26% recall, and the tool sent 83% of the values to people instead of guessing.

## Critical code paths

1. [`evidence.py`](../denials/evidence.py): `locate` and `value_at`. Why the whole letter is parsed and not the quote.
2. [`model.py`](../denials/model.py): `propose`. The answer is a pointer. Three ways to be rejected.
3. [`rules.py`](../denials/rules.py): `label_values` and `choose`. How a contradiction is found.
4. [`pipeline.py`](../denials/pipeline.py): `decide_field`. The cases that always go to a person come before the confidence.
5. [`confidence.py`](../denials/confidence.py): `(right + 1) / (seen + 2)`. How many perfect examples are needed to reach 0.97?
6. [`store.py`](../denials/store.py): `review`. Version check, evidence check and history in one transaction.
7. [`evaluate.py`](../bench/evaluate.py): `rows_for` and `learn_from_reviews`.

## Likely questions

**Can the model still hallucinate?** Yes, but an invented number is rejected, because it is not in the letter. It can point at the wrong number. The denial reason is different: code can check that the quoted sentence exists, not that the category fits it.

**Why not use the model's own probability?** It is one of the signs, but on its own it does not say how often the answer is right. A count from earlier letters does, and a reviewer understands it.

**Why were the unseen layouts needed?** On my own layouts the rules look perfect: 99.7% precision, 98.4% recall. That mostly shows that I wrote both. On other layouts recall is 26%.

**Is 0 errors in 203 a proof?** No. The interval goes up to about 2%, the letters are invented and there are only five layouts.

**So is the tool useful on a new layout?** At first it is mostly a careful reader that asks. After 50 reviewed letters the share for people fell from 83% to 55%, with 1 error in 362 accepted values.

**What about prompt injection?** The model has no tools and cannot approve anything, and values must be in the letter. But an attacker writes in the letter too. One text got a false reason accepted in 4 of 8 letters, because the rules and the model were both fooled. Two readers only help if they fail in different ways.

**Why did you not fix that?** I would have been tuning on the test set. A fair fix needs new attack texts that I have not seen.

**What would real use need?** Character recognition, logins, encryption, a privacy review, and an evaluation on real letters. This has none of them.

## Answer these without help

1. The model alone accepts 711 values on unseen layouts with 15 errors. Both together accept 203 with none. Which would you use for a deadline, and which for a member number? Why?
2. A new layout arrives in which a table has its headings above the values. Follow one amount through `label_values`, `propose` and `decide_field`, and say where it ends up.
3. Confidence on unseen layouts is 0.46 away from the truth on average, but the tool is still safe. Explain both halves of that sentence.

## Resume bullets

- Built a human-in-the-loop extraction tool for health claim denial letters (Python, SQLite, local Qwen3 1.7B) in which every value must be located in the source text; on 150 synthetic letters in five unseen layouts, none of 203 automatically accepted values was wrong, and 83% were routed to a reviewer.
- Designed a leakage-aware evaluation with separately authored test layouts, scan noise, contradictions and planted instructions; it exposed a fall in rule recall from 98% to 26% and a prompt-injection weakness, both published with the results.
