#!/bin/sh
# Set up Pip's music server (D-156): Navidrome, the household's own "Spotify", playing the music in ~/music.
#
#   - Downloads Navidrome (a pinned release, checked against its published checksum) into ~/pip-data/navidrome/.
#     No apt, no Docker, no sudo.
#   - It listens only on 127.0.0.1:4533; pip-web passes it through at /m/music/app/ (only on the owner's Tailscale
#     devices), so it's at https://<this Pi>.<tailnet>.ts.net:8791/m/music/app/ and http://<Tailscale IP>:8790/m/music/app/.
#   - Nothing about the music leaves the Pi: its outside services (Last.fm, Deezer, ListenBrainz, Spotify, the anonymous
#     usage report, the login page's background pictures) are all switched off.
#   - The first time, you make your own login in its web page (the first account is the admin). Then Pip's own account
#     ("pip") is set up: Pip is trusted by a header that only pip-web, on this Pi, can send, so it needs no password.
#   - Runs as the user service pip-music (memory cap 1 GB), started at boot.
#
# Install Pip first (▶ Run → Install Pip), so pip-web passes the music server through. Then run:
#     sh ~/pip/deploy/music-server.sh            (the music in ~/music)
#     sh ~/pip/deploy/music-server.sh /mnt/x/music   (somewhere else)
# Running it again is safe: it updates the settings and restarts the server.
# To undo:   systemctl --user disable --now pip-music; rm -r ~/pip-data/navidrome ~/.config/systemd/user/pip-music.service
set -eu

VERSION=0.64.2   # released 2026-09-24 (D-156: a release at least two weeks old)
SHA256=6d1683428cb6d99cdabc3da815b94cc161de5904820130c5b9e2e42c34dcdb15   # navidrome_0.64.2_linux_arm64.tar.gz
URL="https://github.com/navidrome/navidrome/releases/download/v$VERSION/navidrome_${VERSION}_linux_arm64.tar.gz"
PORT=4533
BASE=/m/music/app
WEB=http://127.0.0.1:8790

MUSIC="${1:-$HOME/music}"
DIR="$HOME/pip-data/navidrome"
UNIT="$HOME/.config/systemd/user/pip-music.service"

[ "$(uname -m)" = aarch64 ] || { echo "This is for the Raspberry Pi (arm64)."; exit 1; }
[ "$(id -u)" != 0 ] || { echo "Run it without sudo."; exit 1; }

# pip-web must already pass the music server through (the new Pip installed), or the first login can't be made.
code="$(curl -s -o /dev/null -w '%{http_code}' "$WEB/m/music/app/" || true)"
if [ "$code" = 404 ] || [ "$code" = 000 ]; then
  echo "Pip's dashboard doesn't know about the music server yet. Install Pip first (▶ Run → Install Pip), then run this again."
  exit 1
fi

mkdir -p "$MUSIC" "$DIR/bin" "$DIR/data" "$(dirname "$UNIT")"

# ---- the program
if [ "$(cat "$DIR/bin/version" 2>/dev/null || true)" != "$VERSION" ]; then
  echo "Downloading Navidrome $VERSION …"
  tmp="$(mktemp -d)"
  trap 'rm -rf "$tmp"' EXIT
  curl -fsSL -o "$tmp/navidrome.tar.gz" "$URL"
  echo "$SHA256  $tmp/navidrome.tar.gz" | sha256sum -c --quiet - || { echo "The download doesn't match its checksum: stopped."; exit 1; }
  mkdir "$tmp/x"
  tar xzf "$tmp/navidrome.tar.gz" -C "$tmp/x" navidrome
  install -m 755 "$tmp/x/navidrome" "$DIR/bin/navidrome"
  echo "$VERSION" > "$DIR/bin/version"
fi

# ---- its settings (trusted: whether Pip's header is trusted yet; only once your own admin login exists)
users() {   # how many accounts it has (0 before the first login is made)
  python3 - "$DIR/data/navidrome.db" <<'EOF'
import sqlite3, sys
try:
    print(sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True).execute("SELECT COUNT(*) FROM user").fetchone()[0])
except Exception:
    print(0)
EOF
}

write_config() {
  cat > "$DIR/navidrome.toml" <<EOF
# Written by ~/pip/deploy/music-server.sh (D-156): run it again rather than changing this by hand.
MusicFolder = "$MUSIC"
DataFolder = "$DIR/data"
Address = "127.0.0.1"
Port = $PORT
BaseUrl = "$BASE"
LogLevel = "warn"
EnableExternalServices = false
EnableInsightsCollector = false
EnableGravatar = false
EnableSharing = false
EnableTranscodingConfig = false
Agents = ""

[Scanner]
Schedule = "@every 1h"

[LastFM]
Enabled = false

[Deezer]
Enabled = false

[ListenBrainz]
Enabled = false
EOF
  if [ "$1" = trusted ]; then
    cat >> "$DIR/navidrome.toml" <<EOF

# Pip's own account: pip-web (on this Pi) signs Pip in with this header, only when Pip plays a song or shows its
# picture, and always removes it from what browsers send (pip_assistant/web/app_proxy.py).
[ExtAuth]
TrustedSources = "127.0.0.1/32"
UserHeader = "Remote-User"
EOF
  fi
}

cat > "$UNIT" <<EOF
[Unit]
Description=Pip: the music server (Navidrome, D-156), passed through by pip-web at /m/music/app/
After=network.target

[Service]
WorkingDirectory=$DIR/data
ExecStart=$DIR/bin/navidrome --configfile $DIR/navidrome.toml
Restart=on-failure
RestartSec=5
MemoryMax=1G
Nice=5

[Install]
WantedBy=default.target
EOF

started() {
  systemctl --user daemon-reload
  systemctl --user enable pip-music >/dev/null 2>&1
  systemctl --user restart pip-music
  for _ in $(seq 30); do
    curl -fs -o /dev/null "http://127.0.0.1:$PORT$BASE/app/" && return 0
    sleep 1
  done
  echo "The music server didn't start. See: journalctl --user -u pip-music -n 50"
  exit 1
}

if [ "$(users)" = 0 ]; then
  write_config untrusted   # nobody can be signed in by the header until your own admin login exists
  started
  host="$(tailscale status --json 2>/dev/null | python3 -c 'import json,sys; print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))' 2>/dev/null || true)"
  echo
  echo "The music server is running. Now make your own login for it (the first one is the admin):"
  [ -n "$host" ] && echo "    https://$host:8791$BASE/"
  echo "    or http://<the Pi's Tailscale address>:8790$BASE/"
  echo "Pick a username and password there (it's your login to the music app, not Pip's)."
  printf "Press Enter once you've made it… "
  read -r _
  [ "$(users)" != 0 ] || { echo "There's no login yet: make it on that page, then run this again."; exit 1; }
fi

write_config trusted
started

# Pip's own account (an ordinary one, not an admin). The server makes an account for a trusted header only when its
# web page is opened that way (the API doesn't), so open it once as Pip; then check Pip can use the API.
curl -fs -o /dev/null -H "Remote-User: pip" "http://127.0.0.1:$PORT$BASE/app/" || true
if curl -fs -H "Remote-User: pip" "http://127.0.0.1:$PORT$BASE/rest/ping?v=1.16.1&c=pip&f=json" | grep -q '"status":"ok"'; then
  echo "Pip can use the music server."
else
  echo "PROBLEM: Pip can't sign in to the music server. See: journalctl --user -u pip-music -n 50"
  exit 1
fi
curl -fs -H "Remote-User: pip" "http://127.0.0.1:$PORT$BASE/rest/startScan?v=1.16.1&c=pip&f=json" >/dev/null || true

songs="$(find "$MUSIC" -type f \( -iname '*.mp3' -o -iname '*.flac' -o -iname '*.m4a' -o -iname '*.ogg' -o -iname '*.opus' -o -iname '*.wav' \) | wc -l)"
echo "The music folder ($MUSIC) has $songs song files; the server is looking through them now."
command -v ffmpeg >/dev/null || echo "Note: ffmpeg isn't installed, so songs play as they are (not converted). That's fine for MP3, FLAC, M4A, OGG and Opus."
echo "Done. Say \"Pip, play some music\", or open the Music page on the dashboard."
