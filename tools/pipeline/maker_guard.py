"""PreToolUse hook of the sos-maker subagent (E9). Claude Code sends the tool call as JSON on stdin; exit 2 blocks
it and stderr tells the maker why. Standalone on purpose (no package imports): the hook runs it by file path.
Makers make files; only the main session moves the job, posts, or edits the pipeline's own state.

It fails closed: any other exit code would let the call through, so input it cannot read is blocked too.
The pipeline CLI is an allow list. Matching ignores case, quotes and both slash kinds.
This is a fence against mistakes, not a sandbox: a command can be written so that no text match sees it."""
import json
import re
import sys

ALLOWED_CLI = ("presets", "where", "check", "winners")
# every mention of the pipeline CLI that is not directly followed by an allowed subcommand
CLI_DENY = re.compile(r"pipeline[./]+cli(?!(?:\.py)?[ \t]+(?:%s)(?![\w.=-]))" % "|".join(ALLOWED_CLI))
STATE = r"job\.json|job\.lock|agents\.json|presets\.json|pipeline\.config|plan\.json|results\.jsonl"
PATH_DENY = re.compile(STATE)
BASH_DENY = re.compile(STATE + r"|yt_upload|tools[./]+sos[./]+cli|\bcurl\b|\bwget\b|invoke-webrequest|"
                       r"invoke-restmethod|(?<![\w.-])(?:iwr|irm)(?![\w.-])|composio|\bgit\b[^;&|\n]*?\bpush\b|"
                       r"(?<![\w.-])gh(?:\.exe)?(?=[ \t])")


def _plain(text):
    """Lower case, line continuations joined, quotes dropped, every slash a forward slash."""
    text = re.sub(r"\\\r?\n", " ", text)
    return re.sub(r"[\"'`]", "", text).replace("\\", "/").lower()


def verdict(event):
    """None = allowed, else the reason it is blocked."""
    tool, args = event["tool_name"], event["tool_input"]
    if tool == "Bash":
        command = args["command"]
        if not command.strip():
            return "blocked for makers: empty command"
        text = _plain(command)
        if CLI_DENY.search(text):
            return (f"blocked for makers: the pipeline CLI allows only {', '.join(ALLOWED_CLI)}, written right after "
                    "`cli` (the main session does the rest)")
        hit = BASH_DENY.search(text)
        if hit:
            return f"blocked for makers: `{hit.group(0)}` (the main session does this)"
    elif tool in ("Write", "Edit"):
        path = args["file_path"]
        if not path.strip():
            return "blocked for makers: empty file path"
        if PATH_DENY.search(_plain(path)):
            return f"blocked for makers: {path} is pipeline state (the main session changes it)"
    return None


def main():
    try:
        why = verdict(json.loads(sys.stdin.buffer.read().decode("utf-8-sig")))
    except BaseException as e:          # fail closed, whatever went wrong
        why = f"blocked for makers: the guard could not read this tool call ({e.__class__.__name__}: {e})"
    if why:
        print(why.encode("ascii", "backslashreplace").decode("ascii"), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
