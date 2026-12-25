# results (code)
## Job
24 h after `published_at`: the numbers and a verdict against the account's own median.

## Skills to load
`sos-results`.

## Steps
1. Insights through `sos-results` (missing = null, never 0). No dashboard or Composio: skip steps 1-3 and record
   `metrics: {}`, `signals: {}`, `score: null`, `oneLine: "no numbers"`; the job goes on.
2. `python -m tools.sos.cli scorecard <posts.json>` -> each signal as "x own median".
3. `verdict.score` = mean of the available multiples (used by `cli winners`).
4. The posted ids are in `sent`. The main session records it: `cli record <job> results --output <Output JSON>`.

## Output
`{"metrics": {...}, "verdict": {"signals": {"watch", "sharesPerReach", "likesPerReach"}, "score": number|null, "oneLine": str}}`

## Never
Fill a missing number with 0.
