/* Offline UI. Record prose uses explicit, revision-checked TeX presentation. */
"use strict";
(() => {
  const compact = Boolean(window.ELVIA_DISCOVERY);
  const data = compact ? window.ELVIA_DISCOVERY : window.ELVIA_DATA;
  const labels = {
    candidate_issue: "Candidate issue",
    scope_clarification: "Scope clarification",
    no_issue_found: "No issue in scope",
    known_issue_reproduced: "Known issue reproduced",
    needs_evidence: "Needs Evidence"
  };
  const $ = id => document.getElementById(id);
  const create = (tag, text, className) => {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (className) node.className = className;
    return node;
  };
  if (!data || !Array.isArray(data.records) || (compact &&
      (data.format_version !== "1" || data.payload_kind !== "discovery" || !/^[a-f0-9]{64}$/.test(data.collection_id)))) {
    $("result-count").textContent = "Record data unavailable. Please download a complete site build.";
    return;
  }
  const {assessment, sortByTitle, labels: severityLabels} = window.ELVIA_ASSESSMENT;
  const records = sortByTitle(data.records);
  const recordsById = new Map(records.map(record => [record.case_id, record]));
  let searchData = compact ? null : data;
  let searchLoad = null;
  let searchTimer = null;
  let renderRequest = 0;
  const caseLoads = new Map();
  function matchesPayload(payload, kind) {
    return payload && payload.format_version === "1" && payload.payload_kind === kind &&
      payload.collection_id === data.collection_id && Array.isArray(payload.records);
  }
  // Script loading also works in an exported file:// Atlas, without fetch.
  function loadPayload(path, read, validate) {
    return new Promise((resolve, reject) => {
      const script = create("script");
      script.src = path + "?collection=" + encodeURIComponent(data.collection_id);
      script.async = true;
      script.addEventListener("load", () => {
        script.remove();
        try {
          const payload = read();
          if (!validate(payload)) throw new Error("The requested data does not match this collection.");
          resolve(payload);
        } catch (error) { reject(error); }
      });
      script.addEventListener("error", () => {
        script.remove();
        reject(new Error("The requested data could not be loaded."));
      });
      document.head.append(script);
    });
  }
  function loadSearch() {
    if (searchData) return Promise.resolve(searchData);
    if (!searchLoad) {
      searchLoad = loadPayload("search-data.js", () => window.ELVIA_SEARCH_DATA, payload =>
        matchesPayload(payload, "search") && payload.records.length === records.length &&
        new Set(payload.records.map(record => record.case_id)).size === records.length &&
        payload.records.every(record => recordsById.has(record.case_id) &&
          recordsById.get(record.case_id).revision === record.revision)
      ).then(payload => {
        // Decode and validate before declaring search ready; corrupt sequences
        // follow the same visible retry path as a failed script download.
        searchIndex = makeSearchIndex(payload);
        searchData = payload;
        return payload;
      }).catch(error => { searchLoad = null; throw error; });
    }
    return searchLoad;
  }
  function loadCase(record) {
    if (!caseLoads.has(record.case_id)) {
      caseLoads.set(record.case_id, loadPayload(
        "cases/" + encodeURIComponent(record.case_id) + ".data.js",
        () => window.ELVIA_CASE_DATA?.[record.case_id],
        payload => matchesPayload(payload, "case") && payload.case_id === record.case_id &&
          payload.revision === record.revision && payload.records.length === 1 &&
          payload.records[0].case_id === record.case_id && payload.records[0].revision === record.revision
      ).catch(error => { caseLoads.delete(record.case_id); throw error; }));
    }
    return caseLoads.get(record.case_id);
  }
  function clearSearchTimer() {
    if (searchTimer !== null) clearTimeout(searchTimer);
    searchTimer = null;
  }
  function searchMessage(message, retry = false) {
    $("case-list").replaceChildren();
    $("case-list").setAttribute("aria-busy", String(!retry));
    $("result-count").textContent = message;
    $("sort-caption").textContent = "Best match";
    $("empty").hidden = true;
    for (const suffix of ["", "-bottom"]) {
      const status = $("page-status" + suffix);
      if (status) status.textContent = retry ? "Search unavailable" : "Searching…";
      for (const name of ["previous-page", "next-page"]) {
        const button = $(name + suffix);
        if (button) button.disabled = true;
      }
    }
    if (retry) {
      const button = create("button", "Retry search", "text-button");
      button.type = "button";
      button.addEventListener("click", render);
      $("case-list").append(button);
    }
  }
  const fieldLabels = ["Mathematics", "Biological science", "Computer science", "Chemistry", "Others"];
  const researchField = record => {
    const value = data.research_fields && data.research_fields[record.case_id];
    return fieldLabels.includes(value) ? value : "Others";
  };
  let searchIndex = null;
  function makeSearchIndex(payload) {
    return window.ELVIA_SEARCH.createIndex(sortByTitle(payload.records), {
      caseNotes: payload.case_notes, reader: payload.reader, searchProjection: payload.search_projection,
      extraTerms: record => [assessment(record).label, labels[record.audit.outcome], researchField(record)]
    });
  }
  function search(query) {
    if (!query) return records.map(record => ({record}));
    searchIndex ||= makeSearchIndex(searchData);
    return searchIndex.search(query).map(match => ({...match, record: recordsById.get(match.record.case_id)}));
  }
  // Each row shows where its paper lies on the map of the collection. The list
  // reads in full without the optional positions.
  const places = new Map();
  let shownPlaces = [];
  function drawPlace({node, record}) {
    const place = places.get(record.case_id);
    if (!place) return;
    const pin = create("span", undefined, "case-pin");
    pin.style.left = place[0] + "%";
    pin.style.top = place[1] + "%";
    node.append(pin);
  }
  function loadPlaces() {
    if (typeof fetch !== "function" || location.protocol === "file:") return;
    fetch("paper-map.json")
      .then(response => response.ok ? response.json() : Promise.reject(new Error("The map is unavailable.")))
      .then(({frame: [width, height], thumbnail: [left, top, across, down], points}) => {
        for (const [x, y, , , id] of points) {
          places.set(id, [(x * width - left * 100) / across, (y * height - top * 100) / down]);
        }
        shownPlaces.forEach(drawPlace);
      })
      .catch(() => {});
  }
  const pageSizes = [5, 10, 15, 20];
  let pageSize = 10;
  let currentPage = 1;
  $("page-size").value = String(pageSize);
  const renderProse = (payload, tag, text, record, className) => {
    const node = create(tag, undefined, className);
    const presentation = payload.presentation && payload.presentation[record.case_id];
    if (window.ELVIA_MATH) {
      window.ELVIA_MATH.renderInto(node, text, {
        replacements: presentation && presentation.revision === record.revision ? presentation.replacements : [],
        renderer: window.katex
      });
    } else node.textContent = text;
    return node;
  };
  const prose = (...args) => renderProse(data, ...args);
  document.querySelectorAll("[data-math]").forEach(node => {
    if (window.ELVIA_MATH) window.ELVIA_MATH.renderInto(node, node.textContent, {renderer: window.katex});
  });
  const dialog = $("case-dialog");
  let lastTrigger = null;
  let activeCase = null;
  let caseRequest = 0;
  const pretty = value => value.replaceAll("_", " ");
  const safeExternal = url => {
    try {
      const parsed = new URL(url);
      return parsed.protocol === "https:" && !parsed.username && !parsed.password ? parsed.href : null;
    } catch { return null; }
  };
  const evidenceRoot = record => "evidence/" + encodeURIComponent(record.case_id) + "/";
  const artifactURL = (record, path) => evidenceRoot(record) + path.split("/").map(encodeURIComponent).join("/");
  const link = (label, href, download = false) => {
    const anchor = create("a", label);
    anchor.href = href;
    if (download) anchor.setAttribute("download", "");
    else if (href.startsWith("https:")) anchor.rel = "noopener noreferrer";
    return anchor;
  };
  const authorAssessmentKeys = {
    "Major": "major",
    "Minor": "minor",
    "Needs evidence": "needs_evidence",
    "No issue found": "no_issue_found"
  };
  const authorRevisions = new Map();
  const effectiveAssessment = record => {
    const rev = authorRevisions.get(record.case_id);
    const key = rev && authorAssessmentKeys[rev.assessment];
    return key ? {key, label: severityLabels[key]} : assessment(record);
  };
  const tag = record => {
    const rating = effectiveAssessment(record);
    const badge = create("span", rating.label, "severity-tag " + rating.key);
    badge.setAttribute("aria-label", (authorRevisions.has(record.case_id) ? "ELVIA assessment: " : "Preliminary assessment: ") + rating.label);
    return badge;
  };
  $("count-total").textContent = String(records.length).padStart(2, "0");
  for (const severity of Object.keys(severityLabels)) {
    $("count-" + severity).textContent = String(records.filter(r => assessment(r).key === severity).length).padStart(2, "0");
  }
  const venues = [...new Set(records.map(r => r.audit.venue))].sort();
  venues.forEach(venue => {
    const option = create("option", venue);
    option.value = venue;
    $("venue").append(option);
  });
  function readFilters() {
    const params = new URLSearchParams(location.search);
    $("search").value = params.get("q") || "";
    for (const [id, allowed] of [["field", fieldLabels], ["venue", venues], ["outcome", Object.keys(labels)], ["severity", Object.keys(severityLabels)]]) {
      const value = params.get(id) || "";
      $(id).value = allowed.includes(value) ? value : "";
    }
  }
  function writeFilters() {
    const params = new URLSearchParams(location.search);
    for (const [key, id] of [["q", "search"], ["field", "field"], ["venue", "venue"], ["outcome", "outcome"], ["severity", "severity"]]) {
      const value = $(id).value.trim();
      if (value) params.set(key, value);
      else params.delete(key);
    }
    const query = params.toString();
    history.replaceState(null, "", (location.pathname || "/atlas/") + (query ? "?" + query : "") + (location.hash || ""));
  }
  readFilters();
  function render() {
    clearSearchTimer();
    const request = ++renderRequest;
    const query = $("search").value.trim();
    const moreCount = $("more-filters-count");
    if (moreCount) {
      const active = ["venue", "outcome"].filter(id => $(id).value).length;
      moreCount.textContent = active ? ` (${active} active)` : "";
      moreCount.hidden = active === 0;
    }
    if (query && !searchData) {
      searchMessage("Loading search…");
      loadSearch().then(() => {
        if (request === renderRequest) render();
      }, () => {
        if (request === renderRequest) searchMessage("Search could not be loaded. Please try again.", true);
      });
      return;
    }
    $("case-list").setAttribute("aria-busy", "false");
    const venue = $("venue").value;
    const outcome = $("outcome").value;
    const severity = $("severity").value;
    const field = $("field").value;
    const matches = search(query).filter(({record: r}) =>
      (!venue || r.audit.venue === venue) && (!outcome || r.audit.outcome === outcome) &&
      (!severity || effectiveAssessment(r).key === severity) && (!field || researchField(r) === field));
    const selected = matches.map(match => match.record);
    const matchById = new Map(matches.map(match => [match.record.case_id, match]));
    $("sort-caption").textContent = query ? "Best match" : "Title · A–Z";
    const pageCount = Math.ceil(selected.length / pageSize);
    currentPage = Math.max(1, Math.min(currentPage, pageCount || 1));
    const start = (currentPage - 1) * pageSize;
    const visible = selected.slice(start, start + pageSize);
    $("case-list").replaceChildren();
    $("result-count").textContent = selected.length
      ? `${start + 1}–${start + visible.length} of ${selected.length} cases shown${selected.length === records.length ? "" : ` (${records.length} total)`}`
      : `0 of ${records.length} cases shown`;
    for (const suffix of ["", "-bottom"]) {
      $("page-status" + suffix).textContent = pageCount ? `Page ${currentPage} of ${pageCount}` : "No matching records";
      $("previous-page" + suffix).disabled = currentPage === 1 || pageCount === 0;
      $("next-page" + suffix).disabled = currentPage >= pageCount;
    }
    $("empty").hidden = selected.length !== 0;
    shownPlaces = [];
    visible.forEach(record => {
      const row = create("article", undefined, "case-row");
      const place = create("div", undefined, "case-place");
      place.append(create("span", String(records.indexOf(record) + 1).padStart(2, "0"), "case-number"));
      shownPlaces.push({node: place, record});
      drawPlace(shownPlaces.at(-1));
      row.append(place);
      const main = create("div");
      main.append(create("p", `${record.audit.venue} ${record.audit.year}, ${researchField(record)}${record.revision > 1 ? `, version ${record.revision}` : ""}`, "case-meta"));
      const title = prose("a", record.source.title, record, "case-title");
      title.href = "cases/" + encodeURIComponent(record.case_id) + ".html";
      const note = data.case_notes && data.case_notes[record.case_id];
      const authorRev = authorRevisions.get(record.case_id);
      const summary = authorRev
        ? `Author revision by ${authorRev.author}${authorRev.version ? ` (${authorRev.version})` : ""} · Current ELVIA assessment: ${effectiveAssessment(record).label}. Preliminary v${record.revision} analysis retained on the case page.`
        : (window.ELVIA_CASE_NOTES?.briefPoints?.(record, undefined, note).join(" ") || record.audit.summary);
      main.append(title, authorRev ? create("p", summary, "case-summary case-revision-summary") : prose("p", summary, record, "case-summary"));
      const match = matchById.get(record.case_id);
      if (query && match) {
        const explanation = create("p", match.explanation, "search-match");
        const matchedProblem = data.case_notes?.[record.case_id]?.problems?.[match.problemIndex - 1];
        if (match.problemIndex && matchedProblem?.assessment !== "not_issue" && matchedProblem?.severity !== "no_issue_found") {
          explanation.append(create("span", " "), link("Read Problem " + (match.problemDisplayNumber || match.problemIndex),
            title.href + "#problem-" + match.problemIndex));
        }
        main.append(explanation);
      }
      const side = create("div", undefined, "case-side");
      const state = create("div");
      state.append(tag(record), create("p", authorRevisions.has(record.case_id) ? "Author revision · Independent review pending" : "Independent review pending", "case-state"));
      const availability = create("div");
      state.append(availability);
      window.ELVIA_PAPER_STATUS?.attach(availability, record.case_id, true);
      side.append(state);
      row.append(main, side);
      $("case-list").append(row);
    });
  }
  function section(parent, title) {
    const node = create("section", undefined, "detail-section");
    node.append(create("h3", title));
    parent.append(node);
    return node;
  }
  function show(record, data) {
    const prose = (...args) => renderProse(data, ...args);
    const paragraph = (parent, text, label) => {
      if (label) parent.append(prose("p", label, record, "detail-label"));
      parent.append(prose("p", text, record));
    };
    const list = (parent, values) => {
      const ul = create("ul");
      values.forEach(value => ul.append(prose("li", value, record)));
      parent.append(ul);
    };
    activeCase = record.case_id;
    const content = $("detail-content");
    content.replaceChildren();
    content.setAttribute("aria-busy", "false");
    content.append(create("p", `${record.audit.venue} ${record.audit.year}`, "detail-publication"));
    const badges = create("div", undefined, "case-badges");
    if (!["no_issue_found", "scope_clarification"].includes(record.audit.outcome)) badges.append(tag(record));
    const reviewStatus = record.adjudication.status === "pending" ? "Independent review pending" : pretty(record.adjudication.status);
    badges.append(create("span", reviewStatus.charAt(0).toUpperCase() + reviewStatus.slice(1), "review-status-tag"));
    content.append(badges);
    const title = prose("h2", record.source.title, record);
    title.id = "detail-title";
    content.append(title);
    const entry = data.reader && data.reader[record.case_id];
    const reader = entry && entry.revision === record.revision ? entry : null;
    const citation = create("p", undefined, "detail-citation");
    if (reader && reader.citation) {
      const c = reader.citation;
      const authors = c.authors;
      const natural = name => { const parts = name.split(", "); return parts.length === 2 ? `${parts[1]} ${parts[0]}` : name; };
      const credit = authors.length > 2 ? `${authors[0]}, et al.`
        : authors.length === 2 ? `${authors[0]}, and ${natural(authors[1])}.` : `${authors[0]}.`;
      citation.append(prose("span", `${credit} “${c.title.replace(/\s+/g, " ").trim()}${/[.!?]$/.test(c.title.trim()) ? "" : "."}” `, record));
      citation.append(create("em", c.container));
      let endPage = c.last_page || c.first_page;
      if (/^\d+$/.test(c.first_page) && /^\d+$/.test(endPage) && c.first_page.length === endPage.length) {
        let common = 0;
        while (common < endPage.length - 2 && c.first_page[common] === endPage[common]) common++;
        endPage = endPage.slice(common);
      }
      const pages = !c.first_page ? "" : !c.last_page || c.first_page === c.last_page
        ? `, p. ${c.first_page}` : `, pp. ${c.first_page}–${endPage}`;
      const editors = c.editors && c.editors.length ? `, edited by ${c.editors[0]}${c.editors.length > 1 ? " et al." : ""}` : "";
      const publisher = c.publisher ? `${c.publisher.replace(/,? Inc\.$/, "")}, ` : "";
      citation.append(create("span", `${editors}, vol. ${c.volume}, ${publisher}${c.year}${pages}, `));
      const citationURL = safeExternal(c.doi ? "https://doi.org/" + c.doi : c.source_url);
      if (citationURL) citation.append(link(citationURL, citationURL));
      citation.append(create("span", "."));
    } else {
      citation.append(create("span", `${record.audit.authors.join(", ")}. “${record.source.title}.” `),
        create("em", record.audit.venue), create("span", `, ${record.audit.year}. `));
      const source = safeExternal(record.audit.landing_url);
      if (source) citation.append(link("Original article", source));
    }
    content.append(citation);
    window.ELVIA_CASE_NOTES.renderReaderOpening?.(content, record, data.case_notes?.[record.case_id], {create, prose, reviewStatus});
    const narrative = create("div", undefined, "problem-notes");
    window.ELVIA_CASE_NOTES.renderProblems(narrative, record, data.case_notes && data.case_notes[record.case_id], {
      create, prose, link, artifactURL, assessmentLabels: severityLabels,
      readerBundleAvailable: data.reader_bundles && data.reader_bundles[record.case_id] === "evidence/" + record.case_id + ".zip"
    });
    content.append(narrative);

    const supporting = create("details", undefined, "supporting-record");
    supporting.id = "supporting-evidence";
    supporting.append(create("summary", "Supporting record & provenance"));
    const support = create("div", undefined, "supporting-content");
    supporting.append(support);
    content.append(supporting);
    const workflow = section(support, "Work status");
    paragraph(workflow, `Version ${record.revision}`, "Current version");
    if (reader && reader.contributors && reader.contributors.length) {
      paragraph(workflow, reader.contributors.map(person => `${person.name} · ${person.role} · Version ${person.revision}`).join("; "));
    }
    paragraph(workflow, record.adjudication.status === "pending" ? "Independent review pending" : pretty(record.adjudication.status));
    const scope = section(support, "Original claim and review scope");
    const sourceNote = data.case_notes && data.case_notes[record.case_id];
    const sourceQuotes = sourceNote && sourceNote.revision === record.revision ? sourceNote.source_quotes : null;
    if (sourceQuotes && sourceQuotes.length) {
      for (const quote of sourceQuotes) {
        const block = create("blockquote", undefined, "source-quote");
        block.append(prose("p", quote.text, record, "scientific-prose"));
        scope.append(block, prose("p", quote.source_identity + "; " + quote.locator, record, "source-quote-citation"));
      }
    } else {
      scope.append(create("p", "Source location", "detail-label"));
      scope.append(prose("p", record.proposition.location, record, "source-citation"));
    }
    const evidenceIDs = new Set(record.evidence.map(item => item.id));
    const dependencies = record.proposition.dependencies.filter(value => !evidenceIDs.has(value) && !/^(?:[ESPIT]\d+(?:[._-]\d+)*|(?:evidence|source|claim|check|problem|assumption)[_-]\S+)$/i.test(value));
    if (dependencies.length) scope.append(prose("p", "Dependencies: " + dependencies.join(" "), record, "scientific-prose"));
    const currentNote = sourceNote && sourceNote.revision === record.revision ? sourceNote : null;
    const locations = [...new Set((currentNote?.problems || []).filter(problem => problem.assessment !== "not_issue" && (problem.assessment === "needs_evidence" || problem.severity !== "no_issue_found")).map(problem => problem.source_location.replace(/\s+/g, " ").trim()))];
    if (!locations.length) locations.push(record.proposition.location.replace(/\s+/g, " ").trim());
    let locatedScope = "The recorded inspection concerns these source locations: " + locations.join("; ");
    if (!/[.!?]$/.test(locatedScope)) locatedScope += ".";
    const reviewScope = currentNote?.review_scope || locatedScope;
    scope.append(create("p", "Actual review scope", "detail-label"));
    for (const value of typeof reviewScope === "string" ? [reviewScope] : reviewScope) scope.append(prose("p", value, record, currentNote?.review_scope ? "scientific-prose" : undefined));
    const bundle = data.reader_bundles && data.reader_bundles[record.case_id];
    if (bundle === "evidence/" + record.case_id + ".zip") {
      const downloads = create("div", undefined, "detail-download");
      downloads.append(link("Download report files (.zip)", "evidence/" + encodeURIComponent(record.case_id) + ".zip", true));
      content.append(downloads);
    }
    if (!dialog.open) dialog.showModal();
    dialog.scrollTop = 0;
    $("close-dialog").focus();
  }
  function navigate(record, trigger) {
    lastTrigger = trigger;
    history.pushState(null, "", "#case=" + encodeURIComponent(record.case_id));
    syncHash();
  }
  function caseMessage(record, retry = false) {
    activeCase = record.case_id;
    const content = $("detail-content");
    content.replaceChildren();
    content.setAttribute("aria-busy", String(!retry));
    const title = prose("h2", record.source.title, record);
    title.id = "detail-title";
    content.append(title, create("p", retry ? "This note could not be loaded. Please try again or open its case page." : "Loading note…"));
    content.append(link("Read the case page", "cases/" + encodeURIComponent(record.case_id) + ".html"));
    if (retry) {
      const button = create("button", "Retry loading", "text-button");
      button.type = "button";
      button.addEventListener("click", syncHash);
      content.append(button);
    }
    if (!dialog.open) dialog.showModal();
    $("close-dialog").focus();
  }
  function syncHash() {
    const request = ++caseRequest;
    if (!location.hash.startsWith("#case=")) { if (dialog.open) dialog.close(); return; }
    let id;
    try { id = decodeURIComponent(location.hash.slice(6)); } catch { return; }
    const record = recordsById.get(id);
    if (!record) return;
    if (!compact) { show(record, data); return; }
    caseMessage(record);
    loadCase(record).then(payload => {
      if (request === caseRequest && activeCase === id) show(payload.records[0], payload);
    }, () => {
      if (request === caseRequest && activeCase === id) caseMessage(record, true);
    });
  }
  $("close-dialog").addEventListener("click", () => dialog.close());
  dialog.addEventListener("close", () => {
    caseRequest++;
    if (location.hash === "#case=" + encodeURIComponent(activeCase)) history.replaceState(null, "", "#atlas");
    activeCase = null;
    if (lastTrigger && lastTrigger.isConnected) lastTrigger.focus();
  });
  function resetPage() { currentPage = 1; writeFilters(); render(); }
  $("search").addEventListener("input", () => {
    if (!compact) { resetPage(); return; }
    currentPage = 1;
    writeFilters();
    clearSearchTimer();
    renderRequest++;
    if (!$("search").value.trim()) { render(); return; }
    searchMessage(searchData ? "Searching records…" : "Loading search…");
    searchTimer = setTimeout(render, 180);
  });
  $("venue").addEventListener("change", resetPage);
  $("outcome").addEventListener("change", resetPage);
  $("severity").addEventListener("change", resetPage);
  $("field").addEventListener("change", resetPage);
  $("page-size").addEventListener("change", () => {
    const requestedSize = Number($("page-size").value);
    pageSize = pageSizes.includes(requestedSize) ? requestedSize : 10;
    $("page-size").value = String(pageSize);
    resetPage();
  });
  for (const suffix of ["", "-bottom"]) {
    $("previous-page" + suffix).addEventListener("click", () => { currentPage--; render(); });
    $("next-page" + suffix).addEventListener("click", () => { currentPage++; render(); });
  }
  $("reset").addEventListener("click", () => {
    $("search").value = ""; $("venue").value = ""; $("outcome").value = ""; $("severity").value = ""; $("field").value = "";
    resetPage(); $("search").focus();
  });
  window.addEventListener("hashchange", syncHash);
  window.addEventListener("popstate", () => { readFilters(); currentPage = 1; render(); syncHash(); });
  render();
  syncHash();
  loadPlaces();
  if (window.ELVIA_PAPER_STATUS?.catalog) {
    window.ELVIA_PAPER_STATUS.catalog().then(papers => {
      if (!papers || typeof papers !== "object") return;
      let updated = false;
      for (const [caseId, info] of Object.entries(papers)) {
        if (info && info.author_revision && recordsById.has(caseId)) {
          authorRevisions.set(caseId, info.author_revision);
          updated = true;
        }
      }
      if (updated && !($("search").value.trim() && !searchData)) render();
    }).catch(() => {});
  }
})();
