/* Word Services — THE popover + THE envelope renderer. One component, one
   API; no other way target-language text renders (App Map §6.1).

   WS.renderEnvelope(el, envelope, opts) — tokens → clickable spans w/ furigana
   WS.popover / audio / learn / blackbook — the universal actions
   opts: {lang, activity, contextRef, channel, onQueue, interactive=true} */
"use strict";
const WS = (() => {
  let pop = null;          // singleton popover element
  let audioEl = null;
  let waSrc = null;        // current WebAudio source
  let waCtx = null;
  let playGen = 0;         // race guard: only the latest play() wins
  const bufCache = {};     // url -> Promise<AudioBuffer>


  /* The page's target language, stamped on <html data-tl> by base.html.
     Every call used to fall back to a literal "ja" when a caller forgot
     opts.lang — which meant a Korean learner's popover asked the server
     for Japanese. There is no fallback now: the page always knows. */
  const L = (opts) => (opts && opts.lang) || document.documentElement.dataset.tl || "";

  function h(tag, cls, text) {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    if (text != null) el.textContent = text;
    return el;
  }

  async function api(path, body) {
    const res = await fetch(path, body ? {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify(body)
    } : undefined);
    return res.ok ? res.json() : null;
  }

  function _ctx() {
    if (window.__audioKeepAlive) return window.__audioKeepAlive;  // ui.js
    if (!waCtx) {
      const C = window.AudioContext || window.webkitAudioContext;
      waCtx = C ? new C() : null;
    }
    return waCtx;
  }

  function stopAudio() {
    if (audioEl) { audioEl.pause(); audioEl = null; }
    if (waSrc) { try { waSrc.stop(); } catch (e) {} waSrc = null; }
  }

  /* Normal-speed clips play through WebAudio: decode fully, then schedule
     onto the persistent (keep-alive) output stream — the first consonant
     can't be swallowed by a sleeping device, because the stream never
     sleeps and playback starts only when the whole buffer is ready.
     Slow replays (speed ≠ 1) keep the <audio> element: it preserves pitch
     when slowed, and by replay time the device is provably awake. */
  function playAudio(text, lang, speed) {
    const url = `/api/words/audio?text=${encodeURIComponent(text)}&lang=${L({lang})}&speed=1`;
    stopAudio();
    const c = _ctx();
    const gen = ++playGen;
    if (!c || (speed && speed !== 1)) {
      audioEl = new Audio(url);
      if (speed) audioEl.playbackRate = speed;
      audioEl.play().catch(() => {});
      return audioEl;
    }
    if (c.state === "suspended") c.resume().catch(() => {});
    bufCache[url] = bufCache[url] || fetch(url)
      .then(r => { if (!r.ok) throw new Error("audio " + r.status);
                   return r.arrayBuffer(); })
      .then(ab => c.decodeAudioData(ab));
    bufCache[url].then(buf => {
      if (gen !== playGen) return;         // a newer play superseded this
      const src = c.createBufferSource();
      src.buffer = buf;
      src.connect(c.destination);
      src.start(c.currentTime + 0.06);     // tiny scheduled lead-in
      waSrc = src;
    }).catch(() => {
      delete bufCache[url];                // don't cache failures
      if (gen !== playGen) return;
      audioEl = new Audio(url);            // last resort: element path
      audioEl.play().catch(() => {});
    });
    return {pause: stopAudio};
  }

  function closePopover() {
    if (pop) { pop.remove(); pop = null; }
  }
  document.addEventListener("click", (e) => {
    if (pop && !pop.contains(e.target) && !e.target.closest(".ws-tok")) closePopover();
  });

  async function openPopover(anchor, tok, opts) {
    closePopover();
    const data = await api(`/api/words/popover?lexeme_id=${tok.lexeme_id}` +
      (tok.sense_id ? `&sense_id=${tok.sense_id}` : "") + `&lang=${L(opts)}`);
    if (!data || data.error) return;
    // the tap itself writes reveal evidence — a click is only evidence, never a card
    api("/api/words/reveal", {lexeme_id: tok.lexeme_id, lang: L(opts),
      channel: opts.channel || "read_kanji_ctx", activity: opts.activity || "",
      context_ref: opts.contextRef || ""});

    pop = h("div", "ws-pop");
    const head = h("div", "ws-pop-head");
    head.append(h("span", "ws-pop-word", data.lemma));
    head.append(h("span", "ws-pop-reading", data.reading));
    const spk = h("button", "ws-btn ws-spk", "🔊");
    // single words go to TTS as kana — a bare kanji with no context makes
    // the voice guess the reading (and it guesses wrong often)
    spk.onclick = (e) => { e.stopPropagation();
      playAudio(data.reading || data.lemma, L(opts)); };
    head.append(spk);
    pop.append(head);

    if (data.bridge) {
      pop.append(h("div", "ws-bridge",
        `you know it as “${data.bridge.known_gloss}” — here it's “${data.bridge.new_gloss}”`));
    }
    pop.append(h("div", "ws-gloss", data.gloss || "(no gloss yet)"));

    if (data.mwe && data.senses.length) {
      const parts = h("details", "ws-parts");
      parts.append(h("summary", "", "parts"));
      parts.append(h("div", "", "made of its pieces — tap them in the text"));
      pop.append(parts);
    }

    const acts = h("div", "ws-acts");
    if (!data.non_study) {
      if (!data.queued) {
        const learn = h("button", "ws-btn", "learn this ▸");
        learn.onclick = (e) => {
          e.stopPropagation();
          const menu = h("div", "ws-intents");
          // phrases are learned by HIGHLIGHTING text now (chat.js), not here
          [["whole-word", "the whole word"], ["reading", "the reading"]]
            .forEach(([v, label]) => {
              const b = h("button", "ws-btn ws-intent", label);
              b.onclick = async (ev) => {
                ev.stopPropagation();
                await api("/api/words/learn", {lexeme_id: tok.lexeme_id,
                  lang: L(opts), intent: v,
                  intent_context: opts.contextRef || ""});
                menu.replaceWith(h("div", "ws-queued", "queued ✓"));
                if (opts.onQueue) opts.onQueue(tok);
              };
              menu.append(b);
            });
          // Extra actions the LANGUAGE offers for this word — the server
          // asks its module and sends what came back. This used to test
          // `lang === "ja"` here, which put one language's rules inside the
          // renderer every language shares.
          (data.sections || []).forEach(sec => {
            if (sec.id !== "kanji") return;
            const kb = h("button", "ws-btn ws-intent", sec.label);
            kb.onclick = (ev) => {
              ev.stopPropagation();
              kanjiView(tok, opts);
            };
            menu.append(kb);
          });
          learn.replaceWith(menu);
        };
        acts.append(learn);
      } else {
        acts.append(h("span", "ws-queued", "in your queue"));
      }
      const bb = h("button", "ws-btn", data.in_black_book ? "in 黒本" : "黒本");
      if (!data.in_black_book) bb.onclick = async (e) => {
        e.stopPropagation();
        await api("/api/words/blackbook", {lexeme_id: tok.lexeme_id, lang: L(opts)});
        bb.textContent = "in 黒本"; bb.onclick = null;
      };
      acts.append(bb);
      // 📖 monolingual definition, built from words the learner knows —
      // rendered as tokens, so clicking a word inside it navigates onward
      const def = h("button", "ws-btn", "📖 define");
      def.title = "definition in the language, using words you know";
      def.onclick = async (e) => {
        e.stopPropagation();
        def.disabled = true; def.textContent = "📖 …";
        const d = await api("/api/words/define",
          {lexeme_id: tok.lexeme_id, lang: L(opts)});
        const box = h("div", "ws-def");
        if (d && d.definition) {
          await renderAnnotated(box, d.definition, {lang: opts.lang,
            activity: "define", contextRef: opts.contextRef || ""});
        } else {
          box.textContent = "(definition unavailable)";
        }
        pop && pop.insertBefore(box, acts.nextSibling);
        def.remove();
      };
      acts.append(def);
      if (opts.onMine) {
        const mine = h("button", "ws-btn", "⛏");
        mine.title = "mine this sentence";
        mine.onclick = (e) => { e.stopPropagation(); opts.onMine(tok); closePopover(); };
        acts.append(mine);
      }
    }
    pop.append(acts);

    const foot = h("div", "ws-foot");
    foot.append(h("span", "", `seen ${data.seen}× · ${data.status}`));
    const why = h("a", "ws-why", "why this?");
    why.href = "#";
    why.onclick = async (e) => {
      e.preventDefault(); e.stopPropagation();
      const trail = await api(`/api/words/explain?lexeme_id=${tok.lexeme_id}`);
      const box = h("div", "ws-trail");
      (trail.trail || []).slice(0, 6).forEach(t =>
        box.append(h("div", "", `${t.ts.slice(0, 10)} · ${t.activity} · ${t.signal}`)));
      why.replaceWith(box);
    };
    foot.append(why);
    pop.append(foot);

    document.body.append(pop);
    const r = anchor.getBoundingClientRect();
    const pw = Math.min(320, window.innerWidth - 24);
    pop.style.left = Math.max(8, Math.min(r.left, window.innerWidth - pw - 12)) + "px";
    pop.style.top = (r.bottom + window.scrollY + 6) + "px";
  }

  /* One component line, recursively diggable: a component that splits
     further (罙 → 穴 + 木) grows an indented sub-list on demand; a known-
     atomic one (parts === []) offers no dig. */
  function componentRow(c, opts) {
    const wrap = h("div", "");
    const line = h("div", "small");
    line.append(h("span", "",
      `${c.glyph}　` + (c.name ? `「${c.name}」`
        : "(unnamed — name it in Kanji Genesis)")
      + (c.role ? ` · ${c.role}` : "")));
    wrap.append(line);
    const kids = h("div", "kj-parts");
    wrap.append(kids);
    const renderParts = (parts) => {
      kids.innerHTML = "";
      parts.forEach(p => kids.append(componentRow(p, opts)));
    };
    if (Array.isArray(c.parts) && c.parts.length && c.parts[0] &&
        typeof c.parts[0] === "object") {
      renderParts(c.parts);          // already-expanded payloads
    } else if (!Array.isArray(c.parts) || c.parts.length) {
      // parts unknown (null) or known-splittable (list of glyphs): diggable
      const dig = h("button", "ws-btn", "▸ dig");
      dig.onclick = async (e) => {
        e.stopPropagation();
        dig.disabled = true;
        const r = await api("/api/kanji/decompose",
          {glyph: c.glyph, lang: L(opts)});
        if (!r || r.error) {
          dig.disabled = false;
          dig.textContent = (r && r.error) || "try again";
          return;
        }
        dig.remove();
        if (r.atomic) {
          line.append(h("span", "dim small", " · splits no further"));
        } else {
          renderParts(r.parts || []);
        }
      };
      line.append(dig);
    }
    return wrap;
  }

  /* ja-only kanji view: keeps the popover header (word/reading/🔊),
     swaps everything under it for the per-character Genesis breakdown —
     readings, meanings, learn, take-apart, and the combination card. */
  async function kanjiView(tok, opts) {
    if (!pop) return;
    [...pop.children].slice(1).forEach(el => el.remove());  // keep the head
    const wait = h("div", "dim small", "taking the kanji apart…");
    pop.append(wait);
    const d = await api("/api/kanji/breakdown",
      {lexeme_id: tok.lexeme_id, lang: L(opts)});
    if (!pop) return;
    wait.remove();
    if (!d || d.error || !(d.kanji || []).length) {
      pop.append(h("div", "dim small",
        (d && d.error) || "couldn't take this word apart — try again"));
      return;
    }
    d.kanji.forEach(k => {
      const row = h("div", "kj-row");
      const head = h("div", "kj-row-head");
      head.append(h("span", "kj-char", k.char));
      const info = h("div", "");
      info.append(h("div", "", (k.meanings || []).join("・")));
      if ((k.kun || []).length)
        info.append(h("div", "dim small", "kun: " + k.kun.join("・")));
      if ((k.on || []).length)
        info.append(h("div", "dim small", "on: " + k.on.join("・")));
      head.append(info);
      row.append(head);
      const acts = h("div", "ws-acts");
      const learnB = h("button", "ws-btn",
        k.has_card ? "in Genesis ✓" : "learn");
      if (!k.has_card) learnB.onclick = async (e) => {
        e.stopPropagation();
        learnB.disabled = true;
        const r = await api("/api/kanji/learn",
          {char: k.char, lang: L(opts)});
        learnB.textContent = (r && r.ok) ? "in Genesis ✓" : "try again";
        learnB.disabled = !!(r && r.ok);
      };
      const exp = h("button", "ws-btn", "▾ take apart");
      exp.onclick = (e) => {
        e.stopPropagation();
        exp.remove();
        const box = h("div", "kj-genesis");
        (k.components || []).forEach(c => box.append(componentRow(c, opts)));
        if (k.story)
          box.append(h("div", "ws-bridge",
            (k.story_stale ? "⚠ " : "") + k.story));
        if (k.story_stale)
          box.append(h("div", "dim small",
            "⚠ a component was renamed — rewrite this story in Kanji Genesis"));
        row.append(box);
      };
      acts.append(learnB, exp);
      row.append(acts);
      pop.append(row);
    });
    const foot = h("div", "ws-acts");
    const comboB = h("button", "ws-btn", "🗂 card for this combination");
    comboB.onclick = async (e) => {
      e.stopPropagation();
      comboB.disabled = true;
      const r = await api("/api/kanji/combo_card",
        {lexeme_id: tok.lexeme_id, lang: L(opts)});
      comboB.textContent = (r && r.ok)
        ? (r.duplicate ? "already carded ✓" : "carded ✓") : "failed — retry";
      comboB.disabled = !!(r && r.ok);
    };
    const wingLink = h("a", "ws-why", "open Kanji Genesis →");
    wingLink.href = "/kanji";
    foot.append(comboB, wingLink);
    pop.append(foot);
  }

  function renderToken(tok, opts) {
    if (!tok.surface) return document.createTextNode("");
    const isPunct = (tok.pos === "punct") || !tok.lexeme_id;
    if (isPunct) {
      const sp = h("span", "ws-punct", tok.surface + (tok.joiner || ""));
      return sp;
    }
    const el = h("span", "ws-tok st-" + (tok.status || "unseen"));
    el.dataset.lexemeId = tok.lexeme_id;
    // `ruby` comes from the language: the server's furigana hook says which
    // tokens have a reading layer at all. The renderer used to test for
    // kanji itself, which meant every language rendered through Japanese.
    if (tok.ruby && tok.reading) {
      const ruby = h("ruby", "", tok.surface);
      const rt = h("rt", tok.furigana_show ? "" : "ws-furi-hidden", tok.reading);
      ruby.append(rt);
      el.append(ruby);
      el.dataset.furiganaHidden = tok.furigana_show ? "0" : "1";
    } else {
      el.textContent = tok.surface;
    }
    if (tok.joiner) el.append(document.createTextNode(tok.joiner));
    if (opts.interactive === false) return el;

    el.addEventListener("click", (e) => {
      // a drag-selection ends with a click on the same token — the student
      // is highlighting to ask, not tapping to look up; don't fight them
      const sel = window.getSelection();
      if (sel && !sel.isCollapsed && sel.toString().trim()) return;
      e.stopPropagation();
      // furigana-dropped word: first tap = just the furigana; second = popover
      if (el.dataset.furiganaHidden === "1") {
        el.querySelector("rt").classList.remove("ws-furi-hidden");
        el.dataset.furiganaHidden = "0";
        api("/api/words/furigana_peek", {lexeme_id: tok.lexeme_id,
          lang: L(opts), activity: opts.activity || "",
          context_ref: opts.contextRef || ""});
        return;
      }
      openPopover(el, tok, opts);
    });
    // long-press → sentence mining; _wsMine is the pickaxe-drag drop hook
    if (opts.onMine) {
      el._wsMine = () => opts.onMine(tok);
      let timer = null;
      el.addEventListener("pointerdown", () => {
        timer = setTimeout(el._wsMine, 650);
      });
      ["pointerup", "pointerleave"].forEach(ev =>
        el.addEventListener(ev, () => clearTimeout(timer)));
    }
    return el;
  }

  function renderEnvelope(container, env, opts) {
    opts = opts || {};
    container.classList.add("ws-text");
    container.innerHTML = "";
    (env.tokens || []).forEach(tok => container.append(renderToken(tok, opts)));
    return container;
  }

  /* Any string of target-language text → clickable tokens with furigana
     and the popover, via /api/words/annotate (cached server-side). Shows
     plain text instantly; tokens swap in when the envelope arrives. */
  async function renderAnnotated(container, text, opts) {
    container.textContent = text;
    const d = await api("/api/words/annotate",
      {text, lang: L(opts)});
    if (d && d.envelope) renderEnvelope(container, d.envelope, opts || {});
    return container;
  }

  return {renderEnvelope, renderAnnotated, playAudio, closePopover, api,
          componentRow};
})();
