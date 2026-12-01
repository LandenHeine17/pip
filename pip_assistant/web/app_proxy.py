"""A module's own web app, passed through at /m/<name>/app/ (D-156: the music module's music server, Navidrome).

A module may run a web app beside Pip on this Pi (its module.toml's [app] table, common/modules.py `_app`): it
listens only on 127.0.0.1, and pip-web passes requests for /m/<name>/app/… to it unchanged, path and all (the app
is set up to live under that path), and streams back what it answers. So the app is reachable exactly where the
dashboard is (the owner's Tailscale devices, http and https alike) and nowhere else, and the monitor's browser and a
phone that has Pip's sound can play from it on Pip's own address.

Signing in: the app trusts one header (`user_header`) for who's signed in, but only from 127.0.0.1, which is
pip-web. pip-web always removes that header from what a browser sends, and adds it, as `user`, only on the paths
listed in `signed` (Pip's own playing of songs and their cover pictures). Everything else, like the app's own pages,
needs the app's own login. No password ever reaches pip-web.
"""
import logging

import httpx
from starlette.background import BackgroundTask
from starlette.responses import JSONResponse, StreamingResponse

log = logging.getLogger(__name__)

HOP_BY_HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailers",
              "transfer-encoding", "upgrade", "host", "content-length"}
METHODS = ["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"]
MAX_BODY = 1 << 20   # what a browser may send the app (its pages send small JSON)


def make_proxy(mods: dict, transport: httpx.AsyncBaseTransport | None = None):
    """The /m/{name}/app/{path} route's handler, for the modules in `mods` that have an [app]."""
    apps = {name: m.app for name, m in mods.items() if getattr(m, "app", None)}
    client = httpx.AsyncClient(transport=transport, timeout=httpx.Timeout(30.0, read=None), follow_redirects=False)

    async def app_proxy(request):
        name = request.path_params["name"]
        app = apps.get(name)
        if app is None:
            return JSONResponse({"error": "no such app"}, status_code=404)
        rest = request.path_params.get("path", "")
        if ".." in rest.split("/"):
            return JSONResponse({"error": "not found"}, status_code=404)
        user_header = app.get("user_header", "").lower()
        headers = [(k, v) for k, v in request.headers.items()
                   if k.lower() not in HOP_BY_HOP and (not user_header or k.lower() != user_header)]
        if not any(k.lower() == "accept-encoding" for k, _ in headers):
            headers.append(("Accept-Encoding", "identity"))   # else httpx asks for gzip the browser never asked for
        if user_header and any(rest == p or rest.startswith(p + "/") or rest.startswith(p + ".") for p in app["signed"]):
            headers.append((app["user_header"], app["user"]))
        body = await request.body()
        if len(body) > MAX_BODY:
            return JSONResponse({"error": "too big"}, status_code=413)
        url = httpx.URL(f"http://127.0.0.1:{app['port']}{request.url.path}", query=request.url.query.encode())
        try:
            upstream = await client.send(client.build_request(request.method, url, headers=headers, content=body),
                                         stream=True)
        except httpx.HTTPError as e:
            log.warning("module %s's app didn't answer: %s", name, type(e).__name__)   # never the path (song ids)
            return JSONResponse({"error": "That app isn't running. Is it set up?"}, status_code=502)
        out = {k: v for k, v in upstream.headers.items() if k.lower() not in HOP_BY_HOP | {"set-cookie"}}
        if "content-length" in upstream.headers:   # raw bytes, as sent: the length still holds (seeking needs it)
            out["content-length"] = upstream.headers["content-length"]
        response = StreamingResponse(upstream.aiter_raw(), status_code=upstream.status_code, headers=out,
                                     background=BackgroundTask(upstream.aclose))
        for cookie in upstream.headers.get_list("set-cookie"):   # each one kept (a dict would keep only the last)
            response.raw_headers.append((b"set-cookie", cookie.encode("latin-1")))
        return response

    return app_proxy
