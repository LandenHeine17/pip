#!/usr/bin/env bash
# What the monitor runs (deploy/tv/pip-tv.service): Pip's TV page, full screen, nothing else on the screen.
# Waits for pip-web first, so the screen never lands on a browser error page.
set -u
url="${PIP_TV_URL:-http://127.0.0.1:8790/tv}"

until curl -fsS -o /dev/null --max-time 2 "$url"; do
    sleep 2
done

browser="$(command -v chromium || command -v chromium-browser)"
# Incognito: it starts clean every time, with no "restore your pages?" after a power cut.
# --remote-debugging-port: the DevTools port, on 127.0.0.1 only, so Pip can press a game's "Click anywhere to start"
# on the monitor (the party module, D-155: nobody can click the monitor). Any program on the Pi could drive this
# browser through it; it's incognito with nothing signed in. Pip's own setting for it is [modules.party] devtools_port.
exec "$browser" \
    --kiosk --incognito --no-first-run --noerrdialogs --disable-infobars \
    --ozone-platform=wayland --password-store=basic --disable-pinch \
    --disable-features=Translate,MediaRouter --disable-component-update --no-default-browser-check \
    --autoplay-policy=no-user-gesture-required \
    --user-data-dir="$HOME/.cache/pip-tv" --remote-debugging-port=9222 \
    "$url"
