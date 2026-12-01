// Use the same scientific prose parser and KaTeX policy as the published Atlas.
"use strict";
const fs = require("node:fs");
const math = require("../../src/elvia/web/math.js");
const katex = require("../../src/elvia/web/vendor/katex/katex.min.js");

function escape(text) {
  return text.replaceAll("&", "&amp;").replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;").replaceAll('"', "&quot;");
}

// renderInto builds a fragment of escaped text, spans and rendered equations.
class Element {
  constructor(tag = "") {
    this.tag = tag;
    this.className = "";
    this.attributes = {};
    this.children = [];
  }
  get ownerDocument() { return document; }
  set textContent(value) { this.children = [escape(value)]; }
  setAttribute(name, value) { this.attributes[name] = value; }
  append(...children) { this.children.push(...children); }
  replaceChildren(...children) { this.children = children; }
  toString() {
    const body = this.children.join("");
    if (!this.tag) return body;
    const attributes = Object.entries({...this.attributes, class: this.className})
      .filter(([, value]) => value)
      .map(([key, value]) => ` ${key}="${escape(value)}"`).join("");
    return `<${this.tag}${attributes}>${body}</${this.tag}>`;
  }
}

const document = {
  createDocumentFragment: () => new Element(),
  createTextNode: escape,
  createElement: tag => new Element(tag),
};
const {nodes, replacements, output = "mathml"} = JSON.parse(fs.readFileSync(0, "utf8"));
const renderer = {
  render(tex, node, options) {
    node.replaceChildren(katex.renderToString(tex, {...options, output}));
  },
};
const result = nodes.map(([source, scientificNumbers]) => {
  const node = new Element();
  math.renderInto(node, source, {renderer, replacements, scientificNumbers});
  return node.toString();
});
process.stdout.write(JSON.stringify(result));
