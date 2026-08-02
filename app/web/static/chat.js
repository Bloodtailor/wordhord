/* Chat — two-phase render: pass-1 text streams live (plain, shimmer),
   pass-2 lands → words clickable, furigana, chips, exposure credited.
   💡 chips insert-into-box; double-tap sends (ledger Chat #2). */
"use strict";
(() => {
  const col = document.querySelector(".chat-col");
  const CHAT = col.dataset.chat || "main";
  const BASICS = CHAT === "basics";
  const LANG = col.dataset.lang || document.documentElement.dataset.tl || "";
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
        onMine: (tok) => {                // ⛏ long-press / popover / pickaxe
          UI.SFX.play("mine");
          WS.closePopover();
          WS.api("/api/words/mine", {sentence: msg.text, word: tok.surface,
            lexeme_id: tok.lexeme_id, lang: LANG,
            context_ref: "chatmsg:" + msg.id});
          UI.toast("⛏ mined", `“${tok.surface}” — its sentence is becoming a flashcard`);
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
      // tokenized like teacher turns: every word clickable, furigana rules
      // apply; the 🔊 below still speaks the whole rewrite
      const rw = h("span", "pc-rewrite");
      WS.renderAnnotated(rw, msg.pencil.rewrite, {lang: LANG,
        activity: "pencil", contextRef: "chatmsg:" + msg.id});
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

  /* ---- highlight any part of a teacher message → ask about it,
          or learn the highlight as a phrase card ---- */
  const askPanel = document.getElementById("ask-panel");
  const askFloat = h("button", "ask-float", "🎓 ask about this");
  askFloat.hidden = true;
  document.body.append(askFloat);
  const phraseFloat = h("button", "ask-float phrase", "📇 learn this phrase");
  phraseFloat.hidden = true;
  document.body.append(phraseFloat);
  let askSel = null;   // {fragment, msgId}

  function selectionFragment(sel) {
    // selections over kanji drag the ruby furigana along (点差 → 点差てんさ);
    // clone the range and drop the <rt> readings before reading the text
    if (!sel || sel.isCollapsed || !sel.rangeCount) return "";
    const frag = sel.getRangeAt(0).cloneContents();
    frag.querySelectorAll && frag.querySelectorAll("rt").forEach(rt => rt.remove());
    return (frag.textContent || "").trim();
  }

  const hideFloats = () => { askFloat.hidden = true; phraseFloat.hidden = true; };

  document.addEventListener("selectionchange", () => {
    const sel = window.getSelection();
    const text = selectionFragment(sel);
    if (!text || text.length > 200) { hideFloats(); return; }
    const node = sel.anchorNode && sel.anchorNode.parentElement;
    const bubble = node && node.closest(".bubble.teacher");
    if (!bubble || !bubble.dataset.msgId) { hideFloats(); return; }
    askSel = {fragment: text, msgId: bubble.dataset.msgId};
    const r = sel.getRangeAt(0).getBoundingClientRect();
    askFloat.style.left = Math.max(8, r.left) + "px";
    askFloat.style.top = (r.bottom + window.scrollY + 6) + "px";
    askFloat.hidden = false;
    phraseFloat.style.left = Math.max(8, r.left + askFloat.offsetWidth + 6) + "px";
    phraseFloat.style.top = askFloat.style.top;
    phraseFloat.hidden = false;
  });

  askFloat.onclick = () => {
    if (!askSel) return;
    hideFloats();
    openAskPanel(askSel);
  };

  phraseFloat.onclick = () => {
    if (!askSel) return;
    hideFloats();
    const phrase = askSel.fragment;
    WS.api("/api/words/learn_phrase", {phrase, lang: LANG,
      context_ref: "chatmsg:" + askSel.msgId});
    UI.SFX.play("click");
    UI.toast("📇 phrase kept", `“${phrase}” is becoming a flashcard`);
    window.getSelection()?.removeAllRanges();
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
  /* ✎ describe-a-card: the panel's answers teach structures that are
     spans, not clickable words (まるで…みたいに) — this is their capture
     path into the flashcard queue */
  async function makeCustomCard() {
    const input = document.getElementById("ask-card-input");
    const request = input.value.trim();
    if (!request && !askPanel.dataset.fragment) return;
    input.value = "";
    const log = document.getElementById("ask-log");
    const aEl = h("div", "ask-a dim", "designing your card…");
    log.prepend(aEl);
    // the newest answer in the log is the note that taught them the thing
    const lastAnswer = log.querySelector(".ask-a:not(.dim)")?.textContent || "";
    const d = await WS.api("/api/words/custom_card", {
      lang: LANG, fragment: askPanel.dataset.fragment || "",
      request, teacher_note: lastAnswer.slice(0, 600),
      context_ref: "chatmsg:" + askPanel.dataset.msgId});
    if (!d || d.error || !d.front) {
      aEl.textContent = "couldn't make that card — try describing it differently";
      return;
    }
    aEl.classList.remove("dim");
    aEl.innerHTML = "";
    const card = h("div", "ask-card-preview");
    card.append(h("div", "ask-card-front", d.front));
    card.append(h("div", "ask-card-back", d.back));
    card.append(h("div", "small dim", d.duplicate
      ? "already in your flashcards"
      : "added to your flashcards ✓" +
        (d.grammar_id ? ` · grammar: ${d.grammar_id}` : "")));
    aEl.append(card);
    UI.SFX.play("click");
  }
  document.getElementById("ask-card-make").onclick = makeCustomCard;
  document.getElementById("ask-card-input").addEventListener("keydown", (e) => {
    if (e.key === "Enter") makeCustomCard();
  });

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
      // envelope.text is the message verbatim; b.textContent has UI glyphs
      renderTeacher(b, {id, text: data.envelope.text || b.textContent,
        envelope: data.envelope});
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

  /* ---- the pickaxe: drag it onto any word to mine that sentence ---- */
  const pick = document.getElementById("pickaxe");
  let pickTarget = null;
  pick.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    const ghost = h("div", "pick-ghost", "⛏");
    ghost.style.left = e.clientX + "px";
    ghost.style.top = e.clientY + "px";
    document.body.append(ghost);
    pick.classList.add("dragging");
    const over = (x, y) => {
      const el = document.elementFromPoint(x, y);
      return el && el.closest(".ws-tok");
    };
    const move = (ev) => {
      ghost.style.left = ev.clientX + "px";
      ghost.style.top = ev.clientY + "px";
      const t = over(ev.clientX, ev.clientY);
      if (t !== pickTarget) {
        pickTarget?.classList.remove("pick-target");
        pickTarget = (t && t._wsMine) ? t : null;
        pickTarget?.classList.add("pick-target");
      }
    };
    const up = (ev) => {
      window.removeEventListener("pointermove", move);
      ghost.remove();
      pick.classList.remove("dragging");
      pickTarget?.classList.remove("pick-target");
      pickTarget = null;
      const t = over(ev.clientX, ev.clientY);
      if (t && t._wsMine) t._wsMine();   // strike! (sound rides onMine)
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up, {once: true});
  });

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
    const doc = h("div", "small");
    doc.style.whiteSpace = "pre-line";
    doc.textContent = data.facts || "Nothing yet — it fills as you talk.";
    boxEl.append(doc);
    const edit = h("a", "ws-why", "edit in the Atlas → About you");
    edit.href = "/atlas";
    boxEl.append(h("div"), edit);
    const close = h("button", "btn small", "close");
    close.onclick = () => document.getElementById("modal").hidden = true;
    boxEl.append(h("div"), close);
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
