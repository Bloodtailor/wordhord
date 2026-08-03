/* The Reader's screen: shelf → chapter → pages, plus karaoke listen-along.
   Module-owned JS, served from /modules/reader/static/ and versioned by the
   same ?v= cache-buster as core static — WebView2 caches hard, and a module
   whose static sat outside the mtime scan would ship stale forever. */
(() => {
  const panel = document.getElementById('reader-panel');
  const LANG = panel.dataset.lang || document.documentElement.dataset.tl || "";
  const SENT_END = new Set(JSON.parse(panel.dataset.sentenceEnd));
  const h = (t, c, x) => { const e = document.createElement(t);
    if (c) e.className = c; if (x != null) e.textContent = x; return e; };
  const SOFT_BUDGET = 60, HARD_CAP = SOFT_BUDGET * 3;
  let env = null, pages = [], starts = [], page = 0, contentId = null,
      readInfo = null, lookups = 0;
  // karaoke state
  let kAudio = null, kSpans = null, kEls = null, kRaf = null, kOn = false;

  /* ------------------------------------------------------------- shelf -- */
  async function shelf() {
    stopKaraoke(true);
    document.getElementById('read-view').hidden = true;
    document.getElementById('shelf-view').hidden = false;
    const d = await WS.api(`/api/reader/shelf?lang=${LANG}`);

    const cbox = document.getElementById('continue-box');
    const clist = document.getElementById('continue-list');
    clist.innerHTML = '';
    const cont = d.continue_reading || [];
    cbox.hidden = !cont.length;
    cont.forEach(st => {
      const row = h('div');
      row.style.cssText = 'display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:7px 0';
      row.append(h('b', '', (st.kind === 'weaver' ? '🧶 ' : '') + st.title));
      if (st.chapter) row.append(h('span', 'dim small',
        st.chapter_count > 1 ? `${st.chapter_count} chapters` : 'chapter 1'));
      row.append(h('span', 'dim small', st.created));
      const open = h('button', 'btn small', '📖 keep reading');
      open.onclick = () => read(st.content_id);
      row.append(open);
      if (st.has_next && st.kind !== 'weaver') {
        const more = h('button', 'btn small', '✍ next chapter');
        more.onclick = () => continueStory(st.content_id, more);
        row.append(more);
      }
      clist.append(row);
    });

    const gbox = document.getElementById('genres');
    gbox.innerHTML = '';
    if (d.canon_failed) {
      const card = h('div', 'card');
      card.append(h('div', 'dim', 'the shelf did not come together — the library is still being stocked'));
      const retry = h('button', 'btn', 'try again');
      retry.onclick = async () => {
        retry.disabled = true; retry.textContent = 'stocking… (~30s)';
        await WS.api('/api/reader/canon/regenerate', {lang: LANG});
        shelf();
      };
      card.append(retry);
      gbox.append(card);
    }
    (d.genres || []).forEach(g => {
      const card = h('div', 'card');
      card.append(h('h3', '', `${g.name}（${g.name_en}）`));
      (g.works || []).forEach(w => {
        const row = h('div', '', '');
        row.style.margin = '8px 0';
        row.append(h('b', '', w.title));
        row.append(h('span', 'dim small', `（${w.reading}） ${w.hook} `));
        (w.versions || []).forEach(v => {
          const open = h('button', 'btn small',
            `read (${v.chapter_count > 1 ? v.chapter_count + ' ch · ' : ''}${v.created})`);
          open.onclick = () => read(v.content_id);
          row.append(open, h('span', '', ' '));
        });
        const make = h('button', 'btn small',
          (w.versions || []).length ? 'retell again' : 'write my version');
        make.onclick = () => retell(w, make);
        row.append(make);
        card.append(row);
      });
      const more = h('button', 'btn small', '✨ suggest more stories');
      more.onclick = async () => {
        more.disabled = true; more.textContent = 'asking…';
        const res = await WS.api('/api/reader/canon/more_works',
          {lang: LANG, genre_id: g.id});
        if (res && res.error) { more.disabled = false; more.textContent = res.error; return; }
        shelf();
      };
      card.append(more);
      gbox.append(card);
    });

    const tools = document.getElementById('shelf-tools');
    tools.innerHTML = '';
    if ((d.genres || []).length) {
      const addG = h('button', 'btn', '✨ suggest another genre');
      addG.onclick = async () => {
        addG.disabled = true; addG.textContent = 'asking…';
        const res = await WS.api('/api/reader/canon/more_genre', {lang: LANG});
        if (res && res.error) { addG.disabled = false; addG.textContent = res.error; return; }
        shelf();
      };
      tools.append(addG);
    }
  }

  /* -------------------------------------------------------- generation -- */
  const intensive = () => document.getElementById('intensive-mode').checked;

  async function retell(work, btn) {
    btn.disabled = true;
    btn.textContent = 'writing… (~1 min)';
    const job = await WS.api('/api/reader/retell', {work_id: work.id,
      title: work.title, original: !!work.original, intensive: intensive(),
      lang: LANG});
    poll(job.job, btn);
  }
  document.getElementById('make-original').onclick = async (e) => {
    const topic = document.getElementById('topic').value.trim();
    e.target.disabled = true;
    document.getElementById('gen-status').textContent = 'writing… (~1 min)';
    const job = await WS.api('/api/reader/retell', {original: true,
      topic, intensive: intensive(), lang: LANG});
    poll(job.job, e.target);
  };
  async function continueStory(cid, btn) {
    if (btn) { btn.disabled = true; btn.textContent = 'writing… (~1 min)'; }
    const job = await WS.api('/api/reader/continue', {content_id: cid, lang: LANG});
    if (job && job.error) {
      if (btn) { btn.disabled = false; btn.textContent = job.error; }
      return;
    }
    poll(job.job, btn);
  }
  async function poll(key, btn) {
    for (let i = 0; i < 60; i++) {
      await new Promise(r => setTimeout(r, 3000));
      const st = await WS.api(`/api/reader/job?key=${encodeURIComponent(key)}`);
      if (st.status === 'done') { read(st.content_id); if (btn) btn.disabled = false; return; }
      if (st.status === 'failed') {
        if (btn) { btn.disabled = false; btn.textContent = 'try again'; }
        document.getElementById('gen-status').textContent =
          'that one did not come together — try again';
        return;
      }
    }
  }

  /* -------------------------------------------- sentence-aware paging -- */
  function paginate(tokens) {
    const ps = [], ss = [];
    let cur = [], curStart = 0;
    tokens.forEach((t, i) => {
      cur.push(t);
      const last = (t.surface || '').slice(-1);
      const cut = i === tokens.length - 1 ||
        (cur.length >= SOFT_BUDGET && SENT_END.has(last)) ||
        cur.length >= HARD_CAP;   // safety valve: one giant run-on
      if (cut) { ps.push(cur); ss.push(curStart); curStart = i + 1; cur = []; }
    });
    if (cur.length) { ps.push(cur); ss.push(curStart); }
    return {ps, ss};
  }

  /* ----------------------------------------------------------- reading -- */
  let counterArmed = false;
  async function read(cid) {
    stopKaraoke(true);
    contentId = cid; lookups = 0;
    if (!counterArmed) {   // once — re-arming every page multiplied the count
      counterArmed = true;
      document.getElementById('page-text').addEventListener('click',
        () => lookups++, {capture: true});
    }
    const d = await WS.api(`/api/reader/read/${cid}?lang=${LANG}`);
    if (d.error) return;
    env = d.envelope; readInfo = d;
    document.getElementById('read-title').textContent =
      d.story_title || d.title || '';
    document.getElementById('chapter-info').textContent =
      d.chapter_count > 1 || d.chapter > 1 ? `ch. ${d.chapter}` : '';
    const {ps, ss} = paginate(env.tokens || []);
    pages = ps; starts = ss;
    page = Math.min(d.position || 0, pages.length - 1);
    document.getElementById('shelf-view').hidden = true;
    document.getElementById('read-view').hidden = false;
    document.getElementById('chapter-end').hidden = true;
    showPage();
  }

  function showPage() {
    const box = document.getElementById('page-text');
    WS.renderEnvelope(box, {tokens: pages[page]},
      {lang: LANG, activity: 'reader',
       contextRef: `content:${contentId}`,
       onQueue: () => {}});
    kEls = [...box.children];   // re-capture: renderEnvelope rebuilt the DOM
    document.getElementById('page-info').textContent =
      `page ${page + 1} / ${pages.length}`;
    WS.api('/api/reader/page_turn', {content_id: contentId, page, lang: LANG,
      lexeme_ids: pages[page].filter(t => t.lexeme_id && !t.function_word)
        .map(t => t.lexeme_id)});
  }
  document.getElementById('next-page').onclick = () => {
    pauseKaraoke();
    if (page < pages.length - 1) { page++; showPage(); }
    else chapterEnd();
  };
  document.getElementById('prev-page').onclick = () => {
    pauseKaraoke();
    if (page > 0) { page--; showPage(); }
  };
  document.getElementById('hear-page').onclick = () => {
    const text = pages[page].map(t => t.surface + (t.joiner || '')).join('');
    WS.playAudio(text.slice(0, 400), LANG);
  };

  function chapterEnd() {
    stopKaraoke();
    const endBox = document.getElementById('chapter-end');
    endBox.hidden = false;
    endBox.innerHTML = '';
    endBox.append(h('h3', '', 'chapter end'));
    const note = lookups <= 8
      ? `${lookups} lookups — right in the sweet spot`
      : 'this one ran hot — the next chapter will sit easier';
    endBox.append(h('div', 'dim', note));
    const acts = h('div', 'ws-acts');
    if (readInfo && readInfo.has_next && readInfo.is_latest_chapter) {
      const cont = h('button', 'btn primary', '✍ continue this story');
      cont.onclick = () => continueStory(contentId, cont);
      acts.append(cont);
    }
    const back = h('button', 'btn', '← the shelf');
    back.onclick = shelf;
    acts.append(back);
    endBox.append(acts);
  }

  /* ----------------------------------------------------------- karaoke -- */
  const kPlayBtn = document.getElementById('karaoke-play');
  const kToggle = document.getElementById('karaoke-toggle');

  function stopKaraoke(fullReset) {
    pauseKaraoke();
    if (kAudio) { kAudio.src = ''; }
    kAudio = null; kSpans = null; kOn = false;
    kPlayBtn.hidden = true;
    document.getElementById('karaoke-wait-label').hidden = true;
    document.getElementById('kmode').textContent = '';
    kToggle.textContent = '🎤 listen along';
    if (fullReset) kToggle.disabled = false;
  }
  function pauseKaraoke() {
    if (kAudio && !kAudio.paused) kAudio.pause();
    if (kRaf) { cancelAnimationFrame(kRaf); kRaf = null; }
    clearHighlights();
    kPlayBtn.textContent = '▶';
  }
  function clearHighlights() {
    (kEls || []).forEach(el => el.style.background = '');
  }
  function pageFirstSpanTime() {
    for (let i = starts[page]; i < starts[page] + pages[page].length; i++) {
      if (kSpans[i]) return kSpans[i].start;
    }
    return 0;
  }
  function pageLastSpanEnd() {
    let end = null;
    for (let i = starts[page]; i < starts[page] + pages[page].length; i++) {
      if (kSpans[i]) end = kSpans[i].end;
    }
    return end;
  }

  kToggle.onclick = async () => {
    if (kOn) { stopKaraoke(true); return; }
    kToggle.disabled = true;
    kToggle.textContent = 'preparing audio…';
    const d = await WS.api(`/api/reader/karaoke/prepare/${contentId}?lang=${LANG}`);
    kToggle.disabled = false;
    if (d.error) { kToggle.textContent = d.error;
      setTimeout(() => kToggle.textContent = '🎤 listen along', 2500); return; }
    kSpans = d.spans; kOn = true;
    kAudio = new Audio(d.audio);
    kToggle.textContent = '🎤 off';
    kPlayBtn.hidden = false;
    document.getElementById('karaoke-wait-label').hidden = false;
    document.getElementById('kmode').textContent =
      `sync: ${d.mode} (${Math.round(d.fitness * 100)}%)`;
  };

  kPlayBtn.onclick = async () => {
    if (!kAudio) return;
    if (!kAudio.paused) { pauseKaraoke(); return; }
    // resume from this page's first mapped token
    const t0 = pageFirstSpanTime();
    if (kAudio.currentTime < t0 || kAudio.currentTime > (pageLastSpanEnd() ?? 1e9))
      kAudio.currentTime = t0;
    // await: play() resolves only once playback truly starts — arming the
    // loop earlier finds paused===true and dies on its first frame
    try { await kAudio.play(); } catch (e) { return; }
    kPlayBtn.textContent = '⏸';
    const step = () => {
      if (!kAudio || kAudio.paused) return;
      const t = kAudio.currentTime;
      const auto = document.getElementById('karaoke-auto').checked;
      // page-end handling first: past the last mapped token on this page?
      const lastEnd = pageLastSpanEnd();
      const pageDone = lastEnd != null && t > lastEnd + 0.15;
      if (pageDone) {
        if (page < pages.length - 1) {
          if (auto) { page++; showPage(); }
          else { pauseKaraoke(); return; }
        } else { pauseKaraoke(); return; }  // chapter audio finished
      }
      const base = starts[page];
      pages[page].forEach((_, j) => {
        const sp = kSpans[base + j];
        const el = kEls[j];
        if (!el) return;
        const active = sp && t >= sp.start && t <= sp.end;
        el.style.background = active ? 'rgba(212,162,78,.35)' : '';
      });
    };
    // timeupdate (~4Hz) is the backbone — it keeps page-turning even when
    // the window is hidden/minimized, where rAF is suspended entirely;
    // the rAF loop just makes the highlight glide when visible.
    kAudio.ontimeupdate = step;
    const tick = () => {
      if (!kAudio || kAudio.paused) return;
      step();
      kRaf = requestAnimationFrame(tick);
    };
    kRaf = requestAnimationFrame(tick);
  };

  /* ------------------------------------------------------------- misc -- */
  document.getElementById('back-shelf').onclick = shelf;
  document.getElementById('drop-book').onclick = async () => {
    const d = await WS.api('/api/reader/drop', {content_id: contentId});
    alert(d.message);
    shelf();
  };
  shelf();
})();
