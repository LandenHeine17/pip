"""Start pip-web: Pip's web pages. It serves

    /          the dashboard's Overview (static/index.html): what needs you, timers, the chat box, and the
               cards modules add (the calendar's next two weeks, the to-dos); its other pages are in PAGES
               below (Talk, People and each person's profile, Memory, System, Settings, Changes, Claude,
               Guide). Every page but the Guide shares one menu and status bar, drawn by static/pip.js.
    /tv        the face on the monitor and its boxes (static/tv.html, D-110), with its own data and stream
    /phone     the same screen on a phone, which can take over Pip's microphone and speaker (D-149): its sound
               goes through the websocket /api/phone, passed straight on to pip-ears (ears/remote.py)
    /m/<name>/ each module's own page (a module without one gets static/module.html, made from its module.toml)
    /m/<name>/app/  a web app a module runs beside Pip on this Pi, passed through (web/app_proxy.py; the music
               module's music server, D-156)

pip-web keeps nothing itself: `/api/...` requests are passed to pip-core over the bus, and `listen`
turns what pip-core publishes into live streams for the pages (`/api/stream`, `/api/tv/stream`).

Modules (pip_assistant/modules/, ARCHITECTURE §7) bring their own pages: pip-web serves a module's
static/ folder at /m/<name>/ and passes its requests (/api/m/<name>) to pip-core, which hands them
to the module. Everything in them (event titles, names) travels privately and is never logged;
secrets never reach pip-web.

There are no logins (owner, D-116). It listens only on the addresses in settings (on the Pi: the
Tailscale address, plus 127.0.0.1 for the monitor's own browser), so only the owner's devices and the Pi
itself can reach it, and the same-site check (web/security.py) stops other websites from changing Pip.
"""
import asyncio
import collections
import contextlib
import json
import logging
import mimetypes
import socket
from importlib import resources

import uvicorn
from starlette.applications import Starlette
from starlette.responses import HTMLResponse, JSONResponse, Response, StreamingResponse
from starlette.routing import Route, WebSocketRoute
from starlette.websockets import WebSocket, WebSocketDisconnect

from .. import __version__
from ..common.messages import Message
from ..common.modules import enabled as enabled_modules
from ..common.program import make_bus, start
from ..common import paths, vitals
from ..common.weather import Weather
from . import source
from ..common.wire import SOUND, pack, read_message
from .app_proxy import METHODS as APP_METHODS, make_proxy
from .security import SameSite, is_monitor, module_get_allowed

log = logging.getLogger("pip-web")

TRACE_KEEP = 300


class State:
    def __init__(self):
        self.health: dict = {}
        self.trace = collections.deque(maxlen=TRACE_KEEP)
        self.conversation = collections.deque(maxlen=120)  # live only, in memory; never stored (D-53, D-108)
        self.listeners: set[asyncio.Queue] = set()
        self.online = True       # D-95: the dashboard's small offline indicator
        self.pip_state = "idle"  # idle / listening / thinking / speaking / interrupted / ringing / offline / mic_off
        self.pip_detail: dict = {}   # what exactly he's doing within it: {detail, words, ends_in} (D-112)
        self.pip_quiet = None        # pip-core's "a good moment to restart" (core/states.py quiet())
        self.tv_listeners: set[asyncio.Queue] = set()   # the TV page's own, narrower stream (D-110)
        self.tv_boxes: list[str] = []   # the kinds of box on the monitor now (D-111)
        self.module_boxes: dict[str, list[str]] = {}   # module → the kinds of box it adds to the monitor
        self.tv_room = False            # a conversation box showing room talk is up: room lines go to the TV too
        self.route = "room"             # where Pip hears and speaks: the room, or a phone (D-149)

    def push(self, kind: str, data: dict) -> None:
        for q in list(self.listeners):
            if q.qsize() < 200:
                q.put_nowait((kind, data))

    def screen(self, boxes: list, room: bool) -> None:
        self.tv_boxes, self.tv_room = [str(b) for b in boxes], bool(room)

    def push_tv(self, kind: str, data: dict) -> None:
        """Only what the TV shows: state, the mouth level, captions of lines to and from Pip, "refresh",
        the screen's options changing, and room talk only while a conversation box shows it (D-110, D-111)."""
        for q in list(self.tv_listeners):
            if q.qsize() < 200:
                q.put_nowait((kind, data))


# The dashboard's pages: address → file in static/. Each is read fresh when asked for, so an edit shows without a
# restart. The menu (static/pip.js) links to them; the Guide keeps its own chapter list instead of the menu.
PAGES = {"/": "index.html", "/talk": "talk.html", "/people": "people.html", "/person": "person.html",
         "/memory": "memory.html", "/system": "system.html", "/settings": "settings.html", "/changes": "changes.html",
         "/prompts": "prompts.html", "/guide": "guide.html"}


_https: dict = {}


async def https_address(port: int) -> str:
    """https://<this Pi's Tailscale name>[:port], from `tailscale status` (asked once), or "" without Tailscale.
    Only worked out on the Pi, never written down: the repo is public."""
    if "name" not in _https:
        try:
            proc = await asyncio.create_subprocess_exec("tailscale", "status", "--json", stdout=asyncio.subprocess.PIPE,
                                                        stderr=asyncio.subprocess.DEVNULL)
            out, _ = await asyncio.wait_for(proc.communicate(), 5)
            _https["name"] = str(json.loads(out)["Self"]["DNSName"]).rstrip(".")
        except Exception:
            return ""   # (tried again next time)
    return f"https://{_https['name']}" + ("" if port == 443 else f":{port}")


def build_app(bus, state: State, cfg: dict | None = None) -> Starlette:
    tv_page = resources.files("pip_assistant.web").joinpath("static/tv.html").read_text()
    weather = Weather((cfg or {}).get("thinker", {}).get("location", "Lincoln, Nebraska"))
    face_look = dict((cfg or {}).get("face", {}))   # how the face looks on the monitor (Settings → Face, D-128)
    css = resources.files("pip_assistant.web").joinpath("static/pip.css").read_text()
    js = resources.files("pip_assistant.web").joinpath("static/pip.js").read_text()
    mods = {m.name: m for m in enabled_modules(cfg or {})}
    state.module_boxes = {m.name: list(m.boxes) for m in mods.values() if m.boxes}
    box_scripts = [f"/m/{name}/monitor.js" for name in state.module_boxes]   # each draws its module's boxes
    app_proxy = make_proxy(mods)   # a module's own web app on this Pi, at /m/<name>/app/ (web/app_proxy.py, D-156)

    async def stylesheet(request):
        return Response(css, media_type="text/css", headers={"Cache-Control": "no-store"})

    async def script(request):
        return Response(js, media_type="text/javascript", headers={"Cache-Control": "no-store"})

    async def phone_script(request):
        """/phone's button and sound (phone.js), and the microphone's converter (phone-audio.js), D-149."""
        name = request.url.path.lstrip("/")
        return Response(static_text(name), media_type="text/javascript", headers={"Cache-Control": "no-store"})

    async def phone_address(request):
        """Pip's https address, for a page opened on plain http: phones only allow the microphone on https (D-149)."""
        return JSONResponse({"url": await https_address((cfg or {}).get("web", {}).get("https_port", 8791))})

    async def talk_script(request):
        """The conversation feed and the chat box, shared by the Overview and the Talk page."""
        return Response(static_text("talk.js"), media_type="text/javascript", headers={"Cache-Control": "no-store"})

    async def module_list(request):
        """Every module that's on, for the dashboard's menu: its page (its own, or one made for it), the menu's group
        and icon, whether it's a tab on a phone, what it does and things to say (its settings are on the Settings
        page, which has the current ones); "account" is its part of a Google
        account's settings, "person" its part of a person's profile page."""
        def label(m):
            return m.label or m.name.replace("_", " ").capitalize()
        return JSONResponse([{"name": m.name, "label": label(m), "page": f"/m/{m.name}/", "own_page": bool(m.page),
                              "group": m.group, "icon": m.icon, "tab": m.tab, "summary": m.summary,
                              "says": m.says_examples,
                              **({"account": f"/m/{m.name}/{m.account_panel}"} if m.account_panel else {}),
                              **({"person": f"/m/{m.name}/{m.person_panel}"} if m.person_panel else {})}
                             for m in sorted(mods.values(), key=lambda m: label(m).lower())])

    async def module_file(request):
        """A file from a module's static/ folder (its dashboard page). Nothing outside that folder. A module without
        a page of its own gets the one made for every such module (static/module.html: what it does, its settings)."""
        m = mods.get(request.path_params["name"])
        rel = request.path_params.get("path") or (m.page if m else "")
        if m is not None and not rel:
            return HTMLResponse(static_text("module.html"), headers={"Cache-Control": "no-store"})
        if m is None:
            return JSONResponse({"error": "no such module page"}, status_code=404)
        root = (m.path / "static").resolve()
        f = (root / rel).resolve()
        if root not in f.parents or not f.is_file():
            return JSONResponse({"error": "not found"}, status_code=404)
        kind = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        return Response(f.read_bytes(), media_type=kind, headers={"Cache-Control": "no-store"})

    async def ask(msg_type: str, data: dict | None = None, private: dict | None = None, timeout: float = 5,
                  target: str = "core"):
        """Hand a request to pip-core (or another program): (its reply, None), or (None, a 503 to send back) if
        it doesn't answer. Every dashboard route that needs pip-core goes through here."""
        try:
            return await bus.request(target, msg_type, data or {}, private or {}, timeout=timeout), None
        except Exception as e:
            return None, JSONResponse({"error": f"pip-{target} not reachable ({type(e).__name__})"}, status_code=503)

    async def module_api(request):
        """GET ?action=…&… or POST {action, …} → the module in pip-core. All of it travels privately."""
        name = request.path_params["name"]
        if name not in mods:
            return JSONResponse({"error": "no such module"}, status_code=404)
        if request.method == "GET":
            args = dict(request.query_params)
        else:
            try:
                args = await request.json()
            except ValueError:   # not JSON (or not UTF-8)
                args = None
            if not isinstance(args, dict):
                return JSONResponse({"error": "send a JSON object"}, status_code=400)
        action = str(args.pop("action", "status"))
        if request.method == "GET" and not module_get_allowed(action):
            return JSONResponse({"error": "That needs a POST (it changes something)"}, status_code=405)
        r, failed = await ask("module.request", {"module": name, "action": action}, args, timeout=60)
        return failed or JSONResponse(r.private if r.private else r.data)

    def static_text(name: str) -> str:
        return resources.files("pip_assistant.web").joinpath("static", name).read_text()

    def page(name: str):
        """One of the dashboard's pages (PAGES)."""
        async def handler(request):
            return HTMLResponse(static_text(name), headers={"Cache-Control": "no-store"})
        return handler

    async def health(request):
        return JSONResponse({"version": __version__, "connected": bus.connected.is_set(), "programs": state.health,
                             "state": state.pip_state, "state_detail": {**state.pip_detail, "quiet": state.pip_quiet},
                             "online": state.online, "route": state.route})

    async def trace(request):
        if not state.trace and bus.connected.is_set():
            try:
                r = await bus.request("core", "core.trace", {"limit": TRACE_KEEP}, timeout=3)
                for e in reversed(r.data.get("entries", [])):
                    state.trace.append(e)
            except Exception:
                pass
        return JSONResponse(list(state.trace)[::-1][:200])

    async def alerts(request):
        return await core_get("core.alerts")

    class NotAnObject(Exception):
        pass

    async def json_object(request) -> dict:
        """The request's JSON body, which must be an object (raises NotAnObject: answered with a 400)."""
        try:
            body = await request.json()
        except ValueError:
            raise NotAnObject("That request isn't JSON")
        if not isinstance(body, dict):
            raise NotAnObject("That request isn't a JSON object")
        return body

    def bad(e: Exception) -> JSONResponse:
        return JSONResponse({"error": str(e)}, status_code=400)

    async def alert_action(request):
        """Shut off / snooze / cancel / new timer. Labels travel privately."""
        try:
            body = await json_object(request)
        except NotAnObject as e:
            return bad(e)
        private = {k: str(body.pop(k))[:200] for k in ("label", "text") if k in body}
        data = {k: body[k] for k in ("action", "id", "minutes") if k in body}
        r, failed = await ask("core.alert_action", data, private)
        return failed or JSONResponse({**r.data, **r.private})

    async def core_get(kind: str):
        r, failed = await ask(kind, timeout=3)
        return failed or JSONResponse(r.private or {"error": r.data.get("error", "no answer")})

    async def core_action(request, kind: str, private_keys: tuple, data_keys: tuple):
        """Names and memory texts are personal: they travel in the private part, never logged."""
        try:
            body = await json_object(request)
        except NotAnObject as e:
            return bad(e)
        private = {k: str(body.pop(k))[:300] for k in private_keys if k in body}
        data = {k: body[k] for k in data_keys if k in body}
        r, failed = await ask(kind, data, private, timeout=30)
        return failed or JSONResponse({**r.data, **r.private})

    async def people(request):
        return await core_get("core.people")

    async def people_action(request):
        return await core_action(request, "core.people_action", ("name",), ("action", "id", "role", "value"))

    async def memory(request):
        return await core_get("core.memory")

    async def memory_action(request):
        return await core_action(request, "core.memory_action", ("text", "about"), ("action", "id", "category", "private", "value", "to"))

    async def mic(request):
        """GET: is Pip listening? POST {"value": true/false}: the dashboard's Listening switch (D-91)."""
        try:
            data = {"value": bool((await json_object(request)).get("value"))} if request.method == "POST" else {}
        except NotAnObject as e:
            return bad(e)
        r, failed = await ask("core.mic", data)
        return failed or JSONResponse(r.data)

    async def prefs(request):
        """GET: the dashboard preferences (core/prefs.py) and the microphones there are.
        POST {"key", "value"}: change one."""
        data = {}
        if request.method == "POST":
            try:
                body = await json_object(request)
            except NotAnObject as e:
                return bad(e)
            data = {"key": str(body.get("key", "")), "value": body.get("value")}
        r, failed = await ask("core.prefs", data, timeout=10)
        return failed or JSONResponse(r.data)

    async def conversation(request):
        return JSONResponse(list(state.conversation)[::-1])

    def sse(listeners: set):
        q: asyncio.Queue = asyncio.Queue()
        listeners.add(q)

        async def events():
            try:
                yield "retry: 3000\n\n"
                while True:
                    try:
                        kind, data = await asyncio.wait_for(q.get(), timeout=15)
                        yield f"event: {kind}\ndata: {json.dumps(data, default=str)}\n\n"
                    except asyncio.TimeoutError:
                        yield "event: ping\ndata: {}\n\n"   # a real event, so pages can tell a hung stream
            finally:
                listeners.discard(q)

        return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-store"})

    async def stream(request):
        return sse(state.listeners)

    # ---------------------------------------------------------------- the TV page (D-110): the face and its boxes
    async def tv(request):
        return HTMLResponse(tv_page, headers={"Cache-Control": "no-store"})



    async def source_api(request):
        """The Guide's code panels: a file, one function in it, or the index of every file (web/source.py). Read-only."""
        q = request.query_params
        try:
            body = {"files": source.index()} if q.get("index") else source.read(q.get("path", ""), q.get("symbol", ""))
        except ValueError as e:   # NotAllowed, or a path no file can have (a null byte)
            return JSONResponse({"error": str(e) if isinstance(e, source.NotAllowed) else "not one of Pip's own files"},
                                status_code=404)
        return JSONResponse(body, headers={"Cache-Control": "no-store"})


    def passed_to_core(msg_type: str, timeout: float = 15, target: str = "core", get: str = "get"):
        """A route that hands its request to pip-core (or another program): GET → {"action": get}, POST → the
        JSON body. It travels privately and comes back privately."""
        async def handler(request):
            if request.method == "POST":
                try:
                    body = await json_object(request)
                except NotAnObject as e:
                    return bad(e)
            else:
                body = {"action": get}
            r, failed = await ask(msg_type, {}, body, timeout=timeout, target=target)
            return failed or JSONResponse(r.private if r.private else r.data)
        return handler

    async def tv_data(request):
        """Everything the TV page needs when it loads or refreshes: Pip's state, what pip-core sends
        (timers, the screen's layout and what each module's boxes show: core/dashapi.py tv_snapshot), the
        scripts that draw modules' boxes, the weather, and the Pi's health numbers if that box is showing."""
        out = {"state": state.pip_state, "state_detail": state.pip_detail, "online": state.online, "weather": {},
               "box_scripts": box_scripts, "face": face_look, "route": state.route,
               # Does this page play Pip's sounds (a video, a song clip)? The monitor does while Pip is in the room;
               # a phone that has him plays them itself (static/phone.js); any other viewer stays quiet (D-149)
               "sound_here": state.route == "room" and is_monitor(request),
               # Is this the monitor's own browser? (Something that must open only once, on the TV: D-155)
               "monitor": is_monitor(request)}
        try:
            r = await bus.request("core", "core.tv", timeout=3)
            out.update(r.private or {})
        except Exception:
            out["error"] = "pip-core not reachable"
        try:
            if layout := out.get("layout"):   # the screen's layout (D-111)
                sections = layout["view"]["sections"]
                state.screen([x["type"] for x in sections],
                             any(x["type"] == "conversation" and x.get("room", True) for x in sections))
        except (KeyError, TypeError, AttributeError):   # a layout that's wrong isn't an outage: show what came
            log.warning("the screen's layout couldn't be read")
        out["weather"] = await weather.screen_within(1.0)   # never hold the page up for a slow weather service
        if "health" in state.tv_boxes:
            out["vitals"] = vitals_now()
        return JSONResponse(out, headers={"Cache-Control": "no-store"})

    async def tv_vitals(request):
        """The Pi health box's numbers, every few seconds while it's on the screen (nothing personal)."""
        return JSONResponse(vitals_now() if "health" in state.tv_boxes else {}, headers={"Cache-Control": "no-store"})

    def vitals_now() -> dict:
        ok = sum(1 for p in state.health.values() if isinstance(p, dict) and p.get("state") == "ok")
        return {**vitals.read(), "programs_ok": ok, "programs": len(state.health)}

    async def tv_stream(request):
        return sse(state.tv_listeners)

    async def phone_relay(ws: WebSocket):
        """A phone taking over Pip's microphone and speaker (D-149): its messages are passed to pip-ears and back,
        unchanged and unread (ears/remote.py has what they are). Closing either end closes the other."""
        await ws.accept()
        try:
            reader, writer = await asyncio.open_unix_connection(str(paths.remote_socket()))
        except OSError:
            await ws.send_text(json.dumps({"bye": "unavailable"}))
            return await ws.close()

        async def to_ears():
            while True:
                m = await ws.receive()
                if m["type"] == "websocket.disconnect":
                    return
                if m.get("bytes") is not None:
                    writer.write(pack(SOUND, m["bytes"]))
                    await writer.drain()

        async def to_phone():
            while (m := await read_message(reader)) is not None:
                kind, payload = m
                await (ws.send_bytes(payload) if kind == SOUND else ws.send_text(payload.decode()))

        tasks = [asyncio.create_task(to_ears()), asyncio.create_task(to_phone())]
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        except (WebSocketDisconnect, ConnectionError):
            pass
        finally:
            for t in tasks:
                t.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            writer.close()
            with contextlib.suppress(Exception):
                await ws.close()

    return Starlette(routes=[*(Route(path, page(name)) for path, name in PAGES.items()), Route("/pip.css", stylesheet), Route("/pip.js", script), Route("/talk.js", talk_script),
                             Route("/api/modules", module_list),
                             Route("/tv", tv), Route("/phone", tv), WebSocketRoute("/api/phone", phone_relay),
                             Route("/phone.js", phone_script), Route("/phone-audio.js", phone_script),
                             Route("/api/phone/address", phone_address),
                             Route("/api/tv", tv_data), Route("/api/tv/stream", tv_stream), Route("/api/tv/vitals", tv_vitals),
                             Route("/m/{name}/app", app_proxy, methods=APP_METHODS),
                             Route("/m/{name}/app/{path:path}", app_proxy, methods=APP_METHODS),
                             Route("/m/{name}/", module_file), Route("/m/{name}/{path:path}", module_file),
                             Route("/api/m/{name}", module_api, methods=["GET", "POST"]),
                             Route("/api/health", health), Route("/api/trace", trace), Route("/api/conversation", conversation),
                             Route("/api/alerts", alerts), Route("/api/alerts/action", alert_action, methods=["POST"]),
                             Route("/api/people", people), Route("/api/people/action", people_action, methods=["POST"]),
                             Route("/api/memory", memory), Route("/api/memory/action", memory_action, methods=["POST"]),
                             Route("/api/mic", mic, methods=["GET", "POST"]),
                             Route("/api/prefs", prefs, methods=["GET", "POST"]), Route("/api/stream", stream),
                             Route("/api/settings", passed_to_core("core.settings", 300), methods=["GET", "POST"]),
                             Route("/api/data", passed_to_core("core.data", 60), methods=["GET", "POST"]),
                             Route("/api/chat", passed_to_core("core.chat", 120), methods=["POST"]),
                             Route("/api/personality", passed_to_core("core.personality", 70), methods=["GET", "POST"]),
                             Route("/api/source", source_api),
                             Route("/api/prompts", passed_to_core("thinker.prompt", 10, target="thinker")),
                             Route("/api/changes", passed_to_core("builder.page", 30, target="builder", get="list"),
                                   methods=["GET", "POST"])])


def listen(bus, state: State) -> None:
    """What pip-web hears from pip-core, and where it goes: the dashboard's stream, and the TV page's
    narrower one (D-110: state, mouth level, captions of lines to and from Pip, "refresh"; D-111: room
    talk only while a conversation box on the monitor shows it)."""

    async def on_health(msg: Message):
        state.health = msg.data.get("programs", {})
        state.push("health", state.health)

    async def on_trace(msg: Message):
        state.trace.append(msg.data)
        state.push("trace", msg.data)

    async def on_line(msg: Message):
        line = {"ts": msg.ts, **msg.data, "text": msg.private.get("text", "")}
        if msg.private.get("speaker"):
            line["speaker"] = msg.private["speaker"]
        state.conversation.append(line)
        state.push("conversation", line)
        if line.get("who") == "pip" or line.get("how") == "direct":   # captions: only lines to and from Pip
            state.push_tv("caption", {"who": "pip" if line.get("who") == "pip" else "you",
                                      "speaker": line.get("speaker", ""), "text": line["text"]})
        elif state.tv_room:   # room talk: only while a conversation box shows it (D-111)
            state.push_tv("line", {"who": "room", "how": line.get("how", "room"),
                                   "speaker": line.get("speaker", ""), "text": line["text"]})

    def feed_event(ts: float, kind: str, **data) -> None:
        """An event bar on the conversation feed (D-108): what happened, no words."""
        line = {"ts": ts, "who": "event", "kind": kind, **data}
        state.conversation.append(line)
        state.push("conversation", line)

    async def on_event(msg: Message):
        feed_event(msg.ts, **msg.data)

    async def on_alert(msg: Message):
        state.push("alerts", {"type": msg.type})
        state.push_tv("refresh", {})
        what = msg.type.split(".", 1)[1]
        if what in ("ringing", "stopped", "snoozed"):
            feed_event(msg.ts, "alert", what=what, alert=msg.data.get("kind", ""), minutes=msg.data.get("minutes"))

    async def on_state(msg: Message):
        state.pip_state = msg.data.get("state", "idle")
        state.pip_detail = {k: msg.data.get(k) for k in ("detail", "words", "ends_in")}
        state.pip_quiet = msg.data.get("quiet")   # for installs' quiet moment (release.py), in /api/health only
        state.push("state", {"state": state.pip_state, **state.pip_detail})
        state.push_tv("state", {"state": state.pip_state, **state.pip_detail})

    async def on_route(msg: Message):   # a phone took over Pip's mic and speaker, or let go (D-149)
        state.route = "phone" if msg.data.get("to") == "phone" else "room"
        state.push("route", {"route": state.route})
        state.push_tv("route", {"route": state.route})

    async def on_level(msg: Message):
        state.push_tv("level", {"level": msg.data.get("level", 0)})

    async def on_voice(msg: Message):
        state.push("people", {"type": msg.type, **msg.data})

    async def on_mic(msg: Message):
        state.push("mic", msg.data)

    async def on_net(msg: Message):
        was, state.online = state.online, bool(msg.data.get("online", True))
        state.push("net", {"online": state.online})
        if was != state.online:
            feed_event(msg.ts, "online" if state.online else "offline")

    async def on_module(msg: Message):
        _, name, kind = (msg.type.split(".", 2) + ["", ""])[:3]
        state.push("module", {"module": name, "type": kind})   # module pages reload what changed
        if kind == "reaction":   # a module asks the face for a reaction (the six-seven freak-out); only its name travels
            state.push_tv("reaction", {"name": str(msg.data.get("reaction", ""))[:30]})
            return
        if msg.data.get("layout"):   # the screen changed (D-111): the monitor fetches its new layout
            state.screen(msg.data.get("boxes", []), msg.data.get("room", False))
            state.push_tv("options" if kind == "options" else "refresh", {})
        elif set(state.module_boxes.get(name, ())) & set(state.tv_boxes):   # one of its boxes is showing
            state.push_tv("refresh", {})

    bus.subscribe("health.snapshot", on_health)
    bus.subscribe("trace.entry", on_trace)
    bus.subscribe("conversation.line", on_line)
    bus.subscribe("conversation.event", on_event)
    bus.subscribe("alert.*", on_alert)
    bus.subscribe("pip.state", on_state)
    bus.subscribe("speech.level", on_level)
    bus.subscribe("ears.route", on_route)
    bus.subscribe("voice.*", on_voice)
    bus.subscribe("mic.changed", on_mic)
    bus.subscribe("net.changed", on_net)
    bus.subscribe("module.*", on_module)

    async def on_builder(msg: Message):   # a self-change moved on (D-152): the Changes page and the badge reload
        state.push("builder", {"id": msg.data.get("id"), "status": msg.data.get("status")})
    bus.subscribe("builder.changed", on_builder)


async def main() -> None:
    bus, cfg = make_bus("web")
    state = State()
    listen(bus, state)
    # Only pages from Pip himself may change things: no logins (D-116), so a same-site check stops any other
    # website open on your phone from doing it (FEAT-072, web/security.py). The tests use build_app directly.
    app = SameSite(build_app(bus, state, cfg), allowed_hosts=cfg["web"].get("allowed_hosts", []))
    w = cfg["web"]
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning", proxy_headers=False,
                                           timeout_graceful_shutdown=3))  # live pages would otherwise hold a stop for 90 s
    hosts = list(dict.fromkeys([w["host"], w.get("tv_host") or w["host"]]))   # Tailscale, and localhost for the monitor
    sockets = []
    for host in hosts:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((host, w["port"]))
        sockets.append(s)
    bus_task = asyncio.create_task(bus.run())
    try:
        await server.serve(sockets=sockets)  # handles SIGTERM itself
    finally:
        bus_task.cancel()


def run() -> None:
    start("web", main)


if __name__ == "__main__":
    run()
