/* sos-select probe (pipeline/specs/probe.md). MIT License (see repo LICENSE).
   Writes [{id, kind, x, y, w, h, font_px}] of every visible, non-empty [data-probe] element into <pre id="probe">. */
window.SELPROBE = function () {
  const out = [];
  document.querySelectorAll("[data-probe]").forEach(el => {
    const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
    const visible = parseFloat(cs.opacity) > 0.01 && cs.display !== "none" && r.width > 0 && r.height > 0;
    if (!visible || !el.textContent.trim()) return;                 // empty or hidden: nothing to measure
    let font = 0;
    el.querySelectorAll("*").forEach(c => { font = Math.max(font, parseFloat(getComputedStyle(c).fontSize) || 0); });
    out.push({ id: el.dataset.probe, kind: el.dataset.probeKind || "text",
               x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height),
               font_px: Math.round(Math.max(font, parseFloat(cs.fontSize) || 0)) });
  });
  document.getElementById("probe").textContent = JSON.stringify(out);
};
