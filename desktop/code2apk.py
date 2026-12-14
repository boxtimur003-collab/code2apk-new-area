#!/usr/bin/env python3
"""Code2APK Desktop: upload a project to GitHub or build an APK through GitHub Actions."""
import base64, io, json, os, queue, re, shutil, socket, sys, threading, time, uuid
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
BG, CARD, CARD2, HOVER, LINE, FIELD = "#000000", "#0F0F0F", "#171717", "#222222", "#2A2A2A", "#0A0A0A"
ACC, ACC2, ACCL, FG, MUTED, OK, ERR = "#7C3AED", "#9333EA", "#A855F7", "#F2F2F2", "#8C8C8C", "#22C55E", "#FF6B6B"

RU_ON = True
RU = {
    "Select folder…": "Выбрать папку…", "Select ZIP…": "Выбрать ZIP…", "All": "Все", "None": "Снять",
    " 1. Project ": " 1. Проект ", " 2. Repository ": " 2. Репозиторий ", " 3. APK options (only for Build APK) ": " 3. Параметры APK (только для «Build APK») ",
    "My repositories": "Мои репозитории", "New repository…": "Новый репозиторий…", "Commit message (empty = default)": "Название коммита (пусто = по умолчанию)",
    "Replace repo contents (removes other files)": "Заменить содержимое (удалит остальные файлы)", "App name": "Название приложения", "Version": "Версия",
    "Package (empty = auto)": "Package (пусто = авто)", "Icon…": "Иконка…", "Splash screen": "Заставка", "Full screen": "Полный экран",
    "Upload files only": "Только загрузить файлы", "Build APK": "Собрать APK", "Settings": "Настройки", "Devices…": "Устройства…", "Devices": "Устройства",
    "No project selected": "Проект не выбран", "File (double-click to include/exclude)": "Файл (двойной клик — включить/исключить)", "KB": "КБ",
    "GitHub login": "Логин GitHub", "Token (saved - leave empty to keep)": "Токен (сохранён — пусто = оставить)", "Token (repo + workflow)": "Токен (repo + workflow)",
    "Stored encrypted for your Windows account (DPAPI).": "Хранится зашифрованно для вашей учётной записи Windows (DPAPI).", "Save": "Сохранить", "Remove token": "Удалить токен",
    "Restart the app to apply the language.": "Перезапустите приложение, чтобы применить язык.", "Project": "Проект", "Repository": "Репозиторий", "Replace": "Замена",
    "Select a folder or ZIP first.": "Сначала выберите папку или ZIP.", "No files selected.": "Файлы не выбраны.", "Make it private?": "Сделать приватным?", "Name:": "Название:",
    "New repository": "Новый репозиторий", "Sensitive file": "Секретный файл",
    "Choose or enter a repository, e.g. https://github.com/USER/REPO.git": "Выберите или введите репозиторий, например https://github.com/ЛОГИН/РЕПО.git",
    "Package must look like com.name.app; version: letters, digits, . _ -": "Package должен быть вида com.name.app; версия: буквы, цифры, . _ -",
    "Connecting to GitHub…": "Подключение к GitHub…", "Starting build in GitHub Actions…": "Запуск сборки в GitHub Actions…", "Downloading APK…": "Скачивание APK…",
    "Repositories loaded.": "Список репозиториев загружен.", "New empty repository": "Новый пустой репозиторий", "Empty repository": "Пустой репозиторий",
    "Repository not found": "Репозиторий не найден", "Nothing to upload": "Нечего загружать", "Parsing project files": "Разбор файлов проекта", "Building resources": "Сборка ресурсов",
    "Compiling APK": "Компиляция APK", "Publishing": "Публикация", "waiting…": "ожидание…", "just now": "только что", "Device": "Устройство", "Platform": "Платформа",
    "Last seen": "Был в сети", "Inbox: file": "Входящие: файл", "From": "От", "Refresh": "Обновить", "Send file…": "Отправить файл…", "Send project ZIP": "Отправить проект ZIP",
    "Download": "Скачать", "File": "Файл", "Devices signed in to the same GitHub account (via private repo c2a-sync)": "Устройства с одним аккаунтом GitHub (через приватный репозиторий c2a-sync)",
}
_RX = [
    (r"(\d+) of (\d+) files · (.*) MB", lambda m: f"{m[1]} из {m[2]} файлов · {m[3]} МБ"), (r"Last commit: (.*) · (.*)", lambda m: f"Последний коммит: {m[1]} · {m[2]}"),
    (r"Uploading files… (\d+)/(\d+)", lambda m: f"Загрузка файлов… {m[1]}/{m[2]}"), (r"\[(\d+)/(\d+)\] (.*)", lambda m: f"[{m[1]}/{m[2]}] {T(m[3])}"),
    (r"Uploaded: (.*)", lambda m: f"Загружено: {m[1]}"), (r"APK saved: (.*)", lambda m: f"APK сохранён: {m[1]}"), (r"Sent to (.*)", lambda m: f"Отправлено: {m[1]}"),
    (r"Saved: (.*)", lambda m: f"Сохранено: {m[1]}"), (r"Repository created: (.*)", lambda m: f"Репозиторий создан: {m[1]}"),
    (r"(\d+) min ago", lambda m: f"{m[1]} мин назад"), (r"(\d+) h ago", lambda m: f"{m[1]} ч назад"), (r"(\d+) d ago", lambda m: f"{m[1]} дн назад"),
    (r"ALL other files in (.*) will be removed\. Continue\?", lambda m: f"ВСЕ остальные файлы в {m[1]} будут удалены. Продолжить?"),
    (r"(.*)\nExclude it \(double-click\) and try again\.", lambda m: f"{m[1]}\nИсключите его (двойной клик) и повторите."),
    (r"Repository (.*) not found\. Create it first\.", lambda m: f"Репозиторий {m[1]} не найден. Сначала создайте его."),
    (r"A token/secret key was found in (.*)\. Upload stopped\.", lambda m: f"В файле {m[1]} найден токен или секретный ключ. Загрузка остановлена."),
    (r"Build failed\. Logs: (.*)", lambda m: f"Сборка не удалась. Логи: {m[1]}"), (r"File is larger than 20 MB: (.*)", lambda m: f"Файл больше 20 МБ: {m[1]}"),
]
_RX = [(re.compile(p), f) for p, f in _RX]


def T(s):
    if not RU_ON or not isinstance(s, str):
        return s
    for pre in ("✖ ", "✔ "):
        if s.startswith(pre):
            return pre + T(s[2:])
    if s in RU:
        return RU[s]
    for rx, f in _RX:
        m = rx.fullmatch(s)
        if m:
            return f(m)
    return s


for _n in ("showerror", "showinfo", "askyesno"):
    setattr(messagebox, _n, (lambda f: lambda t, m, **k: f(T(t), T(m), **k))(getattr(messagebox, _n)))
_ask = simpledialog.askstring
simpledialog.askstring = lambda t, p, **k: _ask(T(t), T(p), **k)


def translate(w):  # переводит подписи всех виджетов окна
    try:
        t = w.cget("text")
        if t and T(t) != t:
            w.configure(text=T(t))
    except Exception:
        pass
    for c in w.winfo_children():
        translate(c)


def ago(t):
    m = (time.time() - t) / 60
    return "just now" if m < 2 else f"{int(m)} min ago" if m < 60 else f"{int(m / 60)} h ago" if m < 1440 else f"{int(m / 1440)} d ago"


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


RU_ON = load_cfg().get("ru", True)

RU.update({
    "Project": "Проект", "File": "Файл", "Double-click a file to include or exclude it": "Двойной клик по файлу — включить или исключить",
    "Choose a repository…": "Выберите репозиторий…", "Commit message": "Название коммита", "Replace all repository contents": "Заменить всё содержимое репозитория",
    "Removes files that are not in the project": "Удалит файлы, которых нет в проекте", "APK options": "Параметры APK", "only for «Build APK»": "только для «Собрать APK»",
    "Choose image…": "Выбрать картинку…", "Type to search, or paste user/repo": "Введите для поиска или вставьте user/repo",
    "Loading repositories…": "Загрузка репозиториев…", "Nothing found": "Ничего не найдено", "Private": "Приватный", "Public": "Публичный", "Use": "Использовать",
    "Create new repository": "Создать новый репозиторий", "Your Code. Android App.": "Ваш код. Android-приложение.", "Starting…": "Запуск…",
    "Checking for updates…": "Проверка обновлений…", "Repository name": "Название репозитория", "Description (optional)": "Описание (необязательно)",
    "Private repository": "Приватный репозиторий", "Create": "Создать", "Cancel": "Отмена", "Continue": "Продолжить", "OK": "ОК", "Error": "Ошибка",
    "Update repository (user/repo)": "Репозиторий обновлений (user/repo)", "Current build": "Текущая сборка", "Check for updates": "Проверить обновления",
    "You have the latest version.": "У вас установлена последняя версия.", "Update available": "Доступно обновление", "Build": "Сборка", "What's new": "Что нового",
    "Downloading": "Скачивание", "Update now": "Обновить сейчас", "Later": "Позже", "Update failed": "Не удалось обновить", "APK": "APK",
    "Settings": "Настройки", "Devices": "Устройства", "Code2APK": "Code2APK", "Replace": "Замена",
    "Updates": "Обновления", "Updates…": "Обновления…", "Could not check for updates": "Не удалось проверить обновления",
    "You have the latest version": "Установлена последняя версия", "New commits exist, the build is not published yet": "Есть новые коммиты, сборка ещё не опубликована",
    "Wait until GitHub finishes the build, then check again": "Подождите, пока GitHub соберёт релиз, и проверьте снова", "Check again": "Проверить снова",
    "Show more": "Показать ещё", "new": "новое", "installed": "установлена", "Commit": "Коммит", "Message": "Сообщение", "Author": "Автор", "Date": "Дата",
    "Installed build": "Установленная сборка", "Update repository is not set": "Репозиторий обновлений не задан", "Close": "Закрыть", "Commit history": "История коммитов",
    "✔ latest version": "✔ последняя версия", "⬆ update available": "⬆ доступно обновление", "⏳ new commits": "⏳ новые коммиты",
})
_RX += [(re.compile(p), f) for p, f in [
    (r"(\d+) of (\d+) files · (.*) MB", lambda m: f"{m[1]} из {m[2]} файлов · {m[3]} МБ"),
]]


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

    def req(self, m, url, body=None, timeout=120, retry=True):
        data = json.dumps(body).encode() if body is not None else None
        for attempt in range(6):
            h = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "Code2APK"}
            if self.tok:
                h["Authorization"] = "Bearer " + self.tok
            if data:
                h["Content-Type"] = "application/json"
            try:
                with urllib.request.urlopen(urllib.request.Request(url, data=data, method=m, headers=h), timeout=timeout) as r:
                    t = r.read().decode()
                    return r.status, (json.loads(t) if t else {})
            except urllib.error.HTTPError as e:
                t = e.read().decode(errors="replace")
                try:
                    j = json.loads(t)
                except ValueError:
                    j = {"message": t}
                limited = e.code == 429 or (e.code == 403 and "rate limit" in t.lower())
                if (limited or 500 <= e.code <= 503) and retry and attempt < 5:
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
            out += [{"name": x["full_name"], "private": x["private"], "desc": x.get("description") or "", "pushed": x.get("pushed_at") or "", "url": x["clone_url"]} for x in r]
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

    def download(self, url, out, cb=None):
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        hd = {"Accept": "application/octet-stream", "User-Agent": "Code2APK"}
        if self.tok:
            hd["Authorization"] = "Bearer " + self.tok
        rq = urllib.request.Request(url, headers=hd)
        try:
            resp = urllib.request.build_opener(NoRedirect).open(rq, timeout=120)
        except urllib.error.HTTPError as e:
            if e.code not in (301, 302, 303, 307, 308):
                raise
            resp = urllib.request.urlopen(urllib.request.Request(e.headers["Location"], headers={"User-Agent": "Code2APK"}), timeout=300)
        total, done = int(resp.headers.get("Content-Length") or 0), 0
        with resp, open(out, "wb") as f:
            while True:
                b = resp.read(262144)
                if not b:
                    break
                f.write(b)
                done += len(b)
                if cb:
                    cb(done, total)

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



# ───────── устройства одного аккаунта: связь через приватный репозиторий c2a-sync ─────────
SYNC = "c2a-sync"


def sync_base(gh):
    base = f"{API}/repos/{gh.user()}/{SYNC}"
    c, _ = gh.req("GET", base)
    if c == 404:
        c, _ = gh.req("POST", f"{API}/user/repos", {"name": SYNC, "private": True, "auto_init": True, "description": "Code2APK device sync"})
        if c != 201:
            raise RuntimeError(f"Cannot create {SYNC} ({c})")
        time.sleep(3)
    elif c != 200:
        raise RuntimeError(f"GitHub error {c}")
    return base


def sync_refresh(gh, did, name):
    base = sync_base(gh)
    me = f"{base}/contents/devices/{did}.json"
    c, cur = gh.req("GET", me)
    body = {"message": "seen", "content": base64.b64encode(json.dumps({"name": name, "platform": "windows", "seen": int(time.time())}).encode()).decode()}
    if c == 200:
        body["sha"] = cur["sha"]
    gh.req("PUT", me, body)
    devs, inbox = [], []
    c, lst = gh.req("GET", f"{base}/contents/devices")
    for f in (lst if c == 200 else []):
        i = f["name"][:-5]
        if i == did:
            continue
        c, r = gh.req("GET", f["url"])
        if c == 200:
            o = json.loads(base64.b64decode(r["content"]))
            devs.append((i, o.get("name", i), o.get("platform", "?"), o.get("seen", 0)))
    c, lst = gh.req("GET", f"{base}/contents/inbox/{did}")
    for f in (lst if c == 200 else []):
        p = f["name"].split("__", 2)
        inbox.append((f["name"], f["size"], f["sha"], p[1] if len(p) == 3 else "?", p[2] if len(p) == 3 else f["name"]))
    return devs, inbox


def sync_send(gh, to, frm, fname, data):
    if len(data) > MAX_FILE:
        raise RuntimeError("File is larger than 20 MB")
    base = sync_base(gh)
    safe, frm = re.sub(r"[^\w.-]", "_", fname), re.sub(r"[^\w.-]", "_", frm).replace("__", "_")
    c, _ = gh.req("PUT", f"{base}/contents/inbox/{to}/{int(time.time())}__{frm}__{safe}", {"message": "send", "content": base64.b64encode(data).decode()})
    if c not in (200, 201):
        raise RuntimeError(f"Send failed ({c})")


def sync_receive(gh, did, f, out):
    url = f"{sync_base(gh)}/contents/inbox/{did}/{f[0]}"
    rq = urllib.request.Request(url, headers={"Authorization": "Bearer " + gh.tok, "Accept": "application/vnd.github.raw+json", "User-Agent": "Code2APK"})
    with urllib.request.urlopen(rq, timeout=300) as r, open(out, "wb") as o:
        shutil.copyfileobj(r, o)
    gh.req("DELETE", url, {"message": "received", "sha": f[2]})


# ───────── обновления внутри приложения ─────────
def build_info():
    for base in (getattr(sys, "_MEIPASS", None), os.path.dirname(os.path.abspath(__file__))):
        try:
            return json.load(open(os.path.join(base, "build_info.json"), encoding="utf-8"))
        except Exception:
            pass
    return {}


BI = build_info()
BUILD, BUILD_REPO, BUILD_SHA = int(BI.get("build", 0) or 0), BI.get("repo", ""), BI.get("sha", "")
FROZEN = bool(getattr(sys, "frozen", False))


def check_update(slug, tok):
    """Возвращает данные о более новой сборке из GitHub Releases или None."""
    if not slug or not (FROZEN or BUILD):
        return None
    c, r = GH(tok).req("GET", f"{API}/repos/{slug}/releases/latest", timeout=8, retry=False)
    m = re.fullmatch(r"build-(\d+)", r.get("tag_name", "")) if c == 200 else None
    if not m or int(m[1]) <= BUILD:
        return None
    a = next((x for x in r.get("assets", []) if x["name"].lower().endswith(".exe")), None)
    return {"num": int(m[1]), "url": a["url"], "notes": r.get("body") or "", "page": r.get("html_url", "")} if a else None


def fetch_commits(slug, tok, page=1, per=50):
    """Одна страница истории коммитов репозитория (новые сверху)."""
    c, r = GH(tok).req("GET", f"{API}/repos/{slug}/commits?per_page={per}&page={page}", timeout=15, retry=False)
    if c != 200 or not isinstance(r, list):
        raise RuntimeError(f"Cannot load commits ({c})")
    out = []
    for x in r:
        cm = x["commit"]
        out.append({"sha": x["sha"], "msg": (cm.get("message") or "").splitlines()[0] if cm.get("message") else "",
                    "author": (cm.get("author") or {}).get("name", ""), "date": ((cm.get("author") or {}).get("date") or "")[:10]})
    return out, len(r) == per


def update_status(slug, tok):
    """('update' | 'commits' | 'latest', info, commits, more): есть ли новая сборка, или только новые коммиты без готовой сборки."""
    info = check_update(slug, tok)
    cm, more = fetch_commits(slug, tok, 1)
    if info:
        st = "update"
    elif BUILD_SHA and cm and cm[0]["sha"] != BUILD_SHA:
        st = "commits"
    else:
        st = "latest"
    return st, info, cm, more


def apply_update(info, tok, cb):
    """Скачивает новый exe, подменяет текущий и перезапускает приложение."""
    if not FROZEN:
        import webbrowser
        return webbrowser.open(info["page"])
    import subprocess
    exe = sys.executable
    GH(tok).download(info["url"], exe + ".new", cb)
    if os.path.exists(exe + ".old"):
        os.remove(exe + ".old")
    os.replace(exe, exe + ".old")  # запущенный exe на Windows можно переименовать, но не перезаписать
    os.replace(exe + ".new", exe)
    env = {k: v for k, v in os.environ.items() if k != "_MEIPASS2"}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    subprocess.Popen([exe], env=env, close_fds=True)
    os._exit(0)


if FROZEN:
    try:
        os.remove(sys.executable + ".old")
    except OSError:
        pass


# ───────── интерфейс ─────────
SC = [1.0]
FONT, FONT_B, FONT_S = ("Segoe UI", 10), ("Segoe UI", 10, "bold"), ("Segoe UI", 9)
FONT_T, FONT_H = ("Segoe UI", 12, "bold"), ("Segoe UI", 22, "bold")
KINDS = {"primary": (ACC, ACC2, "#FFFFFF", ACC), "ghost": (CARD2, HOVER, FG, LINE), "danger": ("#2A1212", "#3A1717", "#FF8A8A", "#4A1F1F")}


def S(n):
    return max(1, int(n * SC[0]))


def enable_dpi():  # чёткий текст на мониторах с масштабом 125-200%
    if os.name == "nt":
        try:
            import ctypes
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(2)
            except Exception:
                ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def mix(a, b, t):
    pa, pb = [int(a[i:i + 2], 16) for i in (1, 3, 5)], [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(int(x + (y - x) * t) for x, y in zip(pa, pb))


def rr(cv, x1, y1, x2, y2, r, **kw):
    p = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return cv.create_polygon(p, smooth=True, **kw)


def lbl(parent, text, fg=FG, font=None, bg=None, **kw):
    return tk.Label(parent, text=T(text), fg=fg, bg=bg or parent.cget("bg"), font=font or FONT, **kw)


def fade(win, a=0.0, step=0.12):
    try:
        win.attributes("-alpha", a)
        if a < 1.0:
            win.after(16, lambda: fade(win, min(1.0, a + step), step))
    except Exception:
        pass


def center(win, w, h, parent=None):
    win.update_idletasks()
    if parent is not None:
        x, y = parent.winfo_rootx() + (parent.winfo_width() - w) // 2, parent.winfo_rooty() + (parent.winfo_height() - h) // 3
    else:
        x, y = (win.winfo_screenwidth() - w) // 2, (win.winfo_screenheight() - h) // 2
    win.geometry(f"{w}x{h}+{max(0, x)}+{max(0, y)}")


def work_area(win):
    """Свободная часть экрана (без панели задач): x, y, ширина, высота."""
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes
            r = wintypes.RECT()
            if ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0):
                return r.left, r.top, r.right - r.left, r.bottom - r.top
        except Exception:
            pass
    return 0, 0, win.winfo_screenwidth(), win.winfo_screenheight()


def fit(win, w, h):
    """Ставит окно по центру, не больше свободной части экрана."""
    x, y, sw, sh = work_area(win)
    w, h = min(w, sw - S(16)), min(h, sh - S(40))  # запас на рамку и заголовок окна
    win.geometry(f"{w}x{h}+{x + max(0, (sw - w) // 2)}+{y + max(0, (sh - h - S(40)) // 2)}")
    return w, h


class Scroll(tk.Frame):
    """Колонка с вертикальной прокруткой; содержимое кладётся в self.body."""

    def __init__(self, master):
        super().__init__(master, bg=BG)
        self.cv = tk.Canvas(self, bg=BG, highlightthickness=0, bd=0, width=1, height=1, yscrollincrement=S(30))
        self.sb = ttk.Scrollbar(self, orient="vertical", command=self.cv.yview)
        self.cv.configure(yscrollcommand=self.sb.set)
        self.cv.grid(row=0, column=0, sticky="nsew")
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        self.body = tk.Frame(self.cv, bg=BG)
        self.win = self.cv.create_window((0, 0), window=self.body, anchor="nw")
        self.body.bind("<Configure>", self.update_area)
        self.cv.bind("<Configure>", self.update_area)

    def overflow(self):
        return self.body.winfo_reqheight() > self.cv.winfo_height()

    def update_area(self, e=None):
        self.cv.itemconfigure(self.win, width=self.cv.winfo_width())
        self.cv.configure(scrollregion=(0, 0, self.cv.winfo_width(), self.body.winfo_reqheight()))
        if self.overflow():
            self.sb.grid(row=0, column=1, sticky="ns", padx=(S(4), 0))
        else:  # всё помещается — полоса не нужна
            self.sb.grid_remove()
            self.cv.yview_moveto(0)

    def wheel(self, e):
        w = self.winfo_containing(e.x_root, e.y_root)
        if w is None or not (str(w) + ".").startswith(str(self) + ".") or not self.overflow():
            return
        up = e.num == 4 or e.delta > 0
        self.cv.yview_scroll(-2 if up else 2, "units")


class Btn(tk.Canvas):
    """Кнопка со скруглением и плавной подсветкой."""

    def __init__(self, master, text, cmd, kind="ghost", width=150, height=38, bg=None, raw=False):
        super().__init__(master, width=S(width), height=S(height), bg=bg or master.cget("bg"), highlightthickness=0, bd=0, cursor="hand2")
        self.cmd, self.kind, self.txt = cmd, kind, (text if raw else T(text))
        self.t, self.tgt, self.on, self.job, self.down = 0.0, 0.0, True, None, False
        self.bind("<Enter>", lambda e: self._to(1.0))
        self.bind("<Leave>", lambda e: (setattr(self, "down", False), self._to(0.0)))
        self.bind("<ButtonPress-1>", lambda e: (setattr(self, "down", True), self._paint()))
        self.bind("<ButtonRelease-1>", self._click)
        self.bind("<Configure>", lambda e: self._paint())
        self._paint()

    def _click(self, e):
        was, self.down = self.down, False
        self._paint()
        if was and self.on and 0 <= e.x <= self.winfo_width() and 0 <= e.y <= self.winfo_height():
            self.cmd()

    def _to(self, v):
        self.tgt = v if self.on else 0.0
        if self.job is None:
            self._step()

    def _step(self):
        if not self.winfo_exists():
            return
        d = self.tgt - self.t
        if abs(d) < 0.04:
            self.t, self.job = self.tgt, None
            return self._paint()
        self.t += d * 0.4
        self._paint()
        self.job = self.after(16, self._step)

    def _paint(self):
        if not self.winfo_exists():
            return
        base, hov, fg, edge = KINDS[self.kind]
        fill = mix(base, hov, self.t)
        if self.down:
            fill = mix(fill, "#000000", 0.25)
        if not self.on:
            fill, fg, edge = CARD2, MUTED, LINE
        w = self.winfo_width() if self.winfo_width() > 1 else self.winfo_reqwidth()
        h = self.winfo_height() if self.winfo_height() > 1 else self.winfo_reqheight()
        self.delete("all")
        rr(self, 1, 1, w - 1, h - 1, S(10), fill=fill, outline=edge)
        self.create_text(w / 2, h / 2, text=self.txt, fill=fg, font=FONT_B)

    def enable(self, on):
        self.on = on
        self.config(cursor="hand2" if on else "arrow")
        self._paint()


class Switch(tk.Canvas):
    def __init__(self, master, var):
        super().__init__(master, width=S(46), height=S(26), bg=master.cget("bg"), highlightthickness=0, bd=0, cursor="hand2")
        self.var, self.t = var, (1.0 if var.get() else 0.0)
        self.bind("<Button-1>", lambda e: var.set(not var.get()))
        var.trace_add("write", lambda *a: self.winfo_exists() and self._step())
        self._paint()

    def _step(self):
        if not self.winfo_exists():
            return
        tgt = 1.0 if self.var.get() else 0.0
        if abs(tgt - self.t) < 0.05:
            self.t = tgt
            return self._paint()
        self.t += (tgt - self.t) * 0.45
        self._paint()
        self.after(16, self._step)

    def _paint(self):
        if not self.winfo_exists():
            return
        self.delete("all")
        w, h = S(46), S(26)
        rr(self, 1, 1, w - 1, h - 1, h // 2, fill=mix(LINE, ACC, self.t), outline="")
        x = S(13) + (w - S(26)) * self.t
        self.create_oval(x - S(9), h / 2 - S(9), x + S(9), h / 2 + S(9), fill="#FFFFFF", outline="")


class Bar(tk.Canvas):
    def __init__(self, master):
        super().__init__(master, height=S(8), bg=master.cget("bg"), highlightthickness=0, bd=0)
        self.v, self.tgt = 0.0, 0.0
        self.bind("<Configure>", lambda e: self._paint())

    def set(self, x):
        self.tgt = max(0.0, min(1.0, x))
        self._step()

    def _step(self):
        if not self.winfo_exists():
            return
        if abs(self.tgt - self.v) < 0.003:
            self.v = self.tgt
            return self._paint()
        self.v += (self.tgt - self.v) * 0.25
        self._paint()
        self.after(16, self._step)

    def _paint(self):
        if not self.winfo_exists():
            return
        self.delete("all")
        w, h = max(self.winfo_width(), 10), S(8)
        rr(self, 0, 0, w, h, h // 2, fill=LINE, outline="")
        if self.v > 0.01:
            rr(self, 0, 0, max(h, w * self.v), h, h // 2, fill=mix(ACC, ACCL, self.v), outline="")


def entry(parent, var, show="", width=None):
    wrap = tk.Frame(parent, bg=LINE, padx=1, pady=1)
    e = tk.Entry(wrap, textvariable=var, bg=FIELD, fg=FG, insertbackground=FG, relief="flat", font=FONT, show=show, bd=0,
                 selectbackground=ACC, selectforeground="#FFFFFF", **({"width": width} if width else {}))
    e.pack(fill="x", ipady=S(7), ipadx=S(6))
    e.bind("<FocusIn>", lambda ev: wrap.config(bg=ACC))
    e.bind("<FocusOut>", lambda ev: wrap.config(bg=LINE))
    return wrap, e


def card(parent, num, title, sub=""):
    f = tk.Frame(parent, bg=CARD, highlightthickness=1, highlightbackground=LINE, highlightcolor=LINE)
    h = tk.Frame(f, bg=CARD)
    h.pack(fill="x", padx=S(16), pady=(S(14), S(8)))
    b = tk.Canvas(h, width=S(26), height=S(26), bg=CARD, highlightthickness=0)
    b.create_oval(1, 1, S(26) - 1, S(26) - 1, fill=ACC, outline="")
    b.create_text(S(13), S(13), text=str(num), fill="#FFFFFF", font=FONT_B)
    b.pack(side="left")
    lbl(h, title, font=FONT_T, bg=CARD).pack(side="left", padx=(S(10), 0))
    if sub:
        lbl(h, sub, fg=MUTED, font=FONT_S, bg=CARD).pack(side="left", padx=(S(10), 0))
    body = tk.Frame(f, bg=CARD)
    body.pack(fill="both", expand=True, padx=S(16), pady=(0, S(14)))
    return f, body


def style_ttk():
    st = ttk.Style()
    st.theme_use("clam")
    st.configure("C.Treeview", background=CARD, fieldbackground=CARD, foreground=FG, rowheight=S(26), borderwidth=0, font=FONT)
    st.map("C.Treeview", background=[("selected", HOVER)], foreground=[("selected", FG)])
    st.configure("C.Treeview.Heading", background=CARD2, foreground=MUTED, borderwidth=0, font=FONT_S, relief="flat")
    st.layout("C.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
    st.configure("Vertical.TScrollbar", troughcolor=CARD, background=LINE, bordercolor=CARD, arrowcolor=MUTED, lightcolor=LINE, darkcolor=LINE, gripcount=0)


def bind_tree(w, seq, fn):
    w.bind(seq, fn)
    for c in w.winfo_children():
        bind_tree(c, seq, fn)


class Dialog:
    """Модальное окно в стиле приложения; self.body — контейнер для содержимого."""

    def __init__(self, app, title, width=460):
        self.app, self.w = app, S(width)
        self.top = tk.Toplevel(app.root)
        self.top.withdraw()
        self.top.title(T(title))
        self.top.configure(bg=ACC)
        self.top.transient(app.root)
        self.top.resizable(False, False)
        self.body = tk.Frame(self.top, bg=CARD)
        self.body.pack(fill="both", expand=True, padx=1, pady=1)
        self.pad = tk.Frame(self.body, bg=CARD)
        self.pad.pack(fill="both", expand=True, padx=S(22), pady=S(18))
        self.top.bind("<Escape>", lambda e: self.close())

    def show(self):
        self.top.update_idletasks()
        h = self.top.winfo_reqheight()
        center(self.top, self.w, h, self.app.root if self.app.root.winfo_viewable() else None)
        try:
            self.top.attributes("-alpha", 0.0)
        except Exception:
            pass
        self.top.deiconify()
        self.top.grab_set()
        self.top.focus_force()
        fade(self.top)
        return self

    def close(self):
        try:
            self.top.grab_release()
            self.top.destroy()
        except Exception:
            pass


class RepoPicker:
    """Всплывающий список репозиториев с поиском, значками и клавиатурой."""

    def __init__(self, app, anchor):
        self.app, self.repos, self.items, self.rows, self.sel, self.loading = app, list(app.repos), [], [], 0, not app.repos
        self.top = tk.Toplevel(app.root)
        self.top.withdraw()
        self.top.overrideredirect(True)
        self.top.configure(bg=ACC)
        w, h = max(S(580), anchor.winfo_width()), S(460)
        x, y = anchor.winfo_rootx(), anchor.winfo_rooty() + anchor.winfo_height() + S(6)
        if y + h > self.top.winfo_screenheight() - S(40):
            y = max(S(10), anchor.winfo_rooty() - h - S(6))
        self.top.geometry(f"{w}x{h}+{x}+{y}")
        inner = tk.Frame(self.top, bg=CARD)
        inner.pack(fill="both", expand=True, padx=1, pady=1)
        head = tk.Frame(inner, bg=CARD)
        head.pack(fill="x", padx=S(16), pady=(S(14), S(8)))
        lbl(head, "My repositories", font=FONT_T, bg=CARD).pack(side="left")
        self.count = lbl(head, "", fg=MUTED, font=FONT_S, bg=CARD)
        self.count.pack(side="right")
        self.q = tk.StringVar()
        wrap, self.ent = entry(inner, self.q)
        wrap.pack(fill="x", padx=S(16), pady=(0, S(8)))
        lbl(inner, "Type to search, or paste user/repo", fg=MUTED, font=FONT_S, bg=CARD).pack(anchor="w", padx=S(18))
        box = tk.Frame(inner, bg=CARD)
        box.pack(fill="both", expand=True, padx=S(8), pady=S(8))
        self.cv = tk.Canvas(box, bg=CARD, highlightthickness=0, bd=0)
        self.cv.pack(fill="both", expand=True)
        self.lst = tk.Frame(self.cv, bg=CARD)
        win = self.cv.create_window((0, 0), window=self.lst, anchor="nw")
        self.lst.bind("<Configure>", lambda e: self.cv.configure(scrollregion=self.cv.bbox("all")))
        self.cv.bind("<Configure>", lambda e: self.cv.itemconfigure(win, width=e.width))
        self.q.trace_add("write", lambda *a: self.render())
        self.top.bind("<Escape>", lambda e: self.close())
        self.top.bind("<Up>", lambda e: self.move(-1))
        self.top.bind("<Down>", lambda e: self.move(1))
        self.top.bind("<Return>", lambda e: self.pick(self.sel))
        self.top.bind("<Button-1>", self.outside)
        self.top.bind("<MouseWheel>", lambda e: self.cv.yview_scroll(-1 * (e.delta // 120), "units"))
        self.render()
        try:
            self.top.attributes("-alpha", 0.0)
        except Exception:
            pass
        self.top.deiconify()
        self.top.lift()
        self.top.grab_set()
        self.ent.focus_force()
        fade(self.top, 0.0, 0.2)

    def outside(self, e):
        t = self.top
        if not (t.winfo_rootx() <= e.x_root <= t.winfo_rootx() + t.winfo_width() and t.winfo_rooty() <= e.y_root <= t.winfo_rooty() + t.winfo_height()):
            self.close()

    def close(self):
        self.app.picker = None
        try:
            self.top.grab_release()
            self.top.destroy()
        except Exception:
            pass

    def set_repos(self, repos):
        self.repos, self.loading = repos, False
        if self.top.winfo_exists():
            self.render()

    def paint(self, i, on):
        if 0 <= i < len(self.rows):
            fr, ws, bar = self.rows[i]
            col = HOVER if on else CARD
            fr.config(bg=col)
            for w in ws:
                w.config(bg=col)
            bar.config(bg=ACC if on else col)

    def move(self, d):
        if self.items:
            self.paint(self.sel, False)
            self.sel = (self.sel + d) % len(self.items)
            self.paint(self.sel, True)
            self.cv.yview_moveto(max(0.0, (self.sel - 3) / max(1, len(self.items))))

    def pick(self, i):
        if not (0 <= i < len(self.items)):
            return
        kind, d = self.items[i]
        self.close()
        if kind == "new":
            self.app.new_repo()
        else:
            self.app.set_repo(d["url"] if kind == "repo" else f"https://github.com/{d}.git")

    def render(self):
        for c in self.lst.winfo_children():
            c.destroy()
        q = self.q.get().strip()
        ql = q.lower()
        self.items, self.rows = [("new", None)], []
        slug = norm_slug(q, self.app.cfg.get("login", "")) if "/" in q else None
        if slug and slug.lower() not in {r["name"].lower() for r in self.repos}:
            self.items.append(("use", slug))
        self.items += [("repo", r) for r in self.repos if ql in r["name"].lower() or ql in r["desc"].lower()][:80]
        for i, (kind, d) in enumerate(self.items):
            self.row(i, kind, d)
        if self.loading:
            lbl(self.lst, "Loading repositories…", fg=MUTED, bg=CARD).pack(pady=S(14))
        elif len(self.items) == 1 and ql:
            lbl(self.lst, "Nothing found", fg=MUTED, bg=CARD).pack(pady=S(14))
        self.count.config(text=str(len(self.repos)))
        self.sel = min(self.sel, len(self.items) - 1) if self.sel else (1 if len(self.items) > 1 else 0)
        self.paint(self.sel, True)

    def row(self, i, kind, d):
        fr = tk.Frame(self.lst, bg=CARD, cursor="hand2")
        fr.pack(fill="x", pady=1)
        bar = tk.Frame(fr, bg=CARD, width=S(3))
        bar.pack(side="left", fill="y")
        ws = []
        if kind == "repo":
            ic = tk.Label(fr, text="🔒" if d["private"] else "📁", bg=CARD, fg=MUTED, font=("Segoe UI Emoji", 13))
            mid = tk.Frame(fr, bg=CARD)
            n = tk.Label(mid, text=d["name"], bg=CARD, fg=FG, font=FONT_B, anchor="w")
            ds = tk.Label(mid, text=(d["desc"] or "")[:80], bg=CARD, fg=MUTED, font=FONT_S, anchor="w")
            badge = tk.Label(fr, text=T("Private" if d["private"] else "Public"), bg="#1F1F1F", fg=("#F59E0B" if d["private"] else OK), font=FONT_S, padx=S(8), pady=S(2))
            dt = tk.Label(fr, text=d["pushed"][:10], bg=CARD, fg=MUTED, font=FONT_S)
            ic.pack(side="left", padx=(S(10), S(10)), pady=S(8))
            mid.pack(side="left", fill="x", expand=True)
            n.pack(fill="x")
            ds.pack(fill="x")
            dt.pack(side="right", padx=S(10))
            badge.pack(side="right")
            ws = [ic, mid, n, ds, dt]
        else:
            txt = "Create new repository" if kind == "new" else f"{T('Use')} {d}"
            ic = tk.Label(fr, text="＋" if kind == "new" else "→", bg=CARD, fg=ACCL, font=FONT_T)
            t = tk.Label(fr, text=T(txt) if kind == "new" else txt, bg=CARD, fg=ACCL, font=FONT_B, anchor="w")
            ic.pack(side="left", padx=(S(12), S(10)), pady=S(11))
            t.pack(side="left")
            ws = [ic, t]
        self.rows.append((fr, ws, bar))
        bind_tree(fr, "<Button-1>", lambda e, i=i: self.pick(i))
        bind_tree(fr, "<Enter>", lambda e, i=i: (self.paint(self.sel, False), setattr(self, "sel", i), self.paint(i, True)))


class Splash:
    """Анимированная заставка: рисуется логотип </>, параллельно проверяются обновления."""

    def __init__(self, app):
        self.app, self.info, self.done, self.fading, self.err = app, None, False, False, False
        self.top = tk.Toplevel(app.root)
        self.top.overrideredirect(True)
        self.top.configure(bg=ACC)
        self.w, self.h = S(540), S(330)
        center(self.top, self.w, self.h)
        fr = tk.Frame(self.top, bg=BG)
        fr.pack(fill="both", expand=True, padx=1, pady=1)
        self.cv = tk.Canvas(fr, bg=BG, highlightthickness=0, bd=0)
        self.cv.pack(fill="both", expand=True)
        self.t0 = time.time()
        threading.Thread(target=self.check, daemon=True).start()
        try:
            self.top.attributes("-alpha", 0.0)
        except Exception:
            pass
        self.top.lift()
        self.tick()

    def check(self):
        try:
            self.info = check_update(self.app.update_repo(), self.app.token)
        except Exception:
            self.info, self.err = None, True
        self.done = True

    @staticmethod
    def part(pts, t):
        """Часть ломаной линии: от начала до доли t (для эффекта «рисования»)."""
        if t <= 0:
            return []
        segs = list(zip(pts, pts[1:]))
        ln = [((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5 for a, b in segs]
        want, out = min(1.0, t) * sum(ln), [pts[0]]
        for (a, b), l in zip(segs, ln):
            if want >= l:
                out.append(b)
                want -= l
            else:
                k = want / l if l else 0
                out.append((a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k))
                break
        return out

    def tick(self):
        el = time.time() - self.t0
        p = min(1.0, el / 2.0)
        cv, w, h = self.cv, self.w, self.h
        cv.delete("all")
        try:
            self.top.attributes("-alpha", min(1.0, el / 0.35) if not self.fading else max(0.0, 1.0 - (el - self.fade_t) / 0.3))
        except Exception:
            pass
        cx, cy, s = w / 2, h * 0.34, S(46)
        for pts, a, b in (([(-0.5, -0.5), (-1.1, 0), (-0.5, 0.5)], 0.0, 0.4), ([(0.5, -0.5), (1.1, 0), (0.5, 0.5)], 0.2, 0.6), ([(0.22, -0.7), (-0.22, 0.7)], 0.4, 0.8)):
            line = [(cx + x * s * 1.5, cy + y * s * 1.5) for x, y in pts]
            seg = self.part(line, (p - a) / (b - a))
            if len(seg) > 1:
                cv.create_line(*[c for pt in seg for c in pt], fill=mix(ACC, ACCL, p), width=S(9), capstyle="round", joinstyle="round")
        k = max(0.0, min(1.0, (p - 0.55) / 0.3))
        cv.create_text(w / 2 - S(18), h * 0.64, text="Code2", fill=mix(BG, FG, k), font=("Segoe UI", 26, "bold"), anchor="e")
        cv.create_text(w / 2 - S(14), h * 0.64, text="APK", fill=mix(BG, ACCL, k), font=("Segoe UI", 26, "bold"), anchor="w")
        cv.create_text(w / 2, h * 0.76, text=T("Your Code. Android App."), fill=mix(BG, MUTED, k), font=FONT)
        bw, by = S(260), h - S(46)
        rr(cv, w / 2 - bw / 2, by, w / 2 + bw / 2, by + S(5), S(3), fill=LINE, outline="")
        fill = bw * (0.08 + 0.92 * p) if not self.done else bw
        rr(cv, w / 2 - bw / 2, by, w / 2 - bw / 2 + max(S(6), fill), by + S(5), S(3), fill=ACC, outline="")
        cv.create_text(w / 2, by + S(20), text=T("Starting…" if self.done else "Checking for updates…"), fill=MUTED, font=FONT_S)
        if not self.fading and ((el >= 2.0 and self.done) or el > 7.0):
            self.fading, self.fade_t = True, el
        if self.fading and el - self.fade_t >= 0.3:
            self.top.destroy()
            return self.app.reveal(self.info, self.err)
        self.top.after(16, self.tick)


class App:
    def __init__(self):
        enable_dpi()
        self.root = tk.Tk()
        self.root.withdraw()
        SC[0] = max(1.0, self.root.winfo_fpixels("1i") / 96.0)
        self.root.title("Code2APK")
        self.root.configure(bg=BG)
        for p in (getattr(sys, "_MEIPASS", ""), os.path.dirname(os.path.abspath(__file__))):
            try:
                self.root.iconphoto(True, tk.PhotoImage(file=os.path.join(p, "icon.png")))
                break
            except Exception:
                pass
        style_ttk()
        self.cfg, self.token = load_cfg(), load_token()
        self.files, self.excl, self.busy, self.repos, self.picker = {}, set(), False, [], None
        self._rep, self.proj_name, self.q = False, "project", queue.Queue()
        sv = tk.StringVar
        self.repo, self.msg_v, self.name, self.ver, self.pkg, self.icon = (sv(value=self.cfg.get("repo", "")), sv(), sv(value="My App"),
                                                                           sv(value=self.cfg.get("ver", "1.0.0")), sv(), sv())
        self.clean, self.splash, self.full = tk.BooleanVar(value=False), tk.BooleanVar(value=self.cfg.get("splash", True)), tk.BooleanVar(value=self.cfg.get("full", False))
        self.note, self.proj = sv(), sv(value=T("No project selected"))
        self.upd_state, self.upd_info = "", None
        self.build_ui()
        for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.root.bind_all(ev, lambda e: self.side.wheel(e), add="+")
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.pump()
        Splash(self)

    def update_repo(self):
        return (self.cfg.get("update_repo") or BUILD_REPO or "").strip()

    def reveal(self, info, err=False):
        self.upd_info = info
        self.upd_state = "update" if info else ("" if err or not (BUILD and self.update_repo()) else "latest")
        w, h = fit(self.root, S(1120), S(820))
        self.root.minsize(min(S(980), w), min(S(560), h))
        try:
            self.root.attributes("-alpha", 0.0)
        except Exception:
            pass
        self.root.deiconify()
        fade(self.root, 0.0, 0.15)
        self.show_upd_badge()
        if info:
            self.updates()
        elif not self.token:
            self.settings()

    def mainloop(self):
        self.root.mainloop()

    # ── построение окна ──
    def build_ui(self):
        r = self.root
        for c in r.winfo_children():
            if not isinstance(c, tk.Toplevel):
                c.destroy()
        head = tk.Frame(r, bg=BG)
        head.pack(fill="x", padx=S(26), pady=(S(18), S(10)))
        lg = tk.Frame(head, bg=BG)
        lg.pack(side="left")
        tk.Label(lg, text="</> Code2", bg=BG, fg=FG, font=("Segoe UI", 20, "bold")).pack(side="left")
        tk.Label(lg, text="APK", bg=BG, fg=ACCL, font=("Segoe UI", 20, "bold")).pack(side="left")
        if BUILD:
            tk.Label(lg, text=f"  build {BUILD}", bg=BG, fg=MUTED, font=FONT_S).pack(side="left", pady=(S(8), 0))
        self.upd_l = tk.Label(lg, bg=BG, font=FONT_S, cursor="hand2")
        self.upd_l.pack(side="left", padx=S(10), pady=(S(8), 0))
        self.upd_l.bind("<Button-1>", lambda e: self.updates())
        self.show_upd_badge()
        Btn(head, "Settings", self.settings, width=120, bg=BG).pack(side="right")
        Btn(head, "Devices", self.devices, width=120, bg=BG).pack(side="right", padx=S(8))
        Btn(head, "EN" if RU_ON else "RU", self.toggle_lang, width=56, bg=BG, raw=True).pack(side="right")
        bt = tk.Frame(r, bg=BG)
        bt.pack(side="bottom", fill="x", padx=S(26), pady=S(14))
        body = tk.Frame(r, bg=BG)
        body.pack(fill="both", expand=True, padx=S(26))
        body.columnconfigure(0, weight=5, uniform="c")
        body.columnconfigure(1, weight=4, uniform="c")
        body.rowconfigure(0, weight=1)
        # 1. проект
        pc, pb = card(body, 1, "Project")
        pc.grid(row=0, column=0, sticky="nsew", padx=(0, S(8)))
        row = tk.Frame(pb, bg=CARD)
        row.pack(fill="x")
        Btn(row, "Select folder…", self.pick_dir, "primary", 150).pack(side="left")
        Btn(row, "Select ZIP…", self.pick_zip, width=130).pack(side="left", padx=S(8))
        Btn(row, "None", lambda: self.mark(True), width=70).pack(side="right")
        Btn(row, "All", lambda: self.mark(False), width=70).pack(side="right", padx=S(8))
        tk.Label(pb, textvariable=self.proj, bg=CARD, fg=MUTED, font=FONT_S, anchor="w").pack(fill="x", pady=(S(10), S(6)))
        lbl(pb, "Double-click a file to include or exclude it", fg=MUTED, font=FONT_S, bg=CARD).pack(side="bottom", anchor="w", pady=(S(6), 0))
        tw = tk.Frame(pb, bg=CARD)
        tw.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(tw, columns=("use", "path", "size"), show="headings", selectmode="none", height=3, style="C.Treeview")
        for c, t, wd, st in (("use", "", 40, False), ("path", "File", 360, True), ("size", "KB", 80, False)):
            self.tree.heading(c, text=T(t), anchor="w")
            self.tree.column(c, width=S(wd), stretch=st, anchor="w")
        sb = ttk.Scrollbar(tw, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.tag_configure("off", foreground="#5A5A5A")
        self.tree.bind("<Double-1>", self.toggle)
        # правая колонка
        rc = tk.Frame(body, bg=BG)
        rc.grid(row=0, column=1, sticky="nsew", padx=(S(8), 0))
        act = tk.Frame(rc, bg=BG)
        act.pack(side="bottom", fill="x", pady=(S(10), 0))
        self.side = Scroll(rc)
        self.side.pack(fill="both", expand=True)
        rc = self.side.body
        gc, gb = card(rc, 2, "Repository")
        gc.pack(fill="x")
        sel = tk.Frame(gb, bg=LINE, padx=1, pady=1, cursor="hand2")
        sel.pack(fill="x")
        si = tk.Frame(sel, bg=FIELD)
        si.pack(fill="x")
        self.repo_l = tk.Label(si, bg=FIELD, fg=FG, font=FONT, anchor="w", padx=S(10), pady=S(9))
        self.repo_l.pack(side="left", fill="x", expand=True)
        tk.Label(si, text="▾", bg=FIELD, fg=MUTED, font=FONT_B, padx=S(10)).pack(side="right")
        bind_tree(sel, "<Button-1>", lambda e: self.open_picker(sel))
        bind_tree(sel, "<Enter>", lambda e: sel.config(bg=ACC))
        bind_tree(sel, "<Leave>", lambda e: sel.config(bg=LINE))
        self.repo.trace_add("write", lambda *a: self.show_repo())
        self.show_repo()
        tk.Label(gb, textvariable=self.note, bg=CARD, fg=MUTED, font=FONT_S, anchor="w", wraplength=S(430), justify="left").pack(fill="x", pady=(S(6), S(4)))
        lbl(gb, "Commit message", bg=CARD).pack(anchor="w", pady=(S(6), S(4)))
        w1, _ = entry(gb, self.msg_v)
        w1.pack(fill="x")
        sw = tk.Frame(gb, bg=CARD)
        sw.pack(fill="x", pady=(S(12), 0))
        Switch(sw, self.clean).pack(side="left")
        col = tk.Frame(sw, bg=CARD)
        col.pack(side="left", padx=S(10))
        lbl(col, "Replace all repository contents", bg=CARD).pack(anchor="w")
        lbl(col, "Removes files that are not in the project", fg=MUTED, font=FONT_S, bg=CARD).pack(anchor="w")
        ac, ab = card(rc, 3, "APK options", "only for «Build APK»")
        ac.pack(fill="x", pady=(S(12), 0))
        for lab, v in (("App name", self.name), ("Version", self.ver), ("Package (empty = auto)", self.pkg)):
            lbl(ab, lab, bg=CARD).pack(anchor="w", pady=(S(4), S(3)))
            ew, _ = entry(ab, v)
            ew.pack(fill="x")
        ir = tk.Frame(ab, bg=CARD)
        ir.pack(fill="x", pady=(S(12), S(4)))
        Btn(ir, "Choose image…", self.pick_icon, width=150).pack(side="left")
        tk.Label(ir, textvariable=self.icon, bg=CARD, fg=MUTED, font=FONT_S, anchor="w").pack(side="left", padx=S(10))
        for lab, v in (("Splash screen", self.splash), ("Full screen", self.full)):
            rw = tk.Frame(ab, bg=CARD)
            rw.pack(fill="x", pady=S(4))
            Switch(rw, v).pack(side="left")
            lbl(rw, lab, bg=CARD).pack(side="left", padx=S(10))
        self.b1 = Btn(act, "Upload files only", lambda: self.go_push(False), width=300, height=42, bg=BG)
        self.b1.pack(fill="x")
        self.b2 = Btn(act, "Build APK", lambda: self.go_push(True), "primary", 300, 46, bg=BG)
        self.b2.pack(fill="x", pady=(S(10), 0))
        self.bar = Bar(bt)
        self.bar.pack(fill="x")
        self.logbox = tk.Text(bt, height=5, bg=CARD, fg=FG, relief="flat", state="disabled", font=("Consolas", 10), bd=0, padx=S(12), pady=S(8), highlightthickness=1, highlightbackground=LINE)
        self.logbox.pack(fill="x", pady=(S(10), 0))
        for tg, cl in (("ok", OK), ("err", ERR), ("dim", MUTED)):
            self.logbox.tag_configure(tg, foreground=cl)
        self.refresh()

    def show_repo(self):
        s = self.repo.get().strip()
        slug = norm_slug(s, self.cfg.get("login", "")) if s else None
        self.repo_l.config(text=slug or T("Choose a repository…"), fg=FG if slug else MUTED)

    def toggle_lang(self):
        global RU_ON
        RU_ON = not RU_ON
        self.cfg["ru"] = RU_ON
        self.save_cfg()
        self.proj.set(T("No project selected") if not self.files else self.proj.get())
        self.build_ui()

    # ── служебное ──
    def log(self, s, replace=False):
        self.q.put(("log", s, replace))

    def prog(self, x):
        self.q.put(("prog", x))

    def pump(self):
        try:
            while True:
                m = self.q.get_nowait()
                k = m[0]
                if k == "log":
                    lb = self.logbox
                    lb.config(state="normal")
                    if m[2] and self._rep:
                        lb.delete("end-2l", "end-1l")
                    self._rep = m[2]
                    lb.insert("end", T(m[1]) + "\n", "ok" if m[1].startswith("✔") else "err" if m[1].startswith("✖") else "")
                    lb.see("end")
                    lb.config(state="disabled")
                elif k == "prog":
                    self.bar.set(m[1])
                elif k == "repos":
                    self.repos = m[1]
                    if self.picker:
                        self.picker.set_repos(m[1])
                elif k == "repo":
                    self.repo.set(m[1])
                elif k == "note":
                    self.note.set(T(m[1]))
                elif k == "idle":
                    self.busy = False
                    self.b1.enable(True)
                    self.b2.enable(True)
                elif k == "open" and os.name == "nt":
                    os.startfile(m[1])
                elif k == "dev":
                    try:
                        self.dev_fill(*m[1])
                    except Exception:
                        pass
                elif k == "upd":
                    self.upd_cb(m[1])
                elif k == "call":
                    m[1]()
        except queue.Empty:
            pass
        self.root.after(100, self.pump)

    def go(self, fn):
        if self.busy:
            return
        self.busy = True
        self.b1.enable(False)
        self.b2.enable(False)
        self.bar.set(0)

        def run():
            try:
                fn()
            except Exception as e:
                self.log("✖ " + str(e))
            finally:
                self.q.put(("idle",))
        threading.Thread(target=run, daemon=True).start()

    def msg(self, title, text, confirm=False, danger=False):
        d = Dialog(self, title, 470)
        res = [False]
        lbl(d.pad, title, font=FONT_T, bg=CARD, fg=ERR if danger else FG).pack(anchor="w")
        lbl(d.pad, text, fg=MUTED, bg=CARD, wraplength=S(420), justify="left").pack(anchor="w", pady=(S(8), S(16)))
        bt = tk.Frame(d.pad, bg=CARD)
        bt.pack(fill="x")

        def done(v):
            res[0] = v
            d.close()
        Btn(bt, "Continue" if confirm else "OK", lambda: done(True), "danger" if danger else "primary", 120).pack(side="right")
        if confirm:
            Btn(bt, "Cancel", lambda: done(False), width=110).pack(side="right", padx=S(8))
        d.show()
        d.top.wait_window()
        return res[0]

    # ── проект ──
    def pick_dir(self):
        p = filedialog.askdirectory(title=T("Select folder…"), parent=self.root)
        p and self.load(p)

    def pick_zip(self):
        p = filedialog.askopenfilename(title=T("Select ZIP…"), filetypes=[("ZIP", "*.zip")], parent=self.root)
        p and self.load(p)

    def load(self, path):
        try:
            name, self.files = stage_from(path)
        except Exception as e:
            return self.msg("Error", str(e), danger=True)
        self.proj_name = name
        self.excl.clear()
        self.name.set(name)
        self.pkg.set("")
        self.refresh()

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        for rel, full in sorted(self.files.items()):
            off = rel in self.excl
            self.tree.insert("", "end", iid=rel, values=("✘" if off else "✔", rel, f"{os.path.getsize(full) / 1024:.1f}"), tags=("off",) if off else ())
        if self.files:
            tot = sum(os.path.getsize(f) for f in self.files.values())
            self.proj.set(T(f"{len(self.files) - len(self.excl)} of {len(self.files)} files · {tot / 1048576:.1f} MB"))

    def toggle(self, e):
        i = self.tree.identify_row(e.y)
        if i:
            self.excl ^= {i}
            self.refresh()

    def mark(self, none):
        self.excl = set(self.files) if none else set()
        self.refresh()

    def pick_icon(self):
        p = filedialog.askopenfilename(title=T("Choose image…"), filetypes=[("Images", "*.png *.jpg *.jpeg *.webp *.bmp")], parent=self.root)
        if p and os.path.getsize(p) <= 5 * 1024 * 1024:
            self.icon.set(p)

    # ── репозитории ──
    def open_picker(self, anchor):
        if self.picker or not self.need_token():
            return
        self.picker = RepoPicker(self, anchor)
        def load():
            try:
                self.q.put(("repos", GH(self.token).repos()))
            except Exception as e:
                self.log("✖ " + str(e))
                self.q.put(("repos", []))
        if self.token:
            threading.Thread(target=load, daemon=True).start()

    def set_repo(self, v):
        self.repo.set(v)
        self.save_cfg()
        slug = norm_slug(v, self.cfg.get("login", ""))
        def note():
            try:
                self.q.put(("note", GH(self.token).last_commit(slug)))
            except Exception:
                pass
        if slug and self.token:
            threading.Thread(target=note, daemon=True).start()

    def new_repo(self):
        if not self.need_token():
            return
        d = Dialog(self, "New repository", 480)
        lbl(d.pad, "New repository", font=FONT_T, bg=CARD).pack(anchor="w", pady=(0, S(10)))
        nm, ds, pv = tk.StringVar(value=self.name.get().strip().replace(" ", "-")), tk.StringVar(), tk.BooleanVar(value=True)
        for lab, v in (("Repository name", nm), ("Description (optional)", ds)):
            lbl(d.pad, lab, bg=CARD).pack(anchor="w", pady=(S(4), S(3)))
            e, _ = entry(d.pad, v)
            e.pack(fill="x")
        rw = tk.Frame(d.pad, bg=CARD)
        rw.pack(fill="x", pady=S(12))
        Switch(rw, pv).pack(side="left")
        lbl(rw, "Private repository", bg=CARD).pack(side="left", padx=S(10))
        bt = tk.Frame(d.pad, bg=CARD)
        bt.pack(fill="x")

        def create():
            name = nm.get().strip()
            if not re.fullmatch(r"[\w.-]+", name):
                return
            d.close()

            def job():
                full = GH(self.token).create_repo(name, pv.get(), ds.get())
                self.q.put(("repo", f"https://github.com/{full}.git"))
                self.q.put(("note", "New empty repository"))
                self.log(f"✔ Repository created: {full}")
            self.go(job)
        Btn(bt, "Create", create, "primary", 120).pack(side="right")
        Btn(bt, "Cancel", d.close, width=110).pack(side="right", padx=S(8))
        d.show()

    # ── настройки ──
    def save_cfg(self):
        self.cfg.update(repo=self.repo.get(), ver=self.ver.get(), splash=self.splash.get(), full=self.full.get(), ru=RU_ON)
        json.dump(self.cfg, open(CFG, "w", encoding="utf-8"))

    def need_token(self):
        if not self.token:
            self.settings()
        return bool(self.token)

    def settings(self):
        d = Dialog(self, "Settings", 500)
        lbl(d.pad, "Settings", font=FONT_T, bg=CARD).pack(anchor="w", pady=(0, S(8)))
        lg, tkv, up = tk.StringVar(value=self.cfg.get("login", "")), tk.StringVar(), tk.StringVar(value=self.cfg.get("update_repo", "") or BUILD_REPO)
        for lab, v, sh in (("GitHub login", lg, ""), ("Token (saved - leave empty to keep)" if self.token else "Token (repo + workflow)", tkv, "•"),
                           ("Update repository (user/repo)", up, "")):
            lbl(d.pad, lab, bg=CARD).pack(anchor="w", pady=(S(6), S(3)))
            e, _ = entry(d.pad, v, show=sh)
            e.pack(fill="x")
        lbl(d.pad, "Stored encrypted for your Windows account (DPAPI).", fg=MUTED, font=FONT_S, bg=CARD).pack(anchor="w", pady=(S(8), 0))
        lbl(d.pad, f"{T('Current build')}: {BUILD or '—'}", fg=MUTED, font=FONT_S, bg=CARD).pack(anchor="w")
        bt = tk.Frame(d.pad, bg=CARD)
        bt.pack(fill="x", pady=(S(14), 0))

        def save():
            t = tkv.get().strip() or self.token
            try:
                who = GH(t).user()
            except Exception as e:
                return self.msg("Error", str(e), danger=True)
            self.cfg["login"] = lg.get().strip() or who
            self.cfg["update_repo"] = up.get().strip()
            save_token(t)
            self.token = t
            self.save_cfg()
            self.show_repo()
            d.close()

        def remove():
            save_token("")
            self.token = ""
            d.close()

        def open_updates():
            d.close()
            self.updates()
        Btn(bt, "Save", save, "primary", 110).pack(side="right")
        Btn(bt, "Updates…", open_updates, width=140).pack(side="right", padx=S(8))
        if self.token:
            Btn(bt, "Remove token", remove, "danger", 140).pack(side="left")
        d.show()

    # ── обновления ──
    def show_upd_badge(self):
        txt, col = {"latest": ("✔ latest version", OK), "update": ("⬆ update available", ACCL), "commits": ("⏳ new commits", "#F59E0B")}.get(self.upd_state, ("", MUTED))
        self.upd_l.config(text=T(txt), fg=col)

    def updates(self):
        """Центр обновлений: статус, история всех коммитов, кнопка «Обновить»."""
        d = Dialog(self, "Updates", 800)
        P, slug = d.pad, self.update_repo()
        lbl(P, "Updates", font=("Segoe UI", 15, "bold"), bg=CARD).pack(anchor="w")
        banner = tk.Frame(P, bg=CARD2, highlightthickness=1, highlightbackground=LINE)
        banner.pack(fill="x", pady=(S(10), S(8)))
        ico = tk.Label(banner, bg=CARD2, font=("Segoe UI", 20))
        ico.pack(side="left", padx=S(14), pady=S(12))
        tx = tk.Frame(banner, bg=CARD2)
        tx.pack(side="left", fill="x", expand=True, padx=(0, S(12)))
        t1 = tk.Label(tx, bg=CARD2, fg=FG, font=FONT_T, anchor="w")
        t1.pack(fill="x")
        t2 = tk.Label(tx, bg=CARD2, fg=MUTED, font=FONT_S, anchor="w", justify="left", wraplength=S(640))
        t2.pack(fill="x")
        meta = f"{T('Repository')}: {slug or '—'}   ·   {T('Installed build')}: {BUILD or '—'}" + (f" ({BUILD_SHA[:7]})" if BUILD_SHA else "")
        tk.Label(P, text=meta, bg=CARD, fg=MUTED, font=FONT_S, anchor="w").pack(fill="x")
        lbl(P, "Commit history", font=FONT_B, bg=CARD).pack(anchor="w", pady=(S(12), S(4)))
        tw = tk.Frame(P, bg=CARD)
        tw.pack(fill="x")
        tree = ttk.Treeview(tw, columns=("m", "sha", "msg", "who", "date"), show="headings", height=10, selectmode="browse", style="C.Treeview")
        for c, t, wd in (("m", "", 100), ("sha", "Commit", 80), ("msg", "Message", 340), ("who", "Author", 130), ("date", "Date", 90)):
            tree.heading(c, text=T(t), anchor="w")
            tree.column(c, width=S(wd), anchor="w", stretch=(c == "msg"))
        sb = ttk.Scrollbar(tw, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        tree.pack(side="left", fill="x", expand=True)
        tree.tag_configure("new", foreground=OK)
        tree.tag_configure("cur", foreground=ACCL)
        bar, status = Bar(P), tk.StringVar()
        stl = tk.Label(P, textvariable=status, bg=CARD, fg=MUTED, font=FONT_S, anchor="w")
        bt = tk.Frame(P, bg=CARD)
        bt.pack(fill="x", pady=(S(12), 0))
        st = {"busy": False, "page": 1, "more": False, "rows": []}

        def banner_set(kind, title, sub=""):
            col = {"latest": OK, "update": ACCL, "commits": "#F59E0B", "error": ERR, "wait": MUTED}[kind]
            ico.config(text={"latest": "✔", "update": "⬆", "commits": "⏳", "error": "✖", "wait": "⟳"}[kind], fg=col)
            t1.config(text=T(title))
            t2.config(text=sub)
            banner.config(highlightbackground=col)
            upd_btn.enable(kind == "update")

        def fill():
            tree.delete(*tree.get_children())
            cur = next((i for i, x in enumerate(st["rows"]) if BUILD_SHA and x["sha"] == BUILD_SHA), None)
            for i, x in enumerate(st["rows"]):
                tag, mark = ("new", T("new")) if cur is not None and i < cur else ("cur", T("installed")) if i == cur else ("", "")
                tree.insert("", "end", values=(mark, x["sha"][:7], x["msg"], x["author"], x["date"]), tags=(tag,) if tag else ())
            if st["more"]:
                more_btn.pack(side="left", padx=(S(8), 0))
            else:
                more_btn.pack_forget()

        def done(res):
            st["busy"] = False
            if not d.top.winfo_exists():
                return
            if res[0] == "err":
                return banner_set("error", "Could not check for updates", res[1])
            _, kind, info, cm, more = res
            st.update(rows=list(cm), page=1, more=more)
            fill()
            self.upd_state, self.upd_info = kind, info
            self.show_upd_badge()
            if kind == "update":
                banner_set("update", "Update available", f"{T('Build')} {BUILD or '?'} → {info['num']}\n{(info['notes'] or '').strip()[:240]}")
            elif kind == "commits":
                banner_set("commits", "New commits exist, the build is not published yet", T("Wait until GitHub finishes the build, then check again"))
            else:
                banner_set("latest", "You have the latest version", f"{T('Build')} {BUILD or '—'}")

        def check():
            if st["busy"]:
                return
            if not slug:
                return banner_set("error", "Update repository is not set", "")
            st["busy"] = True
            banner_set("wait", "Checking for updates…", "")

            def run():
                try:
                    res = ("ok",) + update_status(slug, self.token)
                except Exception as e:
                    res = ("err", str(e))
                self.q.put(("call", lambda: done(res)))
            threading.Thread(target=run, daemon=True).start()

        def more():
            if st["busy"]:
                return
            st["busy"] = True

            def run():
                try:
                    cm, mo = fetch_commits(slug, self.token, st["page"] + 1)
                    st["page"] += 1
                    st["rows"] += cm
                    st["more"] = mo
                except Exception as e:
                    self.log("✖ " + str(e))

                def fin():
                    st["busy"] = False
                    if d.top.winfo_exists():
                        fill()
                self.q.put(("call", fin))
            threading.Thread(target=run, daemon=True).start()

        def go():
            if st["busy"] or not self.upd_info:
                return
            st["busy"] = True
            upd_btn.enable(False)
            bar.pack(fill="x", pady=(S(10), S(4)), before=bt)
            stl.pack(fill="x", before=bt)

            def cb(p):
                bar.set(p)
                status.set(f"{T('Downloading')}… {int(p * 100)}%")
            self.upd_cb = cb

            def run():
                try:
                    apply_update(self.upd_info, self.token, lambda a, b: self.q.put(("upd", a / b if b else 0)))
                    self.q.put(("call", d.close))
                except Exception as e:
                    st["busy"] = False
                    self.log(f"✖ {T('Update failed')}: {e}")
                    self.q.put(("call", lambda: (upd_btn.enable(True), status.set(f"{T('Update failed')}: {e}"))))
            threading.Thread(target=run, daemon=True).start()
        upd_btn = Btn(bt, "Update now", go, "primary", 160)
        upd_btn.pack(side="right")
        Btn(bt, "Close", d.close, width=100).pack(side="right", padx=S(8))
        Btn(bt, "Check again", check, width=150).pack(side="left")
        more_btn = Btn(bt, "Show more", more, width=130)
        banner_set("wait", "Checking for updates…", "")
        d.show()
        check()

    # ── устройства ──
    def dev_id(self):
        if "did" not in self.cfg:
            self.cfg["did"] = uuid.uuid4().hex[:8]
            self.save_cfg()
        return self.cfg["did"]

    def devices(self):
        if not self.need_token():
            return
        w = tk.Toplevel(self.root)
        w.title(T("Devices"))
        w.configure(bg=BG)
        fit(w, S(760), S(620))
        pad = tk.Frame(w, bg=BG)
        pad.pack(fill="both", expand=True, padx=S(22), pady=S(18))
        lbl(pad, "Devices signed in to the same GitHub account (via private repo c2a-sync)", fg=MUTED, bg=BG).pack(anchor="w", pady=(0, S(8)))
        dv = ttk.Treeview(pad, columns=("n", "p", "s"), show="headings", height=6, selectmode="browse", style="C.Treeview")
        for c, t, wd in (("n", "Device", 300), ("p", "Platform", 140), ("s", "Last seen", 220)):
            dv.heading(c, text=T(t), anchor="w")
            dv.column(c, width=S(wd), anchor="w")
        dv.pack(fill="x")
        bar = tk.Frame(pad, bg=BG)
        bar.pack(fill="x", pady=S(10))
        inb = ttk.Treeview(pad, columns=("f", "w", "k"), show="headings", height=6, selectmode="browse", style="C.Treeview")
        for c, t, wd in (("f", "Inbox: file", 360), ("w", "From", 220), ("k", "KB", 80)):
            inb.heading(c, text=T(t), anchor="w")
            inb.column(c, width=S(wd), anchor="w")
        data = {"d": [], "i": []}

        def fill(devs, ins):
            data["d"], data["i"] = devs, ins
            dv.delete(*dv.get_children())
            inb.delete(*inb.get_children())
            for i, x in enumerate(devs):
                dv.insert("", "end", iid=str(i), values=(x[1], x[2], T(ago(x[3]))))
            for i, f in enumerate(ins):
                inb.insert("", "end", iid=str(i), values=(f[4], f[3], f"{f[1] / 1024:.1f}"))
        self.dev_fill = fill

        def bg(fn):
            def run():
                try:
                    fn()
                except Exception as e:
                    self.log("✖ " + str(e))
            threading.Thread(target=run, daemon=True).start()

        def sel(tv, key):
            s = tv.selection()
            return data[key][int(s[0])] if s else None

        def refresh():
            bg(lambda: self.q.put(("dev", sync_refresh(GH(self.token), self.dev_id(), socket.gethostname()))))

        def send_file():
            x = sel(dv, "d")
            p = x and filedialog.askopenfilename(parent=w)
            if p:
                bg(lambda: (sync_send(GH(self.token), x[0], socket.gethostname(), os.path.basename(p), open(p, "rb").read()), self.log(f"✔ Sent to {x[1]}")))

        def send_proj():
            x = sel(dv, "d")
            if not x or not self.files:
                return
            bo = io.BytesIO()
            with zipfile.ZipFile(bo, "w", zipfile.ZIP_DEFLATED) as z:
                for rel, full in self.files.items():
                    if rel not in self.excl:
                        z.write(full, rel)
            bg(lambda: (sync_send(GH(self.token), x[0], socket.gethostname(), self.proj_name + ".zip", bo.getvalue()), self.log(f"✔ Sent to {x[1]}")))

        def recv():
            f = sel(inb, "i")
            if not f:
                return
            dl = os.path.join(os.path.expanduser("~"), "Downloads")
            os.makedirs(dl, exist_ok=True)
            out = os.path.join(dl, f[4])

            def job():
                sync_receive(GH(self.token), self.dev_id(), f, out)
                self.log(f"✔ Saved: {out}")
                self.q.put(("dev", sync_refresh(GH(self.token), self.dev_id(), socket.gethostname())))
            bg(job)
        for t, fn, kd, wd in (("Refresh", refresh, "ghost", 110), ("Send file…", send_file, "ghost", 130), ("Send project ZIP", send_proj, "ghost", 170)):
            Btn(bar, t, fn, kd, wd, bg=BG).pack(side="left", padx=(0, S(8)))
        Btn(pad, "Download", recv, "primary", 200, 42, bg=BG).pack(side="bottom", fill="x", pady=(S(12), 0))
        inb.pack(fill="both", expand=True)
        refresh()

    # ── заливка / сборка ──
    def go_push(self, apk):
        if not self.need_token():
            return
        if not self.files:
            return self.msg("Code2APK", "Select a folder or ZIP first.")
        slug = norm_slug(self.repo.get(), self.cfg.get("login", ""))
        if not slug:
            return self.msg("Repository", "Choose or enter a repository, e.g. https://github.com/USER/REPO.git")
        if self.clean.get() and not self.msg("Replace", f"ALL other files in {slug} will be removed. Continue?", confirm=True, danger=True):
            return
        items = {}
        for rel, full in self.files.items():
            if rel in self.excl:
                continue
            nm = rel.rsplit("/", 1)[-1]
            if nm == ".env" or nm.endswith((".pem", ".jks", ".keystore")):
                return self.msg("Sensitive file", f"{rel}\nExclude it (double-click) and try again.", danger=True)
            items[rel] = (os.path.getsize(full), (lambda f=full: open(f, "rb").read()))
        if not items:
            return self.msg("Code2APK", "No files selected.")
        name, ver = self.name.get().strip() or "My App", self.ver.get().strip()
        if apk:  # сборщик добавляется ТОЛЬКО в режиме APK
            pkg = self.pkg.get().strip()
            if not pkg:
                x = re.sub(r"[^a-z0-9]", "", name.lower()) or "app"
                pkg = "com.c2a." + ("a" + x if x[0].isdigit() else x)
            if not re.fullmatch(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+", pkg) or not re.fullmatch(r"[0-9A-Za-z._-]+", ver):
                return self.msg("APK", "Package must look like com.name.app; version: letters, digits, . _ -")
            icon = self.icon.get()
            for rel, full in builder_items().items():
                items[rel] = (os.path.getsize(full), (lambda f=full: open(f, "rb").read()))
            cfg = json.dumps({"name": name, "package": pkg, "version": ver, "splash": self.splash.get(),
                              "fullscreen": self.full.get(), "icon": bool(icon)}).encode()
            items[".c2a/config.json"] = (len(cfg), lambda: cfg)
            if icon:
                items[".c2a/icon.img"] = (os.path.getsize(icon), (lambda: open(icon, "rb").read()))
        msg = self.msg_v.get().strip() or ("Add project + APK builder (Code2APK)" if apk else "Upload via Code2APK")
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

    def close(self):
        try:
            self.save_cfg()
        except Exception:
            pass
        os._exit(0)  # ничего не остаётся работать в фоне после закрытия окна


if __name__ == "__main__":
    App().mainloop()
