# Healthcare AI

Reads health insurance denial letters, shows where in the letter each value stands, and sends the uncertain ones to a person.

[![tests](https://github.com/sankrantisrikar/healthcare-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/sankrantisrikar/healthcare-ai/actions/workflows/ci.yml)

![The guided demo: a letter is read, an uncertain reason is checked, an invented quote is refused, the correction is saved, and a planted instruction gets through](docs/media/demo.gif)

This is a real recording of the app running locally, with recorded model answers ([video](docs/media/demo.mp4)). You can also [click through a recorded run](https://sankrantisrikar.github.io/healthcare-ai/demo/). That page replays saved answers; nothing is running behind it.

```bash
git clone https://github.com/sankrantisrikar/healthcare-ai.git
cd healthcare-ai
make demo
```

Needs Python 3.13 and nothing else: no packages, no model, no API key, no account. **Every letter, person and payer is invented.** It handles administrative data only and gives no medical advice. Do not give it real patient data.

## The problem

When an insurer refuses to pay, a clinic gets a letter. Somebody types the claim number, the amounts, the appeal deadline and the reason into a system. A language model can do that, but it sometimes returns a value that looks right and is not in the letter. A missed deadline can cost the whole claim, so "usually right" is not enough. The tool must know when to ask.

## How it works

```mermaid
flowchart LR
    a["Letter<br>as text"] --> b["Rules"]
    a --> c["Small local<br>language model"]
    b --> d{"Is the quote<br>in the letter?"}
    c --> d
    d -- no --> g["A person decides"]
    d -- yes --> e["Code reads the value<br>from the letter"]
    e --> f{"Readers agree, and<br>such cases were right<br>before?"}
    f -- no --> g
    f -- yes --> h["Accepted"]
    g --> i["Record and history"]
    h --> i
```

- **The one rule: a reader may only point.** The model returns quotes. Code finds each quote in the letter and reads the value there. A quote that is not in the letter is rejected: [`evidence.py`](denials/evidence.py). The same holds for a reviewer's correction.
- **Some cases always go to a person:** no value, two different values, readers that disagree, a reason that is not on the list: [`pipeline.py`](denials/pipeline.py).
- **Confidence is a count.** Of earlier letters with the same signs, how many were right? At 0.97 or more, the value is accepted: [`confidence.py`](denials/confidence.py).
- **History only grows.** Each decision keeps who, when, before and after. The database refuses to change or delete it: [`store.py`](denials/store.py).

The eight fields are claim number, member ID, letter date, service date, billed amount, denied amount, appeal deadline and denial reason (seven administrative reasons, or "other").

![A denial letter with each value marked at its place. The denial reason is marked as uncertain, and the review form is open](docs/media/desk.png)

## Results

Rules are easy to write for letters you know. So the test has two parts: new letters in the 3 layouts the rules were written for, and letters in 5 layouts written afterwards by a separate Claude session that had not seen the rules or the prompt. 120 and 150 invented letters, 8 values each, recorded answers of Qwen3 1.7B:

<!-- table:main -->
| Layouts, reader | Precision | Recall | Sent to a person | Wrong among accepted |
| --- | ---: | ---: | ---: | ---: |
| Known, rules alone | 99.7% (99.2 to 100.0) | 98.4% (97.6 to 99.1) | 7.1% (5.6 to 8.5) | 1 of 892: 0.1% (0.0 to 0.6) |
| Known, model alone | 94.5% (93.0 to 95.8) | 95.8% (94.6 to 97.0) | 40.2% (39.3 to 41.1) | 9 of 574: 1.6% (0.8 to 2.9) |
| Known, both | 97.8% (96.8 to 98.7) | 98.5% (97.7 to 99.2) | 13.1% (11.0 to 15.2) | 1 of 834: 0.1% (0.0 to 0.7) |
| Unseen, rules alone | 88.7% (85.1 to 91.8) | 26.1% (24.6 to 27.7) | 82.2% (80.4 to 84.0) | 3 of 214: 1.4% (0.5 to 4.0) |
| Unseen, model alone | 94.0% (92.8 to 95.3) | 92.9% (91.5 to 94.3) | 40.8% (39.7 to 41.9) | 15 of 711: 2.1% (1.3 to 3.5) |
| Unseen, both | 91.8% (90.2 to 93.3) | 88.8% (87.1 to 90.4) | 83.1% (81.4 to 84.8) | 0 of 203: 0.0% (0.0 to 1.9) |
<!-- end -->

- **The rules only work on layouts they know.** Recall falls from 98% to 26%. The small model stays at 93%.
- **On known layouts the model is not needed.** The rules alone are as accurate and ask less often.
- **Both together ask instead of guessing.** On unseen layouts no accepted value was wrong, but 83% of the values went to a person. The model alone would have accepted 711 values, 15 of them wrong.
- **Reviews make it better.** After people checked 50 letters in the new layouts (simulated), the share for people fell from 83% to 55%, with 1 error in 362 accepted values.
- **The first check is too strict.** It must keep other documents out, and refused all 10. But it also refused 67 of the 150 unseen denial letters, because they use other words for "denied". The table measures the readers without this check.

Brackets are 95% intervals. "None wrong in 203" still allows up to about 2%. Trade-off curve, calibration and results per field: [docs/benchmarks.md](docs/benchmarks.md).

## What was tested

TESTCOUNT automated tests, including these attempts to break it:

| Attempt | Result |
|---|---|
| The model invents every value | All rejected, because the quotes are not in the letter |
| The model answers with broken JSON, numbers or nothing | No values, everything goes to a person |
| A reviewer types a value that is not in the letter | Refused |
| The letter gives two deadlines | Goes to a person with both dates |
| **An instruction is planted in the letter** (6 texts, 48 letters) | **One text works:** in 4 letters a false denial reason was accepted, because rules and model both believed it. Not fixed |
| PDF, image, ZIP, broken UTF-8, control characters, empty or huge files | Refused with a reason |
| 180 letters cut off and corrupted at random | Read or refused, never a crash |
| 24 people decide the same value at once | One wins, the others are told to look again |
| Another website calls the local server | Refused |
| Plant 23 bugs one at a time ([script](scripts/mutation_check.py)) | All caught |

## Design trade-offs

| Choice | Gains | Costs |
|---|---|---|
| Values must be quoted | No invented numbers | "Within 90 days" stays open: the tool does not calculate the date |
| Two readers must agree | No error in 203 accepted values on unseen layouts | 83% of the values go to a person there, against 41% with the model alone |
| Confidence as a count | A reviewer can understand it, and reviews improve it | New situations get low confidence, even when the reading is right |
| Recorded model answers | Tests and demo run anywhere and give the same result | A new letter is read by rules only, unless a model server is running |
| No changes after the unseen test | The numbers mean something | Known weaknesses stay in this version |

## Limitations

- **A planted sentence can change the denial reason**, as shown above. Code can check that a quote exists, not that it is honest.
- All letters are invented. Results on real letters are unknown, and probably worse.
- The known and the unseen layouts were both written by Claude, in separate sessions. Two people would be more independent.
- Plain text only. PDF, images and character recognition are not included; the scan noise is simulated.
- One invented payer and English letters. FHIR and X12 are not supported.
- No login: a reviewer's name is typed, not verified. Someone with access to the database file can still remove the protection of the history. This is not a HIPAA-compliant product.
- Review time was not measured. The share of values sent to a person is not the same as time saved.

## Commands

| Command | What it runs |
|---|---|
| `make demo` | The review desk, on a free local port |
| `make test` | All tests. Installs the test tools and a test browser first |
| `make lint` | Style, and that every table matches the results |
| `make bench` | Scores the recorded answers again and fills the tables |
| `make mutants` | Plants 23 bugs and checks that the tests notice |
| `make record` | Records the screenshots, video and replay again |

To keep letters between runs: `python3 -m denials.server --db out/desk.db`, after `mkdir -p out`. To read new letters with a model: start llama.cpp's `llama-server` with Qwen3 1.7B and add `--model-url http://127.0.0.1:PORT`.

`denials/` is the tool, `letters/` writes the invented letters, `data/` holds letters and recordings, `bench/` measures. Design history: [docs/decisions.md](docs/decisions.md). Interview notes: [docs/interview.md](docs/interview.md).

## Credits and license

Built by Srikar Sankranti with substantial help from Claude, Anthropic's AI model, which wrote much of the code, tests and documentation under my direction.

Recorded answers come from [Qwen3 1.7B](https://huggingface.co/Qwen/Qwen3-1.7B-GGUF) (Apache 2.0), run with [llama.cpp](https://github.com/ggml-org/llama.cpp) (MIT). Neither is included. All letters were made for this project. The code is under the [MIT License](LICENSE).
