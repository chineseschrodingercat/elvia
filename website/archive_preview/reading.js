"use strict";
(() => {
  function isDetails(node) {
    return Boolean(node) && (node.tagName === "DETAILS" ||
      (typeof HTMLDetailsElement !== "undefined" && node instanceof HTMLDetailsElement));
  }
  function reveal() {
    let id;
    try { id = decodeURIComponent(location.hash.slice(1)); } catch { return; }
    if (!id) return;
    const target = document.getElementById(id);
    if (!target) return;
    let changed = false;
    const sibling = document.getElementById(id + "-evidence");
    const start = isDetails(sibling) ? sibling : target;
    for (let node = start; node; node = node.parentElement) {
      if (isDetails(node) && !node.open) {
        node.open = true;
        changed = true;
      }
    }
    if (changed) target.scrollIntoView();
  }
  addEventListener("hashchange", reveal);
  reveal();
  if ("ResizeObserver" in window) {
    const observer = new ResizeObserver(entries => {
      for (const {target} of entries) {
        target.toggleAttribute("data-overflow", target.clientWidth > 0 &&
          target.scrollWidth > target.clientWidth + 1);
      }
    });
    document.querySelectorAll(".math-display").forEach(node => observer.observe(node));
  }
  let closed;
  addEventListener("beforeprint", () => {
    if (closed) return;
    closed = [...document.querySelectorAll(".reading details:not([open])")];
    for (const detail of closed) detail.open = true;
  });
  addEventListener("afterprint", () => {
    for (const detail of closed || []) detail.open = false;
    closed = null;
  });
})();
