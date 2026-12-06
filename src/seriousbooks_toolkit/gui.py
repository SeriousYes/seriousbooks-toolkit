"""Local browser GUI (standard library only). Binds 127.0.0.1; every POST needs the per-run token.

The GUI calls the same code as the CLI: actions run `cli.main([...])` in-process and show its output.
"""
from __future__ import annotations

import contextlib
import io
import json
import mimetypes
import secrets
import threading
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import yaml

from . import profile as pr
from .aidisclosure import CONTRIBUTIONS, LEVELS, USES
from .build import DEFAULT_ORDER
from .cli import main as cli_main
from .config import ConfigError, load_config
from .status import project_status

LOCK = threading.Lock()
ACTIONS = {  # action -> (argv builder, writes?)
    "build": lambda p, o: ["build", p] + (["--print"] if o.get("print") else []) + (["--edition", "author"] if o.get("author") else []),
    "check": lambda p, o: ["check", p, "--epubcheck"],
    "review": lambda p, o: ["review", p] + (["--grok"] if o.get("grok") else []),
    "cover": lambda p, o: ["cover", p, "--kind", o.get("kind", "ebook"), "--theme", o.get("theme", "midnight")],
    "social": lambda p, o: ["social", p],
    "serial-schedule": lambda p, o: ["serial", "schedule", p],
    "serial-export": lambda p, o: ["serial", "export", p],
    "backup": lambda p, o: ["backup", p],
    "snapshot": lambda p, o: ["snapshot", p, "-m", o.get("message") or "Manual snapshot (GUI)"],
    "history": lambda p, o: ["history", p],
    "diff": lambda p, o: ["diff", p, o.get("a", "prev"), o.get("b", "working")],
    "restore": lambda p, o: ["restore", p, o["rev"]] + (["--file", o["file"]] if o.get("file") else []),
}


def projects_file() -> Path:
    return pr.config_dir() / "projects.json"


def known_projects() -> list[dict]:
    f = projects_file()
    paths = json.loads(f.read_text()) if f.is_file() else []
    out = []
    for p in paths:
        try:
            b = load_config(Path(p) / "book.yaml")
            out.append({"path": p, "title": b.title, "author": b.author})
        except Exception:  # noqa: BLE001
            out.append({"path": p, "title": Path(p).name, "author": "(config problem)"})
    return out


def remember(path: str) -> None:
    f = projects_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    paths = json.loads(f.read_text()) if f.is_file() else []
    if path not in paths:
        f.write_text(json.dumps(paths + [path], indent=1))


def project_dir(path: str) -> Path:
    p = Path(path).expanduser().resolve()
    if not (p / "book.yaml").is_file():
        raise ConfigError(f"no book.yaml in {p}")
    return p


def run_cli(argv: list[str]) -> dict:
    buf, err = io.StringIO(), io.StringIO()
    with LOCK, contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
        try:
            code = cli_main(argv)
        except SystemExit as e:
            code = int(e.code or 0)
        except Exception as e:  # noqa: BLE001
            err.write(f"error: {e}\n")
            code = 1
    return {"code": code, "log": buf.getvalue() + err.getvalue()}


def schema() -> dict:
    from .typography import BUNDLED, THEMES
    return {"sections": DEFAULT_ORDER, "licenses": {k: v[0] for k, v in pr.LICENSES.items()}, "levels": {k: v[0] for k, v in LEVELS.items()},
            "uses": USES, "contributions": CONTRIBUTIONS, "platforms": {k: v[0] for k, v in pr.PLATFORMS.items()},
            "typography_themes": list(THEMES), "typography_fonts": {k: v["name"] for k, v in BUNDLED.items()}}


def read_settings(p: Path) -> dict:
    return yaml.safe_load((p / "book.yaml").read_text(encoding="utf-8")) or {}


def write_settings(p: Path, data: dict) -> None:
    load_config_check = p / "book.yaml.tmp"
    load_config_check.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    load_config(load_config_check, use_profile=False)          # refuse to save something that will not load
    bak = p / "book.yaml.bak"
    bak.write_bytes((p / "book.yaml").read_bytes())             # comments are lost on save; keep the original
    load_config_check.replace(p / "book.yaml")


def new_handler(token: str, port_getter):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype="application/json", extra=None):
            data = body if isinstance(body, bytes) else (body if isinstance(body, str) else json.dumps(body, default=str)).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith("text") or "json" in ctype else ""))
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def _host_ok(self):
            return self.headers.get("Host", "").split(":")[0] in ("127.0.0.1", "localhost")   # blocks DNS rebinding

        def _handle(self, method):
            if not self._host_ok():
                return self._send(403, {"error": "bad host"})
            u = urllib.parse.urlparse(self.path)
            q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
            try:
                if method == "GET" and u.path == "/":
                    return self._send(200, PAGE.replace("__TOKEN__", token), "text/html")
                if self.headers.get("X-Token") != token and not (method == "GET" and u.path == "/file" and q.get("t") == token):
                    return self._send(403, {"error": "missing or wrong token"})
                body = {}
                if method == "POST":
                    n = int(self.headers.get("Content-Length") or 0)
                    body = json.loads(self.rfile.read(n) or b"{}")
                return self._route(method, u.path, q, body)
            except ConfigError as e:
                return self._send(400, {"error": str(e)})
            except FileExistsError as e:
                return self._send(400, {"error": str(e)})
            except Exception as e:  # noqa: BLE001
                return self._send(500, {"error": f"{type(e).__name__}: {e}"})

        def _route(self, method, path, q, body):
            S = self._send
            if path == "/api/schema":
                return S(200, schema())
            if path == "/api/projects":
                return S(200, known_projects())
            if path == "/api/projects/add" and method == "POST":
                p = project_dir(body["path"])
                remember(str(p))
                return S(200, {"path": str(p)})
            if path == "/api/projects/new" and method == "POST":
                from .init import init_project
                root = init_project(Path(body["path"]).expanduser(), body.get("title") or "My Book", body.get("author") or "Author Name")
                remember(str(root.resolve()))
                return S(200, {"path": str(root.resolve())})
            if path == "/api/profile":
                if method == "POST":
                    pr.save_profile(body)
                return S(200, pr.load_profile())
            if path == "/api/typography/preview":
                from .typography import resolve, preview_document
                book = None
                path_s = (q.get("path") or (body or {}).get("path") or "")
                if path_s:
                    book = load_config(project_dir(path_s) / "book.yaml")
                raw = (body or {}).get("typography")
                if raw is None and book:
                    raw = book.data.get("typography")
                typo = resolve(book, raw if raw is not None else {"theme": "classic"})
                return S(200, {"html": preview_document(typo), "warnings": typo.warnings, "theme": typo.theme})
            p = project_dir(q.get("path") or body.get("path", ""))
            if path == "/api/status":
                return S(200, project_status(load_config(p / "book.yaml")))
            if path == "/api/settings":
                if method == "POST":
                    write_settings(p, body["data"])
                return S(200, read_settings(p))
            if path == "/api/run" and method == "POST":
                act = body.get("action")
                if act not in ACTIONS:
                    return S(400, {"error": f"unknown action {act}"})
                r = run_cli(ACTIONS[act](str(p / "book.yaml"), body.get("options") or {}))
                r["files"] = sorted(str(f.relative_to(p)) for d in ("output", "cover", "backups")
                                    if (p / d).is_dir() for f in (p / d).rglob("*") if f.is_file())[-60:]
                return S(200, r)
            if path == "/file":
                f = (p / q.get("rel", "")).resolve()
                if p not in f.parents or not f.is_file() or any(x.startswith(".") for x in f.relative_to(p).parts):
                    return S(404, {"error": "not found"})
                return S(200, f.read_bytes(), mimetypes.guess_type(f.name)[0] or "application/octet-stream",
                         {"Content-Disposition": f'attachment; filename="{f.name}"'})
            return S(404, {"error": "not found"})

        def do_GET(self):
            self._handle("GET")

        def do_POST(self):
            self._handle("POST")
    return H


def make_server(port: int = 0) -> tuple[ThreadingHTTPServer, str]:
    token = secrets.token_urlsafe(24)
    httpd = ThreadingHTTPServer(("127.0.0.1", port), lambda *a, **k: None)  # replaced below
    httpd.RequestHandlerClass = new_handler(token, lambda: httpd.server_address[1])
    return httpd, token


def serve(port: int = 0, open_browser: bool = True, project: str | None = None) -> None:
    httpd, token = make_server(port)
    url = f"http://127.0.0.1:{httpd.server_address[1]}/"
    if project:
        remember(str(project_dir(project)))
    print(f"SeriousBooks Toolkit GUI running at {url}  (local only; press Ctrl+C to stop)")
    if open_browser:
        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("stopped")


PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SeriousBooks Toolkit</title><style>
body{font:16px/1.5 system-ui,sans-serif;max-width:60rem;margin:0 auto;padding:1rem;color:#111;background:#fff}
:focus-visible{outline:3px solid #0050d0;outline-offset:2px}
nav[role=tablist]{display:flex;flex-wrap:wrap;gap:.25rem;border-bottom:2px solid #444;margin:1rem 0}
nav button{padding:.5rem .8rem;border:2px solid #444;border-bottom:0;background:#eee;font:inherit;cursor:pointer}
nav button[aria-selected=true]{background:#fff;font-weight:700}
label{display:block;margin:.6rem 0 .2rem;font-weight:600}input[type=text],textarea,select{width:100%;padding:.4rem;font:inherit;border:2px solid #444;box-sizing:border-box}
fieldset{margin:1rem 0;border:2px solid #888}button.act{padding:.5rem 1rem;font:inherit;margin:.2rem;border:2px solid #222;background:#f4f4f4;cursor:pointer}
pre{background:#f4f4f4;border:2px solid #888;padding:.6rem;overflow:auto;white-space:pre-wrap;max-height:22rem}
.status{padding:.5rem;border:2px solid;margin:.5rem 0}.pass{border-color:#060}.warn{border-color:#a60}.fail{border-color:#b00}
table{border-collapse:collapse;width:100%}td,th{border:1px solid #666;padding:.3rem;text-align:left}.skip{position:absolute;left:-999px}.skip:focus{left:0;background:#ff0}
</style></head><body><a class="skip" href="#main">Skip to content</a>
<h1>SeriousBooks Toolkit</h1><p id="proj-line">No project selected.</p>
<nav role="tablist" aria-label="Sections"></nav><main id="main" tabindex="-1"></main>
<h2>Output log</h2><div id="log" role="log" aria-live="polite" aria-label="Command output" tabindex="0"><pre id="logtext">Nothing run yet.</pre></div>
<p id="msg" role="status" aria-live="polite"></p>
<script>
const T="__TOKEN__";let proj=localStorage.getItem("proj")||"",SCH={},tab="projects";
const $=(s,e=document)=>e.querySelector(s),esc=s=>String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
async function api(p,body){const o={headers:{"X-Token":T}};if(body){o.method="POST";o.body=JSON.stringify(body);o.headers["Content-Type"]="application/json"}
 const r=await fetch(p,o);const j=await r.json();if(!r.ok)throw new Error(j.error||r.status);return j}
function say(m){$("#msg").textContent=m}
const TABS=[["projects","Projects"],["dashboard","Dashboard"],["settings","Book settings"],["typography","Typography"],["chapters","Chapters"],["actions","Build and tools"],["history","History"],["serial","Serial schedule"],["profile","Author profile"],["about","About"]];
function nav(){const n=$("nav");n.innerHTML="";TABS.forEach(([id,l])=>{const b=document.createElement("button");b.role="tab";b.textContent=l;b.setAttribute("aria-selected",id==tab);b.tabIndex=id==tab?0:-1;
 b.onclick=()=>show(id);b.onkeydown=e=>{const i=TABS.findIndex(t=>t[0]==tab);if(e.key=="ArrowRight")show(TABS[(i+1)%TABS.length][0],1);if(e.key=="ArrowLeft")show(TABS[(i+TABS.length-1)%TABS.length][0],1)};n.append(b)})}
async function show(id,focus){tab=id;nav();if(focus)$("nav [aria-selected=true]").focus();$("#proj-line").textContent=proj?"Project: "+proj:"No project selected.";
 const m=$("#main");if(id!="projects"&&id!="profile"&&!proj){m.innerHTML="<p>Choose a project on the Projects tab first.</p>";return}
 try{await VIEWS[id](m)}catch(e){m.innerHTML='<p class="status fail">Error: '+esc(e.message)+"</p>"}}
const VIEWS={
async projects(m){const ps=await api("/api/projects");m.innerHTML="<h2>Projects</h2>"+(ps.length?"<ul>"+ps.map(p=>`<li><button class="act" data-p="${esc(p.path)}">Open</button> ${esc(p.title)} by ${esc(p.author)} <small>${esc(p.path)}</small></li>`).join("")+"</ul>":"<p>No projects yet.</p>")+
 `<fieldset><legend>Open an existing project folder</legend><label for="ep">Folder path</label><input type="text" id="ep"><button class="act" id="add">Add project</button></fieldset>
 <fieldset><legend>New project</legend><label for="np">Folder path</label><input type="text" id="np"><label for="nt">Title</label><input type="text" id="nt"><label for="na">Author name</label><input type="text" id="na"><button class="act" id="new">Create project</button></fieldset>`;
 m.querySelectorAll("[data-p]").forEach(b=>b.onclick=()=>{proj=b.dataset.p;localStorage.setItem("proj",proj);say("Opened "+proj);show("dashboard")});
 $("#add").onclick=async()=>{try{const r=await api("/api/projects/add",{path:$("#ep").value});proj=r.path;localStorage.setItem("proj",proj);say("Added");show("dashboard")}catch(e){say("Error: "+e.message)}};
 $("#new").onclick=async()=>{try{const r=await api("/api/projects/new",{path:$("#np").value,title:$("#nt").value,author:$("#na").value});proj=r.path;localStorage.setItem("proj",proj);say("Project created");show("settings")}catch(e){say("Error: "+e.message)}}},
async dashboard(m){const s=await api("/api/status?path="+encodeURIComponent(proj));const lb=s.last_build;
 m.innerHTML=`<h2>${esc(s.title)}</h2><p>by ${esc(s.author)}. Version ${esc(s.version||"not set")}, build ${s.build}. ${s.word_count.toLocaleString()} words in ${s.chapters.length} chapters.</p>`+
 (lb?`<div class="status ${lb.kdp.status}"><strong>Last build: ${esc(lb.file)}</strong> (${esc(lb.built)}). KDP check: ${lb.kdp.status.toUpperCase()}, ${lb.kdp.errors} errors, ${lb.kdp.warnings} warnings.${lb.stale?" Chapters changed since this build.":""}<ul>${lb.kdp.messages.map(x=>"<li>"+esc(x)+"</li>").join("")}</ul></div>`:'<div class="status warn">No build yet.</div>')+
 `<p>Last backup: ${s.last_backup?esc(s.last_backup.time+" ("+s.last_backup.file+")"):"none"}. Revisions: ${s.revisions.count}${s.revisions.last?" (latest: "+esc(s.revisions.last.message)+")":""}.</p>`+
 (s.serial&&!s.serial.error?`<p>Serial buffer: ${s.serial.buffer_chapters} chapters not live, ${s.serial.releases_left} releases planned, next ${esc(s.serial.next_release||"none")}. ${s.serial.warnings.map(w=>"<strong>WARNING: "+esc(w)+"</strong>").join(" ")}</p>`:"")},
async settings(m){const d=await api("/api/settings?path="+encodeURIComponent(proj));SCH=await api("/api/schema");const cr=d.copyright||{},ai=d.ai_disclosure||{},sec=d.sections||{};
 const sel=(id,opts,v)=>`<select id="${id}">`+Object.entries(opts).map(([k,l])=>`<option value="${esc(k)}"${k==v?" selected":""}>${esc(l)}</option>`).join("")+"</select>";
 const chk=(name,opts,vals)=>Object.entries(opts).map(([k,l])=>`<label><input type="checkbox" name="${name}" value="${k}"${(vals||[]).includes(k)?" checked":""}> ${esc(l)}</label>`).join("");
 const f=(id,l,v,ta)=>`<label for="${id}">${l}</label>`+(ta?`<textarea id="${id}" rows="3">${esc(v||"")}</textarea>`:`<input type="text" id="${id}" value="${esc(v||"")}">`);
 m.innerHTML=`<h2>Book settings</h2><p>Saving rewrites book.yaml (comments are not kept; a copy is saved as book.yaml.bak).</p><form id="sf">
 <fieldset><legend>Metadata</legend>${f("title","Title",d.title)}${f("subtitle","Subtitle",d.subtitle)}${f("author","Author (pen name on the book)",d.author)}${f("language","Language code",d.language||"en")}${f("version","Version (e.g. 1.0.0)",d.version)}${f("description","Description",d.description,1)}</fieldset>
 <fieldset><legend>Copyright and license</legend>${f("holder","Copyright holder",cr.holder)}<label for="license">License</label>${sel("license",{...SCH.licenses,custom:"Custom text"},cr.license||"all-rights-reserved")}${f("license_text","Custom license wording (only for Custom)",cr.license_text)}</fieldset>
 <fieldset><legend>Matter text</legend>${f("dedication","Dedication",d.dedication,1)}${f("about_author","About the author",d.about_author,1)}</fieldset>
 <fieldset><legend>Sections: automatic, on or off</legend>${SCH.sections.filter(s=>!["chapters","cover"].includes(s)).map(s=>`<label for="sec_${s}">${esc(s.replace(/_/g," "))}</label><select id="sec_${s}"><option value="">Automatic</option><option value="true"${sec[s]===true?" selected":""}>On</option><option value="false"${sec[s]===false?" selected":""}>Off</option></select>`).join("")}
 ${f("order","Custom order (comma-separated section ids, blank = default)",(d.order||[]).join(", "))}<p><small>Valid ids: ${SCH.sections.join(", ")}</small></p></fieldset>
 <fieldset><legend>AI usage page</legend><label for="ai_level">Text authorship</label>${sel("ai_level",{"":"(not set)",...SCH.levels},ai.level||"")}
 <fieldset><legend>AI was used for</legend>${chk("ai_uses",SCH.uses,ai.uses)}</fieldset><fieldset><legend>My own contributions</legend>${chk("ai_contrib",SCH.contributions,ai.contributions)}</fieldset>
 ${f("ai_tools","Tools named (comma-separated)",(ai.tools||[]).join(", "))}${f("ai_note","Note",ai.note,1)}<p>Turn the page on or off with the "ai usage" section selector above (ai_disclosure).</p></fieldset>
 <button class="act" type="submit">Save settings</button></form>`;
 $("#sf").onsubmit=async e=>{e.preventDefault();const v=id=>$("#"+id).value.trim(),o=JSON.parse(JSON.stringify(d));
  for(const k of ["title","subtitle","author","language","version","description","dedication","about_author"]){if(v(k))o[k]=v(k);else delete o[k]}
  o.copyright={...(o.copyright||{}),holder:v("holder")||undefined,license:v("license"),license_text:v("license_text")||undefined};Object.keys(o.copyright).forEach(k=>o.copyright[k]===undefined&&delete o.copyright[k]);
  o.sections={...(o.sections||{})};SCH.sections.forEach(s=>{const x=$("#sec_"+s);if(!x)return;if(x.value==="")delete o.sections[s];else o.sections[s]=x.value==="true"});
  if(v("order"))o.order=v("order").split(",").map(s=>s.trim()).filter(Boolean);else delete o.order;
  const vals=n=>[...document.querySelectorAll(`input[name=${n}]:checked`)].map(x=>x.value);
  const ai={...(o.ai_disclosure||{}),level:v("ai_level")||undefined,uses:vals("ai_uses"),contributions:vals("ai_contrib"),tools:v("ai_tools")?v("ai_tools").split(",").map(s=>s.trim()):[],note:v("ai_note")||undefined};
  Object.keys(ai).forEach(k=>(ai[k]===undefined||(Array.isArray(ai[k])&&!ai[k].length))&&delete ai[k]);if(Object.keys(ai).length)o.ai_disclosure=ai;else delete o.ai_disclosure;
  try{await api("/api/settings",{path:proj,data:o});say("Settings saved.")}catch(er){say("Not saved: "+er.message)}}},
async typography(m){const d=await api("/api/settings?path="+encodeURIComponent(proj));SCH=await api("/api/schema");const ty=d.typography||{theme:"classic"};
 const themes=SCH.typography_themes||[],fonts=SCH.typography_fonts||{};
 const ch=ty.chapter||{};
 const opt=(obj,cur)=>Object.entries(obj).map(([k,l])=>`<option value="${esc(k)}"${k==cur?" selected":""}>${esc(l)}</option>`).join("");
 const fontOpts=Object.entries(fonts).map(([k,l])=>`<option value="${esc(k)}"${k==(ty.body_font||"")||l==(ty.body_font||"")?" selected":""}>${esc(l)}</option>`).join("");
 const fopt=(cur)=>Object.entries(fonts).map(([k,l])=>`<option value="${esc(k)}"${k==cur||l==cur?" selected":""}>${esc(l)}</option>`).join("");
 m.innerHTML=`<h2>Typography</h2>
<p>Themes and fonts for the EPUB and print PDF. EPUB keeps relative units; with “respect reader settings” on (the default), body size and line height are left to the reader, as KDP asks.</p>
<p>Bundled fonts are SIL Open Font License. If you add your own .ttf or .otf files, confirm you may embed them and keep their license with the book.</p>
<form id="tf">
<label for="ty_theme">Theme</label>
<select id="ty_theme">`+themes.map(n=>`<option value="${esc(n)}"${n==(ty.theme||"classic")?" selected":""}>${esc(n)}</option>`).join("")+`</select>
<label for="ty_body">Body font</label><select id="ty_body"><option value="">(theme default)</option>`+fopt(ty.body_font||"")+`</select>
<label for="ty_head">Heading font</label><select id="ty_head"><option value="">(same as body)</option>`+fopt(ty.heading_font||"")+`</select>
<label for="ty_chf">Chapter-title font</label><select id="ty_chf"><option value="">(same as heading)</option>`+fopt(ty.chapter_font||"")+`</select>
<label for="ty_size">EPUB body size (relative, e.g. 1em)</label><input type="text" id="ty_size" value="${esc(ty.size||"")}">
<label for="ty_pt">Print body size (pt)</label><input type="text" id="ty_pt" value="${esc(ty.print_size||"")}">
<label for="ty_lh">Line height (unitless or em)</label><input type="text" id="ty_lh" value="${esc(ty.line_height||"")}">
<label for="ty_para">Paragraphs</label><select id="ty_para"><option value="indent"${(ty.paragraph||"indent")=="indent"?" selected":""}>First-line indent</option><option value="block"${ty.paragraph=="block"?" selected":""}>Block, no indent</option></select>
<label for="ty_ind">Indent (em)</label><input type="text" id="ty_ind" value="${esc(ty.indent||"")}">
<label for="ty_align">Alignment</label><select id="ty_align"><option value="justify"${(ty.align||"justify")=="justify"?" selected":""}>Justified</option><option value="left"${ty.align=="left"?" selected":""}>Left</option></select>
<label><input type="checkbox" id="ty_hyph"${ty.hyphenate!==false?" checked":""}> Hyphenation</label>
<label><input type="checkbox" id="ty_rr"${ty.respect_reader!==false?" checked":""}> Respect reader settings in the EPUB (recommended)</label>
<label><input type="checkbox" id="ty_fni"${ty.first_no_indent!==false?" checked":""}> No indent on the first paragraph of a chapter</label>
<label for="ty_num">Chapter number style</label><select id="ty_num">`+[["none","None"],["numeral","Chapter 1"],["word","Chapter One"],["roman","Chapter I"]].map(([k,l])=>`<option value="${k}"${k==(ch.number||"none")?" selected":""}>${l}</option>`).join("")+`</select>
<label><input type="checkbox" id="ty_title"${ch.show_title!==false?" checked":""}> Show the chapter title</label>
<label for="ty_orn">Chapter ornament</label><input type="text" id="ty_orn" value="${esc(ch.ornament||"")}">
<label for="ty_sink">Chapter heading sink (em)</label><input type="text" id="ty_sink" value="${esc(ch.sink||"")}">
<label><input type="checkbox" id="ty_dc"${ty.drop_cap?" checked":""}> Drop cap on the first paragraph</label>
<label><input type="checkbox" id="ty_sc"${ty.first_line_small_caps?" checked":""}> Small caps on the first line</label>
<label for="ty_sb">Scene break</label><input type="text" id="ty_sb" value="${esc(ty.scene_break||"")}" placeholder="* * * or blank">
<button class="act" type="submit">Save typography</button></form>
<h3>Preview</h3>
<p id="tywarn" role="status"></p>
<iframe id="typrev" title="Typography preview" sandbox="allow-same-origin" style="width:100%;height:28rem;border:1px solid #666;background:#fff"></iframe>`;
 const g=id=>$("#"+id);
 const collect=()=>{const o={theme:g("ty_theme").value}; const set=(k,id)=>{const v=g(id).value.trim(); if(v)o[k]=v};
  set("body_font","ty_body");set("heading_font","ty_head");set("chapter_font","ty_chf");set("size","ty_size");
  if(g("ty_pt").value.trim())o.print_size=Number(g("ty_pt").value); if(g("ty_lh").value.trim())o.line_height=Number(g("ty_lh").value)||g("ty_lh").value;
  o.paragraph=g("ty_para").value; set("indent","ty_ind"); o.align=g("ty_align").value;
  o.hyphenate=g("ty_hyph").checked; o.respect_reader=g("ty_rr").checked; o.first_no_indent=g("ty_fni").checked;
  o.chapter={number:g("ty_num").value,show_title:g("ty_title").checked,ornament:g("ty_orn").value,sink:g("ty_sink").value};
  o.drop_cap=g("ty_dc").checked; o.first_line_small_caps=g("ty_sc").checked; set("scene_break","ty_sb");
  return o};
 const preview=async()=>{try{const r=await api("/api/typography/preview",{path:proj,typography:collect()});
  const fr=$("#typrev"); fr.srcdoc=r.html; $("#tywarn").textContent=(r.warnings||[]).join(" ");}catch(e){$("#tywarn").textContent="Preview: "+e.message}};
 m.querySelectorAll("input,select").forEach(el=>el.addEventListener("change",preview));
 $("#tf").onsubmit=async e=>{e.preventDefault(); const data=await api("/api/settings?path="+encodeURIComponent(proj));
  data.typography=collect(); try{await api("/api/settings",{path:proj,data}); say("Typography saved."); await preview()}catch(er){say("Not saved: "+er.message)}};
 preview()},
async chapters(m){const s=await api("/api/status?path="+encodeURIComponent(proj));m.innerHTML=`<h2>Chapters</h2><table><caption>${s.word_count.toLocaleString()} words total</caption><thead><tr><th scope="col">#</th><th scope="col">File</th><th scope="col">Title</th><th scope="col">Words</th></tr></thead><tbody>`+
 s.chapters.map((c,i)=>`<tr><td>${i+1}</td><td>${esc(c.file)}</td><td>${esc(c.title)}</td><td>${c.words.toLocaleString()}</td></tr>`).join("")+"</tbody></table>"},
async actions(m){const A=[["build","Build EPUB"],["build-print","Build EPUB and print PDF"],["build-author","Build author edition"],["check","KDP check with epubcheck"],["review","Draft review (local checks)"],["review-grok","Draft review with Grok (needs XAI_API_KEY)"],["cover","Make eBook cover"],["cover-wrap","Make paperback wrap cover"],["social","Social launch kit"],["serial-schedule","Serial schedule"],["serial-export","Serial exports"],["backup","Backup now"],["snapshot","Record revision"]];
 m.innerHTML="<h2>Build and tools</h2><p>These run the same commands as the command line.</p>"+A.map(([id,l])=>`<button class="act" data-a="${id}">${l}</button>`).join("")+'<h3>Files</h3><ul id="files"></ul>';
 m.querySelectorAll("[data-a]").forEach(b=>b.onclick=()=>runAct(b.dataset.a))},
async history(m){m.innerHTML=`<h2>History</h2><button class="act" id="h">Show history</button><fieldset><legend>Compare</legend><label for="da">From revision (e.g. r1, prev)</label><input type="text" id="da" value="prev"><label for="db">To (e.g. r2, working)</label><input type="text" id="db" value="working"><button class="act" id="d">Show diff</button></fieldset>
 <fieldset><legend>Restore</legend><label for="rr">Revision</label><input type="text" id="rr"><label for="rf">Only this file (optional)</label><input type="text" id="rf"><button class="act" id="r">Restore (a safety snapshot is made first)</button></fieldset>`;
 $("#h").onclick=()=>runAct("history");$("#d").onclick=()=>runAct("diff",{a:$("#da").value,b:$("#db").value});
 $("#r").onclick=()=>{if($("#rr").value&&confirm("Restore "+($("#rf").value||"the whole project")+" to "+$("#rr").value+"? A safety snapshot is taken first."))runAct("restore",{rev:$("#rr").value,file:$("#rf").value})}},
async serial(m){m.innerHTML='<h2>Serial schedule</h2><button class="act" id="s">Generate schedule and calendar</button><pre id="sp">Press the button.</pre><p>The .ics calendar and schedule.md appear in the file list below the log. Nothing is posted anywhere.</p><ul id="files"></ul>';
 $("#s").onclick=async()=>{await runAct("serial-schedule");try{const r=await fetch("/file?path="+encodeURIComponent(proj)+"&rel=output/serial/schedule.md&t="+T);$("#sp").textContent=await r.text()}catch(e){}}},
async about(m){m.innerHTML=`<h2>About SeriousBooks Toolkit</h2><p>Free, open-source (MIT) EPUB, print and launch toolkit for indie authors. Every feature is free; nothing is locked.</p>
 <h3>Support this project (optional)</h3><p>If it saves you time you can chip in, but you never have to. This project is optional donationware.</p><ul>
 <li>X Money: <a href="https://x.com/i/money/pay/Seriousyes">https://x.com/i/money/pay/Seriousyes</a></li><li>Ko-fi: <a href="https://ko-fi.com/SeriousYes">https://ko-fi.com/SeriousYes</a></li></ul>
 <p>Other ways to help: report bugs, share it with another author, or send a pull request.</p>`},
async profile(m){const p=await api("/api/profile");SCH=await api("/api/schema");const f=(id,l,v)=>`<label for="${id}">${l}</label><input type="text" id="${id}" value="${esc(v||"")}">`;
 m.innerHTML=`<h2>Author profile</h2><p>Saved in your user config folder and inherited by new books.</p><form id="pf">${f("legal","Legal author name",p.legal_name)}${f("pen","Pen name",p.pen_name)}<label for="plic">Default license</label><select id="plic">`+
 Object.entries({...SCH.licenses,custom:"Custom text"}).map(([k,l])=>`<option value="${k}"${k==(p.license||"all-rights-reserved")?" selected":""}>${esc(l)}</option>`).join("")+`</select>${f("web","Website",p.website)}${f("news","Newsletter URL",p.newsletter)}<fieldset><legend>Social links (handle or URL)</legend>`+
 Object.entries(SCH.platforms).map(([k,l])=>f("soc_"+k,l,(p.social||{})[k])).join("")+`</fieldset><button class="act" type="submit">Save profile</button></form>`;
 $("#pf").onsubmit=async e=>{e.preventDefault();const v=id=>$("#"+id).value.trim(),o={...p,legal_name:v("legal"),pen_name:v("pen"),license:v("plic"),website:v("web"),newsletter:v("news"),social:{}};
  Object.keys(SCH.platforms).forEach(k=>{if(v("soc_"+k))o.social[k]=v("soc_"+k)});Object.keys(o).forEach(k=>o[k]===""&&delete o[k]);try{await api("/api/profile",o);say("Profile saved.")}catch(er){say("Not saved: "+er.message)}}}};
async function runAct(a,opt){say("Running "+a+"...");$("#logtext").textContent="Running...";
 const map={"build-print":["build",{print:1}],"build-author":["build",{author:1}],"review-grok":["review",{grok:1}],"cover-wrap":["cover",{kind:"wrap"}]};const [act,o]=map[a]||[a,{}];
 try{const r=await api("/api/run",{path:proj,action:act,options:{...o,...(opt||{})}});$("#logtext").textContent=r.log||"(no output)";say((r.code==0?"Finished: ":"Finished with problems: ")+a);
  const ul=$("#files");if(ul)ul.innerHTML=r.files.map(f=>`<li><a href="/file?path=${encodeURIComponent(proj)}&rel=${encodeURIComponent(f)}&t=${T}" download>${esc(f)}</a></li>`).join("")}
 catch(e){$("#logtext").textContent="Error: "+e.message;say("Error: "+e.message)}}
show(proj?"dashboard":"projects");
</script></body></html>"""
