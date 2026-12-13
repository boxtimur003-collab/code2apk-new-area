#!/usr/bin/env python3
"""Code2APK Desktop: upload a project to GitHub or build an APK through GitHub Actions."""
import base64, json, os, queue, re, shutil, sys, threading, time
import urllib.error, urllib.request, zipfile
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

API = os.environ.get("C2A_API", "https://api.github.com")
APP = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~/.config"), "Code2APK")
os.makedirs(APP, exist_ok=True)
CFG, TOK = os.path.join(APP, "config.json"), os.path.join(APP, "token.bin")
SKIP = {".git", "node_modules", ".gradle", "__MACOSX"}
SECRET = re.compile(r"ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|gho_[A-Za-z0-9]{30,}|-----BEGIN [A-Z ]*PRIVATE KEY-----")
WF = ".github/workflows/build-apk.yml"
MAX_FILE, INLINE = 20 * 1024 * 1024, 2 * 1024 * 1024
BG, PANEL, LINE, ACC, FG, MUTED = "#0B0618", "#17102E", "#2B2252", "#7C3AED", "#FFFFFF", "#9A93B8"


def junk(n):
    return n in (".DS_Store", "Thumbs.db", "desktop.ini") or n.endswith("~") or n.endswith(".swp")


def mode_of(p):
    n = p.rsplit("/", 1)[-1]
    return "100755" if n in ("gradlew", "mvnw") or n.endswith(".sh") else "100644"


def as_text(b):
    if b"\0" in b:
        return None
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return None


def norm_slug(s, login=""):
    s = s.strip().rstrip("/")
    m = re.match(r"^(?:https?://)?(?:www\.)?github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?$", s)
    if m:
        return f"{m.group(1)}/{m.group(2)}"
    if re.fullmatch(r"[\w.-]+/[\w.-]+", s):
        return s[:-4] if s.endswith(".git") else s
    if login and re.fullmatch(r"[\w.-]+", s):
        return f"{login}/{s[:-4] if s.endswith('.git') else s}"
    return None


# ───────── токен: Windows DPAPI (шифруется под текущего пользователя Windows) ─────────
def _dpapi(data, protect):
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    buf = ctypes.create_string_buffer(data, len(data))
    inb, out = BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), BLOB()
    f = ctypes.windll.crypt32.CryptProtectData if protect else ctypes.windll.crypt32.CryptUnprotectData
    if not f(ctypes.byref(inb), None, None, None, None, 0, ctypes.byref(out)):
        raise OSError("DPAPI failed")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.cast(out.pbData, ctypes.c_void_p))


def save_token(t):
    if not t:
        return os.path.exists(TOK) and os.remove(TOK)
    raw = t.encode()
    with open(TOK, "wb") as f:
        f.write(_dpapi(raw, True) if os.name == "nt" else base64.b64encode(raw))
    if os.name != "nt":
        os.chmod(TOK, 0o600)


def load_token():
    try:
        raw = open(TOK, "rb").read()
        return (_dpapi(raw, False) if os.name == "nt" else base64.b64decode(raw)).decode()
    except Exception:
        return ""


def load_cfg():
    try:
        return json.load(open(CFG, encoding="utf-8"))
    except Exception:
        return {}


# ───────── работа с файлами ─────────
def stage_from(path):
    tmp = os.path.join(APP, "stage")
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    if os.path.isdir(path):
        for root, dirs, fs in os.walk(path):
            dirs[:] = [d for d in dirs if d not in SKIP and not junk(d)]
            for f in fs:
                if junk(f):
                    continue
                src = os.path.join(root, f)
                dst = os.path.join(tmp, os.path.relpath(src, path))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(src, dst)
        name = os.path.basename(path.rstrip("/\\")) or "Project"
    else:
        base = os.path.realpath(tmp) + os.sep
        with zipfile.ZipFile(path) as z:
            for i in z.infolist():
                parts = i.filename.replace("\\", "/").split("/")
                if i.is_dir() or any(p in SKIP for p in parts) or junk(parts[-1]):
                    continue
                dst = os.path.realpath(os.path.join(tmp, *parts))
                if not dst.startswith(base):
                    raise RuntimeError("Bad path in ZIP")
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                with z.open(i) as s, open(dst, "wb") as o:
                    shutil.copyfileobj(s, o)
        name = os.path.splitext(os.path.basename(path))[0]
        kids = os.listdir(tmp)
        if len(kids) == 1 and os.path.isdir(os.path.join(tmp, kids[0])):
            tmp2 = tmp + "_x"
            shutil.move(os.path.join(tmp, kids[0]), tmp2)
            shutil.rmtree(tmp)
            shutil.move(tmp2, tmp)
    files = {}
    for root, _, fs in os.walk(tmp):
        for f in fs:
            full = os.path.join(root, f)
            files[os.path.relpath(full, tmp).replace(os.sep, "/")] = full
    if not files:
        raise RuntimeError("No files found")
    return name, files


def builder_items():
    base = getattr(sys, "_MEIPASS", None)
    root = os.path.join(base, "builder") if base else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "shared", "builder")
    out = {}
    for r, _, fs in os.walk(root):
        for f in fs:
            full = os.path.join(r, f)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            rel = {"github": ".github", "c2a": ".c2a"}.get(rel.split("/", 1)[0], rel.split("/", 1)[0]) + "/" + rel.split("/", 1)[1]
            out[rel] = full
    return out


# ───────── GitHub ─────────
class GH:
    def __init__(self, tok):
        self.tok = tok

    def req(self, m, url, body=None):
        data = json.dumps(body).encode() if body is not None else None
        for attempt in range(6):
            h = {"Authorization": "Bearer " + self.tok, "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "Code2APK"}
            if data:
                h["Content-Type"] = "application/json"
            try:
                with urllib.request.urlopen(urllib.request.Request(url, data=data, method=m, headers=h), timeout=120) as r:
                    t = r.read().decode()
                    return r.status, (json.loads(t) if t else {})
            except urllib.error.HTTPError as e:
                t = e.read().decode(errors="replace")
                try:
                    j = json.loads(t)
                except ValueError:
                    j = {"message": t}
                limited = e.code == 429 or (e.code == 403 and "rate limit" in t.lower())
                if (limited or 500 <= e.code <= 503) and attempt < 5:
                    time.sleep(int(e.headers.get("Retry-After") or (30 if limited else 3)))
                    continue
                return e.code, j
        return 0, {}

    def user(self):
        c, r = self.req("GET", f"{API}/user")
        if c != 200:
            raise RuntimeError(f"GitHub rejected the token ({c})")
        return r["login"]

    def repos(self):
        out = []
        for pg in (1, 2, 3):
            c, r = self.req("GET", f"{API}/user/repos?per_page=100&page={pg}&sort=pushed")
            if c != 200:
                raise RuntimeError(f"Cannot load repositories ({c})")
            out += [(x["full_name"], x["private"]) for x in r]
            if len(r) < 100:
                break
        return out

    def create_repo(self, name, private, desc):
        c, r = self.req("POST", f"{API}/user/repos", {"name": name, "private": private, "description": desc})
        if c != 201:
            raise RuntimeError(f"Cannot create repository ({c}): {r.get('message')}")
        return r["full_name"]

    def last_commit(self, slug):
        c, r = self.req("GET", f"{API}/repos/{slug}/commits?per_page=1")
        if c == 409 or (c == 200 and not r):
            return "Empty repository"
        if c != 200:
            return "Repository not found" if c == 404 else ""
        m = r[0]["commit"]
        return "Last commit: " + m["message"].splitlines()[0] + " · " + m["committer"]["date"][:10]

    def push(self, slug, items, msg, clean, log, prog):
        """items: {path: (size, reader)}. Заливает ровно эти файлы (clean=True — остальное удаляется)."""
        base = f"{API}/repos/{slug}"
        log("Connecting to GitHub…")
        c, r = self.req("GET", base)
        if c == 401:
            raise RuntimeError("GitHub rejected the token (401). Check Settings.")
        if c == 404:
            raise RuntimeError(f"Repository {slug} not found. Create it first.")
        if c != 200:
            raise RuntimeError(f"GitHub error {c}")
        branch = r["default_branch"]
        c, r = self.req("GET", f"{base}/git/ref/heads/{branch}")
        if c == 200:
            parent = r["object"]["sha"]
            c, r = self.req("GET", f"{base}/git/commits/{parent}")
            if c != 200:
                raise RuntimeError("Cannot read repository")
            tree = None if clean else r["tree"]["sha"]
        else:  # пустой репозиторий: первый коммит нужен, чтобы заработал Git API (в итоговое дерево он не попадает)
            c, r = self.req("PUT", f"{base}/contents/.gitkeep", {"message": "Initial commit", "content": base64.b64encode(b"c2a\n").decode()})
            if c not in (200, 201):
                raise RuntimeError(f"Cannot initialise empty repository ({c})")
            parent, tree = r["commit"]["sha"], None
        batch, size = [], 0

        def flush():
            nonlocal tree, batch, size
            if not batch:
                return
            body = {"tree": batch}
            if tree:
                body["base_tree"] = tree
            c, r = self.req("POST", f"{base}/git/trees", body)
            if c != 201:
                raise RuntimeError(f"Cannot create tree ({c}): {r.get('message')}")
            tree, batch, size = r["sha"], [], 0

        for n, (path, (sz, read)) in enumerate(items.items(), 1):
            if sz > MAX_FILE:
                raise RuntimeError(f"File is larger than 20 MB: {path}")
            b = read()
            t = as_text(b) if 0 < len(b) <= INLINE else None
            e = {"path": path, "mode": mode_of(path), "type": "blob"}
            if t is not None:
                if self.tok in t or SECRET.search(t):
                    raise RuntimeError(f"A token/secret key was found in {path}. Upload stopped.")
                e["content"] = t
                size += len(t)
            else:
                c, r = self.req("POST", f"{base}/git/blobs", {"content": base64.b64encode(b).decode(), "encoding": "base64"})
                if c != 201:
                    raise RuntimeError(f"Upload failed for {path} ({c})")
                e["sha"] = r["sha"]
            batch.append(e)
            if size >= 2_500_000 or len(batch) >= 300:
                flush()
            prog(0.9 * n / len(items))
            log(f"Uploading files… {n}/{len(items)}", replace=True)
        flush()
        if not tree:
            raise RuntimeError("Nothing to upload")
        c, r = self.req("POST", f"{base}/git/commits", {"message": msg, "tree": tree, "parents": [parent]})
        if c != 201:
            raise RuntimeError(f"Cannot create commit ({c}): {r.get('message')}")
        sha = r["sha"]
        c, r = self.req("PATCH", f"{base}/git/refs/heads/{branch}", {"sha": sha})
        if c != 200:
            hint = " The token needs the 'workflow' permission." if "workflow" in str(r).lower() else ""
            raise RuntimeError(f"Cannot update branch ({c}).{hint} {r.get('message', '')}")
        prog(1.0)
        return branch, sha

    def download(self, url, out):
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        rq = urllib.request.Request(url, headers={"Authorization": "Bearer " + self.tok, "Accept": "application/octet-stream", "User-Agent": "Code2APK"})
        try:
            resp = urllib.request.build_opener(NoRedirect).open(rq, timeout=120)
        except urllib.error.HTTPError as e:
            if e.code not in (301, 302, 303, 307, 308):
                raise
            resp = urllib.request.urlopen(urllib.request.Request(e.headers["Location"], headers={"User-Agent": "Code2APK"}), timeout=300)
        with resp, open(out, "wb") as f:
            shutil.copyfileobj(resp, f)

    def build(self, slug, branch, sha, out, log, prog):
        base = f"{API}/repos/{slug}"
        log("Starting build in GitHub Actions…")
        for _ in range(8):
            c, _r = self.req("POST", f"{base}/actions/workflows/build-apk.yml/dispatches", {"ref": branch})
            if c == 204:
                break
            time.sleep(5)
        else:
            raise RuntimeError(f"Cannot start the build ({c}). Enable Actions in the repository; the token needs 'workflow'.")
        rid, url = None, ""
        for _ in range(30):
            time.sleep(4)
            c, r = self.req("GET", f"{base}/actions/runs?head_sha={sha}&event=workflow_dispatch&per_page=10")
            runs = [x for x in r.get("workflow_runs", []) if x.get("path") == WF] if c == 200 else []
            if runs:
                x = max(runs, key=lambda y: y["created_at"])
                rid, url = x["id"], x["html_url"]
                break
        if not rid:
            raise RuntimeError("Build run not found. Check the Actions tab.")
        for _ in range(600):
            time.sleep(4)
            c, r = self.req("GET", f"{base}/actions/runs/{rid}/jobs")
            if c != 200 or not r.get("jobs"):
                continue
            j = r["jobs"][0]
            st = j.get("steps", [])
            done = sum(1 for s in st if s["status"] == "completed")
            cur = next((s["name"] for s in st if s["status"] == "in_progress"), "waiting…")
            prog(0.4 + 0.58 * done / max(1, len(st)))
            log(f"[{done}/{len(st)}] {cur}", replace=True)
            if j["status"] == "completed":
                if j.get("conclusion") != "success":
                    raise RuntimeError(f"Build failed. Logs: {url}")
                break
        else:
            raise RuntimeError(f"Timeout. Logs: {url}")
        c, r = self.req("GET", f"{base}/actions/runs/{rid}")
        c, r = self.req("GET", f"{base}/releases/tags/apk-{r['run_number']}")
        if c != 200 or not r.get("assets"):
            raise RuntimeError("APK release not found")
        log("Downloading APK…")
        self.download(r["assets"][0]["url"], out)
        prog(1.0)


# ───────── интерфейс ─────────
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Code2APK")
        self.geometry("1020x780")
        self.minsize(900, 700)
        self.configure(bg=BG)
        self.cfg, self.token = load_cfg(), load_token()
        self.files, self.excl, self.busy = {}, set(), False
        self._rep = False
        self.q = queue.Queue()
        self.v = {k: tk.StringVar(value=self.cfg.get(k, d)) for k, d in
                  [("repo", ""), ("msg", ""), ("name", "My App"), ("ver", "1.0.0"), ("pkg", ""), ("icon", "")]}
        self.clean = tk.BooleanVar(value=False)
        self.splash = tk.BooleanVar(value=self.cfg.get("splash", True))
        self.full = tk.BooleanVar(value=self.cfg.get("full", False))
        self.note = tk.StringVar()
        self.proj = tk.StringVar(value="No project selected")
        self.ui()
        self.after(100, self.pump)
        if not self.token:
            self.after(400, self.settings)

    def ui(self):
        st = ttk.Style(self)
        st.theme_use("clam")
        st.configure(".", background=BG, foreground=FG, fieldbackground=PANEL, bordercolor=LINE, lightcolor=LINE, darkcolor=LINE, font=("Segoe UI", 10))
        st.configure("TLabelframe", background=BG, bordercolor=LINE)
        st.configure("TLabelframe.Label", background=BG, foreground=MUTED)
        st.configure("TButton", background=PANEL, padding=7)
        st.map("TButton", background=[("active", LINE)])
        st.configure("Acc.TButton", background=ACC, foreground=FG, padding=9, font=("Segoe UI", 10, "bold"))
        st.map("Acc.TButton", background=[("active", "#9333EA")])
        st.configure("TCheckbutton", background=BG)
        st.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=FG, rowheight=22)
        st.configure("Treeview.Heading", background=LINE, foreground=FG)
        st.configure("Horizontal.TProgressbar", background=ACC, troughcolor=PANEL)
        top = ttk.Frame(self, padding=(14, 10))
        top.pack(fill="x")
        tk.Label(top, text="</> Code2", bg=BG, fg=FG, font=("Segoe UI", 18, "bold")).pack(side="left")
        tk.Label(top, text="APK", bg=BG, fg="#A855F7", font=("Segoe UI", 18, "bold")).pack(side="left")
        ttk.Button(top, text="Settings", command=self.settings).pack(side="right")
        body = ttk.Frame(self, padding=(14, 0))
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=3)
        body.columnconfigure(1, weight=2)
        body.rowconfigure(0, weight=1)
        # проект
        p = ttk.LabelFrame(body, text=" Project ", padding=10)
        p.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        row = ttk.Frame(p)
        row.pack(fill="x")
        ttk.Button(row, text="Select folder…", command=self.pick_dir).pack(side="left")
        ttk.Button(row, text="Select ZIP…", command=self.pick_zip).pack(side="left", padx=6)
        ttk.Button(row, text="All", command=lambda: self.mark(False)).pack(side="right")
        ttk.Button(row, text="None", command=lambda: self.mark(True)).pack(side="right", padx=6)
        tk.Label(p, textvariable=self.proj, bg=BG, fg=MUTED, anchor="w").pack(fill="x", pady=6)
        self.tree = ttk.Treeview(p, columns=("use", "path", "size"), show="headings", selectmode="none")
        for c, t, w in (("use", "", 34), ("path", "File (double-click to include/exclude)", 380), ("size", "KB", 70)):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, stretch=(c == "path"))
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<Double-1>", self.toggle)
        # репозиторий и APK
        r = ttk.Frame(body)
        r.grid(row=0, column=1, sticky="nsew")
        g = ttk.LabelFrame(r, text=" Repository ", padding=10)
        g.pack(fill="x")
        self.combo = ttk.Combobox(g, textvariable=self.v["repo"])
        self.combo.pack(fill="x")
        self.combo.bind("<<ComboboxSelected>>", lambda e: self.refresh_note())
        b = ttk.Frame(g)
        b.pack(fill="x", pady=6)
        ttk.Button(b, text="My repositories", command=self.load_repos).pack(side="left")
        ttk.Button(b, text="New repository…", command=self.new_repo).pack(side="left", padx=6)
        tk.Label(g, textvariable=self.note, bg=BG, fg=MUTED, anchor="w", wraplength=330, justify="left").pack(fill="x")
        ttk.Label(g, text="Commit message (empty = default)").pack(anchor="w", pady=(8, 2))
        ttk.Entry(g, textvariable=self.v["msg"]).pack(fill="x")
        ttk.Checkbutton(g, text="Replace repo contents (removes other files)", variable=self.clean).pack(anchor="w", pady=6)
        a = ttk.LabelFrame(r, text=" APK options ", padding=10)
        a.pack(fill="x", pady=8)
        for i, (lab, k) in enumerate((("App name", "name"), ("Version", "ver"), ("Package (empty = auto)", "pkg"))):
            ttk.Label(a, text=lab).grid(row=i, column=0, sticky="w", pady=2)
            ttk.Entry(a, textvariable=self.v[k]).grid(row=i, column=1, sticky="ew", padx=(8, 0))
        ttk.Button(a, text="Icon…", command=self.pick_icon).grid(row=3, column=0, sticky="w", pady=4)
        tk.Label(a, textvariable=self.v["icon"], bg=BG, fg=MUTED, anchor="w", wraplength=240).grid(row=3, column=1, sticky="w", padx=8)
        ttk.Checkbutton(a, text="Splash screen", variable=self.splash).grid(row=4, column=0, sticky="w")
        ttk.Checkbutton(a, text="Full screen", variable=self.full).grid(row=4, column=1, sticky="w")
        a.columnconfigure(1, weight=1)
        self.b1 = ttk.Button(r, text="Upload files only", command=lambda: self.go_push(False))
        self.b1.pack(fill="x", pady=(4, 6))
        self.b2 = ttk.Button(r, text="Build APK", style="Acc.TButton", command=lambda: self.go_push(True))
        self.b2.pack(fill="x")
        # лог
        bt = ttk.Frame(self, padding=14)
        bt.pack(fill="x")
        self.bar = ttk.Progressbar(bt, maximum=1.0)
        self.bar.pack(fill="x")
        self.logbox = tk.Text(bt, height=7, bg=PANEL, fg=FG, relief="flat", state="disabled")
        self.logbox.pack(fill="x", pady=(8, 0))

    # ── служебное ──
    def log(self, s, replace=False):
        self.q.put(("log", s, replace))

    def prog(self, x):
        self.q.put(("prog", x))

    def pump(self):
        try:
            while True:
                m = self.q.get_nowait()
                if m[0] == "log":
                    self.logbox.config(state="normal")
                    if m[2] and self._rep:
                        self.logbox.delete("end-2l", "end-1l")
                    self._rep = m[2]
                    self.logbox.insert("end", m[1] + "\n")
                    self.logbox.see("end")
                    self.logbox.config(state="disabled")
                elif m[0] == "prog":
                    self.bar["value"] = m[1]
                elif m[0] == "repos":
                    self.combo["values"] = [("🔒 " if p else "") + n for n, p in m[1]]
                    self.names = [n for n, _ in m[1]]
                elif m[0] == "repo":
                    self.v["repo"].set(m[1])
                elif m[0] == "note":
                    self.note.set(m[1])
                elif m[0] == "idle":
                    self.busy = False
                    self.b1.state(["!disabled"])
                    self.b2.state(["!disabled"])
                elif m[0] == "open":
                    os.startfile(m[1]) if os.name == "nt" else None
        except queue.Empty:
            pass
        self.after(100, self.pump)

    def go(self, fn):
        if self.busy:
            return
        self.busy = True
        self.b1.state(["disabled"])
        self.b2.state(["disabled"])
        self.bar["value"] = 0

        def run():
            try:
                fn()
            except Exception as e:
                self.log("✖ " + str(e))
            finally:
                self.q.put(("idle",))
        threading.Thread(target=run, daemon=True).start()

    # ── проект ──
    def pick_dir(self):
        p = filedialog.askdirectory(title="Select project folder")
        p and self.load(p)

    def pick_zip(self):
        p = filedialog.askopenfilename(title="Select ZIP", filetypes=[("ZIP archive", "*.zip")])
        p and self.load(p)

    def load(self, path):
        try:
            name, self.files = stage_from(path)
        except Exception as e:
            return messagebox.showerror("Project", str(e))
        self.excl.clear()
        self.v["name"].set(name)
        self.v["pkg"].set("")
        self.refresh()

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        for rel, full in sorted(self.files.items()):
            self.tree.insert("", "end", iid=rel, values=("✘" if rel in self.excl else "✔", rel, f"{os.path.getsize(full) / 1024:.1f}"))
        tot = sum(os.path.getsize(f) for f in self.files.values())
        self.proj.set(f"{len(self.files) - len(self.excl)} of {len(self.files)} files · {tot / 1048576:.1f} MB")

    def toggle(self, e):
        i = self.tree.identify_row(e.y)
        if i:
            self.excl ^= {i}
            self.refresh()

    def mark(self, none):
        self.excl = set(self.files) if none else set()
        self.refresh()

    def pick_icon(self):
        p = filedialog.askopenfilename(title="Icon", filetypes=[("Images", "*.png *.jpg *.jpeg *.webp *.bmp")])
        if p and os.path.getsize(p) <= 5 * 1024 * 1024:
            self.v["icon"].set(p)

    # ── настройки / репозитории ──
    def settings(self):
        w = tk.Toplevel(self)
        w.title("Settings")
        w.configure(bg=BG, padx=16, pady=14)
        w.grab_set()
        lg, tk_ = tk.StringVar(value=self.cfg.get("login", "")), tk.StringVar()
        ttk.Label(w, text="GitHub login").pack(anchor="w")
        ttk.Entry(w, textvariable=lg, width=44).pack(fill="x", pady=(0, 8))
        ttk.Label(w, text="Token (saved - leave empty to keep)" if self.token else "Token (repo + workflow)").pack(anchor="w")
        ttk.Entry(w, textvariable=tk_, show="•", width=44).pack(fill="x")
        tk.Label(w, text="Stored encrypted for your Windows account (DPAPI).", bg=BG, fg=MUTED).pack(anchor="w", pady=6)

        def save():
            t = tk_.get().strip() or self.token
            try:
                who = GH(t).user()
            except Exception as e:
                return messagebox.showerror("Settings", str(e), parent=w)
            self.cfg["login"] = lg.get().strip() or who
            save_token(t)
            self.token = t
            self.save_cfg()
            w.destroy()
        ttk.Button(w, text="Save", style="Acc.TButton", command=save).pack(fill="x", pady=(4, 0))
        if self.token:
            ttk.Button(w, text="Remove token", command=lambda: (save_token(""), setattr(self, "token", ""), w.destroy())).pack(fill="x", pady=6)

    def save_cfg(self):
        self.cfg.update(repo=self.v["repo"].get(), ver=self.v["ver"].get(), splash=self.splash.get(), full=self.full.get())
        json.dump(self.cfg, open(CFG, "w", encoding="utf-8"))

    def need_token(self):
        if not self.token:
            self.settings()
        return bool(self.token)

    def load_repos(self):
        if self.need_token():
            self.go(lambda: self.q.put(("repos", GH(self.token).repos())) or self.log("Repositories loaded."))

    def new_repo(self):
        if not self.need_token():
            return
        name = simpledialog.askstring("New repository", "Name:", initialvalue=self.v["name"].get().replace(" ", "-"), parent=self)
        if not name:
            return
        priv = messagebox.askyesno("New repository", "Make it private?", parent=self)

        def job():
            full = GH(self.token).create_repo(name.strip(), priv, "")
            self.q.put(("repo", f"https://github.com/{full}.git"))
            self.q.put(("note", "New empty repository"))
            self.log(f"Repository created: {full}")
        self.go(job)

    def refresh_note(self):
        s = self.v["repo"].get().replace("🔒 ", "")
        self.v["repo"].set(s)
        slug = norm_slug(s, self.cfg.get("login", ""))
        if slug and self.token:
            threading.Thread(target=lambda: self.q.put(("note", GH(self.token).last_commit(slug))), daemon=True).start()

    # ── заливка / сборка ──
    def go_push(self, apk):
        if not self.need_token():
            return
        if not self.files:
            return messagebox.showinfo("Code2APK", "Select a folder or ZIP first.")
        slug = norm_slug(self.v["repo"].get().replace("🔒 ", ""), self.cfg.get("login", ""))
        if not slug:
            return messagebox.showerror("Repository", "Choose or enter a repository, e.g. https://github.com/USER/REPO.git")
        if self.clean.get() and not messagebox.askyesno("Replace", f"ALL other files in {slug} will be removed. Continue?"):
            return
        items = {}
        for rel, full in self.files.items():
            if rel in self.excl:
                continue
            nm = rel.rsplit("/", 1)[-1]
            if nm == ".env" or nm.endswith((".pem", ".jks", ".keystore")):
                return messagebox.showerror("Sensitive file", f"{rel}\nExclude it (double-click) and try again.")
            items[rel] = (os.path.getsize(full), (lambda f=full: open(f, "rb").read()))
        if not items:
            return messagebox.showinfo("Code2APK", "No files selected.")
        name, ver = self.v["name"].get().strip() or "My App", self.v["ver"].get().strip()
        if apk:  # сборщик добавляется ТОЛЬКО в режиме APK
            pkg = self.v["pkg"].get().strip()
            if not pkg:
                x = re.sub(r"[^a-z0-9]", "", name.lower()) or "app"
                pkg = "com.c2a." + ("a" + x if x[0].isdigit() else x)
            if not re.fullmatch(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+", pkg) or not re.fullmatch(r"[0-9A-Za-z._-]+", ver):
                return messagebox.showerror("APK", "Package must look like com.name.app; version: letters, digits, . _ -")
            icon = self.v["icon"].get()
            for rel, full in builder_items().items():
                items[rel] = (os.path.getsize(full), (lambda f=full: open(f, "rb").read()))
            cfg = json.dumps({"name": name, "package": pkg, "version": ver, "splash": self.splash.get(),
                              "fullscreen": self.full.get(), "icon": bool(icon)}).encode()
            items[".c2a/config.json"] = (len(cfg), lambda: cfg)
            if icon:
                items[".c2a/icon.img"] = (os.path.getsize(icon), (lambda: open(icon, "rb").read()))
        msg = self.v["msg"].get().strip() or ("Add project + APK builder (Code2APK)" if apk else "Upload via Code2APK")
        self.save_cfg()
        gh, clean = GH(self.token), self.clean.get()

        def job():
            branch, sha = gh.push(slug, items, msg, clean, self.log, (lambda x: self.prog(x * 0.4) if apk else self.prog(x)))
            self.log(f"✔ Uploaded: https://github.com/{slug}/tree/{branch}")
            if apk:
                dl = os.path.join(os.path.expanduser("~"), "Downloads")
                os.makedirs(dl, exist_ok=True)
                out = os.path.join(dl, re.sub(r"[^\w.-]", "_", name) + "-" + ver + ".apk")
                gh.build(slug, branch, sha, out, self.log, self.prog)
                self.log(f"✔ APK saved: {out}")
                self.q.put(("open", dl))
        self.go(job)


if __name__ == "__main__":
    App().mainloop()
