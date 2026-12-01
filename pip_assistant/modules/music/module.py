"""Music (D-156, D-20, PIP-NEW-090): the household's own library, played on Pip's speaker.

Where the music comes from: a folder on the Pi (~/music), served by Navidrome, a music server that runs beside Pip
(deploy/music-server.sh). It listens only on 127.0.0.1; pip-web passes it through at /m/music/app/ (web/app_proxy.py),
which makes it the household's own "Spotify" on the owner's devices too. subsonic.py asks it things.

How a song plays:

    Claude:   ACTION {"do": "music", "op": "play", "genre": "Jazz"}    (or a query, or its own picks)
    here:     the songs are found (subsonic.py) and become the queue; `token` goes up for each song started
    monitor:  static/monitor.js hears tv() (PipMonitor.listen: there's no box on the screen, just a small strip it
              draws itself) and plays the song from /m/music/app/rest/stream; when it ends, the page that has Pip's
              sound says so ("ended"), and the next one starts. If no page says (the monitor's browser is closed),
              a timer moves on a little after the song should have ended (`_arm`).

Controls said to Pip (by name, or as a reply right after he speaks), done at once without Claude: pause, play,
skip, back, restart, stop the music, louder, quieter, a volume, mute, unmute, shuffle, "what's this song?",
"I like this song", "show the music", "stop the radio" (COMMANDS; the whole sentence must be one of them). Only while
there's music, and not while something else covers the monitor (then "pause" and "skip" are the video's or game's).

Choosing: for a vague ask Claude first looks the library up (`look:music`: the genres, the playlists, the asker's liked
songs, or a search), then sends its picks. The radio (`radio` setting): when two songs are left, more like them are
added (similar songs if the server knows any, else the same artists, then the same genre), without Claude.

Offering: during a join-in check (people talking among themselves) with nothing playing, in the daytime
(`offer_hours`), at most once in `offer_every_hours`, Claude is told for a few minutes that it may offer music
(OFFER_WINDOW_S); a yes is then an ordinary request.

Other modules: routines play or stop music through `api` (MusicApi below). While another module's box covers the
monitor (a video, a game, a party), the music pauses, and carries on after (`_watch`).

Kept: only the songs people said they like (music_likes: whose, and the song's id, title and artist), which are also
starred on the server. Never what was said; song titles are never logged.
"""
import asyncio
import logging
import random
import re
import time

import httpx

from pip_assistant.common import when
from pip_assistant.core.modules import Action, Call, Done, Invalid, Module

from .subsonic import ServerError, Subsonic, close, fold

log = logging.getLogger(__name__)

BOX = "music"
SCHEMA = """CREATE TABLE IF NOT EXISTS music_likes (
    person_id TEXT NOT NULL, song_id TEXT NOT NULL, title TEXT NOT NULL, artist TEXT NOT NULL, at REAL NOT NULL,
    PRIMARY KEY (person_id, song_id))"""
VOLUME_STEP = 10
END_GRACE_S = 20          # moved on this long after a song should have ended, if no page said it did
REFILL_AT = 2             # the radio adds more when this many songs are left
RADIO_ADD = 10
KEEP_BEHIND = 50          # songs already played kept in the queue (for "back")
MAX_QUEUE = 300
OFFER_WINDOW_S = 10 * 60  # how long Claude may offer music, once an offer is due
LOOK_LETTERS = 900
OPS = ("play", "queue", "pause", "resume", "skip", "back", "restart", "stop", "louder", "quieter", "volume", "mute",
       "unmute", "shuffle", "radio_on", "radio_off", "like", "show", "hide")
KINDS = ("artist", "album", "song", "playlist", "genre")


# ---------------------------------------------------------------- the controls said to Pip
FILLER = re.compile(r"\b(?:pip\w*|hey|hi|ok(?:ay)?|yo|so|um+|uh+|hmm+|please|just|can you|could you|would you|will you|"
                    r"can u|i want you to|go ahead and)\b")
_MUSIC = r"(?:the |this |that )?(?:music|song|track|tune|tunes)"
_IT = rf"(?: {_MUSIC}| it| that| this)?"
_SONG = r"(?:song|track|one|1|tune)"
COMMANDS = [
    ("stop", re.compile(rf"^(?:stop {_MUSIC}|(?:turn|switch|shut) off {_MUSIC}|(?:turn|switch|shut) {_MUSIC} off|"
                        r"no more music|kill the music|end the music)$")),
    ("radio_off", re.compile(r"^(?:stop|turn off|switch off|end|no more) (?:the )?radio$")),
    ("pause", re.compile(rf"^(?:pause{_IT}(?: for a (?:sec|second|moment|minute))?)$")),
    ("resume", re.compile(rf"^(?:(?:play|resume|unpause){_IT}|(?:continue|keep playing|carry on with) {_MUSIC}|keep playing|"
                          r"(?:turn|put) the music back on|music back on)$")),
    ("restart", re.compile(rf"^(?:restart{_IT}|start{_IT} (?:over|again)|play (?:it|this|that)(?: {_SONG})? again|"
                           r"(?:go )?back to the (?:start|beginning)(?: of the (?:song|track))?)$")),
    ("skip", re.compile(rf"^(?:skip(?: it| this| that)?(?: {_SONG})?|next(?: {_SONG})?|(?:play |go to )?(?:the )?next {_SONG}|"
                        rf"(?:play )?(?:a different|another) {_SONG}|not (?:this|that) (?:one|1|song))$")),
    ("back", re.compile(rf"^(?:(?:go )?back(?: a {_SONG})?|previous(?: {_SONG})?|(?:play )?(?:the )?(?:last|previous) {_SONG}(?: again)?)$")),
    ("unmute", re.compile(rf"^(?:unmute{_IT}|(?:turn|put) the sound back on|sound (?:back )?on)$")),
    ("mute", re.compile(rf"^(?:mute{_IT}|(?:sound|volume) off|no sound)$")),
    ("volume", re.compile(rf"^(?:(?:set|turn|put|change) )?(?:the )?(?:music )?volume (?:to |at )?(\d+)(?: percent)?$|"
                          rf"^(?:set|turn|put) (?:it|{_MUSIC}|the volume) (?:down |up )?to (\d+)(?: percent)?$")),
    ("louder", re.compile(rf"^(?:louder|(?:make|turn){_IT} (?:up|louder)|turn up{_IT}|volume up|turn the volume up|"
                          r"turn up the volume|(?:raise|increase) the volume|more volume|crank it(?: up)?)$")),
    ("quieter", re.compile(rf"^(?:quieter|softer|(?:make|turn){_IT} (?:down|quieter|softer)|turn down{_IT}|volume down|"
                           r"turn the volume down|turn down the volume|(?:lower|decrease) the volume|less volume)$")),
    ("shuffle", re.compile(rf"^(?:shuffle{_IT}|shuffle the (?:queue|songs|playlist)|mix it up)$")),
    ("what", re.compile(rf"^(?:what(?:'s| is) (?:this|that|playing|on)(?: {_SONG})?|what {_SONG} is (?:this|that|playing|on)|"
                        rf"who(?:'s| is)? (?:sings?|singing|this|that)(?: this| that)?(?: {_SONG})?|"
                        rf"what(?:'s| is) the name of (?:this|that)(?: {_SONG})?|name (?:this|that) {_SONG})$")),
    ("like", re.compile(rf"^(?:i (?:really )?(?:like|love|dig) (?:this|that)(?: {_SONG})?|(?:like|love|star|save) (?:this|that)(?: {_SONG})?|"
                        r"this (?:song )?(?:is a banger|slaps|goes hard)|add (?:this|that)(?: song)? to my (?:likes|liked songs|favou?rites))$")),
    ("show", re.compile(rf"^(?:show|put up|pull up|bring up) (?:the music|what's playing|the song|now playing)(?: on the (?:tv|screen|monitor))?$")),
    ("hide", re.compile(rf"^(?:hide|take down|put away) (?:the music|the song|now playing)(?: from the (?:tv|screen|monitor))?$")),
]


def plain(text: str) -> str:
    """The words without Pip's names, "hey", "please" or punctuation, numbers as digits, lower case."""
    t = re.sub(r"[^\w':.\- ]+", " ", (text or "").lower().replace("’", "'")).replace("-", " ")
    t = FILLER.sub(" ", t)
    t = re.sub(r"\s+", " ", t).strip(" .,'")
    return when.numbers(t).strip(" .?!,")


def control_in(text: str) -> tuple[str, float | None] | None:
    """("skip", None) for "Pip, next song"; ("volume", 30.0) for "set the volume to 30"; None if the sentence isn't
    just a control."""
    t = plain(text)
    for op, pattern in COMMANDS:
        if m := pattern.match(t):
            return op, (float(next(g for g in m.groups() if g is not None)) if op == "volume" else None)
    return None


def in_hours(spec: str, now: float) -> bool:
    """"10:00-22:00" → is it between those times now? Anything unreadable: never."""
    try:
        start, end = ((int(p.split(":")[0]) * 60 + int(p.split(":")[1])) for p in str(spec).split("-"))
    except (ValueError, IndexError):
        return False
    t = time.localtime(now)
    m = t.tm_hour * 60 + t.tm_min
    return start <= m < end if start <= end else (m >= start or m < end)


def named(s: dict) -> str:
    return f"“{s['title']}” by {s['artist']}" if s.get("artist") else f"“{s['title']}”"


def pick_parts(p) -> tuple[str, str]:
    """One of Claude's picks: "Title - Artist", "Title by Artist", or {"title", "artist"} → (title, artist)."""
    if isinstance(p, dict):
        return str(p.get("title") or "").strip(), str(p.get("artist") or "").strip()
    text = str(p or "").strip()
    for sep in (" - ", " – ", " — ", " by "):
        if sep in text:
            title, artist = text.rsplit(sep, 1)
            return title.strip(" “”\""), artist.strip()
    return text.strip(" “”\""), ""


class Music(Module):
    def __init__(self, ctx):
        self.ctx = ctx
        self.db = ctx.db()
        self.db.execute(SCHEMA)
        self.db.commit()
        app = getattr(ctx.info, "app", None) or {}
        self.server = Subsonic(ctx, f"http://127.0.0.1:{app.get('port', 4533)}/m/{ctx.name}/app",
                               app.get("user", "pip"), app.get("user_header", "Remote-User"))
        self.queue: list[dict] = []
        self.at = 0
        self.token = 0                 # goes up with each song started: the monitor starts the new one
        self.playing = False
        self.held = False              # paused because another module's box covers the monitor (a video, a game)
        self.offset, self.since = 0.0, ctx.clock()
        self.volume = self._setting("volume", 60)
        self.unmuted = self.volume or 60
        self.radio = bool(ctx.settings.get("radio", True))
        self.seed: dict = {}           # what the radio keeps going from: {"genres": […], "artists": […]}
        self.big = False               # "show the music": the big now-playing covers the monitor
        self.songs = None              # how many songs the library has (None: not known yet)
        self.offer_from: float | None = None   # when the last offer window opened
        self._timer: asyncio.TimerHandle | None = None
        self.jobs: set[asyncio.Task] = set()
        self.actions = {"music": Action(self.check_music, self.do_music),
                        "look:music": Action(self.check_look, self.do_look)}
        self.api = MusicApi(self)

    # ---------------------------------------------------------------- small helpers
    def _setting(self, key: str, default: int, low: int = 0, high: int = 100) -> int:
        try:
            return max(low, min(high, int(self.ctx.settings.get(key, default))))
        except (TypeError, ValueError):
            return default

    def _changed(self) -> None:
        """Tell pip-web: the monitor and the Music page reload what they show."""
        self._arm()
        try:
            asyncio.get_running_loop().create_task(self.ctx.publish("changed"))
        except RuntimeError:   # no loop running (tests)
            pass

    def _spawn(self, coro) -> None:
        try:
            job = asyncio.get_running_loop().create_task(coro)
        except RuntimeError:   # no loop running (tests)
            coro.close()
            return
        self.jobs.add(job)
        job.add_done_callback(self.jobs.discard)

    def _screen(self):
        return self.ctx.module("screen")

    def _covered_by_other(self) -> bool:
        screen = self._screen()
        kind = screen.covered() if screen is not None else None
        return kind is not None and kind != BOX

    @property
    def track(self) -> dict | None:
        return self.queue[self.at] if 0 <= self.at < len(self.queue) else None

    def position(self) -> float:
        p = self.offset + (self.ctx.clock() - self.since if self.playing and not self.held else 0)
        length = (self.track or {}).get("seconds") or 0
        return max(0.0, min(p, length) if length else p)

    # ---------------------------------------------------------------- the queue
    def _start(self, index: int) -> None:
        """Start the song at `index` from its beginning."""
        self.at = index
        self.token += 1
        self.offset, self.since, self.playing = 0.0, self.ctx.clock(), True
        self.offer_from = self.ctx.clock()   # no offer soon after music
        if self.radio and len(self.queue) - self.at - 1 < REFILL_AT:
            self._spawn(self.refill())
        self._changed()

    def _trim(self) -> None:
        if self.at > KEEP_BEHIND:
            cut = self.at - KEEP_BEHIND
            self.queue, self.at = self.queue[cut:], self.at - cut
        self.queue = self.queue[:MAX_QUEUE]

    def set_queue(self, songs: list[dict], seed: dict | None = None) -> None:
        """Play these, replacing what was queued."""
        self.queue, self.seed = list(songs[:MAX_QUEUE]), seed or self._seed_of(songs)
        self._start(0)

    def add(self, songs: list[dict]) -> None:
        """Queue these after what's there (they play straight away if nothing is playing)."""
        if not self.track:
            return self.set_queue(songs)
        self.queue = (self.queue + list(songs))[:MAX_QUEUE]
        self.seed = self._seed_of(self.queue[self.at:])
        self._changed()

    @staticmethod
    def _seed_of(songs: list[dict]) -> dict:
        return {"genres": list(dict.fromkeys(s["genre"] for s in songs if s.get("genre")))[:3],
                "artists": list(dict.fromkeys(s["artist"] for s in songs if s.get("artist")))[:5]}

    def advance(self) -> None:
        """The song ended: the next one, or the end (the radio's adding more is waited for a moment)."""
        if self.at + 1 < len(self.queue):
            self._trim()
            return self._start(self.at + 1)
        if self.radio and self.queue:
            self._spawn(self._refill_then_go_on())
            self.playing, self.offset, self.since = False, self.position(), self.ctx.clock()
            return self._changed()
        self.clear()

    async def _refill_then_go_on(self) -> None:
        before = len(self.queue)
        await self.refill()
        if len(self.queue) > before and self.at + 1 < len(self.queue):
            self._trim()
            self._start(self.at + 1)
        else:
            self.clear()

    def clear(self) -> None:
        self.queue, self.at, self.playing, self.seed = [], 0, False, {}
        if self.big:
            self.big = False
            if (screen := self._screen()) is not None:
                screen.uncover(BOX)
        self._changed()

    async def refill(self) -> None:
        """The radio: add more like what's been playing, without Claude."""
        if not self.queue:
            return
        recent = {s["id"] for s in self.queue[-KEEP_BEHIND - 20:]}
        now = self.track or self.queue[-1]
        found: list[dict] = []
        try:
            found = [s for s in await self.server.similar(now["id"]) if s["id"] not in recent]
            if len(found) < RADIO_ADD // 2:
                artists = [a for a in (self.seed.get("artists") or [now["artist"]]) if a]
                for artist in random.sample(artists, k=min(2, len(artists))):
                    if artist:
                        r = await self.server.search(artist, songs=30, artists=0, albums=0)
                        found += [s for s in r["songs"] if close(s["artist"], artist) and s["id"] not in recent][:4]
            for genre in (self.seed.get("genres") or ([now["genre"]] if now.get("genre") else [])):
                if len(found) >= RADIO_ADD:
                    break
                found += [s for s in await self.server.random_songs(RADIO_ADD, genre) if s["id"] not in recent]
            if len(found) < 3:
                found += [s for s in await self.server.random_songs(RADIO_ADD) if s["id"] not in recent]
        except (httpx.HTTPError, ServerError) as e:
            log.warning("the radio couldn't find more: %s", type(e).__name__)
            return
        seen, more = set(recent), []
        for s in found:
            if s["id"] not in seen:
                seen.add(s["id"])
                more.append(s)
        random.shuffle(more)
        if more:
            self.queue = (self.queue + more[:RADIO_ADD])[:MAX_QUEUE]
            self._changed()

    # ---------------------------------------------------------------- moving on by itself
    def _arm(self) -> None:
        """One timer: a little after the song should end (in case no page says it did), or, paused,
        `paused_minutes` until it's cleared away."""
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None
        if not self.track:
            return
        if self.playing and not self.held:
            if not self.track["seconds"]:
                return
            wait = max(0.0, self.track["seconds"] - self.position()) + END_GRACE_S
        elif self.held:
            return
        else:
            wait = self._setting("paused_minutes", 60, 1, 24 * 60) * 60
        try:
            self._timer = asyncio.get_running_loop().call_later(wait, self._expire)
        except RuntimeError:   # no loop running (tests call _expire themselves)
            pass

    def _expire(self) -> None:
        self._timer = None
        if not self.track:
            return
        if self.playing and not self.held:
            if self.position() < self.track["seconds"]:
                return self._arm()
            return self.advance()
        if not self.playing:
            log.info("music paused a long while: cleared away")
            self.clear()

    def ended(self, token) -> bool:
        """The page that has Pip's sound says the song with this token ended (or wouldn't play): the next one."""
        try:
            token = int(token)
        except (TypeError, ValueError):
            return False
        if token != self.token or not self.track:
            return False
        self.advance()
        return True

    async def _watch(self) -> None:
        """While another module's box covers the monitor, the music waits (held), and carries on after."""
        while True:
            await asyncio.sleep(2)
            other = self._covered_by_other()
            if other and self.track and self.playing and not self.held:
                self.offset, self.since, self.held = self.position(), self.ctx.clock(), True
                self._changed()
            elif not other and self.held:
                self.since, self.held = self.ctx.clock(), False
                self._changed()

    async def _count(self) -> None:
        """How many songs the library has (offers only when there are some), now and every ten minutes."""
        while True:
            try:
                self.songs = (await self.server.scan_status())["songs"]
            except (httpx.HTTPError, ServerError, KeyError):
                self.songs = None
            await asyncio.sleep(600)

    def tasks(self) -> list:
        return [self._watch(), self._count()]

    # ---------------------------------------------------------------- controls
    def _set_volume(self, level: float) -> str:
        level = int(max(0, min(100, level)))
        if level:
            self.unmuted = level
        elif self.volume:
            self.unmuted = self.volume
        self.volume = level
        return "Muted." if level == 0 else f"Volume {level}."

    def control(self, op: str, level: float | None = None, call: Call | None = None) -> str:
        """Do one control on the music; returns what Pip says."""
        s = self.track
        if op == "what":
            return f"It's {named(s)}." if s else "Nothing's playing."
        if op == "radio_on":
            self.radio = True
            if s and len(self.queue) - self.at - 1 < REFILL_AT:
                self._spawn(self.refill())
            return "Radio's on: I'll keep it going."
        if op == "radio_off":
            self.radio = False
            return "Radio's off: it stops when the queue runs out."
        if not s:
            return "There's no music on. Ask me for some."
        if op == "stop":
            self.clear()
            return "Music off."
        if op == "pause":
            self.offset, self.since, self.playing = self.position(), self.ctx.clock(), False
            said = "Paused."
        elif op in ("resume", "play"):
            self.since, self.playing = self.ctx.clock(), True
            said = "Playing."
        elif op == "skip":
            if self.at + 1 >= len(self.queue) and not self.radio:
                self.clear()
                return "That was the last one."
            self.advance()
            return f"Next: {named(self.track)}." if self.track and self.playing else "Finding more…"
        elif op == "back":
            if self.position() > 5 or self.at == 0:
                self._start(self.at)
                return "From the start."
            self._start(self.at - 1)
            return f"Back to {named(self.track)}."
        elif op == "restart":
            self._start(self.at)
            return "From the start."
        elif op in ("louder", "quieter"):
            base = self.volume or (0 if op == "quieter" else self.unmuted - VOLUME_STEP)
            said = self._set_volume(base + (VOLUME_STEP if op == "louder" else -VOLUME_STEP))
            if self.volume == 100 and op == "louder":
                said = "That's as loud as it goes."
        elif op == "mute":
            said = self._set_volume(0)
        elif op == "unmute":
            said = "Sound's back on." if not self.volume else "It isn't muted."
            self._set_volume(self.volume or self.unmuted or self._setting("volume", 60))
        elif op == "volume":
            if level is None:
                return "To what volume? From 0 to 100."
            said = self._set_volume(level)
        elif op == "shuffle":
            rest = self.queue[self.at + 1:]
            random.shuffle(rest)
            self.queue = self.queue[:self.at + 1] + rest
            said = "Shuffled."
        elif op == "show":
            self.big = True
            if (screen := self._screen()) is not None:
                screen.cover(BOX)
            said = "It's up."
        elif op == "hide":
            self.big = False
            if (screen := self._screen()) is not None:
                screen.uncover(BOX)
            said = "Taken down."
        elif op == "like":
            self._spawn(self._star(s["id"]))
            pid = call.person_id if call is not None else None
            if pid:
                self.db.execute("INSERT OR REPLACE INTO music_likes VALUES (?, ?, ?, ?, ?)",
                                (pid, s["id"], s["title"], s["artist"], self.ctx.clock()))
                self.db.commit()
                return f"Saved {named(s)} to your liked songs."
            return f"Starred {named(s)}."
        else:
            raise Invalid(f"unknown music control {op}")
        self._changed()
        return said

    async def _star(self, song_id: str) -> None:
        try:
            await self.server.star(song_id)
        except (httpx.HTTPError, ServerError) as e:
            log.warning("couldn't star a song: %s", type(e).__name__)

    # ---------------------------------------------------------------- finding music
    async def find_music(self, query: str = "", kind: str = "", genre: str = "", picks=None, person_id: str | None = None
                   ) -> tuple[list[dict], str]:
        """Songs for what was asked, and how to say it ("Playing some jazz."). ([], why) if nothing matched."""
        if picks:
            return await self._picks(picks)
        if genre or kind == "genre":
            return await self._genre(genre or query)
        if kind == "playlist" or (not kind and fold(query) in ("my likes", "my liked songs", "liked songs", "my favorites")):
            if kind != "playlist" and person_id:
                return await self._likes(person_id)
            return await self._playlist(query)
        q = query.strip()
        if not q:
            songs = await self.server.random_songs(25)
            return songs, "Shuffling the library." if songs else "The library's empty."
        if not kind:   # a genre or a playlist by that exact name comes first ("jazz", "Road trip")
            genres = await self.server.genres()
            if any(fold(g["name"]) == fold(q) for g in genres):
                return await self._genre(q, genres)
            lists = await self.server.playlists()
            if any(fold(p["name"]) == fold(q) for p in lists):
                return await self._playlist(q, lists)
        r = await self.server.search(q, songs=40)
        if kind in ("", "artist"):
            if artist := next((a for a in r["artists"] if close(a["name"], q)), None) or (r["artists"][0] if kind == "artist" and r["artists"] else None):
                songs = await self.server.artist_songs(artist["id"])
                if songs:
                    return songs, f"Playing {artist['name']}."
        if kind in ("", "album"):
            if album := next((a for a in r["albums"] if close(a["name"], q)), None) or (r["albums"][0] if kind == "album" and r["albums"] else None):
                songs = await self.server.album(album["id"])
                if songs:
                    return songs, f"Playing {album['name']}" + (f" by {album['artist']}." if album["artist"] else ".")
        if r["songs"]:
            first = next((s for s in r["songs"] if close(s["title"], q)), r["songs"][0])
            return [first], f"Playing {named(first)}."
        return [], f"I couldn't find {q} in the music library."

    async def _genre(self, name: str, genres: list[dict] | None = None) -> tuple[list[dict], str]:
        genres = genres if genres is not None else await self.server.genres()
        g = next((g for g in genres if fold(g["name"]) == fold(name)), None) or \
            next((g for g in genres if fold(name) and (fold(name) in fold(g["name"]) or fold(g["name"]) in fold(name))), None)
        if g is None:
            some = ", ".join(x["name"] for x in genres[:8])
            return [], (f"There's no {name} in the music library." + (f" There's {some}." if some else ""))
        songs = await self.server.random_songs(25, g["name"])
        return songs, f"Playing some {g['name']}."

    async def _playlist(self, name: str, lists: list[dict] | None = None) -> tuple[list[dict], str]:
        lists = lists if lists is not None else await self.server.playlists()
        p = next((p for p in lists if fold(p["name"]) == fold(name)), None) or \
            next((p for p in lists if close(p["name"], name)), None)
        if p is None:
            return [], f"There's no playlist called {name}."
        return await self.server.playlist(p["id"]), f"Playing the {p['name']} playlist."

    async def _likes(self, person_id: str) -> tuple[list[dict], str]:
        rows = self.db.execute("SELECT song_id FROM music_likes WHERE person_id = ?", (person_id,)).fetchall()
        ids = [r["song_id"] for r in rows]
        random.shuffle(ids)
        songs = []
        for song_id in ids[:50]:
            try:
                songs.append(await self.server.get_song(song_id))
            except ServerError:   # gone from the library
                continue
        return songs, "Playing your liked songs." if songs else "You haven't liked any songs yet."

    async def _picks(self, picks) -> tuple[list[dict], str]:
        """Claude's own picks, each looked for in the library: only the ones that are there play."""
        out, missing = [], 0
        for p in list(picks)[:15]:
            title, artist = pick_parts(p)
            if not title:
                continue
            r = await self.server.search(title, songs=10, artists=0, albums=0)
            hit = next((s for s in r["songs"] if close(s["title"], title) and (not artist or close(s["artist"], artist))), None)
            if hit and hit["id"] not in {s["id"] for s in out}:
                out.append(hit)
            else:
                missing += 1
        if not out:
            return [], "None of those are in the music library."
        said = f"Here's a mix, starting with {named(out[0])}."
        return out, said + (f" ({missing} of them aren't in the library.)" if missing else "")

    # ---------------------------------------------------------------- Claude
    def check_music(self, a: dict, call: Call) -> dict:
        op = str(a.get("op") or "play").strip().lower().replace(" ", "_")
        op = {"next": "skip", "previous": "back", "unpause": "resume", "start": "play", "add": "queue",
              "set_volume": "volume", "radio": "radio_on", "star": "like", "take_down": "hide", "close": "hide"}.get(op, op)
        if op not in OPS:
            raise Invalid("which music op")
        plan = {"op": op}
        if op in ("play", "queue"):
            kind = str(a.get("kind") or "").strip().lower()
            if kind and kind not in KINDS:
                raise Invalid("kind is artist, album, song, playlist or genre")
            picks = a.get("picks")
            if picks is not None and not (isinstance(picks, list) and 1 <= len(picks) <= 15):
                raise Invalid("picks is a list of 1 to 15 songs")
            query = re.sub(r"\s+", " ", str(a.get("query") or "")).strip()[:120]
            genre = re.sub(r"\s+", " ", str(a.get("genre") or "")).strip()[:60]
            plan.update(kind=kind, picks=picks, query=query, genre=genre)
        elif op == "volume":
            try:
                plan["level"] = float(a.get("level"))
            except (TypeError, ValueError):
                raise Invalid("volume needs a level from 0 to 100") from None
            if not 0 <= plan["level"] <= 100:
                raise Invalid("volume needs a level from 0 to 100")
        return plan

    async def do_music(self, plan: dict, call: Call) -> str:
        op = plan["op"]
        if op not in ("play", "queue"):
            return self.control(op, plan.get("level"), call)
        try:
            songs, said = await self.find_music(plan["query"], plan["kind"], plan["genre"], plan["picks"], call.person_id)
        except (httpx.HTTPError, ServerError) as e:
            log.warning("finding music failed: %s", type(e).__name__)   # never what was asked for
            return "I can't reach the music library right now."
        if not songs:
            return said
        if op == "queue" and self.track:
            self.add(songs)
            return f"Added {len(songs)} song{'s' if len(songs) != 1 else ''} to the queue."
        self.set_queue(songs)
        return said

    def check_look(self, a: dict, call: Call) -> str:
        query = re.sub(r"\s+", " ", str(a.get("query") or "genres")).strip()
        if not 1 <= len(query) <= 120:
            raise Invalid("a music look-up needs a short query")
        return query

    async def do_look(self, query: str, call: Call) -> str:
        q = fold(query)
        try:
            if q in ("genres", "genre", "library", "what s there", "everything"):
                genres = await self.server.genres()
                text = "Genres in the music library (songs): " + ", ".join(f"{g['name']} ({g['songs']})" for g in genres[:40])
                if not genres:
                    text = "The music library has no genres (or no music yet)."
            elif q in ("playlists", "playlist"):
                lists = await self.server.playlists()
                text = "Playlists: " + (", ".join(f"{p['name']} ({p['songs']} songs)" for p in lists) or "none.")
            elif q in ("likes", "my likes", "liked songs", "my liked songs", "favorites"):
                if not call.person_id:
                    return "Liked songs are kept for people Pip recognises by voice; he isn't sure who's asking."
                rows = self.db.execute("SELECT title, artist FROM music_likes WHERE person_id = ? ORDER BY at DESC LIMIT 30",
                                       (call.person_id,)).fetchall()
                text = "Their liked songs: " + ("; ".join(f"{r['title']} - {r['artist']}" for r in rows) or "none yet.")
            else:
                r = await self.server.search(query, songs=12, artists=6, albums=6)
                genres = [g["name"] for g in await self.server.genres() if q and (q in fold(g["name"]) or fold(g["name"]) in q)]
                parts = []
                if genres:
                    parts.append("genres: " + ", ".join(genres))
                if r["artists"]:
                    parts.append("artists: " + ", ".join(a["name"] for a in r["artists"]))
                if r["albums"]:
                    parts.append("albums: " + "; ".join(f"{a['name']} ({a['artist']})" for a in r["albums"]))
                if r["songs"]:
                    parts.append("songs: " + "; ".join(f"{s['title']} - {s['artist']}" + (f" [{s['genre']}]" if s["genre"] else "")
                                                       for s in r["songs"]))
                text = (f"In the music library for '{query}': " + ". ".join(parts)) if parts else \
                    f"Nothing in the music library matches '{query}'. Try the genres."
        except (httpx.HTTPError, ServerError) as e:
            log.warning("a music look-up failed: %s", type(e).__name__)
            raise LookupError("the music library isn't answering") from None
        return text[:LOOK_LETTERS]

    def summary(self, call: Call) -> str:
        s = self.track
        if call.kind == "join":
            return self._offer_line() if not s else ""
        if not s:
            return ""
        up = self.queue[self.at + 1:self.at + 3]
        how = "waiting while the monitor shows something else" if self.held else "playing" if self.playing else "paused"
        line = f"Music on Pip's speaker: {how} {named(s)}" + (f" (from {s['album']})" if s.get("album") else "")
        if up:
            line += ", then " + " and ".join(named(x) for x in up)
        return line + f"; volume {self.volume}{' (muted)' if not self.volume else ''}; radio {'on' if self.radio else 'off'}."

    def _offer_line(self) -> str:
        """For a join-in check: may Pip offer music now? (OFFER_WINDOW_S at most once in offer_every_hours.)"""
        now = self.ctx.clock()
        if not self.ctx.settings.get("offers", True) or not self.songs or self._covered_by_other() \
                or not in_hours(self.ctx.settings.get("offer_hours", "10:00-22:00"), now):
            return ""
        every = self._setting("offer_every_hours", 4, 1, 7 * 24) * 3600
        if self.offer_from is None or now - self.offer_from >= every:
            self.offer_from = now
        if now - self.offer_from >= OFFER_WINDOW_S:
            return ""
        return ("Music: nothing's playing. If it really fits what they're doing (hanging out, studying, a quiet "
                "evening) and you haven't just offered, you may offer once to put some music on; otherwise PASS.")

    # ---------------------------------------------------------------- said to Pip
    def room_heard(self, text: str, call: Call) -> Done | None:
        """"Pip, skip", "pause the music", "what's this song?": done here at once while there's music, unless another
        module's box covers the monitor (then "pause" and "skip" are the video's or the game's)."""
        if call.kind != "direct" or not self.track or self._covered_by_other():
            return None
        found = control_in(text)
        return Done(self.control(found[0], found[1], call)) if found else None

    # ---------------------------------------------------------------- the monitor and the Music page
    def _song_out(self, s: dict) -> dict:
        base = f"/m/{self.ctx.name}/app/rest/"
        cover = f"{base}getCoverArt?id={s['cover']}&size=600&v=1.16.1&c=pip" if s.get("cover") else ""
        return {"title": s["title"], "artist": s["artist"], "album": s["album"], "seconds": s["seconds"], "cover": cover}

    def tv(self, shown: list[dict]) -> dict:
        s = self.track
        if not s:
            return {BOX: {}}
        base = f"/m/{self.ctx.name}/app/rest/"
        return {BOX: {"token": self.token, "src": f"{base}stream?id={s['id']}&format=raw&v=1.16.1&c=pip",
                      "playing": self.playing and not self.held, "held": self.held, "big": self.big,
                      "start": round(self.position(), 1), "volume": self.volume, "duck": self._setting("duck_volume", 12),
                      "song": self._song_out(s), "next": [self._song_out(x) for x in self.queue[self.at + 1:self.at + 4]]}}

    def page(self) -> dict:
        s = self.track
        return {"song": s and {**self._song_out(s), "position": round(self.position())},
                "playing": self.playing and not self.held, "held": self.held, "volume": self.volume, "radio": self.radio,
                "big": self.big, "at": self.at,
                "queue": [{**self._song_out(x), "index": i} for i, x in enumerate(self.queue) if i > self.at][:50],
                "songs": self.songs, "app": f"/m/{self.ctx.name}/app/"}

    async def dashboard(self, action: str, args: dict) -> dict:
        if action == "status":
            return self.page()
        if action in ("ended", "failed"):
            if action == "failed":
                log.warning("a song wouldn't play on the monitor: skipped")
            return {"ok": self.ended(args.get("token"))}
        if action == "play":
            plan = self.check_music({"op": "queue" if args.get("queue") else "play", "query": args.get("query"),
                                     "kind": args.get("kind"), "genre": args.get("genre")}, Call())
            said = await self.do_music(plan, Call())
        elif action == "control":
            said = self.control(str(args.get("op") or ""), args.get("level"), Call())
        elif action == "search":
            q = re.sub(r"\s+", " ", str(args.get("query") or "")).strip()[:120]
            if not q:
                return {"artists": [], "albums": [], "songs": [], "genres": await self.server.genres()}
            r = await self.server.search(q, songs=30, artists=8, albums=8)
            return {**r, "songs": [{**self._song_out(s), "id": s["id"]} for s in r["songs"]]}
        elif action == "play_song":
            try:
                hit = await self.server.get_song(str(args.get("id") or ""))
            except ServerError:
                raise Invalid("That song isn't in the library any more.") from None
            (self.add if args.get("queue") else self.set_queue)([hit])
            said = f"Queued {named(hit)}." if args.get("queue") else f"Playing {named(hit)}."
        elif action == "remove":
            i = int(args.get("index", -1))
            if not self.at < i < len(self.queue):
                raise Invalid("That's not in the queue.")
            del self.queue[i]
            self._changed()
            said = "Removed."
        elif action == "up":
            i = int(args.get("index", -1))
            if not self.at + 1 < i < len(self.queue):
                raise Invalid("It can't go up.")
            self.queue[i - 1], self.queue[i] = self.queue[i], self.queue[i - 1]
            self._changed()
            said = "Moved up."
        elif action == "scan":
            await self.server.scan()
            said = "Looking for new music in the folder."
        else:
            return {"error": f"unknown action {action}"}
        return {**self.page(), "said": said}

    # ---------------------------------------------------------------- Settings → Your data
    def export_data(self) -> dict | None:
        rows = self.db.execute("SELECT person_id, title, artist, at FROM music_likes ORDER BY at").fetchall()
        return {"liked_songs": [dict(r) for r in rows]}

    async def wipe_data(self) -> int:
        n = self.db.execute("DELETE FROM music_likes").rowcount
        self.db.commit()
        return n

    async def forget_person(self, person_id: str, name: str) -> int:
        n = self.db.execute("DELETE FROM music_likes WHERE person_id = ?", (person_id,)).rowcount
        self.db.commit()
        return n


class MusicApi:
    """What other modules may do with the music (they list "music" in their module.toml's `uses`).

    play(what)   put on what's asked ("jazz", "Taylor Swift", "Road trip", "" for anything), or "stop" to turn it
                 off; returns what Pip would say (the routines module's music step, D-156)
    playing()    is music on right now?
    """

    def __init__(self, music: Music):
        self._m = music

    async def play(self, what: str) -> str:
        what = re.sub(r"\s+", " ", str(what or "")).strip()[:120]
        if fold(what) in ("stop", "off", "pause"):
            return self._m.control("stop") if self._m.track else ""
        try:
            songs, said = await self._m.find_music(what)
        except (httpx.HTTPError, ServerError) as e:
            log.warning("a routine's music failed: %s", type(e).__name__)
            return "I couldn't reach the music library."
        if songs:
            self._m.set_queue(songs)
        return said

    def playing(self) -> bool:
        return bool(self._m.track and self._m.playing)


def setup(ctx) -> Module:
    return Music(ctx)
