/* sos-select example scenes (copy to scenes.js and edit). MIT License (see repo LICENSE).
   The body after "window.SCENES =" must stay strict JSON: the pipeline reads it to measure the pace. */
window.SCENES = {
  "duration": 9,
  "shots": [
    {"a": 0, "b": 3, "pan": -30, "cards": [{"at": 0.1, "y": 520, "label": "01 / READ", "title": "Ask a PDF anything", "rows": [["pages", "300"], ["cost", "free tier"]]}]},
    {"a": 3, "b": 6, "pan": 30, "cards": [{"at": 0.1, "y": 520, "label": "02 / SUMMARISE", "title": "One-page summary in seconds", "rows": [["formats", "pdf, docx"]]}]},
    {"a": 6, "b": 9, "pan": 0, "cards": [{"at": 0.1, "y": 520, "label": "03 / CITE", "title": "Answers point to the page", "rows": [["sources", "inline"]]}]}
  ],
  "phrases": [
    [{"w": "3", "s": 0.2, "e": 0.4}, {"w": "free", "s": 0.4, "e": 0.7, "box": 2}, {"w": "tools", "s": 0.7, "e": 1.0}],
    [{"w": "that", "s": 1.1, "e": 1.3}, {"w": "read", "s": 1.3, "e": 1.6}, {"w": "PDFs", "s": 1.6, "e": 2.0}],
    [{"w": "for", "s": 2.0, "e": 2.2}, {"w": "you.", "s": 2.2, "e": 2.6}]
  ]
};
