"""AI Arcade launcher (Player build).

Opens a small window, asks for the model settings on first run, starts the three games and the
gateway on 127.0.0.1, then opens the browser. Closing the window stops every game.
Standard library only, so it runs on the bundled Python with nothing else installed.

Player data (settings, database, logs) lives in the player's own data folder, never next to the
program, so installing a new version keeps it:
    Windows  %LOCALAPPDATA%\\AI Arcade
    Linux    ~/.local/share/ai-arcade
"""
import ctypes
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import tkinter as tk
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path
from tkinter import messagebox, ttk

APP = Path(__file__).resolve().parents[1]           # app/ when installed; the repository when developing
ROOT = APP.parent if (APP.parent / "libs").is_dir() else APP   # the installed program folder
sys.path.insert(0, str(APP / "shared"))
import providers  # noqa: E402

TITLE = "AI Arcade"
VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip() if (ROOT / "VERSION").exists() else "dev"
GAMES = [("mystery", "Midnight Mansion"), ("kitchen", "Fridge Wars"), ("quiz", "Quiz Showdown")]
START_TIMEOUT_SECONDS = 240
PROVIDER_LABELS = {
    "openai": "OpenAI", "anthropic": "Anthropic (Claude)", "gemini": "Google Gemini", "mistral": "Mistral",
    "groq": "Groq", "deepseek": "DeepSeek", "openrouter": "OpenRouter", "ollama": "Ollama (on this computer, no key)",
    "openai_compatible": "Other OpenAI-compatible server",
}
DEFAULT_MODEL = {"openai": "gpt-6-luna"}
# Settings the developer's own shell might have; never passed on to the player's services.
DEV_SETTINGS = ("LLM_", "GMAIL_", "LANGFUSE_", "NUXT_", "DATABASE_URL", "REDIS_URL", "JWT_SECRET", "INTERNAL_SECRET",
                "MYSTERY_", "KITCHEN_URL", "QUIZ_URL", "RECORDER_FILE", "PRICE_", "MAILPIT_", "TRUSTED_PROXIES",
                "COOKIE_SECURE", "SITE_URL", "PASSWORD_RESET", "LOG_DIR", "TRACE_DIR", "SERVICE_NAME", "PYTHON")


# ---------- where things live ----------

def data_folder() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "AI Arcade"
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support" / "AI Arcade"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "ai-arcade"
    for sub in ("logs", "traces", "crewai"):
        (base / sub).mkdir(parents=True, exist_ok=True)
    return base


DATA = data_folder()
SETTINGS_FILE = DATA / "settings.json"
SECRETS_FILE = DATA / "secrets.json"
RUNNING_FILE = DATA / "running.json"


def private_write(path: Path, content: dict):
    """Write a JSON file only this user can read."""
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(content, indent=2), encoding="utf-8")
    if sys.platform != "win32":
        os.chmod(temp, 0o600)
    temp.replace(path)


def read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def load_secrets() -> dict:
    """Made on first run on this computer, never shipped in the installer."""
    saved = read_json(SECRETS_FILE)
    if not saved.get("jwt_secret") or not saved.get("internal_secret"):
        saved = {"jwt_secret": secrets.token_urlsafe(48), "internal_secret": secrets.token_urlsafe(48)}
        private_write(SECRETS_FILE, saved)
    return saved


def settings_ready(settings: dict) -> bool:
    try:
        providers.resolve(as_env(settings))
        return True
    except providers.ProviderError:
        return False


def as_env(settings: dict) -> dict:
    return {"LLM_PROVIDER": settings.get("provider", ""), "LLM_MODEL": settings.get("model", ""),
            "LLM_API_KEY": settings.get("api_key", ""), "LLM_BASE_URL": settings.get("base_url", "")}


def plain(problem) -> str:
    """Provider errors are written for developers (.env names); say it the player's way."""
    return (str(problem).replace("LLM_API_KEY in .env", "an API key").replace("in .env", "")
            .replace("LLM_PROVIDER=", "").replace("LLM_MODEL", "The model name").replace("LLM_BASE_URL", "a server address")
            .replace("Set it to", "Type").strip())


# ---------- the key test ----------

def test_model(settings: dict) -> tuple[bool, str]:
    """Ask the model for one word. Returns (worked, plain message). Never shows the key."""
    try:
        url, key, model = providers.chat_completions_url(as_env(settings))
    except providers.ProviderError as problem:
        return False, plain(problem)
    body = json.dumps({"model": model, "messages": [{"role": "user", "content": "Reply with the word OK."}]}).encode()
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, body, headers), timeout=30) as reply:
            json.loads(reply.read().decode("utf-8"))
        return True, "The key works. The model answered."
    except urllib.error.HTTPError as problem:
        if problem.code in (401, 403):
            return False, "The provider refused this key. Check you copied all of it."
        if problem.code == 404:
            return False, "The provider does not know this model name. Check the spelling on its website."
        if problem.code == 429:
            return False, "The key was accepted, but the account has no credit or hit a limit. Check the billing page."
        return False, f"The provider answered with an error ({problem.code}). Check the model name and key."
    except (urllib.error.URLError, TimeoutError, OSError):
        if settings.get("provider") == "ollama":
            return False, "Could not reach Ollama. Is the Ollama app running on this computer?"
        return False, "Could not reach the provider. Check your internet connection."
    except ValueError:
        return False, "The provider answered, but not in the expected format. Check the address."


# ---------- starting the games ----------

def free_port(preferred: int) -> int:
    for port in (preferred, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            try:
                probe.bind(("127.0.0.1", port))
                return probe.getsockname()[1]
            except OSError:
                continue
    raise RuntimeError("No free port on this computer")


INSTALLED = (ROOT / "libs").is_dir()


def runtime_python(service: str | None = None) -> str:
    """Installed: the bundled Python (with a console, even if the launcher runs windowless).
    Developing from the repository: each service's own environment, as scripts/start_dev uses."""
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe":
        exe = exe.with_name("python.exe")
    if INSTALLED or service is None:
        return str(exe)
    windows = sys.platform == "win32"
    candidates = [APP / ".venvs" / service / ("Scripts/python.exe" if windows else "bin/python")]
    conda = os.environ.get("CONDA_PREFIX")
    if conda:
        envs = Path(conda).parent if Path(conda).parent.name == "envs" else Path(conda) / "envs"
        candidates.append(envs / f"arcade-{service}" / ("python.exe" if windows else "bin/python"))
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    raise RuntimeError(f"No Python environment for {service}. Run scripts/setup_dev.py, "
                       f"or make the conda environment arcade-{service}.")


def clean_environment() -> dict:
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(DEV_SETTINGS)}
    env.update({"PYTHONNOUSERSITE": "1", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1",
                "LITELLM_LOCAL_MODEL_COST_MAP": "True", "CREWAI_DISABLE_TELEMETRY": "true",
                "CREWAI_TRACING_ENABLED": "false", "OTEL_SDK_DISABLED": "true", "ANONYMIZED_TELEMETRY": "False",
                "CREWAI_STORAGE_DIR": str(DATA / "crewai"), "LOG_DIR": str(DATA / "logs"),
                "TRACE_DIR": str(DATA / "traces")})
    return env


class KillWithLauncher:
    """Makes sure the games stop even if the launcher itself is killed."""

    def __init__(self):
        self.job = None
        if sys.platform == "win32":
            kernel = ctypes.windll.kernel32
            self.job = kernel.CreateJobObjectW(None, None)

            class Limits(ctypes.Structure):
                _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                            ("LimitFlags", ctypes.c_uint32), ("MinimumWorkingSetSize", ctypes.c_size_t),
                            ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", ctypes.c_uint32),
                            ("Affinity", ctypes.c_size_t), ("PriorityClass", ctypes.c_uint32),
                            ("SchedulingClass", ctypes.c_uint32)]

            class Extended(ctypes.Structure):
                _fields_ = [("Basic", Limits), ("Io", ctypes.c_uint64 * 6), ("ProcessMemoryLimit", ctypes.c_size_t),
                            ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                            ("PeakJobMemoryUsed", ctypes.c_size_t)]

            info = Extended()
            info.Basic.LimitFlags = 0x2000   # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            kernel.SetInformationJobObject(self.job, 9, ctypes.byref(info), ctypes.sizeof(info))

    def adopt(self, process: subprocess.Popen):
        if self.job:
            handle = ctypes.windll.kernel32.OpenProcess(0x1F0FFF, False, process.pid)
            ctypes.windll.kernel32.AssignProcessToJobObject(self.job, handle)
            ctypes.windll.kernel32.CloseHandle(handle)

    @staticmethod
    def linux_hook():
        if sys.platform.startswith("linux"):
            try:
                ctypes.CDLL("libc.so.6").prctl(1, 15)   # PR_SET_PDEATHSIG, SIGTERM
            except OSError:
                pass


class Services:
    def __init__(self, settings: dict):
        self.settings = settings
        self.processes = {}
        self.ports = {}
        self.keeper = KillWithLauncher()
        self.web_port = None

    def start(self, report):
        keys = load_secrets()
        env = clean_environment()
        env.update(as_env(self.settings))
        env["INTERNAL_SECRET"] = keys["internal_secret"]
        for number, (name, label) in enumerate(GAMES, start=1):
            port = free_port(8300 + number)
            self.ports[name] = port
            game_env = dict(env, SERVICE_NAME=name, PYTHONPATH=os.pathsep.join(
                [str(ROOT / "libs" / name), str(APP / "shared")]))
            if name == "mystery":
                game_env["MYSTERY_DB"] = str(DATA / "mystery_games.sqlite")
            self.launch(name, [runtime_python(name), "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(port),
                               "--no-server-header", "--log-level", "warning"], APP / name, game_env)
            report(name, "starting")

        self.web_port = free_port(3100)
        gmail = self.settings.get("gmail_address", "") and self.settings.get("gmail_app_password", "")
        gateway_env = dict(
            env, SERVICE_NAME="gateway",
            PYTHONPATH=os.pathsep.join([str(ROOT / "libs" / "gateway"), str(APP / "shared")]),
            DATABASE_URL="sqlite:///" + (DATA / "arcade.sqlite").as_posix(),
            REDIS_URL="memory://",                       # rate-limit counters in memory: one process
            JWT_SECRET=keys["jwt_secret"],
            TRUSTED_PROXIES="none",                      # the browser talks to us directly
            COOKIE_SECURE="true",
            SITE_URL=f"http://localhost:{self.web_port}",
            PASSWORD_RESET="on" if gmail else "off",
            GMAIL_ADDRESS=self.settings.get("gmail_address", "") if gmail else "",
            GMAIL_APP_PASSWORD=self.settings.get("gmail_app_password", "") if gmail else "",
            MYSTERY_URL=f"http://127.0.0.1:{self.ports['mystery']}",
            KITCHEN_URL=f"http://127.0.0.1:{self.ports['kitchen']}",
            QUIZ_URL=f"http://127.0.0.1:{self.ports['quiz']}",
        )
        self.launch("gateway", [runtime_python("gateway"), str(APP / "player" / "serve.py"), "--port", str(self.web_port),
                                "--pages", str(pages_folder())], APP / "gateway", gateway_env)
        report("gateway", "starting")
        private_write(RUNNING_FILE, {"port": self.web_port, "pid": os.getpid()})

    def launch(self, name, command, folder, env):
        console = open(DATA / "logs" / f"{name}.console.log", "w", encoding="utf-8")
        flags = 0x08000000 if sys.platform == "win32" else 0   # CREATE_NO_WINDOW
        process = subprocess.Popen(command, cwd=folder, env=env, stdout=console, stderr=subprocess.STDOUT,
                                   stdin=subprocess.DEVNULL, creationflags=flags,
                                   preexec_fn=KillWithLauncher.linux_hook if sys.platform.startswith("linux") else None)
        self.keeper.adopt(process)
        self.processes[name] = process

    def url(self):
        return f"http://localhost:{self.web_port}"

    def healthy(self, name) -> bool:
        port = self.web_port if name == "gateway" else self.ports[name]
        path = "/api/health" if name == "gateway" else "/health"
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=2) as reply:
                return reply.status == 200
        except (urllib.error.URLError, OSError):
            return False

    def stopped(self):
        return [name for name, process in self.processes.items() if process.poll() is not None]

    def stop(self):
        for process in self.processes.values():
            if process.poll() is None:
                process.terminate()
        deadline = time.time() + 8
        for process in self.processes.values():
            try:
                process.wait(max(0.1, deadline - time.time()))
            except subprocess.TimeoutExpired:
                process.kill()
        RUNNING_FILE.unlink(missing_ok=True)


def pages_folder() -> Path:
    built = ROOT / "web"
    if (built / "index.html").is_file():
        return built
    return APP / "web" / ".output" / "public"     # developing: after `npx nuxi generate` in web/


def pages_out_of_date() -> bool:
    """Developing only: the built pages are older than the page source, so a change would not show."""
    built = APP / "web" / ".output" / "public" / "index.html"
    if INSTALLED or not built.is_file():
        return False
    newest = max((f.stat().st_mtime for f in (APP / "web" / "app").rglob("*") if f.is_file()), default=0)
    return newest > built.stat().st_mtime


def already_running() -> str | None:
    running = read_json(RUNNING_FILE)
    if running.get("port"):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{running['port']}/api/health", timeout=2):
                return f"http://localhost:{running['port']}"
        except (urllib.error.URLError, OSError):
            pass
    return None


def add_to_linux_menu():
    """An AppImage is one file; put it in the applications menu the first time it runs."""
    appimage = os.environ.get("APPIMAGE")
    if not appimage or not sys.platform.startswith("linux"):
        return
    menu = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "applications"
    menu.mkdir(parents=True, exist_ok=True)
    icon = DATA / "ai-arcade.png"
    if (ROOT / "ai-arcade.png").exists():
        shutil.copyfile(ROOT / "ai-arcade.png", icon)
    (menu / "ai-arcade.desktop").write_text(
        "[Desktop Entry]\nType=Application\nName=AI Arcade\nComment=Three AI games\n"
        f"Exec=\"{appimage}\"\nIcon={icon}\nTerminal=false\nCategories=Game;\n", encoding="utf-8")


# ---------- the look: the same colours as the arcade's pages (web/app/assets/css/main.css) ----------

COLORS = {"bg": "#12121c", "panel": "#1c1c2b", "panel2": "#252538", "line": "#34344d", "text": "#ecebf5",
          "muted": "#a3a2bb", "accent": "#ffcf4a", "accent_hover": "#ffd96b", "accent_ink": "#231a00",
          "good": "#5fdc9b", "bad": "#ff7a7a"}
FONTS = {}


def apply_theme(root: tk.Tk):
    from tkinter import font as tkfont
    families = set(tkfont.families(root))
    body = next((f for f in ("Segoe UI", "Ubuntu", "Cantarell", "DejaVu Sans") if f in families), "TkDefaultFont")
    display = next((f for f in ("Trebuchet MS", "Segoe UI Semibold", "Ubuntu", "DejaVu Sans") if f in families), body)
    FONTS.update(body=(body, 10), bold=(body, 10, "bold"), small=(body, 9), title=(display, 20, "bold"),
                 section=(display, 12, "bold"))
    c = COLORS
    root.configure(bg=c["bg"])
    root.option_add("*TCombobox*Listbox.background", c["panel2"])
    root.option_add("*TCombobox*Listbox.foreground", c["text"])
    root.option_add("*TCombobox*Listbox.selectBackground", c["accent"])
    root.option_add("*TCombobox*Listbox.selectForeground", c["accent_ink"])
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", background=c["bg"], foreground=c["text"], font=FONTS["body"], bordercolor=c["line"],
                    lightcolor=c["line"], darkcolor=c["line"], troughcolor=c["panel2"], focuscolor=c["accent"])
    style.configure("TFrame", background=c["bg"])
    style.configure("Panel.TFrame", background=c["panel"])
    style.configure("TLabel", background=c["bg"], foreground=c["text"])
    style.configure("Panel.TLabel", background=c["panel"])
    style.configure("Muted.TLabel", foreground=c["muted"], font=FONTS["small"])
    style.configure("Title.TLabel", font=FONTS["title"], foreground=c["accent"])
    style.configure("Section.TLabel", font=FONTS["section"], foreground=c["text"])
    for name, color in (("Ready", c["good"]), ("Starting", c["accent"]), ("Stopped", c["bad"])):
        style.configure(f"{name}.TLabel", background=c["panel"], foreground=color, font=FONTS["bold"])
    style.configure("TButton", background=c["panel2"], foreground=c["text"], borderwidth=1, relief="flat",
                    padding=(14, 7), font=FONTS["bold"])
    style.map("TButton", background=[("disabled", c["panel"]), ("active", c["line"])],
              foreground=[("disabled", c["muted"])])
    style.configure("Accent.TButton", background=c["accent"], foreground=c["accent_ink"], bordercolor=c["accent"])
    style.map("Accent.TButton", background=[("disabled", "#4a4535"), ("active", c["accent_hover"])],
              foreground=[("disabled", "#8a8570")])
    style.configure("TEntry", fieldbackground=c["panel2"], foreground=c["text"], insertcolor=c["text"], padding=6)
    style.map("TEntry", fieldbackground=[("disabled", c["panel"])], foreground=[("disabled", c["muted"])],
              bordercolor=[("focus", c["accent"])])
    style.configure("TCombobox", fieldbackground=c["panel2"], foreground=c["text"], background=c["panel2"],
                    arrowcolor=c["text"], padding=5)
    style.map("TCombobox", fieldbackground=[("readonly", c["panel2"])], foreground=[("readonly", c["text"])],
              selectbackground=[("readonly", c["panel2"])], selectforeground=[("readonly", c["text"])],
              bordercolor=[("focus", c["accent"])])


def icon_image(size_divisor=4):
    icon = ROOT / "ai-arcade.png"
    if not icon.exists():
        icon = APP / "player" / "assets" / "ai-arcade.png"
    return tk.PhotoImage(file=str(icon)).subsample(size_divisor) if icon.exists() else None


# ---------- the windows ----------

class SettingsWindow(tk.Toplevel):
    def __init__(self, parent, settings: dict, first_run: bool, on_save):
        super().__init__(parent)
        self.title("AI Arcade settings" if not first_run else "Welcome to AI Arcade")
        self.resizable(False, False)
        self.on_save = on_save
        self.transient(parent)
        self.configure(bg=COLORS["bg"])
        ttk.Label(self, text="Welcome to AI Arcade" if first_run else "Settings", style="Title.TLabel").grid(
            row=0, column=0, sticky="w", padx=22, pady=(18, 0))
        frame = ttk.Frame(self, padding=(22, 8, 22, 22))
        frame.grid(row=1, column=0, sticky="nsew")
        intro = ("Before the first game, AI Arcade needs a model to talk to. Pick your provider, type the model "
                 "name and paste your key. The key stays on this computer, in your own settings file.")
        ttk.Label(frame, text=intro, wraplength=460, justify="left").grid(row=0, column=0, columnspan=3, sticky="w")

        self.provider = tk.StringVar(value=PROVIDER_LABELS.get(settings.get("provider", "openai"), "OpenAI"))
        self.model = tk.StringVar(value=settings.get("model", DEFAULT_MODEL.get(settings.get("provider", "openai"), "")))
        self.key = tk.StringVar(value=settings.get("api_key", ""))
        self.base = tk.StringVar(value=settings.get("base_url", ""))
        self.email = tk.StringVar(value=settings.get("gmail_address", ""))
        self.app_password = tk.StringVar(value=settings.get("gmail_app_password", ""))
        self.status = tk.StringVar(value="")

        row = 1
        ttk.Label(frame, text="Model", style="Section.TLabel").grid(row=row, column=0, sticky="w", pady=(16, 4))
        rows = [("Provider", None), ("Model name", self.model), ("API key", self.key), ("Server address", self.base)]
        for label, variable in rows:
            row += 1
            ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", pady=3)
            if variable is None:
                box = ttk.Combobox(frame, textvariable=self.provider, values=list(PROVIDER_LABELS.values()),
                                   state="readonly", width=40)
                box.bind("<<ComboboxSelected>>", self.provider_changed)
                box.grid(row=row, column=1, columnspan=2, sticky="we")
            else:
                entry = ttk.Entry(frame, textvariable=variable, width=42, show="•" if variable is self.key else "")
                entry.grid(row=row, column=1, columnspan=2, sticky="we")
                if variable is self.base:
                    self.base_entry = entry
        row += 1
        self.hint = ttk.Label(frame, text="", style="Muted.TLabel", wraplength=460, justify="left")
        self.hint.grid(row=row, column=0, columnspan=3, sticky="w")
        row += 1
        self.test_button = ttk.Button(frame, text="Test key", command=self.test)
        self.test_button.grid(row=row, column=0, sticky="w", pady=6)
        self.status_label = ttk.Label(frame, textvariable=self.status, wraplength=330, justify="left")
        self.status_label.grid(row=row, column=1, columnspan=2, sticky="w")

        row += 1
        ttk.Label(frame, text="Forgot password (optional)", style="Section.TLabel").grid(
            row=row, column=0, columnspan=3, sticky="w", pady=(18, 4))
        row += 1
        ttk.Label(frame, text=("Add a Gmail address and an app password so players can reset a forgotten "
                               "password by email. Leave empty to turn password reset off."),
                  style="Muted.TLabel", wraplength=460, justify="left").grid(row=row, column=0, columnspan=3, sticky="w")
        for label, variable in (("Gmail address", self.email), ("App password", self.app_password)):
            row += 1
            ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", pady=3)
            ttk.Entry(frame, textvariable=variable, width=42, show="•" if variable is self.app_password else "").grid(
                row=row, column=1, columnspan=2, sticky="we")

        row += 1
        buttons = ttk.Frame(frame)
        buttons.grid(row=row, column=0, columnspan=3, sticky="e", pady=(20, 0))
        ttk.Button(buttons, text="Cancel", command=self.cancel).pack(side="right", padx=(8, 0))
        ttk.Button(buttons, text="Save and start" if first_run else "Save and restart", style="Accent.TButton",
                   command=self.save).pack(side="right")
        self.protocol("WM_DELETE_WINDOW", self.cancel)
        self.provider_changed()
        self.grab_set()

    def provider_name(self) -> str:
        label = self.provider.get()
        return next((name for name, text in PROVIDER_LABELS.items() if text == label), "openai")

    def provider_changed(self, _event=None):
        name = self.provider_name()
        needs_base = name in ("ollama", "openai_compatible")
        self.base_entry.configure(state="normal" if needs_base else "disabled")
        if not self.model.get() and name in DEFAULT_MODEL:
            self.model.set(DEFAULT_MODEL[name])
        hints = {
            "ollama": "No key needed. Install Ollama, download a model (for example in the Ollama app), and type its "
                      "name. Leave the server address empty for the usual http://localhost:11434.",
            "openai_compatible": "Type the server's address, for example http://localhost:1234/v1 for LM Studio. "
                                 "A key is only needed if the server asks for one.",
        }
        self.hint.configure(text=hints.get(name, "Find the model name and create a key on the provider's website."))

    def collected(self) -> dict:
        return {"provider": self.provider_name(), "model": self.model.get().strip(), "api_key": self.key.get().strip(),
                "base_url": self.base.get().strip(), "gmail_address": self.email.get().strip(),
                "gmail_app_password": self.app_password.get().replace(" ", "").strip()}

    def test(self):
        self.status.set("Testing…")
        self.test_button.configure(state="disabled")
        settings = self.collected()

        def work():
            worked, message = test_model(settings)
            self.after(0, lambda: self.tested(worked, message))

        threading.Thread(target=work, daemon=True).start()

    def tested(self, worked, message):
        self.test_button.configure(state="normal")
        self.status.set(("✔ " if worked else "✘ ") + message)
        self.status_label.configure(foreground=COLORS["good"] if worked else COLORS["bad"])

    def save(self):
        settings = self.collected()
        try:
            providers.resolve(as_env(settings))
        except providers.ProviderError as problem:
            messagebox.showerror(TITLE, plain(problem), parent=self)
            return
        if bool(settings["gmail_address"]) != bool(settings["gmail_app_password"]):
            messagebox.showerror(TITLE, "For password reset, fill in both the Gmail address and the app password, "
                                        "or leave both empty.", parent=self)
            return
        private_write(SETTINGS_FILE, settings)
        self.grab_release()
        self.destroy()
        self.on_save(settings)

    def cancel(self):
        self.grab_release()
        self.destroy()
        self.on_save(None)


class Launcher(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{TITLE} {VERSION}")
        self.resizable(False, False)
        apply_theme(self)
        self.icon = icon_image()
        if self.icon is not None:
            self.iconphoto(True, icon_image(1))
        self.services = None
        self.started_at = 0.0
        frame = ttk.Frame(self, padding=22)
        frame.grid()
        header = ttk.Frame(frame)
        header.grid(row=0, column=0, columnspan=2, sticky="w")
        if self.icon is not None:
            ttk.Label(header, image=self.icon).pack(side="left", padx=(0, 12))
        ttk.Label(header, text="AI Arcade", style="Title.TLabel").pack(side="left")
        self.headline = tk.StringVar(value="Getting ready…")
        ttk.Label(frame, textvariable=self.headline, wraplength=400).grid(row=1, column=0, columnspan=2, sticky="w",
                                                                         pady=(10, 12))
        board = ttk.Frame(frame, style="Panel.TFrame", padding=(16, 12))
        board.grid(row=2, column=0, columnspan=2, sticky="we")
        self.lights = {}
        for row, (name, label) in enumerate([("gateway", "Accounts and leaderboards")] + GAMES):
            ttk.Label(board, text=label, style="Panel.TLabel").grid(row=row, column=0, sticky="w", pady=3)
            light = ttk.Label(board, text="○ waiting", style="Starting.TLabel", width=14)
            light.grid(row=row, column=1, sticky="w", padx=(28, 0))
            self.lights[name] = light
        buttons = ttk.Frame(frame)
        buttons.grid(row=7, column=0, columnspan=2, sticky="we", pady=(16, 10))
        self.open_button = ttk.Button(buttons, text="Open the arcade", style="Accent.TButton",
                                      command=self.open_browser, state="disabled")
        self.open_button.pack(side="left")
        ttk.Button(buttons, text="Settings", command=self.change_settings).pack(side="left", padx=8)
        ttk.Button(buttons, text="Data folder", command=self.open_data_folder).pack(side="left")
        ttk.Label(frame, text="Keep this window open while you play. Closing it stops the games.",
                  style="Muted.TLabel", wraplength=400).grid(row=8, column=0, columnspan=2, sticky="w")
        self.protocol("WM_DELETE_WINDOW", self.quit_arcade)
        self.after(100, self.begin)

    @staticmethod
    def set_light(light, state):
        text = {"ready": "● ready", "starting": "○ starting", "stopped": "✘ stopped"}[state]
        light.configure(text=text, style=f"{state.capitalize()}.TLabel")

    def begin(self):
        address = already_running()
        if address:
            webbrowser.open(address)
            self.destroy()
            return
        add_to_linux_menu()
        settings = read_json(SETTINGS_FILE)
        if settings_ready(settings):
            self.start(settings)
        else:
            self.headline.set("First run: choose the model in the settings window.")
            SettingsWindow(self, settings, first_run=True, on_save=self.first_settings)

    def first_settings(self, settings):
        if settings is None:
            self.quit_arcade()
        else:
            self.start(settings)

    def start(self, settings):
        self.headline.set("Starting the games. The first start can take a minute…")
        for light in self.lights.values():
            self.set_light(light, "starting")
        self.services = Services(settings)
        try:
            self.services.start(lambda name, state: None)
        except Exception as problem:   # a missing file in the install, no free port, ...
            self.failed(f"Could not start: {problem}")
            return
        self.started_at = time.time()
        self.after(1000, self.watch)

    def watch(self):
        if self.services is None:
            return
        broken = self.services.stopped()
        if broken:
            self.failed(f"{broken[0]} stopped. Open the data folder and send logs/{broken[0]}.console.log to the developer.")
            return
        ready = {name: self.services.healthy(name) for name in self.lights}
        for name, ok in ready.items():
            self.set_light(self.lights[name], "ready" if ok else "starting")
        if all(ready.values()):
            note = ("\nThe pages changed since the last build: run `npx nuxi generate` in web/ to see the changes."
                    if pages_out_of_date() else "")
            self.headline.set(f"Ready at {self.services.url()}. Your browser is opening.{note}")
            self.open_button.configure(state="normal")
            self.open_browser()
            return
        if time.time() - self.started_at > START_TIMEOUT_SECONDS:
            self.failed("The games are taking too long to start. Close this window and try again.")
            return
        self.after(1000, self.watch)

    def failed(self, message):
        self.headline.set(message)
        if self.services:
            self.services.stop()
            self.services = None
        for light in self.lights.values():
            if not light.cget("text").startswith("●"):
                self.set_light(light, "stopped")

    def open_browser(self):
        if self.services and self.services.web_port:
            webbrowser.open(self.services.url())

    def open_data_folder(self):
        if sys.platform == "win32":
            os.startfile(DATA)  # noqa: S606
        else:
            subprocess.Popen(["xdg-open", str(DATA)])

    def change_settings(self):
        SettingsWindow(self, read_json(SETTINGS_FILE), first_run=False, on_save=self.restart)

    def restart(self, settings):
        if settings is None:
            return
        if self.services:
            self.headline.set("Restarting with the new settings…")
            self.services.stop()
            self.services = None
        self.open_button.configure(state="disabled")
        self.start(settings)

    def quit_arcade(self):
        if self.services:
            self.headline.set("Stopping the games…")
            self.update_idletasks()
            self.services.stop()
        self.destroy()


if __name__ == "__main__":
    Launcher().mainloop()
