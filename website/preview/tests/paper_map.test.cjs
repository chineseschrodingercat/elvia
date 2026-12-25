"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const root = path.resolve(__dirname, "../../..");
const read = file => fs.readFileSync(path.join(root, file), "utf8");
const settle = async () => { for (let i = 0; i < 12; i++) await Promise.resolve(); };

class Node {
  constructor(tag = "div") {
    this.tagName = tag; this.children = []; this.style = {}; this.attributes = {}; this.listeners = {};
    this.className = ""; this.textContent = ""; this.hidden = false;
    this.classes = new Set();
    this.classList = {toggle: (name, on) => { on ? this.classes.add(name) : this.classes.delete(name); }};
  }
  append(...nodes) { this.children.push(...nodes); }
  setAttribute(name, value) { this.attributes[name] = value; }
  addEventListener(name, handler) { this.listeners[name] = handler; }
  getBoundingClientRect() { return {left: 0, top: 0, width: 1000, height: 500}; }
}

function openMap({hover = true, fail = false} = {}) {
  const map = new Node();
  const requests = [];
  const location = {href: "/"};
  const points = [[10, 10, "First paper", "Venue A 2025", "first"], [90, 80, "Last paper", "Venue B 2025", "last/one"]];
  vm.runInNewContext(read("website/preview/site/paper-map.js"), {
    document: {querySelector: () => map, createElement: tag => new Node(tag)},
    window: {matchMedia: () => ({matches: hover})}, location,
    fetch: url => { requests.push(url); return Promise.resolve({ok: !fail, json: () => Promise.resolve({points})}); },
  });
  const at = (x, y, link = null) => ({clientX: x, clientY: y, target: {closest: () => link}});
  return {map, requests, location, at, move: event => map.listeners.pointermove(event)};
}

test("the homepage map names and opens the paper under the pointer", async () => {
  const page = openMap();
  const [dot, card] = page.map.children;
  assert.deepEqual([dot.hidden, card.hidden, page.requests.length], [true, true, 0]);
  page.move(page.at(100, 50));
  page.move(page.at(101, 50));
  await settle();
  assert.deepEqual(page.requests, ["/atlas/paper-map.json"]);
  page.move(page.at(104, 52));
  assert.deepEqual(card.children.map(node => node.textContent), ["First paper", "Venue A 2025"]);
  assert.deepEqual([card.hidden, card.style.left, card.style.top], [false, "10%", "10%"]);
  assert.ok(!card.classes.has("opens-left"));
  page.move(page.at(897, 401));
  assert.equal(card.children[0].textContent, "Last paper");
  assert.ok(card.classes.has("opens-left"), "a card near the right edge opens inwards");
  page.map.listeners.click(page.at(897, 401));
  assert.equal(page.location.href, "/atlas/cases/last%2Fone.html");
});

test("the homepage map stays quiet between papers, over links, on touch screens and offline", async () => {
  const page = openMap();
  page.move(page.at(100, 50));
  await settle();
  page.move(page.at(500, 250));
  assert.equal(page.map.children[1].hidden, true);
  page.move(page.at(100, 50, {}));
  assert.equal(page.map.children[1].hidden, true);
  page.map.listeners.click(page.at(100, 50));
  assert.equal(page.location.href, "/");
  assert.deepEqual(openMap({hover: false}).map.children, []);
  const offline = openMap({fail: true});
  offline.move(offline.at(100, 50));
  await settle();
  offline.move(offline.at(100, 50));
  assert.equal(offline.requests.length, 1);
  assert.equal(offline.map.children[1].hidden, true);
});

test("the three named pins mark their papers and lead to the worked arguments", () => {
  const home = read("website/preview/site/index.html");
  const guide = read("website/preview/site/exemplary-cases.html");
  const css = read("website/preview/site/home.css");
  const {frame, positions} = JSON.parse(read("website/paper-map.json"));
  const pins = [...home.matchAll(/<a\b[^>]*class="[^"]*\bmap-pin\b[^"]*"[^>]*>/g)].map(match => match[0]);
  assert.equal(pins.length, 3);
  assert.ok(home.includes("Region names are approximate."));
  for (const pin of pins) {
    const anchor = pin.match(/href="\/exemplary-cases\.html#([\w-]+)"/)[1];
    const article = guide.match(new RegExp(`<article id="${anchor}"[^>]*data-case-id="([^"]+)"`));
    const rule = css.match(new RegExp(`\\.pin-${anchor} \\{ left: ([\\d.]+)%; top: ([\\d.]+)%; \\}`));
    positions[article[1]].forEach((value, axis) => {
      assert.ok(Math.abs(value / frame[axis] * 100 - rule[axis + 1]) < 0.02, `${anchor} moved on the map`);
    });
  }
});
