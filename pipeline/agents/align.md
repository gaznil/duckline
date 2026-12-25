# align (code)
## Job
Word clock without a human check: speech-to-text at word level, matched to the APPROVED script.

## Skills to load
`sos-select` (if installed) (its `kit/stt.py`).

## Steps
1. `python -m tools.pipeline.cli align <job>` (runs STT per config `stt`, aligns, lists silences and peak, records itself).
2. `stt: elevenlabs` and the call fails -> the command stops and says why; never fall back silently. `stt: auto`
   with no key and no faster-whisper -> script-timed words with `needs_yes` (doctor warns about it first).
   Config `speech_language` (null = auto-detect) goes to STT; `language` is the caption language only.
3. Result `wait` with reason `needs_yes` = the match is under `align_min_match`: show the owner the misheard words
   once (engine `text` = timed from the script, none to show: say so). Fine -> `approve`; there is no word editing,
   so a wrong word = `reject <job> align --to voice` (or `--to record`).
4. An alignment error (empty transcript) is a machine problem: run it again or report it; never ask the owner to
   accept it.

## Output
`{"words": "<words.json path>", "align": {"match", "wer", "engine"}, "needs_yes": bool}`

## Never
Change the script to fit the transcript.
