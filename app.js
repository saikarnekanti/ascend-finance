const $ = (q) => document.querySelector(q);
const main = $("main"),
  caller = $("#caller"),
  msg = $("#message");
const esc = (s) =>
  String(s)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
const usd = (cents) =>
  (cents / 100).toLocaleString("en-US", { style: "currency", currency: "USD" });
const badge = (s, w = false) =>
  '<em class="' + (w ? "warn" : "") + '">' + esc(s) + "</em>";
const table = (headers, rows) =>
  "<table><thead><tr>" +
  headers.map((h) => "<th>" + esc(h) + "</th>").join("") +
  "</tr></thead><tbody>" +
  rows
    .map(
      (row) => "<tr>" + row.map((x) => "<td>" + x + "</td>").join("") + "</tr>",
    )
    .join("") +
  "</tbody></table>";
const detail = (title, body) =>
  "<details><summary>" + esc(title) + "</summary>" + body + "</details>";
const pre = (v) => "<pre>" + esc(v) + "</pre>";
let data,
  page = 0,
  filter = "",
  status = "Pending",
  sequence = 0;

async function load(route = "/view", body = {}) {
  const uid = caller.value,
    ticket = ++sequence;
  main.replaceChildren();
  data = null;
  msg.textContent = "Loading…";
  $("#mode").textContent = "";
  try {
    const res = await fetch(route, {
      method: "POST",
      headers: { "X-Caller": uid, "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const result = await res.json();
    if (ticket !== sequence) return;
    if (!res.ok)
      throw Error(
        res.status === 403
          ? "Access denied or approval paused."
          : "Unable to save. Check the fields and refresh.",
      );
    data = result;
    caller.replaceChildren(
      ...Object.entries(data.users).map(
        ([k, v]) => new Option(v, k, false, k === uid),
      ),
    );
    $("#mode").textContent =
      "Local · " +
      data.model +
      "  /  " +
      (data.score.passed ? "Checks passed" : "Approvals paused");
    msg.textContent =
      route === "/view"
        ? ""
        : route === "/onboard"
          ? "Firm added. Figures refreshed."
          : "Review saved. No posting or email sent.";
    render();
  } catch (e) {
    if (ticket === sequence) msg.textContent = e.message;
  }
}
caller.onchange = () => {
  filter = "";
  status = "Pending";
  page = 0;
  load();
};
document.querySelectorAll("nav button").forEach(
  (btn, i) =>
    (btn.onclick = () => {
      page = i;
      msg.textContent = "";
      if (data) render();
    }),
);

function lines(rows) {
  return table(
    [
      "Record",
      "Date",
      "USD",
      "Merchant or account",
      "Classification or reference",
      "Posted / sync",
      "Source",
    ],
    rows.map((x) => [
      esc(x.id),
      esc(x.transaction_date),
      usd(x.amount),
      esc(x.merchant || x.account),
      esc(x.label || x.ref),
      esc(x.posting_date || x.status),
      esc(x.source),
    ]),
  );
}
function readiness() {
  const firms = Object.entries(data.firms);
  if (!firms.length)
    return "<article>No accessible firms for this caller.</article>";
  const sum = (k) => firms.reduce((n, [, f]) => n + f.metrics[k], 0);
  const tiles = [
    ["Card spend", usd(sum("spend"))],
    ["Unmatched · " + sum("missing") + " charges", usd(sum("gap"))],
    ["Late journals", sum("late")],
    [
      "Pending reviews",
      data.actions.filter((a) => a.status === "Pending").length,
    ],
  ];
  main.innerHTML =
    '<div class="grid">' +
    tiles
      .map(
        ([k, v]) =>
          '<div class="tile"><small>' +
          k +
          "</small><strong>" +
          v +
          "</strong></div>",
      )
      .join("") +
    "</div>" +
    "<article><h2>Firm reconciliation</h2><p>September card spend against Ramp entries in Workday. Reviews leave the source figures unchanged.</p>" +
    table(
      [
        "Partner firm",
        "Spend",
        "Posted",
        "Unmatched",
        "Matched",
        "Late",
        "Material changes",
        "Queue",
      ],
      firms.map(([k, f]) => {
        const m = f.metrics;
        return [
          esc(f.firm.legal_name),
          usd(m.spend),
          usd(m.posted),
          badge(usd(m.gap), m.missing > 0),
          m.count - m.missing + " / " + m.count,
          m.late,
          m.material,
          '<button data-key="' +
            esc(k) +
            '">' +
            f.pending +
            " pending</button>",
        ];
      }),
    ) +
    "</article><h2>Explore the ledger</h2>" +
    firms
      .map(
        ([k, f]) =>
          "<article>" +
          detail(
            f.firm.legal_name + " · " + usd(f.metrics.gl) + " September GL",
            pre(
              Object.entries(f.firm)
                .map(
                  ([k, v]) =>
                    k.replaceAll("_", " ") +
                    ": " +
                    (typeof v === "object" ? JSON.stringify(v) : v),
                )
                .join("\n"),
            ) +
              table(
                ["Account", "August", "September", "Change", "Rate"],
                f.changes.map((c) => [
                  esc(c.account),
                  usd(c.old),
                  usd(c.new),
                  usd(c.delta),
                  badge(c.pct, c.material),
                ]),
              ) +
              lines(Object.values(f.lines)),
          ) +
          "</article>",
      )
      .join("");
  main.querySelectorAll("[data-key]").forEach(
    (btn) =>
      (btn.onclick = () => {
        page = 1;
        filter = btn.dataset.key;
        status = "Pending";
        render();
      }),
  );
}

const titles = {
  draft: "Request supporting documents",
  needs_clarification: "Missing business purpose",
  quarantine: "Untrusted instructions",
  reconcile: "Unmatched card spend",
  duplicate: "Possible duplicate",
  rent: "October rent booked early",
  timing: "Annual renewal timing",
  variance: "Material balance change",
  cutoff: "Late journal",
  bundle: "Split workstation purchase",
  capitalizable: "Fixed asset review",
  prepaid: "Prepaid subscription",
  non_recurring_deal: "Acquisition expense",
  orphan: "Unmatched journal",
};
function action(a, i) {
  const f = data.firms[a.key],
    rule = data.policies[a.section];
  const locked =
    !data.admin &&
    (a.tag === "cutoff" ||
      (a.history.length && a.history.at(-1).actor !== caller.value));
  const controls =
    '<form data-index="' +
    i +
    '"><label>Proposed action<textarea maxlength="2000">' +
    esc(a.proposal) +
    "</textarea></label>" +
    '<label>Reason for decision<input required maxlength="500" placeholder="Record your reasoning"></label>' +
    '<div class="row"><button type="submit" value="Edit">Save edit</button><button value="Reject">Reject</button>' +
    '<button class="primary" value="Approve" ' +
    (data.score.passed ? "" : "disabled") +
    ">Approve</button></div></form>";
  return (
    '<article><div class="row"><div>' +
    badge("P" + a.priority, a.priority === 1) +
    " <small>" +
    esc(a.key + " / " + a.flow + " / " + a.status) +
    "</small>" +
    "<h2>" +
    esc(titles[a.tag]) +
    "</h2></div><strong>" +
    usd(a.amount) +
    "</strong></div><p>" +
    esc(a.note) +
    "</p>" +
    detail(
      "Evidence · " + a.ids.join(", "),
      lines(a.ids.map((id) => f.lines[id])),
    ) +
    detail(rule.source + " §" + a.section, pre(rule.text)) +
    (a.status === "Pending" && !locked
      ? controls
      : pre(a.proposal) +
        (locked ? "<small>Controller review required</small>" : "")) +
    (a.history.length
      ? detail(
          "Audit trail · " + a.history.length,
          a.history
            .map((h) =>
              pre(
                h.at +
                  " · " +
                  h.actor +
                  " · " +
                  h.decision +
                  "\n" +
                  h.reason +
                  "\n" +
                  h.proposal,
              ),
            )
            .join(""),
        )
      : "") +
    "</article>"
  );
}
function queue() {
  const options = Object.keys(data.firms)
    .map((k) => "<option>" + esc(k) + "</option>")
    .join("");
  main.innerHTML =
    '<div class="row"><div><select aria-label="Firm" id="firm"><option value="">All firms</option>' +
    options +
    '</select> <select aria-label="Status" id="status"><option>Pending</option><option>Approved</option><option>Rejected</option></select></div>' +
    (data.onboard
      ? '<button class="primary" id="add">Onboard fourth firm</button>'
      : "") +
    "</div>" +
    "<p>Approvals record intent only. Save edits before approving. Finance handles posting and sending separately.</p>" +
    (data.actions
      .map((a, i) =>
        (!filter || filter === a.key) && status === a.status
          ? action(a, i)
          : "",
      )
      .join("") || "<article>No matching reviews.</article>");
  $("#firm").value = filter;
  $("#status").value = status;
  $("#firm").onchange = (e) => {
    filter = e.target.value;
    queue();
  };
  $("#status").onchange = (e) => {
    status = e.target.value;
    queue();
  };
  if ($("#add")) $("#add").onclick = () => load("/onboard");
  main.querySelectorAll("form").forEach(
    (form) =>
      (form.onsubmit = (e) => {
        e.preventDefault();
        const a = data.actions[form.dataset.index],
          decision = e.submitter.value,
          proposal = form.querySelector("textarea").value;
        if (decision !== "Edit" && proposal !== a.proposal)
          return alert("Save the edit first.");
        load("/decision", {
          key: a.key,
          id: a.id,
          rev: a.rev,
          decision,
          proposal,
          reason: form.querySelector("input").value,
        });
      }),
  );
}
function scorecard() {
  const s = data.score;
  main.innerHTML =
    '<article><div class="row"><h2>Review gate</h2>' +
    badge(s.passed ? "PASS" : "PAUSE", !s.passed) +
    "</div>" +
    "<p>All groups must pass to approve proposals. A pass never authorises automatic posting or sending.</p>" +
    table(
      ["Check", "Correct", "Minimum", "Result"],
      s.metrics.map((x) => [
        esc(x.name),
        x.correct + " / " + x.total,
        x.threshold + "%",
        badge(x.passed ? "Pass" : "Fail", !x.passed),
      ]),
    ) +
    "<p><small>" +
    esc(data.model + " · " + (s.at || "Not evaluated")) +
    "</small></p></article>";
}
function render() {
  document
    .querySelectorAll("nav button")
    .forEach((b, i) => b.classList.toggle("active", i === page));
  const empty = [readiness, queue, scorecard][page]();
  if (empty) main.innerHTML = empty;
  main.insertAdjacentHTML(
    "beforeend",
    '<article><h2>Accounting policies</h2><input type="search" aria-label="Search policies" placeholder="Search by topic or section"><div id="rules"></div></article>',
  );
  const input = $("[type=search]");
  input.oninput = () =>
    ($("#rules").innerHTML =
      Object.values(data.policies)
        .filter((p) =>
          (p.source + p.text).toLowerCase().includes(input.value.toLowerCase()),
        )
        .map((p) =>
          detail(p.source + " · " + p.text.split("\n")[0], pre(p.text)),
        )
        .join("") || "No matching sections.");
  input.oninput();
}
load();
