/* The 11 wing games — real versions at prototype parity (the prototypes are
   ratified interaction contracts). The Foundation: words from the frontier
   feed (/api/games/words), teacher-voice audio, evidence through the bus,
   Word Services lookup on long-press of ANY word, wrong-first-guess is
   exposure not failure, end screens show what grew. */
"use strict";
(() => {
  const panel = document.getElementById("game-panel");
  const GAME = panel.dataset.game;
  const LANG = panel.dataset.lang || "ja";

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

  // universal lookup: long-press any element carrying data-lex
  function lookupable(el, w) {
    el.dataset.lex = w.lexeme_id;
    let t = null;
    el.addEventListener("pointerdown", () => {
      t = setTimeout(async () => {
        const d = await api(`/api/words/popover?lexeme_id=${w.lexeme_id}&lang=${LANG}`);
        if (!d || d.error) return;
        alertCard(el, `${d.lemma}（${d.reading}）— ${d.gloss}`, w);
      }, 600);
    });
    ["pointerup", "pointerleave"].forEach(ev =>
      el.addEventListener(ev, () => clearTimeout(t)));
  }
  function alertCard(anchor, text, w) {
    const c = h("div", "ws-pop");
    c.append(h("div", "", text));
    const spk = h("button", "ws-btn", "🔊");
    spk.onclick = () => play(w.kana || w.lemma);
    const learn = h("button", "ws-btn", "learn this ▸");
    learn.onclick = async () => {
      await api("/api/words/learn", {lexeme_id: w.lexeme_id, lang: LANG});
      learn.replaceWith(h("span", "ws-queued", "queued ✓"));
    };
    const x = h("button", "ws-btn", "×");
    x.onclick = () => c.remove();
    const acts = h("div", "ws-acts");
    acts.append(spk, learn, x);
    c.append(acts);
    document.body.append(c);
    const r = anchor.getBoundingClientRect();
    c.style.left = Math.max(8, r.left) + "px";
    c.style.top = (r.bottom + window.scrollY + 6) + "px";
    setTimeout(() => document.addEventListener("click",
      function once(e) { if (!c.contains(e.target)) { c.remove();
        document.removeEventListener("click", once); } }), 50);
  }

  function endCard(emoji, title, lines, extraBtns) {
    panel.innerHTML = "";
    const box = h("div", "", "");
    box.style.textAlign = "center";
    box.append(h("div", "", emoji)).lastChild.style.fontSize = "54px";
    box.append(h("h3", "", title));
    (lines || []).forEach(l => box.append(h("div", "dim small", l)));
    const again = h("button", "btn primary", "again");
    again.style.margin = "12px 6px";
    again.onclick = () => GAMES[GAME]();
    const back = h("button", "btn", "← games");
    back.onclick = () => location.href = "/games";
    box.append(h("div"));
    (extraBtns || []).forEach(b => box.append(b));
    box.append(again, back);
    panel.append(box);
    complete();
  }
  const progress = (text) => { const d = h("div", "dim small", text);
    d.style.textAlign = "center"; d.style.marginBottom = "10px"; return d; };
  const hearBtn = (text) => { const b = h("button", "btn", "🔊 きく");
    b.onclick = () => play(text); return b; };

  /* ══════════ SOUND SAFARI 🦁 ══════════ */
  async function safari() {
    const words = await getWords(9);
    if (words.length < 3) { panel.textContent = "not enough words yet — meet a few in Basics Chat first"; return; }
    let queue = shuffle(words.slice());
    const firstTap = {}, misses = {};
    let current = null;
    panel.innerHTML = "";
    panel.append(progress("hear the word — tap it in the scene"));
    const scene = h("div", "", "");
    scene.style.cssText = "display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:12px 0";
    words.forEach(w => {
      const tile = h("button", "btn", w.emoji);
      tile.style.cssText = "font-size:44px;aspect-ratio:1.3";
      lookupable(tile, w);
      tile.onclick = () => {
        if (!current) return;
        if (w.lexeme_id === current.lexeme_id) {
          tile.style.borderColor = "var(--accent2)";
          const first = !(current.lexeme_id in misses);
          firstTap[current.lexeme_id] = first;
          evid(current.lexeme_id, true, {strength: first ? 1.0 : 0.5});
          queue = queue.filter(x => x.lexeme_id !== current.lexeme_id);
          if (misses[current.lexeme_id]) queue.splice(
            Math.min(3, queue.length), 0, current), delete misses[current.lexeme_id];
          setTimeout(next, 500);
        } else {
          tile.style.borderColor = "var(--danger)";
          setTimeout(() => tile.style.borderColor = "", 400);
          misses[current.lexeme_id] = true;
          evid(current.lexeme_id, false, {strength: 0.5});
          play(current.kana);
        }
      };
      scene.append(tile);
    });
    panel.append(scene);
    const row = h("div", "ws-acts");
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
    if (words.length < 4) { panel.textContent = "a few more words first — try Safari"; return; }
    const cards = shuffle(words.flatMap(w => [
      {type: "emoji", face: w.emoji, w}, {type: "audio", face: "🔊", w}]));
    let open = [], matched = 0, flips = 0, lock = false;
    panel.innerHTML = "";
    panel.append(progress("match the voice to the picture"));
    const grid = h("div");
    grid.style.cssText = "display:grid;grid-template-columns:repeat(4,1fr);gap:8px";
    cards.forEach((c, i) => {
      const t = h("button", "btn", "❓");
      t.style.cssText = "aspect-ratio:1;font-size:34px";
      t.onclick = () => {
        if (lock || t.dataset.done || open.find(o => o.i === i)) return;
        t.textContent = c.face;
        if (c.type === "audio") play(c.w.kana);
        open.push({i, t, c});
        if (open.length === 2) {
          flips++; lock = true;
          const [a, b] = open;
          if (a.c.w.lexeme_id === b.c.w.lexeme_id && a.c.type !== b.c.type) {
            setTimeout(() => {
              [a, b].forEach(o => { o.t.dataset.done = "1";
                o.t.style.borderColor = "var(--accent2)";
                if (o.c.type === "emoji") o.t.textContent = o.c.w.emoji + " " + o.c.w.kana; });
              evid(a.c.w.lexeme_id, true);
              matched++; open = []; lock = false;
              if (matched === words.length)
                endCard("🃏", "All pairs found!", [`${flips} flips — the board is clear`]);
            }, 550);
          } else setTimeout(() => {
            [a, b].forEach(o => o.t.textContent = "❓");
            if (a.c.w.lexeme_id !== b.c.w.lexeme_id) evid(a.c.w.lexeme_id, false, {strength: 0.3});
            open = []; lock = false;
          }, 900);
        }
      };
      grid.append(t);
    });
    panel.append(grid);
  }

  /* ══════════ KARUTA 🎴 (reaction time = strength modifier) ══════════ */
  async function karuta() {
    const words = (await getWords(10, true)).slice(0, 8);
    if (words.length < 4) { panel.textContent = "karuta wants words you've met — play Safari first"; return; }
    let deck = shuffle(words.slice()), current = null, t0 = 0;
    const times = [];
    panel.innerHTML = "";
    panel.append(progress("a word plays — slap the right card, fast"));
    const timeEl = h("div", "dim small", "");
    timeEl.style.textAlign = "center";
    panel.append(timeEl);
    const grid = h("div");
    grid.style.cssText = "display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin:10px 0";
    shuffle(words.slice()).forEach(w => {
      const t = h("button", "btn", "");
      t.style.cssText = "aspect-ratio:1;font-size:30px;display:flex;flex-direction:column;align-items:center;justify-content:center";
      t.append(h("span", "", w.emoji), h("span", "small dim", w.kana));
      lookupable(t, w);
      t.onclick = () => {
        if (!current || t.dataset.done) return;
        if (w.lexeme_id === current.lexeme_id) {
          const ms = Math.round(performance.now() - t0);
          times.push(ms);
          timeEl.textContent = `⚡ ${ms} ms`;
          t.dataset.done = "1"; t.style.opacity = .35;
          // slow-but-correct = weak positive (ledger)
          evid(current.lexeme_id, true, {strength: ms < 2500 ? 1.0 : 0.4});
          deck.shift();
          setTimeout(next, 550);
        } else {
          t.style.borderColor = "var(--danger)";
          setTimeout(() => t.style.borderColor = "", 300);
        }
      };
      grid.append(t);
    });
    panel.append(grid);
    const hear = h("button", "btn", "🔊 もういちど");
    hear.onclick = () => current && play(current.kana);
    panel.append(hear);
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
      panel.append(hearBtn(rd.cat));
      panel.append(h("span", "", " " + rd.cat));
      const tiles = shuffle([...rd.items.map((e, i) => ({e, w: rd.item_words[i], odd: false})),
                             {e: rd.odd, w: rd.odd_word, odd: true}]);
      const grid = h("div");
      grid.style.cssText = "display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin:12px 0";
      tiles.forEach(t => {
        const b = h("button", "btn", t.e);
        b.style.cssText = "aspect-ratio:1;font-size:38px";
        b.title = t.w;
        b.onclick = () => {
          if (t.odd) { b.style.borderColor = "var(--accent2)";
            setTimeout(() => { r++; render(); }, 650); }
          else { b.style.borderColor = "var(--danger)";
            setTimeout(() => b.style.borderColor = "", 400); }
        };
        grid.append(b);
      });
      panel.append(grid);
      play(rd.cat);
    }
    render();
  }

  /* ══════════ WEATHER REPORT ⛅ ══════════ */
  async function weather() {
    const d = await api(`/api/games/weather?lang=${LANG}`);
    panel.innerHTML = "";
    const strip = h("div", "ws-acts");
    strip.style.justifyContent = "center";
    (d.strip || []).forEach(day => {
      const el = h("div", "badge", "");
      el.append(h("div", "small dim", day.day), h("div", "", day.emoji));
      strip.append(el);
    });
    if (d.answered) {
      panel.append(progress("today is stamped — see you tomorrow"));
      panel.append(strip);
      return;
    }
    const q = d.question;
    panel.append(strip);
    panel.append(h("div", "", q.q)).style.cssText = "text-align:center;font-size:22px;margin:14px 0";
    panel.append(hearBtn(q.q));
    const opts = h("div", "ws-acts");
    opts.style.justifyContent = "center";
    q.opts.forEach(([emoji, text]) => {
      const b = h("button", "btn big", emoji + " " + text);
      b.onclick = async () => {
        await api("/api/games/weather", {emoji, text, q: q.q, lang: LANG});
        play(text);
        endCard("⛅", "Today is stamped!", ["one small true fact, kept"]);
      };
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
    const row = h("div", "ws-acts"); row.style.justifyContent = "center";
    const hear = h("button", "btn", "🔊 もういちど");
    hear.onclick = () => current && play(current.cmd);
    row.append(hear);
    panel.append(row);
    const opts = h("div", "ws-acts"); opts.style.justifyContent = "center";
    verbs.forEach(v => {
      const b = h("button", "btn big", v.emoji);
      b.title = v.cmd;
      b.onclick = () => {
        if (!current) return;
        if (v.cmd === current.cmd) {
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
          evid(current.lexeme_id, false, {strength: 0.4});
          setTimeout(() => dog.textContent = "🐶", 500);
          play(current.cmd);
        }
      };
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
      const sent = h("div", "", "＿＿＿");
      sent.style.cssText = "text-align:center;font-size:22px;min-height:30px;margin-bottom:8px";
      panel.append(sent);
      panel.append(hearBtn(full));
      const opts = h("div", "ws-acts"); opts.style.justifyContent = "center";
      shuffle(L.words.map((w, i) => ({w, i}))).forEach(o => {
        const b = h("button", "btn big", o.w);
        b.onclick = () => {
          if (o.i === next) {
            b.style.borderColor = "var(--accent2)"; b.disabled = true;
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
            b.style.borderColor = "var(--danger)";
            setTimeout(() => b.style.borderColor = "", 350);
            gap -= 6;
          }
        };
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
            panel.innerHTML = "";
            panel.append(h("div", "", "👹")).style.cssText = "text-align:center;font-size:54px";
            panel.append(h("h3", "", "つかまった！")).style.textAlign = "center";
            const note = h("div", "dim small",
              "hear it again and retry — nothing is lost");
            note.style.textAlign = "center";
            panel.append(note);
            const row2 = h("div", "ws-acts"); row2.style.justifyContent = "center";
            const retry = h("button", "btn primary", "↻ retry");
            // dignity-preserving practice lap after 3 straight losses
            retry.onclick = () => render(losses >= 3);
            row2.append(retry);
            panel.append(row2);
            play(full);
          }
        }, 100);
      }
    }
    render(false);
  }

  /* ══════════ PICTURE TALK 🖼️ ══════════ */
  async function picture() {
    panel.innerHTML = "";
    panel.append(progress("composing scenes from your words…"));
    const data = await api(`/api/games/rounds/picture?lang=${LANG}`);
    const scenes = (data.scenes || []).slice(0, 2);
    if (!scenes.length) { panel.textContent = "scenes unavailable — try again soon"; return; }
    let sc = 0, st = 0;
    function render() {
      if (sc >= scenes.length) { endCard("🌿", "Picture Talk complete!", []); return; }
      const scene = scenes[sc], step = scene.steps[st];
      panel.innerHTML = "";
      panel.append(progress(`scene ${sc + 1}/${scenes.length} · ${step.lad}`));
      const art = h("div", "", scene.art);
      art.style.cssText = "font-size:48px;text-align:center;background:var(--panel2);border-radius:12px;padding:18px;margin-bottom:12px;letter-spacing:.08em";
      panel.append(art);
      panel.append(hearBtn(step.q));
      panel.append(h("div", "", step.q)).style.cssText = "text-align:center;font-size:21px;margin:10px 0";
      const opts = h("div", "ws-acts"); opts.style.justifyContent = "center";
      step.opts.forEach(o => {
        const b = h("button", "btn big", o.text);
        b.onclick = () => {
          if (o.ok) { b.style.borderColor = "var(--accent2)";
            setTimeout(() => { st++; if (st >= scene.steps.length) { sc++; st = 0; } render(); }, 750); }
          else { b.style.borderColor = "var(--danger)"; play(step.q); }
        };
        opts.append(b);
      });
      panel.append(opts);
      play(step.q);
    }
    render();
  }

  /* ══════════ FORK IN THE ROAD 🔀 ══════════ */
  async function fork() {
    panel.innerHTML = "";
    panel.append(progress("pick your hero"));
    panel.append(h("div", "", "🛤️")).style.cssText = "text-align:center;font-size:48px";
    const q = "だれと いきますか？ いぬですか、ねこですか？";
    panel.append(h("div", "", q)).style.cssText = "text-align:center;font-size:20px;margin:10px";
    const row = h("div", "ws-acts"); row.style.justifyContent = "center";
    [["🐕", "いぬ"], ["🐈", "ねこ"]].forEach(([e, name]) => {
      const b = h("button", "btn big", e + " " + name);
      b.onclick = async () => {
        panel.innerHTML = "";
        panel.append(progress("the road is being drawn…"));
        const data = await api(`/api/games/rounds/fork?lang=${LANG}&hero=${encodeURIComponent(name)}`);
        playStory(data, e, name);
      };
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
        panel.append(h("div", "", he + " " + (sc.art || ""))).style.cssText =
          "text-align:center;font-size:44px;background:var(--panel2);border-radius:12px;padding:16px;margin-bottom:10px";
        panel.append(hearBtn(sc.line));
        panel.append(h("div", "", sc.line)).style.cssText = "text-align:center;font-size:20px;margin:8px";
        const comic = h("div", "dim", "");
        comic.style.cssText = "text-align:center;min-height:24px;color:var(--accent)";
        panel.append(comic);
        const opts = h("div", "ws-acts"); opts.style.justifyContent = "center";
        shuffle(sc.opts.slice()).forEach(o => {
          const b = h("button", "btn big", o.text);
          b.onclick = () => {
            if (o.ok) { b.style.borderColor = "var(--accent2)"; absurdStreak = 0;
              setTimeout(() => { s++; render(); }, 750); }
            else {
              b.style.borderColor = "var(--danger)"; b.style.opacity = .5;
              comic.textContent = o.comic || "えっ？";
              play(o.comic || "えっ？");
              if (++absurdStreak >= 3) {  // quiet 🔊 hint of the sensible option
                const good = sc.opts.find(x => x.ok);
                if (good) setTimeout(() => play(good.text), 1200);
              }
            }
          };
          opts.append(b);
        });
        panel.append(opts);
        play(sc.line);
      }
      render();
    }
  }

  /* ══════════ HIDDEN OBJECT 🔎 (composed scene — hitboxes known) ══════════ */
  async function hidden() {
    const words = await getWords(10);
    if (words.length < 5) { panel.textContent = "a few more words first"; return; }
    const DECOR = ["🌳", "🌳", "🌲", "🏠", "☁️", "☁️", "🪨", "🌼", "🍄", "🦋", "🌿", "⭐"];
    let queue = shuffle(words.slice()), found = 0, current = null;
    panel.innerHTML = "";
    const prog = progress(`found 0 / ${words.length}`);
    panel.append(prog);
    const scene = h("div");
    scene.style.cssText = "position:relative;height:340px;background:var(--panel2);border-radius:14px;overflow:hidden;margin-bottom:10px";
    const items = shuffle([...words.map(w => ({w, target: true})),
                           ...DECOR.map(e => ({e, target: false}))]);
    items.forEach((it, i) => {
      const el = h("span", "", it.target ? it.w.emoji : it.e);
      const top = 6 + (i * 37) % 76, left = 4 + (i * 23) % 86,
            size = 26 + (i * 7) % 20;
      el.style.cssText = `position:absolute;top:${top}%;left:${left}%;font-size:${size}px;cursor:pointer;user-select:none`;
      el.onclick = () => {
        if (!current) return;
        if (it.target && it.w.lexeme_id === current.lexeme_id) {
          el.style.filter = "drop-shadow(0 0 8px var(--accent2))";
          const label = h("div", "small", current.kana);
          label.style.cssText = "position:absolute;top:100%;left:50%;transform:translateX(-50%);color:var(--accent2);white-space:nowrap;font-size:11px";
          el.append(label);
          el.style.pointerEvents = "none";
          evid(current.lexeme_id, true);
          found++; queue.shift();
          prog.textContent = `found ${found} / ${words.length}`;
          next();
        } else {
          el.style.opacity = .4;
          setTimeout(() => el.style.opacity = 1, 350);
          if (current) evid(current.lexeme_id, false, {strength: 0.3});
          play(current.kana);
        }
      };
      scene.append(el);
    });
    panel.append(scene);
    const hear = h("button", "btn", "🔊 もういちど");
    hear.onclick = () => current && play(current.kana);
    panel.append(hear);
    function next() {
      if (!queue.length) {
        endCard("🔎", "Everything found!",
          [`one busy scene taught ${words.length} words — it keeps its labels`]);
        return;
      }
      current = queue[0];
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
        endCard("🧶", "Your story is woven!", [], [hearAll]);
        api("/api/games/weaver_save", {story, lang: LANG});
        return;
      }
      const opts = h("div", "ws-acts"); opts.style.justifyContent = "center";
      turnData.options.forEach(o => {
        const b = h("button", "btn big", o.emoji + " " + o.word);
        let t = null;  // stalled pick → options autoplay softly
        b.onclick = async () => {
          evid(o.lexeme_id, true, {channel: "read", strength: 0.5});
          panel.append(progress("weaving…"));
          turnData = await api("/api/games/weaver", {story, picked: o.word, lang: LANG});
          render();
        };
        opts.append(b);
      });
      panel.append(opts);
      let stallTimer = setTimeout(() => {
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
