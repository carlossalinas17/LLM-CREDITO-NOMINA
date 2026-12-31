"use strict";

// Every text comes from the API or from the page, and nothing is computed here. A value is only
// written with `textContent`, so what it says is never markup.

const byId = (id) => document.getElementById(id);
const copy = byId("page").dataset;

function element(tag, content, className = "") {
  const created = document.createElement(tag);
  created.className = className;
  if (Array.isArray(content)) created.append(...content);
  else created.textContent = content;
  return created;
}

const list = (texts) => texts.map((text) => element("li", text));

/** Split an amount in cents: 280000 is "2,800" and "00". */
function splitHundredths(integer) {
  const digits = String(integer).padStart(3, "0");
  return [digits.slice(0, -2).replace(/\B(?=(\d{3})+$)/g, ","), digits.slice(-2)];
}

const money = (cents) => `$${splitHundredths(cents).join(".")}`;
const percent = (basisPoints) => `${splitHundredths(basisPoints).join(".")}%`;

// What the model read, beside what the rules decided.

function row(name, read, decision) {
  const heading = element("th", name);
  heading.scope = "row";
  return element("tr", [heading, element("td", read), element("td", decision)]);
}

function reading(text, evidence) {
  if (!text) return [element("p", copy.nothing, "nothing")];
  const shown = [element("p", text, "value")];
  if (evidence) shown.push(element("p", `${copy.evidence}: ${evidence}`, "evidence"));
  return shown;
}

function decided(code, label, details) {
  return [element("p", label, `decision ${code}`), element("ul", list(details))];
}

function fieldRow({ label, read, lines, decision }) {
  const printed = lines
    ? lines.map((line) => [
        [line.sat_code, line.concept, line.amount].filter(Boolean).join(" "),
        line.evidence,
      ])
    : [[read.value, read.evidence]];
  const shown = printed.length ? printed.flatMap((one) => reading(...one)) : reading(null);
  const reasons = decision.reasons.map(({ message }) => message);
  return row(label, shown, decided(decision.status, copy[`decision_${decision.status}`], reasons));
}

function showReceipt({ status, receipt_reasons, capacity, fields }) {
  const reasons = receipt_reasons.map(({ message }) => message);
  byId("summary").replaceChildren(...list([copy[`status_${status}`], ...reasons]));
  const calculated = capacity.status === "calculated";
  const details = calculated
    ? [
        `${copy.loans}: ${money(capacity.loans_cents)}`,
        `${copy.cap}: ${percent(capacity.cap_basis_points)}`,
      ]
    : [
        ...capacity.reasons.map(({ message }) => message),
        ...capacity.fields.map(({ label }) => label),
      ];
  byId("capacity-title").textContent = copy[`capacity_${capacity.status}`];
  byId("capacity-amount").textContent = calculated ? money(capacity.amount_cents) : "";
  byId("capacity-details").replaceChildren(...list(details));
  byId("rows").replaceChildren(...fields.map(fieldRow));
}

function showAnswer({ outcome, message, answer, citations }) {
  const decision = decided(outcome, copy[`outcome_${outcome}`], message ? [message] : []);
  const quotes = citations.map((citation) =>
    row(
      `${copy.clause} ${citation.clause_number}. ${citation.clause_heading}`,
      reading(citation.quote),
      decided("accepted", copy.quote_checked, [citation.clause_text]),
    ),
  );
  byId("summary").replaceChildren();
  byId("rows").replaceChildren(row(copy.answer, reading(answer), decision), ...quotes);
}

// The requests.

/**
 * Every request is sent from here. A local mode refuses one without this header.
 * It returns the message of an error, and nothing when the answer was shown.
 */
async function call(path, options, show) {
  try {
    const headers = { "X-Requested-With": "nomina-demo", ...options.headers };
    const response = await fetch(path, { ...options, headers });
    const body = await response.json();
    if (response.ok) return show(body);
    if (body.code && body.message) return body.message;
  } catch {
    // There is no connection, or something between the page and the demo has answered.
  }
  return copy.no_response;
}

function refuse(message) {
  byId("error").textContent = message;
  byId("result").hidden = true;
}

/** The focus alone can leave the middle of a long result in view. */
function goToOutcome() {
  byId("outcome").focus({ preventScroll: true });
  byId("outcome").scrollIntoView();
}

function setBusy(busy) {
  byId("busy").hidden = !busy;
  for (const button of document.querySelectorAll("button")) button.disabled = busy;
}

async function ask(title, path, options, show) {
  refuse("");
  setBusy(true);
  const message = await call(path, { method: "POST", ...options }, (result) => {
    show(result);
    byId("result-title").textContent = title;
    byId("origin").textContent = result.origin.label;
    byId("capacity").hidden = show !== showReceipt;
    byId("result").hidden = false;
  });
  setBusy(false);
  if (message) refuse(message);
  goToOutcome();
}

// The controls.

function offerList(id, items, path, show) {
  const select = byId(id);
  for (const { id: value, text } of items) {
    const option = element("option", text);
    option.value = value;
    select.append(option);
  }
  byId(`ask-${id}`).addEventListener("click", () => {
    ask(select.selectedOptions[0].textContent, path(select.value), {}, show);
  });
}

/** The message of a file that the server would refuse. A browser may not show its answer. */
function tooLarge(input, limit) {
  const [file] = input.files;
  return file && file.size > limit ? input.dataset.tooLarge : "";
}

function offerUpload({ pdf_bytes, xml_bytes }) {
  const [pdf, xml] = [byId("pdf"), byId("xml")];
  byId("ask-upload").addEventListener("click", () => {
    if (!pdf.reportValidity()) return;
    const message = tooLarge(pdf, pdf_bytes) || tooLarge(xml, xml_bytes);
    if (message) {
      refuse(message);
      goToOutcome();
      return;
    }
    const body = new FormData();
    body.append("pdf", pdf.files[0]);
    if (xml.files.length) body.append("xml", xml.files[0]);
    ask(pdf.files[0].name, "/api/receipts/analysis", { body }, showReceipt);
  });
}

function offerFreeText() {
  byId("ask-free-text").addEventListener("click", () => {
    const question = byId("free-text").value;
    const headers = { "Content-Type": "application/json" };
    const options = { headers, body: JSON.stringify({ question }) };
    ask(question, "/api/questions/answer", options, showAnswer);
  });
}

function setUp(catalog) {
  byId("mode").textContent = catalog.mode_label;
  const samples = catalog.samples.map(({ id, label }) => ({ id, text: label }));
  offerList("sample", samples, (id) => `/api/samples/${id}/analysis`, showReceipt);
  offerList("question", catalog.questions, (id) => `/api/questions/${id}/answer`, showAnswer);
  if (catalog.upload) offerUpload(catalog.limits);
  if (catalog.free_text) offerFreeText();
}

async function start() {
  const message = await call("/api/catalog", {}, setUp);
  setBusy(false);
  if (!message) return;
  refuse(message);
  // There is nothing to ask for, so any button tries again.
  for (const button of document.querySelectorAll("button")) {
    button.addEventListener("click", () => location.reload());
  }
}

start();
