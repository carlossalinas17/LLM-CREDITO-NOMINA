// A browser with only what the page uses, to run its script against a real server of the demo.
//
// Usage: node browser.mjs <address>, with the steps of a viewer as JSON in the standard input. It
// prints what each click shows, every request that the script made, and how many times it asked to
// load the page again. It is not a browser: the layout, the focus and the content policy have to be
// checked in a real one.
//
// A step clicks a button by its id, or by the id of its receipt or question. As in a browser, one
// that is disabled, hidden or in another stage cannot be clicked.

import { readFileSync } from "node:fs";
import { basename } from "node:path";
import vm from "node:vm";

const VOID = new Set(["meta", "link", "input"]);
// The clock of the page runs faster, so a test does not wait for the steps to be read.
const SPEED = 10;

class Element {
  constructor(tag, attributes = {}) {
    this.tag = tag;
    this.id = attributes.id;
    this.className = attributes.class ?? "";
    this.hidden = "hidden" in attributes;
    this.disabled = "disabled" in attributes;
    this.required = "required" in attributes;
    this.attributes = { ...attributes };
    this.children = [];
    this.files = [];
    this.clicked = [];
    this.dataset = {};
    this.style = { setProperty: (name, value) => this.styled?.(name, value) };
    for (const [name, value] of Object.entries(attributes)) {
      const key = name.replace(/^data-/, "").replace(/-([a-z])/g, (_, letter) => letter.toUpperCase());
      if (name.startsWith("data-")) this.dataset[key] = value;
    }
  }
  get textContent() {
    return this.children.map((child) => child.textContent ?? child).join("");
  }
  set textContent(text) {
    this.children = [String(text ?? "")];
  }
  set innerHTML(markup) {
    throw new Error("a value was written as markup");
  }
  get value() {
    return this.chosen ?? "";
  }
  set value(value) {
    this.chosen = value;
  }
  setAttribute(name, value) {
    this.attributes[name] = String(value);
  }
  append(...nodes) {
    this.children.push(...nodes);
  }
  replaceChildren(...nodes) {
    this.children = nodes;
  }
  addEventListener(type, listener) {
    if (type === "click") this.clicked.push(listener);
  }
  click() {
    for (const listener of this.clicked) listener();
  }
  reportValidity() {
    return !this.required || this.files.length > 0;
  }
  focus() {}
  scrollIntoView() {}
  has(name) {
    return this.className.split(" ").includes(name);
  }
  *all() {
    yield this;
    for (const child of this.children) if (child instanceof Element) yield* child.all();
  }
  /** Only what a viewer can see: nothing hidden, and nothing of another stage. */
  *visible(stage) {
    if (this.hidden || (this.has("etapa") && !this.has(`etapa--${stage}`))) return;
    yield this;
    for (const child of this.children) if (child instanceof Element) yield* child.visible(stage);
  }
}

/** The page is written by hand, so it is read without the repairs of a real parser. */
function parse(html) {
  const open = [new Element("document")];
  for (const [, closing, tag, attributes, text] of html.matchAll(
    /<!.*?>|<(\/?)([a-z]+\d?)([^>]*)>|([^<]+)/gs,
  )) {
    if (text) open.at(-1).append(text);
    else if (closing) open.pop();
    else if (tag) {
      const pairs = attributes.matchAll(/([\w-]+)(?:="([^"]*)")?/g);
      const element = new Element(tag, Object.fromEntries([...pairs].map(([, k, v]) => [k, v ?? ""])));
      open.at(-1).append(element);
      if (!VOID.has(tag)) open.push(element);
    }
  }
  return open[0];
}

const [address] = process.argv.slice(2);
const steps = JSON.parse(readFileSync(0, "utf-8"));
const page = parse(await (await fetch(address)).text());
const find = (selector) =>
  [...page.all()].filter((element) =>
    selector.startsWith(".") ? element.has(selector.slice(1)) : element.tag === selector,
  );
const document = {
  body: find("body")[0],
  getElementById: (id) => [...page.all()].find((element) => element.id === id) ?? null,
  querySelector: (selector) => find(selector)[0] ?? null,
  querySelectorAll: find,
  createElement: (tag) => new Element(tag),
};
const byId = (id) => document.getElementById(id);
const stage = () => document.body.dataset.etapa;

// Every stage and every value of the bar since the last click.
let stages = [];
let progress = [];
let answered = false;
document.body.dataset = new Proxy(document.body.dataset, {
  set(target, name, value) {
    if (name === "etapa") stages.push(value);
    return Reflect.set(target, name, value);
  },
});
const track = document.querySelector(".progreso__pista");
track.styled = (name, value) => progress.push({ name, value, answered });

const requests = [];
let reloads = 0;
const location = { reload: () => (reloads += 1) };
let waiting = 0;
async function send(path, options = {}) {
  const { method = "GET", headers = {}, body } = options;
  requests.push({ method, path, headers, parts: body instanceof FormData ? [...body.keys()] : null });
  waiting += 1;
  try {
    return await fetch(new URL(path, address), options);
  } finally {
    answered = true;
    // The script still has to read the body and show it.
    setTimeout(() => (waiting -= 1), 50);
  }
}
async function settle() {
  do await new Promise((resolve) => setTimeout(resolve, 10));
  while (waiting || stage() === "progreso" || !byId("busy").hidden);
}

/** The texts inside an element, one for each element that holds only text. */
function lines(element) {
  const holders = [...element.visible(stage())].filter(
    ({ children }) => children.length && children.every((child) => typeof child === "string"),
  );
  return holders.map(({ textContent }) => textContent);
}

function shown() {
  const visible = [...page.visible(stage())];
  const sees = (id) => visible.includes(byId(id));
  const result = !sees("result") ? null : {
    title: byId("result-title").textContent,
    origin: byId("result-origin").textContent,
    verdict: { state: byId("verdict").dataset.veredicto, lines: lines(byId("verdict")) },
    rows: byId("fields").children.map(({ children: [name, read, decision] }) => ({
      name: name.textContent,
      read: lines(read),
      decision: lines(decision),
      chip: decision.children[0].dataset.estado,
    })),
    rules: byId("rules").children.map((rule) => ({
      lines: lines(rule),
      chip: rule.children.at(-1).dataset.estado,
    })),
  };
  const answer = !sees("answer") ? null : {
    state: byId("answer").dataset.desenlace,
    question: byId("answer-question").textContent,
    outcome: byId("answer-outcome").textContent,
    origin: byId("answer-origin").textContent,
    text: byId("answer-text").textContent,
    quotes: byId("answer-quotes").children.map(lines),
  };
  const buttons = visible.filter(({ tag }) => tag === "button");
  return {
    mode: byId("mode").textContent,
    stage: stage(),
    steps: document.querySelectorAll(".paso").map(({ dataset }) => dataset.estado),
    stages,
    progress,
    duration,
    bar: track.attributes["aria-valuenow"],
    message: document.querySelector(".progreso__mensaje").textContent,
    tasks: document.querySelectorAll(".tarea").map(({ children }) => children.at(-1).textContent),
    // The regions that announce an error, in any stage.
    error: visible.filter(({ attributes }) => attributes.role === "alert")
      .map(({ textContent }) => textContent).join(""),
    result,
    answer,
    pressed: buttons.filter(({ attributes }) => attributes["aria-pressed"] === "true")
      .map(({ dataset }) => dataset.pregunta),
    tags: [...new Set([...page.all()].map(({ tag }) => tag))],
    buttons: buttons.filter(({ disabled }) => !disabled).map(({ textContent }) => textContent),
    disabled: buttons.filter(({ disabled }) => disabled).length,
  };
}

const pageClock = {
  performance: { now: () => performance.now() * SPEED },
  setTimeout: (work, wait) => setTimeout(work, wait / SPEED),
  setInterval: (work, wait) => setInterval(work, wait / SPEED),
  clearInterval,
};
const script = await (await fetch(new URL("/static/app.js", address))).text();
vm.runInNewContext(script, { document, location, fetch: send, FormData, console, ...pageClock });
let duration = 0;
await settle();
const seen = [shown()];
for (const { set = {}, files = {}, click } of steps) {
  for (const [id, value] of Object.entries(set)) byId(id).value = value;
  for (const [id, path] of Object.entries(files)) {
    byId(id).files = [new File([readFileSync(path)], basename(path))];
  }
  const button = [...page.visible(stage())].find(
    ({ tag, id, dataset }) =>
      tag === "button" && [id, dataset.recibo, dataset.pregunta].includes(click),
  );
  if (!button) throw new Error(`${click} cannot be seen`);
  if (button.disabled) throw new Error(`${click} is disabled`);
  [stages, progress, answered] = [[], [], false];
  const started = pageClock.performance.now();
  button.click();
  await settle();
  duration = pageClock.performance.now() - started;
  seen.push(shown());
}
console.log(JSON.stringify({ requests, seen, reloads }));
