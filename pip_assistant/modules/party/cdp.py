"""Pressing the game's start screen through the monitor's browser (D-155).

The game's host page waits on "Click anywhere to start the party" (the click turns its sound on and makes it full
screen), and nobody can click the monitor. A page can't click inside another site's page shown in it (the iframe), so
this goes through Chromium's DevTools port instead, which the kiosk opens on 127.0.0.1 only
(deploy/tv/tv-kiosk.sh, --remote-debugging-port):

    1. http://127.0.0.1:<port>/json/version          → the browser's own socket
    2. Target.getTargets                               → the game's page: an "iframe" target (another site's iframe
                                                         runs on its own), whose address is on the game's site
    3. Target.attachToTarget (flatten)                 → a session for it
    4. Runtime.evaluate with userGesture: true         → PRESS below: clicks the "click anywhere" words, as if a
                                                         person had (so the game may start its sound and go full screen)

Only that one script is ever run in the game's page, and it reads nothing back but "clicked" or "none".
"""
import asyncio
import json
from urllib.parse import urlsplit

import httpx
from websockets.asyncio.client import connect

# Finds the words "click anywhere" on the page and clicks the smallest thing holding them (the click travels up to
# whatever listens for it). "none" if they aren't showing: the game has already started, or is still loading.
PRESS = r"""(() => {
  const walk = document.createTreeWalker(document.body || document.documentElement, NodeFilter.SHOW_TEXT);
  for (let n = walk.nextNode(); n; n = walk.nextNode()) {
    if (/click anywhere/i.test(n.nodeValue) && n.parentElement && n.parentElement.offsetParent !== null) {
      n.parentElement.click();
      return "clicked";
    }
  }
  return "none";
})()"""

TIMEOUT_S = 5


class BrowserError(Exception):
    """The browser's DevTools port didn't answer, or answered with an error."""


def site_of(url: str) -> str:
    """"https://play.example.com" for "https://play.example.com/host"."""
    u = urlsplit(url)
    return f"{u.scheme}://{u.netloc}"


class _Session:
    """One connection to the browser: send a command, wait for its answer (events in between are skipped)."""

    def __init__(self, ws):
        self.ws, self.n = ws, 0

    async def send(self, method: str, params: dict | None = None, session: str | None = None) -> dict:
        self.n += 1
        msg = {"id": self.n, "method": method, "params": params or {}}
        if session:
            msg["sessionId"] = session
        await self.ws.send(json.dumps(msg))
        while True:
            reply = json.loads(await self.ws.recv())
            if reply.get("id") == self.n:
                if "error" in reply:
                    raise BrowserError(f"{method}: {reply['error'].get('message', 'failed')}")
                return reply.get("result") or {}


async def press_start(port: int, url: str) -> str:
    """Press the game's start screen if it's showing. "clicked", "none" (not showing: started already, or still
    loading) or "no_game" (the game's page isn't open in the browser). Raises BrowserError if the port isn't there."""
    try:
        async with asyncio.timeout(TIMEOUT_S):
            async with httpx.AsyncClient(timeout=TIMEOUT_S) as client:
                r = await client.get(f"http://127.0.0.1:{port}/json/version")
                r.raise_for_status()
                socket = r.json()["webSocketDebuggerUrl"]
            async with connect(socket, max_size=None, open_timeout=TIMEOUT_S) as ws:
                s = _Session(ws)
                site = site_of(url)
                targets = (await s.send("Target.getTargets")).get("targetInfos") or []
                games = [t for t in targets
                         if t.get("type") in ("iframe", "page") and (t.get("url") or "").startswith(site)]
                if not games:
                    return "no_game"
                for t in games:
                    session = (await s.send("Target.attachToTarget",
                                            {"targetId": t["targetId"], "flatten": True}))["sessionId"]
                    try:
                        out = await s.send("Runtime.evaluate", {"expression": PRESS, "userGesture": True,
                                                                "returnByValue": True}, session)
                    finally:
                        await s.send("Target.detachFromTarget", {"sessionId": session})
                    if (out.get("result") or {}).get("value") == "clicked":
                        return "clicked"
                return "none"
    except BrowserError:
        raise
    except (OSError, TimeoutError, httpx.HTTPError, KeyError, ValueError) as e:
        raise BrowserError(f"{type(e).__name__}: {e}") from e
    except Exception as e:   # the websocket closing on us (websockets' own errors)
        if type(e).__module__.startswith("websockets"):
            raise BrowserError(f"{type(e).__name__}: {e}") from e
        raise
