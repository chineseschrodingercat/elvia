"use strict";
(() => {
  function reveal() {
    let id;
    try { id = decodeURIComponent(location.hash.slice(1)); } catch { return; }
    const target = document.getElementById(id);
    if (!target) return;
    let changed = false;
    for (let node = target; node; node = node.parentElement) {
      if (node instanceof HTMLDetailsElement && !node.open) {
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
