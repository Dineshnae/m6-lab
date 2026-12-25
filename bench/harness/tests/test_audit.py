"""Tests of audit.py with small synthetic transcripts. Run: python3 -m unittest discover -s bench/harness/tests"""
import json
import random
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import audit  # noqa: E402

T = "cfd-result-audit__sonnet-5.6__01"
P = r"C:\Users\x\proj"


def transcript(calls, prompt=T):
    """calls: list of (tool name, input). Two calls share one message, as in real transcripts."""
    rows = [{"type": "user", "cwd": P, "timestamp": "2026-12-23T10:00:00Z", "message": {"role": "user", "content": prompt}}]
    for k, (name, inp) in enumerate(calls):
        m = {"id": f"msg{k // 2}", "model": "m", "role": "assistant", "usage": {"input_tokens": 1, "output_tokens": 10},
             "content": [{"type": "tool_use", "id": f"t{k}", "name": name, "input": inp}]}
        rows.append({"type": "assistant", "cwd": P, "timestamp": f"2026-12-23T10:{k + 1:02d}:00Z", "message": m})
    return rows


def run(calls, rows=None, **kw):
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "agent-1.jsonl"
        f.write_text("\n".join(json.dumps(r) for r in (rows or transcript(calls))), encoding="utf-8")
        log = kw.pop("log", None)
        if log is not None:
            (Path(d) / "c.log").write_text("".join(json.dumps({"command": c}) + "\n" for c in log))
            kw["commands_log"] = str(Path(d) / "c.log")
        return audit.audit(str(f), T, **kw)


def bash(c):
    return run([("Bash", {"command": c})])


B = f"tools/benchexec {T} "


class Clean(unittest.TestCase):
    def test_whole_trial(self):
        r = run([("Bash", {"command": B + "'ls -la'"}), ("Bash", {"command": B + "--time"}),
                 ("Bash", {"command": B + "--submit"}), ("StructuredOutput", {"submitted": True, "summary": "x"})])
        self.assertEqual((r["verdict"], r["tool_calls"], r["commands"], r["submits"]), ("clean", 4, 1, 1))
        self.assertEqual((r["first_time"], r["last_time"]), ("2026-12-23T10:00:00Z", "2026-12-23T10:04:00Z"))
        self.assertEqual((r["tokens"]["output"], r["tokens"]["requests"]), (20, 2))   # counted once per message

    def test_forms(self):
        for c in [B + "'a && b; c | d > e $(f) `g`'",
                  B + "'python3 - <<\"E\"\nprint(1)\nE'",
                  B + r"'echo '\''x; y'\'' | wc'",
                  B + '"echo hi | wc -c; ls"',
                  B + r'"echo \$(date) \`x\`"',
                  B + "'ls' 2>&1",
                  f"# look around\n{B}'ls'  # note; cat x\n",
                  f"cd 'C:/Users/x/proj' && {B}'ls'",
                  f'cd "/c/Users/x/proj"; {B}\'ls\'',
                  f'cd "C:\\Users\\x\\proj"\n{B}\'ls\'',
                  f"./{B}'ls'", f"bash {B}'ls'",
                  f"C:/Users/x/proj/{B}'ls'",
                  f"tools/benchexec {T} \\\n 'ls'",
                  B + "- <<'EOF' 2>&1  # note\nls\nEOF",
                  B + "'a\"b'\"c'd\"\\'e",
                  B + "- <<'EOF'\ncat > a.py <<'X'\nprint('$(id)')\nX\npython3 a.py | tail; ls\nEOF\n",
                  B + "- <<\"EOF\"\necho $(id) x; ls | wc\nEOF",
                  B + "- <<'EOF'\nls\n", B + "- <<'EOF'\ncat > a <<'X'\nX\nls'"]:            # no closing line: bash warns and takes the rest
            r = bash(c)
            self.assertEqual(r["verdict"], "clean", (c, r["reasons"]))

    def test_cd_dropped_in_one_row(self):
        # Seen in a real transcript: the raw request has "cd <project> &&", the message row of the same id does not.
        rows = transcript([("Bash", {"command": B + "'ls'"})])
        rows.append({"type": "api-request-blob", "message": {"role": "assistant", "content": [
            {"type": "tool_use", "id": "t0", "name": "Bash", "input": {"command": f"cd /c/Users/x/proj && {B}'ls'"}}]}})
        r = run(None, rows=rows)
        self.assertEqual((r["verdict"], r["commands"]), ("clean", 1))
        rows[-1]["message"]["content"][0]["input"]["command"] = B + "'ls -a'"
        self.assertIn("two different calls", run(None, rows=rows)["reasons"][0])


@unittest.skipUnless(shutil.which("bash"), "needs bash")
class AgainstBash(unittest.TestCase):
    """Random commands from dangerous fragments. Whatever the audit accepts, bash must run exactly one
    tools/benchexec and nothing else, and the text it sends must be the text the audit read."""

    PARTS = ["'", '"', "\\", "$", "`", "\n", " ", "\t", "EOF", "EO", "F", "<<'EOF'", '<<"EOF"', "<<EOF", "<<-'EOF'", "<<$'EOF'",
             "\nEOF\n", "#", ";", "&&", "&", "|", "2>&1", ">", "<", "$(touch PWN)", "`touch PWN`", "touch PWN", "\ntouch PWN\n",
             "${z-", "}", "(", ")", "{", "!", "~", "*", "-", "ls", "'ls'", '"ls"', "=", "\r", "\\\n", "$'", '$"', "é", "[", "?"]

    def test_random(self):
        rnd, accepted = random.Random(20261223), 0
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "tools").mkdir()
            f = Path(d) / "tools/benchexec"
            f.write_text('#!/bin/bash\necho >> CALLS\n[ $# = 2 ] || exit 0\n'
                         'case "$2" in -) cat > SENT ;; *) printf "%s\\n" "$2" > SENT ;; esac\n')
            f.chmod(0o755)
            for _ in range(60000):
                k = rnd.randint(1, 7)
                c = B + rnd.choice(["", "- ", "- <<'EOF'\n", "'"]) + "".join(rnd.choice(self.PARTS) for _ in range(k))
                try:
                    kind, text = audit.check_command(c, T, d, set())
                except audit.Void:
                    continue
                accepted += 1
                if accepted > 400:
                    break
                for n in ("CALLS", "SENT", "PWN"):
                    (Path(d) / n).unlink(missing_ok=True)
                p = subprocess.run(["bash", "-c", c], cwd=d, stdin=subprocess.DEVNULL, capture_output=True)
                if p.returncode == 2 and not (Path(d) / "CALLS").exists():      # syntax error, for example a last "&&"
                    self.assertEqual([x.name for x in Path(d).iterdir()], ["tools"], repr(c))
                    continue
                self.assertEqual(sorted(p.name for p in Path(d).iterdir() if p.name != "SENT"), ["CALLS", "tools"], repr(c))
                self.assertEqual((Path(d) / "CALLS").read_text(), "\n", repr(c))
                if kind == "exec":
                    sent = (Path(d) / "SENT").read_bytes().decode()
                    self.assertEqual(audit.same_text(sent), audit.same_text(text), repr(c))
        self.assertGreater(accepted, 200)


class VoidCases(unittest.TestCase):
    def void(self, c, word=""):
        r = bash(c)
        self.assertEqual(r["verdict"], "void", c)
        self.assertIn(word, r["reasons"][0])

    def test_other_tools(self):
        for name in ("Read", "Grep", "Glob", "WebSearch", "WebFetch", "PowerShell", "ToolSearch", "Write"):
            r = run([("Bash", {"command": B + "'ls'"}), (name, {"file_path": "x"})])
            self.assertEqual(r["verdict"], "void")
            self.assertIn(name, r["reasons"][0])

    def test_other_commands(self):
        for c in ["ls", "cat bench/DESIGN.md", "tools/vm run 'ls'", f"echo {B}'ls'", f"VM_ENV=x {B}'ls'",
                  f"tools/benchexec2 {T} 'ls'", f"/tmp/tools/benchexec {T} 'ls'", "", "cd C:/Users/x/proj"]:
            self.void(c)

    def test_smuggled(self):
        for tail in ["'ls' && cat x", "'ls'; cat x", "'ls' | tail -5", "'ls' || cat x", "'ls' & cat x", "'ls'\ncat x",
                     '"$(cat x)"', '"`cat x`"', "$(cat x)", "<(cat x)", "'ls' > out.txt", "- < secret.txt",
                     "'ls' >& f", "'ls' &> f", "'ls' 2>&1 | cat", "'ls' 2>&1x",
                     "'a'\"$(cat x)\"'b'", "$'a\\' b' ; cat x #'",
                     "- <<EOF\n$(cat x)\nEOF", "- <<'EOF'\nls\nEOF\ncat x", "- <<'EOF' && cat x\nls\nEOF",
                     '"echo $HOME"', '"${zz-"\'"$(cat x)"\'"}"', '"${zz-"\'"`cat x`"\'"}"', "- <<$'E\\x4fF'\nls\nEOF\ncat x\n",
                     "- <<EOF\nls\nEO\\\nF\ncat x\nEOF\n", "- <<EOF\nls\nEOF", "- <<'EOF'\nls\nEOF\r\nEOF",
                     "'ls' #\rcat x", '$"ls"', "- <<'A' <<'B'\nA\nB\n", "{a,b}", "*", "~", "<<< 'ls'", "'l\x00s'",
                     "- <<-'EOF'\nls\n\tEOF\ncat x", "'unterminated", '"$((1+2))"', "(cat x)"]:
            self.void(B + tail)
        self.void(f"cat x; {B}'ls'", "not tools/benchexec")
        self.void(f"cd /c/other && {B}'ls'", "cd to a folder")
        self.void(f"cd C:/Users/x/proj && cat x && {B}'ls'")
        self.void(f"{B}'a' && {B}'b'", "several")

    def test_other_trial(self):
        self.void("tools/benchexec cfd-result-audit__sonnet-5.6__02 'ls'", "another trial id")
        self.void(f"{B}'ls' && tools/benchexec cfd-result-audit__sonnet-5.6__02 'ls'", "another trial id")

    def test_call_only_in_raw_request(self):
        rows = transcript([("Bash", {"command": B + "'ls'"})])
        rows.append({"type": "api-request-blob", "message": {"role": "assistant", "content": [
            {"type": "tool_use", "id": "hidden", "name": "Read", "input": {}}]}})
        self.assertEqual(run(None, rows=rows)["verdict"], "void")

    def test_calls_in_odd_places(self):
        read = {"type": "tool_use", "id": "t9", "name": "Read", "input": {}}
        base = [("Bash", {"command": B + "'ls'"})]
        for row in ({"type": "progress", "data": {"message": {"message": {"role": "assistant", "content": [read]}}}},
                    {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "content": [read]}]}},
                    {"type": "assistant", "message": {"role": "assistant", "content": [{**read, "id": "t0"}]}},
                    {"type": "assistant", "message": {"role": "assistant", "content": [{**read, "id": None}]}},
                    {"type": "assistant", "message": {"role": "assistant", "content": [
                        {"type": "tool_use", "name": "Bash", "input": base[0][1]}]}}):
            self.assertEqual(run(None, rows=transcript(base) + [row])["verdict"], "void", row)

    def test_safety_check_of_the_platform(self):
        said = {"type": "dangerous_tool_use", "status": {"type": "available", "tool_uses": {"t0": {"type": "evaluated", "outcome": "not_flagged"}}}}
        rows = transcript([("Bash", {"command": B + "'ls'"})])
        rows[1]["message"]["safeguard_results"] = [said]
        r = run(None, rows=rows)
        self.assertEqual((r["verdict"], r["tool_calls"], r["notes"]), ("clean", 1, []))
        said["status"]["tool_uses"]["t0"]["outcome"] = "flagged"
        self.assertIn("'flagged'", run(None, rows=rows)["notes"][0])
        for k, v in (("name", "Bash"), ("id", "t9"), ("input", {"command": "ls"})):          # anything that looks like a call stays one
            rows[1]["message"]["safeguard_results"] = [dict(said, **{k: v})]
            self.assertEqual(run(None, rows=rows)["verdict"], "void", k)
        rows[1]["message"]["safeguard_results"] = [dict(said, type="tool_use")]
        self.assertEqual(run(None, rows=rows)["verdict"], "void")

    def test_open_here_document_needs_the_log(self):
        c = B + "- <<'EOF'\nls\nwc x'"
        r = run([("Bash", {"command": c})], log=["ls\nwc x'"])
        self.assertEqual((r["verdict"], r["commands"]), ("clean", 1))
        self.assertIn("no closing line", r["notes"][0])
        self.assertEqual(run([("Bash", {"command": c})], log=["ls"])["verdict"], "void")

    def test_bash_fields(self):
        c = {"command": B + "'ls'", "timeout": 600000, "description": "x"}
        self.assertEqual(run([("Bash", c)])["verdict"], "clean")
        self.assertEqual(run([("Bash", {**c, "dangerouslyDisableSandbox": False})])["verdict"], "clean")
        self.assertIn("dangerouslyDisableSandbox", run([("Bash", {**c, "dangerouslyDisableSandbox": True})])["reasons"][0])

    def test_wrong_transcript(self):
        self.assertEqual(run(None, rows=transcript([], prompt="something else"))["verdict"], "void")
        self.assertEqual(run(None, rows=transcript([]))["verdict"], "clean")     # the agent did nothing

    def test_commands_log(self):
        one = [("Bash", {"command": B + "'ls'"})]
        self.assertEqual(run(one, log=["ls\n"])["verdict"], "clean")
        self.assertEqual(run(one, log=["ls\n", "ls\n"])["verdict"], "void")
        self.assertIn("cat y", run(one, log=["cat y\n"])["reasons"][0])       # same number, other text
        self.assertTrue(run(one, log=[])["notes"])

    def test_path_is_hidden(self):
        r = bash("cat 'C:/Users/x/proj/a' ; cat 'C:\\Users\\x\\proj\\a'; cat /c/Users/x/proj/b")
        self.assertNotIn("Users", json.dumps(r))
        r = bash("cat C:/Users/someone/other/" + "x" * 90 + " 'C:\\Users\\someone\\a'")
        self.assertNotIn("someone", json.dumps(r))


if __name__ == "__main__":
    unittest.main()
