// The Party Fowl box on the monitor (D-155; module.toml [monitor.party]). module.py tv() sends {url, problem} while
// the game is up. The game's host screen goes in an iframe, made once (drawing the box again leaves it alone, or the
// game would start a new room). pip-core then presses its "Click anywhere" through the browser's DevTools port
// (cdp.py), and the game makes itself full screen: allow="fullscreen" lets it.
// Only the monitor itself (h.isMonitor()) opens the game: a phone or a laptop showing the screen would open a second
// host screen, so they just say it's on the TV.
(() => {
  const style = document.createElement("style");
  style.textContent = `
    .pf-game { flex: 1; min-height: 0; width: 100%; border: 0; border-radius: 1rem; background: #1a0b2e; display: block; }
    .pf-said { flex: 1; display: flex; align-items: center; justify-content: center; text-align: center; font-size: 2rem; color: var(--muted); }
    .pf-problem { margin-top: .7rem; font-size: 1.3rem; color: #ffb4a8; }
    .pf-problem:empty { display: none; }`;
  document.head.appendChild(style);

  PipMonitor.box("party", (box, section, d, h) => {
    if (!d.url) return h.fill(box, "Party Fowl", h.none("No game up"));
    if (!h.isMonitor || !h.isMonitor()) {
      return h.fill(box, "Party Fowl", `<div class="pf-said">🐔 Party Fowl is on the TV</div>`);
    }
    let frame = box.querySelector("iframe.pf-game");
    if (!frame || frame.dataset.url !== d.url) {
      box.innerHTML = `<iframe class="pf-game" allow="autoplay; fullscreen" src="${h.esc(d.url)}" data-url="${h.esc(d.url)}"></iframe>` +
                      `<div class="pf-problem"></div>`;
    }
    box.classList.add("keep-awake");   // the screen doesn't doze (dim) during a game
    box.querySelector(".pf-problem").textContent = d.problem || "";
  });
})();
