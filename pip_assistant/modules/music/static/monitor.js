// The music on the monitor (D-156). module.py tv() sends, every time the monitor's data comes:
// {token, src, playing, held, big, start, volume, duck, song: {title, artist, album, seconds, cover}, next: [...]},
// or {} when there's no music. There's usually no box for it on the screen, so it listens (PipMonitor.listen) instead
// of drawing one: one Audio element plays the song from the music server (through pip-web, /m/music/app/), and a
// small now-playing strip sits at the bottom of the screen. "Pip, show the music" covers the monitor with the big
// "music" box (PipMonitor.box), with the cover picture and what's next.
//   - `token` goes up for each song started: a new token loads `src` and plays it from `start`.
//   - `playing` false pauses it (paused by voice, or `held` while a video, game or party covers the monitor).
//   - The volume follows Pip: `duck` while he's listening, thinking or talking (h.state()), else `volume`.
//   - Only the page that has Pip's sound plays it out loud (h.soundHere(): the monitor, or a phone that has him,
//     D-149); others play it silently, to keep up. That page tells Pip when a song ends (or won't play), so the
//     next one starts.
(() => {
  const QUIET_WHEN = new Set(["listening", "thinking", "speaking", "interrupted", "ringing"]);
  const audio = new Audio();
  audio.preload = "auto";
  let help = null, data = {}, token = 0, told = 0;

  const style = document.createElement("style");
  style.textContent = `
    #music-strip { position: fixed; left: 50%; bottom: 1.2rem; transform: translateX(-50%); z-index: 40;
      display: flex; align-items: center; gap: .9rem; max-width: 60vw; padding: .5rem 1.2rem .5rem .5rem;
      border-radius: 999px; background: rgba(20,20,28,.82); box-shadow: 0 .3rem 1.2rem rgba(0,0,0,.4);
      font-size: 1.3rem; transition: opacity .4s; }
    #music-strip.off { opacity: 0; pointer-events: none; }
    #music-strip img, #music-strip .no-art { width: 2.8rem; height: 2.8rem; border-radius: 50%; object-fit: cover;
      background: rgba(255,255,255,.1); flex: none; display: flex; align-items: center; justify-content: center; }
    #music-strip .words { min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    #music-strip .words small { color: var(--muted); margin-left: .5rem; }
    #music-strip .bar { position: absolute; left: 1.5rem; right: 1.5rem; bottom: .25rem; height: 2px;
      background: rgba(255,255,255,.12); border-radius: 2px; overflow: hidden; }
    #music-strip .bar i { display: block; height: 100%; width: 0; background: var(--good); }
    .music-big { flex: 1; min-height: 0; display: grid; grid-template-columns: auto 1fr; gap: 2rem; align-items: center; }
    .music-big img, .music-big .no-art { width: min(34vh, 30vw); height: min(34vh, 30vw); border-radius: 1.2rem;
      object-fit: cover; background: rgba(255,255,255,.07); display: flex; align-items: center; justify-content: center;
      font-size: 6rem; color: var(--muted); }
    .music-big .t { font-size: 2.8rem; font-weight: 700; line-height: 1.15; text-wrap: balance; }
    .music-big .a { font-size: 1.8rem; margin-top: .5rem; }
    .music-big .al { font-size: 1.4rem; color: var(--muted); margin-top: .3rem; }
    .music-big .bar { height: .4rem; background: rgba(255,255,255,.12); border-radius: .2rem; margin-top: 1.4rem; overflow: hidden; }
    .music-big .bar i { display: block; height: 100%; width: 0; background: var(--good); }
    .music-big .next { grid-column: 1 / -1; color: var(--muted); font-size: 1.3rem; }
    .music-big .next b { color: inherit; font-weight: 600; }`;
  document.head.appendChild(style);

  const strip = document.createElement("div");
  strip.id = "music-strip";
  strip.className = "off";
  document.body.appendChild(strip);

  function volume() {
    if (help && help.soundHere && !help.soundHere()) return 0;   // a phone has Pip's sound, or just a viewer (D-149)
    const quiet = help && QUIET_WHEN.has(help.state());
    return Math.max(0, Math.min(100, quiet ? Math.min(data.volume ?? 60, data.duck ?? 12) : (data.volume ?? 60))) / 100;
  }

  function tell(action) {   // the song ended or won't play: only the page with Pip's sound says so, once per song
    if (!help || !help.soundHere || !help.soundHere() || told === token) return;
    told = token;
    fetch("/api/m/music", { method: "POST", headers: { "Content-Type": "application/json" },
                            body: JSON.stringify({ action, token }) }).catch(() => { /* Pip's timer moves on */ });
  }

  const art = (s, h) => s && s.cover ? `<img src="${h.esc(s.cover)}" alt="">` : `<div class="no-art">♪</div>`;

  function drawStrip(d, h) {
    const show = d.token && d.song && !d.big && !d.held;
    strip.classList.toggle("off", !show);
    if (!show) return;
    const key = `${d.token}`;
    if (strip.dataset.key !== key) {
      strip.dataset.key = key;
      strip.innerHTML = `${art(d.song, h)}<div class="words">${d.playing ? "" : "❚❚ "}${h.esc(d.song.title)}<small>${h.esc(d.song.artist)}</small></div><div class="bar"><i></i></div>`;
    } else {
      const words = strip.querySelector(".words");
      if (words) words.innerHTML = `${d.playing ? "" : "❚❚ "}${h.esc(d.song.title)}<small>${h.esc(d.song.artist)}</small>`;
    }
  }

  function sync(d, h) {
    help = h; data = d;
    drawStrip(d, h);
    if (!d.token) {
      if (!audio.paused) audio.pause();
      token = 0;
      return;
    }
    if (d.token !== token) {
      token = d.token;
      audio.src = d.src;
      const start = d.start || 0;
      if (start > 1) audio.addEventListener("loadedmetadata", () => { audio.currentTime = start; }, { once: true });
    }
    audio.volume = volume();
    if (d.playing && audio.paused) audio.play().catch(() => { /* not allowed or a bad file: "error" tells Pip */ });
    else if (!d.playing && !audio.paused) audio.pause();
  }

  PipMonitor.listen("music", sync);

  PipMonitor.box("music", (box, section, d, h) => {
    if (!d.token || !d.song) return h.fill(box, "Music", h.none("No music on. Say “Pip, play some music”."));
    const next = (d.next || []).slice(0, 3).map((s) => `<b>${h.esc(s.title)}</b> · ${h.esc(s.artist)}`).join("   ·   ");
    box.innerHTML = `<div class="music-big">${art(d.song, h)}<div><div class="t">${d.playing ? "" : "❚❚ "}${h.esc(d.song.title)}</div>
      <div class="a">${h.esc(d.song.artist)}</div><div class="al">${h.esc(d.song.album)}</div><div class="bar"><i></i></div></div>
      ${next ? `<div class="next">Up next: ${next}</div>` : ""}</div>`;
    box.classList.add("keep-awake");   // the screen doesn't doze while the big view is up
  });

  audio.addEventListener("ended", () => tell("ended"));
  audio.addEventListener("error", () => { if (audio.src && token) tell("failed"); });

  // The volume follows Pip, and the progress bars move (several times a second: only numbers).
  setInterval(() => {
    if (!token) return;
    const v = volume();
    if (Math.abs(audio.volume - v) > 0.001) audio.volume = v;
    const length = audio.duration || (data.song && data.song.seconds) || 0;
    const width = length ? `${Math.min(100, (audio.currentTime / length) * 100)}%` : "0";
    document.querySelectorAll("#music-strip .bar i, .music-big .bar i").forEach((i) => { i.style.width = width; });
  }, 250);
})();
