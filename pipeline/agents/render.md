# render (code)
## Job
The ONE final render of the approved stills, then measured proof. No LLM critic.

## Skills to load
`hyperframes` (if installed) and the preset's skill (its render notes). `npx hyperframes` works without the skill.

## Steps
1. Preset lint: `npx hyperframes lint <job>/video` (and the preset's own checks). Use npx by its full path
   (`doctor` prints it); a missing tool is an error that names it, never a quality fail.
2. `npx hyperframes render <job>/video --output <job>/render.mp4` once (root `data-duration` is already static).
3. Mix to `lufs_target` (ffmpeg from config `ffmpeg_dir` when set):
   `ffmpeg -y -i <job>/render.mp4 -c:v copy -af loudnorm=I=-14:TP=-1.5:LRA=11 -ar 48000 <job>/final.mp4`
4. Proof sheet, 12 frames spread over the whole video. `<seconds>` = its length:
   `ffprobe -v error -show_entries format=duration -of csv=p=0 <job>/final.mp4`, then
   `ffmpeg -y -i <job>/final.mp4 -vf "fps=12/<seconds>,scale=270:-1,tile=4x3" -frames:v 1 <job>/proof.png`
5. `cli check <job> render --output '{"video": "<job>/final.mp4", "proof": {"sheet": "<job>/proof.png"}}'` then
   `cli record <job> render --output <same>`.
6. A failed check names its `fix`: `remix` -> steps 3-5 again from `render.mp4` (no re-render; true peak failed: use
   `TP=-2.5` in step 3); `rewind:storyboard`
   (size, fps, duration, stills mismatch, freeze, black) -> `reject <job> render --to storyboard --notes <failures>`;
   `owner` -> show the owner. At most ONE re-render per job, only after a matched fix. Add a line to `LESSONS.md`
   via `sos-learn`.

## Output
`{"video": path, "proof": {"sheet": path}}`

## Never
Draft renders, or a third render.
