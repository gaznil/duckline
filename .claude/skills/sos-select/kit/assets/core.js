/* sos-select public preset - core timing (pure functions, no DOM). MIT License, see the repo LICENSE.
   Its own look and numbers (not measured from any creator's reel): calm eased entries, no overshoot, no roll. */
(function (root) {
  const LOOK = {
    fps: 30,
    enterFrames: 7,          // power3.out, no overshoot
    exitFrames: 6,           // power2.in
    wipeFrames: 6,           // highlight wipes left to right
    fillDelayFrames: 2,      // highlight fill after the wipe starts
    holdAfterS: 0.8,         // a phrase stays this long after its last word ...
    hideGapS: 1.2,           // ... when the next phrase is further away than this
    pushMax: 1.05,           // camera push over a whole shot (no roll)
    panMaxPx: 40,
    captionMaxH: 182,        // two lines; top ~1060 + this + 6 (highlight) = the safe box floor 1248
    captionMinPx: 32,        // a caption that has to shrink below this is reported to the maker ...
    captionFloorPx: 8,       // ... and still shrinks, to this, so it is never a third line
    captionFrom: 0.4,        // opacity a new phrase starts from
    stretchS: 0.25,          // longest moment with no card and no caption; a card this close to its shot's end stays
    driftPxPerS: 8,          // the dots rise slowly, so a long quiet shot is never a frozen picture
    dotGapPx: 48,            // the dot spacing in select.css
    cardTop: 300,            // cards live between these two, above the caption
    cardBottom: 950,
    cardMaxH: 650,           // a taller card shrinks its text, then is reported
  };
  const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
  const E = {
    lin: u => u,
    p2in: u => u * u,
    p3out: u => 1 - Math.pow(1 - u, 3),
    sineIO: u => -(Math.cos(Math.PI * u) - 1) / 2,
  };
  const seg = (t, a, b, e = E.lin) => (b <= a ? (t >= b ? 1 : 0) : e(clamp((t - a) / (b - a))));
  const enter = (t, at) => seg(t, at, at + LOOK.enterFrames / LOOK.fps, E.p3out);
  const exit = (t, at) => 1 - seg(t, at, at + LOOK.exitFrames / LOOK.fps, E.p2in);

  function activePhrase(phrases, t) {
    let act = phrases.length ? 0 : -1;       // the first phrase waits on screen until it is spoken
    for (let i = 0; i < phrases.length; i++) if (phrases[i][0].s <= t) act = i;
    if (act < 0) return -1;
    const p = phrases[act], end = p[p.length - 1].e;
    const next = phrases[act + 1] ? phrases[act + 1][0].s : Infinity;
    return next - end > LOOK.hideGapS && t > end + LOOK.holdAfterS ? -1 : act;
  }

  // karaoke: the whole phrase is on screen; each word is future / now / past
  function wordStates(phrase, t) {
    let now = -1;
    phrase.forEach((w, k) => { if (w.s <= t) now = k; });
    return phrase.map((w, k) => (k < now ? "past" : k === now ? "now" : "future"));
  }

  function highlight(phrase, t) {
    const k = phrase.findIndex(w => w.box);
    if (k < 0 || t < phrase[k].s) return { on: false, wipe: 0, fill: 0, from: k, to: k };
    const at = phrase[k].s, f = 1 / LOOK.fps;
    return { on: true, from: k, to: Math.min(k + phrase[k].box, phrase.length) - 1,
             wipe: seg(t, at, at + LOOK.wipeFrames * f, E.sineIO),
             fill: seg(t, at + LOOK.fillDelayFrames * f, at + (LOOK.fillDelayFrames + LOOK.wipeFrames) * f, E.lin) };
  }

  // shot = {a, b, pan}: slow push 1 -> pushMax and a pan of at most panMaxPx across the shot
  function camera(t, shot) {
    const u = seg(t, shot.a, shot.b, E.sineIO);
    const pan = clamp(shot.pan || 0, -LOOK.panMaxPx, LOOK.panMaxPx);
    return { s: 1 + (LOOK.pushMax - 1) * u, x: pan * u, y: 0 };
  }

  const drift = t => 0 - ((t * LOOK.driftPxPerS) % LOOK.dotGapPx);

  const api = { LOOK, E, clamp, seg, enter, exit, activePhrase, wordStates, highlight, camera, drift };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.SELCORE = api;
})(typeof window !== "undefined" ? window : this);
