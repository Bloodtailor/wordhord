/* Word Services — THE popover + THE envelope renderer. One component, one
   API; no other way target-language text renders (App Map §6.1).

   WS.renderEnvelope(el, envelope, opts) — tokens → clickable spans w/ furigana
   WS.popover / audio / learn / blackbook — the universal actions
   opts: {lang, activity, contextRef, sense, onQueue, interactive=true} */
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
      // the SENSE the word was met in, never a channel name: what that
      // channel is called is a fact about the language, and this used to
      // send Japanese's for every language
      sense: opts.sense || "read", activity: opts.activity || "",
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
          // Extra actions the LANGUAGE offers for this word. The server
          // asks its module which sections this word has; the module's own
          // client.js registered how to draw each one. Core knows neither
          // — it used to test `lang === "ja"` here AND carry the Genesis
          // view itself, which put one language inside the renderer every
          // language shares.
          (data.sections || []).forEach(sec => {
            const draw = sections[sec.id];
            if (!draw) return;      // no installed module draws this one
            const kb = h("button", "ws-btn ws-intent", sec.label);
            kb.onclick = (ev) => {
              ev.stopPropagation();
              draw(pop, tok, opts);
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

  /* ------------------------------------------------- language sections
     A language module draws its own popover section. `modules/<id>/
     static/client.js` calls WS.registerSection("kanji", draw) and the
     server's `popover_sections` hook decides when it is offered; the
     renderer is handed the live popover element, the token and the opts.
     Nothing here knows what a kanji is. */
  const sections = {};

  function registerSection(id, draw) { sections[id] = draw; }

  /* Everything below the popover header, cleared — what a section renderer
     calls before drawing itself in place. */
  function clearPopoverBody(popEl) {
    [...popEl.children].slice(1).forEach(el => el.remove());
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

  return {renderEnvelope, renderAnnotated, playAudio, closePopover, api, h,
          registerSection, clearPopoverBody};
})();
