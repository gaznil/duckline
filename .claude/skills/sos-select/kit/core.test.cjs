// node --test .claude/skills/sos-select/kit/core.test.cjs   (MIT; runs in CI when Node is installed)
const test = require("node:test");
const assert = require("node:assert");
const C = require("./assets/core.js");

const P = (...ws) => ws.map(([w, s, e, box]) => ({ w, s, e, ...(box ? { box } : {}) }));

test("enter is eased, ends at 1, never overshoots", () => {
  assert.strictEqual(C.enter(0.9, 1), 0);
  assert.strictEqual(C.enter(1 + 7 / 30, 1), 1);
  for (let f = 0; f <= 10; f++) assert.ok(C.enter(1 + f / 30, 1) <= 1);
});

test("active phrase hides after a long gap", () => {
  const ps = [P(["a", 0, 0.4]), P(["b", 3, 3.4])];
  assert.strictEqual(C.activePhrase(ps, 0.2), 0);
  assert.strictEqual(C.activePhrase(ps, 1.5), -1);
  assert.strictEqual(C.activePhrase(ps, 3.1), 1);
});

test("word states are karaoke", () => {
  assert.deepStrictEqual(C.wordStates(P(["a", 0, 1], ["b", 1, 2], ["c", 2, 3]), 1.5), ["past", "now", "future"]);
});

test("highlight wipes after its word starts", () => {
  const p = P(["free", 1, 1.3, 2], ["tools", 1.3, 1.6]);
  assert.strictEqual(C.highlight(p, 0.9).on, false);
  const h = C.highlight(p, 1 + 6 / 30);
  assert.deepStrictEqual([h.on, h.from, h.to, h.wipe], [true, 0, 1, 1]);
});

test("camera never rolls and pans at most 40 px", () => {
  const c = C.camera(10, { a: 0, b: 4, pan: 300 });
  assert.deepStrictEqual(c, { s: 1.05, x: 40, y: 0 });
});

test("the first phrase waits on screen before it is spoken", () => {
  const ps = [P(["a", 2, 2.4])];
  assert.strictEqual(C.activePhrase(ps, 0), 0);
  assert.strictEqual(C.activePhrase([], 0), -1);
});

test("the dots drift slowly and wrap at their own spacing", () => {
  assert.strictEqual(C.drift(0), 0);
  assert.strictEqual(C.drift(1), -C.LOOK.driftPxPerS);
  for (let t = 0; t < 30; t += 0.7) assert.ok(C.drift(t) <= 0 && C.drift(t) > -48);
});
