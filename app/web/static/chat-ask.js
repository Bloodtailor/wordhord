/* The 🎓 ask-panel — highlight any part of a teacher message to ask about
   it on the side (never entering the transcript), learn the highlight as a
   phrase card, or describe a custom flashcard. Its own file at the
   500-line ceiling (rule 3): the side panel is a separate concept from the
   conversation — chat.js renders turns; this captures questions about
   them. Loaded by chat.html after chat.js. */
"use strict";
(() => {
  const col = document.querySelector(".chat-col");
  const LANG = col.dataset.lang || document.documentElement.dataset.tl || "";
  const h = (tag, cls, text) => { const el = document.createElement(tag);
    if (cls) el.className = cls; if (text != null) el.textContent = text;
    return el; };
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
})();
