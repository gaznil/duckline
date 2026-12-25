# Contributing to Duckline

A skill is a folder of instructions Claude loads; an agent is one pipeline step. More words:
[glossary](pipeline/README.md#glossary).

1. **Tests must pass** (Python 3.11 or newer, standard library only; `python3` on macOS and Linux):
   ```
   python -m unittest discover -s tests -p "test_*.py" -v
   ```
   Tests that need FFmpeg, Node or Chrome are skipped when the tool is missing. CI (the automatic check on each
   pull request) runs two jobs: Ubuntu with Python 3.11 and FFmpeg, and Windows with Python 3.13.
2. **No personal data.** Run `git add` first, then the tests: `tests/test_public_leaks.py` reads only files git
   tracks. It catches drive and user-folder paths and a fixed list of other patterns. It cannot spot your account
   name or every kind of key, so read your diff too. Use neutral ids like `ig-example` in examples.
3. **A new `sos-*` skill** must be listed in `.claude-plugin/plugin.json` (`tests/test_plugin.py` checks).
4. **A new agent** needs an entry in `pipeline/agents.json` and a card `pipeline/agents/<name>.md` with the
   headings `## Job`, `## Skills to load`, `## Steps`, `## Output`, `## Never` (plus `## Critic lines` if it has a
   critic, a second model that judges the work). `tests/test_pipeline_shipped.py` checks the rules; it also lists
   which agents are code steps and which have a critic, so update those lists when you add one.
5. **A new workflow** also needs its number of first-pass subagent calls in `CALLS` in
   `tests/test_pipeline_shipped.py`.
6. **A new config key** goes in `DEFAULTS` and `CHECKS` in `tools/pipeline/config.py`, and gets a row in
   `pipeline/CONFIG.md` (a test compares the rows with `DEFAULTS`).
7. **A new edit style** follows the [kit contract](pipeline/README.md#kit-contract).
8. Keep changes small and say in the pull request what you tested.
