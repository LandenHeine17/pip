"""Music (D-156): finding songs in the library, the queue and the radio, the controls said to Pip, offers, the monitor,
waiting while something else covers the monitor, liked songs, and the routines' music step. The music server is
faked (FakeServer below answers the Subsonic calls the module makes)."""
import json

import httpx
import pytest

from pip_assistant.common.modules import ROOT, read
from pip_assistant.core.modules import Call, Done, Invalid, Registry
from pip_assistant.modules.music.module import control_in, in_hours, pick_parts
from pip_assistant.modules.music.subsonic import close, fold


def s(i, title, artist, genre="Jazz", album="Album", seconds=200):
    return {"id": i, "title": title, "artist": artist, "artistId": "ar-" + artist, "album": album, "albumId": "al-" + album,
            "genre": genre, "duration": seconds, "coverArt": "c" + i}


LIBRARY = [s("1", "So What", "Miles Davis", album="Kind of Blue"), s("2", "Blue in Green", "Miles Davis", album="Kind of Blue"),
           s("3", "Take Five", "Dave Brubeck"), s("4", "Shake It Off", "Taylor Swift", "Pop", "1989"),
           s("5", "Blank Space", "Taylor Swift", "Pop", "1989"), s("6", "Clair de Lune", "Debussy", "Classical", "Suite")]


class FakeServer:
    """The Subsonic API, as Navidrome answers it, over the tiny LIBRARY above."""

    def __init__(self):
        self.asked, self.starred, self.down = [], [], False

    def ok(self, **body):
        return httpx.Response(200, json={"subsonic-response": {"status": "ok", "version": "1.16.1", **body}})

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if self.down:
            raise httpx.ConnectError("refused")
        method = request.url.path.rsplit("/", 1)[-1]
        q = dict(request.url.params)
        self.asked.append((method, q, request.headers.get("Remote-User")))
        if method == "search3":
            words = fold(q["query"])
            songs = [x for x in LIBRARY if words in fold(x["title"]) or words in fold(x["artist"]) or words in fold(x["album"])]
            artists = sorted({x["artist"] for x in LIBRARY if words in fold(x["artist"])})
            albums = sorted({(x["album"], x["artist"]) for x in LIBRARY if words in fold(x["album"])})
            return self.ok(searchResult3={"song": songs[:int(q.get("songCount", 20))],
                                          "artist": [{"id": "ar-" + a, "name": a} for a in artists][:int(q.get("artistCount", 5))],
                                          "album": [{"id": "al-" + a, "name": a, "artist": b} for a, b in albums][:int(q.get("albumCount", 5))]})
        if method == "getGenres":
            names = sorted({x["genre"] for x in LIBRARY})
            return self.ok(genres={"genre": [{"value": g, "songCount": sum(x["genre"] == g for x in LIBRARY)} for g in names]})
        if method == "getRandomSongs":
            return self.ok(randomSongs={"song": [x for x in LIBRARY if not q.get("genre") or x["genre"] == q["genre"]]})
        if method == "getArtist":
            name = q["id"].removeprefix("ar-")
            return self.ok(artist={"album": [{"id": "al-" + a} for a in sorted({x["album"] for x in LIBRARY if x["artist"] == name})]})
        if method == "getAlbum":
            name = q["id"].removeprefix("al-")
            return self.ok(album={"song": [x for x in LIBRARY if x["album"] == name]})
        if method == "getSong":
            hit = next((x for x in LIBRARY if x["id"] == q["id"]), None)
            return self.ok(song=hit) if hit else httpx.Response(200, json={"subsonic-response": {"status": "failed", "error": {"code": 70, "message": "not found"}}})
        if method == "getPlaylists":
            return self.ok(playlists={"playlist": [{"id": "p1", "name": "Road trip", "songCount": 2}]})
        if method == "getPlaylist":
            return self.ok(playlist={"entry": [LIBRARY[3], LIBRARY[2]]})
        if method == "getSimilarSongs":
            return self.ok(similarSongs={})
        if method == "star":
            self.starred.append(q["id"])
            return self.ok()
        if method == "getScanStatus":
            return self.ok(scanStatus={"scanning": False, "count": len(LIBRARY)})
        return self.ok()


class Speaker:
    def __init__(self, person_id):
        self.person_id, self.level, self.guest = person_id, "sure", False


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("PIP_DATA", str(tmp_path))
    now = [1000.0]
    server = FakeServer()
    reg = Registry.load({}, infos=[read(ROOT / "screen"), read(ROOT / "music")], db_path=tmp_path / "pip.db",
                        transport=httpx.MockTransport(server), clock=lambda: now[0])
    return reg, reg.modules["music"], reg.modules["screen"], now, server


async def ask(reg, verb, call=None, **a):
    act, call = reg.action(f"look:{a['kind']}" if verb == "look" else verb), call or Call()   # a look-up: "look:<kind>"
    out = act.do(act.check({"do": verb, **a}, call), call)
    return await out if hasattr(out, "__await__") else out


# ---------------------------------------------------------------- understanding what's said
@pytest.mark.parametrize("said, op, level", [
    ("Pip, pause", "pause", None), ("Hey Pip, pause the music.", "pause", None), ("Pip, play", "resume", None),
    ("Pip, keep playing", "resume", None), ("Pip, skip", "skip", None), ("Pip, next song", "skip", None),
    ("Pip, skip this song", "skip", None), ("Pip, go back", "back", None), ("Pip, previous song", "back", None),
    ("Pip, play that again", "restart", None), ("Pip, stop the music", "stop", None),
    ("Pip, turn off the music", "stop", None), ("Pip, louder", "louder", None), ("Pip, turn it down", "quieter", None),
    ("Pip, set the volume to thirty", "volume", 30), ("Pip, volume 20", "volume", 20), ("Pip, mute it", "mute", None),
    ("Pip, what's this song?", "what", None), ("Pip, who sings this?", "what", None),
    ("Pip, what song is this", "what", None), ("Pip, I like this song", "like", None),
    ("Pip, I love this", "like", None), ("Pip, shuffle", "shuffle", None), ("Pip, show the music", "show", None),
    ("Pip, stop the radio", "radio_off", None),
])
def test_controls(said, op, level):
    assert control_in(said) == (op, level)


@pytest.mark.parametrize("said", ["Pip, play some jazz", "Pip, stop", "Pip, skip to the chorus and tell me the words",
                                  "what's the weather", "Pip, pause the video for me later"])
def test_not_controls(said):
    assert control_in(said) is None


def test_names_and_picks():
    assert close("Bohemian Rhapsody", "Bohemian Rhapsody (Remastered 2011)") and close("Beyoncé", "beyonce")
    assert close("The Beatles", "Beatles")
    assert not close("Up", "Upside Down")   # too short to count as the start of a longer name
    assert pick_parts("So What - Miles Davis") == ("So What", "Miles Davis")
    assert pick_parts("Take Five by Dave Brubeck") == ("Take Five", "Dave Brubeck")
    assert pick_parts({"title": "X", "artist": "Y"}) == ("X", "Y")


def test_offer_hours():
    import time
    noon = time.mktime((2026, 12, 1, 12, 0, 0, 0, 0, -1))
    night = time.mktime((2026, 12, 1, 23, 30, 0, 0, 0, -1))
    assert in_hours("10:00-22:00", noon) and not in_hours("10:00-22:00", night) and in_hours("22:00-02:00", night)
    assert not in_hours("whenever", noon)


# ---------------------------------------------------------------- playing
async def test_play_a_genre_an_artist_an_album_a_song_and_a_playlist(env):
    reg, m, screen, now, server = env
    assert await ask(reg, "music", op="play", genre="jazz") == "Playing some Jazz."
    assert {x["artist"] for x in m.queue} == {"Miles Davis", "Dave Brubeck"} and m.playing
    assert await ask(reg, "music", op="play", query="taylor swift") == "Playing Taylor Swift."
    assert {x["title"] for x in m.queue} == {"Shake It Off", "Blank Space"}
    assert (await ask(reg, "music", op="play", query="Kind of Blue", kind="album")).startswith("Playing Kind of Blue")
    assert [x["title"] for x in m.queue] == ["So What", "Blue in Green"]   # an album, in order
    assert await ask(reg, "music", op="play", query="take five") == "Playing “Take Five” by Dave Brubeck."
    assert await ask(reg, "music", op="play", query="road trip") == "Playing the Road trip playlist."
    assert await ask(reg, "music", op="play", query="polka") == "I couldn't find polka in the music library."
    assert (await ask(reg, "music", op="play", genre="metal")).startswith("There's no metal in the music library.")
    # Pip asks the server as its own user, by the trusted header: never a password
    assert all(user == "pip" for _, _, user in server.asked) and not any("p" in q or "t" in q for _, q, _ in server.asked)


async def test_claudes_picks_only_play_what_is_there(env):
    reg, m, *_ = env
    said = await ask(reg, "music", op="play", picks=["So What - Miles Davis", "Clair de Lune by Debussy", "Not Here - Nobody"])
    assert said == "Here's a mix, starting with “So What” by Miles Davis. (1 of them aren't in the library.)"
    assert [x["title"] for x in m.queue] == ["So What", "Clair de Lune"]
    assert await ask(reg, "music", op="play", picks=["Nope - Nobody"]) == "None of those are in the music library."
    with pytest.raises(Invalid):
        reg.action("music").check({"do": "music", "op": "play", "picks": "So What"}, Call())


async def test_queue_controls_and_the_radio(env):
    reg, m, screen, now, server = env
    await ask(reg, "music", op="play", query="Kind of Blue", kind="album")
    token = m.token
    assert await ask(reg, "music", op="queue", query="take five") == "Added 1 song to the queue."
    assert [x["title"] for x in m.queue] == ["So What", "Blue in Green", "Take Five"]
    assert m.control("skip") == "Next: “Blue in Green” by Miles Davis." and m.token == token + 1
    assert m.control("pause") == "Paused." and not m.playing
    assert m.control("resume") == "Playing." and m.playing
    assert m.control("volume", 30) == "Volume 30." and m.control("louder") == "Volume 40."
    assert m.control("what") == "It's “Blue in Green” by Miles Davis."
    # the radio refills when the queue runs low (no Claude): the same artists and genre, nothing just played
    await m.refill()
    titles = [x["title"] for x in m.queue]
    assert len(titles) == len(set(titles)) > 3
    m.radio = False
    m.at = len(m.queue) - 1
    assert m.control("skip") == "That was the last one." and m.track is None


async def test_a_song_ending_on_the_monitor_starts_the_next(env):
    reg, m, *_ = env
    await ask(reg, "music", op="play", query="Kind of Blue", kind="album")
    box = reg.tv()["boxes"]["music"]
    assert box["src"] == "/m/music/app/rest/stream?id=1&format=raw&v=1.16.1&c=pip" and box["song"]["title"] == "So What"
    assert box["song"]["cover"].startswith("/m/music/app/rest/getCoverArt?id=c1")
    assert not (await m.dashboard("ended", {"token": box["token"] - 1}))["ok"]   # an old song: nothing
    assert (await m.dashboard("ended", {"token": box["token"]}))["ok"]
    assert m.track["title"] == "Blue in Green"


async def test_timer_moves_on_if_no_page_says(env):
    reg, m, screen, now, server = env
    await ask(reg, "music", op="play", query="Kind of Blue", kind="album")
    now[0] += 100
    m._expire()
    assert m.track["title"] == "So What"           # not over yet
    now[0] += 200
    m._expire()
    assert m.track["title"] == "Blue in Green"
    m.control("pause")
    now[0] += 3600
    m._expire()
    assert m.track is None                          # paused an hour: cleared away


async def test_waits_while_something_else_covers_the_monitor(env):
    reg, m, screen, now, server = env
    await ask(reg, "music", op="play", genre="pop")
    assert m.room_heard("Pip, skip", Call()) is not None
    real = screen.api.covered
    screen.api.covered = lambda: "video"   # a video goes up (the youtube module isn't loaded here)
    assert m.room_heard("Pip, pause", Call()) is None   # that's the video's now
    assert m._covered_by_other()
    m.offset, m.held = m.position(), True
    assert reg.tv()["boxes"]["music"]["playing"] is False
    assert "waiting while the monitor shows something else" in m.summary(Call())
    screen.api.covered = real
    m.held = False
    # its own big view isn't "something else"
    assert m.control("show") == "It's up." and screen.api.covered() == "music" and not m._covered_by_other()
    assert m.room_heard("Pip, pause", Call()) == Done("Paused.")
    assert m.control("hide") == "Taken down." and screen.api.covered() is None


async def test_said_to_pip_without_claude(env):
    reg, m, *_ = env
    assert m.room_heard("Pip, skip", Call()) is None   # no music: Claude's
    await ask(reg, "music", op="play", query="take five")
    assert m.room_heard("Pip, what's this song?", Call()) == "It's “Take Five” by Dave Brubeck."
    assert m.room_heard("Pip, pause", Call(kind="room")) is None   # room talk is never a control
    assert m.room_heard("Pip, stop the music", Call()) == "Music off." and m.track is None


async def test_liked_songs_are_kept_per_person_and_forgotten(env):
    reg, m, screen, now, server = env
    await ask(reg, "music", op="play", query="take five")
    sam = Call(speaker=Speaker("sam"))
    assert m.room_heard("Pip, I like this song", sam) == "Saved “Take Five” by Dave Brubeck to your liked songs."
    assert m.room_heard("Pip, I like this song", Call()) == "Starred “Take Five” by Dave Brubeck."   # not sure who: starred only
    assert "Take Five - Dave Brubeck" in await ask(reg, "look", sam, kind="music", query="likes")
    assert await ask(reg, "music", sam, op="play", query="my liked songs") == "Playing your liked songs."
    assert reg.export_data()["music"]["liked_songs"][0]["title"] == "Take Five"
    assert await m.forget_person("sam", "Sam") == 1 and await m.wipe_data() == 0


async def test_look_ups(env):
    reg, *_ = env
    assert await ask(reg, "look", kind="music", query="genres") == "Genres in the music library (songs): Jazz (3), Pop (2), Classical (1)"
    found = await ask(reg, "look", kind="music", query="miles")
    assert "artists: Miles Davis" in found and "So What - Miles Davis [Jazz]" in found
    assert "Road trip (2 songs)" in await ask(reg, "look", kind="music", query="playlists")


async def test_summaries_and_offers(env):
    reg, m, screen, now, server = env
    import time
    now[0] = time.mktime((2026, 12, 1, 15, 0, 0, 0, 0, -1))
    assert m.summary(Call()) == ""                        # nothing on: nothing with every request
    assert m.summary(Call(kind="join")) == ""             # the library's size isn't known yet: no offer
    m.songs = 6
    assert "you may offer once" in m.summary(Call(kind="join"))
    now[0] += 11 * 60
    assert m.summary(Call(kind="join")) == ""             # the window has passed
    now[0] += 4 * 3600
    assert "you may offer once" in m.summary(Call(kind="join"))   # hours later, again
    await ask(reg, "music", op="play", query="take five")
    assert m.summary(Call(kind="join")) == ""
    assert m.summary(Call()).startswith("Music on Pip's speaker: playing “Take Five” by Dave Brubeck")
    now[0] = time.mktime((2026, 12, 1, 23, 30, 0, 0, 0, -1))
    m.control("stop")
    m.offer_from = None
    assert m.summary(Call(kind="join")) == ""             # never at night


async def test_server_down(env):
    reg, m, screen, now, server = env
    server.down = True
    assert await ask(reg, "music", op="play", genre="jazz") == "I can't reach the music library right now."
    with pytest.raises(LookupError):
        await ask(reg, "look", kind="music", query="genres")


async def test_routines_play_and_stop_music(env):
    reg, m, *_ = env
    assert await m.api.play("jazz") == "Playing some Jazz." and m.api.playing()
    assert await m.api.play("stop") == "Music off." and not m.api.playing()


def test_the_app_is_declared():
    info = read(ROOT / "music")
    assert info.app == {"port": 4533, "user_header": "Remote-User", "user": "pip", "signed": ("rest/stream", "rest/getCoverArt")}
    assert json.dumps(info.boxes["music"]["label"]) == '"Music"' and (info.path / "static" / "monitor.js").exists()
