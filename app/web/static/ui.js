/* Shared UI layer — toasts (unlock notifications), the ？ help overlay,
   and the SFX module. Loaded on every page after word_services.js. */
"use strict";
const UI = (() => {
  const h = (tag, cls, text) => { const el = document.createElement(tag);
    if (cls) el.className = cls; if (text != null) el.textContent = text;
    return el; };

  /* ------------------------------------------------ audio keep-alive
     Windows/Bluetooth output pipelines go idle after a quiet spell and
     take ~0.5s to wake — the clock keeps advancing meanwhile, so the
     first syllables of the next clip get swallowed (heard app-wide as
     audio "starting half a second in"). Holding a silent WebAudio
     stream open keeps the device awake, so every clip — TTS, SFX,
     karaoke, dojo — starts at its true beginning. */
  let keepCtx = null;
  function wakeAudio() {
    if (keepCtx && keepCtx.state === "running") return;
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) return;
    try {
      if (!keepCtx) {
        keepCtx = new Ctx();
        const gain = keepCtx.createGain();
        gain.gain.value = 0;               // pure silence; the open stream
        const osc = keepCtx.createOscillator(); // is what keeps the device hot
        osc.connect(gain);
        gain.connect(keepCtx.destination);
        osc.start();
        window.__audioKeepAlive = keepCtx;  // debug/verification handle
      }
      if (keepCtx.state === "suspended") keepCtx.resume().catch(() => {});
    } catch (e) { /* no WebAudio: nothing to keep alive */ }
  }
  // the app window allows autoplay (no-user-gesture-required); plain
  // browsers need a first gesture — cover both
  document.addEventListener("DOMContentLoaded", wakeAudio);
  ["pointerdown", "keydown"].forEach(ev =>
    document.addEventListener(ev, wakeAudio, {capture: true}));

  /* ------------------------------------------------------------- SFX
     Plays through the keep-alive WebAudio context (see below) so the
     first milliseconds are never swallowed by a sleeping output device;
     <audio> element fallback when WebAudio is unavailable. */
  const SFX = (() => {
    const cache = {};      // name -> Promise<AudioBuffer> | null (failed)
    let muted = localStorage.getItem("sfx_muted") === "1";
    function play(name) {
      if (muted || cache[name] === null) return;
      const ctx = window.__audioKeepAlive;
      if (!ctx) {
        const a = new Audio(`/api/media/sfx/${name}`);
        a.volume = 0.45;
        a.play().catch(() => {});
        return;
      }
      cache[name] = cache[name] || fetch(`/api/media/sfx/${name}`)
        .then(r => { if (!r.ok) throw new Error("sfx " + r.status);
                     return r.arrayBuffer(); })
        .then(ab => ctx.decodeAudioData(ab));
      cache[name].then(buf => {
        const src = ctx.createBufferSource();
        const gain = ctx.createGain();
        gain.gain.value = 0.45;
        src.buffer = buf;
        src.connect(gain);
        gain.connect(ctx.destination);
        src.start(ctx.currentTime + 0.04);
      }).catch(() => { cache[name] = null; });
    }
    function toggle() {
      muted = !muted;
      localStorage.setItem("sfx_muted", muted ? "1" : "0");
      return muted;
    }
    return {play, toggle, get muted() { return muted; }};
  })();

  /* ----------------------------------------------------------- toasts */
  const toastWrap = h("div", "toasts");
  document.addEventListener("DOMContentLoaded", () =>
    document.body.append(toastWrap));

  function toast(title, body, onClick) {
    const t = h("div", "toast");
    const x = h("button", "t-x", "×");
    x.onclick = (e) => { e.stopPropagation(); t.remove(); };
    t.append(x, h("div", "t-title", title), h("div", "", body));
    if (onClick) t.onclick = () => { t.remove(); onClick(); };
    toastWrap.append(t);
    setTimeout(() => t.remove(), 12000);
    return t;
  }

  /* --------------------------------------- highlight tools (app-wide)
     Any element carrying data-hl (value = its context text) gets the
     chat's highlight verbs on selection: 🎓 ask the teacher about the
     fragment, 📇 learn it as a phrase card. data-hl-ref = provenance,
     data-hl-lang = language. The chat keeps its own richer panel; this
     covers every other room (drill reveals today, more tomorrow). */
  const hlAsk = h("button", "ask-float", "🎓 ask about this");
  const hlPhrase = h("button", "ask-float phrase", "📇 learn this phrase");
  hlAsk.hidden = hlPhrase.hidden = true;
  let hlSel = null;
  let hlPanel = null;
  document.addEventListener("DOMContentLoaded", () =>
    document.body.append(hlAsk, hlPhrase));

  function hlFragment(sel) {
    // drop ruby <rt> readings before reading the selection's text
    if (!sel || sel.isCollapsed || !sel.rangeCount) return "";
    const frag = sel.getRangeAt(0).cloneContents();
    frag.querySelectorAll && frag.querySelectorAll("rt").forEach(rt => rt.remove());
    return (frag.textContent || "").trim();
  }

  document.addEventListener("selectionchange", () => {
    const sel = window.getSelection();
    const text = hlFragment(sel);
    const anchor = sel.anchorNode;
    const node = anchor && (anchor.nodeType === 1 ? anchor
                                                  : anchor.parentElement);
    const host = node && node.closest && node.closest("[data-hl]");
    if (!text || text.length > 200 || !host) {
      hlAsk.hidden = hlPhrase.hidden = true;
      return;
    }
    hlSel = {fragment: text, ctx: host.dataset.hl || "",
             ref: host.dataset.hlRef || "", lang: host.dataset.hlLang || document.documentElement.dataset.tl || ""};
    const r = sel.getRangeAt(0).getBoundingClientRect();
    hlAsk.style.left = Math.max(8, r.left) + "px";
    hlAsk.style.top = (r.bottom + window.scrollY + 6) + "px";
    hlAsk.hidden = false;
    hlPhrase.style.left = Math.max(8, r.left + hlAsk.offsetWidth + 6) + "px";
    hlPhrase.style.top = hlAsk.style.top;
    hlPhrase.hidden = false;
  });

  hlPhrase.onclick = () => {
    if (!hlSel) return;
    hlAsk.hidden = hlPhrase.hidden = true;
    WS.api("/api/words/learn_phrase", {phrase: hlSel.fragment,
      lang: hlSel.lang, context: hlSel.ctx, context_ref: hlSel.ref});
    SFX.play("click");
    toast("📇 phrase kept", `“${hlSel.fragment}” is becoming a flashcard`);
    window.getSelection()?.removeAllRanges();
  };

  hlAsk.onclick = () => {
    if (!hlSel) return;
    hlAsk.hidden = hlPhrase.hidden = true;
    askAbout(hlSel.fragment, hlSel.ctx, hlSel.lang);
  };

  /* public: open the ask-the-teacher panel about any fragment+context —
     rooms call this directly (kanji wing) or via highlight (drills) */
  function askAbout(fragment, ctx, lang) {
    const sel = {fragment, ctx: ctx || "", lang: lang || document.documentElement.dataset.tl || ""};
    if (!hlPanel) {
      hlPanel = h("aside", "ask-panel");
      const head = h("div", "ask-head");
      head.append(h("b", "", "🎓 Ask the teacher"));
      const x = h("button", "btn small", "✕");
      x.style.marginLeft = "auto";
      x.onclick = () => hlPanel.hidden = true;
      head.append(x);
      hlPanel.append(head);
      hlPanel.append(h("div", "ask-fragment"));
      const quicks = h("div", "ask-quicks");
      ["Is this a special phrase?", "Why is this particle/word needed here?",
       "How formal is this?"].forEach(q => {
        const b = h("button", "ws-btn", q);
        b.onclick = () => askIt(q);
        quicks.append(b);
      });
      hlPanel.append(quicks);
      const row = h("div", "chat-input");
      row.style.padding = "8px 0";
      const input = h("input");
      input.placeholder = "or ask anything about the highlight…";
      input.onkeydown = (e) => { if (e.key === "Enter") send.click(); };
      const send = h("button", "btn primary", "ask");
      send.onclick = () => {
        const q = input.value.trim();
        if (q) { input.value = ""; askIt(q); }
      };
      row.append(input, send);
      hlPanel.append(row);
      hlPanel.append(h("div", "ask-log"));
      document.body.append(hlPanel);
    }
    hlPanel.dataset.ctx = sel.ctx;
    hlPanel.dataset.fragment = sel.fragment;
    hlPanel.dataset.lang = sel.lang;
    hlPanel.querySelector(".ask-fragment").textContent = "「" + sel.fragment + "」";
    hlPanel.querySelector(".ask-log").innerHTML = "";
    hlPanel.hidden = false;
    hlPanel.querySelector("input").focus();
  };

  async function askIt(question) {
    const log = hlPanel.querySelector(".ask-log");
    const qEl = h("div", "ask-q", "Q: " + question);
    const aEl = h("div", "ask-a dim", "thinking…");
    log.prepend(aEl);
    log.prepend(qEl);
    const d = await WS.api("/api/chat/ask_teacher", {
      fragment: hlPanel.dataset.fragment, question,
      context: hlPanel.dataset.ctx, lang: hlPanel.dataset.lang});
    aEl.textContent = (d && d.answer) || "(no answer — try again)";
    aEl.classList.remove("dim");
  }

  // Unlock watcher: new pending celebrations become toasts everywhere
  // except Home (Home plays the full ceremony itself).
  // A room's name comes WITH the celebration (home.py:_celebration reads
  // the manifest). The map that used to live here was a second copy of
  // twenty titles, and it named rooms whose folders can be deleted.
  // system-health banner: a silent audio blackout looks like the app broke
  function healthBanner(d) {
    let bar = document.getElementById("ui-health-bar");
    if (!d.audio_degraded) { if (bar) bar.remove(); return; }
    if (bar) return;
    bar = h("div", "health-bar");
    bar.id = "ui-health-bar";
    bar.append(h("span", "",
      `🔇 New audio is paused: spending ($${d.spend_total}) reached the ` +
      `monthly target ($${d.soft_cap}). Cached audio still plays.`));
    const fix = h("a", "", "raise the target in Settings →");
    fix.href = "/settings";
    bar.append(fix);
    document.body.prepend(bar);
  }

  async function pollCelebrations() {
    try {
      const d = await WS.api("/api/notifications");
      if (!d) return;
      healthBanner(d);
      if (location.pathname === "/") return;   // home runs the ceremony
      const seen = JSON.parse(localStorage.getItem("toast_seen") || "[]");
      (d.celebrations || []).forEach(c => {
        if (seen.includes(c.id)) return;
        seen.push(c.id);
        let title = "🎉 Something new", body = "See what's waiting on Home.";
        if (c.kind === "unlock") {
          title = "🎉 Unlocked: " + (c.title || c.payload.feature);
          body = "A new activity just opened. Tap to see it.";
          SFX.play("unlock");
        } else if (c.kind === "graduation") {
          title = "✨ Your teacher has news";
          body = "Something big is waiting on Home.";
        } else if (c.payload && c.payload.text) {
          body = c.payload.text;
        }
        toast(title, body, () => location.href = "/");
      });
      localStorage.setItem("toast_seen", JSON.stringify(seen.slice(-80)));
    } catch (e) { /* offline: quiet */ }
  }
  document.addEventListener("DOMContentLoaded", () => {
    pollCelebrations();
    setInterval(pollCelebrations, 30000);
  });

  /* ------------------------------------------------------ help overlay */
  const HELP = {
    "/": {t: "Home", b: [
      "This is your base. It shows where you are, what's suggested next, and how close you are to the main app.",
      "<b>If you're in the Basics wing:</b> your goal is graduating to real conversation. The progress card shows exactly what's left — grow sounds in the Script Garden, meet words in games, and talk in Basics Chat.",
      "<b>If you've graduated:</b> Chat is the heart. Everything else unlocks as your hoard of words grows — the unlock tree shows what's next.",
      "The ✦ mark means <i>suggested right now</i>. You can ignore it; nothing is ever mandatory or lost."]},
    "/garden": {t: "Script Garden", b: [
      "Learn to read hiragana and katakana by <b>sound</b> — no romaji, ever.",
      "Each micro-lesson introduces a few new symbols and reviews the ones you've met. Hear the sound, tap the symbol.",
      "Wrong taps are fine — they teach the app what to review. Coverage here feeds the 'sounds' bar on Home."]},
    "/basics-chat": {t: "Basics Chat", b: [
      "Your teacher meets you in English and walks you into Japanese, one small step at a time.",
      "<b>Chips</b> under the teacher's message are suggested replies — each shows what it means. Tap once to put it in the box, tap twice to send it. Hold a chip to hear it.",
      "<b>？</b> on any teacher message explains what it means. <b>🔊</b> reads it aloud (the ⚙ menu has auto-read).",
      "Typing your own Japanese — even one word — counts double toward graduation. The 'typed' bar on Home tracks it.",
      "Tap any Japanese word in the teacher's message to see its meaning and add it to your study queue."]},
    "/games": {t: "The Games", b: [
      "Eleven small games that all feed the same word hoard. Nothing here is ever a test — a wrong guess just shows the app what to teach.",
      "Start with <b>Sound Safari</b> if you're new: it introduces words by sound and picture.",
      "In every game you can <b>look up any word</b>: turn on 🔍 look-up mode (top right of the game) and tap anything, or press-and-hold a tile.",
      "Words you meet here appear in Basics Chat, and words from chat appear here — it's one vocabulary."]},
    "/chat": {t: "Chat", b: [
      "Real conversation with your teacher — the heart of the app.",
      "Tap any word you don't know: reveal is never a failure, it's how the app learns what you need.",
      "The ✎ on your own messages shows a more native phrasing. 💡 chips suggest replies.",
      "Words you tap 'learn this' on become flashcards and drills. Everything unlocks from talking."]},
    "/flashcards": {t: "Flashcards", b: [
      "Words you chose to learn, back at the right moment (spaced repetition).",
      "Grade honestly — 'again' is information, not punishment. A round takes about a minute."]},
    "/reader": {t: "The Reader", b: [
      "Stories at your level. Tap any word, always. Reading is where words become friends."]},
    "/settings": {t: "Settings", b: [
      "Keys live only on this machine. Spend caps keep API costs bounded — audio degrades gracefully at the soft cap.",
      "You can re-run placement, switch the teacher's voice, back up, export, or restart (archives, never deletes)."]},
    "/dev": {t: "Dev Tools", b: [
      "Every button writes real state through the same services the app uses — what you trigger is exactly what a student would experience.",
      "Typical tour: +50 words → graduation-ready signals → all hiragana → go Home and watch the ceremonies fire."]},
    "/placement": {t: "Placement", b: [
      "A short ladder of probes — sounds, words, sentences, a tiny conversation. It routes you to the right starting point; you can't fail it.",
      "Miss three in a rung and it simply stops early and starts you in the Basics — which is where those misses say you'll grow fastest.",
      "You can re-run it anytime from Settings."]},
  };
  const GAME_HELP = {
    safari: ["A word plays — tap the matching picture in the scene.",
      "Wrong tap? It plays again and the word comes back later in the round. First-tap hits count as 'known'.",
      "🔊 もういちど replays the word."],
    pairs: ["A memory game: match each 🔊 voice card to its picture card.",
      "Flip two cards; a voice and its picture make a pair. Fewer flips = stronger memory, but there's no score to lose."],
    karuta: ["Classic Japanese card-slapping: a word plays, slap its card fast.",
      "Speed matters here — a fast correct slap counts more than a slow one. It trains instant recognition."],
    oddout: ["Four pictures, one doesn't belong to the spoken category.",
      "The category word plays (e.g. たべもの = food). Find the impostor."],
    weather: ["One tiny true question about your day, once a day.",
      "Your answer is stamped into a little diary strip. It's the smallest possible daily habit."],
    simon: ["The dog obeys Japanese commands — but only if you tap the right action.",
      "Listen to the command (すわって！= sit!), tap the matching action button, watch the dog do it."],
    rush: ["A sentence plays; tap its words in order before the monster catches the runner.",
      "Each correct word pushes the monster back. Caught three times? You get a calm practice lap with no monster."],
    picture: ["A scene, and questions about it — yes/no first, then harder.",
      "Everything is answerable from the picture alone. It's comprehension without translation."],
    fork: ["A tiny story where you choose the path at each fork.",
      "One choice is sensible, one is absurd — picking the absurd one is funny, not wrong, and the story gently steers you back."],
    hidden: ["A busy scene; a word plays; find and tap that thing.",
      "Found things keep their labels, so the scene becomes a labelled picture dictionary as you go."],
    weaver: ["Build a story one word at a time — you pick the next word, the story weaves it in.",
      "Your finished story is saved and becomes readable material later."],
  };
  Object.entries(GAME_HELP).forEach(([gid, lines]) => {
    HELP["/games/" + gid] = {t: "How to play", b: lines.concat([
      "<b>Look up any word:</b> toggle 🔍 look-up mode in the game header, then tap anything — or press-and-hold a tile. 🔇 mutes game sounds."])};
  });
  const HELP_DEFAULT = {t: "Wordhord", b: [
    "Tap any Japanese word anywhere to see what it means — that's the one rule of the whole app.",
    "Your hoard of words only ever grows. Nothing expires, nothing is overdue, nothing is a test.",
    "Lost? Home always shows where you are and what's suggested next."]};

  function helpFor(path) {
    if (HELP[path]) return HELP[path];
    const base = "/" + path.split("/")[1];
    return HELP[base] || HELP_DEFAULT;
  }

  function showHelp() {
    const info = helpFor(location.pathname);
    let modal = document.getElementById("ui-help-modal");
    if (!modal) {
      modal = h("div", "modal");
      modal.id = "ui-help-modal";
      const box = h("div", "box help-box");
      modal.append(box);
      modal.onclick = (e) => { if (e.target === modal) modal.hidden = true; };
      document.body.append(modal);
    }
    const box = modal.firstChild;
    box.innerHTML = "";
    box.append(h("h3", "", "❓ " + info.t));
    info.b.forEach(line => {
      const p = h("p");
      p.innerHTML = line;   // authored strings only — no user content
      box.append(p);
    });
    const foot = h("div", "ws-acts");
    const close = h("button", "btn small", "got it");
    close.onclick = () => modal.hidden = true;
    foot.append(close);
    box.append(foot);
    modal.hidden = false;
  }

  document.addEventListener("DOMContentLoaded", () => {
    const fab = h("button", "help-fab", "?");
    fab.title = "What do I do here?";
    fab.onclick = showHelp;
    document.body.append(fab);
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "?" && !/INPUT|TEXTAREA/.test(document.activeElement.tagName))
      showHelp();
  });

  /* ------------------------------------------------------------- mic
     The shared microphone (Step 10): the mic is a core capability any
     room may use, never an unlock gate. Honors the device picked in
     Settings (localStorage mic_device); transcription goes through the
     one core ear, /api/words/stt, which always sends the language hint. */
  const mic = (() => {
    let rec = null, stream = null, chunks = [];

    async function getStream() {
      const dev = localStorage.getItem("mic_device");
      const constraints = {audio: dev ? {deviceId: {exact: dev}} : true};
      try { return await navigator.mediaDevices.getUserMedia(constraints); }
      catch (e) { return await navigator.mediaDevices.getUserMedia({audio: true}); }
    }

    async function start() {
      if (rec) return;
      stream = await getStream();
      rec = new MediaRecorder(stream);
      chunks = [];
      rec.ondataavailable = e => chunks.push(e.data);
      rec.start();
    }

    async function stop() {
      if (!rec) return null;
      const r = rec;
      rec = null;
      r.stop();
      await new Promise(res => r.onstop = res);
      stream.getTracks().forEach(t => t.stop());
      stream = null;
      return new Blob(chunks, {type: "audio/webm"});
    }

    async function transcribe(blob, lang) {
      const fd = new FormData();
      fd.append("lang", lang || document.documentElement.dataset.tl || "");
      fd.append("audio", blob, "speech.webm");
      const res = await fetch("/api/words/stt", {method: "POST", body: fd});
      return res.ok ? res.json() : {error: "stt failed"};
    }

    return {start, stop, transcribe, get recording() { return !!rec; }};
  })();

  return {toast, SFX, showHelp, askAbout, mic};
})();
