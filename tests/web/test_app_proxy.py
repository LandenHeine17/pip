"""A module's own web app passed through at /m/<name>/app/ (web/app_proxy.py, D-156): only to 127.0.0.1 on its port,
the path and query unchanged, and the trusted sign-in header only on its `signed` paths, never from a browser."""
from types import SimpleNamespace

import httpx
from starlette.applications import Starlette
from starlette.routing import Route
from starlette.testclient import TestClient

from pip_assistant.web.app_proxy import METHODS, make_proxy


class Fake(httpx.AsyncBaseTransport):
    """Like the app answering over the network: the answer's body is still to be read (httpx's MockTransport reads it
    first, which a pass-through that streams can't take)."""

    def __init__(self, handler):
        self.handler = handler

    async def handle_async_request(self, request):
        r = self.handler(request)
        return httpx.Response(r.status_code, headers=r.headers.multi_items(), stream=httpx.ByteStream(r.content))


APP = {"port": 4533, "user_header": "Remote-User", "user": "pip", "signed": ("rest/stream", "rest/getCoverArt")}


def client():
    seen = []

    def server(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path.endswith("/rest/stream"):
            return httpx.Response(206, content=b"abc", headers={"Content-Range": "bytes 0-2/10", "Content-Type": "audio/mpeg"})
        return httpx.Response(200, json={"ok": True}, headers=[("set-cookie", "a=1"), ("set-cookie", "b=2")])

    mods = {"music": SimpleNamespace(app=APP), "other": SimpleNamespace(app={})}
    proxy = make_proxy(mods, transport=Fake(server))
    app = Starlette(routes=[Route("/m/{name}/app", proxy, methods=METHODS), Route("/m/{name}/app/{path:path}", proxy, methods=METHODS)])
    return TestClient(app), seen


def test_passes_through_to_the_local_app_only():
    c, seen = client()
    r = c.get("/m/music/app/rest/stream?id=1&format=raw", headers={"Range": "bytes=0-2"})
    assert r.status_code == 206 and r.content == b"abc" and r.headers["content-range"] == "bytes 0-2/10"
    sent = seen[-1]
    assert str(sent.url) == "http://127.0.0.1:4533/m/music/app/rest/stream?id=1&format=raw"
    assert sent.headers["range"] == "bytes=0-2" and sent.headers["remote-user"] == "pip"   # Pip's own playing: signed in
    assert c.get("/m/other/app/x").status_code == 404 and c.get("/m/nothing/app/").status_code == 404


def test_nobody_signs_themselves_in():
    c, seen = client()
    c.get("/m/music/app/rest/stream?id=1", headers={"Remote-User": "owner"})
    assert seen[-1].headers.get_list("remote-user") == ["pip"]           # replaced, not added to
    r = c.get("/m/music/app/api/user", headers={"Remote-User": "owner"})
    assert "remote-user" not in seen[-1].headers                         # the app's own pages need its own login
    assert r.headers.get_list("set-cookie") == ["a=1", "b=2"]
    c.get("/m/music/app/rest/streamer")                                  # only the listed paths themselves
    assert "remote-user" not in seen[-1].headers


def test_the_app_not_running():
    def down(request):
        raise httpx.ConnectError("refused")
    proxy = make_proxy({"music": SimpleNamespace(app=APP)}, transport=Fake(down))
    c = TestClient(Starlette(routes=[Route("/m/{name}/app/{path:path}", proxy, methods=METHODS)]))
    assert c.get("/m/music/app/").status_code == 502
