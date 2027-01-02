"use strict";

// The script changes attributes and fills in values. Every text comes from the API or from the
// page, except those of the progress, and nothing is computed here. A value is only written with
// `textContent`, so what it says is never markup.

// The texts and the times of the progress bar. Each one has to be true for a recorded reply too.
const PROGRESO = {
  paso: 4, // points for each interval
  intervalo: 160, // milliseconds
  minimo: 4000, // how long the stage is shown, so its steps can be read
  tope: 90, // the bar waits here for the response
  topeEnVivo: 54, // and here for a real call, in the step of the model, which is the slow one
  mensajes: [
    { hasta: 15, mensaje: "Cargando el recibo…", detalle: "Comprobamos que el PDF se puede abrir." },
    { hasta: 35, mensaje: "Leyendo el recibo…", detalle: "Se extrae el texto impreso en el PDF." },
    {
      hasta: 55,
      mensaje: "Copiando los datos…",
      detalle: "La respuesta del modelo, grabada o en vivo, trae los valores y sus fragmentos de origen.",
    },
    {
      hasta: 75,
      mensaje: "Aplicando las reglas…",
      detalle: "Hasta ocho comprobaciones sobre lo que se leyó.",
    },
    { hasta: 90, mensaje: "Tomando una decisión…", detalle: "Espera un poco más." },
    { hasta: 101, mensaje: "Ya casi terminamos…", detalle: "Preparando el resultado." },
  ],
  tareas: [
    { inicio: 0, fin: 15 },
    { inicio: 15, fin: 35 },
    { inicio: 35, fin: 55 },
    { inicio: 55, fin: 75 },
    { inicio: 75, fin: 100 },
  ],
};

const STAGES = ["elegir", "progreso", "resultado"];
const DECISION_STATES = { accepted: "ok", in_review: "revision", absent: "neutro" };
const OUTCOME_STATES = { answered: "respaldada", not_in_policy: "ausente", withheld: "retenida" };

const byId = (id) => document.getElementById(id);
const copy = byId("page").dataset;

function element(tag, content, className = "") {
  const created = document.createElement(tag);
  created.className = className;
  if (Array.isArray(content)) created.append(...content);
  else created.textContent = content;
  return created;
}

function chip(state, text) {
  const created = element("span", text, "chip");
  created.dataset.estado = state;
  return created;
}

/** Split an amount in cents: 280000 is "2,800" and "00". */
function splitHundredths(integer) {
  const digits = String(integer).padStart(3, "0");
  return [digits.slice(0, -2).replace(/\B(?=(\d{3})+$)/g, ","), digits.slice(-2)];
}

const money = (cents) => `$${splitHundredths(cents).join(".")}`;
const percent = (basisPoints) => `${splitHundredths(basisPoints).join(".")}%`;

// The stages and the progress.

/** Show a stage, and take the focus to it: the button that was used is not there any more. */
function goTo(stage, target) {
  document.body.dataset.etapa = stage;
  const current = STAGES.indexOf(stage);
  document.querySelectorAll(".paso").forEach((step, position) => {
    step.dataset.estado =
      position === current ? "actual" : position < current ? "hecho" : "pendiente";
    step.setAttribute("aria-current", position === current ? "step" : "false");
  });
  target.focus({ preventScroll: true });
  byId("page").scrollIntoView();
}

function paintProgress(percentage) {
  const track = document.querySelector(".progreso__pista");
  track.style.setProperty("--avance", `${percentage}%`);
  track.setAttribute("aria-valuenow", percentage);
  const { mensaje, detalle } = PROGRESO.mensajes.find(({ hasta }) => percentage < hasta);
  const message = document.querySelector(".progreso__mensaje");
  // It is announced when it changes, and not with every step of the bar.
  if (message.textContent !== mensaje) message.textContent = mensaje;
  document.querySelector(".progreso__detalle").textContent = detalle;
  document.querySelectorAll(".tarea").forEach((task, position) => {
    const { inicio, fin } = PROGRESO.tareas[position];
    const mark = task.children[task.children.length - 1];
    const [state, text] =
      percentage >= fin
        ? ["ok", "Listo"]
        : percentage >= inicio
          ? ["curso", "En curso"]
          : ["neutro", "Pendiente"];
    mark.dataset.estado = state;
    mark.textContent = text;
  });
}

/** Move the bar up to its limit, until the response arrives. */
function startProgress(limit) {
  const started = performance.now();
  let value = 0;
  const advance = (next) => {
    if (next !== value) paintProgress(next);
    value = next;
  };
  paintProgress(value);
  const timer = setInterval(
    () => advance(Math.min(value + PROGRESO.paso, limit)),
    PROGRESO.intervalo,
  );
  return {
    stop: () => clearInterval(timer),
    /** A response that took longer than the minimum is shown at once. */
    async complete() {
      limit = 100;
      const left = PROGRESO.minimo - (performance.now() - started);
      if (left > 0) await new Promise((resolve) => setTimeout(resolve, left));
      clearInterval(timer);
      advance(100);
    },
  };
}

// What the model read, beside what the rules decided.

const messages = (reasons) => reasons.map(({ message }) => message);

function reading(value, evidence) {
  if (!value && !evidence) return [element("span", copy.nothing, "evidencia")];
  const fragment = evidence
    ? element("span", evidence, "evidencia evidencia--literal")
    : element("span", copy.no_evidence, "evidencia");
  return [element("span", value || copy.no_value, "valor"), fragment];
}

function fieldRow({ label, read, lines, decision }) {
  const printed = lines
    ? lines.map((line) => [
        [line.sat_code, line.concept, line.amount].filter(Boolean).join(" "),
        line.evidence,
      ])
    : [[read.value, read.evidence]];
  const shown = printed.length ? printed.flatMap((one) => reading(...one)) : reading(null, null);
  const heading = element("th", label);
  heading.scope = "row";
  const state = chip(DECISION_STATES[decision.status], copy[`decision_${decision.status}`]);
  const reasons = messages(decision.reasons).map((text) => element("small", text, "motivo"));
  const cells = [heading, element("td", shown, "dato"), element("td", [state, ...reasons])];
  const row = element("tr", cells);
  // The narrow layout is a grid, which drops the roles of a table unless they are written.
  [row, ...cells].forEach((part, index) => {
    part.setAttribute("role", ["row", "rowheader", "cell", "cell"][index]);
  });
  return row;
}

/** One row for each reason, with the fields that it sent to review. */
function ruleRows(receiptReasons, fields) {
  const covered = new Map(messages(receiptReasons).map((reason) => [reason, [copy.whole]]));
  const whole = new Set(covered.keys());
  for (const { label, decision } of fields) {
    for (const reason of messages(decision.reasons)) {
      if (!whole.has(reason)) covered.set(reason, [...(covered.get(reason) ?? []), label]);
    }
  }
  if (!covered.size) return [ruleRow(copy.all_accepted, [], "accepted")];
  return [...covered].map(([reason, labels]) => ruleRow(reason, labels, "in_review"));
}

function ruleRow(text, labels, status) {
  const details = labels.length ? [element("small", labels.join(", "))] : [];
  return element(
    "li",
    [
      element("span", [element("strong", text), ...details]),
      chip(DECISION_STATES[status], copy[`decision_${status}`]),
    ],
    "regla",
  );
}

const spans = (texts) => texts.map((text) => element("span", text));

function calculatedVerdict({ amount_cents, loans_cents, cap_basis_points }, status) {
  return [
    element("div", [
      element("span", copy.capacity_calculated, "veredicto__rotulo"),
      element("span", money(amount_cents), "veredicto__cifra"),
      element("span", `${copy.loans}: ${money(loans_cents)}`, "veredicto__rotulo"),
      element("span", `${copy.cap}: ${percent(cap_basis_points)}`, "veredicto__rotulo"),
    ]),
    element("div", [
      element("strong", copy[`status_${status}`]),
      element("span", copy[`next_${status}`]),
    ]),
  ];
}

function withheldVerdict({ reasons, fields }, receiptReasons) {
  const labels = fields.map(({ label }) => label).join(", ");
  return [
    element("span", copy.review, "veredicto__rotulo"),
    element("strong", copy.capacity_withheld, "veredicto__titulo"),
    ...spans(messages([...receiptReasons, ...reasons])),
    ...spans(labels ? [`${copy.in_review}: ${labels}`] : []),
  ];
}

function showReceipt({ origin, status, receipt_reasons, capacity, fields }) {
  const calculated = capacity.status === "calculated";
  byId("verdict").dataset.veredicto = calculated ? "calculada" : "revision";
  byId("verdict").replaceChildren(
    ...(calculated
      ? calculatedVerdict(capacity, status)
      : withheldVerdict(capacity, receipt_reasons)),
  );
  byId("result-origin").textContent = origin.label;
  byId("fields").replaceChildren(...fields.map(fieldRow));
  byId("rules").replaceChildren(...ruleRows(receipt_reasons, fields));
}

function quoted({ clause_number, clause_heading, clause_text, quote }) {
  return element(
    "blockquote",
    [
      element("strong", `${copy.clause} ${clause_number}. ${clause_heading}`),
      element("p", quote, "cita__literal"),
      element("p", clause_text, "cita__clausula"),
    ],
    "cita",
  );
}

function showAnswer({ origin, outcome, message, answer, citations }) {
  byId("answer").dataset.desenlace = OUTCOME_STATES[outcome];
  byId("answer-outcome").textContent = copy[`outcome_${outcome}`];
  byId("answer-origin").textContent = origin.label;
  byId("answer-text").textContent = answer ?? message;
  byId("answer-quotes").replaceChildren(...citations.map(quoted));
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

function setBusy(busy) {
  for (const button of document.querySelectorAll("button")) button.disabled = busy;
}

/** The focus alone can leave the start of a long answer out of view. */
function goToElement(target) {
  target.focus({ preventScroll: true });
  target.scrollIntoView({ block: "nearest" });
}

function refuse(id, message) {
  byId(id).textContent = message;
  goToElement(byId(id));
}

async function analyze(name, label, path, options = {}, limit = PROGRESO.tope) {
  byId("error").textContent = "";
  byId("progress-name").textContent = name;
  byId("progress-label").textContent = label;
  setBusy(true);
  const progress = startProgress(limit);
  goTo("progreso", document.querySelector(".progreso__mensaje"));
  const message = await call(path, { method: "POST", ...options }, showReceipt);
  if (message) progress.stop();
  else await progress.complete();
  setBusy(false);
  if (message) {
    goTo("elegir", byId("intro"));
    refuse("error", message);
    return;
  }
  byId("result-title").textContent = `${copy.result} ${name}`;
  goTo("resultado", byId("result-title"));
}

async function ask(question, path, options = {}, pressed = null) {
  byId("question-error").textContent = "";
  byId("answer").hidden = true;
  for (const button of document.querySelectorAll(".pregunta")) {
    button.setAttribute("aria-pressed", button === pressed);
  }
  setBusy(true);
  byId("busy").hidden = false;
  const message = await call(path, { method: "POST", ...options }, showAnswer);
  byId("busy").hidden = true;
  setBusy(false);
  if (message) {
    refuse("question-error", message);
    return;
  }
  byId("answer-question").textContent = question;
  byId("answer").hidden = false;
  goToElement(byId("answer"));
}

// The controls.

function button(className, content, work) {
  const created = element("button", content, className);
  created.type = "button";
  created.addEventListener("click", () => work(created));
  return created;
}

function sampleButton({ id, label }) {
  const content = [element("span", id, "recibo__id"), element("span", label, "recibo__etiqueta")];
  const created = button("recibo", content, () =>
    analyze(id, label, `/api/samples/${id}/analysis`),
  );
  created.dataset.recibo = id;
  return created;
}

function questionButton({ id, text }) {
  const created = button("pregunta", text, (pressed) =>
    ask(text, `/api/questions/${id}/answer`, {}, pressed),
  );
  created.dataset.pregunta = id;
  created.setAttribute("aria-pressed", "false");
  return created;
}

/** The message of a file that the server would refuse. A browser may not show its answer. */
function tooLarge(input, limit) {
  const [file] = input.files;
  return file && file.size > limit ? input.dataset.tooLarge : "";
}

function offerUpload({ pdf_bytes, xml_bytes }, limit) {
  const [pdf, xml] = [byId("pdf"), byId("xml")];
  byId("ask-upload").addEventListener("click", () => {
    if (!pdf.reportValidity()) return;
    const message = tooLarge(pdf, pdf_bytes) || tooLarge(xml, xml_bytes);
    if (message) {
      refuse("error", message);
      return;
    }
    const body = new FormData();
    body.append("pdf", pdf.files[0]);
    if (xml.files.length) body.append("xml", xml.files[0]);
    analyze(pdf.files[0].name, copy.uploaded, "/api/receipts/analysis", { body }, limit);
  });
}

function offerFreeText() {
  byId("ask-free-text").addEventListener("click", () => {
    const question = byId("free-text").value;
    const headers = { "Content-Type": "application/json" };
    ask(question, "/api/questions/answer", { headers, body: JSON.stringify({ question }) });
  });
}

function setUp({ mode, mode_label, samples, questions, upload, free_text, limits }) {
  // Both lists are built first, so half of a catalog leaves nothing on the page.
  const [receipts, asked] = [samples.map(sampleButton), questions.map(questionButton)];
  if (upload) {
    offerUpload(limits, mode === "local_live" ? PROGRESO.topeEnVivo : PROGRESO.tope);
  }
  if (free_text) offerFreeText();
  byId("mode").textContent = mode_label;
  byId("samples").replaceChildren(...receipts);
  byId("questions").replaceChildren(...asked);
  setBusy(false);
}

async function start() {
  byId("another").addEventListener("click", () => goTo("elegir", byId("intro")));
  byId("retry").addEventListener("click", () => location.reload());
  const message = await call("/api/catalog", {}, setUp);
  if (!message) return;
  byId("retry").hidden = false;
  refuse("error", message);
}

start();
