/* sos-select example scenes (copy to scenes.js and edit). MIT License (see repo LICENSE).
   The body after "window.SCENES =" must stay strict JSON: the pipeline reads it to measure the pace.
   The fields are described in SKILL.md; a card's "at" and "out" count from its shot's start. */
window.SCENES = {
  "duration": 9,
  "shots": [
    {"a": 0, "b": 3, "pan": -30, "cards": [{"at": 0, "y": 520, "label": "01 / READ", "title": "Ask a PDF anything", "rows": [["pages", "300"], ["cost", "free tier"]]}]},
    {"a": 3, "b": 6, "pan": 30, "cards": [{"at": 0, "y": 520, "label": "02 / SUMMARISE", "title": "One-page summary in seconds", "rows": [["formats", "pdf, docx"]]}]},
    {"a": 6, "b": 9, "pan": 0, "cards": [{"at": 0, "y": 520, "label": "03 / CITE", "title": "Answers point to the page", "rows": [["sources", "inline"]]}]}
  ],
  "phrases": [
    [{"w": "3", "s": 0.2, "e": 0.4}, {"w": "free", "s": 0.4, "e": 0.7, "box": 2}, {"w": "tools", "s": 0.7, "e": 1.0}],
    [{"w": "that", "s": 1.1, "e": 1.3}, {"w": "read", "s": 1.3, "e": 1.6}, {"w": "PDFs", "s": 1.6, "e": 2.0}],
    [{"w": "for", "s": 2.0, "e": 2.2}, {"w": "you.", "s": 2.2, "e": 2.6}],
    [{"w": "Ask", "s": 3.0, "e": 3.3, "box": 1}, {"w": "it", "s": 3.3, "e": 3.5}, {"w": "anything.", "s": 3.5, "e": 4.1}],
    [{"w": "It", "s": 4.3, "e": 4.5}, {"w": "sums", "s": 4.5, "e": 4.9, "box": 2}, {"w": "up", "s": 4.9, "e": 5.1}],
    [{"w": "a", "s": 5.1, "e": 5.2}, {"w": "whole", "s": 5.2, "e": 5.5}, {"w": "report.", "s": 5.5, "e": 5.9}],
    [{"w": "And", "s": 6.1, "e": 6.4}, {"w": "every", "s": 6.4, "e": 6.8}, {"w": "answer", "s": 6.8, "e": 7.3}],
    [{"w": "names", "s": 7.4, "e": 7.8}, {"w": "its", "s": 7.8, "e": 8.0}, {"w": "page.", "s": 8.0, "e": 8.6, "box": 1}]
  ]
};
