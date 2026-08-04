/* Match games — a word or a sound is given, you point at the thing it
   means. Six of the eleven: Sound Safari, Pairs, Karuta, Odd One Out,
   Word Rush and Hidden Object. Shared machinery lives in game-kit.js. */
"use strict";
(() => {
  const {panel, GAME, LANG, GENERATE_IMAGES, SFX, UIW, h, shuffle, play, api,
          evid, complete, getWords, lookup, showCard, bind,
          lookupable, wordFace, sceneArt, mark, endCard, progress,
          hearBtn, needWords, notInstalled, register} = GameKit;
  const AGAIN = "🔊 " + (UIW.hear_again || "again");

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
    const hear = h("button", "btn", AGAIN);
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
    const hear = h("button", "btn", AGAIN);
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
    panel.append(progress("fetching rounds…"));
    const data = await api(`/api/games/rounds/oddout?lang=${LANG}`);
    if (data.unavailable) { notInstalled(data.unavailable); return; }
    const rounds = (data.rounds || []).slice(0, 5);
    if (!rounds.length) { panel.textContent = "no rounds ready — try again soon"; return; }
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


  /* ══════════ WORD RUSH 👾 ══════════ */
  async function rush() {
    panel.innerHTML = "";
    panel.append(progress("fetching sentences…"));
    const data = await api(`/api/games/rounds/rush?lang=${LANG}`);
    if (data.unavailable) { notInstalled(data.unavailable); return; }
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
            box.append(h("h3", "", UIW.caught || "Caught!"));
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
          hint.textContent = `${current.emoji} ${current.kana} — ` +
            (UIW.more_count || "{n} more").replace("{n}", remaining[current.lexeme_id]);
        }
      };
      if (it.target) bind(el, it.w, act);
      else el.onclick = act;
      scene.append(el);
    });
    panel.append(scene);
    const row = h("div", "game-opts");
    const hear = h("button", "btn", AGAIN);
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
      hint.textContent = `${current.emoji} ${current.kana} — ` +
        (UIW.find_count || "find {n}").replace("{n}", COPIES);
      play(current.kana);
    }
    next();
  }

  register('safari', safari);
  register('pairs', pairs);
  register('karuta', karuta);
  register('oddout', oddout);
  register('rush', rush);
  register('hidden', hidden);
})();
