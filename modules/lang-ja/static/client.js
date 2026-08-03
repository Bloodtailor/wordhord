/* Japanese's own client code: the popover's Kanji Genesis view.

   `client.js` is a convention, not a declaration — every installed module's
   `static/client.js` is loaded on every page, after core's, by base.html.
   That is what lets a module add to a shared surface without core carrying
   a line about it: this file used to be 150 lines inside
   `app/web/static/word_services.js`, wired to a `sec.id !== "kanji"` test.

   Delete `modules/lang-ja/` and the script is not served, the section is
   never registered, and the server's `popover_sections` hook stops offering
   it anyway. Three independent reasons for the same nothing. */
"use strict";
const Genesis = (() => {
  const h = WS.h;
  const api = WS.api;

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

  const L = (opts) =>
    (opts && opts.lang) || document.documentElement.dataset.tl || "";

  /* The kanji view: keeps the popover header (word/reading/🔊), swaps
     everything under it for the per-character Genesis breakdown — readings,
     meanings, learn, take-apart, and the combination card. */
  async function kanjiView(pop, tok, opts) {
    if (!pop) return;
    WS.clearPopoverBody(pop);
    const wait = h("div", "dim small", "taking the kanji apart…");
    pop.append(wait);
    const d = await api("/api/kanji/breakdown",
      {lexeme_id: tok.lexeme_id, lang: L(opts)});
    if (!pop.isConnected) return;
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

  WS.registerSection("kanji", kanjiView);
  return {componentRow, kanjiView};
})();
