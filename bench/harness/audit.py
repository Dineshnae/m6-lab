#!/usr/bin/env python3
"""Checks the transcript of an agent under test (a Claude Code subagent, JSON lines).

  audit.py --trial <id> <transcript.jsonl> [--project <folder>] [--commands-log <file>] [--out audit.json]
  audit.py --trial <id> --find <workflow folder> ...     find the transcript by its workflow label (= trial id)

Verdict "clean": every tool call is either one tools/benchexec call for this trial id through the Bash tool
(a cd into the project folder may come before it), or the structured-output call that ends the run.
Anything else makes the trial "void", with the reason. The audit does not imitate the shell: it accepts a small
set of forms whose meaning is certain, and everything outside that set is void (see parse()).
With --commands-log the text of every command that the container ran must also be in the transcript.
Exit code: 0 clean, 1 void, 2 usage or input error.
Python standard library only.
"""
import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

FINAL_TOOLS = {"StructuredOutput"}
FLAGS = {"--time", "--submit"}
BASH_FIELDS = {"command", "timeout", "description", "run_in_background"}


class Void(Exception):
    pass


# ---------------------------------------------------------------- shell parsing

# A word is a chain of these pieces. Each piece has one meaning in bash, whatever stands around it.
PIECE = re.compile(r"""
    '(?P<single>[^']*)'                       # nothing is special inside
  | "(?P<double>(?:[^"\\$`]|\\[\s\S])*)"      # no $ and no backtick unless a backslash stands before it
  | \\(?P<escaped>[^\n])
  | (?P<bare>[A-Za-z0-9_@%+=:,./-]+)
""", re.X)
HEREDOC = re.compile(r"""<<(?:'(\w+)'|"(\w+)")(?:[ \t]+2>&1)?(?:[ \t]+\#[^\n]*|[ \t]*)\n""", re.A)
JOIN = re.compile(r"2>&1(?=[ \t\n;]|&&|$)")   # joins two streams, touches nothing
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
WHY = [("$(", "command substitution $(...) is run on the laptop"), ("`", "command substitution is run on the laptop"),
       ("$'", "the quoting form $'...' is not allowed"), ('$"', 'the quoting form $"..." is not allowed'),
       ("$", "a $ outside single quotes is evaluated on the laptop"),
       ("<<<", "a here-string is not allowed"),
       ("<<", "a here-document needs a plain delimiter in quotes, alone at the end of its line"),
       ("<(", "process substitution is run on the laptop"), (">(", "process substitution is run on the laptop"),
       ("<", "a redirection reads a file on the laptop"), (">", "a redirection writes a file on the laptop"),
       ("||", "'||' runs a second command on the laptop"), ("|", "a pipe runs a second command on the laptop"),
       ("&", "a background '&' or a redirection on the laptop"), ("'", "unterminated single quote")]


def _why(s, i):
    if s[i] == '"':
        k = i + 1
        while k < len(s) and s[k] not in '$`"':
            k += 2 if s[k] == "\\" else 1
        if k >= len(s):
            return "unterminated double quote"
        i = k
    return next((w for start, w in WHY if s.startswith(start, i)), f"cannot parse the command near {s[i:i + 20]!r}")


def parse(s):
    """Splits a shell command into [words]; a here-document is returned as the last word, a Heredoc.
    Accepted: words made of PIECEs, blanks, a backslash-newline between words, whole-word comments, 2>&1,
    the separators newline, ';' and '&&', and a here-document with a plain quoted delimiter. All else is void.
    A here-document without its closing line goes to the end of the command, as in bash, which only warns."""
    if CONTROL.search(s):
        raise Void("the command contains a carriage return or another control character")
    commands, words, i, n = [], [], 0, len(s)
    gap = True              # a new word may start here

    def end(sep):
        nonlocal words
        if words:
            commands.append(words)
        elif sep != "\n":
            raise Void(f"cannot parse the command near '{sep}'")
        words = []
    while i < n:
        c = s[i]
        if c in " \t":
            i, gap = i + 1, True
        elif c == "\n":
            end("\n")
            i, gap = i + 1, True
        elif s.startswith("\\\n", i):
            if not gap:
                raise Void("a line is continued in the middle of a word")
            i += 2
        elif c == ";" or s.startswith("&&", i):
            sep = ";" if c == ";" else "&&"
            end(sep)
            i, gap = i + len(sep), True
        elif not gap:
            raise Void(_why(s, i))
        elif c == "#":
            j = s.find("\n", i)
            i = n if j < 0 else j
        elif m := JOIN.match(s, i):
            i, gap = m.end(), False
        elif m := HEREDOC.match(s, i):
            delim, body, i, closed = m[1] or m[2], [], m.end(), False
            while i < n and not closed:
                j = s.find("\n", i)
                j = n if j < 0 else j
                line, i = s[i:j], j + 1
                closed = line == delim
                if not closed:
                    body.append(line + "\n")
            words.append(Heredoc("".join(body)))
            words[-1].closed = closed
            end("\n")
            gap = True
        else:
            word = ""
            m = PIECE.match(s, i)
            if not m:
                raise Void(_why(s, i))
            while m:
                t = m[m.lastgroup]
                if m.lastgroup == "double":
                    t = re.sub(r"\\([$`\"\\\n])", lambda k: k[1].strip("\n"), t)
                word, i = word + t, m.end()
                m = PIECE.match(s, i)
            words.append(word)
            gap = False
    end("\n")
    return commands


class Heredoc(str):
    closed = True


def norm(p):
    """One spelling for C:\\x, C:/x, /c/x and /mnt/c/x."""
    p = p.replace("\\", "/")
    p = re.sub(r"^/(?:mnt/|cygdrive/)?([A-Za-z])(?=/|$)", r"\1:", p)
    p = re.sub(r"/(\./)+", "/", re.sub(r"(?<!^)/+", "/", p))
    return p.rstrip("/").lower()


def check_command(cmd, trial, project, notes):
    """Returns (kind, text): exec, time, submit or usage, and the text sent to the container. Raises Void."""
    commands = parse(cmd)
    if commands and commands[0][0] == "cd":
        w = commands[0]
        if len(w) != 2 or norm(w[1]) != norm(project):
            raise Void("cd to a folder other than the project folder")
        commands = commands[1:]
    if not commands:
        raise Void("no tools/benchexec call in the command")
    args = []
    for w in commands:
        k = 1 if w[0] == "bash" and len(w) > 1 else 0
        if w[k] not in ("tools/benchexec", "./tools/benchexec") and norm(w[k]) != norm(project) + "/tools/benchexec":
            raise Void(f"runs '{' '.join(w)[:80]}', which is not tools/benchexec")
        args.append(w[k + 1:])
    for a in args:
        if a and not isinstance(a[0], Heredoc) and a[0] != trial:
            raise Void(f"tools/benchexec was called for another trial id: '{a[0][:80]}'")
    if len(args) > 1:
        raise Void("several tools/benchexec calls in one Bash command")
    a = args[0]
    doc = a.pop() if a and isinstance(a[-1], Heredoc) else None
    if len(a) != 2 or a[1].startswith("--") and a[1] not in FLAGS:
        notes.add("a tools/benchexec call had wrong arguments (it only prints its usage)")
        return "usage", None
    if a[1] in FLAGS:
        return a[1][2:], None
    if doc is not None and not doc.closed:
        notes.add("a here-document has no closing line; bash takes it to the end of the command")
    if a[1] == "-":
        return "exec", doc or ""
    if doc is not None:
        notes.add("a here-document was given to a call that does not read it")
    return "exec", a[1]


def same_text(t):
    """The form in which a command of the transcript and one of commands.log are compared."""
    return re.sub("[\ud800-\udfff]", "\ufffd", t).rstrip("\n")


# ---------------------------------------------------------------- transcript

def rows(path):
    with open(path, encoding="utf-8") as f:
        for k, line in enumerate(f, 1):
            if line.strip():
                try:
                    yield json.loads(line)
                except ValueError:
                    raise SystemExit(f"error: line {k} of {path} is not valid JSON")


def is_call(b):
    return str(b.get("type", "")).endswith("tool_use")      # tool_use, server_tool_use, mcp_tool_use


def find_calls(o, path=""):
    """Every tool call in a row, however deep it sits: (path, block)."""
    if isinstance(o, dict):
        if is_call(o):
            yield path, o
        for k, v in o.items():
            yield from find_calls(v, f"{path}.{k}" if path else k)
    elif isinstance(o, list):
        for v in o:
            yield from find_calls(v, path + "[]")


def check_call(b, trial, project, notes):
    """Returns (kind, text). Raises Void."""
    name, inp = b.get("name"), b.get("input")
    inp = {} if inp is None else inp
    if name in FINAL_TOOLS:
        return "final", None
    if name != "Bash":
        raise Void(f"tool '{name}' is not allowed")
    if not isinstance(inp, dict) or not isinstance(inp.get("command"), str):
        raise Void("a Bash call without a command text")
    extra = sorted(k for k, v in inp.items() if k not in BASH_FIELDS and v not in (None, False))
    if extra:
        raise Void(f"Bash fields that are not allowed: {', '.join(extra)}")
    if inp.get("run_in_background"):
        notes.add("a Bash call was started in the background on the laptop")
    return check_command(inp["command"], trial, project, notes)


def audit(path, trial, project=None, commands_log=None):
    calls, times, usage, models, notes = {}, [], {}, set(), set()     # calls: id -> [time stamp, versions]
    mentions, misplaced = False, []
    for k, r in enumerate(rows(path), 1):
        kind, msg = r.get("type"), r.get("message") or {}
        project = project or (r.get("cwd") if kind in ("user", "assistant", "attachment") else None)
        if kind in ("user", "assistant") and r.get("timestamp"):
            times.append(r["timestamp"])
        if kind == "user" and not mentions:
            mentions = trial in json.dumps(msg)
        if kind == "assistant":
            if msg.get("usage"):
                usage[msg.get("id")] = msg["usage"]      # one message spans several rows with the same usage
            if msg.get("model"):
                models.add(msg["model"])
        # Known places: the message rows, and the raw request rows of newer transcripts, which repeat the calls.
        own = isinstance(msg, dict) and msg.get("role") == "assistant"
        for where, b in find_calls(r):
            if kind == "assistant" and where == "message.safeguard_results[]" and b["type"] == "dangerous_tool_use" and not {"id", "name", "input"} & set(b):
                # No call: the verdict of the platform's own safety check on the calls of this message, which it names by id.
                notes.update(f"the platform's safety check says '{o}' about a call" for o in re.findall(r'"outcome": "(\w+)"', json.dumps(b)) if o != "not_flagged")
                continue
            if where != "message.content[]" or not (own or kind == "assistant"):
                misplaced.append(f"row {k}: a call of '{b.get('name')}' in an unknown place ({kind}: {where[:80]})")
            if not isinstance(b.get("id"), str) or not b["id"]:
                misplaced.append(f"row {k}: a call of '{b.get('name')}' has no id")
                continue
            c = calls.setdefault(b["id"], [None, []])
            c[0] = c[0] or (r.get("timestamp") if kind == "assistant" else None)
            if b not in c[1]:
                c[1].append(b)

    listing, reasons, n, sent = [], list(misplaced), {"exec": 0, "time": 0, "submit": 0, "usage": 0}, []
    for k, (ts, versions) in enumerate(calls.values(), 1):
        name = versions[0].get("name")
        item = {"n": k, "time": ts, "tool": name}
        if name == "Bash" and isinstance(versions[0].get("input"), dict):
            item["command"] = str(versions[0]["input"].get("command", ""))[:300]
        try:
            # Claude Code drops a leading "cd <project folder> &&" in one of two rows with the same id. So the
            # versions of a call are compared by what they do, after each of them was checked.
            seen = {check_call(b, trial, project or "", notes) for b in versions}
            if len(seen) > 1 or len({b.get("name") for b in versions}) > 1:
                raise Void("the transcript has two different calls with the same id")
            item["kind"], text = seen.pop()
            if item["kind"] in n:
                n[item["kind"]] += 1
            if item["kind"] == "exec":
                sent.append(same_text(text))
        except Void as e:
            item["void"] = str(e)
            reasons.append(f"call {k} ({name}): {e}")
        listing.append(item)
    if not sum(n.values()) and not mentions:
        reasons.append("the transcript never mentions this trial id")

    def total(key):
        return sum(int(u.get(key) or 0) for u in usage.values())
    res = {"trial": trial, "verdict": "void" if reasons else "clean", "reasons": reasons, "notes": sorted(notes),
           "transcript": Path(path).name, "models": sorted(models),
           "tool_calls": len(calls), "commands": n["exec"], "time_checks": n["time"], "submits": n["submit"],
           "first_time": min(times, default=None), "last_time": max(times, default=None),
           "tokens": {"requests": len(usage), "input": total("input_tokens"),
                      "cache_write": total("cache_creation_input_tokens"),
                      "cache_read": total("cache_read_input_tokens"),
                      "output": total("output_tokens")} if usage else None,
           "calls": listing}
    if commands_log:
        with open(commands_log, encoding="utf-8") as f:
            ran = [same_text(json.loads(line)["command"]) for line in f if line.strip()]
        res["commands_in_log"] = len(ran)
        extra = Counter(ran) - Counter(sent)
        if extra:
            res["verdict"] = "void"
            res["reasons"].append(f"the container ran {sum(extra.values())} commands that the transcript does not show; "
                                  f"first: {next(iter(extra))[:80]!r}")
        lost = sum((Counter(sent) - Counter(ran)).values())
        if lost:
            res["notes"].append(f"{lost} commands of the transcript are not in the container's log "
                                "(refused, or the connection failed)")
    # The result is published: keep laptop paths and the user name out of it.
    text = json.dumps(res)
    if project:
        text = re.sub(path_pattern(project), "<project>", text, flags=re.I)
    text = re.sub(r"""(?:/mnt/[a-z]|/[a-z]|[a-z]:)[/\\\\]+Users[/\\\\]+[^/\\\\"' ]+""", "<home>", text, flags=re.I)
    return json.loads(text)


def path_pattern(project):
    """The project path inside JSON text, in any spelling."""
    p = norm(project)
    drive = re.match(r"([a-z]):/", p)
    parts = [re.escape(x) for x in p.split("/") if x]
    if drive:
        parts[0] = rf"(?:{drive[1]}:|/mnt/{drive[1]}|/{drive[1]})"
        return r"(?:/|\\\\|\\\\\\\\)".join(parts)
    return "/" + "/".join(parts)


def find(folder, trial):
    hits = []
    for m in Path(folder).rglob("agent-*.meta.json"):
        if json.loads(m.read_text(encoding="utf-8")).get("description") == trial:
            hits.append(m.with_name(m.name.replace(".meta.json", ".jsonl")))
    if len(hits) != 1:
        raise SystemExit(f"error: {len(hits)} transcripts are labelled {trial}; name the file instead")
    return hits[0]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("transcript", nargs="?")
    ap.add_argument("--trial", required=True)
    ap.add_argument("--find", metavar="FOLDER")
    ap.add_argument("--project", help="project folder; default: the working folder recorded in the transcript")
    ap.add_argument("--commands-log")
    ap.add_argument("--out")
    a = ap.parse_args()
    if bool(a.transcript) == bool(a.find):
        ap.error("give either a transcript or --find")
    r = audit(a.transcript or find(a.find, a.trial), a.trial, a.project, a.commands_log)
    text = json.dumps(r, indent=1, ensure_ascii=False)
    if a.out:
        with open(a.out, "w", encoding="utf-8", newline="\n") as f:
            f.write(text + "\n")
        print(f"{r['trial']}: {r['verdict']}, {r['tool_calls']} tool calls, {r['commands']} commands"
              + "".join("\n  " + x for x in r["reasons"][:10]))
    else:
        print(text)
    return 0 if r["verdict"] == "clean" else 1


if __name__ == "__main__":
    sys.exit(main())
