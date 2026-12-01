"""Finding Pip's modules (ARCHITECTURE §7, D-96). Read-only: every program may use it.

Each feature that plugs into Pip is a folder in pip_assistant/modules/:

    modules/calendar/
    ├── module.toml   what it is, what it may do, its settings (the part people read and edit)
    ├── module.py     setup(ctx) → the code (pip-core runs it; see core/modules.py)
    ├── static/       its dashboard page, if it has one (served at /m/calendar/); monitor.js if it adds
    │                 boxes to the monitor; account.js if it adds a part to a Google account's settings;
    │                 person.js if it adds a part to a person's profile page
    └── test_*.py     its tests

Folders starting with "_" (like _template) are examples and never loaded.

A module's settings come from its module.toml defaults, overridden by [modules.<name>] in
~/pip-data/settings.toml, checked the same way as Pip's other settings. `enabled = false` there
switches a module off.
"""
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "modules"
KINDS = ("skill", "widget", "provider", "device", "plugin")
GROUPS = ("", "house", "fun", "pip")   # the dashboard menu's groups: Around the house, Fun, Pip himself


class ModuleError(ValueError):
    pass


@dataclass
class ModuleInfo:
    name: str
    kind: str
    summary: str
    path: Path
    says_examples: list = field(default_factory=list)
    offline: bool = False
    permissions: list = field(default_factory=list)
    needs: list = field(default_factory=list)
    uses: list = field(default_factory=list)          # modules it uses only if they're on (it works without them)
    settings: dict = field(default_factory=dict)      # merged values
    explain: dict = field(default_factory=dict)       # setting → plain-language explanation
    claude: str = ""                                  # instructions added to Claude's system prompt
    page: str = ""                                    # dashboard page (in static/), if any; without one it gets
                                                      # a page made for it (web/static/module.html)
    label: str = ""                                   # its name in the dashboard's menu
    group: str = ""                                   # where the menu lists it: house, fun or pip (else "More")
    icon: str = ""                                    # its icon in the menu (an emoji)
    tab: bool = False                                 # also a tab at the bottom of the dashboard on a phone
    account_panel: str = ""                           # its part of a Google account's settings (in static/)
    person_panel: str = ""                            # its part of a person's profile page (in static/)
    boxes: dict = field(default_factory=dict)         # kinds of box it adds to the monitor ([monitor.<kind>])
    app: dict = field(default_factory=dict)           # a web app it runs beside Pip on this Pi ([app], _app below)
    enabled: bool = True

    @property
    def hosts(self) -> list[str]:
        """Internet hosts it may reach ("network:googleapis.com" → googleapis.com and its subdomains)."""
        return [p.split(":", 1)[1] for p in self.permissions if p.startswith("network:")]


def _check_value(name: str, default, value):
    ok = isinstance(value, type(default)) or (isinstance(default, float) and isinstance(value, int))
    if isinstance(default, bool) != isinstance(value, bool) or not ok:
        raise ModuleError(f"'{name}' should be {type(default).__name__}, like {default!r}; got {value!r}.")
    return float(value) if isinstance(default, float) else value


def read(folder: Path, user: dict | None = None) -> ModuleInfo:
    """Read and check one module.toml, merged with the user's [modules.<name>] settings."""
    f = folder / "module.toml"
    try:
        t = tomllib.loads(f.read_text())
    except (OSError, tomllib.TOMLDecodeError) as e:
        raise ModuleError(f"{f}: {e}")
    name = t.get("name")
    if name != folder.name:
        raise ModuleError(f"{f}: name must be '{folder.name}' (the folder's name)")
    if not re.fullmatch(r"_?[a-z][a-z0-9_]*", name):
        raise ModuleError(f"{f}: a module name is lowercase letters, digits and _")
    if t.get("kind") not in KINDS:
        raise ModuleError(f"{f}: kind must be one of {', '.join(KINDS)}")
    if not t.get("summary"):
        raise ModuleError(f"{f}: a one-line summary is needed")
    defaults, explain = {}, {}
    for key, s in (t.get("settings") or {}).items():
        if not isinstance(s, dict) or "default" not in s or "explain" not in s:
            raise ModuleError(f"{f}: [settings.{key}] needs a default and an explain line")
        defaults[key], explain[key] = s["default"], s["explain"]
    user = dict(user or {})
    enabled = user.pop("enabled", True)
    if not isinstance(enabled, bool):
        raise ModuleError(f"'modules.{name}.enabled' should be true or false")
    merged = dict(defaults)
    for key, value in user.items():
        if key not in defaults:
            raise ModuleError(f"Unknown setting 'modules.{name}.{key}'. Check {f}.")
        merged[key] = _check_value(f"modules.{name}.{key}", defaults[key], value)
    dash = t.get("dashboard") or {}
    if dash.get("group", "") not in GROUPS:
        raise ModuleError(f"{f}: [dashboard] group must be one of {', '.join(g for g in GROUPS if g)} (or left out)")
    boxes = {kind: _box(f, kind, b) for kind, b in (t.get("monitor") or {}).items()}
    if boxes and not (folder / "static" / "monitor.js").is_file():
        raise ModuleError(f"{f}: a module that adds boxes to the monitor draws them in static/monitor.js")
    return ModuleInfo(name=name, kind=t["kind"], summary=t["summary"], path=folder,
                      says_examples=list(t.get("says_examples") or []), offline=bool(t.get("offline", False)),
                      permissions=list(t.get("permissions") or []), needs=list(t.get("needs") or []),
                      uses=list(t.get("uses") or []), settings=merged, explain=explain, claude=(t.get("claude") or {}).get("instructions", "").strip(),
                      page=dash.get("page", ""), label=dash.get("label", ""), group=str(dash.get("group", "")),
                      icon=str(dash.get("icon", "")), tab=bool(dash.get("tab", False)),
                      account_panel=dash.get("account_panel", ""), person_panel=dash.get("person_panel", ""),
                      boxes=boxes, app=_app(f, t.get("app")), enabled=enabled)


def _box(f: Path, kind: str, b) -> dict:
    """One [monitor.<kind>] table: a kind of box the module adds to the monitor's screen (modules/screen).

        label    what people call it ("Calendar"); the monitor's list of boxes shows it
        size     [w, h] it likes on the 12 × 8 grid, when Claude doesn't say
        once     true: at most one on the screen (a second calendar box is never useful)
        takes    what Claude can tell one box (["list"]: which to-do list); each is a short text
        aliases  other words for it ("events", "coming up"), so "put my schedule up" finds it
        explain  a short name for it in the screen's own words ("to-do list")"""
    if not re.fullmatch(r"[a-z][a-z0-9_]*", kind):
        raise ModuleError(f"{f}: [monitor.{kind}]: a box kind is lowercase letters, digits and _")
    if not isinstance(b, dict) or not isinstance(b.get("label"), str) or not b["label"]:
        raise ModuleError(f"{f}: [monitor.{kind}] needs a label")
    size = b.get("size", [4, 3])
    if not (isinstance(size, list) and len(size) == 2 and all(isinstance(x, int) and 2 <= x <= 12 for x in size)):
        raise ModuleError(f"{f}: [monitor.{kind}] size is [w, h], each 2 to 12")
    takes, aliases = list(b.get("takes") or []), [str(a).lower() for a in b.get("aliases") or []]
    if any(t in ("type", "x", "y", "w", "h", "color", "colour") or not re.fullmatch(r"[a-z_]+", str(t)) for t in takes):
        raise ModuleError(f"{f}: [monitor.{kind}] takes: short lowercase names, not type/x/y/w/h/color")
    return {"label": b["label"], "size": tuple(size), "once": bool(b.get("once", False)), "takes": tuple(takes),
            "aliases": aliases, "name": str(b.get("explain") or b["label"].lower())}


def _app(f: Path, a) -> dict:
    """The [app] table: a web app the module runs beside Pip on this Pi (the music module's music server, D-156),
    which pip-web passes through at /m/<name>/app/ (only to 127.0.0.1, never anywhere else).

        port         where it listens on 127.0.0.1
        user_header  the header the app trusts for who's signed in (from 127.0.0.1 only); pip-web always removes
                     it from what browsers send, so nobody can sign themselves in as someone else
        user         who pip-web signs in as, only on the `signed` paths (Pip's own playing of songs)
        signed       those paths, under /m/<name>/app/ ("rest/stream")"""
    if a is None:
        return {}
    port, header, user = a.get("port") if isinstance(a, dict) else None, str((a or {}).get("user_header", "")), str((a or {}).get("user", ""))
    signed = list((a or {}).get("signed") or [])
    if not (isinstance(port, int) and 1024 <= port <= 65535):
        raise ModuleError(f"{f}: [app] port is a number from 1024 to 65535")
    if signed and not (re.fullmatch(r"[A-Za-z][A-Za-z0-9-]*", header) and re.fullmatch(r"[a-z][a-z0-9_-]*", user)):
        raise ModuleError(f"{f}: [app] signed paths need a user_header and a user")
    if any(not isinstance(x, str) or not re.fullmatch(r"[A-Za-z0-9_./-]+", x) or ".." in x for x in signed):
        raise ModuleError(f"{f}: [app] signed paths are plain paths like \"rest/stream\"")
    return {"port": port, "user_header": header, "user": user, "signed": tuple(signed)}


def discover(cfg: dict | None = None, root: Path | None = None) -> list[ModuleInfo]:
    """Every module (enabled or not), in an order where a module comes after the ones it needs."""
    root = root or ROOT
    user = (cfg or {}).get("modules", {}) or {}
    found = {}
    for folder in sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith(("_", "."))
                         and (p / "module.toml").exists()):
        found[folder.name] = read(folder, user.get(folder.name))
    for name in user:
        if name not in found:
            raise ModuleError(f"Settings mention module '{name}', but there's no such module.")
    order, seen = [], set()

    def visit(name, chain=()):
        if name in seen:
            return
        if name in chain:
            raise ModuleError(f"Modules need each other in a loop: {' → '.join(chain + (name,))}")
        info = found.get(name)
        if info is None:
            raise ModuleError(f"Module '{chain[-1]}' needs '{name}', which doesn't exist.")
        for dep in info.needs:
            visit(dep, chain + (name,))
        for dep in info.uses:   # only if they're on, so never switched off with them; but no typos
            if dep not in found:
                raise ModuleError(f"Module '{name}' uses '{dep}', which doesn't exist.")
        seen.add(name)
        order.append(info)
    for name in found:
        visit(name)
    for info in order:  # a module whose needs are switched off can't run either
        if info.enabled and any(not found[d].enabled for d in info.needs):
            info.enabled = False
    return order


def enabled(cfg: dict | None = None) -> list[ModuleInfo]:
    return [m for m in discover(cfg) if m.enabled]
