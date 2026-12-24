/* sos-select public preset - DOM engine. MIT License (see repo LICENSE).
   Seekable for HyperFrames (hf-seek), ?t=SECONDS for stills, ?label=TEXT tags a still, ?probe=1 writes the probe
   list, or {"error": ...} when scenes.js has problems (pipeline/specs/probe.md), into <pre id="probe">. */
(function () {
  const C = window.SELCORE, L = C.LOOK, EPS = 1e-6;
  const S = window.SCENES || {};              // the fields are described in SKILL.md
  const root = document.getElementById("root"), stage = document.getElementById("stage");
  const cap = document.getElementById("caption");

  // ---------- read the scenes: show what can be shown, collect what the maker must fix ----------
  const problems = [];
  const isNum = v => typeof v === "number" && isFinite(v);
  const sec = v => Math.round(v * 100) / 100 + " s";

  const shots = (Array.isArray(S.shots) ? S.shots : []).map((raw, i, all) => {
    const n = "shot " + (i + 1), shot = Object.assign({ pan: 0 }, raw);
    if (!(isNum(shot.a) && isNum(shot.b) && shot.b > shot.a)) {
      problems.push(n + ": a and b must be seconds, with b after a.");
      shot.a = isNum(shot.a) ? shot.a : (i && isNum(all[i - 1].b) ? all[i - 1].b : 0);
      shot.b = shot.a + 1;
    }
    shot.cards = (shot.cards || []).map((c, j) => {
      const card = Object.assign({ at: 0, y: 520, rows: [] }, c), who = n + " card " + (j + 1);
      const len = shot.b - shot.a;
      if (!(isNum(card.at) && card.at >= 0 && card.at < len))
        problems.push(`${who}: at ${card.at} s is not inside the shot (${sec(len)} long); at counts from the shot's start.`);
      else if (card.out != null && !(isNum(card.out) && card.out > card.at))
        problems.push(`${who}: out ${card.out} s is not after at (${sec(card.at)}); out counts from the shot's start too.`);
      card.who = who;
      return card;
    });
    // the first card of a shot is its lead: it arrives solid, and the old cards hold until it does
    shot.lead = shot.cards.reduce((best, c) => (!best || c.at < best.at ? c : best), null);
    return shot;
  });

  function checkTimeline() {
    if (!shots.length) return problems.push("there are no shots.");
    if (shots[0].a > 0.02) problems.push(`shot 1 starts at ${sec(shots[0].a)}: the shots must start at 0.`);
    if (!shots[0].cards.length) problems.push("the first shot needs a card: it is the first frame of the video.");
    else shots[0].lead.at = 0;                               // the first frame is never empty
    shots.forEach((shot, i) => {
      const prev = shots[i - 1];
      if (prev && shot.a - prev.b > 0.02)
        problems.push(`there is a gap between shot ${i} and shot ${i + 1} (${sec(prev.b)} to ${sec(shot.a)}): shots must touch.`);
      if (prev && prev.b - shot.a > 0.02)
        problems.push(`shots ${i} and ${i + 1} overlap (${sec(shot.a)} to ${sec(prev.b)}): shots must touch.`);
      if (!shot.cards.length) return;
      const len = shot.b - shot.a, cards = shot.cards.slice().sort((a, b) => a.at - b.at);
      const empty = (from, to) => {
        if (to - from > 0.25)
          problems.push(`shot ${i + 1}: no card from ${sec(from)} to ${sec(to)} of the shot (an empty picture).`);
      };
      let reach = cards[0].at;
      cards.forEach(c => { empty(reach, c.at); reach = Math.max(reach, c.out != null ? c.out : len); });
      empty(reach, len);
    });
    const end = shots[shots.length - 1].b;
    if (!isNum(S.duration)) problems.push("duration (the voice length in seconds) is missing.");
    else if (Math.abs(end - S.duration) > 0.05)
      problems.push(`the shots end at ${sec(end)} but duration is ${sec(S.duration)}: the last shot must end at duration.`);
  }
  checkTimeline();

  const phrases = [], phraseNo = [];
  (S.phrases || []).forEach((p, i) => {
    if (!Array.isArray(p) || !p.length) problems.push(`phrase ${i + 1} is empty.`);
    else if (!p.every(w => w && w.w != null && isNum(w.s) && isNum(w.e)))
      problems.push(`phrase ${i + 1}: every word needs w, s and e.`);
    else { phrases.push(p); phraseNo.push(i + 1); }
  });

  // ---------- build ----------
  // text from SCENES is only ever set as text, never parsed as HTML ("a < b", "<3", "Q&A")
  function node(tag, cls, text) {
    const n = document.createElement(tag);
    n.className = cls; if (text != null) n.textContent = text;
    return n;
  }
  const auto = n => { n.dir = "auto"; return n; };          // right-to-left text reads from the right
  const cards = [];
  shots.forEach((shot, i) => shot.cards.forEach(c => {
    const el = node("div", "card");
    el.dataset.probe = "card-" + i + "-" + cards.length; el.dataset.probeKind = "card";
    el.appendChild(auto(node("div", "label", c.label)));
    el.appendChild(auto(node("div", "title", c.title)));
    c.rows.forEach(r => {
      const row = el.appendChild(auto(node("div", "row")));
      row.appendChild(node("span", "", r[0])); row.appendChild(node("span", "", r[1]));
    });
    stage.appendChild(el); cards.push({ el, c, i });
  }));

  // ---------- layout: measured, so it is redone when the fonts arrive ----------
  let shownPhrase = -2, lastT = 0, layoutProblems = [];
  const basePx = parseFloat(getComputedStyle(cap).fontSize);

  function captionLines(px) {
    const tops = [];
    cap.querySelectorAll(".w").forEach(w => {
      const range = document.createRange();
      range.selectNodeContents(w);
      Array.from(range.getClientRects()).forEach(r => {
        if (!tops.some(y => Math.abs(y - r.top) < px / 2)) tops.push(r.top);
      });
    });
    return tops.length;
  }

  // never more than two lines: a long caption in a wide script shrinks instead of leaving the safe box.
  // Returns the font size, or 0 when even the smallest does not fit.
  function showPhrase(k) {
    cap.replaceChildren(...(k < 0 ? [] : phrases[k].map(w => node("span", "w", w.w))));
    cap.style.cssText = "";
    shownPhrase = k;
    let px = basePx;
    const tooBig = () => captionLines(px) > 2 || cap.offsetHeight > L.captionMaxH;
    while (tooBig() && px > L.captionFloorPx) { px -= 4; cap.style.fontSize = px + "px"; }
    return tooBig() ? 0 : px;
  }

  function layout() {
    layoutProblems = [];
    cards.forEach(({ el, c }) => {
      for (const k of [1, 0.9, 0.8, 0.7]) {                  // a tall card shrinks its text first
        el.style.setProperty("--k", k);
        if (el.offsetHeight <= L.cardMaxH) break;
      }
      const h = el.offsetHeight;
      if (h > L.cardMaxH)
        layoutProblems.push(`${c.who} is too tall (${h} px, the most is ${L.cardMaxH}): fewer rows or a shorter title.`);
      // the card stays above the caption whatever y says
      el.style.top = Math.max(L.cardTop, Math.min(isNum(c.y) ? c.y : L.cardTop, L.cardBottom - h)) + "px";
    });
    phrases.forEach((p, k) => {
      if (showPhrase(k) < L.captionMinPx)
        layoutProblems.push(`caption ${phraseNo[k]} is too long for two lines: split it into two phrases.`);
    });
    shownPhrase = -2;
  }

  // ---------- draw ----------
  // one box over words from..to; words that wrapped to a later line are left out
  function addBox(spans, h) {
    const a = spans[h.from];
    let left = a.offsetLeft, right = left + a.offsetWidth;
    for (let j = h.from + 1; j <= h.to; j++) {
      const s = spans[j];
      if (Math.abs(s.offsetTop - a.offsetTop) > a.offsetHeight / 2) break;
      left = Math.min(left, s.offsetLeft); right = Math.max(right, s.offsetLeft + s.offsetWidth);
    }
    const hl = node("span", "hl");
    hl.style.left = (left - a.offsetLeft - 14) + "px"; hl.style.width = (right - left + 28) + "px";
    hl.style.transform = `scaleX(${h.wipe})`; hl.style.opacity = 0.4 + 0.6 * h.fill;
    a.appendChild(hl);
  }

  function renderCaption(t) {
    const k = C.activePhrase(phrases, t);
    if (k !== shownPhrase) showPhrase(k);
    if (k < 0) return;
    const p = phrases[k], st = C.wordStates(p, t), spans = cap.querySelectorAll(".w");
    cap.querySelectorAll(".hl").forEach(x => x.remove());
    spans.forEach((s, j) => { s.className = "w " + st[j]; });
    // the first phrase is there from the start; later ones settle from above, never from nothing
    const fade = k === 0 ? 1 : C.seg(t, p[0].s, p[0].s + 4 / L.fps);
    cap.style.opacity = L.captionFrom + (1 - L.captionFrom) * fade;
    cap.style.transform = `translateY(${(fade - 1) * 18}px)`;
    const h = C.highlight(p, t);
    if (h.on) addBox(spans, h);
  }

  // every frame is a function of t
  function renderAt(t) {
    lastT = t;
    root.style.setProperty("--drift", C.drift(t) + "px");
    let now = 0;
    shots.forEach((s, i) => { if (s.a <= t + EPS) now = i; });
    const shot = shots[now];
    if (shot) {
      const cam = C.camera(t, shot);
      stage.style.transform = `translate(${cam.x}px, ${cam.y}px) scale(${cam.s})`;
      // until this shot's lead is in, the cards of the last shot that had any stay: no empty frame at a cut
      let held = -1;
      if (!shot.lead || t + EPS < shot.a + shot.lead.at)
        for (let i = now - 1; i >= 0 && held < 0; i--) if (shots[i].cards.length) held = i;
      cards.forEach(({ el, c, i }) => {
        let u = 0, rise = 1;
        if (i === now && t + EPS >= shot.a + c.at) {
          const start = shot.a + c.at, lead = c === shot.lead;
          u = lead ? 1 : C.enter(t, start);
          rise = lead && now === 0 ? 1 : C.enter(t, start);
          if (c.out != null) u *= C.exit(t, shot.a + c.out);
        } else if (i === held && c.out == null) u = 1;
        el.style.opacity = u; el.style.transform = `translateY(${(1 - rise) * 40}px)`;
      });
    }
    renderCaption(t);
  }

  // ---------- start ----------
  const q = new URLSearchParams(location.search);
  function probe() {
    if (q.get("probe") !== "1") return;
    const said = problems.concat(layoutProblems);
    if (said.length) document.getElementById("probe").textContent = JSON.stringify({ error: "assets/scenes.js: " + said.join(" ") });
    else window.SELPROBE();
  }
  window.__renderAt = renderAt;
  window.addEventListener("hf-seek", e => { renderAt(e.detail.time); });
  layout();
  renderAt(q.has("t") ? parseFloat(q.get("t")) : 0);
  if (q.has("label")) {
    const tag = document.createElement("div");
    tag.id = "still-label"; tag.textContent = q.get("label"); root.appendChild(tag);
  }
  probe();
  // what was measured before the font files arrived is wrong: lay the same frame out again
  document.fonts.ready.then(() => { layout(); renderAt(lastT); probe(); });
})();
