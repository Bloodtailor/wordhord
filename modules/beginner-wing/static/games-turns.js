/* Turn games — a run of exchanges that builds something: the weather
   grid, Simon Says, Picture Talk, Fork in the Road and Story Weaver. The
   learner answers, chooses or repeats, and the next turn depends on it.
   Shared machinery lives in game-kit.js. */
"use strict";
(() => {
  const {panel, GAME, LANG, GENERATE_IMAGES, SFX, UIW, h, shuffle, play, api,
          evid, complete, getWords, lookup, showCard, bind,
          lookupable, wordFace, sceneArt, mark, endCard, progress,
          hearBtn, needWords, notInstalled, register} = GameKit;
  const AGAIN = "🔊 " + (UIW.hear_again || "again");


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
    if (d.unavailable) { notInstalled(d.unavailable); return; }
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
    const verbs = d.verbs || [];
    if (d.unavailable || !verbs.length) {
      notInstalled(d.unavailable || "no commands installed"); return;
    }
    let round = 0, current = null;
    const TOTAL = 8;
    panel.innerHTML = "";
    const prog = progress("");
    panel.append(prog);
    const dog = h("div", "", "🐶");
    dog.style.cssText = "text-align:center;font-size:84px;margin:10px 0;transition:transform .5s";
    panel.append(dog);
    const row = h("div", "game-opts");
    const hear = h("button", "btn", AGAIN);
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


  /* ══════════ FORK IN THE ROAD 🔀 (authored batches, hero rides in) ══════════ */
  async function fork() {
    panel.innerHTML = "";
    panel.append(progress("pick your hero"));
    const meta = await api(`/api/games/rounds/fork?lang=${LANG}`);
    if (meta.unavailable) { notInstalled(meta.unavailable); return; }
    const hp = meta.hero_prompt || {};
    const heroes = hp.heroes || [];
    if (!heroes.length) { notInstalled("this story has no heroes to pick"); return; }
    panel.append(h("div", "game-art", "🛤️"));
    const q = hp.q || "";
    panel.append(h("div", "game-line", q));
    const row = h("div", "game-opts");
    heroes.forEach(([e, name]) => {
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
    if (q) play(q);
    function playStory(data, he, hero) {
      const scenes = data.scenes || [];
      if (!scenes.length) { panel.textContent = "the road washed out — try again"; return; }
      let s = 0, absurdStreak = 0;
      function render() {
        if (s >= scenes.length) {
          endCard(he + " 🎁", UIW.the_end || "The end!", [data.end_line || ""]);
          if (data.end_line) play(data.end_line);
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
              const surprise = UIW.surprise || "!?";
              comic.textContent = o.comic || surprise;
              if (o.comic || UIW.surprise) play(o.comic || UIW.surprise);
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


  /* ══════════ STORY WEAVER 🧶 ══════════ */
  async function weaver() {
    const story = [];
    panel.innerHTML = "";
    panel.append(progress("the story begins…"));
    let turnData = await api("/api/games/weaver", {story, lang: LANG});
    if (turnData.unavailable) { notInstalled(turnData.unavailable); return; }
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
        const hearAll = h("button", "btn primary",
          "🔊 " + (UIW.hear_all || "hear it all"));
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
          evid(o.lexeme_id, true, {sense: "read", strength: 0.5});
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

  register('weather', weather);
  register('simon', simon);
  register('picture', picture);
  register('fork', fork);
  register('weaver', weaver);
})();
