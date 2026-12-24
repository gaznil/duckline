/* sos-select public preset - DOM engine. MIT License (see repo LICENSE).
   Seekable for HyperFrames (hf-seek), ?t=SECONDS for stills, ?label=TEXT tags a still, ?probe=1 writes the probe
   list (pipeline/specs/probe.md) into <pre id="probe">. */
(function () {
  const C = window.SELCORE, L = C.LOOK;
  const S = window.SCENES;                    // {duration, shots:[{a,b,pan,cards:[{at,out,y,label,title,rows}]}], phrases}
  const root = document.getElementById("root"), stage = document.getElementById("stage");
  const cap = document.getElementById("caption");
  const cards = [];
  // text from SCENES is only ever set as text, never parsed as HTML ("a < b", "<3", "Q&A")
  function node(tag, cls, text) {
    const n = document.createElement(tag);
    n.className = cls; if (text != null) n.textContent = text;
    return n;
  }
  S.shots.forEach((shot, i) => shot.cards.forEach(c => {
    const el = document.createElement("div");
    el.className = "card"; el.dataset.probe = "card-" + i + "-" + cards.length; el.dataset.probeKind = "card";
    el.style.top = c.y + "px";
    el.appendChild(node("div", "label", c.label));
    el.appendChild(node("div", "title", c.title));
    (c.rows || []).forEach(r => {
      const row = el.appendChild(node("div", "row"));
      row.appendChild(node("span", "", r[0])); row.appendChild(node("span", "", r[1]));
    });
    stage.appendChild(el); cards.push({ el, c, shot });
  }));

  let shownPhrase = -2, lastT = 0;
  const basePx = parseFloat(getComputedStyle(cap).fontSize);
  // never more than two lines: a long caption in a wide script shrinks instead of leaving the safe box
  function showPhrase(k) {
    cap.replaceChildren(...(k < 0 ? [] : S.phrases[k].map(w => node("span", "w", w.w))));
    cap.style.fontSize = "";
    for (let px = basePx - 4; cap.offsetHeight > L.captionMaxH && px >= L.captionMinPx; px -= 4)
      cap.style.fontSize = px + "px";
    shownPhrase = k;
  }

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
    const k = C.activePhrase(S.phrases, t);
    if (k !== shownPhrase) showPhrase(k);
    if (k < 0) { cap.removeAttribute("style"); return; }
    const p = S.phrases[k], st = C.wordStates(p, t), spans = cap.querySelectorAll(".w");
    cap.querySelectorAll(".hl").forEach(x => x.remove());
    spans.forEach((s, j) => { s.className = "w " + st[j]; });
    const fade = C.seg(t, p[0].s, p[0].s + 4 / L.fps);
    cap.style.opacity = fade; cap.style.transform = `translateY(${(1 - fade) * 18}px)`;
    const h = C.highlight(p, t);
    if (h.on) addBox(spans, h);
  }

  // every frame is a function of t: cards hold to the end of the last shot (a still at t = duration is not empty)
  function renderAt(t) {
    lastT = t;
    const shot = S.shots.find(s => t >= s.a && t < s.b) || S.shots[S.shots.length - 1];
    const cam = C.camera(t, shot);
    stage.style.transform = `translate(${cam.x}px, ${cam.y}px) scale(${cam.s})`;
    cards.forEach(({ el, c, shot: sh }) => {
      const vis = sh === shot && t >= sh.a + c.at;
      const u = vis ? C.enter(t, sh.a + c.at) * (c.out != null ? C.exit(t, sh.a + c.out) : 1) : 0;
      el.style.opacity = u; el.style.transform = `translateY(${(1 - u) * 40}px)`;
    });
    renderCaption(t);
  }

  window.__renderAt = renderAt;
  window.addEventListener("hf-seek", e => { renderAt(e.detail.time); });
  const q = new URLSearchParams(location.search);
  renderAt(q.has("t") ? parseFloat(q.get("t")) : 0);
  if (q.has("label")) {
    const tag = document.createElement("div");
    tag.id = "still-label"; tag.textContent = q.get("label"); root.appendChild(tag);
  }
  if (q.get("probe") === "1") window.SELPROBE();
  // words measured before the font files arrived would be boxed wrongly: lay the same frame out again
  document.fonts.ready.then(() => {
    shownPhrase = -2; renderAt(lastT);
    if (q.get("probe") === "1") window.SELPROBE();
  });
})();
