// A browser with only what the page uses, to run its script against a real server of the demo.
//
// Usage: node browser.mjs <address>, with the steps of a viewer as JSON in the standard input. It
// prints what each click shows, every request that the script made, and how many times it asked to
// load the page again. It is not a browser: the layout, the focus and the content policy have to be
// checked in a real one.

import { readFileSync } from "node:fs";
import { basename } from "node:path";
import vm from "node:vm";

const VOID = new Set(["meta", "link", "input"]);

class Element {
  constructor(tag, attributes = {}) {
    this.tag = tag;
    this.id = attributes.id;
    this.hidden = "hidden" in attributes;
    this.disabled = "disabled" in attributes;
    this.required = "required" in attributes;
    this.children = [];
    this.files = [];
    this.clicked = [];
    this.dataset = {};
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
  get selectedOptions() {
    const options = this.children.filter((child) => child.tag === "option");
    return [options.find((option) => option.value === this.chosen) ?? options[0]];
  }
  get value() {
    return this.tag === "select" ? this.selectedOptions[0].value : (this.chosen ?? "");
  }
  set value(value) {
    this.chosen = value;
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
  *all() {
    yield this;
    for (const child of this.children) if (child instanceof Element) yield* child.all();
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
const document = {
  getElementById: (id) => [...page.all()].find((element) => element.id === id) ?? null,
  querySelectorAll: (tag) => [...page.all()].filter((element) => element.tag === tag),
  createElement: (tag) => new Element(tag),
};
const byId = (id) => document.getElementById(id);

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
    // The script still has to read the body and show it.
    setTimeout(() => (waiting -= 1), 50);
  }
}
async function settle() {
  do await new Promise((resolve) => setTimeout(resolve, 10));
  while (waiting || !byId("busy").hidden);
}

function shown() {
  const list = (id) => byId(id).children.map((item) => item.textContent);
  const lines = (cell) =>
    [...cell.all()].filter(({ tag }) => tag === "p" || tag === "li").map((line) => line.textContent);
  const result = byId("result").hidden ? null : {
    title: byId("result-title").textContent,
    origin: byId("origin").textContent,
    summary: list("summary"),
    capacity: byId("capacity").hidden ? null : {
      title: byId("capacity-title").textContent,
      amount: byId("capacity-amount").textContent,
      details: list("capacity-details"),
    },
    rows: byId("rows").children.map(({ children: [name, read, decision] }) => ({
      name: name.textContent,
      read: lines(read),
      decision: lines(decision),
    })),
  };
  return {
    mode: byId("mode").textContent,
    error: byId("error").textContent,
    result,
    tags: [...new Set([...page.all()].map(({ tag }) => tag))],
    enabled: document.querySelectorAll("button").filter((button) => !button.disabled).length,
  };
}

const script = await (await fetch(new URL("/static/app.js", address))).text();
vm.runInNewContext(script, { document, location, fetch: send, FormData, console });
await settle();
const seen = [shown()];
for (const { set = {}, files = {}, click } of steps) {
  for (const [id, value] of Object.entries(set)) byId(id).value = value;
  for (const [id, path] of Object.entries(files)) {
    byId(id).files = [new File([readFileSync(path)], basename(path))];
  }
  if (byId(click).disabled) throw new Error(`${click} is disabled`);
  byId(click).click();
  await settle();
  seen.push(shown());
}
console.log(JSON.stringify({ requests, seen, reloads }));
