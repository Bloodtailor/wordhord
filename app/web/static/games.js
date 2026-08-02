/* The 11 wing games — real versions at prototype parity (the prototypes are
   ratified interaction contracts). The Foundation: words from the frontier
   feed (/api/games/words), teacher-voice audio, evidence through the bus,
   Word Services lookup on EVERY word (press-and-hold, or 🔍 look-up mode),
   generated illustrations with emoji fallback, gentle SFX, wrong-first-guess
   is exposure not failure, end screens show what grew. */
"use strict";
(() => {
  const panel = document.getElementById("game-panel");
  const GAME = panel.dataset.game;
  const LANG = panel.dataset.lang || document.documentElement.dataset.tl || "";
  const GENERATE_IMAGES = panel.dataset.images === "true";
  const SFX = UI.SFX;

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
    again.onclick = () => GAMES[GAME]();
    const back = h("button", "btn", "← games");
    back.onclick = () => location.href = "/games";
    acts.append(again, back);
    box.append(acts);
    panel.append(box);
    SFX.play("complete");
    complete();
  }
  const progress = (text) => h("div", "game-progress", text);
  const hearBtn = (text) => { const b = h("button", "btn", "🔊 きく");
    b.onclick = () => play(text); return b; };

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

  /* ══════════ SOUND SAFARI 🦁 ══════════ */
  async function safari() {
    const words = await getWords(9);
    if (words.length < 3) { needWords("Meet a few words in Basics Chat first — the teacher hands them out freely.", {label: "💬 open Basics Chat", href: "/basics-chat"}); return; }
    let queue = shuffle(words.slice());
    const firstTap = {}, misses = {}, requeued = {};
    let current = null;
    panel.innerHTML = "";
    panel.append(progress("hear the word — tap it in the scene"));
    const scene = h("div", "game-grid c3");
    words.forEach(w => {
      const tile = h("button", "game-tile");
      tile.append(...wordFace(w));
      bind(tile, w, () => {
        if (!current) return;
        if (w.lexeme_id === current.lexeme_id) {
          mark(tile, true);
          const first = !(current.lexeme_id in misses);
          firstTap[current.lexeme_id] = first;
          evid(current.lexeme_id, true, {strength: first ? 1.0 : 0.5});
          if (!tile.querySelector(".cap"))
            tile.append(h("span", "cap over", current.kana));
          queue = queue.filter(x => x.lexeme_id !== current.lexeme_id);
          // a missed word comes back once for a clean pass — once, or a
          // struggling player circles forever and the scene never clears
          if (misses[current.lexeme_id] && !requeued[current.lexeme_id]) {
            queue.splice(Math.min(3, queue.length), 0, current);
            requeued[current.lexeme_id] = true;
          }
          delete misses[current.lexeme_id];
          setTimeout(next, 500);
        } else {
          mark(tile, false);
          misses[current.lexeme_id] = true;
          evid(current.lexeme_id, false, {strength: 0.5});
          play(current.kana);
        }
      });
      scene.append(tile);
    });
    panel.append(scene);
    const row = h("div", "game-opts");
    const hear = h("button", "btn", "🔊 もういちど");
    hear.onclick = () => current && play(current.kana);
    row.append(hear);
    panel.append(row);
    function next() {
      if (!queue.length) {
        const learned = Object.entries(firstTap).filter(([, f]) => !f).length;
        endCard("🦁", "Scene cleared!",
          [`${words.length - learned} known on first tap · ${learned} learned in play`]);
        return;
      }
      current = queue[0];
      play(current.kana);
    }
    next();
  }

  /* ══════════ PAIRS 🃏 (flips hidden during play — ledger) ══════════ */
  async function pairs() {
    const words = (await getWords(8)).slice(0, 6);
    if (words.length < 4) { needWords("Pairs needs a handful of words — Safari introduces them fastest."); return; }
    const cards = shuffle(words.flatMap(w => [
      {type: "emoji", face: w.emoji, w}, {type: "audio", face: "🔊", w}]));
    let open = [], matched = 0, flips = 0, lock = false;
    panel.innerHTML = "";
    panel.append(progress("match the voice to the picture"));
    const grid = h("div", "game-grid c4");
    cards.forEach((c, i) => {
      const t = h("button", "game-tile");
      const face = h("span", "over", "❓");
      t.append(face);
      bind(t, c.w, () => {
        if (lock || t.dataset.done || open.find(o => o.i === i)) return;
        face.textContent = c.face;
        SFX.play("flip");
        if (c.type === "audio") play(c.w.kana);
        open.push({i, t, c, face});
        if (open.length === 2) {
          flips++; lock = true;
          const [a, b] = open;
          if (a.c.w.lexeme_id === b.c.w.lexeme_id && a.c.type !== b.c.type) {
            setTimeout(() => {
              [a, b].forEach(o => {
                o.t.dataset.done = "1";
                o.t.classList.add("right");
                o.face.textContent = "";
                o.t.prepend(...wordFace(o.c.w));
                o.t.append(h("span", "cap over", o.c.w.kana));
              });
              SFX.play("correct");
              evid(a.c.w.lexeme_id, true);
              matched++; open = []; lock = false;
              if (matched === words.length)
                endCard("🃏", "All pairs found!", [`${flips} flips — the board is clear`]);
            }, 550);
          } else setTimeout(() => {
            [a, b].forEach(o => o.face.textContent = "❓");
            if (a.c.w.lexeme_id !== b.c.w.lexeme_id) {
              SFX.play("wrong");
              evid(a.c.w.lexeme_id, false, {strength: 0.3});
            }
            open = []; lock = false;
          }, 900);
        }
      });
      grid.append(t);
    });
    panel.append(grid);
  }

  /* ══════════ KARUTA 🎴 (reaction time = strength modifier) ══════════ */
  async function karuta() {
    const words = (await getWords(10, true)).slice(0, 8);
    if (words.length < 4) { needWords("Karuta wants words you've already met — play Safari first."); return; }
    let deck = shuffle(words.slice()), current = null, t0 = 0;
    const times = [];
    panel.innerHTML = "";
    panel.append(progress("a word plays — slap the right card, fast"));
    const timeEl = h("div", "game-progress", "");
    panel.append(timeEl);
    const grid = h("div", "game-grid c4");
    shuffle(words.slice()).forEach(w => {
      const t = h("button", "game-tile");
      t.append(...wordFace(w));
      t.append(h("span", "cap over", w.kana));
      bind(t, w, () => {
        if (!current || t.dataset.done) return;
        if (w.lexeme_id === current.lexeme_id) {
          const ms = Math.round(performance.now() - t0);
          times.push(ms);
          timeEl.textContent = `⚡ ${ms} ms`;
          t.dataset.done = "1"; t.classList.add("done");
          SFX.play("correct");
          // slow-but-correct = weak positive (ledger)
          evid(current.lexeme_id, true, {strength: ms < 2500 ? 1.0 : 0.4});
          deck.shift();
          setTimeout(next, 550);
        } else {
          mark(t, false);
        }
      });
      grid.append(t);
    });
    panel.append(grid);
    const row = h("div", "game-opts");
    const hear = h("button", "btn", "🔊 もういちど");
    hear.onclick = () => current && play(current.kana);
    row.append(hear);
    panel.append(row);
    function next() {
      if (!deck.length) {
        const avg = Math.round(times.reduce((a, b) => a + b, 0) / times.length);
        endCard("🎴", "Table cleared!",
          [`average slap: ${avg} ms · fastest: ${Math.min(...times)} ms`]);
        return;
      }
      current = deck[0]; t0 = performance.now();
      play(current.kana);
    }
    next();
  }

  /* ══════════ ODD ONE OUT 🔍 ══════════ */
  async function oddout() {
    panel.innerHTML = "";
    panel.append(progress("building rounds from your words…"));
    const data = await api(`/api/games/rounds/oddout?lang=${LANG}`);
    const rounds = (data.rounds || []).slice(0, 5);
    if (!rounds.length) { panel.textContent = "the round-builder is unavailable — try again soon"; return; }
    let r = 0;
    function render() {
      if (r >= rounds.length) { endCard("🔍", "Sharp eyes!", []); return; }
      const rd = rounds[r];
      panel.innerHTML = "";
      panel.append(progress(`round ${r + 1}/${rounds.length} — tap the one that does NOT belong`));
      const catRow = h("div", "game-line");
      catRow.append(hearBtn(rd.cat), h("span", "", " " + rd.cat));
      panel.append(catRow);
      const tiles = shuffle([...rd.items.map((e, i) => ({e, w: rd.item_words[i], odd: false})),
                             {e: rd.odd, w: rd.odd_word, odd: true}]);
      const grid = h("div", "game-grid c4");
      tiles.forEach(t => {
        const b = h("button", "game-tile");
        b.append(h("span", "emoji-face over", t.e));
        bind(b, {text: t.w, kana: t.w}, () => {
          if (t.odd) { mark(b, true);
            setTimeout(() => { r++; render(); }, 650); }
          else mark(b, false);
        });
        grid.append(b);
      });
      panel.append(grid);
      play(rd.cat);
    }
    render();
  }

  /* ══════════ WEATHER REPORT ⛅ ══════════ */
  function weatherGrid(week, icons) {
    const table = h("table", "weather-table");
    const head = h("tr");
    head.append(h("th", "", ""));
    week.forEach(day => head.append(h("th", day.today ? "today" : "", day.label)));
    table.append(head);
    icons.forEach((icon, qi) => {
      const row = h("tr");
      row.append(h("td", "row-icon", icon));
      week.forEach(day => {
        const emoji = day.answers[qi];
        const cls = day.today ? "today" : (day.future ? "future" : "");
        row.append(h("td", cls, emoji || (day.future ? "" : "・")));
      });
      table.append(row);
    });
    const wrap = h("div", "weather-report");
    wrap.append(table);
    return wrap;
  }

  async function weather() {
    const d = await api(`/api/games/weather?lang=${LANG}`);
    panel.innerHTML = "";
    panel.append(weatherGrid(d.week, d.icons));
    if (d.done_today) {
      panel.append(progress("today's report is complete — see you tomorrow"));
      return;
    }
    const q = d.question;
    panel.append(h("div", "game-line", q.icon + " " + q.q));
    const hr = h("div", "game-opts"); hr.append(hearBtn(q.q));
    panel.append(hr);
    const opts = h("div", "game-opts");
    q.opts.forEach(([emoji, text]) => {
      const b = h("button", "btn big", emoji + " " + text);
      bind(b, {text, kana: text}, async () => {
        await api("/api/games/weather", {qi: q.qi, emoji, text, q: q.q, lang: LANG});
        play(text);
        const after = await api(`/api/games/weather?lang=${LANG}`);
        if (after.done_today) {
          endCard("⛅", "Today's report is complete!", ["3 small true facts, kept"]);
        } else {
          weather();
        }
      });
      opts.append(b);
    });
    panel.append(opts);
    play(q.q);
  }

  /* ══════════ SIMON SAYS 🎏 ══════════ */
  async function simon() {
    const d = await api(`/api/games/simon?lang=${LANG}`);
    const verbs = d.verbs;
    let round = 0, current = null;
    const TOTAL = 8;
    panel.innerHTML = "";
    const prog = progress("");
    panel.append(prog);
    const dog = h("div", "", "🐶");
    dog.style.cssText = "text-align:center;font-size:84px;margin:10px 0;transition:transform .5s";
    panel.append(dog);
    const row = h("div", "game-opts");
    const hear = h("button", "btn", "🔊 もういちど");
    hear.onclick = () => current && play(current.cmd);
    row.append(hear);
    panel.append(row);
    const opts = h("div", "game-opts");
    verbs.forEach(v => {
      const b = h("button", "btn big", v.emoji);
      bind(b, {lexeme_id: v.lexeme_id, text: v.cmd, kana: v.cmd, gloss: v.anim},
        () => {
          if (!current) return;
          if (v.cmd === current.cmd) {
            SFX.play("correct");
            evid(current.lexeme_id, true);
            const anims = {jump: "translateY(-30px)", spin: "rotate(360deg)",
              sit: "translateY(12px) scaleY(.8)", clap: "scale(1.2)",
              drink: "rotate(-15deg)", eat: "scale(1.12)"};
            dog.style.transform = anims[v.anim] || "scale(1.1)";
            setTimeout(() => dog.style.transform = "", 600);
            round++;
            setTimeout(next, 900);
          } else {
            dog.textContent = "🐶❓";
            SFX.play("wrong");
            evid(current.lexeme_id, false, {strength: 0.4});
            setTimeout(() => dog.textContent = "🐶", 500);
            play(current.cmd);
          }
        });
      opts.append(b);
    });
    panel.append(opts);
    function next() {
      if (round >= TOTAL) { endCard("🐶💮", "Good dog — and good you!", []); return; }
      current = verbs[Math.floor(Math.random() * verbs.length)];
      prog.textContent = `command ${round + 1}/${TOTAL} — make the dog obey`;
      play(current.cmd);
    }
    next();
  }

  /* ══════════ WORD RUSH 👾 ══════════ */
  async function rush() {
    panel.innerHTML = "";
    panel.append(progress("fetching sentences…"));
    const data = await api(`/api/games/rounds/rush?lang=${LANG}`);
    const levels = (data.sentences || []).slice(0, 3);
    if (!levels.length) { panel.textContent = "no sentences ready — try again in a minute"; return; }
    let lv = 0, losses = 0, timer = null;
    function render(monsterFree) {
      if (timer) clearInterval(timer);
      if (lv >= levels.length) { endCard("🏆", "You outran every monster!", []); return; }
      const L = levels[lv];
      let next = 0, gap = 62;
      const full = L.words.join("");
      panel.innerHTML = "";
      panel.append(progress(`level ${lv + 1}/${levels.length} — tap the words IN ORDER` +
        (monsterFree ? " · practice lap, no monster" : "")));
      const track = h("div");
      track.style.cssText = "position:relative;height:80px;background:var(--panel2);border-radius:12px;overflow:hidden;margin-bottom:10px";
      const mon = h("span", "", monsterFree ? "" : "👹");
      mon.style.cssText = "position:absolute;bottom:8px;left:6%;font-size:38px;transition:left .25s";
      const run = h("span", "", "🏃");
      run.style.cssText = "position:absolute;bottom:8px;left:68%;font-size:38px";
      track.append(mon, run);
      panel.append(track);
      const sent = h("div", "game-line", "＿＿＿");
      panel.append(sent);
      if (L.gloss) panel.append(h("div", "game-progress", "“" + L.gloss + "”"));
      const hr = h("div", "game-opts"); hr.append(hearBtn(full));
      panel.append(hr);
      const opts = h("div", "game-opts");
      shuffle(L.words.map((w, i) => ({w, i}))).forEach(o => {
        const b = h("button", "btn big", o.w);
        bind(b, {text: o.w, kana: o.w}, () => {
          if (o.i === next) {
            b.classList.add("right"); b.disabled = true;
            SFX.play("correct");
            next++; gap += 9;
            play(o.w);
            sent.textContent = L.words.slice(0, next).join(" ");
            if (next === L.words.length) {
              if (timer) clearInterval(timer);
              play(full);
              losses = 0;
              setTimeout(() => { lv++; render(false); }, 1100);
            }
          } else {
            mark(b, false);
            gap -= 6;
          }
        });
        opts.append(b);
      });
      panel.append(opts);
      play(full);
      if (!monsterFree) {
        timer = setInterval(() => {
          gap -= 0.35;
          mon.style.left = Math.max(6, 68 - gap) + "%";
          if (gap <= 4) {
            clearInterval(timer);
            losses++;
            SFX.play("caught");
            panel.innerHTML = "";
            const box = h("div", "game-end");
            box.append(h("div", "big-emoji", "👹"));
            box.append(h("h3", "", "つかまった！"));
            box.append(h("div", "dim small", "hear it again and retry — nothing is lost"));
            const row2 = h("div", "game-opts");
            const retry = h("button", "btn primary", "↻ retry");
            // dignity-preserving practice lap after 3 straight losses
            retry.onclick = () => render(losses >= 3);
            row2.append(retry);
            box.append(row2);
            panel.append(box);
            play(full);
          }
        }, 100);
      }
    }
    render(false);
  }

  /* ══════════ PICTURE TALK 🖼️ (generated scene art) ══════════ */
  function pictureArt(imageKey) {
    const box = h("div", "game-art picture-art");
    const img = h("img");
    img.alt = "";
    img.src = `/api/media/scene/${imageKey}`;
    img.onerror = () => { img.remove();
      box.append(h("div", "dim small", "the picture didn't load")); };
    box.append(img);
    return box;
  }

  async function picture() {
    panel.innerHTML = "";
    panel.append(progress("painting a picture from your words…"));
    const data = await api(`/api/games/rounds/picture?lang=${LANG}`);
    const scenes = (data.scenes || []).slice(0, 2);
    if (!scenes.length) { panel.textContent = "the picture didn't come together — try again soon"; return; }
    let sc = 0, st = 0;
    function render() {
      if (sc >= scenes.length) { endCard("🌿", "Picture Talk complete!", []); return; }
      const scene = scenes[sc], step = scene.steps[st];
      panel.innerHTML = "";
      panel.append(progress(`scene ${sc + 1}/${scenes.length} · ${step.lad}`));
      panel.append(pictureArt(scene.image_key));
      const hr = h("div", "game-opts"); hr.append(hearBtn(step.q));
      panel.append(hr);
      panel.append(h("div", "game-line", step.q));
      const opts = h("div", "game-opts");
      step.opts.forEach(o => {
        const b = h("button", "btn big", o.text);
        bind(b, {text: o.text, kana: o.text}, () => {
          if (o.ok) { mark(b, true);
            setTimeout(() => { st++; if (st >= scene.steps.length) { sc++; st = 0; } render(); }, 750); }
          else { mark(b, false); play(step.q); }
        });
        opts.append(b);
      });
      panel.append(opts);
      play(step.q);
    }
    render();
  }

  /* ══════════ FORK IN THE ROAD 🔀 (generated scene art) ══════════ */
  async function fork() {
    panel.innerHTML = "";
    panel.append(progress("pick your hero"));
    panel.append(h("div", "game-art", "🛤️"));
    const q = "だれと いきますか？ いぬですか、ねこですか？";
    panel.append(h("div", "game-line", q));
    const row = h("div", "game-opts");
    [["🐕", "いぬ"], ["🐈", "ねこ"]].forEach(([e, name]) => {
      const b = h("button", "btn big", e + " " + name);
      bind(b, {text: name, kana: name}, async () => {
        panel.innerHTML = "";
        panel.append(progress("the road is being drawn…"));
        const data = await api(`/api/games/rounds/fork?lang=${LANG}&hero=${encodeURIComponent(name)}`);
        playStory(data, e, name);
      });
      row.append(b);
    });
    panel.append(row);
    play(q);
    function playStory(data, he, hero) {
      const scenes = data.scenes || [];
      if (!scenes.length) { panel.textContent = "the road washed out — try again"; return; }
      let s = 0, absurdStreak = 0;
      function render() {
        if (s >= scenes.length) {
          endCard(he + " 🎁", "おわり！", [data.end_line || ""]);
          play(data.end_line || "おわり");
          return;
        }
        const sc = scenes[s];
        panel.innerHTML = "";
        panel.append(progress(`scene ${s + 1}/${scenes.length}`));
        panel.append(sceneArt(he + " " + (sc.art || ""), sc.image_key));
        const hr = h("div", "game-opts"); hr.append(hearBtn(sc.line));
        panel.append(hr);
        panel.append(h("div", "game-line", sc.line));
        const comic = h("div", "game-progress", "");
        comic.style.color = "var(--accent)";
        panel.append(comic);
        const opts = h("div", "game-opts");
        shuffle(sc.opts.slice()).forEach(o => {
          const b = h("button", "btn big", o.text);
          bind(b, {text: o.text, kana: o.text}, () => {
            if (o.ok) { mark(b, true); absurdStreak = 0;
              setTimeout(() => { s++; render(); }, 750); }
            else {
              b.classList.add("wrong"); b.style.opacity = .5;
              comic.textContent = o.comic || "えっ？";
              play(o.comic || "えっ？");
              if (++absurdStreak >= 3) {  // quiet 🔊 hint of the sensible option
                const good = sc.opts.find(x => x.ok);
                if (good) setTimeout(() => play(good.text), 1200);
              }
            }
          });
          opts.append(b);
        });
        panel.append(opts);
        play(sc.line);
      }
      render();
    }
  }

  /* ══════════ HIDDEN OBJECT 🔎 (composed scene — hitboxes known) ══════════
     Every copy of the target emoji on screen is a correct answer — find
     them all, none look-alike but unclickable. Legend at the bottom spells
     out + glosses every word (an emoji like 🐘 standing for "big" needs a
     key, or it just reads as "wrong, that's an elephant"). */
  async function hidden() {
    const COPIES = 3;
    const raw = await getWords(10);
    const seenEmoji = new Set();
    const words = raw.filter(w => w.emoji && !seenEmoji.has(w.emoji) &&
                                  seenEmoji.add(w.emoji)).slice(0, 6);
    if (words.length < 5) { needWords("Hidden Object needs a busier vocabulary — Safari fills it fast."); return; }
    const wordEmoji = new Set(words.map(w => w.emoji));
    const DECOR = ["🌳", "🌲", "🏠", "☁️", "🪨", "🌼", "🍄", "🦋", "🌿", "⭐"]
      .filter(e => !wordEmoji.has(e));
    const remaining = {};
    words.forEach(w => remaining[w.lexeme_id] = COPIES);
    let queue = shuffle(words.slice()), found = 0, current = null;
    panel.innerHTML = "";
    const prog = progress(`found 0 / ${words.length}`);
    panel.append(prog);
    const hint = h("div", "game-progress");
    panel.append(hint);
    const scene = h("div");
    scene.style.cssText = "position:relative;height:340px;background:var(--panel2);border:1px solid var(--border-soft);border-radius:14px;overflow:hidden;margin-bottom:10px";
    const items = shuffle([
      ...words.flatMap(w => Array.from({length: COPIES}, () => ({w, target: true}))),
      ...DECOR.map(e => ({e, target: false})),
    ]);
    items.forEach((it, i) => {
      const el = h("span", "", it.target ? it.w.emoji : it.e);
      const top = 6 + (i * 37) % 76, left = 4 + (i * 23) % 86,
            size = 26 + (i * 7) % 20;
      el.style.cssText = `position:absolute;top:${top}%;left:${left}%;font-size:${size}px;cursor:pointer;user-select:none`;
      const act = () => {
        if (!current || !it.target || it.w.lexeme_id !== current.lexeme_id ||
            el.dataset.done) {
          if (current) {
            el.style.opacity = .4;
            SFX.play("wrong");
            setTimeout(() => el.style.opacity = 1, 350);
            evid(current.lexeme_id, false, {strength: 0.3});
            play(current.kana);
          }
          return;
        }
        el.dataset.done = "1";
        el.style.filter = "drop-shadow(0 0 8px var(--accent2))";
        el.style.pointerEvents = "none";
        SFX.play("correct");
        evid(current.lexeme_id, true);
        remaining[current.lexeme_id]--;
        if (remaining[current.lexeme_id] <= 0) {
          found++; queue.shift();
          prog.textContent = `found ${found} / ${words.length}`;
          next();
        } else {
          hint.textContent = `${current.emoji} ${current.kana} — もう ${remaining[current.lexeme_id]}こ`;
        }
      };
      if (it.target) bind(el, it.w, act);
      else el.onclick = act;
      scene.append(el);
    });
    panel.append(scene);
    const row = h("div", "game-opts");
    const hear = h("button", "btn", "🔊 もういちど");
    hear.onclick = () => current && play(current.kana);
    row.append(hear);
    panel.append(row);
    const legend = h("div", "badges hidden-legend");
    words.forEach(w => legend.append(
      h("div", "badge", `${w.emoji} ${w.kana}${w.gloss ? " — " + w.gloss : ""}`)));
    panel.append(legend);
    function next() {
      if (!queue.length) {
        endCard("🔎", "Everything found!",
          [`one busy scene taught ${words.length} words — it keeps its labels`]);
        return;
      }
      current = queue[0];
      hint.textContent = `${current.emoji} ${current.kana} — ${COPIES}こ さがして`;
      play(current.kana);
    }
    next();
  }

  /* ══════════ STORY WEAVER 🧶 ══════════ */
  async function weaver() {
    const story = [];
    panel.innerHTML = "";
    panel.append(progress("the story begins…"));
    let turnData = await api("/api/games/weaver", {story, lang: LANG});
    function render() {
      panel.innerHTML = "";
      panel.append(progress(`turn ${story.length} — pick the next word of the story`));
      const log = h("div");
      story.forEach(line => {
        const l = h("div", "", line);
        l.style.cssText = "background:var(--panel2);border-radius:10px;padding:8px 12px;margin:6px 0;font-size:17px";
        log.append(l);
      });
      panel.append(log);
      if (turnData.line) {
        const l = h("div", "", turnData.line);
        l.style.cssText = "background:var(--panel2);border-radius:10px;padding:8px 12px;margin:6px 0;font-size:17px;border:1px solid var(--accent)";
        panel.append(l);
        play(turnData.line);
        story.push(turnData.line);
      }
      if (turnData.done || !(turnData.options || []).length) {
        const all = story.join(" ");
        const hearAll = h("button", "btn primary", "🔊 ぜんぶ きく");
        hearAll.onclick = () => play(all);
        endCard("🧶", "Your story is woven!", story, [hearAll]);
        api("/api/games/weaver_save", {story, lang: LANG});
        return;
      }
      const opts = h("div", "game-grid c3");
      turnData.options.forEach(o => {
        const b = h("button", "game-tile");
        b.append(...wordFace({lexeme_id: o.lexeme_id, emoji: o.emoji}));
        b.append(h("span", "cap over", o.word));
        bind(b, {lexeme_id: o.lexeme_id, kana: o.word, text: o.word}, async () => {
          evid(o.lexeme_id, true, {channel: "read", strength: 0.5});
          panel.append(progress("weaving…"));
          turnData = await api("/api/games/weaver", {story, picked: o.word, lang: LANG});
          render();
        });
        opts.append(b);
      });
      panel.append(opts);
      let stallTimer = setTimeout(() => {   // stalled pick → options autoplay softly
        turnData.options.forEach((o, i) =>
          setTimeout(() => play(o.word), i * 1200));
      }, 30000);
      panel.addEventListener("click", () => clearTimeout(stallTimer),
        {once: true});
    }
    render();
  }

  const GAMES = {safari, pairs, karuta, oddout, weather, simon, rush,
                 picture, fork, hidden, weaver};
  if (GAMES[GAME]) GAMES[GAME]();
  else panel.textContent = "unknown game";
})();
