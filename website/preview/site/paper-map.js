"use strict";

// Name the paper under the pointer on the homepage map. The Atlas list offers
// the same papers to keyboard and touch readers.
(() => {
  const map = document.querySelector("[data-paper-map]");
  if (!map || !window.matchMedia("(hover: hover)").matches) return;
  let points = null;
  let requested = false;
  let nearest = null;
  const dot = document.createElement("span");
  const card = document.createElement("div");
  const title = document.createElement("strong");
  const venue = document.createElement("span");
  dot.className = "map-dot";
  card.className = "map-card";
  card.append(title, venue);
  for (const node of [dot, card]) {
    node.hidden = true;
    node.setAttribute("aria-hidden", "true");
    map.append(node);
  }
  function show(point) {
    if (point === nearest) return;
    nearest = point;
    dot.hidden = card.hidden = !point;
    map.classList.toggle("is-pointing", Boolean(point));
    if (!point) return;
    const [x, y, name, source] = point;
    title.textContent = name;
    venue.textContent = source;
    for (const node of [dot, card]) {
      node.style.left = x + "%";
      node.style.top = y + "%";
    }
    card.classList.toggle("opens-left", x > 62);
  }
  function find(event) {
    if (event.target.closest("a")) return null;
    const box = map.getBoundingClientRect();
    const x = event.clientX - box.left;
    const y = event.clientY - box.top;
    let best = null;
    let reach = 18;
    for (const point of points) {
      const distance = Math.hypot(point[0] / 100 * box.width - x, point[1] / 100 * box.height - y);
      if (distance < reach) [reach, best] = [distance, point];
    }
    return best;
  }
  map.addEventListener("pointermove", event => {
    if (points) { show(find(event)); return; }
    if (requested) return;
    requested = true;
    fetch("/atlas/paper-map.json")
      .then(response => response.ok ? response.json() : Promise.reject(new Error("The map is unavailable.")))
      .then(payload => { points = payload.points; })
      .catch(() => {});
  });
  map.addEventListener("pointerleave", () => show(null));
  map.addEventListener("click", event => {
    if (nearest && !event.target.closest("a")) location.href = "/atlas/cases/" + encodeURIComponent(nearest[4]) + ".html";
  });
})();
