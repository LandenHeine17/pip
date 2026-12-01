"""A small client for the music server's Subsonic API (Navidrome, D-156), only what the music module uses.

The server runs on this Pi (deploy/music-server.sh) and listens only on 127.0.0.1. It trusts the header
`Remote-User` from 127.0.0.1 for who's signed in, so Pip asks as its own user, "pip", without a password (module.toml
[app]). Every song comes back as a small dict: {"id", "title", "artist", "artist_id", "album", "album_id", "genre",
"seconds", "cover"}.
"""
import random
import re
import unicodedata

API = "/rest/"
CLIENT = {"v": "1.16.1", "c": "pip", "f": "json"}


class ServerError(RuntimeError):
    """The music server answered, but with an error (it says what)."""


def song(x: dict) -> dict:
    return {"id": str(x.get("id", "")), "title": str(x.get("title") or "Untitled"), "artist": str(x.get("artist") or ""),
            "artist_id": str(x.get("artistId") or ""), "album": str(x.get("album") or ""),
            "album_id": str(x.get("albumId") or ""), "genre": str(x.get("genre") or ""),
            "seconds": int(x.get("duration") or 0), "cover": str(x.get("coverArt") or "")}


def fold(text: str) -> str:
    """How names are compared: lower case, no accents or punctuation, no "the " in front ("Beyoncé" = "beyonce")."""
    t = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode().lower()
    t = re.sub(r"&", " and ", t)
    t = re.sub(r"[^a-z0-9 ]+", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t[4:] if t.startswith("the ") else t


def close(a: str, b: str) -> bool:
    """Do these two names mean the same thing? Equal once folded, or one is the other with a bit more
    ("Bohemian Rhapsody" and "Bohemian Rhapsody (Remastered 2011)")."""
    a, b = fold(a), fold(b)
    return bool(a and b) and (a == b or (len(min(a, b, key=len)) >= 4 and (b.startswith(a) or a.startswith(b))))


class Subsonic:
    def __init__(self, ctx, base: str, user: str, header: str = "Remote-User"):
        self.ctx, self.base, self.user, self.header = ctx, base.rstrip("/"), user, header

    async def call(self, method: str, **params) -> dict:
        async with self.ctx.http(timeout=8.0) as http:
            r = await http.get(f"{self.base}{API}{method}", params={**CLIENT, **params}, headers={self.header: self.user})
            r.raise_for_status()
            body = r.json().get("subsonic-response") or {}
        if body.get("status") != "ok":
            raise ServerError(str((body.get("error") or {}).get("message") or "the music server said no"))
        return body

    async def ping(self) -> bool:
        await self.call("ping")
        return True

    async def search(self, query: str, songs: int = 20, artists: int = 5, albums: int = 5) -> dict:
        r = (await self.call("search3", query=query, songCount=songs, artistCount=artists, albumCount=albums)).get("searchResult3") or {}
        return {"artists": [{"id": str(a.get("id")), "name": str(a.get("name") or "")} for a in r.get("artist") or []],
                "albums": [{"id": str(a.get("id")), "name": str(a.get("name") or ""), "artist": str(a.get("artist") or "")}
                           for a in r.get("album") or []],
                "songs": [song(s) for s in r.get("song") or []]}

    async def genres(self) -> list[dict]:
        r = (await self.call("getGenres")).get("genres") or {}
        return sorted(({"name": str(g.get("value") or ""), "songs": int(g.get("songCount") or 0)} for g in r.get("genre") or []
                       if g.get("value")), key=lambda g: -g["songs"])

    async def random_songs(self, size: int = 20, genre: str = "") -> list[dict]:
        r = (await self.call("getRandomSongs", size=size, **({"genre": genre} if genre else {}))).get("randomSongs") or {}
        return [song(s) for s in r.get("song") or []]

    async def artist_songs(self, artist_id: str, limit: int = 60) -> list[dict]:
        """Every song of an artist's albums (up to `limit`), shuffled."""
        r = (await self.call("getArtist", id=artist_id)).get("artist") or {}
        out = []
        for a in (r.get("album") or [])[:12]:
            out += await self.album(str(a.get("id")))
            if len(out) >= limit:
                break
        random.shuffle(out)
        return out[:limit]

    async def album(self, album_id: str) -> list[dict]:
        r = (await self.call("getAlbum", id=album_id)).get("album") or {}
        return [song(s) for s in r.get("song") or []]

    async def get_song(self, song_id: str) -> dict:
        return song((await self.call("getSong", id=song_id)).get("song") or {})

    async def playlists(self) -> list[dict]:
        r = (await self.call("getPlaylists")).get("playlists") or {}
        return [{"id": str(p.get("id")), "name": str(p.get("name") or ""), "songs": int(p.get("songCount") or 0)}
                for p in r.get("playlist") or []]

    async def playlist(self, playlist_id: str) -> list[dict]:
        r = (await self.call("getPlaylist", id=playlist_id)).get("playlist") or {}
        return [song(s) for s in r.get("entry") or []]

    async def similar(self, song_id: str, count: int = 15) -> list[dict]:
        """Songs like this one. The server finds them only with an outside service, which is switched off (nothing
        leaves the Pi, D-156), so this is usually empty, and the radio falls back to the same artists and genre."""
        try:
            r = (await self.call("getSimilarSongs", id=song_id, count=count)).get("similarSongs") or {}
        except ServerError:
            return []
        return [song(s) for s in r.get("song") or []]

    async def star(self, song_id: str) -> None:
        await self.call("star", id=song_id)

    async def scan(self) -> None:
        await self.call("startScan")

    async def scan_status(self) -> dict:
        r = (await self.call("getScanStatus")).get("scanStatus") or {}
        return {"scanning": bool(r.get("scanning")), "songs": int(r.get("count") or 0)}
