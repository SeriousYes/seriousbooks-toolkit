const $ = (s, e = document) => e.querySelector(s);
const $$ = (s, e = document) => [...e.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

let proj = localStorage.getItem("proj") || "";
let SCH = {};
let tab = "projects";
let bookTitle = "";

const NAV = [
  { label: "Library", items: [["library", "Library"], ["projects", "Projects"]] },
  { label: "Book", items: [["dashboard", "Dashboard"], ["settings", "Book settings"], ["cover", "Cover"], ["preview", "Preview"], ["chapters", "Chapters"], ["codex", "Codex"], ["writing", "Writing checks"], ["tracker", "Stat tracker"], ["rrstats", "Reader stats"], ["typography", "Typography"], ["actions", "Build & tools"], ["history", "History"], ["serial", "Serial"]] },
  { label: "Account", items: [["master", "Master settings"], ["about", "About"]] },
];
const TABS = NAV.flatMap(g => g.items);
const FREE = new Set(["library", "projects", "master", "about", "wizard"]);

const SECTION_LABELS = {
  praise: "Praise", title_page: "Title page", copyright: "Copyright", ai_disclosure: "AI usage",
  dedication: "Dedication", epigraph: "Epigraph", contents: "Contents", foreword: "Foreword",
  preface: "Preface", maps: "Maps", afterword: "Afterword", authors_note: "Author's note",
  acknowledgments: "Acknowledgments", dramatis_personae: "Dramatis personae", glossary: "Glossary",
  about_author: "About the author", also_by: "Also by", sneak_peek: "Sneak peek", author_links: "Follow / links",
  world_bible: "World bible", outline: "Outline", questions: "Questions", author_dramatis: "Author's dramatis",
  build_outs: "Build-outs",
};
const FRONT_SECTIONS = ["praise", "title_page", "copyright", "ai_disclosure", "dedication", "epigraph", "contents", "foreword", "preface", "maps"];
const BACK_SECTIONS = ["afterword", "authors_note", "acknowledgments", "dramatis_personae", "glossary", "about_author", "also_by", "sneak_peek", "author_links"];
const REF_SECTIONS = ["world_bible", "outline", "questions", "author_dramatis", "build_outs"];

async function api(p, body) {
  const o = { headers: { "X-Token": T } };
  if (body !== undefined) { o.method = "POST"; o.body = JSON.stringify(body); o.headers["Content-Type"] = "application/json"; }
  const r = await fetch(p, o);
  const j = await r.json();
  if (!r.ok) throw new Error(j.error || r.status);
  return j;
}

const TAB_ID = (crypto.randomUUID && crypto.randomUUID()) || ("t" + Math.random().toString(36).slice(2));
const HEARTBEAT_MS = 5000;
let hbTimer = null;
let hbMisses = 0;
let quitting = false;

function goneHtml(waiting) {
  const extra = waiting
    ? "<p>A task is finishing in the background, then the app will stop. You can close this tab.</p>"
    : "<p>SeriousBooks Toolkit has stopped. To open it again, use the Desktop or Start menu shortcut (or Applications on a Mac).</p>";
  return `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>SeriousBooks Toolkit</title>
<style>body{font-family:system-ui,Segoe UI,sans-serif;max-width:32rem;margin:15vh auto;padding:1.5rem;line-height:1.5;color:#1c1917}h1{font-size:1.5rem;letter-spacing:-0.02em}</style>
</head><body><h1>You can close this tab</h1>${extra}</body></html>`;
}

function showGonePage(waiting) {
  quitting = true;
  if (hbTimer) { clearInterval(hbTimer); hbTimer = null; }
  document.open();
  document.write(goneHtml(waiting));
  document.close();
}

function heartbeatUrl(leaving) {
  return "/api/heartbeat?t=" + encodeURIComponent(T) + "&tab=" + encodeURIComponent(TAB_ID) + (leaving ? "&leave=1" : "");
}

function sendHeartbeat(leaving) {
  if (quitting) return;
  const url = heartbeatUrl(leaving);
  if (leaving && navigator.sendBeacon) {
    try { navigator.sendBeacon(url); } catch (e) {}
    return;
  }
  api("/api/heartbeat", { tab: TAB_ID, leave: !!leaving }).then(() => { hbMisses = 0; }).catch(() => {
    hbMisses += 1;
    if (hbMisses >= 2) showGonePage(false);
  });
}

function startHeartbeat() {
  if (quitting) return;
  sendHeartbeat(false);
  if (hbTimer) clearInterval(hbTimer);
  hbTimer = setInterval(() => sendHeartbeat(false), HEARTBEAT_MS);
}

async function quitApp() {
  const jobNote = "If a task is still running, it will finish first. ";
  if (!confirm("Quit SeriousBooks Toolkit? " + jobNote + "You can close this tab afterwards.")) return;
  quitting = true;
  if (hbTimer) { clearInterval(hbTimer); hbTimer = null; }
  let waiting = false;
  try {
    const r = await api("/api/quit", {});
    waiting = !!(r && r.waiting);
  } catch (e) {}
  showGonePage(waiting);
}

function formatJobElapsed(s) {
  s = Math.max(0, Math.round(Number(s) || 0));
  if (s < 60) return s + "s";
  const m = Math.floor(s / 60), r = s % 60;
  if (m < 60) return r ? (m + "m" + r + "s") : (m + "m");
  return Math.floor(m / 60) + "h" + (m % 60) + "m";
}

function jobItemFill(it) {
  const st = (it && it.state) || "waiting";
  if (st === "done" || st === "skipped" || st === "failed") return 100;
  if (st === "running") {
    const exp = Number(it.expected) || 0, chars = Number(it.chars) || 0;
    if (exp > 0 && chars > 0) return Math.min(95, Math.round(100 * chars / exp));
    return 5;
  }
  return 0;
}

function jobStateLabel(st) {
  return ({ waiting: "waiting", running: "running", done: "done", skipped: "skipped", failed: "failed" })[st] || st || "waiting";
}

function renderJobProgress(p) {
  const box = $("#job-progress");
  if (!box) return;
  if (!p || !p.total) {
    box.hidden = true;
    box.innerHTML = "";
    box.removeAttribute("aria-busy");
    return;
  }
  const items = p.items || [];
  const chapters = items.filter(it => it.kind === "chapter");
  const rows = items.filter(it => it.kind !== "chapter");
  const percent = Math.max(0, Math.min(100, Number(p.percent) || 0));
  const done = Number(p.done) || 0;
  const total = Number(p.total) || 0;
  const phase = p.phase || "Working";
  const elapsed = formatJobElapsed(p.elapsed);
  const running = items.some(it => it.state === "running");
  const used = {};
  items.forEach(it => { used[it.state] = true; });
  const legendBits = ["waiting", "running", "done", "skipped", "failed"]
    .filter(st => used[st])
    .map(st => `<span><i class="is-${esc(st)}" aria-hidden="true"></i>${esc(jobStateLabel(st))}</span>`)
    .join("");
  let html = `<div class="job-progress-head">
    <strong id="job-progress-label">${esc(phase)}</strong>
    <span class="job-progress-meta">${esc(String(done))} of ${esc(String(total))} done · ${esc(String(percent))}% · ${esc(elapsed)}</span>
  </div>
  <div class="job-progress-bar" role="progressbar" aria-valuemin="0" aria-valuemax="100"
       aria-valuenow="${percent}" aria-labelledby="job-progress-label">
    <span style="width:${percent}%"></span>
  </div>
  <div class="job-progress-legend">${legendBits}</div>`;
  if (chapters.length) {
    html += `<div class="job-progress-grid" role="list" aria-label="Chapter summaries">`;
    chapters.forEach(it => {
      const st = jobStateLabel(it.state);
      const label = (it.label || "Chapter") + ", " + st;
      html += `<span class="job-progress-cell is-${esc(it.state || "waiting")}" role="listitem" title="${esc(label)}" aria-label="${esc(label)}"></span>`;
    });
    html += `</div>`;
  }
  if (rows.length) {
    html += `<div class="job-progress-rows">`;
    rows.forEach(it => {
      const st = jobStateLabel(it.state);
      const fill = jobItemFill(it);
      let detail = st;
      if (it.state === "running" && it.chars) detail = st + " · " + Number(it.chars).toLocaleString() + " characters";
      else if ((it.state === "done" || it.state === "failed") && it.chars) detail = st + " · " + Number(it.chars).toLocaleString() + " characters";
      if (it.elapsed && (it.state === "running" || it.state === "done" || it.state === "failed")) {
        detail += " · " + formatJobElapsed(it.elapsed);
      }
      html += `<div class="job-progress-row is-${esc(it.state || "waiting")}">
        <span>${esc(it.label || "Step")}</span>
        <div class="bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${fill}"
             aria-label="${esc((it.label || "Step") + ", " + detail)}"><span style="width:${fill}%"></span></div>
        <span class="state">${esc(detail)}</span>
      </div>`;
    });
    html += `</div>`;
  }
  box.innerHTML = html;
  box.hidden = false;
  box.setAttribute("aria-busy", running ? "true" : "false");
}

async function watchJob(start, onLog) {
  if (start && start.error && !start.job) throw new Error(start.error);
  if (!start || !start.job) return start || {};
  const id = start.job;
  if (start.progress) renderJobProgress(start.progress);
  for (;;) {
    const r = await api("/api/job?id=" + encodeURIComponent(id));
    if (onLog) onLog(r.log || "Running...");
    renderJobProgress(r.progress);
    if (r.done) return r;
    await new Promise(res => setTimeout(res, 300));
  }
}

// On wide screens the status line sits in the sidebar (above Quit) so it never
// covers the page; on narrow screens the sidebar is a hidden drawer, so it floats.
function placeStatus() {
  const el = $("#msg"), foot = document.querySelector(".sidebar-foot");
  if (!el || !foot) return;
  const wide = window.matchMedia("(min-width: 801px)").matches;
  if (wide && el.parentNode !== foot) foot.insertBefore(el, foot.firstChild);
  else if (!wide && el.parentNode !== document.body) document.body.appendChild(el);
}
window.addEventListener("resize", placeStatus);

function say(m, kind) {
  placeStatus();
  const el = $("#msg");
  el.textContent = m || "";
  el.classList.toggle("show", !!m);
  el.classList.toggle("toast-error", kind === "error" || /^(Not saved|Error|Finished with problems)/.test(m || ""));
}

function fmtDate(s) {
  if (!s) return "";
  const d = new Date(s);
  if (isNaN(+d)) return String(s);
  const w = d.toLocaleString(undefined, { weekday: "short" });
  const mo = d.toLocaleString(undefined, { month: "short" });
  const t = d.toLocaleString(undefined, { hour: "numeric", minute: "2-digit" });
  return `${w} ${mo} ${d.getDate()}, ${t}`;
}
function fmtDay(s) {
  if (!s) return "";
  const d = new Date(s);
  if (isNaN(+d)) return String(s);
  const w = d.toLocaleString(undefined, { weekday: "short" });
  const mo = d.toLocaleString(undefined, { month: "short" });
  return `${w} ${mo} ${d.getDate()}`;
}
function fmtTime(s) {
  if (!s) return "";
  const d = new Date(s);
  if (isNaN(+d)) return "";
  return d.toLocaleString(undefined, { hour: "numeric", minute: "2-digit" });
}

function tidySerialWarning(w, serial) {
  if ((serial && serial.scheduled_on_site === 0) || /^Only 0 chapter/.test(w || "")) return "No chapters scheduled yet";
  return w;
}

function slugify(title) {
  return (title || "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "new-book";
}

function joinPath(home, name) {
  const sep = (SCH.sep || "/");
  return String(home || "").replace(/[\\/]+$/, "") + sep + name;
}

/* Theme */
function resolvedTheme() {
  const pref = localStorage.getItem("theme") || "system";
  if (pref === "light" || pref === "dark") return pref;
  return matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}
function applyTheme() {
  const resolved = resolvedTheme();
  document.documentElement.dataset.theme = resolved;
  const label = resolved === "dark" ? "Light mode" : "Dark mode";
  const aria = resolved === "dark" ? "Switch to light mode" : "Switch to dark mode";
  for (const id of ["theme-toggle", "theme-toggle-side"]) {
    const b = $("#" + id);
    if (b) { b.textContent = label; b.setAttribute("aria-label", aria); }
  }
}
function toggleTheme() {
  localStorage.setItem("theme", resolvedTheme() === "dark" ? "light" : "dark");
  applyTheme();
}

/* Sidebar */
function closeDrawer() {
  $("#sidebar").classList.remove("open");
  const bd = $("#nav-backdrop");
  bd.hidden = true; bd.classList.remove("show");
  $("#nav-toggle").setAttribute("aria-expanded", "false");
}
function openDrawer() {
  $("#sidebar").classList.add("open");
  const bd = $("#nav-backdrop");
  bd.hidden = false; bd.classList.add("show");
  $("#nav-toggle").setAttribute("aria-expanded", "true");
}

function nav() {
  const n = $("#nav");
  n.innerHTML = "";
  NAV.forEach(g => {
    const hid = "nav-label-" + g.label.toLowerCase().replace(/\s+/g, "-");
    const wrap = document.createElement("div");
    wrap.innerHTML = `<div class="nav-section" role="group" aria-labelledby="${hid}"><h2 id="${hid}" class="nav-group">${esc(g.label)}</h2><div role="tablist" aria-labelledby="${hid}"></div></div>`;
    const box = wrap.firstElementChild;
    const tl = box.querySelector('[role="tablist"]');
    g.items.forEach(([id, l]) => {
      const b = document.createElement("button");
      b.type = "button";
      b.role = "tab";
      b.textContent = l;
      b.setAttribute("aria-selected", id === tab);
      b.tabIndex = id === tab ? 0 : -1;
      b.onclick = () => { closeDrawer(); show(id); };
      b.onkeydown = e => {
        const i = TABS.findIndex(t => t[0] === tab);
        if (e.key === "ArrowRight" || e.key === "ArrowDown") { e.preventDefault(); show(TABS[(i + 1) % TABS.length][0], 1); }
        if (e.key === "ArrowLeft" || e.key === "ArrowUp") { e.preventDefault(); show(TABS[(i + TABS.length - 1) % TABS.length][0], 1); }
        if (e.key === "Home") { e.preventDefault(); show(TABS[0][0], 1); }
        if (e.key === "End") { e.preventDefault(); show(TABS[TABS.length - 1][0], 1); }
      };
      tl.append(b);
    });
    n.append(box);
  });
}

async function refreshBookLabel() {
  const line = $("#proj-line"), chip = $("#book-chip");
  if (!proj) {
    bookTitle = "";
    if (line) line.textContent = "No book open";
    if (chip) chip.textContent = "No book open";
    return;
  }
  try {
    const s = await api("/api/status?path=" + encodeURIComponent(proj));
    bookTitle = s.title || "";
    if (line) line.innerHTML = `<strong>${esc(s.title)}</strong><span class="path" title="${esc(proj)}">${esc(proj)}</span>`;
    if (chip) { chip.textContent = s.title; chip.title = proj; }
  } catch {
    if (line) line.textContent = proj;
    if (chip) chip.textContent = proj;
  }
}

function emptyState(m) {
  m.innerHTML = `<div class="empty-card card">
    <h2>No book open</h2>
    <p>Open a project to see this page.</p>
    <p><button type="button" class="btn primary" id="go-proj">Go to Projects</button></p>
  </div>`;
  $("#go-proj").onclick = () => show("projects");
}

let chapterDirty = false;

async function show(id, focus) {
  if (id === "profile") id = "master";
  if (chapterDirty) {
    if (!confirm("You have unsaved changes. Leave without saving?")) return;
    chapterDirty = false;
  }
  tab = id;
  nav();
  if (focus) { const t = $("nav [aria-selected=true]"); if (t) t.focus(); }
  await refreshBookLabel();
  const m = $("#main");
  if (!FREE.has(id) && !proj) { emptyState(m); return; }
  try { await VIEWS[id](m); bindHelp(m); }
  catch (e) { m.innerHTML = `<p class="status fail">Error: ${esc(e.message)}</p>`; }
  syncJobBusy(window.__jobBusy);
  await attachRunningJob({ quiet: tab !== "actions" && tab !== "serial" && tab !== "history" });
}

/* Plain one-liners next to Book settings fields (shown on hover or focus, not hover-only). */
const FIELD_HELP = {
  title: "The name on the cover and title page.",
  subtitle: "An optional line under the title.",
  author: "The name printed as the author, usually your pen name.",
  language: "A language code such as en or es.",
  version: "Your edition number, for example 1.0.0.",
  store: "Where you'll upload this EPUB. It picks the checks, like links to other stores.",
  description: "The blurb for stores and, if you like, the back of the cover.",
  holder: "The name that appears as the copyright holder, often your legal name.",
  license: "How others may use the book. All rights reserved is the usual choice.",
  license_text: "Your own license wording, used only if you chose Custom text.",
  dedication: "A short dedication. Leave blank if you do not want this page.",
  about_author: "A few sentences about you. The master folder can supply this instead.",
  order: "A custom front-to-back order of section ids. Leave blank to use the usual order.",
  ai_level: "Who wrote the words of the book, in a way readers can understand.",
  ai_tools: "The names of any AI tools you used, separated by commas.",
  ai_note: "An optional extra sentence for the AI usage page.",
  "w-title": "The name on the cover and title page.",
  "w-subtitle": "An optional line under the title.",
  "w-series": "The name of the series this book belongs to, if any.",
  "w-number": "This book's number in the series, such as 1 or 2.",
  "w-author": "The name printed as the author, usually your pen name.",
  "w-ded": "A short dedication. Leave blank if you do not want this page.",
  "w-cover": "A cover image to copy into the book folder. You can make one later instead.",
};

function helpMarkup(id, text) {
  if (!text) return "";
  const hid = "help-" + id;
  return ` <button type="button" class="help" aria-label="About this field" aria-describedby="${hid}">?</button><span id="${hid}" class="help-tip" role="tooltip">${esc(text)}</span>`;
}
function bindHelp(root = document) {
  $$(".help", root).forEach(b => b.addEventListener("click", e => e.preventDefault()));
}

/* Form helpers */
function field(id, label, value, opts = {}) {
  const cls = "field" + (opts.area ? " area" : "") + (opts.short ? " short" : "") + (opts.path ? " path" : "") + (opts.check ? " check" : "");
  const tip = opts.help !== undefined ? opts.help : FIELD_HELP[id];
  const lab = `<label for="${id}">${label}${helpMarkup(id, tip)}</label>`;
  if (opts.area) {
    return `<div class="${cls}">${lab}<textarea id="${id}" rows="${opts.rows || 4}"${opts.mono ? ' class="mono"' : ""}>${esc(value || "")}</textarea></div>`;
  }
  if (opts.check) {
    return `<div class="${cls}">${lab}<input type="checkbox" id="${id}"${value ? " checked" : ""}></div>`;
  }
  const typ = opts.number ? "number" : "text";
  const inner = `<input type="${typ}" id="${id}" value="${esc(value || "")}"${opts.placeholder ? ` placeholder="${esc(opts.placeholder)}"` : ""} autocomplete="off">`;
  if (opts.path) {
    return `<div class="${cls}">${lab}<div class="path-row">${inner}<button type="button" class="btn secondary browse" data-for="${id}" data-kind="${opts.kind || "directory"}">Browse</button></div></div>`;
  }
  return `<div class="${cls}">${lab}${inner}</div>`;
}
function fieldSelect(id, label, html, opts = {}) {
  const tip = opts.help !== undefined ? opts.help : FIELD_HELP[id];
  return `<div class="field"><label for="${id}">${label}${helpMarkup(id, tip)}</label>${html}</div>`;
}
function sel(id, opts, v) {
  return `<select id="${id}">` + Object.entries(opts).map(([k, l]) => `<option value="${esc(k)}"${k == v ? " selected" : ""}>${esc(l)}</option>`).join("") + "</select>";
}
function chk(name, opts, vals) {
  return `<div class="check-grid">` + Object.entries(opts).map(([k, l]) =>
    `<label><input type="checkbox" name="${name}" value="${k}"${(vals || []).includes(k) ? " checked" : ""}> ${esc(l)}</label>`).join("") + "</div>";
}
function bindBrowse(root = document) {
  $$(".browse", root).forEach(b => {
    b.onclick = () => {
      const input = $("#" + b.dataset.for);
      if (input) browseInto(input, b.dataset.kind || "directory");
    };
  });
}

/* Folder browser */
let browseState = { input: null, kind: "directory", listing: null, onPicked: null, picked: [] };
const BROWSE_TITLES = { file: "Choose a file", files: "Choose chapter files", image: "Choose an image", directory: "Choose a folder" };

function applyPicked(input, path, paths, onPicked) {
  if (input && path != null) {
    input.value = path;
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
  }
  if (onPicked) onPicked(paths && paths.length ? paths : (path ? [path] : []));
}

async function browseInto(input, kind = "directory", onPicked) {
  try {
    const start = input && input.value ? input.value : "";
    const r = await api("/api/browse", { kind, start, title: BROWSE_TITLES[kind] || "Choose a folder" });
    if (r.paths && r.paths.length) { applyPicked(input, r.path || r.paths[0], r.paths, onPicked); return r.paths; }
    if (r.path) { applyPicked(input, r.path, [r.path], onPicked); return [r.path]; }
    if (r.cancelled) return;
    if (r.fallback) openBrowseModal(input, kind, r.listing, onPicked);
  } catch (e) { say("Error: " + e.message, "error"); }
}

async function loadListing(path) {
  const kind = browseState.kind;
  browseState.listing = await api("/api/browse/list?path=" + encodeURIComponent(path || "") + "&kind=" + encodeURIComponent(kind));
  renderBrowse();
}

function openBrowseModal(input, kind, listing, onPicked) {
  browseState = { input, kind, listing: listing || { path: (input && input.value) || "", entries: [], home: "", drives: [] }, onPicked, picked: [] };
  const dlg = $("#browse-modal");
  $("#browse-title").textContent = BROWSE_TITLES[kind] || "Choose a folder";
  $("#browse-select").hidden = kind === "file" || kind === "image";
  renderBrowse();
  if (dlg.showModal) dlg.showModal(); else { dlg.setAttribute("open", ""); dlg.style.display = "block"; }
}

function closeBrowseModal() {
  const dlg = $("#browse-modal");
  if (dlg.close) { try { dlg.close(); } catch (_) {} }
  dlg.removeAttribute("open");
  dlg.style.display = "";
}

function renderBrowse() {
  const L = browseState.listing || {};
  $("#browse-path").textContent = L.path || (L.drives && L.drives.length ? "Drives" : "");
  $("#browse-up").disabled = !L.parent && !(L.drives && L.drives.length && L.path);
  const drives = $("#browse-drives");
  if (L.drives && L.drives.length) {
    drives.hidden = false;
    drives.innerHTML = L.drives.map(d => `<button type="button" data-path="${esc(d)}">${esc(d)}</button>`).join("");
    $$("button", drives).forEach(b => b.onclick = () => loadListing(b.dataset.path));
  } else { drives.hidden = true; drives.innerHTML = ""; }
  const ul = $("#browse-list");
  const entries = L.entries || [];
  if (!entries.length) { ul.innerHTML = `<li><button type="button" disabled>Nothing here</button></li>`; return; }
  const multi = browseState.kind === "files";
  ul.innerHTML = entries.map(e => {
    if (multi && e.type === "file") {
      const on = browseState.picked.includes(e.path) ? " checked" : "";
      return `<li><label class="browse-file"><input type="checkbox" data-path="${esc(e.path)}"${on}> ${esc(e.name)}</label></li>`;
    }
    return `<li><button type="button" data-path="${esc(e.path)}" data-type="${e.type}">${esc(e.name)}${e.type === "dir" ? "/" : ""}</button></li>`;
  }).join("");
  $$("button", ul).forEach(b => {
    b.onclick = () => {
      if (b.dataset.type === "dir") loadListing(b.dataset.path);
      else if (browseState.kind === "file" || browseState.kind === "image") chooseBrowse(b.dataset.path);
    };
  });
  $$("input[type=checkbox]", ul).forEach(c => {
    c.onchange = () => {
      if (c.checked) { if (!browseState.picked.includes(c.dataset.path)) browseState.picked.push(c.dataset.path); }
      else browseState.picked = browseState.picked.filter(p => p !== c.dataset.path);
    };
  });
}

function chooseBrowse(pathOrPaths) {
  const paths = Array.isArray(pathOrPaths) ? pathOrPaths : (pathOrPaths ? [pathOrPaths] : []);
  applyPicked(browseState.input, paths[0] || "", paths, browseState.onPicked);
  closeBrowseModal();
}

function setupBrowseModal() {
  $("#browse-home").onclick = () => loadListing((browseState.listing && browseState.listing.home) || "");
  $("#browse-up").onclick = () => {
    const L = browseState.listing || {};
    if (L.parent) loadListing(L.parent);
    else if (L.drives && L.drives.length) loadListing("");
  };
  $("#browse-cancel").onclick = closeBrowseModal;
  $("#browse-select").onclick = () => {
    if (browseState.kind === "files") {
      if (!browseState.picked.length) { say("Tick one or more chapter files, then Select.", "error"); return; }
      chooseBrowse(browseState.picked.slice());
      return;
    }
    chooseBrowse((browseState.listing && browseState.listing.path) || "");
  };
}

/* Section On / Off table.
   On means auto (include when there is content), except an existing explicit
   on is left as on when the row is still On. Off means off. */
function sectionMode(sec, sid) {
  const v = (sec || {})[sid];
  const explicit = (typeof v === "boolean") ? v : (v && typeof v === "object" ? v.enabled : undefined);
  if (explicit === true) return "on";
  if (explicit === false) return "off";
  return "auto";
}
function sectionSaveMode(choice, existing) {
  if (choice === "off") return "off";
  if (existing === "on") return "on";
  return "auto";
}
function writeSectionMode(o, sid, mode) {
  const cur = o.sections[sid];
  if (mode === "auto") {
    if (cur && typeof cur === "object") {
      delete cur.enabled;
      if (!Object.keys(cur).length) delete o.sections[sid];
      else o.sections[sid] = cur;
    } else delete o.sections[sid];
  } else {
    const val = mode === "on";
    if (cur && typeof cur === "object") { cur.enabled = val; o.sections[sid] = cur; }
    else o.sections[sid] = val;
  }
}
function fmtMaster(v) {
  if (Array.isArray(v)) return v.join(", ") || "(empty)";
  if (v === true) return "On";
  if (v === false) return "Off";
  const t = String(v == null ? "" : v).replace(/\s+/g, " ").trim();
  return t.length > 60 ? t.slice(0, 57) + "..." : (t || "(empty)");
}
function masterBar(key) { return `<div class="mbar" data-mkey="${esc(key)}" role="group" aria-label="Master default"></div>`; }
function matterCell(sid, mx) {
  if (!mx) return "";
  const btn = (attr, text, extra = "") => `<button type="button" class="btn secondary mx-btn" ${attr}="${esc(sid)}"${extra}>${text}</button>`;
  let where = esc(mx.where || "");
  if (mx.kind === "file" && mx.path) where = `File <code>${esc(mx.path)}</code>` + (mx.where && mx.where !== "file in your book" ? ` <span class="hint">(${esc(mx.where)})</span>` : "");
  else if (mx.kind === "master" && mx.path) where = `Master page <code>${esc(mx.path)}</code> <span class="hint">(shared by all your books)</span>`;
  else if (mx.kind === "folder") where = `Folder <code>${esc(mx.path)}</code>`;
  else if (mx.kind === "file-missing") where = esc(mx.where);
  const acts = [];
  if (mx.kind === "file" && mx.editable) acts.push(`<button type="button" class="btn secondary mx-btn" data-mxedit="${esc(mx.path)}" aria-label="Edit ${esc(mx.label)}">Edit</button>`);
  if (mx.can_create && mx.kind !== "file") acts.push(btn("data-mxcreate", mx.kind === "none" ? "Create a file" : "Create from default"));
  if (mx.can_master) acts.push(btn("data-mxmaster", "Use for all books"));
  if (mx.kind === "master") acts.push(btn("data-mxgo", "Edit master page", ' data-go="master"'));
  if (mx.link === "master" && mx.kind !== "master") acts.push(btn("data-mxgo", "Edit in Master settings", ' data-go="master"'));
  else if (mx.link && mx.link !== "master") acts.push(btn("data-mxgo", "Go to the field", ` data-go="${esc(mx.link)}"`));
  return `<div class="mx"><span class="mx-where">${where}</span>${acts.length ? `<span class="mx-acts">${acts.join(" ")}</span>` : ""}</div>`;
}
function sectionTable(ids, sec, info, matter, ms) {
  const rows = ids.map(sid => {
    const mode = sectionMode(sec, sid);
    const me = ((ms || {}).keys || {})["sections." + sid];
    const chosen = mode === "off" || (mode === "auto" && me && me.state === "master" && me.master_value === false) ? "off" : "on";
    const inf = (info || {})[sid] || {};
    const hint = inf.has_content ? "" : ` <span class="hint">(no content yet)</span>`;
    const label = SECTION_LABELS[sid] || sid.replace(/_/g, " ");
    const opt = (val, text) => `<label class="seg-opt"><input type="radio" name="sec_${sid}" value="${val}"${chosen === val ? " checked" : ""}> <span>${text}</span></label>`;
    return `<tr>
      <th scope="row">${esc(label)}</th>
      <td>
        <div class="seg-wrap">
          <div class="seg" role="radiogroup" aria-label="${esc(label)}">
            ${opt("on", "On")}${opt("off", "Off")}
          </div>${hint}
        </div>
        ${matterCell(sid, (matter || {})[sid])}
        ${masterBar("sections." + sid)}
      </td>
    </tr>`;
  }).join("");
  return `<table class="section-table"><thead><tr><th scope="col">Section</th><th scope="col">Include, and where its words are</th></tr></thead><tbody>${rows}</tbody></table>`;
}
function applySections(o) {
  const incoming = { ...(o.sections || {}) };
  o.sections = { ...incoming };
  (SCH.sections || []).forEach(sid => {
    const picked = document.querySelector(`input[name="sec_${sid}"]:checked`);
    if (!picked) return;
    writeSectionMode(o, sid, sectionSaveMode(picked.value, sectionMode(incoming, sid)));
  });
}

/* New book wizard */
const WIZARD_STEPS = [
  { id: "basics", label: "Book basics" },
  { id: "chapters", label: "Chapters" },
  { id: "matter", label: "Front and back" },
  { id: "cover", label: "Cover" },
  { id: "review", label: "Review and build" },
];
let wizard = freshWizard();
let justCreated = null;

function freshWizard() {
  return { step: 0, title: "", subtitle: "", series: "", number: "", author: "",
    chapters: [], empty: false, sections: {}, dedication: "", cover: "", laterCover: true,
    dest: "", defaults: null, creating: false };
}
function startWizard() {
  const keepAuthor = wizard.defaults && wizard.defaults.author;
  const defs = wizard.defaults;
  wizard = freshWizard();
  wizard.defaults = defs;
  if (keepAuthor) wizard.author = keepAuthor;
  show("wizard");
}
function readWizardFields() {
  const v = id => { const el = $("#" + id); return el ? el.value : null; };
  if ($("#w-title")) {
    wizard.title = v("w-title") || "";
    wizard.subtitle = v("w-subtitle") || "";
    wizard.series = v("w-series") || "";
    wizard.number = v("w-number") || "";
    wizard.author = v("w-author") || "";
  }
  if ($("#w-ded")) wizard.dedication = v("w-ded") || "";
  if ($("#w-cover")) wizard.cover = v("w-cover") || "";
  if ($("#w-later")) wizard.laterCover = $("#w-later").checked;
  $$("input[name^='wsec_']:checked").forEach(r => {
    wizard.sections[r.name.slice(5)] = r.value === "on";
  });
  if ((wizard.dedication || "").trim() && wizard.sections.dedication === undefined) wizard.sections.dedication = true;
}
function wizardDest() {
  const home = (wizard.defaults && wizard.defaults.home) || SCH.home || "";
  return joinPath(home, slugify(wizard.title || "new-book"));
}
function wizardProgress() {
  return `<ol class="wiz-progress" aria-label="Wizard steps">` +
    WIZARD_STEPS.map((s, i) => {
      const st = i === wizard.step ? "current" : (i < wizard.step ? "done" : "");
      return `<li class="${st}"${i === wizard.step ? ' aria-current="step"' : ""}><span class="num">${i + 1}</span> ${esc(s.label)}</li>`;
    }).join("") + `</ol>`;
}
function wizardChapterList() {
  if (wizard.empty) return `<p class="hint" style="margin-left:0">You'll start with a blank first chapter, which you can replace later.</p>`;
  if (!wizard.chapters.length) return `<p class="hint" style="margin-left:0">No chapters chosen yet. Pick a folder or some files, or start empty.</p>`;
  const total = wizard.chapters.reduce((n, c) => n + (c.words || 0), 0);
  return `<p class="lede">${wizard.chapters.length} chapter${wizard.chapters.length === 1 ? "" : "s"}, ${total.toLocaleString()} words. Drag a row or use Up and Down to change the order.</p>
    <ol class="chap-list" id="wiz-chaps">` + wizard.chapters.map((c, i) => `<li draggable="true" data-i="${i}">
      <span class="chap-h" aria-hidden="true">&#x2630;</span>
      <span class="chap-title">${esc(c.title || c.name)}</span>
      <span class="chap-meta">${esc(c.name)} · ${(c.words || 0).toLocaleString()} words${c.error ? " · " + esc(c.error) : ""}</span>
      <span class="chap-move">
        <button type="button" class="btn ghost" data-up="${i}"${i === 0 ? " disabled" : ""} aria-label="Move up">Up</button>
        <button type="button" class="btn ghost" data-down="${i}"${i === wizard.chapters.length - 1 ? " disabled" : ""} aria-label="Move down">Down</button>
      </span>
    </li>`).join("") + `</ol>`;
}
function bindChapterOrder(m) {
  const list = $("#wiz-chaps", m);
  if (!list) return;
  let dragI = null;
  $$(":scope > li", list).forEach(li => {
    li.addEventListener("dragstart", e => { dragI = +li.dataset.i; li.classList.add("dragging"); e.dataTransfer.effectAllowed = "move"; });
    li.addEventListener("dragend", () => li.classList.remove("dragging"));
    li.addEventListener("dragover", e => { e.preventDefault(); const to = +li.dataset.i; if (dragI !== to) li.classList.add("drop-target"); });
    li.addEventListener("dragleave", () => li.classList.remove("drop-target"));
    li.addEventListener("drop", e => {
      e.preventDefault();
      const to = +li.dataset.i;
      if (dragI == null || dragI === to) return;
      const [item] = wizard.chapters.splice(dragI, 1);
      wizard.chapters.splice(to, 0, item);
      renderWizard(m);
    });
  });
  list.querySelectorAll("[data-up]").forEach(b => b.onclick = () => { const i = +b.dataset.up; if (i <= 0) return; const [item] = wizard.chapters.splice(i, 1); wizard.chapters.splice(i - 1, 0, item); renderWizard(m); });
  list.querySelectorAll("[data-down]").forEach(b => b.onclick = () => { const i = +b.dataset.down; if (i >= wizard.chapters.length - 1) return; const [item] = wizard.chapters.splice(i, 1); wizard.chapters.splice(i + 1, 0, item); renderWizard(m); });
}
async function addWizardChapters(folder, files) {
  try {
    const r = await api("/api/wizard/chapters", { folder: folder || "", files: files || [] });
    const incoming = r.chapters || [];
    const seen = new Set(wizard.chapters.map(c => c.path));
    incoming.forEach(c => { if (!seen.has(c.path)) { wizard.chapters.push(c); seen.add(c.path); } });
    wizard.empty = false;
    say("Found " + incoming.length + " chapter file" + (incoming.length === 1 ? "" : "s") + ".");
  } catch (e) { say("Error: " + e.message, "error"); }
}
async function importWizard(source) {
  try {
    const r = await api("/api/wizard/import", { source });
    const incoming = r.chapters || [];
    incoming.forEach(c => wizard.chapters.push(c));
    wizard.empty = false;
    const kind = r.kind === "scrivener" ? "Scrivener" : "Google Docs";
    say(`Imported ${incoming.length} chapter${incoming.length === 1 ? "" : "s"} from ${kind}. Your original was not changed.` + ((r.notes || []).length ? " Note: " + r.notes.join(" ") : ""));
  } catch (e) { say("Error: " + e.message, "error"); }
}
function wizardMatterTable() {
  const defs = wizard.defaults || {};
  const blurbs = defs.blurbs || {};
  const ids = defs.sections || Object.keys(blurbs);
  const fromMaster = { copyright: defs.has_copyright, about_author: defs.has_about, also_by: defs.has_also_by, author_links: defs.has_links };
  return `<table class="section-table wiz-matter"><thead><tr><th scope="col">Section</th><th scope="col">Include</th></tr></thead><tbody>` +
    ids.map(sid => {
      const on = wizard.sections[sid] !== false;
      const label = SECTION_LABELS[sid] || sid.replace(/_/g, " ");
      const blurb = blurbs[sid] || "";
      const master = fromMaster[sid] ? ` <span class="hint">(from your master folder)</span>` : "";
      const opt = (val, text) => `<label class="seg-opt"><input type="radio" name="wsec_${sid}" value="${val}"${(on ? "on" : "off") === val ? " checked" : ""}> <span>${text}</span></label>`;
      return `<tr>
        <th scope="row">${esc(label)}<div class="blurb">${esc(blurb)}${master}</div></th>
        <td><div class="seg-wrap"><div class="seg" role="radiogroup" aria-label="${esc(label)}">${opt("on", "On")}${opt("off", "Off")}</div></div></td>
      </tr>`;
    }).join("") + `</tbody></table>`;
}
function wizardStepBody() {
  const s = wizard.step;
  if (s === 0) {
    return `<h2>Book basics</h2>
      <p class="lede">A title is enough to get started. The author name is filled in from your master folder when one is set.</p>
      ${field("w-title", "Title", wizard.title)}
      ${field("w-subtitle", "Subtitle", wizard.subtitle)}
      ${field("w-series", "Series", wizard.series)}
      ${field("w-number", "Number in series", wizard.number, { short: true, number: true })}
      ${field("w-author", "Author", wizard.author)}`;
  }
  if (s === 1) {
    return `<h2>Chapters</h2>
      <p class="lede">Choose a folder or individual .docx, .md or .txt files. The originals stay where they are — a copy is made in the book folder. Or start with an empty chapter.</p>
      <div class="btn-row">
        <button type="button" class="btn secondary" id="w-folder">Choose a folder</button>
        <button type="button" class="btn secondary" id="w-files">Choose files</button>
        <button type="button" class="btn ghost" id="w-empty">Start empty</button>
      </div>
      <div class="btn-row import-row">
        <span class="import-label">Or import:</span>
        <button type="button" class="btn secondary" id="w-gdocs">Google Docs export</button>
        <button type="button" class="btn secondary" id="w-scriv">Scrivener project</button>
      </div>
      <p class="hint" style="margin-left:0">Google Docs: File, then Download, then Microsoft Word (.docx), Web page or Markdown. Each Heading 1 starts a new chapter. Scrivener: choose the .scriv folder; the Draft order is kept.</p>
      ${wizardChapterList()}`;
  }
  if (s === 2) {
    return `<h2>Front and back matter</h2>
      <p class="lede">On includes a section when it has content. Copyright, About, Also By and Follow come from your master folder.</p>
      ${wizardMatterTable()}
      ${field("w-ded", "Dedication", wizard.dedication, { area: true, rows: 3 })}`;
  }
  if (s === 3) {
    return `<h2>Cover</h2>
      <p class="lede">If you already have a cover image, choose it here. Otherwise you can generate one on the Cover page after the book is created.</p>
      ${field("w-cover", "Cover image", wizard.cover, { path: true, kind: "image" })}
      <label class="inline-check"><input type="checkbox" id="w-later"${wizard.laterCover && !wizard.cover ? " checked" : ""}> I'll generate a cover later</label>
      <p class="hint" style="margin-left:0">The Cover page can make a typographic cover, or use Grok if you have an API key.</p>`;
  }
  const ch = wizard.empty || !wizard.chapters.length
    ? "Start with a blank first chapter"
    : wizard.chapters.map((c, i) => `${i + 1}. ${c.title || c.name} (${(c.words || 0).toLocaleString()} words)`).join("<br>");
  const onSecs = (wizard.defaults && wizard.defaults.sections || Object.keys(wizard.sections))
    .filter(id => wizard.sections[id] !== false)
    .map(id => SECTION_LABELS[id] || id);
  const coverLine = (!wizard.laterCover && wizard.cover) ? esc(wizard.cover) : "Generate later on the Cover page";
  return `<h2>Review and build</h2>
    <p class="lede">Check this summary, then create the book. A copy of each chapter is written to a new folder; your original files are not moved or deleted.</p>
    <div class="card review-card">
      <h3>${esc(wizard.title || "(no title yet)")}</h3>
      <p>${[wizard.subtitle, wizard.series && (wizard.series + (wizard.number ? " #" + wizard.number : "")), "by " + (wizard.author || "Author Name")].filter(Boolean).map(esc).join(" · ")}</p>
      <p><strong>Folder:</strong> <code>${esc(wizardDest())}</code></p>
      <p><strong>Chapters:</strong><br>${ch}</p>
      <p><strong>Included sections:</strong> ${esc(onSecs.join(", ") || "none")}</p>
      ${wizard.dedication ? `<p><strong>Dedication:</strong> ${esc(wizard.dedication)}</p>` : ""}
      <p><strong>Cover:</strong> ${coverLine}</p>
    </div>`;
}
function renderWizard(m) {
  const s = wizard.step;
  const last = s === WIZARD_STEPS.length - 1;
  m.innerHTML = `<div class="wizard">
      ${wizardProgress()}
      <div class="card wiz-body">${wizardStepBody()}</div>
      <div class="wiz-nav">
        <button type="button" class="btn ghost" id="w-back"${s === 0 ? " disabled" : ""}>Back</button>
        ${last
          ? `<button type="button" class="btn primary" id="w-create"${wizard.creating ? " disabled" : ""}>Create book</button>`
          : `<button type="button" class="btn primary" id="w-next">Next</button>`}
      </div>
      <p class="hint"><button type="button" class="btn ghost" id="w-skip">I already have a book folder</button></p>
    </div>`;
  bindBrowse(m);
  bindHelp(m);
  bindChapterOrder(m);
  $("#w-skip").onclick = () => show("projects");
  $("#w-back").onclick = () => { readWizardFields(); if (wizard.step > 0) { wizard.step -= 1; renderWizard(m); } };
  const next = $("#w-next");
  if (next) next.onclick = () => {
    readWizardFields();
    if (wizard.step === 0 && !wizard.title.trim()) { say("Add a title to continue.", "error"); $("#w-title").focus(); return; }
    wizard.step += 1;
    renderWizard(m);
  };
  const folder = $("#w-folder");
  if (folder) folder.onclick = () => browseInto(null, "directory", paths => { if (paths && paths[0]) addWizardChapters(paths[0], []).then(() => renderWizard(m)); });
  const files = $("#w-files");
  if (files) files.onclick = () => browseInto(null, "files", paths => { if (paths && paths.length) addWizardChapters("", paths).then(() => renderWizard(m)); });
  const gd = $("#w-gdocs");
  if (gd) gd.onclick = () => browseInto(null, "file", paths => { if (paths && paths[0]) importWizard(paths[0]).then(() => renderWizard(m)); });
  const sc = $("#w-scriv");
  if (sc) sc.onclick = () => browseInto(null, "directory", paths => { if (paths && paths[0]) importWizard(paths[0]).then(() => renderWizard(m)); });
  const empty = $("#w-empty");
  if (empty) empty.onclick = () => { wizard.empty = true; wizard.chapters = []; renderWizard(m); };
  const ded = $("#w-ded");
  if (ded) ded.addEventListener("input", () => {
    if (!ded.value.trim()) return;
    const on = document.querySelector('input[name="wsec_dedication"][value="on"]');
    if (on) on.checked = true;
  });
  const later = $("#w-later");
  if (later) later.onchange = () => { wizard.laterCover = later.checked; if (later.checked) { const c = $("#w-cover"); if (c) c.value = ""; wizard.cover = ""; } };
  const cover = $("#w-cover");
  if (cover) cover.addEventListener("change", () => { if (cover.value) { wizard.laterCover = false; wizard.cover = cover.value; const l = $("#w-later"); if (l) l.checked = false; } });
  const create = $("#w-create");
  if (create) create.onclick = () => createWizardBook(m);
}
async function createWizardBook(m) {
  readWizardFields();
  if (!wizard.title.trim()) { say("Add a title to continue.", "error"); wizard.step = 0; renderWizard(m); return; }
  wizard.creating = true;
  renderWizard(m);
  say("Creating the book and running a build...");
  setLogOpen(true);
  $("#logtext").textContent = "Creating the book and running a build…";
  const payload = {
    title: wizard.title, subtitle: wizard.subtitle, series: wizard.series,
    number: wizard.number, author: wizard.author,
    chapters: wizard.empty ? [] : wizard.chapters.map(c => c.path),
    sections: wizard.sections, dedication: wizard.dedication,
    cover: wizard.laterCover ? "" : wizard.cover, dest: wizardDest(), build: true,
  };
  try {
    const r = await api("/api/wizard/create", payload);
    const log = [(r.build && r.build.log) || "", (r.check && r.check.log) || ""].filter(Boolean).join("\n");
    $("#logtext").textContent = log || "(no output)";
    proj = r.path;
    localStorage.setItem("proj", proj);
    justCreated = { ...r, laterCover: wizard.laterCover || !wizard.cover };
    say("Book created: " + r.path);
    wizard = freshWizard();
    show("dashboard");
  } catch (e) {
    $("#logtext").textContent = "Error: " + e.message;
    say("Error: " + e.message, "error");
    wizard.creating = false;
    renderWizard(m);
  }
}

function fmtBytes(n) {
  n = Number(n) || 0;
  if (n < 1024) return n + " B";
  if (n < 1024 * 1024) {
    const kb = n / 1024;
    return (kb < 10 ? kb.toFixed(1) : Math.round(kb)) + " KB";
  }
  const mb = n / (1024 * 1024);
  return (mb < 10 ? mb.toFixed(1) : Math.round(mb)) + " MB";
}

function posixRel(rel) {
  return String(rel || "").replace(/\\/g, "/");
}

function fileHref(rel) {
  return "/file?path=" + encodeURIComponent(proj) + "&rel=" + encodeURIComponent(posixRel(rel)) + "&t=" + T;
}

function fileLabel(f) {
  const rel = posixRel(f && f.rel);
  const name = (f && f.name) || rel.split("/").pop();
  return rel && rel !== ("output/" + name) ? rel.replace(/^output\//, "") : (name || rel);
}

function fileKind(rel) {
  const name = (posixRel(rel).split("/").pop() || "");
  if (/\.(md|markdown|txt|html|htm|json|ya?ml|csv)$/i.test(name)) return "view";
  if (/\.(jpe?g|png|gif|webp)$/i.test(name)) return "image";
  return "download";
}

function fileLink(f, extra) {
  const rel = posixRel(f && f.rel);
  const label = esc(fileLabel(f));
  const kind = fileKind(rel);
  const badge = extra || "";
  if (kind === "download") {
    return `<a href="${fileHref(rel)}" download>${label}</a>${badge}`;
  }
  return `<a href="${fileHref(rel)}" data-view="${esc(rel)}">${label}</a>${badge}`;
}

function bindFileLinks(root) {
  (root || document).querySelectorAll("[data-view]").forEach(a => {
    a.onclick = ev => { ev.preventDefault(); openBookFile(a.getAttribute("data-view")); };
  });
}

let fileReturnTab = "dashboard";

async function openBookFile(rel, edit) {
  if (tab !== "file") fileReturnTab = tab || "dashboard";
  try {
    const data = await api("/api/view?path=" + encodeURIComponent(proj) + "&rel=" + encodeURIComponent(rel));
    if (data.kind === "download") {
      window.location.href = fileHref(data.rel || rel);
      return;
    }
    if (edit) editBookFile(data);
    else showFileViewer(data);
  } catch (e) { say("Couldn't open the file: " + e.message, "error"); }
}

function showFileViewer(data) {
  const m = $("#main");
  const rel = data.rel;
  const back = fileReturnTab || "dashboard";
  const dl = `<a class="file-dl" href="${fileHref(rel)}" download>Download</a>`;
  let body;
  if (data.kind === "image") {
    body = `<p class="file-toolbar">${dl}</p>
      <p><img class="file-preview" src="${fileHref(rel)}&amp;inline=1" alt="${esc(data.name)}"></p>`;
  } else {
    const editBtn = `<button type="button" class="btn secondary" id="file-edit">Edit</button>`;
    const rendered = (data.kind === "markdown" || data.kind === "html")
      ? `<div class="file-rendered">${data.html || ""}</div>`
      : `<pre class="file-pre mono">${esc(data.text || "")}</pre>`;
    body = `<p class="file-toolbar">${editBtn} ${dl}</p>${rendered}`;
  }
  m.innerHTML = `<h2>${esc(data.name)}</h2>
    <p class="lede">${esc(rel)}</p>
    ${body}`;
  const backBtn = document.createElement("button");
  backBtn.type = "button";
  backBtn.className = "btn secondary";
  backBtn.id = "file-back";
  backBtn.textContent = "Back";
  const toolbar = m.querySelector(".file-toolbar");
  if (toolbar) toolbar.prepend(backBtn);
  else m.querySelector("h2").insertAdjacentElement("afterend", backBtn);
  $("#file-back").onclick = () => show(back);
  const ed = $("#file-edit");
  if (ed) ed.onclick = () => editBookFile(data);
}

function editBookFile(data) {
  const m = $("#main");
  chapterDirty = false;
  const initial = data.text || "";
  const rel = data.rel;
  m.innerHTML = `<h2>Edit ${esc(data.name)}</h2>
    <p class="lede">${esc(rel)}</p>
    <textarea id="ch-text" class="mono ch-editor" rows="22" aria-label="File text">${esc(initial)}</textarea>
    <p class="ch-count" id="ch-count">Words: ${(data.words || 0).toLocaleString()}</p>
    <div class="btn-row save-bar">
      <button type="button" class="btn primary" id="ch-save">Save</button>
      <button type="button" class="btn secondary" id="ch-cancel">Cancel</button>
    </div>`;
  const ta = $("#ch-text");
  const count = () => { $("#ch-count").textContent = "Words: " + liveWords(ta.value).toLocaleString(); };
  ta.addEventListener("input", () => { chapterDirty = ta.value !== initial; count(); });
  count();
  $("#ch-cancel").onclick = async () => {
    if (chapterDirty && !confirm("You have unsaved changes. Leave without saving?")) return;
    chapterDirty = false;
    await openBookFile(rel);
  };
  $("#ch-save").onclick = async () => {
    try {
      const r = await api("/api/view", { path: proj, rel, action: "save", text: ta.value });
      chapterDirty = false;
      say("Saved. " + (r.words || 0).toLocaleString() + " words. A backup was kept.");
      await openBookFile(r.rel || rel);
    } catch (e) { say("Not saved: " + e.message, "error"); }
  };
  ta.focus();
}

function wordChartSvg(chapters, average) {
  if (!chapters.length) return `<p class="dash-note">No chapters yet.</p>`;
  const avg = Number(average) || (chapters.reduce((s, c) => s + (c.words || 0), 0) / chapters.length) || 0;
  const max = Math.max(avg, ...chapters.map(c => c.words || 0), 1);
  const n = chapters.length;
  const slot = n <= 16 ? 40 : 26;
  const padL = 8, padR = 8, padT = 12, padB = 28;
  const w = Math.max(n * slot + padL + padR, 240);
  const h = 200;
  const innerH = h - padT - padB;
  const barW = Math.min(28, slot - 6);
  const avgY = padT + innerH * (1 - avg / max);
  const bars = chapters.map((c, i) => {
    const words = c.words || 0;
    const x = padL + i * slot + (slot - barW) / 2;
    const bh = Math.max((words / max) * innerH, words ? 2 : 1);
    const y = padT + innerH - bh;
    const band = c.band || "avg";
    const title = (c.title || ("Chapter " + (i + 1))) + " — " + words.toLocaleString() + " words";
    return `<g class="bar-${esc(band)}">
      <rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${barW}" height="${bh.toFixed(1)}" rx="2"><title>${esc(title)}</title></rect>
      <text x="${(x + barW / 2).toFixed(1)}" y="${h - 10}" text-anchor="middle">${i + 1}</text>
    </g>`;
  }).join("");
  return `<div class="chart-scroll"><svg class="word-chart" viewBox="0 0 ${w} ${h}" style="min-width:${w}px" width="100%" height="200" role="img" aria-label="Words per chapter, average ${Math.round(avg).toLocaleString()}">
    <line class="avg-line" x1="${padL}" x2="${w - padR}" y1="${avgY.toFixed(1)}" y2="${avgY.toFixed(1)}" />
    ${bars}
  </svg></div>`;
}

function reviewCountChart(counts) {
  const rows = [
    ["timeline", "Timeline items"],
    ["plot", "Plot items"],
    ["repeated_words", "Repeated words"],
    ["repeated_phrases", "Repeated phrases"],
    ["aiisms", "AI-isms"],
    ["unread", "Unread by Grok"],
  ];
  const c = counts || {};
  const max = Math.max(1, ...rows.map(([k]) => c[k] || 0));
  return `<div class="rev-bars" role="img" aria-label="Draft review counts">` +
    rows.map(([k, label]) => {
      const n = c[k] || 0;
      const pct = n ? Math.max(8, (n / max) * 100) : 0;
      return `<div class="rev-row"><span class="rev-label">${esc(label)}</span>
        <span class="rev-track"><span class="rev-fill${n ? "" : " is-zero"}" style="width:${pct}%"></span></span>
        <span class="rev-n">${n}</span></div>`;
    }).join("") + `</div>`;
}

/* A small accessible line chart: points = [{date, value}]. */
function lineChartSvg(points, opts = {}) {
  const w = opts.w || 320, h = opts.h || 110, padL = opts.small ? 6 : 44, padR = 8, padT = 10, padB = opts.small ? 6 : 24;
  if (!points.length) return "";
  const xs = points.map(p => Date.parse(p.date + "T00:00:00Z") / 864e5);
  const ys = points.map(p => p.value);
  let x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = opts.zero ? 0 : Math.min(...ys), y1 = Math.max(...ys);
  if (x1 === x0) { x0 -= 1; x1 += 1; }
  if (y1 === y0) { y1 += 1; y0 = Math.max(0, y0 - 1); }
  const X = x => padL + (x - x0) / (x1 - x0) * (w - padL - padR), Y = y => padT + (1 - (y - y0) / (y1 - y0)) * (h - padT - padB);
  const path = points.map((p, i) => (i ? "L" : "M") + X(xs[i]).toFixed(1) + " " + Y(ys[i]).toFixed(1)).join(" ");
  const dots = points.map((p, i) => `<circle cx="${X(xs[i]).toFixed(1)}" cy="${Y(ys[i]).toFixed(1)}" r="${opts.small ? 2 : 3}" class="lc-dot"><title>${esc(p.date)}: ${esc(String(p.value))}</title></circle>`).join("");
  const fmt = v => Number.isInteger(v) ? v.toLocaleString() : String(v);
  const axes = opts.small ? "" : `<text x="${padL - 4}" y="${padT + 4}" text-anchor="end" class="lc-ax">${esc(fmt(y1))}</text><text x="${padL - 4}" y="${h - padB}" text-anchor="end" class="lc-ax">${esc(fmt(y0))}</text>
    <text x="${padL}" y="${h - 6}" class="lc-ax">${esc(points[0].date)}</text><text x="${w - padR}" y="${h - 6}" text-anchor="end" class="lc-ax">${esc(points[points.length - 1].date)}</text>
    <line x1="${padL}" y1="${h - padB}" x2="${w - padR}" y2="${h - padB}" class="lc-axis"/>`;
  return `<svg class="linechart" viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(opts.label || "Chart")}: ${points.length} points from ${esc(points[0].date)} to ${esc(points[points.length - 1].date)}, last value ${esc(fmt(ys[ys.length - 1]))}">${axes}<path d="${path}" class="lc-line" fill="none"/>${dots}</svg>`;
}
function changeText(ch, isFloat) {
  if (!ch) return "";
  const sgn = ch.delta > 0 ? "+" : "";
  const pct = ch.percent != null ? ` (${sgn}${ch.percent}%)` : "";
  return `${sgn}${isFloat ? ch.delta : ch.delta.toLocaleString()}${pct} since ${ch.since}`;
}

function dashGoalsCard(g) {
  if (!g) return "";
  const gd = g.goals.daily, gw = g.goals.weekly;
  const pct = (n, goal) => goal ? Math.min(100, Math.round(n * 100 / goal)) : 0;
  const bar = (label, n, goal) => goal ? `<div class="goal-line"><span>${label}: <strong>${n.toLocaleString()}</strong> of ${goal.toLocaleString()} words</span>
      <div class="goal-bar" role="progressbar" aria-valuemin="0" aria-valuemax="${goal}" aria-valuenow="${Math.min(n, goal)}" aria-label="${label}"><span style="width:${pct(n, goal)}%"></span></div>
      <span class="dash-note">${n >= goal ? "Goal reached!" : (goal - n).toLocaleString() + " to go"}</span></div>` : "";
  const max = Math.max(1, ...g.chart.map(c => c.words), gd || 0);
  const w = 560, h = 120, pad = 16, bw = (w - pad * 2) / g.chart.length;
  const bars = g.chart.map((c, i) => {
    const bh = c.words / max * (h - 34);
    return `<rect x="${(pad + i * bw + 1).toFixed(1)}" y="${(h - 20 - bh).toFixed(1)}" width="${Math.max(1, bw - 2).toFixed(1)}" height="${bh.toFixed(1)}" class="goal-col${c.met ? " met" : ""}"><title>${esc(c.date)}: ${c.words.toLocaleString()} new words</title></rect>`;
  }).join("");
  const goalLine = gd ? `<line x1="${pad}" x2="${w - pad}" y1="${(h - 20 - gd / max * (h - 34)).toFixed(1)}" y2="${(h - 20 - gd / max * (h - 34)).toFixed(1)}" class="goal-target"/>` : "";
  const streak = gd ? `<span class="pill ${g.streak ? "ok" : ""}">Streak: ${g.streak} day${g.streak === 1 ? "" : "s"}</span>${g.best_streak > g.streak ? ` <span class="dash-note">best ${g.best_streak}</span>` : ""}` : "";
  const st = (g.master && g.master.keys) || {};
  const where = k => { const e = st["word_goals." + k]; return e && e.state === "master" ? "master default" : e && e.state === "book" ? "set for this book" : ""; };
  return `<div class="card dash-card" id="goals-card"><h3>Writing goals</h3>
    <div class="goal-top">${streak}<span class="dash-note">Book total: ${g.total_words.toLocaleString()} words</span></div>
    ${bar("Today", g.today_words, gd)}${bar("This week (from Monday)", g.week_words, gw)}
    ${gd || gw ? `<svg class="goal-chart" viewBox="0 0 ${w} ${h}" role="img" aria-label="New words per day for the last ${g.chart.length} days"><line x1="${pad}" x2="${w - pad}" y1="${h - 20}" y2="${h - 20}" class="lc-axis"/>${goalLine}${bars}
       <text x="${pad}" y="${h - 5}" class="lc-ax">${esc(g.chart[0].date)}</text><text x="${w - pad}" y="${h - 5}" text-anchor="end" class="lc-ax">${esc(g.chart[g.chart.length - 1].date)}</text></svg>` : `<p class="dash-note">Set a daily or weekly goal to see your progress and streak.</p>`}
    <details><summary>Change goals</summary>
      <div class="codex-add">${field("gl-daily", "Daily goal (words)" + (where("daily") ? " \u2014 " + where("daily") : ""), gd || "", { short: true })}${field("gl-weekly", "Weekly goal (words)" + (where("weekly") ? " \u2014 " + where("weekly") : ""), gw || "", { short: true })}
      <div class="btn-row"><button type="button" class="btn secondary" id="gl-save">Save for this book</button> <button type="button" class="btn secondary" id="gl-default">Save as master default</button></div></div>
      <p class="dash-note">Words written per day come from the book's word count, noted when the Dashboard opens, after a build and when you save a chapter in the editor. Words typed in another program are counted the next time one of those happens. Leave a goal blank to remove it.</p></details></div>`;
}

function dashWordsCard(s) {
  const ch = s.chapters || [];
  const avg = s.words_average || 0;
  const table = `<table class="word-table"><caption>Chapter list</caption>
    <thead><tr><th scope="col">#</th><th scope="col">Title</th><th scope="col">Words</th></tr></thead>
    <tbody>${ch.map((c, i) => {
      const tag = c.band === "high" ? ' <span class="band-tag">above average</span>' : c.band === "low" ? ' <span class="band-tag">below average</span>' : "";
      return `<tr class="band-${esc(c.band || "avg")}"><td>${i + 1}</td><td>${esc(c.title)}${tag}</td><td>${(c.words || 0).toLocaleString()}</td></tr>`;
    }).join("")}</tbody></table>`;
  return `<div class="card dash-card">
    <h3>Words per chapter</h3>
    ${wordChartSvg(ch, avg)}
    <p class="dash-note">Average: ${Math.round(avg).toLocaleString()} words (dashed line). Teal bars near the average; darker teal is well above; gold is well below (more than 25%). Word counts are chapter body text only — they don't include chapter titles or scene-break marks.</p>
    <details class="word-details"${ch.length <= 12 ? " open" : ""}><summary>Show each chapter's word count</summary>
      <div class="table-scroll">${table}</div>
    </details>
  </div>`;
}

function dashRRCard(rr) {
  if (!rr) return "";
  if (!rr.rows.length) {
    return `<div class="card dash-card"><h3>Royal Road stats</h3><p class="dash-note">Keep a log of your views, followers and favorites over time. Nothing is fetched from Royal Road; you type or paste the numbers. <button type="button" class="linkish" data-goto="rrstats">Add your first numbers</button></p></div>`;
  }
  const bits = ["views", "followers", "favorites"].filter(k => rr.latest[k] != null).map(k => {
    const f = rr.fields[k], ch = rr.changes[k];
    return `<div class="rr-mini"><span class="stat-label">${esc(f.label)}</span><span class="stat-value">${rr.latest[k].toLocaleString()}</span>
      <span class="stat-sub ${ch && ch.delta > 0 ? "rr-up" : ""}">${ch ? esc(changeText(ch, false)) : "first entry"}</span></div>`;
  }).join("");
  const spark = rr.series.views.length > 1 ? lineChartSvg(rr.series.views, { label: "Total views", small: true, w: 220, h: 50 }) : "";
  return `<div class="card dash-card"><h3>Royal Road stats</h3>
    <div class="rr-mini-row">${bits}<div class="rr-spark">${spark}</div></div>
    <p class="dash-note">Last entry ${esc(rr.latest.date)}. <button type="button" class="linkish" data-goto="rrstats">Add today's numbers or see all charts</button></p></div>`;
}

function dashChecksCard(lb, pill) {
  if (!lb || !lb.kdp) {
    return `<div class="card dash-card"><h3>Build checks</h3><p class="dash-note">No build yet. Run Build EPUB from Build &amp; tools to see a KDP check here.</p></div>`;
  }
  const k = lb.kdp;
  const err = k.errors || 0, warn = k.warnings || 0;
  const total = Math.max(err + warn, 1);
  const bar = (err || warn) ? `<div class="check-bar" title="${err} errors, ${warn} warnings" role="img" aria-label="${err} errors, ${warn} warnings">
      ${err ? `<span class="check-seg err" style="flex:${err}"></span>` : ""}
      ${warn ? `<span class="check-seg warn" style="flex:${warn}"></span>` : ""}
    </div>` : `<div class="check-bar is-ok" title="No errors or warnings" role="img" aria-label="No errors or warnings"><span class="check-seg ok"></span></div>`;
  const ec = lb.epubcheck && lb.epubcheck.status && lb.epubcheck.status !== "not run"
    ? ` Epubcheck: ${esc(lb.epubcheck.status)}.` : "";
  const issues = (k.issues && k.issues.length) ? k.issues
    : (k.messages || []).map(x => ({ level: "", msg: String(x), fix: null }));
  const msgs = issues.length ? `<ul class="dash-msgs">${issues.map(it => {
      const text = (it.level ? it.level.toUpperCase() + " " : "") + (it.msg || it);
      const btn = it.fix ? ` <button type="button" class="btn secondary fix-btn" data-fix="${esc(it.fix)}">Fix this</button>` : "";
      return "<li><span>" + esc(text) + "</span>" + btn + "</li>";
    }).join("")}</ul>` : "";
  return `<div class="card dash-card">
    <h3>Build checks</h3>
    <p>${pill(k.status, k.status)} ${err} errors, ${warn} warnings.${ec}${lb.stale ? " Chapters have changed since this build." : ""}</p>
    ${bar}
    ${msgs}
  </div>`;
}

function dashFilesCard(s) {
  const files = s.output_files || [];
  if (!files.length) {
    return `<div class="card dash-card"><h3>Files the toolkit made</h3><p class="dash-note">Nothing in the output folder yet. Build the book or run a tool from Build &amp; tools.</p></div>`;
  }
  const rows = files.map(f => {
    return `<tr><td>${fileLink(f)}</td><td>${esc(fmtBytes(f.size_bytes))}</td><td>${esc(fmtDate(f.modified))}</td></tr>`;
  }).join("");
  return `<div class="card dash-card">
    <h3>Files the toolkit made</h3>
    <div class="table-scroll"><table>
      <thead><tr><th scope="col">File</th><th scope="col">Size</th><th scope="col">Date</th></tr></thead>
      <tbody>${rows}</tbody>
    </table></div>
  </div>`;
}

function dashReviewCard(s) {
  const r = s.review;
  if (!r) {
    return `<div class="card dash-card"><h3>Draft review highlights</h3><p class="dash-note">No draft review yet. Run Draft review, or Draft review with Grok, from Build &amp; tools.</p></div>`;
  }
  const link = `<a href="${fileHref(r.rel || "output/review-report.md")}" data-view="${esc(r.rel || "output/review-report.md")}">Open the full report</a>`;
  if (r.error) {
    return `<div class="card dash-card"><h3>Draft review highlights</h3>
      <p>Last review: ${esc(fmtDate(r.modified))}. ${link}</p>
      <p class="dash-note">Couldn't summarize this report. Open the full file to read it.</p>
    </div>`;
  }
  const items = (r.highlights || []).map(h => {
    const where = h.where ? `<strong>${esc(h.where)}:</strong> ` : "";
    return `<li>${where}${esc(h.text)}</li>`;
  }).join("");
  const list = items ? `<p class="dash-subhead">From Grok</p><ul class="dash-highlights">${items}</ul>` : "";
  return `<div class="card dash-card">
    <h3>Draft review highlights</h3>
    <p>Last review: ${esc(fmtDate(r.modified))}. ${link}</p>
    ${reviewCountChart(r.counts)}
    ${list}
  </div>`;
}

const VIEWS = {
  async wizard(m) {
    if (!wizard.defaults) {
      wizard.defaults = await api("/api/wizard/defaults");
      if (!wizard.author) wizard.author = wizard.defaults.author || "";
      (wizard.defaults.sections || []).forEach(id => {
        if (wizard.sections[id] === undefined) wizard.sections[id] = (wizard.defaults.default_on || []).includes(id);
      });
    }
    renderWizard(m);
  },

  async library(m) {
    let lib = await api("/api/library");
    const render = () => {
      const q = $("#lq").value.trim().toLowerCase(), fs = $("#lser").value, fst = $("#lst").value;
      const rows = lib.books.filter(b =>
        (!q || (b.title + " " + (b.subtitle || "")).toLowerCase().includes(q)) &&
        (!fs || (fs === "__none" ? !b.series : b.series === fs)) &&
        (!fst || b.status === fst));
      let cur = null, h = "";
      rows.forEach(b => {
        if (b.series !== cur) { cur = b.series; h += `<tr class="group-row"><th scope="rowgroup" colspan="7">${esc(cur || "No series")}</th></tr>`; }
        const n = b.number == null ? "" : b.number, lb = b.last_build;
        const check = b.check ? `<span class="pill ${esc(b.check.status)}">${esc(b.check.status)}</span>${b.check.epubcheck !== "not run" ? " · epubcheck " + esc(b.check.epubcheck) : ""}` : "";
        h += `<tr>
          <td>${n}</td>
          <td>${b.is_project ? `<button type="button" class="btn ghost" data-p="${esc(b.path)}">${esc(b.title)}</button>` : esc(b.title)}</td>
          <td>${esc(b.status)}${b.problem ? " — " + esc(b.problem) : ""}</td>
          <td>${b.chapters == null ? "" : b.chapters}</td>
          <td>${b.words == null ? "" : b.words.toLocaleString()}</td>
          <td>${lb ? esc(fmtDate(lb.built)) + " (" + esc(lb.edition) + ")" : (b.is_project ? "not built" : "")}</td>
          <td>${check}</td>
        </tr>`;
      });
      $("#ltab").innerHTML = h || `<tr><td colspan="7">No books match.</td></tr>`;
      m.querySelectorAll("[data-p]").forEach(b => b.onclick = async () => {
        try { const r = await api("/api/projects/add", { path: b.dataset.p }); proj = r.path; localStorage.setItem("proj", proj); say("Opened " + proj); show("dashboard"); }
        catch (e) { say("Error: " + e.message, "error"); }
      });
    };
    const draw = () => {
      const t = lib.totals;
      m.innerHTML = `<div class="page-head"><h2>Library</h2><button type="button" class="btn primary" id="new-book">New book</button></div>
        <div class="card">
          ${field("lroot", "Library folder", lib.root || "", { path: true })}
          <div class="btn-row"><button type="button" class="btn primary" id="lload">Load library</button></div>
          <p class="hint" style="margin-left:0">Every folder with a book.yaml under it is a book.</p>
        </div>` + (t ? `<p class="lede">${t.books} books (${t.projects} projects, ${t.not_projects} not set up yet), ${t.words.toLocaleString()} words.${lib.master ? " Master folder: " + esc(lib.master) + "." : ""}</p>
        <div class="filters card">
          ${field("lq", "Search by title", "")}
          ${fieldSelect("lser", "Series", `<select id="lser"><option value="">All series</option><option value="__none">No series</option>${lib.series.map(x => `<option value="${esc(x)}">${esc(x)}</option>`).join("")}</select>`)}
          ${fieldSelect("lst", "Status", `<select id="lst"><option value="">All statuses</option>${Object.keys(t.by_status).sort().map(x => `<option value="${esc(x)}">${esc(x)} (${t.by_status[x]})</option>`).join("")}</select>`)}
        </div>
        <div class="card" style="overflow:auto">
          <table><caption>Books by series, then number. Choose a title to open its dashboard and settings.</caption>
          <thead><tr><th scope="col">#</th><th scope="col">Title</th><th scope="col">Status</th><th scope="col">Chapters</th><th scope="col">Words</th><th scope="col">Last build</th><th scope="col">Check</th></tr></thead>
          <tbody id="ltab"></tbody></table>
        </div>` : `<div class="empty-card card"><p>Enter the folder that holds your books to see them all in one place.</p></div>`);
      bindBrowse(m);
      $("#new-book").onclick = startWizard;
      $("#lload").onclick = async () => {
        try { lib = await api("/api/library", { root: $("#lroot").value }); say("Library loaded."); draw(); }
        catch (e) { say("Error: " + e.message, "error"); }
      };
      if (t) { ["lq", "lser", "lst"].forEach(i => $("#" + i).addEventListener(i === "lq" ? "input" : "change", render)); render(); }
    };
    draw();
  },

  async master(m) {
    let v = await api("/api/master");
    SCH = await api("/api/schema");
    const draw = () => {
      const a = v.author || {}, cr = v.copyright || {}, ai = v.ai_usage || {}, ty = v.typography || {};
      const fonts = SCH.typography_fonts || {}, themes = SCH.typography_themes || [];
      const fopt = (cur) => `<option value="">(theme default)</option>` + Object.entries(fonts).map(([k, l]) => `<option value="${esc(k)}"${k == cur || l == cur ? " selected" : ""}>${esc(l)}</option>`).join("");
      m.innerHTML = `<h2>Master settings</h2>
        <p class="lede">Established author material used by every book. A book's own settings override this.</p>
        <div class="card">
          <h3>Location</h3>
          <p class="path-readonly" id="mpath">${esc(v.dir || "")}</p>
          <div class="btn-row">
            <button type="button" class="btn secondary" id="mchange">Change location</button>
            <input type="hidden" id="mdir" value="${esc(v.dir || "")}">
          </div>
        </div>
        ${v.can_import ? `<div class="status warn">Your old setup profile has author details that are not in this master folder yet.
          <div class="btn-row"><button type="button" class="btn primary" id="mimport">Import from old profile</button></div></div>` : ""}
        <nav class="subnav" aria-label="Master sections">
          <a href="#m-author">Author</a><a href="#m-copyright">Copyright</a><a href="#m-alsoby">Also By</a>
          <a href="#m-ai">AI usage</a><a href="#m-defaults">Book defaults</a><a href="#m-typo">Typography defaults</a><a href="#m-pages">Reusable pages</a>
        </nav>

        <form id="mf-author" class="card">
        <section id="m-author">
          <h3>Author</h3>
          <p class="lede">Saved in author.yaml. Every book inherits this unless it sets its own values.</p>
          ${field("ma_legal", "Legal name", a.legal_name)}
          ${field("ma_pen", "Pen name", a.pen_name)}
          ${fieldSelect("ma_crn", "Name on copyright", sel("ma_crn", { "": "(default)", legal: "Legal name", pen: "Pen name" }, a.copyright_name || ""))}
          ${field("ma_bio", "Bio", a.bio, { area: true, rows: 4 })}
          ${field("ma_photo", "Photo", a.photo, { path: true, kind: "file" })}
          ${field("ma_web", "Website", a.website)}
          ${field("ma_news", "Newsletter URL", a.newsletter)}
          <fieldset><legend>Social links (handle or URL)</legend>
            ${Object.entries(SCH.platforms || {}).map(([k, l]) => field("ma_soc_" + k, l, (a.social || {})[k])).join("")}
          </fieldset>
          ${field("ma_custom", "Custom links", (a.custom_links || []).map(c => (c && c.label ? c.label + "=" : "") + (c && c.url ? c.url : (c || ""))).join("\n"), { area: true, rows: 3, placeholder: "Label=https://..." })}
          <div class="save-bar"><button class="btn primary" type="submit">Save author</button></div>
        </section></form>

        <form id="mf-cr" class="card">
        <section id="m-copyright">
          <h3>Copyright</h3>
          ${field("mc_holder", "Copyright holder", cr.holder)}
          ${field("mc_year", "Year", cr.year, { short: true })}
          ${fieldSelect("mc_lic", "License", sel("mc_lic", { ...SCH.licenses, custom: "Custom text" }, cr.license || "all-rights-reserved"))}
          ${field("mc_text", "Custom license wording", cr.license_text, { area: true, rows: 3 })}
          ${field("mc_lines", "Extra lines", (cr.lines || []).join("\n"), { area: true, rows: 3 })}
          <div class="save-bar"><button class="btn primary" type="submit">Save copyright</button></div>
        </section></form>

        <form id="mf-also" class="card">
        <section id="m-alsoby">
          <h3>Also By</h3>
          <p class="lede">Your master list of books, as YAML. Each book leaves itself out of its own Also By page.</p>
          ${field("malso", "also-by.yaml", v.files["also-by.yaml"] || "", { area: true, rows: 10, mono: true })}
          <div class="save-bar"><button class="btn primary" type="submit">Save Also By</button></div>
        </section></form>

        <form id="mf-ai" class="card">
        <section id="m-ai">
          <h3>AI usage</h3>
          ${fieldSelect("mai_level", "Text authorship", sel("mai_level", { "": "(not set)", ...SCH.levels }, ai.level || ""))}
          <fieldset><legend>AI was used for</legend>${chk("mai_uses", SCH.uses, ai.uses)}</fieldset>
          <fieldset><legend>My own contributions</legend>${chk("mai_contrib", SCH.contributions, ai.contributions)}</fieldset>
          ${field("mai_tools", "Tools named", (ai.tools || []).join(", "))}
          ${field("mai_note", "Note", ai.note, { area: true, rows: 3 })}
          <div class="save-bar"><button class="btn primary" type="submit">Save AI usage</button></div>
        </section></form>

        <form id="mf-defaults" class="card">
        <section id="m-defaults">
          <h3>Book defaults</h3>
          <p class="lede">Any Book setting can have a default for all your books. It is used by every book that does not set that value itself (precedence: the book's own setting, then this list, then the toolkit's built-in default). Write it as YAML, using the same names as <code>book.yaml</code>. Example:</p>
          <pre class="mono" style="margin:.2rem 0 .6rem">language: en
store: kdp
sections:
  dedication: false      # Dedication off unless a book turns it on
  sneak_peek: false
about_author: Short bio used by every book.
grok:
  continuity_model: grok-4</pre>
          <p class="lede">Copyright, AI usage and typography have their own cards above and below. Title, subtitle, description and version are different for every book. In a book's <strong>Book settings</strong>, <em>Save as master default</em> adds to this list for you.</p>
          ${field("mdef", "defaults.yaml", (v.files || {})["defaults.yaml"] || "", { area: true, rows: 10, mono: true })}
          <div class="save-bar"><button class="btn primary" type="submit">Save book defaults</button></div>
        </section></form>

        <form id="mf-ty" class="card">
        <section id="m-typo">
          <h3>Typography defaults</h3>
          ${fieldSelect("mty_theme", "Theme", `<select id="mty_theme">` + (themes.map(n => `<option value="${esc(n)}"${n == (ty.theme || "classic") ? " selected" : ""}>${esc(n)}</option>`).join("")) + `</select>`)}
          ${fieldSelect("mty_body", "Body font", `<select id="mty_body">${fopt(ty.body_font || "")}</select>`)}
          ${fieldSelect("mty_head", "Heading font", `<select id="mty_head">${fopt(ty.heading_font || "")}</select>`)}
          ${field("mty_pt", "Print body size (pt)", ty.print_size, { short: true })}
          ${fieldSelect("mty_para", "Paragraphs", sel("mty_para", { indent: "First-line indent", block: "Block, no indent" }, ty.paragraph || "indent"))}
          <div class="save-bar"><button class="btn primary" type="submit">Save typography defaults</button></div>
        </section></form>

        <section class="card" id="m-pages">
          <h3>Reusable pages</h3>
          <p class="lede">Reference a page from a book with, for example, <code>about_author: {page: about-the-author}</code>.</p>
          ${v.exists ? `${fieldSelect("mf", "File or page", `<select id="mf">${Object.keys(v.pages).map(n => `<option value="p:${esc(n)}">pages/${esc(n)}.md</option>`).join("")}<option value="new">New reusable page…</option></select>`)}
            ${field("mnew", "New page name", "")}
            ${field("mt", "Contents", "", { area: true, rows: 12, mono: true })}
            <div class="btn-row"><button type="button" class="btn primary" id="msave">Save page</button></div>` : "<p>No master folder yet.</p>"}
        </section>`;

      bindBrowse(m);
      if (v.can_import) $("#mimport").onclick = async () => {
        try { v = await api("/api/master", { action: "import_profile", dir: v.dir }); say("Imported from your old profile."); draw(); }
        catch (e) { say("Error: " + e.message, "error"); }
      };
      $("#mchange").onclick = async () => {
        const hidden = $("#mdir");
        hidden.value = v.dir || "";
        await browseInto(hidden, "directory");
        if (!hidden.value || hidden.value === v.dir) return;
        try {
          v = await api("/api/master", { action: "init", dir: hidden.value });
          v = await api("/api/master", { action: "use", dir: hidden.value });
          say("Master folder moved to " + hidden.value);
          draw();
        } catch (e) { say("Error: " + e.message, "error"); }
      };

      const val = id => ($("#" + id) ? $("#" + id).value.trim() : "");
      $("#mf-author").onsubmit = async e => {
        e.preventDefault();
        const social = {};
        Object.keys(SCH.platforms || {}).forEach(k => { if (val("ma_soc_" + k)) social[k] = val("ma_soc_" + k); });
        const custom = val("ma_custom").split("\n").map(s => s.trim()).filter(Boolean).map(s => {
          if (s.includes("=")) { const [label, ...rest] = s.split("="); return { label: label.trim(), url: rest.join("=").trim() }; }
          return { url: s };
        });
        const data = { ...a, legal_name: val("ma_legal") || undefined, pen_name: val("ma_pen") || undefined,
          copyright_name: val("ma_crn") || undefined, bio: val("ma_bio") || undefined, photo: val("ma_photo") || undefined,
          website: val("ma_web") || undefined, newsletter: val("ma_news") || undefined, social, custom_links: custom };
        Object.keys(data).forEach(k => (data[k] === undefined || data[k] === "" || (Array.isArray(data[k]) && !data[k].length) || (typeof data[k] === "object" && !Array.isArray(data[k]) && !Object.keys(data[k]).length)) && delete data[k]);
        try { v = await api("/api/master", { action: "save_map", dir: v.dir, name: "author.yaml", data }); say("Author saved."); draw(); }
        catch (er) { say("Not saved: " + er.message, "error"); }
      };
      $("#mf-cr").onsubmit = async e => {
        e.preventDefault();
        const lines = val("mc_lines").split("\n").map(s => s.trim()).filter(Boolean);
        const data = { holder: val("mc_holder") || undefined, year: val("mc_year") || undefined, license: val("mc_lic"),
          license_text: val("mc_text") || undefined, lines: lines.length ? lines : undefined };
        Object.keys(data).forEach(k => data[k] === undefined && delete data[k]);
        try { v = await api("/api/master", { action: "save_map", dir: v.dir, name: "copyright.yaml", data }); say("Copyright saved."); draw(); }
        catch (er) { say("Not saved: " + er.message, "error"); }
      };
      $("#mf-also").onsubmit = async e => {
        e.preventDefault();
        try { v = await api("/api/master", { action: "save", dir: v.dir, name: "also-by.yaml", text: $("#malso").value }); say("Also By saved."); draw(); }
        catch (er) { say("Not saved: " + er.message, "error"); }
      };
      $("#mf-ai").onsubmit = async e => {
        e.preventDefault();
        const vals = n => $$("input[name=" + n + "]:checked").map(x => x.value);
        const data = { level: val("mai_level") || undefined, uses: vals("mai_uses"), contributions: vals("mai_contrib"),
          tools: val("mai_tools") ? val("mai_tools").split(",").map(s => s.trim()) : [], note: val("mai_note") || undefined };
        Object.keys(data).forEach(k => (data[k] === undefined || (Array.isArray(data[k]) && !data[k].length)) && delete data[k]);
        try { v = await api("/api/master", { action: "save_map", dir: v.dir, name: "ai-usage.yaml", data }); say("AI usage saved."); draw(); }
        catch (er) { say("Not saved: " + er.message, "error"); }
      };
      $("#mf-defaults").onsubmit = async e => {
        e.preventDefault();
        try { v = await api("/api/master", { action: "save", dir: v.dir, name: "defaults.yaml", text: $("#mdef").value }); say("Book defaults saved."); draw(); }
        catch (er) { say("Not saved: " + er.message, "error"); }
      };
      $("#mf-ty").onsubmit = async e => {
        e.preventDefault();
        const data = { theme: val("mty_theme"), body_font: val("mty_body") || undefined, heading_font: val("mty_head") || undefined,
          print_size: val("mty_pt") ? Number(val("mty_pt")) : undefined, paragraph: val("mty_para") };
        Object.keys(data).forEach(k => data[k] === undefined && delete data[k]);
        try { v = await api("/api/master", { action: "save_map", dir: v.dir, name: "typography.yaml", data }); say("Typography defaults saved."); draw(); }
        catch (er) { say("Not saved: " + er.message, "error"); }
      };
      if (v.exists) {
        const load = () => {
          const [k, n] = ($("#mf").value || "").split(/:(.*)/);
          $("#mt").value = k === "p" ? (v.pages[n] || "") : "";
        };
        $("#mf").onchange = load; load();
        $("#msave").onclick = async () => {
          const selv = $("#mf").value;
          let body = { action: "save", dir: v.dir, text: $("#mt").value };
          if (selv === "new") { body.page = 1; body.name = $("#mnew").value.trim(); }
          else { const [k, n] = selv.split(/:(.*)/); body.name = n; if (k === "p") body.page = 1; }
          try { v = await api("/api/master", body); say("Saved " + body.name); draw(); }
          catch (e) { say("Not saved: " + e.message, "error"); }
        };
      }
    };
    draw();
  },

  async projects(m) {
    const ps = await api("/api/projects");
    SCH = SCH.home ? SCH : await api("/api/schema");
    const home = SCH.home || "";
    m.innerHTML = `<div class="page-head"><h2>Projects</h2><button type="button" class="btn primary" id="new-book">New book</button></div>` +
      (ps.length ? `<ul class="project-list">` + ps.map(p => `<li><button type="button" class="btn primary" data-p="${esc(p.path)}">Open</button> <span><strong>${esc(p.title)}</strong> by ${esc(p.author)}<br><small>${esc(p.path)}</small></span></li>`).join("") + `</ul>` : `<div class="empty-card card"><p>No projects yet. Start a new book, or add an existing folder.</p></div>`) +
      `<div class="card"><h3>Open an existing project folder</h3>
        ${field("ep", "Folder path", "", { path: true })}
        <div class="btn-row"><button type="button" class="btn primary" id="add">Add project</button></div>
      </div>
      <div class="card"><h3>New project</h3>
        ${field("nt", "Title", "")}
        ${field("na", "Author name", "")}
        ${field("np", "Folder path", home ? joinPath(home, "new-book") : "", { path: true })}
        <p class="hint" style="margin-left:0">Defaults to your toolkit home folder, with a name from the title.</p>
        <div class="btn-row"><button type="button" class="btn primary" id="new">Create project</button></div>
      </div>`;
    bindBrowse(m);
    $("#new-book").onclick = startWizard;
    m.querySelectorAll("[data-p]").forEach(b => b.onclick = () => { proj = b.dataset.p; localStorage.setItem("proj", proj); say("Opened " + proj); show("dashboard"); });
    $("#add").onclick = async () => {
      try { const r = await api("/api/projects/add", { path: $("#ep").value }); proj = r.path; localStorage.setItem("proj", proj); say("Added"); show("dashboard"); }
      catch (e) { say("Error: " + e.message, "error"); }
    };
    let pathAuto = true;
    $("#nt").addEventListener("input", () => {
      if (!pathAuto) return;
      $("#np").value = joinPath(home || SCH.home || "", slugify($("#nt").value));
    });
    $("#np").addEventListener("input", () => { pathAuto = false; });
    $("#new").onclick = async () => {
      try {
        let path = $("#np").value.trim();
        if (!path) path = joinPath(home, slugify($("#nt").value));
        const r = await api("/api/projects/new", { path, title: $("#nt").value, author: $("#na").value });
        proj = r.path; localStorage.setItem("proj", proj); say("Project created"); show("settings");
      } catch (e) { say("Error: " + e.message, "error"); }
    };
  },



  async dashboard(m) {
    const s = await api("/api/status?path=" + encodeURIComponent(proj));
    const lb = s.last_build;
    let rr = null, gl = null;
    try { rr = await api("/api/rrstats?path=" + encodeURIComponent(proj)); } catch (_) {}
    try { gl = await api("/api/goals?path=" + encodeURIComponent(proj)); } catch (_) {}
    const pill = (st, label) => `<span class="pill ${st}">${esc(label)}</span>`;
    const serialWarn = (s.serial && s.serial.warnings || []).map(w => tidySerialWarning(w, s.serial)).filter(Boolean);
    const created = justCreated && justCreated.path === proj ? justCreated : null;
    if (created) justCreated = null;
    const epub = created && (created.epub || (created.files || []).find(f => String(f).endsWith(".epub")));
    const chk = created && created.check;
    const welcome = created ? `<div class="card success-card">
        <h3>Your book is ready</h3>
        <p>${epub ? `<a href="/file?path=${encodeURIComponent(proj)}&rel=${encodeURIComponent(epub)}&t=${T}" download>Download the EPUB</a>` : "The EPUB will appear here after a successful build."}</p>
        <p>KDP check: ${chk ? (chk.code === 0 ? "finished" : "finished with problems") : "not run"}. Full messages are on this page and in the log.</p>
        ${created.laterCover ? `<p><button type="button" class="btn secondary" id="to-cover">Make a cover</button></p>` : ""}
      </div>` : "";
    m.innerHTML = `<h2>${esc(s.title)}</h2>
      <p class="lede">by ${esc(s.author)}${s.subtitle ? " · " + esc(s.subtitle) : ""}${s.series ? " · " + esc(s.series) : ""}</p>
      ${welcome}
      <div class="stats">
        <article class="stat card"><p class="stat-label">Words</p><p class="stat-value">${s.word_count.toLocaleString()}</p></article>
        <article class="stat card"><p class="stat-label">Chapters</p><p class="stat-value">${s.chapters.length}</p></article>
        <article class="stat card"><p class="stat-label">Version</p><p class="stat-value">${esc(s.version || "not set")}</p><p class="stat-sub">Build ${s.build}</p></article>
        <article class="stat card"><p class="stat-label">Last build</p><p class="stat-value">${lb ? esc(fmtDay(lb.built)) : "Never"}</p><p class="stat-sub">${lb ? esc(fmtTime(lb.built)) + " · " + esc(lb.file) + (lb.stale ? " · chapters changed" : "") : ""}</p></article>
        <article class="stat card"><p class="stat-label">Check</p><p class="stat-value">${lb && lb.kdp ? pill(lb.kdp.status, lb.kdp.status) : pill("warn", "No build")}</p>
          <p class="stat-sub">${lb && lb.kdp ? `${lb.kdp.errors} errors, ${lb.kdp.warnings} warnings` : ""}</p></article>
      </div>` +
      (lb ? `<div class="status ${lb.kdp.status}"><strong>Last build: ${esc(lb.file)}</strong> (${esc(fmtDate(lb.built))}). KDP check: ${lb.kdp.status.toUpperCase()}, ${lb.kdp.errors} errors, ${lb.kdp.warnings} warnings.${lb.stale ? " Chapters changed since this build." : ""}</div>` : `<div class="status warn">No build yet.</div>`) +
      `<p>Last backup: ${s.last_backup ? esc(fmtDate(s.last_backup.time) + " (" + s.last_backup.file + ")") : "none"}. Revisions: ${s.revisions.count}${s.revisions.last ? " (latest: " + esc(s.revisions.last.message) + ")" : ""}.</p>` +
      (s.serial && !s.serial.error ? `<div class="card"><h3>Serial</h3>
        <p>Buffer: ${s.serial.buffer_chapters} chapters not live, ${s.serial.releases_left} releases planned, next ${esc(s.serial.next_release ? fmtDate(s.serial.next_release) : "none")}.</p>
        ${serialWarn.length ? `<p>${serialWarn.map(w => "<strong>" + esc(w) + "</strong>").join(" ")}</p>` : ""}</div>` : "") +
      dashGoalsCard(gl) + dashRRCard(rr) + dashWordsCard(s) + dashChecksCard(lb, pill) + dashFilesCard(s) + dashReviewCard(s);
    const toCover = $("#to-cover");
    if (toCover) toCover.onclick = () => show("cover");
    m.querySelectorAll("[data-goto]").forEach(b => { b.onclick = () => show(b.dataset.goto); });
    const goalAct = async (action, msg) => {
      try { await api("/api/goals", { path: proj, action, daily: $("#gl-daily").value, weekly: $("#gl-weekly").value }); say(msg); await show("dashboard"); }
      catch (e) { say("Error: " + e.message, "error"); }
    };
    const gs = $("#gl-save"); if (gs) gs.onclick = () => goalAct("set", "Goals saved for this book.");
    const gdf = $("#gl-default"); if (gdf) gdf.onclick = () => goalAct("save_default", "Saved as the master default for all books.");
    m.querySelectorAll("[data-fix]").forEach(b => { b.onclick = () => openFix(b.dataset.fix); });
    bindFileLinks(m);
  },

  async settings(m) {
    const d = await api("/api/settings?path=" + encodeURIComponent(proj));
    SCH = await api("/api/schema");
    let info = {};
    try { info = await api("/api/sections?path=" + encodeURIComponent(proj)); } catch (_) {}
    let matter = {};
    try { matter = (await api("/api/matter?path=" + encodeURIComponent(proj))).items || {}; } catch (_) {}
    const MK = [["language", "language"], ["store", "store"], ["holder", "copyright.holder"], ["license", "copyright.license"],
      ["license_text", "copyright.license_text"], ["dedication", "dedication"], ["about_author", "about_author"], ["order", "order"],
      ["ai_level", "ai_disclosure.level"], ["ai_uses", "ai_disclosure.uses"], ["ai_contrib", "ai_disclosure.contributions"],
      ["ai_tools", "ai_disclosure.tools"], ["ai_note", "ai_disclosure.note"], ["continuity_model", "grok.continuity_model"]];
    const secIds = [...FRONT_SECTIONS, ...BACK_SECTIONS, ...REF_SECTIONS];
    const allKeys = [...MK.map(x => x[1]), ...secIds.map(x => "sections." + x)];
    let ms = { keys: {}, master: "" };
    try { ms = await api("/api/settings/master?path=" + encodeURIComponent(proj) + "&keys=" + encodeURIComponent(allKeys.join(","))); } catch (_) {}
    // a value the book does not set shows the master's value (it is used when the book is built)
    const M = (key, bookVal) => { const e = ms.keys[key]; return e && e.state === "master" ? e.master_value : bookVal; };
    const cr0 = d.copyright || {}, ai0 = d.ai_disclosure || {};
    const cr = { ...cr0, holder: M("copyright.holder", cr0.holder), license: M("copyright.license", cr0.license), license_text: M("copyright.license_text", cr0.license_text) };
    const ai = { ...ai0, level: M("ai_disclosure.level", ai0.level), uses: M("ai_disclosure.uses", ai0.uses), contributions: M("ai_disclosure.contributions", ai0.contributions),
      tools: M("ai_disclosure.tools", ai0.tools), note: M("ai_disclosure.note", ai0.note) };
    const sec = d.sections || {};
    m.innerHTML = `<h2>Book settings</h2>
      <p class="lede">Saving rewrites book.yaml (comments are not kept; a copy is saved as book.yaml.bak).</p>
      <p class="lede">Under many settings you will see whether the book is using your <strong>master default</strong> or has its own value. <strong>Save as master default</strong> makes the value you see the default for every book; <strong>Use master default</strong> removes this book's own value. Title, subtitle, description and version are different for every book, so they have no master default. Anything not on this page can be set for all books in <strong>Master settings &gt; Book defaults</strong>.${ms.master ? "" : " There is no master folder yet; the first time you save a master default one is made for you."}</p>
      <form id="sf">
        <fieldset><legend>Metadata</legend>
          ${field("title", "Title", d.title)}
          ${field("subtitle", "Subtitle", d.subtitle)}
          ${field("author", "Author", d.author)}
          ${field("language", "Language code", M("language", d.language) || "en", { short: true })}
          ${field("version", "Version", d.version, { short: true, placeholder: "1.0.0" })}
          ${field("description", "Description", d.description, { area: true, rows: 4 })}
          ${fieldSelect("store", "Store", sel("store", SCH.stores || { kdp: "Amazon KDP" }, M("store", d.store) || "kdp"))}
        </fieldset>
        <fieldset><legend>Copyright and license</legend>
          ${field("holder", "Copyright holder", cr.holder)}
          ${fieldSelect("license", "License", sel("license", { ...SCH.licenses, custom: "Custom text" }, cr.license || "all-rights-reserved"))}
          ${field("license_text", "Custom license wording", cr.license_text, { area: true, rows: 3 })}
        </fieldset>
        <fieldset><legend>Matter text</legend>
          ${field("dedication", "Dedication", M("dedication", d.dedication), { area: true, rows: 3 })}
          ${field("about_author", "About the author", M("about_author", d.about_author), { area: true, rows: 4 })}
        </fieldset>
        <fieldset><legend>Front and back matter</legend>
          <p class="lede">On includes a section when it has content. Off leaves it out. Under each one you can see where its words come from; <strong>Edit</strong> opens the file in the toolkit, <strong>Create from default</strong> writes the current words to a file in your book that the build then uses, and <strong>Use for all books</strong> saves it once in your master folder.</p>
          <div class="section-stack">
            <div><h3 class="nav-group" style="margin:0 0 .4rem">Front matter</h3>${sectionTable(FRONT_SECTIONS, sec, info, matter, ms)}</div>
            <div><h3 class="nav-group" style="margin:0 0 .4rem">Back matter</h3>${sectionTable(BACK_SECTIONS, sec, info, matter, ms)}</div>
          </div>
          <div style="margin-top:.8rem"><h3 class="nav-group" style="margin:0 0 .4rem">Author edition</h3>${sectionTable(REF_SECTIONS, sec, info, matter, ms)}</div>
          ${field("order", "Custom order", (M("order", d.order) || []).join(", "))}
          <p class="hint" style="margin-left:0">Comma-separated section ids, blank = default. Valid: ${(SCH.sections || []).join(", ")}</p>
        </fieldset>
        <fieldset><legend>AI usage page</legend>
          ${fieldSelect("ai_level", "Text authorship", sel("ai_level", { "": "(not set)", ...SCH.levels }, ai.level || ""))}
          <fieldset><legend>AI was used for</legend>${chk("ai_uses", SCH.uses, ai.uses)}</fieldset>
          <fieldset><legend>My own contributions</legend>${chk("ai_contrib", SCH.contributions, ai.contributions)}</fieldset>
          ${field("ai_tools", "Tools named", (ai.tools || []).join(", "))}
          ${field("ai_note", "Note", ai.note, { area: true, rows: 3 })}
          <p class="hint" style="margin-left:0">Turn the page on or off with the AI usage row in Front matter above.</p>
        </fieldset>
        <fieldset><legend>Grok (optional)</legend>
          ${fieldSelect("continuity_model", "Continuity model", sel("continuity_model", (() => {
            const models = { "": "Same as the review model (" + (SCH.grok_default_model || "grok-4.7") + ")" };
            (SCH.grok_text_models || []).forEach(m => { models[m] = m; });
            const cur = M("grok.continuity_model", (d.grok || {}).continuity_model);
            if (cur && !(cur in models)) models[cur] = cur;
            return models;
          })(), M("grok.continuity_model", (d.grok || {}).continuity_model) || ""))}
          <p class="hint" style="margin-left:0">Leave blank to use the same model as the rest of the review. The names in the list come from <a href="https://docs.x.ai/docs/models" target="_blank" rel="noopener">docs.x.ai</a>. This applies only to the continuity step of a Grok review, not to chapter summaries or drafts.</p>
        </fieldset>
        <div class="save-bar"><button class="btn primary" type="submit">Save settings</button></div>
      </form>`;
    const gv = id => ($("#" + id) ? $("#" + id).value.trim() : "");
    const gvals = n => $$("input[name=" + n + "]:checked").map(x => x.value);
    const list = t => t.split(",").map(x => x.trim()).filter(Boolean);
    const GET = {
      "language": () => gv("language"), "store": () => gv("store"), "copyright.holder": () => gv("holder"), "copyright.license": () => gv("license"),
      "copyright.license_text": () => gv("license_text"), "dedication": () => gv("dedication"), "about_author": () => gv("about_author"),
      "order": () => list(gv("order")), "ai_disclosure.level": () => gv("ai_level"), "ai_disclosure.uses": () => gvals("ai_uses"),
      "ai_disclosure.contributions": () => gvals("ai_contrib"), "ai_disclosure.tools": () => list(gv("ai_tools")), "ai_disclosure.note": () => gv("ai_note"),
      "grok.continuity_model": () => gv("continuity_model"),
    };
    secIds.forEach(sid => { GET["sections." + sid] = () => { const p = document.querySelector(`input[name="sec_${sid}"]:checked`); return p && p.value === "off" ? false : ""; }; });
    MK.forEach(([id, key]) => {
      const host = document.getElementById(id) ? document.getElementById(id).closest(".field") : (document.querySelector(`input[name="${id}"]`) || {}).closest ? document.querySelector(`input[name="${id}"]`).closest("fieldset") : null;
      if (host) host.insertAdjacentHTML(host.tagName === "FIELDSET" ? "beforeend" : "afterend", masterBar(key));
    });
    const initial = {};
    Object.keys(GET).forEach(k => { initial[k] = JSON.stringify(GET[k]()); });
    const drawBars = () => {
      m.querySelectorAll(".mbar").forEach(el => {
        const key = el.dataset.mkey, e = ms.keys[key] || { state: "default", has_master: false };
        const mv = e.has_master ? fmtMaster(e.master_value) : "";
        let t, b = "";
        if (e.state === "master") t = `Using the master default: <strong>${esc(mv)}</strong>`;
        else if (e.state === "book") {
          t = `Set for this book. ` + (e.has_master ? ` Master default: <strong>${esc(mv)}</strong>` : " No master default yet.");
          if (e.has_master) b += `<button type="button" class="btn secondary mx-btn" data-mbuse="${esc(key)}">Use master default</button> `;
        } else t = `<span class="is-default">Built-in default.</span>`;
        const quiet = key.startsWith("sections.") && e.state === "default" && GET[key]() === "";   // On is the built-in default
        if (e.state !== "master") b += `<button type="button" class="btn secondary mx-btn" data-mbsave="${esc(key)}">Save as master default</button>`;
        el.innerHTML = quiet ? "" : `<span class="mbar-text">${t}</span> ${b}`;
        el.style.display = quiet ? "none" : "";
      });
    };
    const refreshBar = async () => { try { ms = await api("/api/settings/master?path=" + encodeURIComponent(proj) + "&keys=" + encodeURIComponent(allKeys.join(","))); } catch (_) {} drawBars(); };
    drawBars();
    secIds.forEach(sid => $$(`input[name="sec_${sid}"]`).forEach(r => r.addEventListener("change", drawBars)));
    m.onclick = async ev => {
      const t = ev.target.closest("button");
      if (!t) return;
      try {
        if (t.dataset.mbsave) {
          let val = GET[t.dataset.mbsave]();
          if (val === "" || (Array.isArray(val) && !val.length)) val = null;
          await api("/api/settings/master", { path: proj, action: "save_default", key: t.dataset.mbsave, value: val });
          say(val === null ? "Removed the master default for that setting." : "Saved as the master default. Books that do not set their own value now use it.");
          await refreshBar();
        } else if (t.dataset.mbuse) {
          await api("/api/settings/master", { path: proj, action: "use_master", key: t.dataset.mbuse });
          say("This book now uses the master default.");
          await show("settings");
        } else if (t.dataset.mxedit) {
          await editChapter(t.dataset.mxedit, "settings");
        } else if (t.dataset.mxcreate) {
          const r = await api("/api/matter", { path: proj, action: "create", sid: t.dataset.mxcreate });
          const it = (r.items || {})[t.dataset.mxcreate] || {};
          say("Created " + (it.path || "the file") + ". The build now uses it.");
          if (it.path) await editChapter(it.path, "settings"); else await show("settings");
        } else if (t.dataset.mxmaster) {
          await api("/api/matter", { path: proj, action: "to_master", sid: t.dataset.mxmaster });
          say("Saved in your master folder. Every book without its own file for this page will use it.");
          await show("settings");
        } else if (t.dataset.mxgo) {
          const go = t.dataset.go;
          if (go === "master") await show("master");
          else { const el = document.getElementById(go); if (el) { el.scrollIntoView({ block: "center" }); el.focus(); } }
        }
      } catch (er) { say("Error: " + er.message, "error"); }
    };
    $("#sf").onsubmit = async e => {
      e.preventDefault();
      const v = id => $("#" + id).value.trim();
      const o = JSON.parse(JSON.stringify(d));
      for (const k of ["title", "subtitle", "author", "language", "version", "description", "dedication", "about_author"]) {
        if (v(k)) o[k] = v(k); else delete o[k];
      }
      if (v("store") && (v("store") !== "kdp" || o.store)) o.store = v("store"); else delete o.store;
      o.copyright = { ...(o.copyright || {}), holder: v("holder") || undefined, license: v("license"), license_text: v("license_text") || undefined };
      Object.keys(o.copyright).forEach(k => o.copyright[k] === undefined && delete o.copyright[k]);
      applySections(o);
      if (v("order")) o.order = v("order").split(",").map(s => s.trim()).filter(Boolean); else delete o.order;
      const vals = n => $$("input[name=" + n + "]:checked").map(x => x.value);
      const aiOut = { ...(o.ai_disclosure || {}), level: v("ai_level") || undefined, uses: vals("ai_uses"), contributions: vals("ai_contrib"), tools: v("ai_tools") ? v("ai_tools").split(",").map(s => s.trim()) : [], note: v("ai_note") || undefined };
      Object.keys(aiOut).forEach(k => (aiOut[k] === undefined || (Array.isArray(aiOut[k]) && !aiOut[k].length)) && delete aiOut[k]);
      if (Object.keys(aiOut).length) o.ai_disclosure = aiOut; else delete o.ai_disclosure;
      const grokOut = { ...(o.grok || {}) };
      if (v("continuity_model")) grokOut.continuity_model = v("continuity_model");
      else delete grokOut.continuity_model;
      if (Object.keys(grokOut).length) o.grok = grokOut; else delete o.grok;
      // a value still showing the master default is not copied into this book
      const drop = (obj, dotted) => { const ps = dotted.split("."); let c = obj; for (let i = 0; i < ps.length - 1; i++) { if (!c || typeof c !== "object") return; c = c[ps[i]]; } if (c && typeof c === "object") delete c[ps[ps.length - 1]]; };
      MK.forEach(([id, key]) => {
        const e = ms.keys[key];
        if (e && e.state === "master" && JSON.stringify(GET[key]()) === initial[key]) drop(o, key);
      });
      ["copyright", "ai_disclosure", "grok"].forEach(k => { if (o[k] && typeof o[k] === "object" && !Object.keys(o[k]).length) delete o[k]; });
      secIds.forEach(sid => {
        const e = ms.keys["sections." + sid];
        if (e && e.state === "master" && JSON.stringify(GET["sections." + sid]()) === initial["sections." + sid] && o.sections) {
          const cur = o.sections[sid];
          if (typeof cur === "boolean") delete o.sections[sid]; else if (cur && typeof cur === "object") { delete cur.enabled; if (!Object.keys(cur).length) delete o.sections[sid]; }
        }
      });
      if (o.sections && !Object.keys(o.sections).length) delete o.sections;
      try { await api("/api/settings", { path: proj, data: o }); say("Settings saved."); await refreshBar(); }
      catch (er) { say("Not saved: " + er.message, "error"); }
    };
  },

  async typography(m) {
    const d = await api("/api/settings?path=" + encodeURIComponent(proj));
    SCH = await api("/api/schema");
    const ty = d.typography || { theme: "classic" };
    const themes = SCH.typography_themes || [], fonts = SCH.typography_fonts || {};
    const ch = ty.chapter || {};
    const fopt = (id, cur, extra) => `<select id="${id}">${extra || ""}` + Object.entries(fonts).map(([k, l]) => `<option value="${esc(k)}"${k == cur || l == cur ? " selected" : ""}>${esc(l)}</option>`).join("") + `</select>`;
    m.innerHTML = `<h2>Typography</h2>
      <p class="lede">Themes and fonts for the EPUB and print PDF. EPUB keeps relative units; with “respect reader settings” on (the default), body size and line height are left to the reader, as KDP asks. Bundled fonts are SIL Open Font License.</p>
      <form id="tf">
        ${fieldSelect("ty_theme", "Theme", `<select id="ty_theme">` + themes.map(n => `<option value="${esc(n)}"${n == (ty.theme || "classic") ? " selected" : ""}>${esc(n)}</option>`).join("") + `</select>`)}
        ${fieldSelect("ty_body", "Body font", fopt("ty_body", ty.body_font || "", `<option value="">(theme default)</option>`))}
        ${fieldSelect("ty_head", "Heading font", fopt("ty_head", ty.heading_font || "", `<option value="">(same as body)</option>`))}
        ${fieldSelect("ty_chf", "Chapter-title font", fopt("ty_chf", ty.chapter_font || "", `<option value="">(same as heading)</option>`))}
        ${field("ty_size", "EPUB body size", ty.size, { placeholder: "e.g. 1em" })}
        ${field("ty_pt", "Print body size (pt)", ty.print_size, { short: true })}
        ${field("ty_lh", "Line height", ty.line_height, { short: true })}
        ${fieldSelect("ty_para", "Paragraphs", sel("ty_para", { indent: "First-line indent", block: "Block, no indent" }, ty.paragraph || "indent"))}
        ${field("ty_ind", "Indent (em)", ty.indent, { short: true })}
        ${fieldSelect("ty_align", "Alignment", sel("ty_align", { justify: "Justified", left: "Left" }, ty.align || "justify"))}
        ${field("ty_hyph", "Hyphenation", ty.hyphenate !== false, { check: true })}
        ${field("ty_rr", "Respect reader settings", ty.respect_reader !== false, { check: true })}
        ${field("ty_fni", "No indent on first paragraph", ty.first_no_indent !== false, { check: true })}
        ${fieldSelect("ty_num", "Chapter number style", sel("ty_num", { none: "None", numeral: "Chapter 1", word: "Chapter One", roman: "Chapter I" }, ch.number || "none"))}
        ${field("ty_title", "Show the chapter title", ch.show_title !== false, { check: true })}
        ${field("ty_orn", "Chapter ornament", ch.ornament)}
        ${field("ty_sink", "Chapter heading sink (em)", ch.sink, { short: true })}
        ${field("ty_dc", "Drop cap", ty.drop_cap, { check: true })}
        ${field("ty_sc", "Small caps on first line", ty.first_line_small_caps, { check: true })}
        ${field("ty_sb", "Scene break", ty.scene_break, { placeholder: "* * * or blank" })}
        ${fieldSelect("ty_box", "LitRPG box style", sel("ty_box", SCH.box_styles || { box: "Frame" }, (d.litrpg || {}).box_style || "box"))}
        <div class="save-bar"><button class="btn primary" type="submit">Save typography</button></div>
      </form>
      <h3>Saved box styles</h3>
      <p class="lede">Name a look once and reuse it on any LitRPG box or sign by writing <code>style=name</code> after the box word, for example <code>\`\`\`quest style=ember Relight the Lamp</code>. The frame is used in the eBook and paperback; the colours are used on Royal Road and in pictures.</p>
      <div id="bs-list"></div>
      <div class="bs-add"><label for="bs-name">New style name</label> <input id="bs-name" type="text" maxlength="24" placeholder="e.g. ember"> <button type="button" class="btn secondary" id="bs-add">Add style</button></div>
      <h3>Preview</h3>
      <p id="tywarn" role="status"></p>
      <iframe id="typrev" title="Typography preview" sandbox="allow-same-origin"></iframe>`;
    const g = id => $("#" + id);
    const collect = () => {
      const o = { theme: g("ty_theme").value };
      const set = (k, id) => { const v = g(id).value.trim(); if (v) o[k] = v; };
      set("body_font", "ty_body"); set("heading_font", "ty_head"); set("chapter_font", "ty_chf"); set("size", "ty_size");
      if (g("ty_pt").value.trim()) o.print_size = Number(g("ty_pt").value);
      if (g("ty_lh").value.trim()) o.line_height = Number(g("ty_lh").value) || g("ty_lh").value;
      o.paragraph = g("ty_para").value; set("indent", "ty_ind"); o.align = g("ty_align").value;
      o.hyphenate = g("ty_hyph").checked; o.respect_reader = g("ty_rr").checked; o.first_no_indent = g("ty_fni").checked;
      o.chapter = { number: g("ty_num").value, show_title: g("ty_title").checked, ornament: g("ty_orn").value, sink: g("ty_sink").value };
      o.drop_cap = g("ty_dc").checked; o.first_line_small_caps = g("ty_sc").checked; set("scene_break", "ty_sb");
      return o;
    };
    const preview = async () => {
      try {
        const r = await api("/api/typography/preview", { path: proj, typography: collect(), box_style: g("ty_box").value });
        $("#typrev").srcdoc = r.html; $("#tywarn").textContent = (r.warnings || []).join(" ");
      } catch (e) { $("#tywarn").textContent = "Preview: " + e.message; }
    };
    m.querySelectorAll("input,select").forEach(el => el.addEventListener("change", preview));
    $("#tf").onsubmit = async e => {
      e.preventDefault();
      const data = await api("/api/settings?path=" + encodeURIComponent(proj));
      data.typography = collect();
      data.litrpg = Object.assign({}, data.litrpg || {}, { box_style: g("ty_box").value });
      if (data.litrpg.box_style === "box" && Object.keys(data.litrpg).length === 1) delete data.litrpg;
      try { await api("/api/settings", { path: proj, data }); say("Typography saved."); await preview(); }
      catch (er) { say("Not saved: " + er.message, "error"); }
    };
    const bsData = JSON.parse(JSON.stringify((d.litrpg || {}).styles || {}));
    const frames = SCH.box_styles || { box: "Frame" };
    const bsRender = () => {
      const names = Object.keys(bsData);
      $("#bs-list").innerHTML = names.length ? names.map(n => {
        const s = bsData[n], auto = !(s.bar || s.fg);
        return `<fieldset class="bs-row" data-bs="${esc(n)}"><legend>${esc(n)}</legend>
          <label>Frame <select data-k="frame"><option value="">(book default)</option>${Object.entries(frames).map(([k, l]) => `<option value="${esc(k)}"${s.frame === k ? " selected" : ""}>${esc(k)}</option>`).join("")}</select></label>
          <label>Background <input type="color" data-k="bg" value="${esc(s.bg || "#1c3557")}"></label>
          <label class="bs-auto"><input type="checkbox" data-k="auto"${auto ? " checked" : ""}> Choose title bar and text colours for me</label>
          <label>Title bar <input type="color" data-k="bar" value="${esc(s.bar || "#122640")}"${auto ? " disabled" : ""}></label>
          <label>Text <input type="color" data-k="fg" value="${esc(s.fg || "#e4ecf7")}"${auto ? " disabled" : ""}></label>
          <span class="bs-sample" style="background:${esc(s.bg || "#1c3557")};color:${esc(s.fg || "#f2f2f2")}">Sample text</span>
          <button type="button" class="btn secondary" data-bsdel="${esc(n)}">Remove</button></fieldset>`;
      }).join("") : `<p class="dash-note">No saved styles yet.</p>`;
      $("#bs-list").querySelectorAll("[data-bsdel]").forEach(b => { b.onclick = () => { delete bsData[b.dataset.bsdel]; bsSave(); }; });
      $("#bs-list").querySelectorAll(".bs-row").forEach(row => row.querySelectorAll("input,select").forEach(el => el.addEventListener("change", () => {
        const q = k => row.querySelector(`[data-k="${k}"]`);
        const o = {};
        if (q("frame").value) o.frame = q("frame").value;
        o.bg = q("bg").value;
        if (!q("auto").checked) { o.bar = q("bar").value; o.fg = q("fg").value; }
        bsData[row.dataset.bs] = o;
        bsSave();
      })));
    };
    const bsSave = async () => {
      try {
        const data = await api("/api/settings?path=" + encodeURIComponent(proj));
        data.litrpg = Object.assign({}, data.litrpg || {});
        if (Object.keys(bsData).length) data.litrpg.styles = bsData; else delete data.litrpg.styles;
        if (!Object.keys(data.litrpg).length) delete data.litrpg;
        await api("/api/settings", { path: proj, data });
        say("Saved box styles.");
      } catch (er) { say("Not saved: " + er.message, "error"); }
      bsRender();
    };
    $("#bs-add").onclick = () => {
      const n = $("#bs-name").value.trim().toLowerCase();
      if (!/^[a-z][a-z0-9_-]{0,23}$/.test(n)) { say("Use a short name: letters, numbers, - or _, starting with a letter.", "error"); return; }
      if (frames[n]) { say(n + " is a built-in look. Pick another name.", "error"); return; }
      if (!bsData[n]) bsData[n] = { bg: "#5a1f1f" };
      $("#bs-name").value = "";
      bsSave();
    };
    bsRender();
    preview();
  },


  async cover(m) {
    const fileUrl = (rel, bust) => "/file?path=" + encodeURIComponent(proj) + "&rel=" + encodeURIComponent(rel) + "&t=" + T + (bust ? "&v=" + Date.now() : "");
    const metrics = info => {
      if (!info || !info.width) return "";
      const bits = [info.width + "\u00d7" + info.height + " px"];
      if (info.dpi) bits.push(Math.round(info.dpi) + " DPI");
      if (info.ratio) bits.push(info.ratio === 1 ? "1:1" : "1:" + Number(info.ratio).toFixed(2).replace(/\.?0+$/, ""));
      return bits.join(" \u00b7 ");
    };
    const pill = info => {
      if (!info) return "";
      return `<span class="pill ${esc(info.level)}" title="${esc(info.reason)}">${esc(info.level)}</span><span class="cover-reason">${esc(info.reason)}</span>`;
    };
    const pct = (n, t) => t ? ((n / t) * 100).toFixed(3) + "%" : "0%";
    const guidesHtml = (g, src) => {
      if (!g || !src) return `<p class="lede">No paperback wrap yet. Generate a cover or click Rebuild wrap.</p>`;
      const W = g.width_px, H = g.height_px;
      const box = (cls, b) => `<i class="${cls}" style="left:${pct(b.x,W)};top:${pct(b.y,H)};width:${pct(b.w,W)};height:${pct(b.h,H)}"></i>`;
      const bleed = g.bleed || {x:g.bleed_px,y:g.bleed_px,w:W-2*g.bleed_px,h:H-2*g.bleed_px};
      return `<div class="wrap-stage" id="wrap-stage">
        <img src="${esc(src)}" alt="Paperback wrap (back, spine, front)">
        <div class="wrap-guides" id="wrap-guides">
          ${box("guide trim", g.back_trim)}
          ${box("guide trim", g.front_trim)}
          ${box("guide spine", g.spine)}
          ${box("guide barcode", g.barcode)}
        </div>
      </div>`;
    };
    const thumb = a => {
      if (!a || !a.rel) return "";
      return `<figure class="cover-thumb">
        <a href="${fileUrl(a.rel)}" download title="Download ${esc(a.label)}"><img src="${fileUrl(a.rel, 1)}" alt="${esc(a.label)}"></a>
        <figcaption><strong>${esc(a.label)}</strong><span>${esc(metrics(a))}</span>${pill(a)}</figcaption>
      </figure>`;
    };

    let st = await api("/api/cover?path=" + encodeURIComponent(proj));
    const render = (state, extra) => {
      st = state || st;
      const ebook = st.current || (st.assets || []).find(a => a.kind === "ebook");
      const wrap = st.wrap || (st.assets || []).find(a => a.kind === "wrap");
      const others = (st.assets || []).filter(a => a.kind !== "ebook" && a.kind !== "wrap");
      const presets = st.presets || SCH.cover_presets || {};
      const palettes = Object.fromEntries((st.palettes || SCH.cover_palettes || []).map(k => [k, k]));
      const fonts = st.fonts || SCH.cover_fonts || {};
      const ebookSrc = ebook && ebook.rel ? fileUrl(ebook.rel, 1) : "";
      const wrapSrc = wrap && wrap.rel ? fileUrl(wrap.rel, 1) : "";
      m.innerHTML = `<h2>Cover</h2>
        <p class="lede">See the ebook front and the paperback wrap, check KDP sizes, or generate a new cover. Generated files are saved as versions; using one does not delete the old cover.</p>
        <div class="btn-row">
          ${field("cv-choose", "Choose cover image", "", { path: 1, kind: "file" })}
        </div>
        <div class="btn-row">
          <button type="button" class="btn secondary" id="cv-import">Use chosen file</button>
          <button type="button" class="btn secondary" id="cv-open">Open folder</button>
          ${ebook && ebook.rel ? `<a class="btn secondary" id="cv-download" href="${fileUrl(ebook.rel)}" download>Download front</a>` : ""}
          ${wrap && wrap.rel ? `<a class="btn secondary" href="${fileUrl(wrap.rel)}" download>Download wrap</a>` : ""}
          <button type="button" class="btn secondary" id="cv-rebuild">Rebuild wrap</button>
        </div>
        ${field("cv-pages", "Page count", st.pages || "", { number: 1, short: 1 })}
        <p class="hint">Spine width uses this page count (${esc(st.pages_src || "")}). Build the print PDF first for an accurate number.</p>
        <div class="cover-previews">
          <section class="card cover-front">
            <h3>Ebook front cover</h3>
            ${ebookSrc ? `<img class="cover-hero" src="${ebookSrc}" alt="Ebook front cover">` : `<p class="lede">No front cover yet.</p>`}
            <p class="cover-meta">${ebook ? esc(metrics(ebook)) : ""}</p>
            ${ebook ? pill(ebook) : ""}
          </section>
          <section class="card cover-wrap">
            <h3>Paperback wrap</h3>
            ${guidesHtml(st.guides && wrapSrc ? (wrap && wrap.guides) || st.guides : st.guides, wrapSrc)}
            <label class="guide-toggle"><input type="checkbox" id="cv-guides" checked> Show trim, bleed and spine guides</label>
            <p class="cover-meta">${wrap ? esc(metrics(wrap)) : (st.guides ? st.guides.width_px + "\u00d7" + st.guides.height_px + " px expected at 300 DPI" : "")}</p>
            ${wrap ? pill(wrap) : ""}
          </section>
        </div>
        ${others.length ? `<h3>Other cover assets</h3><div class="cover-thumbs">${others.map(thumb).join("")}</div>` : ""}
        <section class="card" id="cover-generate">
          <h3>Generate cover</h3>
          <div class="seg-wrap" role="radiogroup" aria-label="Generate mode">
            <label class="seg-opt"><input type="radio" name="cv-mode" value="template" checked><span>Template (free)</span></label>
            <label class="seg-opt"><input type="radio" name="cv-mode" value="grok"><span>Grok art (optional)</span></label>
          </div>
          <div id="cv-template-fields">
            <p class="lede">A typographic cover from the title, subtitle, series and author. No API key needed.</p>
            ${fieldSelect("cv-preset", "Preset", sel("cv-preset", presets, "classic"))}
            ${fieldSelect("cv-palette", "Palette", sel("cv-palette", palettes, (presets.classic && st.palettes && "midnight") || "midnight"))}
            ${fieldSelect("cv-font", "Font", sel("cv-font", fonts, "eb-garamond"))}
            ${field("cv-bg", "Background image", "", { path: 1, kind: "file" })}
          </div>
          <div id="cv-grok-fields" hidden>
            <p class="lede">Grok paints the background. Title and author are lettered on top so the spelling stays sharp. Image generation is billed by xAI.</p>
            ${st.has_key ? "" : `<div class="status warn">Add your xAI API key to use this. Create a key at <a href="https://console.x.ai" target="_blank" rel="noopener">console.x.ai</a>, then set the <code>XAI_API_KEY</code> environment variable and restart the toolkit. The key is read from the environment only and is never stored.</div>`}
            ${field("cv-prompt", "Prompt", st.prompt || "", { area: 1, rows: 5 })}
            ${field("cv-count", "Options", "3", { number: 1, short: 1 })}
            <p class="hint">${esc(st.ai_disclosure_note || "")}</p>
          </div>
          <p class="job-wait dash-note" hidden></p><div class="btn-row"><button type="button" class="btn primary starts-job" id="cv-go">Generate</button></div>
          <p id="cv-msg" class="hint" hidden></p>
          <div id="cv-options" class="cover-options"></div>
        </section>`;
      bindBrowse(m);
      const syncMode = () => {
        const mode = (m.querySelector("[name=cv-mode]:checked") || {}).value || "template";
        $("#cv-template-fields").hidden = mode !== "template";
        $("#cv-grok-fields").hidden = mode !== "grok";
        const go = $("#cv-go");
        if (mode === "grok" && !st.has_key) {
          go.disabled = true;
          go.title = "Add your xAI API key to use this";
        } else {
          go.disabled = false;
          go.title = "";
        }
      };
      m.querySelectorAll("[name=cv-mode]").forEach(r => r.onchange = syncMode);
      const presetSel = $("#cv-preset");
      const paletteFor = { minimal: "ivory", bold: "noir", classic: "midnight", "sci-fi": "scifi" };
      const fontFor = { minimal: "libre-baskerville", bold: "merriweather", classic: "eb-garamond", "sci-fi": "source-sans-3" };
      presetSel.onchange = () => {
        const v = presetSel.value;
        if (paletteFor[v] && $("#cv-palette")) $("#cv-palette").value = paletteFor[v];
        if (fontFor[v] && $("#cv-font")) $("#cv-font").value = fontFor[v];
      };
      const guidesBox = $("#cv-guides");
      const applyGuides = () => {
        const g = $("#wrap-guides");
        if (g) g.hidden = guidesBox && !guidesBox.checked;
      };
      if (guidesBox) guidesBox.onchange = applyGuides;
      applyGuides();
      $("#cv-import").onclick = async () => {
        const src = $("#cv-choose").value.trim();
        if (!src) return say("Choose an image first.", "error");
        try {
          const r = await api("/api/cover", { path: proj, action: "choose", file: src });
          say("Cover updated: " + r.rel);
          render(r.state);
        } catch (e) { say(e.message, "error"); }
      };
      $("#cv-open").onclick = async () => {
        try {
          const r = await api("/api/cover", { path: proj, action: "open" });
          say(r.opened ? "Opened " + r.path : "Cover folder: " + r.path);
        } catch (e) { say(e.message, "error"); }
      };
      $("#cv-rebuild").onclick = async () => {
        try {
          say("Rebuilding wrap...");
          const r = await api("/api/cover", { path: proj, action: "rebuild", pages: $("#cv-pages").value });
          say("Wrap rebuilt" + (r.pages_src && r.pages_src.startsWith("estimate") ? " (using an estimated page count)." : "."));
          render(r.state);
        } catch (e) { say(e.message, "error"); }
      };
      const showOptions = (opts, ai) => {
        const box = $("#cv-options");
        if (!opts || !opts.length) { box.innerHTML = ""; return; }
        box.innerHTML = opts.map((o, i) => `<article class="card cover-option" data-i="${i}">
          <img src="${fileUrl(o.ebook.rel, 1)}" alt="Option ${i + 1}">
          <p class="cover-meta">${esc(metrics(o.ebook))}</p>
          ${pill(o.ebook)}
          <div class="btn-row"><button type="button" class="btn primary cv-use" data-rel="${esc(o.ebook.rel)}" data-ai="${ai ? "1" : ""}">Use this cover</button>
          ${o.wrap ? `<a class="btn secondary" href="${fileUrl(o.wrap.rel)}" download>Wrap</a>` : ""}
          ${o.audiobook ? `<a class="btn secondary" href="${fileUrl(o.audiobook.rel)}" download>Audiobook</a>` : ""}</div>
        </article>`).join("");
        box.querySelectorAll(".cv-use").forEach(b => b.onclick = async () => {
          try {
            const r = await api("/api/cover", { path: proj, action: "use", rel: b.dataset.rel, ai: b.dataset.ai === "1" });
            say("Now using " + r.rel + (r.ai || b.dataset.ai === "1" ? ". Remember to disclose AI-generated cover art to KDP." : "") + ". The previous cover file was kept.");
            render(r.state);
          } catch (e) { say(e.message, "error"); }
        });
      };
      if (extra && extra.options) showOptions(extra.options, extra.ai_disclosure);
      $("#cv-go").onclick = async () => {
        const mode = (m.querySelector("[name=cv-mode]:checked") || {}).value || "template";
        const msg = $("#cv-msg");
        msg.hidden = false;
        msg.textContent = mode === "grok" ? "Asking Grok for cover art (this is billed by xAI)..." : "Rendering cover...";
        syncJobBusy("cover generate");
        try {
          const start = await api("/api/cover", {
            path: proj, action: "generate", mode,
            template: $("#cv-preset").value, palette: $("#cv-palette").value, font: $("#cv-font").value,
            art: ($("#cv-bg") && $("#cv-bg").value) || "",
            prompt: ($("#cv-prompt") && $("#cv-prompt").value) || "",
            count: ($("#cv-count") && $("#cv-count").value) || (mode === "grok" ? 3 : 1),
            pages: $("#cv-pages").value
          });
          if (start.need_key && start.ok === false && !start.job) {
            msg.textContent = start.error || "Add your xAI API key to use Grok art.";
            say("Add your xAI API key to use Grok art.", "error");
            return;
          }
          const r = await watchJob(start, log => {
            const lines = (log || "").split("\n").filter(Boolean);
            msg.textContent = lines[lines.length - 1] || "Generating cover...";
          });
          const payload = r.result || r;
          if (!payload.ok) {
            msg.textContent = payload.error || r.error || r.log || "Generation did not finish.";
            if (payload.need_key) say("Add your xAI API key to use Grok art.", "error");
            else say(payload.error || "Generation failed.", "error");
            return;
          }
          msg.textContent = payload.options.length === 1 ? "Cover ready. Use this cover to set it as the book cover (the old file is kept)." : payload.options.length + " options ready. Pick one to use; the old cover file is kept.";
          st = payload.state || st;
          showOptions(payload.options, payload.ai_disclosure);
          say("Cover generated.");
        } catch (e) {
          msg.textContent = e.message;
          say(e.message, "error");
        } finally {
          syncJobBusy(null);
          syncMode();
        }
      };
      syncMode();
    };
    render(st);
  },

  async preview(m) {
    const st = await api("/api/preview?path=" + encodeURIComponent(proj));
    if (!st.epub) {
      m.innerHTML = `<h2>Preview</h2>
        <p class="lede">Flip through the latest EPUB the way a reader would, before you upload it to KDP. Nothing leaves this computer.</p>
        <div class="status warn">No EPUB yet. Build the book first, then come back to preview it.</div>
        <p class="job-wait dash-note" hidden></p><div class="btn-row"><button type="button" class="btn primary starts-job" id="pv-build">Build now</button></div>`;
      $("#pv-build").onclick = async () => { await runAct("build"); show("preview"); };
      return;
    }
    const spine = st.spine || [];
    const nav = st.nav || [];
    const idxOf = href => Math.max(0, spine.findIndex(s => s.href === href));
    const hashHref = () => {
      const m = location.hash.match(/^#preview=(.*)$/);
      return m ? decodeURIComponent(m[1]) : "";
    };
    let i = 0;
    const start = hashHref();
    if (start) i = idxOf(start);
    else {
      const first = (nav[0] && nav[0].href) ? idxOf(nav[0].href) : 0;
      // Open on the first chapter when we can, otherwise the first spine item (usually the cover).
      const ch = spine.findIndex(s => /\/ch\d/i.test(s.href));
      i = ch >= 0 ? ch : first;
    }
    const device = localStorage.getItem("preview-device") || "paperwhite";
    const theme = localStorage.getItem("preview-theme") || "white";
    const size = localStorage.getItem("preview-size") || "18";
    const devices = { paperwhite: "Kindle Paperwhite", phone: "Phone", tablet: "Tablet" };
    const themes = { white: "White", sepia: "Sepia", dark: "Dark" };
    const sizes = { 15: "Small", 18: "Medium", 22: "Large" };
    const docUrl = href => "/preview/doc?path=" + encodeURIComponent(proj) + "&href=" + encodeURIComponent(href)
      + "&theme=" + encodeURIComponent(themeSel()) + "&size=" + encodeURIComponent(sizeSel()) + "&t=" + T;
    const themeSel = () => ($("#pv-theme") && $("#pv-theme").value) || theme;
    const sizeSel = () => ($("#pv-size") && $("#pv-size").value) || size;
    const stale = st.stale
      ? `<div class="status warn">Chapters have changed since this EPUB was built (${esc(st.epub)}). The preview shows the last build.
          <button type="button" class="btn secondary starts-job" id="pv-rebuild">Build now</button></div>`
      : `<p class="lede">Preview of <strong>${esc(st.epub)}</strong>${st.built ? " · built " + esc(fmtDate(st.built)) : ""}. This stays on your computer.</p>`;
    m.innerHTML = `<h2>Preview</h2>
      ${stale}
      <div class="reader-toolbar">
        <button type="button" class="btn secondary" id="pv-prev" aria-label="Previous section">Prev</button>
        <button type="button" class="btn secondary" id="pv-next" aria-label="Next section">Next</button>
        <label class="reader-loc"><span id="pv-loc"></span></label>
        <label>Contents <select id="pv-nav" aria-label="Contents">${
          nav.map(n => `<option value="${esc(n.href)}">${esc(n.title)}</option>`).join("")
          || spine.map(n => `<option value="${esc(n.href)}">${esc(n.title)}</option>`).join("")
        }</select></label>
        <label>Device <select id="pv-device" aria-label="Device frame">${
          Object.entries(devices).map(([k, l]) => `<option value="${k}"${k === device ? " selected" : ""}>${l}</option>`).join("")
        }</select></label>
        <label>Theme <select id="pv-theme" aria-label="Preview theme">${
          Object.entries(themes).map(([k, l]) => `<option value="${k}"${k === theme ? " selected" : ""}>${l}</option>`).join("")
        }</select></label>
        <label>Text size <select id="pv-size" aria-label="Preview text size">${
          Object.entries(sizes).map(([k, l]) => `<option value="${k}"${String(k) === String(size) ? " selected" : ""}>${l}</option>`).join("")
        }</select></label>
        ${!st.stale ? `<button type="button" class="btn secondary starts-job" id="pv-rebuild">Build now</button>` : ""}
      </div>
      <div class="reader-stage">
        <div class="device-frame ${esc(device)}" id="pv-frame">
          <iframe id="pv-frame-doc" title="Book preview" sandbox="" referrerpolicy="no-referrer"></iframe>
        </div>
      </div>`;
    const loc = $("#pv-loc"), frame = $("#pv-frame"), iframe = $("#pv-frame-doc"), navSel = $("#pv-nav");
    const go = (n, fromNav) => {
      if (!spine.length) return;
      i = Math.max(0, Math.min(n, spine.length - 1));
      const page = spine[i];
      loc.textContent = `Section ${i + 1} of ${spine.length} · ${page.title}`;
      $("#pv-prev").disabled = i <= 0;
      $("#pv-next").disabled = i >= spine.length - 1;
      iframe.src = docUrl(page.href);
      if (navSel && !fromNav) {
        const opt = [...navSel.options].some(o => o.value === page.href);
        if (opt) navSel.value = page.href;
      }
    };
    $("#pv-prev").onclick = () => go(i - 1);
    $("#pv-next").onclick = () => go(i + 1);
    if (navSel) navSel.onchange = () => go(idxOf(navSel.value), true);
    $("#pv-device").onchange = () => {
      localStorage.setItem("preview-device", $("#pv-device").value);
      frame.className = "device-frame " + $("#pv-device").value;
    };
    const refreshDoc = () => {
      localStorage.setItem("preview-theme", themeSel());
      localStorage.setItem("preview-size", sizeSel());
      go(i);
    };
    $("#pv-theme").onchange = refreshDoc;
    $("#pv-size").onchange = refreshDoc;
    const rebuild = $("#pv-rebuild");
    if (rebuild) rebuild.onclick = async () => { await runAct("build"); show("preview"); };
    const onKey = e => {
      if (tab !== "preview") return;
      const tag = (e.target && e.target.tagName) || "";
      if (tag === "SELECT" || tag === "INPUT" || tag === "TEXTAREA") return;
      if (e.key === "ArrowLeft" || e.key === "ArrowUp") { e.preventDefault(); go(i - 1); }
      if (e.key === "ArrowRight" || e.key === "ArrowDown") { e.preventDefault(); go(i + 1); }
    };
    document.removeEventListener("keydown", window.__pvKey);
    window.__pvKey = onKey;
    document.addEventListener("keydown", onKey);
    const onHash = () => {
      if (tab !== "preview") return;
      const h = hashHref();
      if (h) go(idxOf(h));
    };
    window.removeEventListener("hashchange", window.__pvHash);
    window.__pvHash = onHash;
    window.addEventListener("hashchange", onHash);
    go(i);
  },

  async chapters(m) {
    const s = await api("/api/status?path=" + encodeURIComponent(proj));
    const rows = (s.chapters || []).map((c, i) => {
      const isDoc = c.kind === "docx" || /\.docx$/i.test(c.file || "");
      const label = isDoc ? "Open in Word" : "Edit";
      const act = isDoc ? "open" : "edit";
      return `<tr><td>${i + 1}</td><td>${esc(c.file)}</td><td>${esc(c.title)}</td><td>${(c.words || 0).toLocaleString()}</td>
        <td><button type="button" class="btn secondary" data-ch="${esc(c.rel || ("chapters/" + c.file))}" data-act="${act}">${label}</button></td></tr>`;
    }).join("");
    m.innerHTML = `<h2>Chapters</h2>
      <div class="card" style="overflow:auto">
        <table><caption>${s.word_count.toLocaleString()} words total</caption>
        <thead><tr><th scope="col">#</th><th scope="col">File</th><th scope="col">Title</th><th scope="col">Words</th><th scope="col"><span class="visually-hidden">Actions</span></th></tr></thead>
        <tbody>${rows}</tbody>
        </table>
      </div>`;
    m.querySelectorAll("[data-ch]").forEach(b => {
      b.onclick = () => (b.dataset.act === "open" ? openChapterApp(b.dataset.ch) : editChapter(b.dataset.ch));
    });
  },

  async writing(m) {
    let data, showFine = false;
    const KEYS = [
      ["repeat_window", "Repeated word: closer than (words)", "number"], ["repeat_phrase_window", "Repeated phrase: closer than (words)", "number"],
      ["repeat_min_letters", "Shortest word counted for repeats (letters)", "number"], ["repeat_skip", "Words never counted as repeats", "list"],
      ["ly_per_1000", "-ly adverbs per 1,000 words", "number"], ["filler_per_1000", "Filler uses per 1,000 words", "number"],
      ["filler_words", "Filler words (word=limit for its own limit)", "list"], ["long_sentence_words", "Long sentence: more than (words)", "number"],
      ["opener_run", "Sentences in a row with the same first word", "number"], ["fancy_tag_percent", "Colourful dialogue tags: more than (% of tags)", "number"],
      ["fancy_tag_min", "...and at least this many", "number"],
    ];
    const load = async () => { data = await api("/api/writing?path=" + encodeURIComponent(proj) + (showFine ? "&fine=1" : "")); };
    try { await load(); } catch (e) { m.innerHTML = `<p class="status fail">Error: ${esc(e.message)}</p>`; return; }
    const kindOpts = () => Object.entries(data.kinds).map(([k, l]) => `<option value="${k}">${esc(l)}</option>`).join("");
    const fmt = v => Array.isArray(v) ? v.join(", ") : String(v);
    const issueHtml = (it, ch) => {
      const ex = it.examples.slice(0, 3).map(e => {
        let sn = esc(e.snippet);
        if (e.hit) sn = sn.replace(esc(e.hit), "<mark>" + esc(e.hit) + "</mark>");
        return `<blockquote class="codex-snip">${sn}</blockquote>`;
      }).join("");
      const open = it.examples.length ? it.examples.slice(0, 3).map((e, i) => `<button type="button" class="btn secondary mx-btn" data-wopen="${esc(ch.rel)}" data-ex='${esc(JSON.stringify({ find: e.find, nth: e.nth }))}'>${it.examples.length > 1 ? "Open spot " + (i + 1) : "Open in editor"}</button>`).join(" ") : "";
      const fineBtn = it.fine ? `<button type="button" class="btn secondary mx-btn" data-wunfine="${esc(it.id)}">Show again</button>`
        : `<button type="button" class="btn secondary mx-btn" data-wfine="${esc(it.id)}" data-label="${esc(it.label)}">Mark as fine</button>`;
      const every = !it.fine && it.word ? `<button type="button" class="btn secondary mx-btn" data-wword="${esc(it.word)}" data-wkind="${it.kind}">Ignore \u201c${esc(it.word)}\u201d everywhere</button>` : "";
      return `<li class="wc-issue${it.fine ? " wc-fine" : ""}"><div><span class="pill ${it.kind === "long" || it.kind === "tags" ? "warn" : "ok"}">${esc(data.kinds[it.kind])}</span> <strong>${esc(it.label)}</strong>${it.detail ? `<div class="dash-note">${esc(it.detail)}</div>` : ""}</div>${ex}
        <div class="btn-row">${open} ${fineBtn} ${every}</div></li>`;
    };
    const render = () => {
      const kind = (m.querySelector("#wc-kind") || {}).value || "";
      const only = (m.querySelector("#wc-ch") || {}).value || "";
      const chips = Object.entries(data.totals).map(([k, n]) => `<span class="pill ${n ? "warn" : "ok"}">${esc(data.kinds[k])}: ${n}</span>`).join(" ");
      const chs = data.chapters.filter(c => !only || String(c.index) === only).map(c => {
        const its = c.issues.filter(i => !kind || i.kind === kind);
        const n = its.filter(i => !i.fine).length;
        const counts = Object.entries(c.counts).filter(([, v]) => v).map(([k, v]) => `${v} ${data.kinds[k].toLowerCase()}`).join(", ");
        return `<details class="card wc-ch"${only || (n && n <= 12 && data.chapters.length <= 3) ? " open" : ""}>
          <summary><strong>${c.index}. ${esc(c.title)}</strong> <span class="dash-note">${c.words.toLocaleString()} words \u2014 ${n ? n + " to look at" + (counts ? ": " + esc(counts) : "") : "nothing flagged"}</span></summary>
          <ul class="serial-list">${its.map(i => issueHtml(i, c)).join("") || `<li class="dash-note">Nothing flagged here.</li>`}</ul></details>`;
      }).join("");
      const prev = { kind, only };
      const rows = KEYS.map(([k, label, typ]) => {
        const st = (data.master.keys["writing_checks." + k] || { state: "default" });
        const where = st.state === "book" ? "set for this book" : st.state === "master" ? "master default" : "built-in default";
        return `<tr><th scope="row"><label for="ws-${k}">${esc(label)}</label></th>
          <td><input id="ws-${k}" data-k="${k}" data-t="${typ}" value="${esc(fmt(data.settings[k]))}" ${typ === "number" ? 'type="number" min="0" step="any" style="width:6rem"' : 'type="text" style="min-width:16rem;width:100%"'}></td>
          <td class="dash-note">${where}${st.has_master ? ` (master: ${esc(fmt(st.master_value))})` : ""}</td>
          <td><button type="button" class="btn secondary mx-btn" data-wsave="${k}">Save for this book</button>
          <button type="button" class="btn secondary mx-btn" data-wdef="${k}">Save as master default</button>
          ${st.state === "book" ? `<button type="button" class="btn secondary mx-btn" data-wuse="${k}">Use master default</button>` : ""}</td></tr>`;
      }).join("");
      const fines = data.ignore.fine.length + Object.values(data.ignore.words).reduce((a, b) => a + b.length, 0);
      m.innerHTML = `<h2>Writing checks</h2>
        <p class="lede">Simple counting, no AI: repeated words and phrases, -ly adverbs, filler words, very long sentences, repeated sentence openers and dialogue tags. LitRPG boxes and story blocks are left out. These are habits to look at, not mistakes. <strong>Mark as fine</strong> anything you did on purpose; that is remembered in <code>writing-ignore.yaml</code>.</p>
        <div class="card codex-bar"><div>${chips}</div>
          <label class="field short" style="margin:0"><span>Chapter</span><select id="wc-ch"><option value="">All chapters</option>${data.chapters.map(c => `<option value="${c.index}"${String(c.index) === prev.only ? " selected" : ""}>${c.index}. ${esc(c.title)}</option>`).join("")}</select></label>
          <label class="field short" style="margin:0"><span>Check</span><select id="wc-kind"><option value="">All</option>${kindOpts()}</select></label>
          <label class="check-line"><input type="checkbox" id="wc-fine"${showFine ? " checked" : ""}> Show ones marked as fine (${data.hidden})</label></div>
        ${chs || `<p class="dash-note">No chapters yet.</p>`}
        <details class="card"><summary><strong>Limits</strong> \u2014 how picky the checks are (0 turns a check off)</summary>
          <p class="dash-note">Each limit can be set for this book, or once for every book as a master default. A book's own value wins.</p>
          <table class="section-table"><tbody>${rows}</tbody></table>
          ${fines ? `<p class="dash-note">Ignored everywhere: ${esc(Object.entries(data.ignore.words).flatMap(([k, v]) => v.map(w => k + ":" + w)).join(", ") || "nothing")}. <button type="button" class="linkish" id="wc-clear-words">Clear that list</button></p>` : ""}</details>`;
      if (prev.kind) m.querySelector("#wc-kind").value = prev.kind;
      bind();
    };
    const act = async (b, msg) => {
      try { await api("/api/writing", Object.assign({ path: proj }, b)); await load(); if (msg) say(msg); render(); }
      catch (e) { say("Error: " + e.message, "error"); }
    };
    const parse = inp => inp.dataset.t === "list" ? inp.value.split(",").map(x => x.trim()).filter(Boolean) : Number(inp.value);
    const bind = () => {
      $("#wc-ch").onchange = render; $("#wc-kind").onchange = render;
      $("#wc-fine").onchange = async e => { showFine = e.target.checked; await load(); render(); };
      m.onclick = ev => {
        const t = ev.target.closest("button");
        if (!t) return;
        if (t.dataset.wopen) { const ex = JSON.parse(t.dataset.ex || "{}"); if (/\.docx$/i.test(t.dataset.wopen)) openChapterApp(t.dataset.wopen); else editChapter(t.dataset.wopen, "writing", ex); }
        else if (t.dataset.wfine) act({ action: "fine", id: t.dataset.wfine, label: t.dataset.label }, "Marked as fine. It will not be flagged again.");
        else if (t.dataset.wunfine) act({ action: "unfine", id: t.dataset.wunfine }, "It will be flagged again.");
        else if (t.dataset.wword) act({ action: "ignore_word", kind: t.dataset.wkind, word: t.dataset.wword }, "Ignoring that word everywhere.");
        else if (t.dataset.wsave) { const i = $("#ws-" + t.dataset.wsave); act({ action: "save_settings", values: { [t.dataset.wsave]: parse(i) } }, "Saved for this book."); }
        else if (t.dataset.wdef) { const i = $("#ws-" + t.dataset.wdef); act({ action: "save_default", key: t.dataset.wdef, value: parse(i) }, "Saved as the master default for all books."); }
        else if (t.dataset.wuse) act({ action: "use_master", key: t.dataset.wuse }, "This book now uses the master default.");
        else if (t.id === "wc-clear-words") Promise.all(Object.entries(data.ignore.words).flatMap(([k, v]) => v.map(w => api("/api/writing", { path: proj, action: "unignore_word", kind: k, word: w })))).then(async () => { await load(); render(); });
      };
    };
    render();
  },

  async tracker(m) {
    let data, who = localStorage.getItem("tr-char") || "", showFine = false;
    const load = async () => { data = await api("/api/tracker?path=" + encodeURIComponent(proj)); };
    try { await load(); } catch (e) { m.innerHTML = `<p class="status fail">Error: ${esc(e.message)}</p>`; return; }
    const KIND = { mismatch: "Numbers do not add up", level_down: "Level went down", item_no_gain: "Item used, never gained", skill_no_gain: "Skill with no gain", negative: "Below zero" };
    const num = v => v == null ? "" : (Number.isInteger(v) ? String(v) : String(Math.round(v * 100) / 100));
    const sg = d => (d > 0 ? "+" : "") + num(d);
    const render = () => {
      if (!data.characters.some(c => c.name === who)) who = (data.characters[0] || {}).name || "";
      const ch = data.characters.find(c => c.name === who);
      const chs = data.chapters;
      const head = `<tr><th scope="col"></th>${chs.map(c => `<th scope="col" title="${esc(c.title)}"><button type="button" class="linkish" data-chopen="${esc(c.rel)}">Ch ${c.index}</button></th>`).join("")}</tr>`;
      const statRows = ch ? ch.stats.map(s => {
        let last = null;
        const tds = chs.map(c => {
          const cell = s.cells[String(c.index)];
          if (cell) {
            if (cell.value != null) last = cell.value;
            const cls = (cell.warn ? "tr-warn" : "") + (cell.fixed ? " tr-fixed" : "");
            const val = cell.value != null ? num(cell.value) : "";
            const d = cell.delta ? `<small>${sg(cell.delta)}${cell.value == null ? " ?" : ""}</small>` : "";
            return `<td class="${cls}">${esc(val)} ${d}${cell.warn ? ' <span class="sr-only">warning</span>' : ""}</td>`;
          }
          return `<td class="tr-carry">${last == null ? "" : esc(num(last))}</td>`;
        }).join("");
        return `<tr><th scope="row">${esc(s.stat)}${s.volatile ? ' <small class="dash-note">(goes up and down)</small>' : ""}</th>${tds}</tr>`;
      }).join("") : "";
      const skillRows = ch ? ch.skills.map(s => {
        let lvl = null;
        const tds = chs.map(c => {
          const cell = s.cells[String(c.index)];
          if (cell) { if (cell.level != null) lvl = cell.level; return `<td>${cell.new ? "new" : ""} ${cell.level != null ? "Lv " + num(cell.level) : ""}</td>`; }
          return `<td class="tr-carry">${c.index > s.gained ? "\u2713" : ""}</td>`;
        }).join("");
        return `<tr><th scope="row">${esc(s.name)}</th>${tds}</tr>`;
      }).join("") : "";
      const itemRows = ch ? ch.items.map(s => {
        let q = null;
        const tds = chs.map(c => {
          const cell = s.cells[String(c.index)];
          if (cell) { q = cell.qty; return `<td class="${cell.used ? "tr-used" : ""}">${num(cell.qty)}${cell.used ? " <small>used</small>" : ""}</td>`; }
          return `<td class="tr-carry">${q == null ? "" : num(q)}</td>`;
        }).join("");
        return `<tr><th scope="row">${esc(s.name)}</th>${tds}</tr>`;
      }).join("") : "";
      const tbl = (title, rows) => rows ? `<div class="card" style="overflow:auto"><h3>${title}</h3><table class="tr-table"><thead>${head}</thead><tbody>${rows}</tbody></table></div>` : "";
      const ws = data.warnings.filter(w => showFine || !w.fine).filter(w => !ch || w.character === ch.name);
      const wl = ws.map(w => `<li class="wc-issue${w.fine ? " wc-fine" : ""}"><span class="pill warn">${esc(KIND[w.kind] || w.kind)}</span> <strong>Chapter ${w.chapter}</strong> \u2014 ${esc(w.text)}
        <blockquote class="codex-snip">${esc(w.find)}</blockquote>
        <div class="btn-row"><button type="button" class="btn secondary mx-btn" data-wopen="${w.chapter}" data-find='${esc(JSON.stringify({ find: w.find, nth: w.nth }))}'>Open in editor</button>
        ${w.fine ? `<button type="button" class="btn secondary mx-btn" data-unfine="${esc(w.id)}">Show again</button>` : `<button type="button" class="btn secondary mx-btn" data-fine="${esc(w.id)}">Mark as fine</button>`}
        <button type="button" class="btn secondary mx-btn" data-fix="${esc(w.id)}" data-ch="${w.chapter}" data-subject="${esc(w.subject.replace(/#\d+$/, ""))}" data-kind="${w.kind}">Correct this\u2026</button></div></li>`).join("");
      const entries = (arr, which) => arr.map((e, i) => `<li>Chapter ${e.chapter}, ${esc(e.character)}: ${esc(e.text || (e.stat ? e.stat + " = " + e.value : e.item ? e.item + " x" + e.qty : "skill " + e.skill) + (e.note ? " \u2014 " + e.note : ""))}
        <button type="button" class="linkish" data-rm="${which}:${i}">remove</button></li>`).join("");
      m.innerHTML = `<h2>Stat tracker</h2>
        <p class="lede">Follows your LitRPG boxes chapter by chapter, for each character: levels, attributes, gold, skills and inventory. It understands <code>+10</code>, <code>-5</code>, <code>15 -&gt; 20</code>, <code>15 (+5)</code>, <code>New skill: X</code> and <code>Used: X</code>, and warns when numbers do not add up. It reads ${data.boxes} box${data.boxes === 1 ? "" : "es"}${data.skipped ? ` (${data.skipped} skipped with <code>track=off</code>)` : ""}. It is plain arithmetic, so check each warning; <strong>Correct this</strong> and <strong>Mark as fine</strong> are kept in <code>${esc(data.file_name)}</code>.</p>
        ${data.characters.length ? `<div class="card codex-bar"><label class="field short" style="margin:0"><span>Character</span><select id="tr-who">${data.characters.map(c => `<option${c.name === who ? " selected" : ""}>${esc(c.name)}</option>`).join("")}</select></label>
          <span class="pill ${data.open_warnings ? "warn" : "ok"}">${data.open_warnings} warning${data.open_warnings === 1 ? "" : "s"}</span>
          <label class="check-line"><input type="checkbox" id="tr-fine"${showFine ? " checked" : ""}> Show ones marked as fine</label></div>` : `<div class="card"><p>No LitRPG boxes with stats yet. Write a status sheet such as:</p><pre class="mono">\`\`\`stats Wren Tolliver\nLevel: 4\nStrength: 12\nGold: 100\n\`\`\`</pre></div>`}
        ${tbl("Levels, stats and gold", statRows)}${tbl("Skills", skillRows)}${tbl("Inventory", itemRows)}
        <div class="card"><h3>Warnings</h3><ul class="serial-list">${wl || `<li class="dash-note">Nothing to warn about.</li>`}</ul></div>
        <details class="card" id="tr-fixbox"><summary><strong>Corrections and notes</strong> \u2014 things that happened off the page</summary>
          <p class="dash-note">A correction is applied at the start of that chapter and silences the warning that follows from it.</p>
          <div class="codex-add">
            ${field("tr-c-ch", "Chapter number", "", { short: true })}${field("tr-c-who", "Character", ch ? ch.name : "")}
            ${fieldSelect("tr-c-kind", "It is a", `<select id="tr-c-kind"><option value="stat">Stat (set a number)</option><option value="item">Item (set how many)</option><option value="skill">Skill (gained)</option><option value="note">Note</option></select>`)}
            ${field("tr-c-name", "Stat, item or skill name", "")}${field("tr-c-val", "Number", "", { short: true })}${field("tr-c-note", "Note", "")}
            <div class="btn-row"><button type="button" class="btn secondary" id="tr-c-add">Save correction</button></div></div>
          ${data.corrections.length || data.notes.length ? `<ul class="serial-list">${entries(data.corrections, "corrections")}${entries(data.notes, "notes")}</ul>` : ""}</details>`;
      bind();
    };
    const act = async (b, msg) => {
      try { await api("/api/tracker", Object.assign({ path: proj }, b)); await load(); if (msg) say(msg); render(); }
      catch (e) { say("Error: " + e.message, "error"); }
    };
    const bind = () => {
      const sel = $("#tr-who"); if (sel) sel.onchange = () => { who = sel.value; localStorage.setItem("tr-char", who); render(); };
      const f = $("#tr-fine"); if (f) f.onchange = e => { showFine = e.target.checked; render(); };
      m.onclick = ev => {
        const t = ev.target.closest("button");
        if (!t) return;
        const rel = n => (data.chapters.find(c => c.index === Number(n)) || {}).rel;
        if (t.dataset.chopen) { if (/\.docx$/i.test(t.dataset.chopen)) openChapterApp(t.dataset.chopen); else editChapter(t.dataset.chopen, "tracker"); }
        else if (t.dataset.wopen) { const r = rel(t.dataset.wopen); if (/\.docx$/i.test(r)) openChapterApp(r); else editChapter(r, "tracker", JSON.parse(t.dataset.find || "{}")); }
        else if (t.dataset.fine) act({ action: "fine", id: t.dataset.fine }, "Marked as fine.");
        else if (t.dataset.unfine) act({ action: "unfine", id: t.dataset.unfine }, "It will warn again.");
        else if (t.dataset.rm) { const [w, i] = t.dataset.rm.split(":"); act({ action: "remove", which: w, index: Number(i) }, "Removed."); }
        else if (t.dataset.fix) {
          const kind = { item_no_gain: "item", skill_no_gain: "skill" }[t.dataset.kind] || "stat";
          $("#tr-fixbox").open = true; $("#tr-c-ch").value = t.dataset.ch; $("#tr-c-kind").value = kind; $("#tr-c-name").value = t.dataset.subject;
          $("#tr-c-val").focus(); $("#tr-fixbox").scrollIntoView({ block: "center" });
        }
        else if (t.id === "tr-c-add") act({ action: "correct", chapter: Number($("#tr-c-ch").value), character: $("#tr-c-who").value, kind: $("#tr-c-kind").value, name: $("#tr-c-name").value, value: $("#tr-c-val").value, note: $("#tr-c-note").value }, "Saved in " + data.file_name + ".");
      };
    };
    render();
  },

  async rrstats(m) {
    let d;
    const load = async () => { d = await api("/api/rrstats?path=" + encodeURIComponent(proj)); };
    try { await load(); } catch (e) { m.innerHTML = `<p class="status fail">Error: ${esc(e.message)}</p>`; return; }
    const act = async (b, msg) => {
      try { const r = await api("/api/rrstats", Object.assign({ path: proj }, b)); d = r.rows ? r : d; if (!r.rows) await load(); if (msg) say(typeof msg === "function" ? msg(r) : msg); render(); return r; }
      catch (e) { say("Error: " + e.message, "error"); }
    };
    const render = () => {
      const last = d.latest;
      const cards = Object.entries(d.fields).filter(([k]) => d.series[k].length).map(([k, f]) => {
        const pts = d.series[k], cur = pts[pts.length - 1].value, ch = d.changes[k];
        return `<article class="card rr-stat"><h3>${esc(f.label)}</h3><p class="stat-value">${esc(f.float ? String(cur) : cur.toLocaleString())}</p>
          <p class="stat-sub ${ch && ch.delta > 0 ? "rr-up" : ""}">${ch ? esc(changeText(ch, f.float)) : "First entry"}</p>${lineChartSvg(pts, { label: f.label })}</article>`;
      }).join("");
      const rows = d.rows.slice().reverse().map(r => `<tr><th scope="row">${esc(r.date)}</th>${Object.keys(d.fields).map(k => `<td>${r[k] == null ? "" : esc(d.fields[k].float ? String(r[k]) : r[k].toLocaleString())}</td>`).join("")}<td>${esc(r.note || "")}</td>
        <td><button type="button" class="linkish" data-del="${esc(r.date)}" aria-label="Delete the entry for ${esc(r.date)}">delete</button></td></tr>`).join("");
      m.innerHTML = `<h2>Reader stats</h2>
        <p class="lede">A log of your Royal Road numbers over time. You type or paste them in; the toolkit never signs in to Royal Road or contacts it. Numbers are kept in <code>${esc(d.file)}</code> next to <code>book.yaml</code> (one row per date), so you can also open it in a spreadsheet.</p>
        <div class="card"><h3>Add today's numbers</h3>
          <p class="dash-note">On your fiction's page on Royal Road, copy the statistics panel (Total Views, Average Views, Followers, Favorites, Ratings, Pages) and paste it below, or just type the numbers. An entry for a date you already have updates it.</p>
          <div class="field area"><label for="rr-paste">Paste the statistics here (optional)</label><textarea id="rr-paste" rows="3" placeholder="TOTAL VIEWS 12,345  AVERAGE VIEWS 410  FOLLOWERS 231 ..."></textarea></div>
          <div class="btn-row"><button type="button" class="btn secondary" id="rr-read">Read the numbers from it</button></div>
          <div class="codex-add">${field("rr-date", "Date", d.today, { short: true })}
            ${Object.entries(d.fields).map(([k, f]) => field("rr-" + k, f.label, "", { short: true })).join("")}
            ${field("rr-note", "Note", "", { placeholder: "e.g. after the chapter 12 release" })}</div>
          <div class="btn-row"><button type="button" class="btn primary" id="rr-save">Save entry</button></div></div>
        ${cards ? `<div class="rr-grid">${cards}</div>` : `<div class="card"><p class="dash-note">No entries yet. Add your first numbers above and the charts appear here.</p></div>`}
        ${rows ? `<div class="card" style="overflow:auto"><h3>All entries</h3><table><thead><tr><th scope="col">Date</th>${Object.values(d.fields).map(f => `<th scope="col">${esc(f.label)}</th>`).join("")}<th scope="col">Note</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>` : ""}
        <div class="card"><h3>CSV</h3>
          <p class="dash-note">Export writes <code>output/royalroad-stats.csv</code>. Import merges a CSV that has a Date column and columns named like Views, Followers, Favorites, Ratings, Pages.</p>
          <div class="btn-row"><button type="button" class="btn secondary" id="rr-export">Export CSV</button>
            <label class="btn secondary" for="rr-import" style="cursor:pointer">Import CSV\u2026</label><input type="file" id="rr-import" accept=".csv,text/csv" style="position:absolute;left:-9999px"></div></div>`;
      const vals = () => { const o = {}; Object.keys(d.fields).forEach(k => { o[k] = $("#rr-" + k).value.trim(); }); return o; };
      $("#rr-read").onclick = async () => {
        try {
          const r = await api("/api/rrstats", { path: proj, action: "parse", paste: $("#rr-paste").value });
          const got = Object.keys(r.values || {});
          got.forEach(k => { $("#rr-" + k).value = r.values[k]; });
          say(got.length ? "Filled in " + got.length + " number" + (got.length === 1 ? "" : "s") + ". Check them, then press Save entry." : "I could not find any numbers in that text. Type them in instead.", got.length ? "" : "error");
        } catch (e) { say("Error: " + e.message, "error"); }
      };
      $("#rr-save").onclick = () => act({ action: "add", date: $("#rr-date").value, values: vals(), note: $("#rr-note").value }, "Saved.");
      $("#rr-export").onclick = () => act({ action: "export" }, r => "Wrote " + r.exported + ".");
      $("#rr-import").onchange = e => {
        const f = e.target.files[0];
        if (!f) return;
        const rd = new FileReader();
        rd.onload = () => act({ action: "import", text: String(rd.result) }, r => "Imported " + r.imported + " row" + (r.imported === 1 ? "" : "s") + ".");
        rd.readAsText(f);
      };
      m.querySelectorAll("[data-del]").forEach(b => { b.onclick = () => { if (confirm("Delete the entry for " + b.dataset.del + "?")) act({ action: "delete", date: b.dataset.del }, "Deleted."); }; });
    };
    render();
  },

  async codex(m) {
    let view = localStorage.getItem("codex-view") === "timeline" ? "timeline" : "names";
    let data;
    const load = async () => { data = await api("/api/codex?path=" + encodeURIComponent(proj)); };
    try { await load(); } catch (e) { m.innerHTML = `<h2>Codex</h2><p class="status fail">Error: ${esc(e.message)}</p>`; return; }
    let q = "", kind = "", open = null;
    const TYPES = { character: "Character", place: "Place", thing: "Thing", other: "Other" };
    const spark = e => {
      const n = data.n_chapters || 0, max = Math.max(1, ...Object.values(e.chapters || {}));
      let cells = "";
      for (let i = 1; i <= n; i++) {
        const c = (e.chapters || {})[i] || 0;
        cells += `<i class="${c ? "on" : ""}" style="${c ? "opacity:" + (0.35 + 0.65 * c / max).toFixed(2) : ""}" title="Chapter ${i}: ${c} mention${c === 1 ? "" : "s"}"></i>`;
      }
      return `<span class="codex-spark" aria-hidden="true">${cells}</span>`;
    };
    const filtered = () => data.entries.filter(e => (!kind || e.type === kind) &&
      (!q || [e.name, ...e.aliases, e.notes].join(" ").toLowerCase().includes(q.toLowerCase())));
    const goChapter = (rel, title) => {
      if (/\.docx$/i.test(rel)) openChapterApp(rel); else editChapter(rel);
    };
    const render = () => {
      const rows = filtered();
      const body = view === "names" ? namesHtml(rows) : timelineHtml();
      m.innerHTML = `<h2>Codex</h2>
        <p class="lede">Characters, places and other recurring names, found by counting capitalised words in your chapters. It works offline and does not use AI, so check the list and correct it. Corrections are saved in <code>codex.yaml</code> in your book folder.</p>
        <div class="card codex-bar">
          <label class="field short" style="margin:0"><span>Search</span><input id="cx-q" type="search" value="${esc(q)}" placeholder="name, alias or note"></label>
          <label class="field short" style="margin:0"><span>Type</span><select id="cx-kind"><option value="">All</option>${Object.entries(TYPES).map(([k, l]) => `<option value="${k}"${k === kind ? " selected" : ""}>${l}</option>`).join("")}</select></label>
          <span class="rr-toggles" role="group" aria-label="Codex view">
            <button type="button" class="btn secondary rr-toggle" id="cx-names" aria-pressed="${view === "names"}">Names</button>
            <button type="button" class="btn secondary rr-toggle" id="cx-timeline" aria-pressed="${view === "timeline"}">Timeline</button>
          </span>
          ${data.bible_available ? `<button type="button" class="btn secondary" id="cx-import" title="Adds characters and places from your Grok series bible draft and dramatis_personae. Nothing is replaced.">Import from series bible (${data.bible_available})</button>` : ""}
          <button type="button" class="btn secondary" id="cx-export">Export codex.md and .csv</button>
          <button type="button" class="btn secondary" id="cx-dram">Create dramatis personae from codex</button>
        </div>
        <div id="cx-dram-box"></div>
        ${body}`;
      bind();
    };
    const namesHtml = rows => {
      const list = rows.map(e => `<tr><td><button type="button" class="linkish" data-open="${esc(e.name)}">${esc(e.name)}</button>${e.aliases.length ? `<div class="dash-note">also ${esc(e.aliases.join(", "))}</div>` : ""}</td>
        <td>${esc(TYPES[e.type] || e.type)}</td><td>${e.count.toLocaleString()}</td><td>${e.spread}</td><td>${e.first ? e.first + "\u2013" + e.last : "\u2014"}</td><td>${spark(e)}</td></tr>`).join("");
      return `<div class="card" style="overflow:auto">
        <table><caption>${rows.length} of ${data.entries.length} names${data.ignored.length ? ` (${data.ignored.length} ignored)` : ""}</caption>
        <thead><tr><th scope="col">Name</th><th scope="col">Type</th><th scope="col">Mentions</th><th scope="col">Chapters</th><th scope="col">First\u2013last</th><th scope="col">Where</th></tr></thead>
        <tbody>${list || `<tr><td colspan="6" class="dash-note">Nothing matches. Names need to appear at least twice, with a capital letter, to be listed.</td></tr>`}</tbody></table></div>
        <details class="card"><summary>Add a name by hand</summary>
          <div class="codex-add">${field("cx-new", "Name", "", { placeholder: "e.g. Old Hobb" })}
          ${fieldSelect("cx-new-type", "Type", `<select id="cx-new-type">${Object.entries(TYPES).map(([k, l]) => `<option value="${k}">${l}</option>`).join("")}</select>`)}
          <div class="btn-row"><button type="button" class="btn secondary" id="cx-add">Add</button></div></div></details>
        <div id="cx-detail"></div>`;
    };
    const timelineHtml = () => {
      const evs = data.events_raw || [];
      const items = data.timeline.map(t => {
        const mine = evs.map((e, i) => [e, i]).filter(([e]) => Number(e.chapter) === t.index);
        const bits = [];
        if (t.debuts.length) bits.push(`<span class="pill ok">New</span> ${esc(t.debuts.join(", "))}`);
        mine.forEach(([e, i]) => bits.push(`<span class="pill warn">Event</span> <strong>${esc(e.title)}</strong>${e.note ? " \u2014 " + esc(e.note) : ""} <button type="button" class="linkish" data-delev="${i}" aria-label="Delete event ${esc(e.title)}">remove</button>`));
        if (t.busiest.length) bits.push(`<span class="dash-note">Most mentioned: ${esc(t.busiest.join(", "))}</span>`);
        return `<li class="codex-tl"><div class="codex-tl-head"><span class="serial-ch-num">${t.index}.</span> <strong>${esc(t.title)}</strong>
          <button type="button" class="btn secondary" data-edit="${esc(((data.chapters[t.index - 1] || {}).rel) || "")}">Edit chapter</button></div>
          <div class="codex-tl-body">${bits.map(b => `<div>${b}</div>`).join("") || `<span class="dash-note">Nothing new here.</span>`}</div></li>`;
      }).join("");
      return `<div class="card"><h3>Add an event</h3><p class="dash-note">Tag a story moment to a chapter, for example "The lamp goes out". It is saved in codex.yaml.</p>
        <div class="codex-add">
          ${fieldSelect("cx-ev-ch", "Chapter", `<select id="cx-ev-ch">${data.chapters.map(c => `<option value="${c.index}">${c.index}. ${esc(c.title)}</option>`).join("")}</select>`)}
          ${field("cx-ev-title", "Event", "", { placeholder: "short title" })}
          ${field("cx-ev-note", "Note", "", { placeholder: "optional" })}
          <div class="btn-row"><button type="button" class="btn secondary" id="cx-ev-add">Add event</button></div></div></div>
        <ol class="serial-list codex-tl-list">${items || `<li class="dash-note">No chapters yet.</li>`}</ol>`;
    };
    const save = async (b, msg) => {
      try { await api("/api/codex", Object.assign({ path: proj }, b)); await load(); if (msg) say(msg); render(); }
      catch (e) { say("Couldn't save: " + e.message, "error"); }
    };
    const showDetail = async name => {
      open = name;
      const box = $("#cx-detail");
      if (!box) return;
      let r;
      try { r = await api("/api/codex/entry?path=" + encodeURIComponent(proj) + "&name=" + encodeURIComponent(name)); }
      catch (e) { box.innerHTML = `<p class="status fail">${esc(e.message)}</p>`; return; }
      const e = r.entry;
      const others = data.entries.filter(x => x.name !== e.name).map(x => `<option>${esc(x.name)}</option>`).join("");
      box.innerHTML = `<div class="card codex-detail"><h3>${esc(e.name)}</h3>
        <p class="dash-note">${e.count.toLocaleString()} mentions in ${e.spread} chapter${e.spread === 1 ? "" : "s"}${e.first ? ", first in chapter " + e.first + ", last in chapter " + e.last : ""}.</p>
        <div class="codex-edit">
          <h4 style="margin:.2rem 0">Edit this entry</h4>
          ${field("cx-name", "Name", e.name)}
          ${fieldSelect("cx-type", "Type", `<select id="cx-type">${Object.entries(TYPES).map(([k, l]) => `<option value="${k}"${k === e.type ? " selected" : ""}>${l}</option>`).join("")}</select>`)}
          ${field("cx-aliases", "Also called", e.aliases.join(", "), { placeholder: "other spellings, separated by commas" })}
          ${field("cx-notes", "Notes", e.notes, { placeholder: "anything you want to remember" })}
          <p class="dash-note">Saving changes the codex list only (<code>codex.yaml</code>). Your chapters are not touched. After saving, the mentions below are searched again with the new name and aliases.</p>
          <div class="btn-row">
            <button type="button" class="btn primary" id="cx-save">Save changes</button>
            <button type="button" class="btn secondary" id="cx-ignore">This isn't a name</button>
            <select id="cx-merge-into" aria-label="Count together with"><option value="">Count together with\u2026</option>${others}</select>
            <button type="button" class="btn secondary" id="cx-merge">Merge</button>
          </div></div>
        <details class="codex-rename" id="cx-rn"><summary><strong>Rename in all chapters\u2026</strong></summary>
          <p class="dash-note">Replaces this name in the text of your chapter files. You see every replacement first and choose which chapters; nothing changes until you confirm. Each changed chapter is backed up to <code>output/.chapter-backups</code>. Only whole words are replaced (so "Wren" does not change "Wrench").</p>
          <div class="codex-add">${field("cx-rn-new", "New name", "", { placeholder: "the new spelling" })}
            <label class="check-line"><input type="checkbox" id="cx-rn-case" checked> Match capital letters exactly</label>
            <label class="check-line"><input type="checkbox" id="cx-rn-alias" checked> Keep "${esc(e.name)}" as an alias in the codex</label>
            <div class="btn-row"><button type="button" class="btn secondary" id="cx-rn-preview">Preview replacements</button></div></div>
          <div id="cx-rn-out"></div></details>
        <h4>Where it appears</h4>
        <ul class="codex-mentions">${r.mentions.map(c => `<li><div><strong>Chapter ${c.index}: ${esc(c.title)}</strong> <span class="dash-note">${c.count} mention${c.count === 1 ? "" : "s"}</span>
          <button type="button" class="btn secondary" data-edit="${esc(c.rel)}">Edit chapter</button></div>
          ${c.snippets.map(sn => `<blockquote class="codex-snip">${esc(sn)}</blockquote>`).join("")}</li>`).join("") || `<li class="dash-note">Not mentioned in any chapter.</li>`}</ul></div>`;
      box.querySelector("#cx-save").onclick = async () => {
        const nn = $("#cx-name").value.trim();
        if (!nn) { say("The name cannot be empty.", "error"); return; }
        await save({ action: "update", name: e.name, new_name: nn, type: $("#cx-type").value, aliases: $("#cx-aliases").value, notes: $("#cx-notes").value }, "Saved to codex.yaml.");
        await showDetail(nn);
      };
      box.querySelector("#cx-ignore").onclick = () => { if (confirm(`Stop listing "${e.name}"?`)) save({ action: "ignore", name: e.name }, `${e.name} is now ignored.`); };
      box.querySelector("#cx-merge").onclick = () => { const t = $("#cx-merge-into").value; if (t) save({ action: "merge", name: e.name, into: t }, `${e.name} is now counted with ${t}.`); };
      box.querySelectorAll("[data-edit]").forEach(b => { b.onclick = () => goChapter(b.dataset.edit); });
      const rnOut = box.querySelector("#cx-rn-out");
      box.querySelector("#cx-rn-preview").onclick = async () => {
        const nn = $("#cx-rn-new").value.trim();
        if (!nn) { say("Type the new name first.", "error"); return; }
        let pv;
        try { pv = await api("/api/codex", { path: proj, action: "rename_preview", name: e.name, new_name: nn, case_sensitive: $("#cx-rn-case").checked }); }
        catch (er) { say("Error: " + er.message, "error"); return; }
        const chs = pv.chapters.map(c => c.editable
          ? `<details class="cx-rn-ch" open><summary><label class="check-line"><input type="checkbox" class="cx-rn-pick" data-rel="${esc(c.rel)}" checked> <strong>Chapter ${c.index}</strong> \u2014 ${esc(c.file)} (${c.count})</label></summary>
              <ul class="cx-rn-list">${c.matches.map(mm => `<li>${esc(mm.before).replace(esc(mm.found), "<mark>" + esc(mm.found) + "</mark>")} <span class="dash-note">\u2192 ${esc(mm.becomes)}</span></li>`).join("")}${c.count > c.matches.length ? `<li class="dash-note">\u2026 and ${c.count - c.matches.length} more</li>` : ""}</ul></details>`
          : `<p class="dash-note">Chapter ${c.index} \u2014 ${esc(c.file)} is a Word file, so it cannot be changed here. Rename it in Word.</p>`).join("");
        rnOut.innerHTML = pv.total
          ? `<p><strong>${pv.total} replacement${pv.total === 1 ? "" : "s"}</strong> of "${esc(pv.old)}" with "${esc(pv.new)}".</p>${chs}
             <div class="btn-row"><button type="button" class="btn primary" id="cx-rn-go">Rename in the ticked chapters</button></div>`
          : `<p class="dash-note">"${esc(pv.old)}" does not appear in any chapter file.</p>`;
        const go = rnOut.querySelector("#cx-rn-go");
        if (go) go.onclick = async () => {
          const rels = [...rnOut.querySelectorAll(".cx-rn-pick:checked")].map(x => x.dataset.rel);
          if (!rels.length) { say("Tick at least one chapter.", "error"); return; }
          if (!confirm(`Replace "${pv.old}" with "${pv.new}" in ${rels.length} chapter${rels.length === 1 ? "" : "s"}? Backups are kept in output/.chapter-backups.`)) return;
          try {
            const res = await api("/api/codex", { path: proj, action: "rename_apply", name: e.name, new_name: pv.new, rels, case_sensitive: $("#cx-rn-case").checked,
              keep_old_alias: $("#cx-rn-alias").checked, confirm: true });
            say(`Renamed ${res.total} place${res.total === 1 ? "" : "s"} in ${res.changed.length} chapter${res.changed.length === 1 ? "" : "s"}. Backups are in output/.chapter-backups.`);
            await load(); render(); await showDetail(pv.new);
          } catch (er) { say("Error: " + er.message, "error"); }
        };
      };
      box.scrollIntoView({ behavior: "smooth", block: "nearest" });
    };
    const dramatisPanel = async () => {
      const box = $("#cx-dram-box");
      let sort = localStorage.getItem("cx-dram-sort") === "alpha" ? "alpha" : "first";
      let cd;
      const draw = async () => {
        try { cd = await api("/api/codex/dramatis?path=" + encodeURIComponent(proj) + "&sort=" + sort); }
        catch (e) { box.innerHTML = `<p class="status fail">${esc(e.message)}</p>`; return; }
        const ex = cd.existing;
        const exists = ex.kind === "file";
        box.innerHTML = `<div class="card"><h3>${exists ? "Add missing names to the dramatis personae" : "Create dramatis personae from codex"}</h3>
          <p class="dash-note">${exists ? `The dramatis personae is in <code>${esc(ex.rel)}</code>. Names already listed there are marked; the others can be added at the end. Nothing already written is changed (a backup is kept).` : ex.kind === "config" ? "The dramatis personae is generated from <code>book.yaml</code>. A file <code>back/dramatis-personae.md</code> will be written with that text first, then the names you tick, and the build will use the file." : "A new file <code>back/dramatis-personae.md</code> will be written with the names you tick, and the page is turned on."} Each line is <code>**Name**: note</code>, using the entry's note as a short description.</p>
          <label class="field short"><span>Order</span><select id="cx-dram-sort"><option value="first"${sort === "first" ? " selected" : ""}>First appearance</option><option value="alpha"${sort === "alpha" ? " selected" : ""}>Alphabetical</option></select></label>
          <table class="section-table"><thead><tr><th scope="col">Include</th><th scope="col">Name</th><th scope="col">Type</th><th scope="col">First chapter</th><th scope="col">Note (used as description)</th></tr></thead>
          <tbody>${cd.entries.map(e => `<tr><td><input type="checkbox" class="cx-dram-pick" data-name="${esc(e.name)}"${e.default ? " checked" : ""}${e.already ? " disabled" : ""} aria-label="Include ${esc(e.name)}"></td>
            <td>${esc(e.name)}${e.already ? ' <span class="dash-note">(already listed)</span>' : ""}</td><td>${esc(TYPES[e.type] || e.type)}</td><td>${e.first || "\u2014"}</td><td>${esc(e.notes)}</td></tr>`).join("") || `<tr><td colspan="5" class="dash-note">The codex has no entries yet.</td></tr>`}</tbody></table>
          <div class="btn-row"><button type="button" class="btn primary" id="cx-dram-go">${exists ? "Add ticked names" : "Create dramatis personae"}</button> <button type="button" class="btn secondary" id="cx-dram-cancel">Close</button></div></div>`;
        $("#cx-dram-sort").onchange = e => { sort = e.target.value; localStorage.setItem("cx-dram-sort", sort); draw(); };
        $("#cx-dram-cancel").onclick = () => { box.innerHTML = ""; };
        $("#cx-dram-go").onclick = async () => {
          const names = [...box.querySelectorAll(".cx-dram-pick:checked")].map(x => x.dataset.name);
          if (!names.length) { say("Tick at least one name.", "error"); return; }
          try {
            const r = await api("/api/codex", { path: proj, action: "dramatis_build", names, sort });
            say(r.created ? `Created ${r.rel} with ${r.added} name${r.added === 1 ? "" : "s"}.` : r.added ? `Added ${r.added} name${r.added === 1 ? "" : "s"} to ${r.rel}.` : "All the ticked names were already listed.");
            await editChapter(r.rel, "codex");
          } catch (e) { say("Error: " + e.message, "error"); }
        };
      };
      await draw();
      box.scrollIntoView({ behavior: "smooth", block: "nearest" });
    };
    const bind = () => {
      const db = $("#cx-dram"); if (db) db.onclick = dramatisPanel;
      $("#cx-q").oninput = ev => { q = ev.target.value; const pos = ev.target.selectionStart; render(); const el = $("#cx-q"); el.focus(); el.setSelectionRange(pos, pos); };
      $("#cx-kind").onchange = ev => { kind = ev.target.value; render(); };
      $("#cx-names").onclick = () => { view = "names"; localStorage.setItem("codex-view", view); render(); };
      $("#cx-timeline").onclick = () => { view = "timeline"; localStorage.setItem("codex-view", view); render(); };
      const imp = $("#cx-import");
      if (imp) imp.onclick = async () => {
        try { const r = await api("/api/codex", { path: proj, action: "import_bible" }); await load(); say(r.added ? `Imported ${r.added} new entr${r.added === 1 ? "y" : "ies"}.` : "Nothing new to import."); render(); }
        catch (e) { say("Couldn't import: " + e.message, "error"); }
      };
      $("#cx-export").onclick = async () => {
        try { const r = await api("/api/codex", { path: proj, action: "export" }); say("Wrote " + r.files.join(" and ") + "."); }
        catch (e) { say("Couldn't export: " + e.message, "error"); }
      };
      m.querySelectorAll("[data-open]").forEach(b => { b.onclick = () => showDetail(b.dataset.open); });
      m.querySelectorAll("[data-edit]").forEach(b => { b.onclick = () => goChapter(b.dataset.edit); });
      m.querySelectorAll("[data-delev]").forEach(b => { b.onclick = () => save({ action: "delete_event", index: Number(b.dataset.delev) }, "Event removed."); });
      const add = $("#cx-add");
      if (add) add.onclick = () => { const n = $("#cx-new").value.trim(); if (n) save({ action: "update", name: n, type: $("#cx-new-type").value }, `${n} added.`); };
      const ev = $("#cx-ev-add");
      if (ev) ev.onclick = () => save({ action: "add_event", chapter: Number($("#cx-ev-ch").value), title: $("#cx-ev-title").value, note: $("#cx-ev-note").value }, "Event added.");
      if (open && view === "names") showDetail(open);
    };
    render();
  },

  async actions(m) {
    const A = [["build", "Build EPUB"], ["build-print", "Build EPUB and print PDF"], ["build-author", "Build author edition"],
      ["check", "Store check with epubcheck"], ["review", "Draft review (local checks)"], ["review-grok", "Draft review with Grok (needs XAI_API_KEY)"],
      ["cover", "Make eBook cover"], ["cover-wrap", "Make paperback wrap cover"], ["social", "Social launch kit"],
      ["serial-schedule", "Serial schedule"], ["serial-export", "Serial exports"], ["backup", "Backup now"], ["snapshot", "Record revision"]];
    const G = [["listing", "Store listing copy"], ["blurb", "Blurb and back cover"], ["synopsis", "Chapter summaries and synopsis"], ["bible", "Series bible and characters"]];
    m.innerHTML = `<h2>Build and tools</h2>
      <p class="lede">These run the same commands as the command line.</p>
      <p class="job-wait dash-note" hidden></p>
      <div class="card"><div class="btn-row">` + A.map(([id, l]) => `<button type="button" class="btn secondary starts-job" data-a="${id}">${l}</button>`).join("") + `</div>
        <label class="inline-check"><input type="checkbox" id="review-fresh"> Start Grok review from scratch (ignore saved chapter summaries)</label>
      </div>
      <h3>Advance Reader Copy</h3>
      <div class="card">
        <p class="lede">A copy for early reviewers, with an "Advance Reader Copy, not for sale" page at the front. It doesn't change your version number.</p>
        ${field("arc-rev", "Reviewer name", "", { placeholder: "optional, goes on the notice and in the file name", help: "Leave blank for a general copy. Separate names with commas to make one copy each." })}
        <label class="inline-check"><input type="checkbox" id="arc-wm"> Add a "not for sale" line to every chapter</label>
        <div class="btn-row"><button type="button" class="btn secondary starts-job" id="arc-go">Build ARC</button></div>
      </div>
      <h3>Grok drafts <span class="hint">(optional, needs XAI_API_KEY; writes a file for you to read, never changes your book)</span></h3>
      <div class="card"><div class="btn-row">` + G.map(([t, l]) => `<button type="button" class="btn secondary starts-job" data-g="${t}">${l}</button>`).join("") + `</div></div>
      <h3>Files the toolkit made</h3><div id="files"></div>`;
    m.querySelectorAll("[data-a]").forEach(b => b.onclick = () => {
      if (b.dataset.a === "review-grok") runAct("review-grok", { fresh: $("#review-fresh") && $("#review-fresh").checked ? 1 : 0 });
      else runAct(b.dataset.a);
    });
    $("#arc-go").onclick = () => runAct("build", { arc: 1, reviewer: $("#arc-rev").value.trim(), watermark: $("#arc-wm").checked ? 1 : 0 });
    m.querySelectorAll("[data-g]").forEach(b => b.onclick = () => runAct("grok", { task: b.dataset.g }));
    setLogOpen(true);
    await refreshOutputFiles();
    await resumeJobIfRunning();
  },

  async history(m) {
    m.innerHTML = `<h2>History</h2>
      <p class="job-wait dash-note" hidden></p>
      <p class="dash-note">Revisions are snapshots of your whole project. Click a column heading to sort. Click <b>Compare</b> on a row to see what changed between that revision and the current files.</p>
      <div id="hist-table"><p class="note">Loading...</p></div>
      <fieldset><legend>Compare</legend>
        ${field("da", "From revision", "prev", { placeholder: "e.g. r1, prev" })}
        ${field("db", "To", "working", { placeholder: "e.g. r2, working" })}
        <div class="btn-row"><button type="button" class="btn secondary" id="d">Show diff</button></div>
      </fieldset>
      <div id="diff-view"></div>
      <fieldset><legend>Restore</legend>
        ${field("rr", "Revision", "")}
        ${field("rf", "Only this file", "", { placeholder: "optional" })}
        <div class="btn-row"><button type="button" class="btn danger starts-job" id="r">Restore (a safety snapshot is made first)</button></div>
      </fieldset>`;
    let rows = [], sortKey = "id", sortAsc = false;
    const cols = [["rev", "Rev"], ["date", "Date"], ["version", "Version"], ["build", "Build"], ["words", "Words"], ["change", "Change"], ["message", "Message"], ["git", "Git"]];
    const chg = n => n === 0 ? `<span class="chg-zero">0</span>` : n > 0 ? `<span class="chg-up">+${n.toLocaleString()}</span>` : `<span class="chg-down">${n.toLocaleString()}</span>`;
    const renderTable = () => {
      const box = $("#hist-table");
      if (!rows.length) { box.innerHTML = `<p class="note">No revisions yet. Use <b>Record revision</b> on the Build page, or build the book, to take a snapshot.</p>`; return; }
      const sorted = rows.slice().sort((a, b) => {
        const x = a[sortKey], y = b[sortKey];
        const c = (typeof x === "number" && typeof y === "number") ? x - y : String(x).localeCompare(String(y), undefined, { numeric: true });
        return sortAsc ? c : -c;
      });
      box.innerHTML = `<table class="hist-table"><thead><tr>` + cols.map(([k, l]) =>
        `<th class="sortable" data-k="${k}" title="Sort by ${l}">${l}${sortKey === k ? (sortAsc ? " \u25b2" : " \u25bc") : ""}</th>`).join("") +
        `<th></th></tr></thead><tbody>` + sorted.map(r => `<tr>
          <td>${esc(r.rev)}</td><td class="nowrap">${esc(r.date)}</td><td>${esc(r.version || "-")}</td><td>${esc(r.build || "-")}</td>
          <td class="num">${Number(r.words).toLocaleString()}</td><td class="num">${chg(Number(r.change))}</td>
          <td>${esc(r.message)}</td><td>${esc(r.git || "-")}</td>
          <td class="nowrap"><button type="button" class="btn small secondary" data-cmp="${esc(r.rev)}">Compare with now</button></td></tr>`).join("") + `</tbody></table>`;
      box.querySelectorAll("th.sortable").forEach(th => th.onclick = () => {
        const k = th.dataset.k === "rev" ? "id" : th.dataset.k;
        if (sortKey === k) sortAsc = !sortAsc; else { sortKey = k; sortAsc = false; }
        renderTable();
      });
      box.querySelectorAll("[data-cmp]").forEach(b => b.onclick = () => { $("#da").value = b.dataset.cmp; $("#db").value = "working"; showDiff(); });
    };
    const showDiff = async () => {
      const out = $("#diff-view");
      out.innerHTML = `<p class="note">Working out the differences...</p>`;
      try {
        const d = await api("/api/diff?path=" + encodeURIComponent(proj) + "&a=" + encodeURIComponent($("#da").value || "prev") + "&b=" + encodeURIComponent($("#db").value || "working"));
        const files = d.files || [];
        let h = `<h3>Diff ${esc(d.title)}</h3>
          <p class="note">From ${esc(d.from.id)} (${esc(String(d.from.time).replace("T", " "))}) ${esc(d.from.message)} &rarr; To ${esc(d.to.id)} (${esc(String(d.to.time).replace("T", " "))}) ${esc(d.to.message)}. ${esc(d.summary)}</p>`;
        if (!files.length) h += `<p class="note">No differences.</p>`;
        else {
          h += `<table class="hist-table"><thead><tr><th>File</th><th>Status</th><th>Words before</th><th>Words after</th><th>Change</th><th>Words added / removed</th></tr></thead><tbody>` +
            files.map(f => `<tr><td>${esc(f.file)}</td><td>${esc(f.status)}</td><td class="num">${Number(f.before).toLocaleString()}</td><td class="num">${Number(f.after).toLocaleString()}</td>
              <td class="num">${chg(Number(f.change))}</td><td class="num"><span class="chg-up">+${f.added}</span> / <span class="chg-down">-${f.removed}</span></td></tr>`).join("") + `</tbody></table>
            <p class="note">Removed words are <del class="diff-del">struck through</del>, added words are <ins class="diff-add">highlighted</ins>.</p>`;
          for (const f of files) {
            if (!f.has_text) continue;
            const body = (f.segments || []).map(sg => sg.kind === "same" ? esc(sg.text) : sg.kind === "del" ? `<del class="diff-del">${esc(sg.text)}</del>` : `<ins class="diff-add">${esc(sg.text)}</ins>`).join(" ");
            h += `<details class="diff-file" open><summary><b>${esc(f.file)}</b> (${esc(f.status)}, +${f.added} / -${f.removed} words)</summary>
              <p class="diff-body">${body.slice(0, 60000)}</p>` +
              ((f.line_diff || []).length ? `<details><summary>Line diff</summary><pre class="diff-lines">${f.line_diff.map(l => {
                const c = l.startsWith("+") && !l.startsWith("+++") ? "diff-add" : l.startsWith("-") && !l.startsWith("---") ? "diff-del" : "";
                return c ? `<span class="${c}">${esc(l)}</span>` : esc(l);
              }).join("\n")}</pre></details>` : "") + `</details>`;
          }
        }
        out.innerHTML = h;
        out.scrollIntoView({ behavior: "smooth", block: "start" });
      } catch (e) { out.innerHTML = `<p class="note error">Couldn't show the diff: ${esc(e.message)}</p>`; }
    };
    $("#d").onclick = showDiff;
    $("#r").onclick = async () => {
      if ($("#rr").value && confirm("Restore " + ($("#rf").value || "the whole project") + " to " + $("#rr").value + "? A safety snapshot is taken first.")) {
        await runAct("restore", { rev: $("#rr").value, file: $("#rf").value });
        try { rows = (await api("/api/history?path=" + encodeURIComponent(proj))).rows || []; renderTable(); } catch (e) {}
      }
    };
    try { rows = (await api("/api/history?path=" + encodeURIComponent(proj))).rows || []; renderTable(); }
    catch (e) { $("#hist-table").innerHTML = `<p class="note error">Couldn't load the history: ${esc(e.message)}</p>`; }
  },

  async serial(m) {
    let platform = localStorage.getItem("serial-platform") || "royalroad";
    let pack;
    try { pack = await api("/api/serial?path=" + encodeURIComponent(proj) + "&platform=" + encodeURIComponent(platform)); }
    catch (e) {
      m.innerHTML = `<h2>Serial</h2><p class="status fail">Error: ${esc(e.message)}</p>`;
      return;
    }
    platform = pack.platform || platform;
    const opts = (pack.platforms || []).map(p =>
      `<option value="${esc(p.id)}"${p.id === platform ? " selected" : ""}>${esc(p.name)}</option>`).join("");
    const rows = (pack.chapters || []).map(c => {
      const notes = [];
      if (c.pre) notes.push(`<button type="button" class="btn secondary" data-copy="pre" data-i="${c.index}">Copy author note (before)</button>`);
      if (c.post) notes.push(`<button type="button" class="btn secondary" data-copy="post" data-i="${c.index}">Copy author note</button>`);
      return `<li class="serial-ch">
        <div class="serial-ch-head"><span class="serial-ch-num">${c.index}.</span> <strong>${esc(c.title)}</strong></div>
        <div class="btn-row">
          <button type="button" class="btn secondary" data-copy="body" data-i="${c.index}">Copy chapter</button>
          <button type="button" class="btn secondary" data-copy="title" data-i="${c.index}">Copy title</button>
          ${notes.join(" ")}
          ${pack.fmt === "html" ? `<button type="button" class="btn secondary" data-rrprev="${c.index}">Preview${platform === "royalroad" ? " on Royal Road" : ""}${c.preview_notes ? ` (${c.preview_notes} note${c.preview_notes === 1 ? "" : "s"})` : ""}</button>` : ""}
        </div>
      </li>`;
    }).join("");
    m.innerHTML = `<h2>Serial</h2>
      <p class="lede">Prep chapters to paste into a web-serial site. Nothing is posted from this toolkit.</p>
      <p class="job-wait dash-note" hidden></p>
      <div class="card">
        <div class="serial-toolbar">
          <label class="field short" style="margin:0">
            <span>Platform</span>
            <select id="serial-platform">${opts}</select>
          </label>
          <div class="btn-row" style="margin:0">
            <button type="button" class="btn primary starts-job" id="s">Generate schedule and calendar</button>
            <button type="button" class="btn secondary starts-job" id="serial-export">Export</button>
          </div>
        </div>
        <p class="dash-note" id="serial-help">Open your story's chapter editor on the site, paste the title, then paste the chapter.</p>
        <p class="dash-note">${esc(pack.name || "")}${pack.scheduler ? " · " + esc(pack.scheduler) : ""}${pack.tip ? " · " + esc(pack.tip) : ""}</p>
      </div>
      <ol class="serial-list">${rows || "<li class=\"dash-note\">No chapters yet.</li>"}</ol>
      <pre id="sp" class="log-panel" hidden></pre>
      <h3>Files the toolkit made</h3><div id="files"></div>`;
    const byIdx = Object.fromEntries((pack.chapters || []).map(c => [c.index, c]));
    const markCopied = btn => {
      const prev = btn.dataset.orig || btn.textContent;
      btn.dataset.orig = prev;
      btn.textContent = "Copied";
      clearTimeout(btn._copied);
      btn._copied = setTimeout(() => { btn.textContent = prev; }, 1600);
    };
    m.querySelectorAll("[data-copy]").forEach(b => {
      b.onclick = async () => {
        const ch = byIdx[b.dataset.i];
        if (!ch) return;
        const kind = b.dataset.copy;
        try {
          if (kind === "body") await copyChapterBody(ch);
          else if (kind === "title") await copyText(ch.title);
          else if (kind === "pre") await copyText(ch.pre);
          else if (kind === "post") await copyText(ch.post);
          markCopied(b);
          say("Copied.");
        } catch (e) { say("Couldn't copy: " + e.message, "error"); }
      };
    });
    m.querySelectorAll("[data-rrprev]").forEach(b => { b.onclick = () => showRrPreview(Number(b.dataset.rrprev), platform, byIdx[b.dataset.rrprev]); });
    $("#serial-platform").onchange = async ev => {
      localStorage.setItem("serial-platform", ev.target.value);
      await show("serial");
    };
    $("#s").onclick = async () => {
      await runAct("serial-schedule");
      try {
        const r = await fetch("/file?path=" + encodeURIComponent(proj) + "&rel=output/serial/schedule.md&t=" + T);
        const pre = $("#sp");
        if (pre && r.ok) { pre.hidden = false; pre.innerHTML = mdToHtml(await r.text()); }
      } catch (e) {}
      await refreshOutputFiles();
    };
    $("#serial-export").onclick = async () => {
      await runAct("serial-export", { platform: $("#serial-platform").value });
      await refreshOutputFiles();
    };
    setLogOpen(true);
    await refreshOutputFiles();
  },

  async about(m) {
    m.innerHTML = `<h2>About SeriousBooks Toolkit</h2>
      <div class="card">
        <p>Free, open-source (MIT) EPUB, print and launch toolkit for indie authors. Every feature is free; nothing is locked.</p>
        <h3>Support this project (optional)</h3>
        <p>If it saves you time you can chip in, but you never have to. This project is optional donationware.</p>
        <ul>
          <li>X Money: <a href="https://x.com/i/money/pay/Seriousyes" target="_blank" rel="noopener noreferrer">https://x.com/i/money/pay/Seriousyes</a></li>
          <li>Ko-fi: <a href="https://ko-fi.com/SeriousYes" target="_blank" rel="noopener noreferrer">https://ko-fi.com/SeriousYes</a></li>
        </ul>
        <p>Other ways to help: report bugs, share it with another author, or send a pull request.</p>
      </div>
      <div class="card" id="about-contact">
        <h3>Contact the author</h3>
        <p>Made by Yes Serious. Say hello, or tell me about a bug or an idea for a new feature:</p>
        <ul>
          <li>X: <a href="https://x.com/Seriousyes" target="_blank" rel="noopener noreferrer">@Seriousyes</a></li>
          <li>Instagram: <a href="https://www.instagram.com/yes.serious/" target="_blank" rel="noopener noreferrer">@yes.serious</a></li>
          <li>GitHub: <a href="https://github.com/SeriousYes" target="_blank" rel="noopener noreferrer">github.com/SeriousYes</a></li>
          <li>Bugs and feature requests: <a href="https://github.com/SeriousYes/seriousbooks-toolkit/issues" target="_blank" rel="noopener noreferrer">github.com/SeriousYes/seriousbooks-toolkit/issues</a></li>
          <li>Email: <a href="mailto:seriousyes@mail.grokbot.com">seriousyes&#64;mail.grokbot.com</a></li>
        </ul>
      </div>
      <div class="card">
        <h3>Help wiki</h3>
        <p>Step-by-step help for every page of the app: <a href="https://github.com/SeriousYes/seriousbooks-toolkit/wiki" target="_blank" rel="noopener noreferrer">github.com/SeriousYes/seriousbooks-toolkit/wiki</a></p>
      </div>
      <div class="card">
        <h3>Say hi</h3>
        <p>Using the toolkit? Say hello, ask a question or share an idea: <a href="https://github.com/SeriousYes/seriousbooks-toolkit/discussions" target="_blank" rel="noopener noreferrer">github.com/SeriousYes/seriousbooks-toolkit/discussions</a></p>
      </div>
      <div class="card">
        <h3>Discord</h3>
        <p>Join SeriousServer and chat in the EPUB Builder channel: <a href="https://discord.gg/JqnUaGYPZG" target="_blank" rel="noopener noreferrer">discord.gg/JqnUaGYPZG</a></p>
      </div>
      <div class="card">
        <h3>Updates</h3>
        <p id="upd-ver"></p>
        <label class="inline-check"><input type="checkbox" id="upd-on"> Tell me when a new version is out (checks GitHub once a day)</label>
      </div>
      <div class="card">
        <h3>Diagnostic log</h3>
        <p class="lede">If something goes wrong, this log shows what ran, how long it took, and any error. It does not store your API key or your book text.</p>
        <p class="hint" id="log-path"></p>
        <div class="btn-row">
          <button type="button" class="btn secondary" id="log-open">Open log</button>
          <button type="button" class="btn secondary" id="log-copy">Copy log for support</button>
        </div>
      </div>`;
    try {
      const u = await api("/api/update");
      $("#upd-on").checked = !!u.enabled;
      $("#upd-ver").textContent = "You have version " + u.current + "." + (u.available ? " Version " + u.latest + " is ready. " + u.how : "");
    } catch (_) {}
    $("#upd-on").onchange = async e => {
      try { await api("/api/update", { enabled: e.target.checked }); say(e.target.checked ? "Update notices are on." : "Update notices are off."); }
      catch (er) { say("Error: " + er.message, "error"); }
    };
    try {
      const lg = await api("/api/log?tail=1");
      $("#log-path").textContent = "Saved at " + lg.path;
    } catch (_) {}
    $("#log-open").onclick = async () => {
      try {
        const r = await api("/api/log", { action: "open" });
        say(r.opened ? "Opened " + r.path : "Log file: " + r.path + " (could not open it automatically)");
      } catch (er) { say("Error: " + er.message, "error"); }
    };
    $("#log-copy").onclick = async () => {
      try {
        const r = await api("/api/log?tail=200");
        const text = r.text || "(The log is empty so far.)";
        if (navigator.clipboard && navigator.clipboard.writeText) {
          await navigator.clipboard.writeText(text);
          say("Copied the last 200 log lines. You can paste them into a bug report.");
        } else {
          say("Copy this log and paste it into a bug report.");
          $("#logtext").textContent = text;
          setLogOpen(true);
        }
      } catch (er) { say("Error: " + er.message, "error"); }
    };
  },
};


function liveWords(text) {
  let t = String(text || "").replace(/^\uFEFF/, "");
  t = t.replace(/^#[^\n]*\n/, "");
  t = t.replace(/^[ \t]*(?:\*[ \t]+\*[ \t]+\*|(?:\*|-){3,}|_{3,})[ \t]*$/gm, " ");
  t = t.replace(/!\[[^\]]*\]\([^)]*\)/g, " ");
  t = t.replace(/\[([^\]]+)\]\([^)]*\)/g, "$1");
  t = t.replace(/<\/?[^>]+>/g, " ");
  const words = t.match(/[^\W_]+(?:['\u2019\u2010\u2011-][^\W_]+)*/g);
  return words ? words.length : 0;
}

async function openChapterApp(rel) {
  try {
    const r = await api("/api/chapter", { path: proj, rel, action: "open" });
    say(r.ok ? "Opened in Word (or your default app)." : "Couldn't open the file automatically. It is at " + (r.path || rel) + ".");
  } catch (e) { say("Error: " + e.message, "error"); }
}

const BOX_SNIPPETS = {
  system: "```system\nSystem Notice\nHP: 120/120\nYou have been warned.\n```",
  stats: "```stats\nCharacter Sheet\nName: Your Hero\nLevel: 1\nHP: 100/100\nMana: 50/50\n```",
  quest: "```quest\nQuest Title\nObjective: What to do\nReward: 100 XP\n```",
  levelup: "```levelup\nLevel Up!\nYou have reached Level 2.\nStrength: +1\n```",
  skill: "```skill\nSkill Name\nRank: Novice\nEffect: What it does\n```",
  item: "```item\nItem Name\nRarity: Common\nEffect: What it does\n```",
  chat: "```chat Alex and Sam\nAlex: Are you there?\nSam (9:41 pm): Always.\n[9:42 pm]\nAlex: Good. Bring the keys.\n```",
  letter: "```letter Tuesday evening\nDear Sam,\n\nThe first paragraph of the letter.\n\n-- Alex\n```",
  sign: "```sign Sign Title\nWORDS ON THE SIGN\n---\nSmaller line underneath\n```",
};
const BOX_LABELS = { system: "System message", stats: "Stat sheet", quest: "Quest", levelup: "Level up", skill: "Skill", item: "Item" };
const STORY_LABELS = { chat: "Text messages (chat)", letter: "Letter or note", sign: "Sign or inscription" };

function boxToolbarHtml() {
  const opts = (o) => Object.entries(o).map(([k, l]) => `<option value="${k}">${esc(l)}</option>`).join("");
  return `<div class="box-toolbar" role="group" aria-label="Insert a LitRPG box or story block">
    <label for="box-kind">Insert a LitRPG box or story block</label>
    <select id="box-kind"><optgroup label="LitRPG boxes">${opts(BOX_LABELS)}</optgroup><optgroup label="Story blocks">${opts(STORY_LABELS)}</optgroup></select>
    <button type="button" class="btn secondary" id="box-insert">Insert</button>
    <span class="dash-note">A sample appears at your cursor; change the words. See the User Guide.</span>
  </div>`;
}

function bindBoxToolbar(ta, onChange) {
  const btn = $("#box-insert");
  if (!btn) return;
  btn.onclick = () => {
    const snip = BOX_SNIPPETS[$("#box-kind").value] || BOX_SNIPPETS.system;
    const v = ta.value, a = ta.selectionStart || 0, b = ta.selectionEnd || 0;
    const before = v.slice(0, a), after = v.slice(b);
    const pre = before && !before.endsWith("\n\n") ? (before.endsWith("\n") ? "\n" : "\n\n") : "";
    const post = after && !after.startsWith("\n\n") ? (after.startsWith("\n") ? "\n" : "\n\n") : "";
    ta.value = before + pre + snip + post + after;
    const pos = (before + pre + snip).length;
    ta.focus();
    ta.setSelectionRange(pos, pos);
    onChange();
  };
}

let editReturn = "chapters";
async function editChapter(rel, back, find) {
  editReturn = back || "chapters";
  const m = $("#main");
  let data;
  try { data = await api("/api/chapter?path=" + encodeURIComponent(proj) + "&rel=" + encodeURIComponent(rel)); }
  catch (e) { say("Error: " + e.message, "error"); return; }
  if (data.kind === "docx") { openChapterApp(rel); return; }
  chapterDirty = false;
  const initial = data.text || "";
  m.innerHTML = `<h2>${editReturn === "settings" ? "Edit page" : "Edit chapter"}</h2>
    <p class="lede">${esc(data.name)}</p>
    <p class="dash-note">Word count is chapter body text only (no title or scene-break marks), the same as the rest of the toolkit.</p>
    ${boxToolbarHtml()}
    <textarea id="ch-text" class="mono ch-editor" rows="22" aria-label="Chapter text">${esc(initial)}</textarea>
    <p class="ch-count" id="ch-count">Words: ${(data.words || 0).toLocaleString()}</p>
    <div class="btn-row save-bar">
      <button type="button" class="btn primary" id="ch-save">Save</button>
      <button type="button" class="btn secondary" id="ch-cancel">Cancel</button>
    </div>`;
  const ta = $("#ch-text");
  const count = () => { $("#ch-count").textContent = "Words: " + liveWords(ta.value).toLocaleString(); };
  ta.addEventListener("input", () => { chapterDirty = ta.value !== initial; count(); });
  count();
  bindBoxToolbar(ta, () => { chapterDirty = ta.value !== initial; count(); });
  $("#ch-cancel").onclick = async () => {
    if (chapterDirty && !confirm("You have unsaved changes. Leave without saving?")) return;
    chapterDirty = false;
    await show(editReturn);
  };
  $("#ch-save").onclick = async () => {
    try {
      const r = await api("/api/chapter", { path: proj, rel: data.rel || rel, action: "save", text: ta.value });
      chapterDirty = false;
      say("Saved. " + (r.words || 0).toLocaleString() + " words. A backup was kept.");
      $("#ch-count").textContent = "Words: " + (r.words || 0).toLocaleString() + " (saved)";
      await show(editReturn);
    } catch (e) { say("Not saved: " + e.message, "error"); }
  };
  ta.focus();
  if (find && find.find) jumpToText(ta, find.find, find.nth || 0);
}
/* Select the nth place in the editor that has these words, allowing markup (*, quotes, dashes) between them. */
function jumpToText(ta, words, nth) {
  const ws = String(words).split(/\s+/).filter(Boolean).map(w => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  if (!ws.length) return;
  const re = new RegExp(ws.join("[^A-Za-z0-9\\u00c0-\\u024f]{1,8}"), "gi");
  let m, i = 0, hit = null;
  while ((m = re.exec(ta.value))) { hit = m; if (i++ >= nth) break; }
  if (!hit) { say("Could not find that spot; it may have been edited."); return; }
  ta.focus();
  ta.setSelectionRange(hit.index, hit.index + hit[0].length);
  const line = ta.value.slice(0, hit.index).split("\n").length;
  const lh = parseFloat(getComputedStyle(ta).lineHeight) || 20;
  ta.scrollTop = Math.max(0, (line - 4) * lh);
}

function renderOutputFiles(files, newRels) {
  const el = $("#files");
  if (!el) return;
  const fresh = new Set(newRels || []);
  if (!files || !files.length) {
    el.innerHTML = `<p class="dash-note">Nothing in the output folder yet. Build the book or run a tool from this page.</p>`;
    return;
  }
  const rows = files.map(f => {
    const rel = posixRel(f.rel);
    const badge = fresh.has(f.rel) || fresh.has(rel) ? ' <span class="pill ok">new</span>' : "";
    return `<tr><td>${fileLink(f, badge)}</td><td>${esc(fmtBytes(f.size_bytes))}</td><td>${esc(fmtDate(f.modified))}</td></tr>`;
  }).join("");
  el.innerHTML = `<div class="table-scroll"><table>
    <thead><tr><th scope="col">File</th><th scope="col">Size</th><th scope="col">Date</th></tr></thead>
    <tbody>${rows}</tbody></table></div>`;
  bindFileLinks(el);
}

async function refreshOutputFiles(newRels) {
  try {
    const s = await api("/api/status?path=" + encodeURIComponent(proj));
    let neu = newRels;
    if (!neu) {
      try {
        const job = await api("/api/job");
        if (job && job.done && job.new_files) neu = job.new_files;
      } catch (_) {}
    }
    renderOutputFiles(s.output_files || [], neu || []);
  } catch (e) {
    const el = $("#files");
    if (el) el.innerHTML = `<p class="dash-note">Couldn't list files: ${esc(e.message)}</p>`;
  }
}

function jobLabel(name) {
  return String(name || "a task").replace(/-/g, " ");
}

function syncJobBusy(name) {
  window.__jobBusy = name || null;
  const sel = ".starts-job, [data-a], [data-g], #arc-go, #cv-go, #pv-build, #pv-rebuild, #s, #serial-export, #h, #d, #r, #fix-rebuild";
  $$(sel).forEach(b => { b.disabled = !!window.__jobBusy; });
  const main = $("#main");
  if (main && window.__jobBusy && !main.querySelector(".job-wait")) {
    const p = document.createElement("p");
    p.className = "job-wait dash-note";
    main.insertBefore(p, main.firstChild);
  }
  $$(".job-wait").forEach(el => {
    if (window.__jobBusy) {
      el.hidden = false;
      el.textContent = "Waiting for the current task (" + jobLabel(window.__jobBusy) + ") to finish.";
    } else {
      el.hidden = true;
    }
  });
}

async function attachRunningJob(opts) {
  const quiet = opts && opts.quiet;
  try {
    const r = await api("/api/job");
    if (!r || !r.job || r.done) {
      if (!window.__jobWatch) syncJobBusy(null);
      return;
    }
    syncJobBusy(r.name || "task");
    if (window.__jobWatch) return;
    if (!quiet) {
      say("Still running" + (r.name ? ": " + r.name : "..."));
      setLogOpen(true);
      if ($("#logtext")) $("#logtext").textContent = r.log || "Running...";
    }
    window.__jobWatch = watchJob(r, log => { const el = $("#logtext"); if (el) el.textContent = log || "Running..."; })
      .then(async done => {
        window.__jobWatch = null;
        if ($("#logtext") && done && (done.log || done.error)) {
          $("#logtext").textContent = done.log || (done.error ? ("Error: " + done.error) : "(no output)");
        }
        if (!quiet) {
          if (done && done.code == 0) say("Finished: " + (done.name || "task"));
          else if (done) say("Finished with problems: " + (done.name || "task") + (done.error ? " — " + done.error : ""), "error");
        }
        syncJobBusy(null);
        await refreshOutputFiles((done && done.new_files) || []);
      })
      .catch(() => { window.__jobWatch = null; syncJobBusy(null); });
  } catch (_) {}
}

async function resumeJobIfRunning() {
  await attachRunningJob({ quiet: false });
}

function openFix(id) {
  if (id === "cover-ratio") return openCoverRatioFix();
  say("This check doesn't have an automatic fix yet.");
}

function setupFixModal() {
  const dlg = $("#fix-modal");
  if (!dlg || dlg.dataset.ready) return;
  dlg.dataset.ready = "1";
  $("#fix-cancel").onclick = () => dlg.close();
}

async function openCoverRatioFix() {
  setupFixModal();
  const dlg = $("#fix-modal");
  const body = $("#fix-body");
  const useBtn = $("#fix-use"), rebuildBtn = $("#fix-rebuild");
  useBtn.hidden = true; rebuildBtn.hidden = true;
  body.innerHTML = "<p>Making a taller cover that matches what KDP wants. The original file is kept.</p>";
  dlg.showModal();
  try {
    const r = await api("/api/cover", { path: proj, action: "fit-kdp" });
    if (!r.ok) throw new Error(r.error || "Could not adjust the cover.");
    body.innerHTML = `<p>Here's a taller version at ${r.width} × ${r.height} px. The original file is unchanged; this new file is <code>${esc(r.rel)}</code>.</p>
      <div class="fix-compare">
        <figure><img src="${fileHref(r.src)}&amp;v=${Date.now()}" alt="Current cover"><figcaption>Current</figcaption></figure>
        <figure><img src="${fileHref(r.rel)}&amp;v=${Date.now()}" alt="Adjusted cover"><figcaption>Adjusted for KDP</figcaption></figure>
      </div>`;
    useBtn.hidden = false;
    useBtn.onclick = async () => {
      try {
        const d = await api("/api/settings?path=" + encodeURIComponent(proj));
        d.cover = r.rel;
        await api("/api/settings", { path: proj, data: d });
        body.innerHTML = `<p>This book now uses <code>${esc(r.rel)}</code>. The previous cover file is still in the folder. Rebuild the EPUB so the new cover is in the file you upload.</p>`;
        useBtn.hidden = true;
        rebuildBtn.hidden = false;
        say("Cover updated. Rebuild the EPUB to include it.");
      } catch (e) { say("Could not update the cover setting: " + e.message, "error"); }
    };
    rebuildBtn.onclick = async () => {
      dlg.close();
      await runAct("build");
      await show("dashboard");
    };
  } catch (e) {
    body.innerHTML = `<p class="status fail">${esc(e.message)}</p>`;
    useBtn.hidden = true;
  }
}


async function copyText(text) {
  const s = String(text || "");
  if (navigator.clipboard && navigator.clipboard.writeText) await navigator.clipboard.writeText(s);
  else throw new Error("clipboard is not available");
}

async function showRrPreview(index, platform, ch) {
  const m = $("#main");
  let r;
  try { r = await api("/api/serial/preview?path=" + encodeURIComponent(proj) + "&platform=" + encodeURIComponent(platform) + "&index=" + index); }
  catch (e) { say("Couldn't build the preview: " + e.message, "error"); return; }
  const site = platform === "royalroad" ? "Royal Road" : "the site";
  const labels = { removed: "Removed", changed: "Changed", warn: "Check" };
  const flags = (r.flags || []).map(f => `<li class="rr-flag rr-${esc(f.level)}"><span class="pill ${f.level === "warn" ? "warn" : "fail"}">${esc(labels[f.level] || f.level)}</span> ${esc(f.text)}${f.count > 1 ? ` <span class="dash-note">(${f.count} places)</span>` : ""}</li>`).join("");
  let theme = localStorage.getItem("rr-theme") === "dark" ? "dark" : "light";
  let phone = localStorage.getItem("rr-phone") === "1";
  m.innerHTML = `<h2>Preview on ${esc(site)}: ${esc(r.title)}</h2>
    <p class="lede">An approximate view of this chapter after ${esc(site)}'s cleaner. It is not the real site: use the site's own Preview before you publish. Nothing is posted.</p>
    <div class="btn-row rr-toolbar">
      <button type="button" class="btn secondary" id="rr-back">Back</button>
      <span class="rr-toggles" role="group" aria-label="Preview view">
        <button type="button" class="btn secondary rr-toggle" id="rr-light" aria-pressed="false">Light theme</button>
        <button type="button" class="btn secondary rr-toggle" id="rr-dark" aria-pressed="false">Dark theme</button>
        <button type="button" class="btn secondary rr-toggle" id="rr-phone" aria-pressed="false">Phone width</button>
      </span>
      <button type="button" class="btn secondary" id="rr-copy">Copy chapter</button>
    </div>
    <div class="card rr-flags"><h3>What ${esc(site)} would change</h3>
      ${flags ? `<ul class="rr-flag-list">${flags}</ul>` : `<p class="dash-note">Nothing found. Everything in this chapter should survive as written.</p>`}
    </div>
    <div class="rr-stage"><iframe id="rr-frame" class="rr-frame" title="Royal Road preview" sandbox=""></iframe></div>
    <div class="card" id="pic-card" hidden>
      <h3>Save a box as a picture</h3>
      <p class="dash-note">For Patreon, social posts or a newsletter. Pictures are saved in your book's <code>output/pictures</code> folder. Nothing is uploaded.</p>
      <div class="pic-opts">
        <label for="pic-bg">Page behind it</label>
        <select id="pic-bg"><option value="dark">Dark</option><option value="light">Light</option><option value="transparent">Transparent</option></select>
        <label for="pic-w">Width</label>
        <select id="pic-w"><option value="1080">1080 px (social post)</option><option value="1600">1600 px (large)</option><option value="720">720 px (small)</option></select>
      </div>
      <ul class="pic-list" id="pic-list"></ul>
      <div id="pic-out" role="status"></div>
    </div>`;
  (async () => {
    try {
      const bl = (await api("/api/blocks?path=" + encodeURIComponent(proj) + "&chapter=" + index)).blocks || [];
      if (!bl.length) return;
      $("#pic-card").hidden = false;
      $("#pic-list").innerHTML = bl.map(b => `<li><span>${esc(b.label)}${b.title ? ": " + esc(b.title) : ""} <span class="dash-note">(${esc(b.group)})</span></span>
        <button type="button" class="btn secondary" data-pic="${b.n}">Save as picture</button></li>`).join("");
      $("#pic-list").querySelectorAll("[data-pic]").forEach(btn => { btn.onclick = async () => {
        try {
          const r = await api("/api/box-png", { path: proj, chapter: index, n: Number(btn.dataset.pic), width: Number($("#pic-w").value), background: $("#pic-bg").value });
          const rel = r.files[0];
          const url = "/file?path=" + encodeURIComponent(proj) + "&rel=" + encodeURIComponent(rel) + "&t=" + T + "&v=" + Date.now();
          $("#pic-out").innerHTML = `<p>Saved <code>${esc(rel)}</code>. <a href="${url}" download>Download it</a>.</p><img class="pic-preview" src="${url}&inline=1" alt="The saved picture of the box">`;
          say("Saved " + rel);
        } catch (e) { say("Couldn't make the picture: " + e.message, "error"); }
      }; });
    } catch (_) { /* no boxes, or an older chapter: the card stays hidden */ }
  })();
  const apply = () => {
    $("#rr-frame").srcdoc = theme === "dark" ? r.dark : r.light;
    $("#rr-frame").classList.toggle("phone", phone);
    $("#rr-light").setAttribute("aria-pressed", String(theme === "light"));
    $("#rr-dark").setAttribute("aria-pressed", String(theme === "dark"));
    $("#rr-phone").setAttribute("aria-pressed", String(phone));
  };
  $("#rr-light").onclick = () => { theme = "light"; localStorage.setItem("rr-theme", theme); apply(); };
  $("#rr-dark").onclick = () => { theme = "dark"; localStorage.setItem("rr-theme", theme); apply(); };
  $("#rr-phone").onclick = () => { phone = !phone; localStorage.setItem("rr-phone", phone ? "1" : "0"); apply(); };
  $("#rr-back").onclick = () => show("serial");
  $("#rr-copy").onclick = async () => {
    try { if (ch) { await copyChapterBody(ch); say("Copied."); } } catch (e) { say("Couldn't copy: " + e.message, "error"); }
  };
  apply();
}

async function copyChapterBody(ch) {
  const html = String(ch.body || "");
  const plain = String(ch.plain || html);
  if (ch.fmt === "html" && navigator.clipboard && window.ClipboardItem && navigator.clipboard.write) {
    try {
      await navigator.clipboard.write([new ClipboardItem({
        "text/html": new Blob([html], { type: "text/html" }),
        "text/plain": new Blob([plain], { type: "text/plain" }),
      })]);
      return;
    } catch (_) { /* fall back to plain text */ }
  }
  await copyText(ch.fmt === "html" ? html : plain);
}

function setLogOpen(open) {
  const dock = $("#logdock");
  dock.classList.toggle("collapsed", !open);
  $("#log-toggle").setAttribute("aria-expanded", open ? "true" : "false");
}

async function runAct(a, opt) {
  syncJobBusy(a);
  say("Running " + a + "...");
  setLogOpen(true);
  $("#logtext").textContent = "Running...";
  const map = { "build-print": ["build", { print: 1 }], "build-author": ["build", { author: 1 }], "review-grok": ["review", { grok: 1 }], "cover-wrap": ["cover", { kind: "wrap" }] };
  const [act, o] = map[a] || [a, {}];
  try {
    const start = await api("/api/run", { path: proj, action: act, options: { ...o, ...(opt || {}) } });
    const r = await watchJob(start, log => { const el = $("#logtext"); if (el) el.textContent = log || "Running..."; });
    const logEl = $("#logtext");
    if (logEl) logEl.textContent = r.log || (r.error ? ("Error: " + r.error) : "(no output)");
    if (r.code == 0) say("Finished: " + a);
    else say("Finished with problems: " + a + (r.error ? " — " + r.error : ""), "error");
    await refreshOutputFiles(r.new_files || []);
  } catch (e) {
    const logEl = $("#logtext");
    if (logEl) logEl.textContent = "Error: " + e.message;
    say("Error: " + e.message, "error");
  } finally {
    syncJobBusy(null);
  }
}

/* Boot */
applyTheme();
$("#theme-toggle").onclick = toggleTheme;
$("#theme-toggle-side").onclick = toggleTheme;
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
  if ((localStorage.getItem("theme") || "system") === "system") applyTheme();
});
$("#nav-toggle").onclick = () => { $("#sidebar").classList.contains("open") ? closeDrawer() : openDrawer(); };
$("#nav-backdrop").onclick = closeDrawer;
$("#log-toggle").onclick = () => setLogOpen($("#logdock").classList.contains("collapsed"));
setupBrowseModal();
$("#quit-app").onclick = quitApp;
window.addEventListener("beforeunload", e => {
  if (!chapterDirty) return;
  e.preventDefault();
  e.returnValue = "";
});
document.addEventListener("pagehide", () => sendHeartbeat(true));
document.addEventListener("pageshow", startHeartbeat);
startHeartbeat();
api("/api/schema").then(s => { SCH = s; }).catch(() => {});
async function checkUpdate() {
  try {
    const u = await api("/api/update");
    if (!u.available || localStorage.getItem("update-dismissed") === u.latest) return;
    const b = $("#update-banner");
    b.innerHTML = `<span><strong>Version ${esc(u.latest)} is ready</strong> (you have ${esc(u.current)}). ${esc(u.how)}</span>
      <button type="button" class="btn ghost" id="update-dismiss" aria-label="Hide this notice">Not now</button>`;
    b.hidden = false;
    $("#update-dismiss").onclick = () => { localStorage.setItem("update-dismissed", u.latest); b.hidden = true; };
  } catch (_) { /* offline or turned off: say nothing */ }
}
setTimeout(checkUpdate, 1500);
(async () => {
  if (proj) { show("dashboard"); return; }
  try {
    const ps = await api("/api/projects");
    show(ps.length ? "library" : "wizard");
  } catch (_) { show("library"); }
})();

// Small, safe Markdown renderer for reports the toolkit writes (headings, tables, lists, bold, code, quotes).
function mdInline(s) {
  let t = esc(s);
  t = t.replace(/`([^`]+)`/g, "<code>$1</code>");
  t = t.replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>");
  t = t.replace(/(^|[^*])\*([^*\n]+)\*(?!\*)/g, "$1<i>$2</i>");
  t = t.replace(/~~([^~]+)~~/g, "<del>$1</del>");
  t = t.replace(/\[([^\]]+)\]\((https?:[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
  return t;
}
function mdToHtml(md) {
  const lines = String(md || "").replace(/\r\n?/g, "\n").split("\n");
  const out = [];
  let i = 0, para = [], list = null;
  const flushP = () => { if (para.length) { out.push("<p>" + para.map(mdInline).join("<br>") + "</p>"); para = []; } };
  const closeL = () => { if (list) { out.push(`</${list}>`); list = null; } };
  const cells = l => l.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map(c => c.trim());
  while (i < lines.length) {
    const l = lines[i];
    if (/^```/.test(l)) {
      flushP(); closeL();
      const buf = []; i++;
      while (i < lines.length && !/^```/.test(lines[i])) buf.push(lines[i++]);
      i++; out.push("<pre><code>" + esc(buf.join("\n")) + "</code></pre>"); continue;
    }
    if (/^\s*\|.*\|\s*$/.test(l) && i + 1 < lines.length && /^\s*\|?\s*:?-{2,}/.test(lines[i + 1])) {
      flushP(); closeL();
      out.push("<table><thead><tr>" + cells(l).map(c => "<th>" + mdInline(c) + "</th>").join("") + "</tr></thead><tbody>");
      i += 2;
      while (i < lines.length && /^\s*\|.*\|\s*$/.test(lines[i])) { out.push("<tr>" + cells(lines[i]).map(c => "<td>" + mdInline(c) + "</td>").join("") + "</tr>"); i++; }
      out.push("</tbody></table>"); continue;
    }
    const h = /^(#{1,6})\s+(.*)$/.exec(l);
    if (h) { flushP(); closeL(); const n = Math.min(6, h[1].length + 1); out.push(`<h${n}>` + mdInline(h[2]) + `</h${n}>`); i++; continue; }
    const ul = /^\s*[-*+]\s+(.*)$/.exec(l), ol = /^\s*\d+[.)]\s+(.*)$/.exec(l);
    if (ul || ol) {
      flushP();
      const want = ul ? "ul" : "ol";
      if (list !== want) { closeL(); out.push(`<${want}>`); list = want; }
      out.push("<li>" + mdInline((ul || ol)[1]) + "</li>"); i++; continue;
    }
    if (/^\s*>\s?/.test(l)) { flushP(); closeL(); out.push("<blockquote>" + mdInline(l.replace(/^\s*>\s?/, "")) + "</blockquote>"); i++; continue; }
    if (/^\s*(---+|\*\*\*+)\s*$/.test(l)) { flushP(); closeL(); out.push("<hr>"); i++; continue; }
    if (!l.trim()) { flushP(); closeL(); i++; continue; }
    para.push(l); i++;
  }
  flushP(); closeL();
  return `<div class="md-view">${out.join("\n")}</div>`;
}
