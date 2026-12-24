// The review desk. State lives in `letter`; every change redraws from it.
import { api, REPLAY, recordedAt } from "./api.js";
import { drawTrust } from "./trust.js";
import { STEPS } from "./guide.js";

const $ = (id) => document.getElementById(id);
const NAMES = {
  claim_number: "Claim number", member_id: "Member ID", letter_date: "Letter date", service_date: "Service date",
  billed_amount: "Billed amount", denied_amount: "Denied amount", appeal_deadline: "Appeal deadline",
  denial_reason: "Denial reason",
};
const STATUS = { accepted: "Accepted", waiting: "Needs a person", confirmed: "Confirmed", corrected: "Corrected",
  "not stated": "Not stated" };
let options, evaluation, letter, open = null, refusal = "", typed = "", pickedReason = null, who = "", step = 0, latest = 0;

function el(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (typeof value === "boolean") node[name] = value;
    else if (value != null) node.setAttribute(name, value);
  }
  node.append(...children.filter((c) => c != null));
  return node;
}

const look = (field) => (["confirmed", "corrected", "not stated"].includes(field.status) ? "reviewed" : field.status);
const show = (field, value) => value == null ? "No value" : field === "denial_reason" ? options.reasons[value] ?? value
  : field.endsWith("amount") ? `$${Number(value).toLocaleString("en-US", { minimumFractionDigits: 2 })}` : value;

async function busy(work) {
  const mine = ++latest;
  document.body.dataset.state = "loading";
  $("problem").hidden = true;
  try {
    const result = await work();
    return mine === latest ? result : undefined; // an older answer never replaces a newer one
  } catch (problem) {
    if (mine === latest) { $("problem").textContent = problem.message; $("problem").hidden = false; }
  } finally {
    if (mine === latest) document.body.dataset.state = "ready";
  }
}

async function openLetter(work) {
  const result = await busy(work);
  if (!result) return false;
  letter = result; open = null; refusal = ""; typed = ""; pickedReason = null;
  draw();
  return true;
}

const openSample = (id) => { $("sample").value = id; return openLetter(() => api("POST", `/api/samples/${id}`)); };

async function decide(field, decision) {
  refusal = "";
  try {
    document.body.dataset.state = "loading";
    letter = await api("POST", `/api/letters/${letter.id}/fields/${field.field}`, { version: field.version, who, ...decision });
    typed = "";
  } catch (problem) {
    refusal = problem.message;
    if (problem.status === 409) letter = await api("GET", `/api/letters/${letter.id}`);
  } finally {
    document.body.dataset.state = "ready";
  }
  draw();
}

function draw() {
  drawLetter(); drawFields(); drawRecord();
}

// Where each field stands. A waiting field shows every place a reader pointed at.
function places() {
  return letter.fields.flatMap((f) => (f.status === "waiting" ? f.reading.choices.map(([a, b]) => [a, b])
    : f.start == null ? [] : [[f.start, f.end]]).map(([start, end]) => ({ start, end, field: f })));
}

function drawLetter() {
  const all = places().sort((a, b) => (a.end - a.start) - (b.end - b.start)); // the shorter place wins an overlap
  const cuts = [...new Set([0, letter.text.length, ...all.flatMap((p) => [p.start, p.end])])].sort((a, b) => a - b);
  $("letter").replaceChildren(...cuts.slice(1).map((end, i) => {
    const place = all.find((p) => p.start <= cuts[i] && end <= p.end);
    const text = softBreaks(cuts[i], end);
    if (!place) return el("span", {}, ...text);
    const { field } = place;
    return el("mark", { class: `${look(field)}${field.field === open ? " chosen" : ""}`, "data-field": field.field,
      title: `${NAMES[field.field]}: ${STATUS[field.status]}`, onclick: () => choose(field.field) }, ...text);
  }));
  $("readers").textContent = letter.readers === "both" ? "Read by rules and by a small local language model (recorded answers)."
    : "Read by rules only: there is no recorded model answer for this letter.";
}

// Line breaks that only wrap a paragraph can be dropped on a narrow screen.
function softBreaks(from, to) {
  const parts = letter.text.slice(from, to).split("\n");
  let at = from;
  return parts.flatMap((part, i) => {
    const lineStart = letter.text.lastIndexOf("\n", at + part.length - 1) + 1;
    at += part.length;
    const wraps = at - lineStart >= 58 && !letter.text.slice(lineStart, at).includes("  ") && letter.text[at + 1] !== "\n";
    at += 1;
    return i === parts.length - 1 ? [part] : [part, wraps ? el("span", { class: "soft" }, "\n") : "\n"];
  });
}

function choose(name) {
  if (document.body.dataset.state === "loading") return;
  open = open === name ? null : name; refusal = ""; typed = ""; pickedReason = null;
  draw();
}

function drawFields() {
  $("count").textContent = letter.waiting ? `${letter.waiting} of ${letter.fields.length} values need a person.`
    : "Every value is decided.";
  $("fields").replaceChildren(...letter.fields.map((f) => {
    const isOpen = f.field === open;
    return el("li", { class: isOpen ? "open" : "" },
      el("button", { class: "row", type: "button", "aria-expanded": String(isOpen), onclick: () => choose(f.field) },
        el("span", { class: "label" }, NAMES[f.field]), el("strong", {}, show(f.field, f.value)),
        el("span", { class: `status ${look(f)}` }, STATUS[f.status])),
      isOpen ? detail(f) : null);
  }));
}

function detail(f) {
  const { reading } = f;
  const parts = [];
  if (f.start != null) parts.push(el("blockquote", {}, letter.text.slice(f.start, f.end)));
  if (reading.stop) parts.push(el("p", {}, reading.stop_text));
  else parts.push(el("p", {}, `${look(f) === "reviewed" ? "Before the review: with" : "With"} the same signs, ${reading.right} of ${reading.seen} earlier values were right. `
    + `Confidence ${reading.confidence.toFixed(2)}; ${options.accept_at} is needed.`));
  if (f.status === "waiting") parts.push(form(f));
  else if (refusal) parts.push(el("p", { class: "refused", role: "alert" }, refusal));
  return el("div", { class: "detail" }, ...parts);
}

function form(f) {
  const off = REPLAY; // in the replay only the guided demo decides, and it does not use these controls
  const isReason = f.field === "denial_reason";
  const name = el("input", { name: "who", value: who, autocomplete: "off", maxlength: 80, disabled: off,
    oninput: (e) => { who = e.target.value; } });
  const quote = el("input", { name: "quote", value: typed, autocomplete: "off", disabled: off,
    oninput: (e) => { typed = e.target.value; } });
  const reasons = el("select", { name: "reason", disabled: off, onchange: (e) => { pickedReason = e.target.value; } },
    ...Object.entries(options.reasons).map(([id, text]) => el("option", { value: id }, text)));
  if (pickedReason ?? f.value) reasons.value = pickedReason ?? f.value;
  const choices = reading(f).map(([a, b, value]) => el("button", { type: "button", disabled: off,
    onclick: () => decide(f, value === f.value ? { action: "confirm" }
      : { action: "correct", quote: letter.text.slice(a, b), ...(isReason && { reason: value }) }) }, `Use \u201C${show(f.field, value)}\u201D`));
  return el("form", { onsubmit: (e) => { e.preventDefault();
    decide(f, { action: "correct", quote: quote.value, ...(isReason && { reason: reasons.value }) }); } },
    el("label", {}, "Your name (saved with the decision)", name),
    choices.length ? el("div", { class: "buttons" }, ...choices) : null,
    isReason ? el("label", {}, "Reason", reasons) : null,
    el("label", {}, "Text from the letter (select it there, or type it)", quote),
    refusal ? el("p", { class: "refused", role: "alert" }, refusal) : null,
    el("div", { class: "buttons" }, el("button", { disabled: off }, "Save this text"),
      el("button", { type: "button", disabled: off, onclick: () => decide(f, { action: "not stated" }) }, "The letter does not state it")),
    off ? el("p", { class: "note" }, "These controls work in the local app. This page replays a recording.") : null);
}
const reading = (f) => f.reading.choices;

function drawRecord() {
  $("record").replaceChildren(el("p", {}, letter.waiting
    ? `The record is not finished: ${letter.waiting} ${letter.waiting === 1 ? "value waits" : "values wait"} for a person.`
    : "The record is finished. Each value keeps its place in the letter and who decided it."));
  const rows = [...letter.history].reverse(); // newest first
  $("history").replaceChildren(
    el("thead", {}, el("tr", {}, ...["When (UTC)", "Who", "Value", "Action", "Before", "After"].map((t) => el("th", { scope: "col" }, t)))),
    el("tbody", {}, ...rows.map((h) => el("tr", { class: h.who === "automatic" ? "" : "person" },
      el("td", {}, h.at.slice(0, 19).replace("T", " ")), el("td", {}, h.who), el("td", {}, NAMES[h.field]),
      el("td", {}, h.action), el("td", {}, h.before == null ? "none" : show(h.field, h.before)),
      el("td", {}, h.after == null ? "none" : show(h.field, h.after))))));
}

// --- guided demo ---
const actions = {
  openSample,
  choose: (name) => { open = name; refusal = ""; draw(); },
  decide: async (name, decision) => {
    who = decision.who; typed = decision.quote ?? ""; pickedReason = decision.reason ?? null; open = name;
    await decide(letter.fields.find((f) => f.field === name), decision);
  },
  letter: () => letter, evaluation: () => evaluation, show,
};

async function go(number) {
  if (number > STEPS.length) { stop(); return; }
  $("guide-next").disabled = true;
  await STEPS[number - 1].run?.(actions);
  if (!$("problem").hidden) { $("guide-next").disabled = false; return; }
  step = number;
  $("guide").hidden = false;
  $("guide-count").textContent = `${REPLAY ? "Recorded replay. " : ""}Step ${number} of ${STEPS.length}`;
  $("guide-text").textContent = STEPS[number - 1].text(actions);
  $("guide-next").textContent = STEPS[number - 1].next;
  $("guide-next").disabled = false;
  if (number > 1) $("guide-next").focus({ preventScroll: true });
  const target = document.querySelector(innerWidth < 832 ? STEPS[number - 1].phone : STEPS[number - 1].look);
  target?.scrollIntoView({ block: "start", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
}
function stop() { $("guide").hidden = true; step = 0; $("start-guide").focus(); }

$("start-guide").addEventListener("click", () => { if (document.body.dataset.state !== "loading") go(1); });
$("guide-next").addEventListener("click", () => { if (document.body.dataset.state !== "loading") go(step + 1); });
$("guide-stop").addEventListener("click", stop);
$("sample").addEventListener("change", (e) => { if (step) stop(); openSample(e.target.value); });
$("file").addEventListener("change", async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  if (step) stop();
  if (await openLetter(() => api("POST", `/api/letters?name=${encodeURIComponent(file.name)}`, file))) $("sample").value = "";
  e.target.value = "";
});
document.addEventListener("selectionchange", () => {
  const picked = getSelection();
  const input = document.querySelector("#fields input[name=quote]:enabled");
  if (!input || !picked.toString().trim() || !$("letter").contains(picked.anchorNode)) return;
  typed = input.value = picked.toString().trim();
});

async function begin() {
  if (REPLAY) {
    $("replay-notice").textContent = `Recorded replay. These are saved answers from a real run on ${await recordedAt()}. Nothing is running behind this page.`;
    $("replay-notice").hidden = false;
    $("file").disabled = true;
  }
  const loaded = await busy(() => Promise.all([api("GET", "/api/options"), api("GET", "/api/evaluation")]));
  if (!loaded) { document.body.dataset.state = "error"; return; }
  [options, evaluation] = loaded;
  $("sample").replaceChildren(...options.samples.map((s) => el("option", { value: s.id }, s.title)));
  drawTrust(evaluation);
  await openSample(options.samples[0].id);
}
begin();
