"""PreToolUse hook of the sos-maker subagent (E9). Claude Code sends the tool call as JSON on stdin; exit 2 blocks
it and stderr tells the maker why. Standalone on purpose (no package imports): the hook runs it by file path.
Makers make files; only the main session moves the job, posts, or edits the pipeline's own state and files.

It fails closed: any other exit code would let the call through, so input it cannot read is blocked too.
The pipeline CLI is an allow list. Matching ignores quotes and slash kinds, and case except for `PLAN.json`.
Network and posting programs, new sessions and package runners are matched as the command of a shell segment, never
inside a quoted text. Keys: no tool may name a secrets file or a key's variable, and no page address may carry the
value of one (a maker reads web pages, and a page can hold instructions).
This is a fence against mistakes, not a sandbox: a command can be written so that no text match sees it."""
import json
import os
import posixpath
import re
import sys
from fnmatch import fnmatch
from pathlib import Path
from urllib.parse import unquote, unquote_plus

ALLOWED_CLI = ("presets", "where", "check", "winners", "doctor", "--help", "-h")
# the CLI being run (module or file), not directly followed by an allowed word
CLI_DENY = re.compile(r"pipeline(?:\.cli(?![\w-])|/cli\.py(?![\w-]))(?![ \t]+(?:%s)(?![\w.=-]))"
                      % "|".join(ALLOWED_CLI))
CODE_DENY = re.compile(r"tools[./]+sos(?![\w-])|yt_upload|(?<![A-Za-z0-9])uploaders(?![A-Za-z0-9])|"
                       r"from\s+tools(?:\s+import|\.(?:pipeline|sos)\b)|import\s+tools\.|-m\s+(?:pip|uv)(?![\w-])")
# secrets files and the environment that holds keys; the words "token" or "API key" in a text are fine
SECRET = re.compile(r"(?i:\.env(?:rc)?(?![A-Za-z0-9_])(?!\.example(?![\w-]))|\.social-os(?![\w-])|client_secret|"
                    r"(?<![\w-])token\.json|yt_uploaded|(?<!\w)\.ssh(?![\w-])|(?<!\w)env:|"
                    r"\.credentials|\.claude\.json|\.git-credentials|\.netrc)|"
                    r"\b(?:environ|getenv)\b|\bSOS_HOME\b|\b[A-Z0-9_]*(?:API_KEY|_TOKEN|_SECRET)\b|"
                    r"%\w*(?i:api_key|_token|_secret)%")
SECRET_NAME = re.compile(r"KEY|TOKEN|SECRET", re.I)     # environment variables whose value must not leave
SECRET_MIN = 8                                          # shorter values would match by chance
# the pipeline's state: never named in a shell command, never written
STATE = re.compile(r"(?i:job\.json|job\.lock|agents\.json|presets\.json|pipeline\.config|results\.jsonl|"
                   r"checks-[\w*?-]+-r[\d*?]+\.json|workflows/[^\s;&|<>]*\.json)|"
                   r"(?<![A-Za-z0-9])PLAN\.(?i:json)")
# the pipeline's own files: readable, never written
PROTECTED = re.compile(r"(?:^|/)(?:\.claude|tools/pipeline|tools/sos|pipeline/agents|pipeline/workflows|"
                       r"pipeline/specs)(?:/|$)|(?:^|/)(?:rules|lessons)\.md$|^pipeline/[\w-]+\.md$")

NETWORK = {"curl", "wget", "invoke-webrequest", "invoke-restmethod", "iwr", "irm", "composio", "postiz", "gh", "ssh",
           "scp", "sftp", "ftp", "telnet", "nc", "ncat",
           "claude", "codex",                                   # a new session is outside this fence
           "npx", "npm", "node", "deno", "bun", "pip", "pip3", "uv", "uvx"}     # no maker card uses them
SHOW_ENV = {"set", "export", "declare", "typeset"}      # without a name they print every variable
READERS = {"cat", "grep", "egrep", "fgrep", "rg", "head", "tail", "wc", "ls", "less", "more", "diff", "type", "git"}
WRITERS = {"tee", "cp", "mv", "rm", "rmdir", "del", "copy", "move", "install", "ln", "truncate", "dd", "rsync",
           "touch", "remove-item"}
COPIERS = {"cp", "rsync", "install"}           # their sources are only read (a link is not a copy: `ln`, cp -l/-s)
WORK_DIRS = {"stills", "frames", "tmp", "assets", "video"}      # job folders that hold no state
SHELLS = {"bash", "sh", "zsh", "cmd", "powershell", "pwsh", "eval"}
PREFIXES = {"{", "!", "then", "do", "else", "elif", "if", "while", "until", "sudo", "env", "time", "nohup",
            "command", "exec", "xargs", "timeout", "nice"}
HEREDOC = re.compile(r"(?<!<)<<(?!<)-?[ \t]*\\?([\"']?)([A-Za-z_]\w*)\1")


def _flat(text):
    """Quotes dropped, every slash a forward slash."""
    return re.sub(r"[\"'`]", "", text).replace("\\", "/")


def _protected(path):
    """Is this one of the pipeline's own files? Judged inside the project folder, so a checkout that itself sits
    under `.claude/` or `pipeline/` does not block its job folders."""
    def clean(p):
        p = posixpath.normpath(p.replace("\\", "/")).lower()
        return re.sub(r"^/([a-z])/", r"\1:/", p)
    root = clean(os.environ.get("CLAUDE_PROJECT_DIR") or str(Path(__file__).resolve().parents[2]))
    path = clean(path)
    if path.startswith(root + "/"):
        path = path[len(root) + 1:]
    return bool(PROTECTED.search(path))


def _segments(command, comments=False):
    """[(words, redirect targets)] of a shell command: split outside quotes, quotes removed, `\\` read as `/`.
    comments=True drops an unquoted `#` at the start of a word to the end of its line."""
    out, words, targets, word = [], [], [], []
    quote, started, redirect, i = None, False, False, 0

    def end_word():
        nonlocal started, redirect
        if started:
            (targets if redirect else words).append("".join(word))
            word.clear()
            started = redirect = False

    def end_segment():
        nonlocal redirect
        end_word()
        if words or targets:
            out.append((words[:], targets[:]))
        words.clear()
        targets.clear()
        redirect = False

    while i < len(command):
        c = command[i]
        if c == "\\" and quote != "'":
            nxt = command[i + 1:i + 2]
            word.append(nxt if nxt in ("\"", "'") else "/")
            started, i = True, i + (2 if nxt in ("\"", "'") else 1)
            continue
        if quote:
            if c == quote:
                quote = None
            else:
                word.append("/" if c == "\\" else c)
        elif c == "#" and comments and not started:
            end = command.find("\n", i)
            i = len(command) if end < 0 else end
            continue
        elif c in "\"'":
            quote, started = c, True
        elif c in " \t\r":
            end_word()
        elif c in "&|" and redirect and not started:
            pass                                    # 2>&1, >|
        elif c in ";&|()\n`":
            end_segment()
        elif c in "<>":
            if started and "".join(word).isdigit():
                word.clear()
                started = False
            end_word()
            redirect = c == ">"
        else:
            word.append(c)
            started = True
        i += 1
    end_segment()
    return out


def _split_heredocs(command):
    """(the command without heredoc bodies, [(the line that opens one, its body)])."""
    lines, kept, docs, i = command.split("\n"), [], [], 0
    while i < len(lines):
        line = lines[i]
        tags = [m.group(2) for m in HEREDOC.finditer(line)]
        kept.append(HEREDOC.sub(" ", line))
        i += 1
        for tag in tags:
            body = []
            while i < len(lines) and lines[i].strip() != tag:
                body.append(lines[i])
                i += 1
            i += 1
            docs.append((line, "\n".join(body)))
    return "\n".join(kept), docs


def _code(text):
    """Running the pipeline CLI or the project's own code."""
    text = text.lower()
    if CLI_DENY.search(text):
        return (f"blocked for makers: the pipeline CLI allows only {', '.join(ALLOWED_CLI)}, written right after "
                "`cli` (the main session does the rest)")
    hit = CODE_DENY.search(text)
    return f"blocked for makers: `{hit.group(0)}` (the main session does this)" if hit else None


def _written(cmd, args):
    """The arguments a command can change: every one, except the sources of a plain copy."""
    if cmd not in COPIERS or (cmd == "install" and "-d" in args):
        return args
    if cmd == "cp" and any(re.match(r"--(?:link|symbolic-link)$|-[A-Za-su-z]*[ls]", a) for a in args):
        return args
    if cmd == "rsync":                              # no option parser: only the first plain argument is the source
        if "--remove-source-files" in args:
            return args
        source = next((n for n, a in enumerate(args) if not a.startswith("-")), None)
        return [a for n, a in enumerate(args) if n != source]
    for n, a in enumerate(args):
        m = re.match(r"(?:--target-directory(?:=|$)|-[A-Za-z]*t)(.*)", a)
        if m:
            return [m.group(1)] if m.group(1) else args[n + 1:n + 2]
    return [a for a in args if not a.startswith("-")][-1:]


BLOCK_ENV = "blocked for makers: listing the environment (it holds keys)"


def _secret(*texts):
    """A named secrets file or key variable in any of the texts. Only the name is repeated, never a value."""
    for text in texts:
        hit = SECRET.search(_flat(text))
        if hit:
            return f"blocked for makers: `{hit.group(0)}` can lead to a key (say in the Output JSON what is missing)"
    return None


def _carries_key(url):
    """Does this address hold the value of a key from the environment, as it is or URL-encoded?"""
    seen = (url, unquote(url), unquote_plus(url))
    return any(SECRET_NAME.search(name) and len(value) >= SECRET_MIN and any(value in s for s in seen)
               for name, value in os.environ.items())


def _segment(words, targets):
    for t in targets:
        if _protected(t):
            return f"blocked for makers: {t} is a pipeline file (the main session changes it)"
    i, prefixed = 0, False
    while i < len(words):
        w = words[i]
        if w.rsplit("/", 1)[-1].lower() in PREFIXES:
            prefixed = True
        elif not (re.match(r"\w+=", w) or (prefixed and (w.startswith("-") or w[:1].isdigit() or w == "{}"))):
            break
        i += 1
    if i >= len(words):
        return BLOCK_ENV if any(w.rsplit("/", 1)[-1].lower() == "env" for w in words) else None
    cmd = re.sub(r"\.(?:exe|cmd|bat|ps1)$", "", words[i].rsplit("/", 1)[-1].lower())
    args = words[i + 1:]
    if cmd == "printenv" or (cmd in SHOW_ENV and all(a in ("-p", "-x", "-px", "-xp") for a in args)):
        return BLOCK_ENV
    low = [a.lower() for a in args]
    if cmd in NETWORK:
        return f"blocked for makers: `{cmd}` (the main session does this)"
    if cmd == "git":
        rest = list(args)
        while rest and rest[0].startswith("-"):
            del rest[:2 if rest[0] in ("-C", "-c") else 1]
        if rest and rest[0].lower() == "push":
            return "blocked for makers: `git push` (the main session does this)"
    if cmd in SHELLS:
        if cmd == "eval":
            return _scan(" ".join(args))
        for n, a in enumerate(low):
            if a in ("-c", "-lc", "-command", "/c", "//c"):
                return _scan(" ".join(args[n + 1:]) if cmd in ("cmd", "powershell", "pwsh") else
                             "".join(args[n + 1:n + 2]))
    if cmd == "find":
        for n, a in enumerate(low):
            if a in ("-exec", "-execdir"):
                why = _segment(args[n + 1:], [])
                if why:
                    return why
    edits = cmd == "sed" and any(a.startswith(("-i", "--in-place")) for a in low)
    if cmd in WRITERS or edits:
        for a in _written(cmd, args):
            path = re.sub(r"^(?:of=|--[\w-]+=|-t)", "", a)
            if _protected(path):
                return f"blocked for makers: `{cmd}` on {path}, a pipeline file (reading it is fine)"
            name = path.rsplit("/", 1)[-1].lower()
            folder = posixpath.normpath(posixpath.dirname(path)).rsplit("/", 1)[-1].lower()
            if name == "*" and folder in WORK_DIRS:
                continue
            if re.search(r"[*?\[]", name) and (name.startswith(("job.", "job*", "checks-", "checks*")) or any(
                    fnmatch(n, name) for n in ("job.json", "job.lock", "checks-x-r1.json"))):
                return f"blocked for makers: `{cmd} {path}` would hit the job's state files"
    if cmd in READERS or (cmd == "sed" and not edits):
        return None
    return _code(" ".join(words[i:]))


def _scan(command):
    """None = allowed. Heredoc bodies are data, except when a shell or an interpreter reads them."""
    command = re.sub(r"\\\r?\n", " ", command)
    command, docs = _split_heredocs(command)
    for line, body in docs:
        if re.search(r"(?<![\w.-])(?:ba|z)?sh(?![\w.-])", line):
            why = _scan(body)
        elif re.search(r"(?<![\w.-])(?:python[\d.]*|py)(?![\w-])", line):
            why = _code(_flat(body))
        else:
            why = None
        if why:
            return why
    # both readings: without comments `cp x dest # note` shows its destination; with them a `#` that the shell
    # does not treat as a comment (escaped, inside backticks) cannot hide what follows it
    for words, targets in _segments(command, comments=True) + _segments(command):
        why = _segment(words, targets)
        if why:
            return why
    for inner in re.findall(r"\$\(([^()]*)\)|`([^`]*)`", command):     # they run inside double quotes too
        why = _scan(inner[0] or inner[1])
        if why:
            return why
    return None


def verdict(event):
    """None = allowed, else the reason it is blocked."""
    tool, args = event["tool_name"], event["tool_input"]
    if tool == "Bash":
        command = args["command"]
        if not command.strip():
            return "blocked for makers: empty command"
        why = _secret(command)
        if why:
            return why
        hit = STATE.search(_flat(command))
        if hit:
            return f"blocked for makers: `{hit.group(0)}` is pipeline state (the main session handles it)"
        return _scan(command)
    if tool in ("Write", "Edit"):
        path = args["file_path"]
        if not path.strip():
            return "blocked for makers: empty file path"
        if _secret(path):
            return _secret(path)
        if STATE.search(_flat(path)) or _protected(path):
            return f"blocked for makers: {path} belongs to the pipeline (the main session changes it)"
    if tool == "Read":
        return _secret(args["file_path"])
    if tool in ("Grep", "Glob"):
        return _secret(args["pattern"], args.get("path") or "", args.get("glob") or "")
    if tool == "WebFetch":
        if _carries_key(args["url"]):
            return "blocked for makers: this address carries the value of a key"
        return _secret(args["url"])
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
