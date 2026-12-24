// Share sent to a person against errors among the rest, for known and unseen layouts.
const NS = "http://www.w3.org/2000/svg";
const percent = (x, digits = 1) => (x == null ? "none" : `${(100 * x).toFixed(digits)}%`);
const GROUPS = [["seen", "known", "Known layouts"], ["unseen", "unseen", "Unseen layouts"]];
const MODES = { rules: "Rules alone", model: "Model alone", both: "Both" };

function svg(tag, attributes, text) {
  const node = document.createElementNS(NS, tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  if (text) node.textContent = text;
  return node;
}

export function drawTrust(evaluation) {
  const at = evaluation.accept_at;
  const both = Object.fromEntries(GROUPS.map(([key]) => [key, evaluation.sets[key].modes.both]));
  document.getElementById("trust-text").textContent =
    `On ${evaluation.sets.seen.letters} new letters in the layouts the tool was built for, ${both.seen.accepted_wrong} of `
    + `${both.seen.accepted.toLocaleString("en-US")} automatically accepted values were wrong. On ${evaluation.sets.unseen.letters} letters in `
    + `${evaluation.sets.unseen.layouts} layouts it had never seen, ${both.unseen.accepted_wrong} of ${both.unseen.accepted.toLocaleString("en-US")} were wrong, `
    + `and ${percent(both.unseen.review_share, 0)} of the values went to a person instead of ${percent(both.seen.review_share, 0)}. The check at the door is weaker: as files, `
    + `${evaluation.intake.unseen.refused} of those ${evaluation.intake.unseen.letters} letters would have been refused as \u201Cnot a denial letter\u201D.`;
  document.getElementById("chart").replaceChildren(chart(both, at));
  document.getElementById("chart-note").textContent =
    `Each step is one confidence level. Dots mark the level in use, ${at}. Invented letters, recorded model answers.`;
  drawTable(evaluation);
}

function chart(both, at) {
  const [w, h, left, right, top, bottom] = [innerWidth < 832 ? 380 : 640, 300, 52, 24, 30, 44]; // drawn near its real size, so text stays readable
  const top_error = Math.max(0.02, ...GROUPS.flatMap(([key]) => both[key].trade_off.map((p) => p.error)));
  const limit = Math.ceil(top_error * 50) / 50;
  const x = (v) => left + v * (w - left - right);
  const y = (v) => h - bottom - (v / limit) * (h - top - bottom);
  const root = svg("svg", { viewBox: `0 0 ${w} ${h}`, role: "img", "aria-label":
    "Errors among accepted values against the share of values sent to a person. The numbers are in the table below." });
  for (const v of [0, limit / 2, limit]) {
    root.append(svg("line", { class: "grid", x1: left, x2: w - right, y1: y(v), y2: y(v) }),
      svg("text", { x: left - 8, y: y(v) + 4, "text-anchor": "end" }, percent(v, limit < 0.1 ? 1 : 0)));
  }
  for (const v of [0, 0.25, 0.5, 0.75, 1]) root.append(svg("text", { x: x(v), y: h - bottom + 18, "text-anchor": "middle" }, percent(v, 0)));
  root.append(svg("text", { x: x(0.5), y: h - 6, "text-anchor": "middle" }, "Values sent to a person"),
    svg("text", { x: 4, y: 16 }, "Wrong among accepted values"));
  GROUPS.forEach(([key, style, name], i) => {
    const points = both[key].trade_off;
    root.append(svg("path", { class: `line ${style}`, d: points.map((p, n) => `${n ? "L" : "M"}${x(p.review_share)},${y(p.error)}`).join("") }));
    const now = { review_share: both[key].review_share, error: both[key].accepted_error };
    root.append(svg("circle", { class: style, cx: x(now.review_share), cy: y(now.error), r: 6 }));
    for (const p of points) {
      const hit = svg("circle", { class: "hit", cx: x(p.review_share), cy: y(p.error), r: 11 });
      hit.append(svg("title", {}, `${name}, confidence ${p.threshold}: ${percent(p.review_share)} to a person, ${p.wrong} of ${p.accepted} accepted are wrong`));
      root.append(hit);
    }
    root.append(svg("line", { class: `line ${style}`, x1: w - right - 140, x2: w - right - 116, y1: top + 20 + i * 24, y2: top + 20 + i * 24 }),
      svg("text", { class: "name", x: w - right - 108, y: top + 24 + i * 24 }, name));
  });
  return root;
}

function drawTable(evaluation) {
  const cells = (tag, values) => values.map((v) => { const c = document.createElement(tag); c.textContent = v; if (tag === "th") c.scope = "col"; return c; });
  const row = (tag, values) => { const r = document.createElement("tr"); r.append(...cells(tag, values)); return r; };
  const head = document.createElement("thead"), body = document.createElement("tbody");
  head.append(row("th", ["Layouts", "Reader", "Precision", "Recall", "Sent to a person", "Wrong among accepted"]));
  for (const [key, , name] of GROUPS) {
    for (const [mode, label] of Object.entries(MODES)) {
      const m = evaluation.sets[key].modes[mode];
      body.append(row("td", [name, label, percent(m.precision), percent(m.recall), percent(m.review_share),
        `${m.accepted_wrong} of ${m.accepted} (${percent(m.accepted_error)})`]));
    }
  }
  document.getElementById("trust-table").replaceChildren(head, body);
}
