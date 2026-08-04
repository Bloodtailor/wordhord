/* The game kit — everything all 11 wing games share.

   The Foundation, in one place: words from the frontier feed
   (/api/games/words), teacher-voice audio, evidence through the bus, Word
   Services lookup on EVERY word (press-and-hold, or the 🔍 look-up mode),
   generated illustrations with emoji fallback, gentle SFX, and end screens
   that show what grew.

   Exposed as `GameKit`, the same way `WS` and `UI` are. A game file
   destructures what it needs and calls `register(name, fn)`; `games.js`
   starts whichever game the page asked for. */
"use strict";
window.GameKit = (() => {
  const panel = document.getElementById("game-panel");
  const GAME = panel.dataset.game;
  const LANG = panel.dataset.lang || document.documentElement.dataset.tl || "";
  const GENERATE_IMAGES = panel.dataset.images === "true";
  const SFX = UI.SFX;
  // The games' target-language chrome, authored per language
  // (wing/ui.json). A language without the file gets English fallbacks —
  // the games stay playable, just less immersed.
  let UIW = {};
  try { UIW = JSON.parse(panel.dataset.ui || "{}"); } catch (e) { UIW = {}; }

  const h = (t, c, x) => { const e = document.createElement(t);
    if (c) e.className = c; if (x != null) e.textContent = x; return e; };
  const shuffle = a => { for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; }
    return a; };
  const play = (text) => WS.playAudio(text, LANG);
  const api = WS.api;
  const evid = (lexeme_id, correct, opts) => lexeme_id && api("/api/games/evidence",
    Object.assign({lexeme_id, correct, game: GAME, lang: LANG}, opts || {}));
  const complete = () => api("/api/games/complete", {game: GAME, lang: LANG});
  const getWords = async (n, knownOnly) =>
    (await api(`/api/games/words?n=${n}&known_only=${knownOnly ? 'true' : 'false'}&lang=${LANG}`)).words;

  /* ---------------- game chrome: 🔍 look-up mode + 🔇 sounds ------------- */
  const lookup = {on: false};
  (() => {
    const bar = document.getElementById("game-controls");
    if (!bar) return;
    const lk = h("button", "btn small", "🔍 look up: off");
    lk.title = "When on, tapping anything shows what it means instead of playing.";
    lk.onclick = () => {
      lookup.on = !lookup.on;
      lk.textContent = "🔍 look up: " + (lookup.on ? "on" : "off");
      lk.classList.toggle("on", lookup.on);
      document.body.classList.toggle("lookup-mode", lookup.on);
    };
    const mute = h("button", "btn small", SFX.muted ? "🔇" : "🔊");
    mute.title = "game sounds";
    mute.onclick = () => { mute.textContent = SFX.toggle() ? "🔇" : "🔊"; };
    bar.append(lk, mute);
  })();

  /* --------------- universal lookup card (words with or without ids) ---- */
  function showCard(anchor, w) {
    document.querySelectorAll(".ws-pop").forEach(p => p.remove());
    const c = h("div", "ws-pop");
    const head = h("div", "ws-pop-head");
    const title = w.lemma || w.text || w.kana || "";
    head.append(h("span", "ws-pop-word", title));
    if (w.kana && w.kana !== title)
      head.append(h("span", "ws-pop-reading", w.kana));
    const spk = h("button", "ws-btn ws-spk", "🔊");
    spk.onclick = (e) => { e.stopPropagation(); play(w.kana || w.text || w.lemma); };
    head.append(spk);
    c.append(head);
    const gloss = h("div", "ws-gloss", w.gloss || "…");
    c.append(gloss);
    const acts = h("div", "ws-acts");
    if (w.lexeme_id) {
      const learn = h("button", "ws-btn", "learn this ▸");
      learn.onclick = async (e) => {
        e.stopPropagation();
        await api("/api/words/learn", {lexeme_id: w.lexeme_id, lang: LANG});
        learn.replaceWith(h("span", "ws-queued", "queued ✓"));
      };
      acts.append(learn);
    }
    const x = h("button", "ws-btn", "×");
    x.onclick = () => c.remove();
    acts.append(x);
    c.append(acts);
    document.body.append(c);
    const r = anchor.getBoundingClientRect();
    const pw = Math.min(320, window.innerWidth - 24);
    c.style.left = Math.max(8, Math.min(r.left, window.innerWidth - pw - 12)) + "px";
    c.style.top = (r.bottom + window.scrollY + 6) + "px";
    setTimeout(() => document.addEventListener("click",
      function once(e) { if (!c.contains(e.target)) { c.remove();
        document.removeEventListener("click", once); } }), 50);
    if (w.lexeme_id && !w.gloss) {
      api(`/api/words/popover?lexeme_id=${w.lexeme_id}&lang=${LANG}`)
        .then(d => { if (d && !d.error) {
          gloss.textContent = d.gloss || "(no gloss yet)";
          if (d.reading && !w.kana)
            head.insertBefore(h("span", "ws-pop-reading", d.reading), spk);
        }});
    }
  }

  // bind(el, w, handler): tap = play the game (or look up, in 🔍 mode);
  // press-and-hold = always look up. Every word in every game goes through
  // this, so lookup is universal.
  function bind(el, w, handler) {
    if (w.lexeme_id) el.dataset.lex = w.lexeme_id;
    else el.dataset.lex = "";
    let t = null, held = false;
    el.addEventListener("pointerdown", () => {
      held = false;
      t = setTimeout(() => { held = true; showCard(el, w); }, 550);
    });
    ["pointerup", "pointerleave", "pointercancel"].forEach(ev =>
      el.addEventListener(ev, () => clearTimeout(t)));
    el.addEventListener("click", (e) => {
      if (held) { e.stopPropagation(); return; }
      if (lookup.on) { e.stopPropagation(); showCard(el, w); return; }
      if (handler) handler(e);
    });
  }
  const lookupable = (el, w) => bind(el, w, null);

  /* --------------- generated illustrations, emoji as instant fallback --- */
  function wordFace(w) {
    const parts = [];
    if (GENERATE_IMAGES && w.lexeme_id) {
      const img = h("img", "wimg");
      img.alt = "";
      img.src = `/api/media/word/${w.lexeme_id}?lang=${LANG}`;
      img.onload = () => img.classList.add("ready");
      img.onerror = () => img.remove();
      parts.push(img);
    }
    parts.push(h("span", "emoji-face over", w.emoji || "🔤"));
    return parts;
  }

  function sceneArt(art, imageKey) {
    const box = h("div", "game-art");
    const em = h("div", "", art || "");
    box.append(em);
    if (GENERATE_IMAGES && imageKey) {
      let tries = 0;
      const img = h("img");
      img.alt = ""; img.style.display = "none";
      img.onload = () => { img.style.display = "block"; em.style.display = "none"; };
      img.onerror = () => {
        if (++tries < 5) setTimeout(() =>
          img.src = `/api/media/scene/${imageKey}?r=${tries}`, 8000);
        else img.remove();
      };
      img.src = `/api/media/scene/${imageKey}`;
      box.append(img);
    }
    return box;
  }

  const mark = (el, ok) => {
    el.classList.remove("right", "wrong");
    void el.offsetWidth;               // restart the animation
    el.classList.add(ok ? "right" : "wrong");
    if (!ok) setTimeout(() => el.classList.remove("wrong"), 500);
    SFX.play(ok ? "correct" : "wrong");
  };

  function endCard(emoji, title, lines, extraBtns) {
    panel.innerHTML = "";
    const box = h("div", "game-end");
    box.append(h("div", "big-emoji", emoji));
    box.append(h("h3", "", title));
    (lines || []).forEach(l => box.append(h("div", "dim small", l)));
    const acts = h("div", "game-opts");
    (extraBtns || []).forEach(b => acts.append(b));
    const again = h("button", "btn primary", "↻ again");
    again.onclick = () => start();
    const back = h("button", "btn", "← games");
    back.onclick = () => location.href = "/games";
    acts.append(again, back);
    box.append(acts);
    panel.append(box);
    SFX.play("complete");
    complete();
  }
  const progress = (text) => h("div", "game-progress", text);
  const hearBtn = (text) => { const b = h("button", "btn",
      "🔊 " + (UIW.hear || "hear it"));
    b.onclick = () => play(text); return b; };

  // Honest empty state: this game's authored content isn't installed for
  // the active language (Q2 — content ships in the language module, and a
  // missing file must never become invented content).
  function notInstalled(msg) {
    panel.innerHTML = "";
    const box = h("div", "game-end");
    box.append(h("div", "big-emoji", "📦"));
    box.append(h("h3", "", "Not installed for this language yet"));
    box.append(h("div", "dim", msg || ""));
    const acts = h("div", "game-opts");
    const back = h("button", "btn", "← games");
    back.onclick = () => location.href = "/games";
    acts.append(back);
    box.append(acts);
    panel.append(box);
  }

  function needWords(msg, cta) {
    panel.innerHTML = "";
    const box = h("div", "game-end");
    box.append(h("div", "big-emoji", "🌱"));
    box.append(h("h3", "", "A few more words first"));
    box.append(h("div", "dim", msg));
    const acts = h("div", "game-opts");
    const go = h("button", "btn primary", cta ? cta.label : "🦁 play Sound Safari");
    go.onclick = () => location.href = cta ? cta.href : "/games/safari";
    acts.append(go);
    box.append(acts);
    panel.append(box);
  }


  /* ------------------------------------------------ the games register here */
  const games = {};
  const register = (name, fn) => { games[name] = fn; };
  const start = () => {
    if (games[GAME]) games[GAME]();
    else panel.textContent = "unknown game";
  };

  return {panel, GAME, LANG, GENERATE_IMAGES, SFX, UIW, h, shuffle, play, api,
          evid, complete, getWords, lookup, showCard, bind, lookupable,
          wordFace, sceneArt, mark, endCard, progress, hearBtn, needWords,
          notInstalled, register, start};
})();
