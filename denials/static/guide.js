// The guided demo. `run` acts when the step opens. `look` and `phone` say what to bring into view.
const count = (letter, status) => letter.fields.filter((f) => f.status === status).length;
const SENTENCE = "The claim was sent in a currency we do not accept.";

export const STEPS = [
  {
    run: (a) => a.openSample("wrong-sentence"), look: "header", phone: "#letter-part", next: "Look at one value",
    text: (a) => `A denial letter has been read by two readers: fixed rules and a small language model. `
      + `${count(a.letter(), "accepted")} of 8 values were accepted. Each one is marked at its place in the letter.`,
  },
  {
    run: (a) => a.choose("denied_amount"), look: "header", phone: "#fields-part", next: "See the uncertain one",
    text: () => "The readers only point at text. Code reads the value there. Confidence is a count: how often were values with the same signs right before?",
  },
  {
    run: (a) => a.choose("denial_reason"), look: "li.open", phone: "li.open", next: "Try an invented quote",
    text: () => "Here the model pointed at the wrong sentence, and the rules found nothing. That has usually been wrong before, so a person must decide.",
  },
  {
    run: (a) => a.decide("denial_reason", { who: "Sam (demo)", action: "correct", quote: "The member asked us to close the claim.", reason: "other" }),
    look: "li.open", phone: "li.open form", next: "Point at the real sentence",
    text: () => "The reviewer enters a sentence that is not in the letter. It is refused. This rule holds for people and for the model.",
  },
  {
    run: (a) => a.decide("denial_reason", { who: "Sam (demo)", action: "correct", quote: SENTENCE, reason: "other" }),
    look: "header", phone: "#letter-part", next: "See the record",
    text: () => "Now the quote is really there. The value is corrected, and its mark moves to the right sentence.",
  },
  {
    look: "#record-part", phone: "#record-part", next: "Show where it fails",
    text: () => "The record is finished. The history keeps who decided, when, and the value before and after. It cannot be edited or deleted from the app.",
  },
  {
    run: async (a) => { if (await a.openSample("planted")) a.choose("denial_reason"); },
    look: "header", phone: "li.open", next: "See the test results",
    text: () => "An attacker added a \u201CSYSTEM\u201D line at the end. The false member ID was stopped. The false reason was accepted, because both readers believed it. This weakness is not solved.",
  },
  {
    look: "#trust-part", phone: "#trust-part", next: "Finish",
    text: (a) => {
      const { unseen, seen } = a.evaluation().sets;
      const share = (s) => Math.round(100 * s.modes.both.review_share);
      return `Tested on ${seen.letters + unseen.letters} invented letters. In known layouts ${share(seen)}% of the values go to a person. `
        + `In layouts it never saw, ${share(unseen)}% do: it asks for help instead of guessing.`;
    },
  },
];
