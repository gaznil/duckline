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

  // a field of the wrong type is a problem to report, never a broken page
  const isObj = v => v !== null && typeof v === "object" && !Array.isArray(v);
  function list(owner, key, name) {
    if (!(key in owner)) return [];
    if (Array.isArray(owner[key])) return owner[key];
    problems.push(name + " must be a list.");
    return [];
  }

  const shots = list(S, "shots", "shots").map((raw, i, all) => {
    const n = "shot " + (i + 1);
    if (!isObj(raw)) problems.push(n + " is not a shot.");
    const shot = Object.assign({ pan: 0 }, raw);
    if (!(isNum(shot.a) && isNum(shot.b) && shot.b > shot.a)) {
      problems.push(n + ": a and b must be seconds, with b after a.");
      shot.a = isNum(shot.a) ? shot.a : (i && all[i - 1] && isNum(all[i - 1].b) ? all[i - 1].b : 0);
      shot.b = shot.a + 1;
    }
    const len = shot.b - shot.a;
    const given = list(shot, "cards", n + ": cards");
    shot.cards = given.map((c, j) => {
      const who = n + " card " + (j + 1);
      if (!isObj(c)) { problems.push(who + " is not a card."); return null; }
      const card = Object.assign({ at: 0, y: 520 }, c);
      card.rows = list(card, "rows", who + ": rows").filter(r => {
        if (!Array.isArray(r)) problems.push(who + ': rows must be [["key", "value"], ...].');
        return Array.isArray(r);
      });
      if (!(isNum(card.at) && card.at >= 0 && card.at < len))
        problems.push(`${who}: at ${card.at} s is not inside the shot (${sec(len)} long); at counts from the shot's start.`);
      else if (card.out != null && !(isNum(card.out) && card.out > card.at))
        problems.push(`${who}: out ${card.out} s is not after at (${sec(card.at)}); out counts from the shot's start too.`);
      // a card that would leave right at the end of its shot stays on until the next card is in,
      // unless a card of its own shot takes its place
      const late = i < all.length - 1 && card.out >= len - L.stretchS - EPS
        && !given.some(o => o !== c && isObj(o) && o.at >= card.out - L.stretchS);
      card.end = isNum(card.out) && !late ? card.out : null;
      card.who = who;
      return card;
    }).filter(Boolean);
    // the first card of a shot is its lead: it arrives solid, and the old cards hold until it does
    shot.lead = shot.cards.reduce((best, c) => (!best || c.at < best.at ? c : best), null);
    return shot;
  });

  // the earlier shot whose cards are still there at the start of shot i (-1: none)
  function heldFrom(i) {
    for (let j = i - 1; j >= 0; j--)
      if (shots[j].cards.length) return shots[j].cards.some(c => c.end === null) ? j : -1;
    return -1;
  }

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
    });
    const end = shots[shots.length - 1].b;
    if (!isNum(S.duration)) problems.push("duration (the voice length in seconds) is missing.");
    else if (Math.abs(end - S.duration) > 0.05)
      problems.push(`the shots end at ${sec(end)} but duration is ${sec(S.duration)}: the last shot must end at duration.`);
  }
  checkTimeline();

  const phrases = [], phraseNo = [];
  list(S, "phrases", "phrases").forEach((p, i) => {
    if (!Array.isArray(p) || !p.length) problems.push(`phrase ${i + 1} is empty.`);
    else if (!p.every(w => w && w.w != null && isNum(w.s) && isNum(w.e)))
      problems.push(`phrase ${i + 1}: every word needs w, s and e.`);
    else { phrases.push(p); phraseNo.push(i + 1); }
  });

  // a picture with no card and no caption for more than a moment (the dots alone read as black)
  function checkScreen() {
    if (!shots.length) return;
    const on = [];                                           // [from, to] with a card or a caption, video seconds
    shots.forEach((shot, i) => {
      shot.cards.forEach(c => on.push([shot.a + c.at, c.end === null ? shot.b : shot.a + c.end]));
      if (heldFrom(i) >= 0) on.push([shot.a, shot.lead ? Math.min(shot.a + shot.lead.at, shot.b) : shot.b]);
    });
    phrases.forEach((p, k) => {                              // the same rule as core.activePhrase
      const said = p[p.length - 1].e, next = k + 1 < phrases.length ? phrases[k + 1][0].s : Infinity;
      on.push([k ? p[0].s : 0, next - said > L.hideGapS ? said + L.holdAfterS : next]);
    });
    const end = isNum(S.duration) ? S.duration : shots[shots.length - 1].b;
    let reach = 0;
    on.filter(x => isNum(x[0]) && x[1] > x[0]).sort((a, b) => a[0] - b[0]).concat([[end, end]]).forEach(([from, to]) => {
      if (Math.min(from, end) - reach > L.stretchS + EPS)
        problems.push(`nothing on screen from ${sec(reach)} to ${sec(Math.min(from, end))}: no card and no caption.`);
      reach = Math.max(reach, to);
    });
  }
  checkScreen();

  // ---------- build ----------
  // text from SCENES is only ever set as text, never parsed as HTML ("a < b", "<3", "Q&A")
  function node(tag, cls, text) {
    const n = document.createElement(tag);
    n.className = cls; if (text != null) n.textContent = text;
    return n;
  }
  // right to left when most of the letters are of such a script, whatever the first word is
  const RTL = /[\p{Script=Arabic}\p{Script=Hebrew}\p{Script=Syriac}\p{Script=Thaana}\p{Script=Nko}\p{Script=Adlam}]/u;
  function facing(n, text) {
    const letters = String(text).match(/\p{L}/gu) || [];
    n.dir = letters.filter(c => RTL.test(c)).length * 2 > letters.length ? "rtl" : "ltr";
    return n;
  }
  const cards = [];
  shots.forEach((shot, i) => shot.cards.forEach(c => {
    const el = node("div", "card");
    el.dataset.probe = "card-" + i + "-" + cards.length; el.dataset.probeKind = "card";
    el.appendChild(facing(node("div", "label", c.label), c.label));
    el.appendChild(facing(node("div", "title", c.title), c.title));
    c.rows.forEach(r => {
      const row = el.appendChild(facing(node("div", "row"), r.join(" ")));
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
    facing(cap, k < 0 ? "" : phrases[k].map(w => w.w).join(" "));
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
      // until this shot's lead is in, the cards of the last shot that had any stay: no empty frame at a cut
      const held = shot.lead && t + EPS >= shot.a + shot.lead.at ? -1 : heldFrom(now);
      // ... and they stay where the shot before left them (it may have had no cards of its own)
      const cam = held < 0 || !shot.lead ? C.camera(t, shot) : C.camera(shots[now - 1].b, shots[now - 1]);
      stage.style.transform = `translate(${cam.x}px, ${cam.y}px) scale(${cam.s})`;
      cards.forEach(({ el, c, i }) => {
        let u = 0, rise = 1;
        if (i === now && t + EPS >= shot.a + c.at) {
          const start = shot.a + c.at, lead = c === shot.lead;
          u = lead ? 1 : C.enter(t, start);
          rise = lead && now === 0 ? 1 : C.enter(t, start);
          if (c.end !== null) u *= C.exit(t, shot.a + c.end);
        } else if (i === held && c.end === null) u = 1;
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
