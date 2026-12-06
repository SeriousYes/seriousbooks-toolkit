const $ = (s, e = document) => e.querySelector(s);
const $$ = (s, e = document) => [...e.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

let proj = localStorage.getItem("proj") || "";
let SCH = {};
let tab = "projects";
let bookTitle = "";

const NAV = [
  { label: "Library", items: [["library", "Library"], ["projects", "Projects"]] },
  { label: "Book", items: [["dashboard", "Dashboard"], ["settings", "Book settings"], ["cover", "Cover"], ["preview", "Preview"], ["chapters", "Chapters"], ["typography", "Typography"], ["actions", "Build & tools"], ["history", "History"], ["serial", "Serial"]] },
  { label: "Account", items: [["master", "Master settings"], ["about", "About"]] },
];
const TABS = NAV.flatMap(g => g.items);
const FREE = new Set(["library", "projects", "master", "about"]);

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

function say(m, kind) {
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

async function show(id, focus) {
  if (id === "profile") id = "master";
  tab = id;
  nav();
  if (focus) { const t = $("nav [aria-selected=true]"); if (t) t.focus(); }
  await refreshBookLabel();
  const m = $("#main");
  if (!FREE.has(id) && !proj) { emptyState(m); return; }
  try { await VIEWS[id](m); }
  catch (e) { m.innerHTML = `<p class="status fail">Error: ${esc(e.message)}</p>`; }
}

/* Form helpers */
function field(id, label, value, opts = {}) {
  const cls = "field" + (opts.area ? " area" : "") + (opts.short ? " short" : "") + (opts.path ? " path" : "") + (opts.check ? " check" : "");
  const lab = `<label for="${id}">${label}</label>`;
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
function fieldSelect(id, label, html) {
  return `<div class="field"><label for="${id}">${label}</label>${html}</div>`;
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
let browseState = { input: null, kind: "directory", listing: null };

async function browseInto(input, kind = "directory") {
  try {
    const r = await api("/api/browse", { kind, start: input.value, title: kind === "file" ? "Choose a file" : "Choose a folder" });
    if (r.path) {
      input.value = r.path;
      input.dispatchEvent(new Event("input", { bubbles: true }));
      input.dispatchEvent(new Event("change", { bubbles: true }));
      return;
    }
    if (r.cancelled) return;
    if (r.fallback) openBrowseModal(input, kind, r.listing);
  } catch (e) { say("Error: " + e.message, "error"); }
}

async function loadListing(path) {
  const kind = browseState.kind;
  browseState.listing = await api("/api/browse/list?path=" + encodeURIComponent(path || "") + "&kind=" + encodeURIComponent(kind));
  renderBrowse();
}

function openBrowseModal(input, kind, listing) {
  browseState = { input, kind, listing: listing || { path: input.value || "", entries: [], home: "", drives: [] } };
  const dlg = $("#browse-modal");
  $("#browse-title").textContent = kind === "file" ? "Choose a file" : "Choose a folder";
  $("#browse-select").hidden = kind === "file";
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
  ul.innerHTML = entries.map(e => `<li><button type="button" data-path="${esc(e.path)}" data-type="${e.type}">${esc(e.name)}${e.type === "dir" ? "/" : ""}</button></li>`).join("");
  $$("button", ul).forEach(b => {
    b.onclick = () => {
      if (b.dataset.type === "dir") loadListing(b.dataset.path);
      else if (browseState.kind === "file") chooseBrowse(b.dataset.path);
    };
  });
}

function chooseBrowse(path) {
  const input = browseState.input;
  if (input) {
    input.value = path;
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
  }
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
  $("#browse-select").onclick = () => chooseBrowse((browseState.listing && browseState.listing.path) || "");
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
function sectionTable(ids, sec, info) {
  const rows = ids.map(sid => {
    const mode = sectionMode(sec, sid);
    const chosen = mode === "off" ? "off" : "on";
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
      </td>
    </tr>`;
  }).join("");
  return `<table class="section-table"><thead><tr><th scope="col">Section</th><th scope="col">Include</th></tr></thead><tbody>${rows}</tbody></table>`;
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

const VIEWS = {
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
      m.innerHTML = `<h2>Library</h2>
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
          <a href="#m-ai">AI usage</a><a href="#m-typo">Typography defaults</a><a href="#m-pages">Reusable pages</a>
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
    m.innerHTML = `<h2>Projects</h2>` +
      (ps.length ? `<ul class="project-list">` + ps.map(p => `<li><button type="button" class="btn primary" data-p="${esc(p.path)}">Open</button> <span><strong>${esc(p.title)}</strong> by ${esc(p.author)}<br><small>${esc(p.path)}</small></span></li>`).join("") + `</ul>` : `<div class="empty-card card"><p>No projects yet. Add an existing folder or create a new one.</p></div>`) +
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
    const pill = (st, label) => `<span class="pill ${st}">${esc(label)}</span>`;
    const serialWarn = (s.serial && s.serial.warnings || []).map(w => tidySerialWarning(w, s.serial)).filter(Boolean);
    m.innerHTML = `<h2>${esc(s.title)}</h2>
      <p class="lede">by ${esc(s.author)}${s.subtitle ? " · " + esc(s.subtitle) : ""}${s.series ? " · " + esc(s.series) : ""}</p>
      <div class="stats">
        <article class="stat card"><p class="stat-label">Words</p><p class="stat-value">${s.word_count.toLocaleString()}</p></article>
        <article class="stat card"><p class="stat-label">Chapters</p><p class="stat-value">${s.chapters.length}</p></article>
        <article class="stat card"><p class="stat-label">Version</p><p class="stat-value">${esc(s.version || "not set")}</p><p class="stat-sub">Build ${s.build}</p></article>
        <article class="stat card"><p class="stat-label">Last build</p><p class="stat-value">${lb ? esc(fmtDay(lb.built)) : "Never"}</p><p class="stat-sub">${lb ? esc(fmtTime(lb.built)) + " · " + esc(lb.file) + (lb.stale ? " · chapters changed" : "") : ""}</p></article>
        <article class="stat card"><p class="stat-label">Check</p><p class="stat-value">${lb && lb.kdp ? pill(lb.kdp.status, lb.kdp.status) : pill("warn", "No build")}</p>
          <p class="stat-sub">${lb && lb.kdp ? `${lb.kdp.errors} errors, ${lb.kdp.warnings} warnings` : ""}</p></article>
      </div>` +
      (lb ? `<div class="status ${lb.kdp.status}"><strong>Last build: ${esc(lb.file)}</strong> (${esc(fmtDate(lb.built))}). KDP check: ${lb.kdp.status.toUpperCase()}, ${lb.kdp.errors} errors, ${lb.kdp.warnings} warnings.${lb.stale ? " Chapters changed since this build." : ""}<ul>${(lb.kdp.messages || []).map(x => "<li>" + esc(x) + "</li>").join("")}</ul></div>` : `<div class="status warn">No build yet.</div>`) +
      `<p>Last backup: ${s.last_backup ? esc(fmtDate(s.last_backup.time) + " (" + s.last_backup.file + ")") : "none"}. Revisions: ${s.revisions.count}${s.revisions.last ? " (latest: " + esc(s.revisions.last.message) + ")" : ""}.</p>` +
      (s.serial && !s.serial.error ? `<div class="card"><h3>Serial</h3>
        <p>Buffer: ${s.serial.buffer_chapters} chapters not live, ${s.serial.releases_left} releases planned, next ${esc(s.serial.next_release ? fmtDate(s.serial.next_release) : "none")}.</p>
        ${serialWarn.length ? `<p>${serialWarn.map(w => "<strong>" + esc(w) + "</strong>").join(" ")}</p>` : ""}</div>` : "");
  },

  async settings(m) {
    const d = await api("/api/settings?path=" + encodeURIComponent(proj));
    SCH = await api("/api/schema");
    let info = {};
    try { info = await api("/api/sections?path=" + encodeURIComponent(proj)); } catch (_) {}
    const cr = d.copyright || {}, ai = d.ai_disclosure || {}, sec = d.sections || {};
    m.innerHTML = `<h2>Book settings</h2>
      <p class="lede">Saving rewrites book.yaml (comments are not kept; a copy is saved as book.yaml.bak).</p>
      <form id="sf">
        <fieldset><legend>Metadata</legend>
          ${field("title", "Title", d.title)}
          ${field("subtitle", "Subtitle", d.subtitle)}
          ${field("author", "Author", d.author)}
          ${field("language", "Language code", d.language || "en", { short: true })}
          ${field("version", "Version", d.version, { short: true, placeholder: "1.0.0" })}
          ${field("description", "Description", d.description, { area: true, rows: 4 })}
        </fieldset>
        <fieldset><legend>Copyright and license</legend>
          ${field("holder", "Copyright holder", cr.holder)}
          ${fieldSelect("license", "License", sel("license", { ...SCH.licenses, custom: "Custom text" }, cr.license || "all-rights-reserved"))}
          ${field("license_text", "Custom license wording", cr.license_text, { area: true, rows: 3 })}
        </fieldset>
        <fieldset><legend>Matter text</legend>
          ${field("dedication", "Dedication", d.dedication, { area: true, rows: 3 })}
          ${field("about_author", "About the author", d.about_author, { area: true, rows: 4 })}
        </fieldset>
        <fieldset><legend>Front and back matter</legend>
          <p class="lede">On includes a section when it has content. Off leaves it out.</p>
          <div class="section-grid">
            <div><h3 class="nav-group" style="margin:0 0 .4rem">Front matter</h3>${sectionTable(FRONT_SECTIONS, sec, info)}</div>
            <div><h3 class="nav-group" style="margin:0 0 .4rem">Back matter</h3>${sectionTable(BACK_SECTIONS, sec, info)}</div>
          </div>
          <div style="margin-top:.8rem"><h3 class="nav-group" style="margin:0 0 .4rem">Author edition</h3>${sectionTable(REF_SECTIONS, sec, info)}</div>
          ${field("order", "Custom order", (d.order || []).join(", "))}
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
        <div class="save-bar"><button class="btn primary" type="submit">Save settings</button></div>
      </form>`;
    $("#sf").onsubmit = async e => {
      e.preventDefault();
      const v = id => $("#" + id).value.trim();
      const o = JSON.parse(JSON.stringify(d));
      for (const k of ["title", "subtitle", "author", "language", "version", "description", "dedication", "about_author"]) {
        if (v(k)) o[k] = v(k); else delete o[k];
      }
      o.copyright = { ...(o.copyright || {}), holder: v("holder") || undefined, license: v("license"), license_text: v("license_text") || undefined };
      Object.keys(o.copyright).forEach(k => o.copyright[k] === undefined && delete o.copyright[k]);
      applySections(o);
      if (v("order")) o.order = v("order").split(",").map(s => s.trim()).filter(Boolean); else delete o.order;
      const vals = n => $$("input[name=" + n + "]:checked").map(x => x.value);
      const aiOut = { ...(o.ai_disclosure || {}), level: v("ai_level") || undefined, uses: vals("ai_uses"), contributions: vals("ai_contrib"), tools: v("ai_tools") ? v("ai_tools").split(",").map(s => s.trim()) : [], note: v("ai_note") || undefined };
      Object.keys(aiOut).forEach(k => (aiOut[k] === undefined || (Array.isArray(aiOut[k]) && !aiOut[k].length)) && delete aiOut[k]);
      if (Object.keys(aiOut).length) o.ai_disclosure = aiOut; else delete o.ai_disclosure;
      try { await api("/api/settings", { path: proj, data: o }); say("Settings saved."); }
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
        <div class="save-bar"><button class="btn primary" type="submit">Save typography</button></div>
      </form>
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
        const r = await api("/api/typography/preview", { path: proj, typography: collect() });
        $("#typrev").srcdoc = r.html; $("#tywarn").textContent = (r.warnings || []).join(" ");
      } catch (e) { $("#tywarn").textContent = "Preview: " + e.message; }
    };
    m.querySelectorAll("input,select").forEach(el => el.addEventListener("change", preview));
    $("#tf").onsubmit = async e => {
      e.preventDefault();
      const data = await api("/api/settings?path=" + encodeURIComponent(proj));
      data.typography = collect();
      try { await api("/api/settings", { path: proj, data }); say("Typography saved."); await preview(); }
      catch (er) { say("Not saved: " + er.message, "error"); }
    };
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
          <div class="btn-row"><button type="button" class="btn primary" id="cv-go">Generate</button></div>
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
        $("#cv-go").disabled = true;
        try {
          const r = await api("/api/cover", {
            path: proj, action: "generate", mode,
            template: $("#cv-preset").value, palette: $("#cv-palette").value, font: $("#cv-font").value,
            art: ($("#cv-bg") && $("#cv-bg").value) || "",
            prompt: ($("#cv-prompt") && $("#cv-prompt").value) || "",
            count: ($("#cv-count") && $("#cv-count").value) || (mode === "grok" ? 3 : 1),
            pages: $("#cv-pages").value
          });
          if (!r.ok) {
            msg.textContent = r.error || "Generation did not finish.";
            if (r.need_key) say("Add your xAI API key to use Grok art.", "error");
            else say(r.error || "Generation failed.", "error");
            return;
          }
          msg.textContent = r.options.length === 1 ? "Cover ready. Use this cover to set it as the book cover (the old file is kept)." : r.options.length + " options ready. Pick one to use; the old cover file is kept.";
          st = r.state || st;
          showOptions(r.options, r.ai_disclosure);
          say("Cover generated.");
        } catch (e) {
          msg.textContent = e.message;
          say(e.message, "error");
        } finally {
          $("#cv-go").disabled = false;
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
        <div class="btn-row"><button type="button" class="btn primary" id="pv-build">Build now</button></div>`;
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
          <button type="button" class="btn secondary" id="pv-rebuild">Build now</button></div>`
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
        ${!st.stale ? `<button type="button" class="btn secondary" id="pv-rebuild">Build now</button>` : ""}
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
    m.innerHTML = `<h2>Chapters</h2>
      <div class="card" style="overflow:auto">
        <table><caption>${s.word_count.toLocaleString()} words total</caption>
        <thead><tr><th scope="col">#</th><th scope="col">File</th><th scope="col">Title</th><th scope="col">Words</th></tr></thead>
        <tbody>${s.chapters.map((c, i) => `<tr><td>${i + 1}</td><td>${esc(c.file)}</td><td>${esc(c.title)}</td><td>${c.words.toLocaleString()}</td></tr>`).join("")}</tbody>
        </table>
      </div>`;
  },

  async actions(m) {
    const A = [["build", "Build EPUB"], ["build-print", "Build EPUB and print PDF"], ["build-author", "Build author edition"],
      ["check", "KDP check with epubcheck"], ["review", "Draft review (local checks)"], ["review-grok", "Draft review with Grok (needs XAI_API_KEY)"],
      ["cover", "Make eBook cover"], ["cover-wrap", "Make paperback wrap cover"], ["social", "Social launch kit"],
      ["serial-schedule", "Serial schedule"], ["serial-export", "Serial exports"], ["backup", "Backup now"], ["snapshot", "Record revision"]];
    m.innerHTML = `<h2>Build and tools</h2>
      <p class="lede">These run the same commands as the command line.</p>
      <div class="card"><div class="btn-row">` + A.map(([id, l]) => `<button type="button" class="btn secondary" data-a="${id}">${l}</button>`).join("") + `</div></div>
      <h3>Files</h3><ul id="files"></ul>`;
    m.querySelectorAll("[data-a]").forEach(b => b.onclick = () => runAct(b.dataset.a));
    setLogOpen(true);
  },

  async history(m) {
    m.innerHTML = `<h2>History</h2>
      <div class="btn-row"><button type="button" class="btn secondary" id="h">Show history</button></div>
      <fieldset><legend>Compare</legend>
        ${field("da", "From revision", "prev", { placeholder: "e.g. r1, prev" })}
        ${field("db", "To", "working", { placeholder: "e.g. r2, working" })}
        <div class="btn-row"><button type="button" class="btn secondary" id="d">Show diff</button></div>
      </fieldset>
      <fieldset><legend>Restore</legend>
        ${field("rr", "Revision", "")}
        ${field("rf", "Only this file", "", { placeholder: "optional" })}
        <div class="btn-row"><button type="button" class="btn danger" id="r">Restore (a safety snapshot is made first)</button></div>
      </fieldset>`;
    $("#h").onclick = () => runAct("history");
    $("#d").onclick = () => runAct("diff", { a: $("#da").value, b: $("#db").value });
    $("#r").onclick = () => {
      if ($("#rr").value && confirm("Restore " + ($("#rf").value || "the whole project") + " to " + $("#rr").value + "? A safety snapshot is taken first."))
        runAct("restore", { rev: $("#rr").value, file: $("#rf").value });
    };
    setLogOpen(true);
  },

  async serial(m) {
    m.innerHTML = `<h2>Serial schedule</h2>
      <div class="btn-row"><button type="button" class="btn primary" id="s">Generate schedule and calendar</button></div>
      <pre id="sp" class="log-panel">Press the button.</pre>
      <p class="lede">The .ics calendar and schedule.md appear in the file list below the log. Nothing is posted anywhere.</p>
      <ul id="files"></ul>`;
    $("#s").onclick = async () => {
      await runAct("serial-schedule");
      try {
        const r = await fetch("/file?path=" + encodeURIComponent(proj) + "&rel=output/serial/schedule.md&t=" + T);
        $("#sp").textContent = await r.text();
      } catch (e) {}
    };
    setLogOpen(true);
  },

  async about(m) {
    m.innerHTML = `<h2>About SeriousBooks Toolkit</h2>
      <div class="card">
        <p>Free, open-source (MIT) EPUB, print and launch toolkit for indie authors. Every feature is free; nothing is locked.</p>
        <h3>Support this project (optional)</h3>
        <p>If it saves you time you can chip in, but you never have to. This project is optional donationware.</p>
        <ul>
          <li>X Money: <a href="https://x.com/i/money/pay/Seriousyes">https://x.com/i/money/pay/Seriousyes</a></li>
          <li>Ko-fi: <a href="https://ko-fi.com/SeriousYes">https://ko-fi.com/SeriousYes</a></li>
        </ul>
        <p>Other ways to help: report bugs, share it with another author, or send a pull request.</p>
      </div>`;
  },
};

function setLogOpen(open) {
  const dock = $("#logdock");
  dock.classList.toggle("collapsed", !open);
  $("#log-toggle").setAttribute("aria-expanded", open ? "true" : "false");
}

async function runAct(a, opt) {
  say("Running " + a + "...");
  setLogOpen(true);
  $("#logtext").textContent = "Running...";
  const map = { "build-print": ["build", { print: 1 }], "build-author": ["build", { author: 1 }], "review-grok": ["review", { grok: 1 }], "cover-wrap": ["cover", { kind: "wrap" }] };
  const [act, o] = map[a] || [a, {}];
  try {
    const r = await api("/api/run", { path: proj, action: act, options: { ...o, ...(opt || {}) } });
    $("#logtext").textContent = r.log || "(no output)";
    say((r.code == 0 ? "Finished: " : "Finished with problems: ") + a);
    const ul = $("#files");
    if (ul) ul.innerHTML = (r.files || []).map(f => `<li><a href="/file?path=${encodeURIComponent(proj)}&rel=${encodeURIComponent(f)}&t=${T}" download>${esc(f)}</a></li>`).join("");
  } catch (e) {
    $("#logtext").textContent = "Error: " + e.message;
    say("Error: " + e.message, "error");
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
api("/api/schema").then(s => { SCH = s; }).catch(() => {});
show(proj ? "dashboard" : "library");
