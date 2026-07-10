/* Chat — two-phase render: pass-1 text streams live (plain, shimmer),
   pass-2 lands → words clickable, furigana, chips, exposure credited.
   💡 chips insert-into-box; double-tap sends (ledger Chat #2). */
"use strict";
(() => {
  const col = document.querySelector(".chat-col");
  const CHAT = col.dataset.chat || "main";
  const BASICS = CHAT === "basics";
  const LANG = col.dataset.lang || "ja";
  const EP = BASICS
    ? {send: "/api/basics/send", stream: `/api/basics/stream?lang=${LANG}`,
       annotate: (id) => `/api/basics/annotate/${id}?lang=${LANG}`}
    : {send: "/api/chat/send", stream: `/api/chat/stream?chat=${CHAT}&lang=${LANG}`,
       annotate: (id) => `/api/chat/annotate/${id}?lang=${LANG}`};
  const log = document.getElementById("log");
  const chipsEl = document.getElementById("chips");
  const box = document.getElementById("box");
  let suggestionsOn = true;
  let streaming = false;
  let lastChipText = null;
  // auto-read-aloud: wing students can't read yet, so basics defaults ON
  const AR_KEY = "autoread_" + CHAT;
  let autoRead = localStorage.getItem(AR_KEY) !== null
    ? localStorage.getItem(AR_KEY) === "1" : BASICS;

  const h = (tag, cls, text) => {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    if (text != null) el.textContent = text;
    return el;
  };
  const scroll = () => { log.scrollTop = log.scrollHeight; };

  function bubble(role, id) {
    const b = h("div", "bubble " + role);
    if (id) b.dataset.msgId = id;
    log.append(b);
    scroll();
    return b;
  }

  function renderTeacher(b, msg) {
    b.innerHTML = "";
    const body = h("div");
    if (msg.envelope) {
      WS.renderEnvelope(body, msg.envelope, {lang: LANG, activity: "chat:" + CHAT,
        contextRef: "chatmsg:" + msg.id,
        onMine: (tok) => {                      // ⛏ long-press / popover
          WS.api("/api/words/mine", {sentence: msg.text, word: tok.surface,
            lexeme_id: tok.lexeme_id, lang: LANG,
            context_ref: "chatmsg:" + msg.id});
        }});
      b.classList.remove("annotating");
    } else {
      body.textContent = msg.text;
    }
    b.append(body);
    const spk = h("button", "spk", "🔊");
    spk.onclick = () => WS.playAudio(msg.text, LANG);
    b.append(spk);
    const tr = h("button", "spk", "🌐");
    tr.title = "translate to your language";
    tr.onclick = async () => {
      let box = b.querySelector(".translation");
      if (box) { box.hidden = !box.hidden; return; }
      box = h("div", "translation dim", "translating…");
      b.append(box);
      const d = await WS.api("/api/chat/translate",
        {msg_id: msg.id || b.dataset.msgId, lang: LANG});
      box.textContent = d.translation || "(translation unavailable)";
    };
    b.append(tr);
    if (BASICS) {
      const help = h("button", "spk", "？");
      help.title = "Ask what this means — anytime.";
      help.onclick = async () => {
        const card = h("div", "ws-bridge", "…");
        b.append(card);
        const d = await WS.api("/api/basics/explain", {msg_id: msg.id || b.dataset.msgId});
        card.textContent = d.explanation || "(no answer)";
      };
      b.append(help);
    }
  }

  function renderStudent(b, msg) {
    b.innerHTML = "";
    b.append(h("div", "", msg.text));
    // the rewrite card shows itself: a correction when the message had
    // mistakes / native-language words, a +1 elevation when it was clean
    if (msg.pencil && msg.pencil.rewrite) {
      const kind = msg.pencil.kind === "correction" ? "correction" : "plusone";
      const card = h("div", "pencil-card " + kind);
      card.append(h("span", "pc-tag",
        kind === "correction" ? "✔ fixed up" : "✨ +1"));
      const rw = h("span", "pc-rewrite", msg.pencil.rewrite);
      rw.onclick = () => WS.playAudio(msg.pencil.rewrite, LANG);
      rw.title = "tap to hear";
      card.append(rw);
      if (msg.pencil.why_en) card.append(h("div", "pc-why", msg.pencil.why_en));
      const acts = h("div", "pc-acts");
      const spk = h("button", "ws-btn", "🔊");
      spk.onclick = () => WS.playAudio(msg.pencil.rewrite, LANG);
      const queue = h("button", "ws-btn", "keep this pattern");
      queue.onclick = async () => {
        await WS.api("/api/chat/queue_pattern", {msg_id: msg.id, lang: LANG,
          original: msg.text, rewrite: msg.pencil.rewrite});
        queue.replaceWith(h("span", "ws-queued", "kept ✓"));
      };
      acts.append(spk, queue);
      card.append(acts);
      b.append(card);
    }
  }

  /* ---- highlight any part of a teacher message → ask about it ---- */
  const askPanel = document.getElementById("ask-panel");
  const askFloat = h("button", "ask-float", "🎓 ask about this");
  askFloat.hidden = true;
  document.body.append(askFloat);
  let askSel = null;   // {fragment, msgId}

  function selectionFragment(sel) {
    // selections over kanji drag the ruby furigana along (点差 → 点差てんさ);
    // clone the range and drop the <rt> readings before reading the text
    if (!sel || sel.isCollapsed || !sel.rangeCount) return "";
    const frag = sel.getRangeAt(0).cloneContents();
    frag.querySelectorAll && frag.querySelectorAll("rt").forEach(rt => rt.remove());
    return (frag.textContent || "").trim();
  }

  document.addEventListener("selectionchange", () => {
    const sel = window.getSelection();
    const text = selectionFragment(sel);
    if (!text || text.length > 200) { askFloat.hidden = true; return; }
    const node = sel.anchorNode && sel.anchorNode.parentElement;
    const bubble = node && node.closest(".bubble.teacher");
    if (!bubble || !bubble.dataset.msgId) { askFloat.hidden = true; return; }
    askSel = {fragment: text, msgId: bubble.dataset.msgId};
    const r = sel.getRangeAt(0).getBoundingClientRect();
    askFloat.style.left = Math.max(8, r.left) + "px";
    askFloat.style.top = (r.bottom + window.scrollY + 6) + "px";
    askFloat.hidden = false;
  });

  askFloat.onclick = () => {
    if (!askSel) return;
    askFloat.hidden = true;
    openAskPanel(askSel);
  };

  function openAskPanel(sel) {
    askPanel.hidden = false;
    document.getElementById("ask-fragment").textContent = "「" + sel.fragment + "」";
    askPanel.dataset.msgId = sel.msgId;
    askPanel.dataset.fragment = sel.fragment;
    document.getElementById("ask-input").focus();
  }
  document.getElementById("ask-close").onclick = () => askPanel.hidden = true;

  async function askTeacher(question) {
    const log = document.getElementById("ask-log");
    const qEl = h("div", "ask-q", "Q: " + question);
    const aEl = h("div", "ask-a dim", "thinking…");
    log.prepend(aEl); log.prepend(qEl);
    const d = await WS.api("/api/chat/ask_teacher", {
      msg_id: parseInt(askPanel.dataset.msgId), lang: LANG,
      fragment: askPanel.dataset.fragment, question});
    aEl.textContent = d.answer || "(no answer — try again)";
    aEl.classList.remove("dim");
  }
  document.querySelectorAll(".ask-quick").forEach(btn =>
    btn.onclick = () => askTeacher(btn.textContent));
  document.getElementById("ask-send").onclick = () => {
    const q = document.getElementById("ask-input").value.trim();
    if (q) { document.getElementById("ask-input").value = ""; askTeacher(q); }
  };
  document.getElementById("ask-input").addEventListener("keydown", (e) => {
    if (e.key === "Enter") document.getElementById("ask-send").click();
  });

  function showChips(chips) {
    chipsEl.innerHTML = "";
    if (!suggestionsOn || !chips || !chips.length) return;
    let lastTap = 0, lastChip = null;
    chips.forEach(c => {
      const el = h("button", "chip" + (c.stretch ? " stretch" : ""), c.text);
      if (c.gloss) el.append(h("span", "chip-gloss", c.gloss));
      el.onclick = () => {
        const now = Date.now();
        if (lastChip === el && now - lastTap < 450) { send(); return; }  // double-tap sends
        box.value = c.text; box.focus();
        lastChipText = c.text;
        lastTap = now; lastChip = el;
      };
      if (BASICS) {  // 🔊 on long-press (wing students can't read yet)
        let t = null;
        el.addEventListener("pointerdown", () => {
          t = setTimeout(() => WS.playAudio(c.text, LANG), 550);
        });
        ["pointerup", "pointerleave"].forEach(ev =>
          el.addEventListener(ev, () => clearTimeout(t)));
      }
      chipsEl.append(el);
    });
    scroll();
  }

  async function annotateTeacher(id, b, isRetry) {
    b.classList.add("annotating");
    const data = await WS.api(EP.annotate(id), {});
    b.classList.remove("annotating");
    if (data && data.envelope) {
      b.querySelector(".annotate-fail")?.remove();
      renderTeacher(b, {id, text: b.textContent, envelope: data.envelope});
      showChips(data.chips);
    } else if (!isRetry) {
      annotateTeacher(id, b, true);   // one silent auto-retry first
    } else {
      b.querySelector(".annotate-fail")?.remove();
      const fail = h("div", "annotate-fail");
      fail.append(h("span", "", "word-by-word breakdown failed "));
      const retry = h("button", "ws-btn", "↻ try again");
      retry.onclick = () => { fail.remove(); annotateTeacher(id, b); };
      fail.append(retry);
      b.append(fail);
    }
  }

  async function loadHistory() {
    const data = await WS.api(`/api/chat/history?chat=${CHAT}&lang=${LANG}`);
    log.innerHTML = "";
    let lastTeacher = null;
    (data.messages || []).forEach(m => {
      const b = bubble(m.role, m.id);
      if (m.role === "teacher") { renderTeacher(b, m); lastTeacher = m; }
      else renderStudent(b, m);
      if (m.needs_annotate) annotateTeacher(m.id, b);   // punch #5 repair
    });
    if (lastTeacher) showChips(lastTeacher.chips);
    if (!data.messages || !data.messages.length) teacherTurn(); // teacher speaks first
  }

  function teacherTurn() {
    if (streaming) return;
    streaming = true;
    chipsEl.innerHTML = "";
    const b = bubble("teacher");
    b.classList.add("annotating");
    const body = h("div"); b.append(body);
    const es = new EventSource(EP.stream);
    es.onmessage = (e) => {
      const d = JSON.parse(e.data);
      if (d.delta) { body.textContent += d.delta; scroll(); }
      else if (d.saved) {
        es.close(); streaming = false;
        b.dataset.msgId = d.saved;
        const spk = h("button", "spk", "🔊");
        spk.onclick = () => WS.playAudio(body.textContent, LANG);
        b.append(spk);
        if (autoRead) WS.playAudio(body.textContent, LANG);
        annotateTeacher(d.saved, b);
        pollPencils();
      } else if (d.error) {
        es.close(); streaming = false;
        b.classList.remove("annotating");
        body.textContent = d.error === "cap"
          ? "Spending cap reached — conversations pause; everything already made stays open."
          : "The teacher can't reach his brain right now. Reading and drills still work — your words are all here.";
      }
    };
    es.onerror = () => { es.close(); streaming = false; b.classList.remove("annotating"); };
  }

  async function pollPencils() {
    // every student message earns its rewrite card after retro-annotation
    const bubbles = [...log.querySelectorAll(".bubble.student")].slice(-3);
    for (const b of bubbles) {
      if (!b.dataset.msgId || b.querySelector(".pencil-card")) continue;
      for (let i = 0; i < 24; i++) {
        await new Promise(r => setTimeout(r, 2500));
        const m = await WS.api(`/api/chat/message/${b.dataset.msgId}`);
        if (m && m.pencil) { renderStudent(b, m); break; }
        if (m && m.annotated) break;
      }
    }
  }

  async function send() {
    const text = box.value.trim();
    if (!text || streaming) return;
    box.value = "";
    chipsEl.innerHTML = "";
    const res = await WS.api(EP.send, {text, chat: CHAT, lang: LANG,
      from_chip: BASICS && text === lastChipText});
    lastChipText = null;
    const b = bubble("student", res.student_msg_id);
    renderStudent(b, {id: res.student_msg_id, text});
    teacherTurn();
  }

  document.getElementById("send").onclick = send;
  box.addEventListener("keydown", (e) => { if (e.key === "Enter") send(); });

  // auto-read toggle in the topbar
  const arBtn = document.getElementById("autoread-btn");
  function paintAr() {
    arBtn.textContent = "🔊 auto-read: " + (autoRead ? "on" : "off");
    arBtn.classList.toggle("on", autoRead);
  }
  arBtn.onclick = () => {
    autoRead = !autoRead;
    localStorage.setItem(AR_KEY, autoRead ? "1" : "0");
    paintAr();
  };
  paintAr();

  // menu
  const menu = document.getElementById("menu-panel");
  document.getElementById("menu-btn").onclick = () => menu.hidden = !menu.hidden;
  document.getElementById("toggle-sugg").onclick = (e) => {
    suggestionsOn = !suggestionsOn;
    e.target.textContent = "Suggestions: " + (suggestionsOn ? "on" : "off");
    if (!suggestionsOn) chipsEl.innerHTML = "";
  };
  document.getElementById("btn-cefr").onclick = async () => {
    menu.hidden = true;
    const boxEl = document.getElementById("modal-box");
    boxEl.innerHTML = "<em>reviewing your recent conversation…</em>";
    document.getElementById("modal").hidden = false;
    const data = await WS.api(`/api/chat/cefr?lang=${LANG}&chat=${CHAT}`);
    boxEl.innerHTML = "";
    (data.skills || []).forEach(sk => {
      boxEl.append(h("h3", "", `Where your ${sk.skill} stands: ${sk.level}`));
      (sk.evidence || []).forEach(ev => boxEl.append(h("div", "small dim", "“" + ev + "”")));
      boxEl.append(h("div", "", "Next: " + (sk.next_step || "")));
    });
    if (data.note) boxEl.append(h("div", "dim", data.note));
    const close = h("button", "btn small", "close");
    close.onclick = () => document.getElementById("modal").hidden = true;
    boxEl.append(close);
  };
  document.getElementById("btn-memories").onclick = async () => {
    menu.hidden = true;
    const boxEl = document.getElementById("modal-box");
    const data = await WS.api(`/api/chat/memories?lang=${LANG}`);
    boxEl.innerHTML = "";
    boxEl.append(h("h3", "", "What your teacher knows about you"));
    (data.memories || []).forEach(m => {
      const row = h("div", "small");
      row.append(h("span", "dim", `[${m.kind}] `));
      row.append(h("span", "", m.text + " "));
      const del = h("a", "ws-why", "forget this");
      del.href = "#";
      del.onclick = async (e) => { e.preventDefault();
        await WS.api("/api/chat/memories/edit", {id: m.id, delete: true});
        row.remove(); };
      row.append(del);
      boxEl.append(row);
    });
    if (!(data.memories || []).length) boxEl.append(h("div", "dim", "Nothing yet — it fills as you talk."));
    const close = h("button", "btn small", "close");
    close.onclick = () => document.getElementById("modal").hidden = true;
    boxEl.append(close);
    document.getElementById("modal").hidden = false;
  };
  document.getElementById("btn-recap").onclick = async () => {
    menu.hidden = true;
    await WS.api("/api/chat/close", {chat: CHAT, lang: LANG});
    const boxEl = document.getElementById("modal-box");
    boxEl.innerHTML = "";
    boxEl.append(h("h3", "", "This conversation, kept:"));
    const pencils = [...log.querySelectorAll(".bubble.student")].filter(b => b.querySelector(".pencil"));
    boxEl.append(h("div", "", `✎ collected: ${pencils.length} · the dossier has been updated.`));
    const close = h("button", "btn small", "close");
    close.onclick = () => document.getElementById("modal").hidden = true;
    boxEl.append(close);
    document.getElementById("modal").hidden = false;
  };

  window.addEventListener("beforeunload", () => {
    navigator.sendBeacon && navigator.sendBeacon("/api/chat/close",
      new Blob([JSON.stringify({chat: CHAT, lang: LANG})], {type: "application/json"}));
  });

  loadHistory();
})();
