"""Party Fowl on the TV (D-155): "Pip, start Party Fowl".

Party Fowl is the owner's own party game, like Jackbox: everyone plays on their phones and the game's host screen
shows on a TV. Here, the TV is Pip's monitor.

How the game goes up:

    said to Pip:  room_heard() knows "start Party Fowl", "end the party" (START, END) and does them at once;
                  anything worded otherwise goes to Claude, who has the same: ACTION {"do": "party", "op": "start"}
    here:         start() covers the monitor with the "party" box (the screen module's api, needs = ["screen"])
    monitor:      static/monitor.js puts the host screen (the `url` setting) in that box, in an iframe
    here:         a background job (_presser) looks every few seconds, while the game is up, for the game's
                  "Click anywhere to start the party" and presses it through the monitor browser's DevTools port
                  (cdp.py). The press is what a person's click would be, so the game turns its sound on and makes
                  itself full screen: it covers Pip's face until it's taken down. If the monitor's page reloads (its
                  fresh browser at 4 am), the start screen comes back and is pressed again.

Taken down by "Pip, end the party", the Party Fowl page, or another box covering the monitor (a video). Pip's face
comes back as it was. Nothing is kept: no tables, nothing logged but "pressed" and the browser's errors, and Pip
restarting takes the game down (the screen's cover isn't kept either).
"""
import asyncio
import logging
import re

from pip_assistant.core.modules import Action, Call, Done, Invalid, Module
from . import cdp

log = logging.getLogger(__name__)

BOX = "party"            # its kind of box on the monitor (module.toml [monitor.party])
CHECK_EVERY_S = 3        # how often it looks for the game's start screen while the game is up
GRACE_S = 15             # the browser may not answer while the monitor's page is still loading the game
OPS = ("start", "close")
NO_URL = "The game's address isn't set yet: it's on the Settings page, under party."
NO_BROWSER = ("I can't press the game's start button: the monitor's browser needs a restart "
              "(tap Run, Install Pip's TV screen).")

# What's said, cleaned up (plain()); the whole sentence must be one of these. "Party foul" is how it's often heard.
GAME = r"(?:party (?:fowl|foul|game)|partyfowl|the party game)"
START = re.compile(rf"^(?:let's |lets )?(?:start|play|open|launch|put on|put up|pull up|bring up|fire up)"
                   rf"(?: up)? {GAME}(?: up)?(?: on(?: the)? (?:tv|monitor|screen))?$"
                   rf"|^put {GAME} (?:up|on(?: the)? (?:tv|monitor|screen))$")
END = re.compile(rf"^(?:end|close|stop|quit|exit|take down|turn off|shut down|put away)"
                 rf" (?:the party|{GAME})(?: down| off)?$|^take (?:the party|{GAME}) down$")
FILLER = re.compile(r"\b(?:pip\w*|hey|hi|ok(?:ay)?|yo|so|um+|uh+|please|just|can you|could you|would you|will you|"
                    r"can u|i want you to|go ahead and)\b")


def plain(text: str) -> str:
    """The words without Pip's name, "hey", "please", "can you" or punctuation, lower case."""
    t = re.sub(r"[^\w' ]+", " ", text.lower())
    t = FILLER.sub(" ", t)
    return re.sub(r"\s+", " ", t).strip(" '")


class Party(Module):
    def __init__(self, ctx):
        self.ctx = ctx
        self.up = False          # the game's box covers the monitor
        self.since = 0.0         # when it went up (ctx.clock())
        self.pressed = 0         # how many times its start screen was pressed since it went up
        self.problem = ""        # shown on the monitor and the page: "" when all's well
        self.press = cdp.press_start   # tests swap in a pretend browser
        self.actions = {"party": Action(self.check, self.do)}

    # ---------------------------------------------------------------- settings
    def url(self) -> str:
        return str(self.ctx.settings.get("url") or "").strip()

    def port(self) -> int:
        try:
            return int(self.ctx.settings.get("devtools_port", 9222))
        except (TypeError, ValueError):
            return 9222

    # ---------------------------------------------------------------- up and down
    def _screen(self):
        return self.ctx.module("screen")   # the screen module's api (None if it's switched off)

    def _changed(self) -> None:
        """Tell pip-web: the monitor (if the game's box is up) and the Party Fowl page reload what they show."""
        try:
            asyncio.get_running_loop().create_task(self.ctx.publish("changed"))
        except RuntimeError:   # no loop running (tests)
            pass

    def is_up(self) -> bool:
        """Is the game still on the monitor? Something else covering it (a video) takes it down."""
        if self.up and (screen := self._screen()) is not None and screen.covered() != BOX:
            self.up, self.problem = False, ""
        return self.up

    def start(self) -> str:
        if not self.url():
            return NO_URL
        if self.is_up():
            return "Party Fowl's already up."
        if (screen := self._screen()) is None:
            return "I can't put it up: the screen module is switched off."
        screen.cover(BOX)
        self.up, self.since, self.pressed, self.problem = True, self.ctx.clock(), 0, ""
        self._changed()
        return "Party Fowl's up on the TV. Grab your phones and join with the room code!"

    def close(self) -> str:
        if not self.is_up():
            return "Party Fowl isn't up."
        self.up, self.problem = False, ""
        if (screen := self._screen()) is not None:
            screen.uncover(BOX)
        self._changed()
        return "Party's over. Party Fowl's down."

    def _set_problem(self, problem: str) -> None:
        if problem != self.problem:
            self.problem = problem
            self._changed()

    # ---------------------------------------------------------------- pressing the start screen
    async def press_once(self) -> str:
        """One look at the monitor's browser while the game is up: press its start screen if it's showing.
        Returns what happened ("clicked", "none", "no_game", "no_browser", or "down" if the game isn't up)."""
        if not self.is_up():
            return "down"
        try:
            got = await self.press(self.port(), self.url())
        except cdp.BrowserError as e:
            if self.ctx.clock() - self.since >= GRACE_S and self.problem != NO_BROWSER:
                log.warning("party: can't reach the monitor's browser to press start (%s)", e)
                self._set_problem(NO_BROWSER)
            return "no_browser"
        if self.problem == NO_BROWSER:
            self._set_problem("")
        if got == "clicked" and self.up:
            self.pressed += 1
            log.info("party: pressed the game's start screen")
            self._changed()
        return got

    async def _presser(self) -> None:
        while True:
            await asyncio.sleep(CHECK_EVERY_S)
            if self.up:
                await self.press_once()

    def tasks(self) -> list:
        return [self._presser()]

    # ---------------------------------------------------------------- Claude's action
    def check(self, a: dict, call: Call) -> str:
        op = str(a.get("op") or "").lower()
        if op not in OPS:
            raise Invalid(f"party op must be one of {', '.join(OPS)}")
        if op == "start" and not self.url():
            raise Invalid(NO_URL)
        return op

    def do(self, op: str, call: Call) -> str:
        return self.start() if op == "start" else self.close()

    def summary(self, call: Call) -> str:
        if call.kind == "join" or not self.is_up():   # join-in checks: nothing (they run every ~40 s)
            return ""
        return "Party Fowl is up on the monitor, full screen."

    # ---------------------------------------------------------------- said to Pip
    def room_heard(self, text: str, call: Call) -> str | None:
        """"Pip, start Party Fowl" and "Pip, end the party", done here at once. A Done: Claude is never asked to do it
        as well, even if Pip can't say it right now."""
        if call.kind != "direct":
            return None
        t = plain(text)
        if START.match(t):
            if not self.url():
                return NO_URL
            return Done(self.start())
        if END.match(t) and self.is_up():
            return Done(self.close())
        return None

    # ---------------------------------------------------------------- the monitor and the Party Fowl page
    def tv(self, shown: list[dict]) -> dict:
        if not any(s["type"] == BOX for s in shown):
            return {}
        if not self.is_up():
            return {BOX: {}}
        return {BOX: {"url": self.url(), "problem": self.problem}}

    def page(self) -> dict:
        return {"up": self.is_up(), "has_url": bool(self.url()), "pressed": self.pressed, "problem": self.problem}

    async def dashboard(self, action: str, args: dict) -> dict:
        if action == "status":
            return self.page()
        if action == "start":
            said = self.start()
        elif action == "close":
            said = self.close()
        else:
            return {"error": f"unknown action {action}"}
        return {**self.page(), "said": said}


def setup(ctx) -> Module:
    return Party(ctx)
