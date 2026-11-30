"""Party Fowl on the TV (D-155): putting it up and down, what's said to Pip, and pressing its start screen through a
pretend monitor browser."""
import json

import pytest
from websockets.asyncio.server import serve
from websockets.datastructures import Headers
from websockets.http11 import Response

from pip_assistant.common.modules import ROOT, read
from pip_assistant.core.modules import Call, Done, Invalid, Registry
from pip_assistant.modules.party import cdp

URL = "http://laptop.example:3000/host"


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("PIP_DATA", str(tmp_path))
    now = [1000.0]
    reg = Registry.load({}, infos=[read(ROOT / "screen"), read(ROOT / "party", {"url": URL})], db_path=tmp_path / "pip.db",
                        clock=lambda: now[0])
    return reg, reg.modules["party"], reg.modules["screen"], now


def shown(screen) -> list[str]:
    return [s["type"] for s in screen.tv_layout()["view"]["sections"]]



# ---------------------------------------------------------------- up and down
def test_start_covers_the_monitor_and_close_puts_it_back(env):
    reg, party, screen, _ = env
    before = shown(screen)
    assert "up on the TV" in party.start()
    assert shown(screen) == ["party"] and party.is_up()
    assert reg.modules["party"].tv([{"type": "party"}]) == {"party": {"url": URL, "problem": ""}}
    assert party.start() == "Party Fowl's already up."
    assert "over" in party.close()
    assert shown(screen) == before and not party.is_up()
    assert party.close() == "Party Fowl isn't up."
    assert party.tv([{"type": "party"}]) == {"party": {}} and party.tv([]) == {}


def test_another_cover_takes_it_down(tmp_path, monkeypatch):
    monkeypatch.setenv("PIP_DATA", str(tmp_path))
    infos = [read(ROOT / "screen"), read(ROOT / "youtube"), read(ROOT / "party", {"url": URL})]
    reg = Registry.load({}, infos=infos, db_path=tmp_path / "pip.db")
    party, screen = reg.modules["party"], reg.modules["screen"]
    party.start()
    screen.api.cover("video")   # a video goes up
    assert not party.is_up() and party.summary(Call()) == ""


def test_no_address_set(tmp_path, monkeypatch):
    monkeypatch.setenv("PIP_DATA", str(tmp_path))
    reg = Registry.load({}, infos=[read(ROOT / "screen"), read(ROOT / "party")], db_path=tmp_path / "pip.db")
    party = reg.modules["party"]
    assert "isn't set" in party.start() and not party.is_up()
    with pytest.raises(Invalid):
        reg.action("party").check({"do": "party", "op": "start"}, Call())
    assert "isn't set" in party.room_heard("Pip, start Party Fowl", Call())


# ---------------------------------------------------------------- Claude's action and what Claude reads
def test_claudes_action(env):
    reg, party, _, _ = env
    act = reg.action("party")
    assert "up on the TV" in act.do(act.check({"do": "party", "op": "start"}, Call()), Call())
    assert party.summary(Call()) == "Party Fowl is up on the monitor, full screen."
    assert party.summary(Call(kind="join")) == ""
    assert "over" in act.do(act.check({"do": "party", "op": "close"}, Call()), Call())
    with pytest.raises(Invalid):
        act.check({"do": "party", "op": "dance"}, Call())


# ---------------------------------------------------------------- said to Pip
@pytest.mark.parametrize("words", ["Pip, start Party Fowl.", "Hey Pip, let's play party foul",
                                   "Pip, can you put Party Fowl on the TV?", "pip, pull up the party game"])
def test_starting_by_voice(env, words):
    _, party, _, _ = env
    out = party.room_heard(words, Call())
    assert isinstance(out, Done) and party.is_up()


@pytest.mark.parametrize("words", ["Pip, end the party", "Pip, close Party Fowl.", "Pip, take the party game down",
                                   "Hey Pip, stop party fowl"])
def test_ending_by_voice(env, words):
    _, party, _, _ = env
    party.start()
    out = party.room_heard(words, Call())
    assert isinstance(out, Done) and not party.is_up()


def test_what_it_leaves_alone(env):
    _, party, _, _ = env
    assert party.room_heard("Pip, end the party", Call()) is None           # nothing up: Claude answers
    assert party.room_heard("start party fowl", Call(kind="room")) is None   # room talk, not said to Pip
    assert party.room_heard("Pip, what's a party fowl?", Call()) is None
    assert not party.is_up()


# ---------------------------------------------------------------- pressing the start screen (pretend browser)
class FakePress:
    def __init__(self, *answers):
        self.answers, self.asked = list(answers), []

    async def __call__(self, port, url):
        self.asked.append((port, url))
        a = self.answers.pop(0) if self.answers else "none"
        if isinstance(a, Exception):
            raise a
        return a


async def test_presses_only_while_up(env):
    _, party, _, _ = env
    party.press = FakePress("clicked", "none")
    assert await party.press_once() == "down" and party.press.asked == []
    party.start()
    assert await party.press_once() == "clicked" and party.pressed == 1
    assert party.press.asked == [(9222, URL)]
    assert await party.press_once() == "none" and party.pressed == 1
    party.close()
    assert await party.press_once() == "down" and len(party.press.asked) == 2


async def test_no_browser_is_shown_once_after_a_grace(env):
    _, party, _, now = env
    party.press = FakePress(*[cdp.BrowserError("refused")] * 3, "none")
    party.start()
    assert await party.press_once() == "no_browser" and party.problem == ""   # the page may still be loading
    now[0] += 20
    assert await party.press_once() == "no_browser" and "restart" in party.problem
    assert party.tv([{"type": "party"}])["party"]["problem"] == party.problem
    assert await party.press_once() == "no_browser"
    assert await party.press_once() == "none" and party.problem == ""          # back: the problem goes


# ---------------------------------------------------------------- cdp.py against a pretend DevTools port
class Browser:
    """Answers /json/version and the few DevTools commands cdp.press_start sends."""

    def __init__(self, targets, value="clicked"):
        self.targets, self.value, self.sent, self.port = targets, value, [], 0

    def http(self, conn, request):
        if request.path == "/json/version":
            body = json.dumps({"webSocketDebuggerUrl": f"ws://127.0.0.1:{self.port}/devtools/browser/x"}).encode()
            return Response(200, "OK", Headers({"Content-Type": "application/json", "Content-Length": str(len(body))}), body)
        return None

    async def ws(self, sock):
        async for raw in sock:
            m = json.loads(raw)
            self.sent.append(m)
            result = {}
            if m["method"] == "Target.getTargets":
                result = {"targetInfos": self.targets}
            elif m["method"] == "Target.attachToTarget":
                await sock.send(json.dumps({"method": "Target.attachedToTarget", "params": {}}))   # an event first
                result = {"sessionId": "S1"}
            elif m["method"] == "Runtime.evaluate":
                result = {"result": {"type": "string", "value": self.value}}
            await sock.send(json.dumps({"id": m["id"], "result": result}))


async def run_against(browser: Browser) -> str:
    async with serve(browser.ws, "127.0.0.1", 0, process_request=browser.http) as server:
        browser.port = server.sockets[0].getsockname()[1]
        return await cdp.press_start(browser.port, URL)


async def test_cdp_presses_the_games_frame():
    b = Browser([{"targetId": "T0", "type": "page", "url": "http://127.0.0.1:8790/tv"},
                 {"targetId": "T1", "type": "iframe", "url": URL}])
    assert await run_against(b) == "clicked"
    attach = next(m for m in b.sent if m["method"] == "Target.attachToTarget")
    assert attach["params"] == {"targetId": "T1", "flatten": True}
    run = next(m for m in b.sent if m["method"] == "Runtime.evaluate")
    assert run["sessionId"] == "S1" and run["params"]["userGesture"] is True and "click anywhere" in run["params"]["expression"]
    assert b.sent[-1]["method"] == "Target.detachFromTarget"


async def test_cdp_without_the_game_or_its_start_screen():
    assert await run_against(Browser([{"targetId": "T0", "type": "page", "url": "http://127.0.0.1:8790/tv"}])) == "no_game"
    assert await run_against(Browser([{"targetId": "T1", "type": "iframe", "url": URL}], value="none")) == "none"


async def test_cdp_with_nothing_listening():
    with pytest.raises(cdp.BrowserError):
        await cdp.press_start(1, URL)   # nothing listens on port 1


def test_the_box_is_declared_and_drawn():
    info = read(ROOT / "party")
    assert info.boxes["party"]["label"] == "Party Fowl" and (info.path / "static" / "monitor.js").exists()
    assert cdp.site_of(URL) == "http://laptop.example:3000"
