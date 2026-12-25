"""Fills the report template from validation.json. No number is typed in the template: the lint below refuses it.

Placeholders
    {{key}} or {{key|format}}     entry of `values`; a missing value prints its status, an unknown key is an error
    {{why:key}}                   the reason why that value is missing (an error if the value exists)
    {{text:a.b.c}}                text or list from the JSON
    {{table:name}}                table built by tables.py
    {{figure:name|caption}}       figure, or the reason why it was not drawn
    {{comment:id|question}}       a question and its answer; without one an OPEN COMMENT block; the answer comes from comments.json
    {{#has:key}} .. {{else}} .. {{/has}}         shown if the value exists
    {{#status:V2=reported,met}} .. {{else}} .. {{/status}}
    {{#true:a.b}} .. {{else}} .. {{/true}}       shown if the JSON entry is true, or a non-empty value
Blocks may be nested. A line that holds only the mark of a block leaves no empty line in the report.
"""
from __future__ import annotations

import re

from . import tables

TOKEN = re.compile(r"\{\{(.*?)\}\}", re.S)
MARK_LINE = re.compile(r"^[ \t]*(\{\{(?:#[^{}\n]*|else|/\w+)\}\})[ \t]*\n", re.M)

# Digits that may stand in the template: names and confidence levels, never results.
ALLOWED = [r"`[^`]*`", r"\bM6\b", r"\b[GVA][0-7]\b", r"\bSU2\b", r"\b(?:CFL|FUN|USM)3D(?:-FV)?\b", r"\bmachine 2\b", r"\bAR-138\b", r"\bU95\b", r"\b95 %", r"\b2D\b", r"\bV&V 20\b",
           r"\((?:2014|2008)\)", r"\b[Tt]ests? (?:2308|2565)(?: and 2565)?\b", r"\b[Ss]tations? \d(?:(?: to | and )\d)?\b", r"\b[Ss]ections? \d(?: to \d)?\b",
           r"\b[Tt]aps? \d+(?: and (?:tap )?\d+)?\b", r"\brho 0(?:\.9)?\b", r"\^2\b", r"\bIC-[A-Z0-9]+\b", r"\bsha256\b", r"\bh\^2\b", r"\bN\^\(-2/3\)", r"\b2 u_val\b",
           r"^\s*\d+\. "]

# Claims that docs/plan/SPEC.md section 2 and docs/research/vv-method.md section 10 rule out, and words of praise. This is a list of wordings. It cannot
# judge the meaning of a sentence: a new wording of a forbidden claim passes, and a sentence that denies a claim in these words is refused and has to be written
# in another way. ACCEPTED is taken out of the text first: names and denials that contain one of the wordings.
ACCEPTED = [r"\bvalidated-v\d+\b", r"\b(?:never|not) validated\b"]
PATHS = [r"`[^`\s]*/[^`\s]*`", r"(?<![\w.])(?:~|[A-Za-z]:)?/[\w.~+-]+(?:/[\w.~+-]+)+"]      # names of files and folders are no statements
_TUNNEL = r"(?:the )?(?:wind[- ])?(?:tunnel|experiment\w*|measure\w+|tests?)"
FORBIDDEN = [r"\bvalidate[sd]?\b",
             r"\b(?:grid|mesh)[- ]independen\w*", r"\bindependent of the (?:grid|mesh)", r"\bnot depend on the (?:grid|mesh)", r"\basymptotic\b",
             r"\bsecond[- ]order (?:convergen\w+|accura\w+)", r"\bconverge\w* (?:with|at|in|to) (?:the )?second[- ]order",
             rf"\b(?:within|inside|below) (?:the )?(?:{_TUNNEL}(?:'s)?|experimental) (?:error|uncertainty|scatter|accuracy)", rf"\b(?:within|inside|below) the (?:error|uncertainty|scatter|accuracy) of {_TUNNEL}",
             r"\b(?:experimental|measured|tunnel) (?:C[LDM]y?|lift|drag|forces?|(?:pitching )?moments?)\b", r"\bno (?:forces?|lift|drag|moments?)\b[^.]{0,30}\bmeasured\b",
             rf"\bagree\w*(?: \w+){{0,3}} with {_TUNNEL}", r"\b(?:good|close|great|strong|best|better|fair|reasonable|satisfactory|excellent) agreement\b", r"\bagreement is (?:\w+ )?(?:good|close|excellent|satisfactory)",
             r"\bSU2 (?:\w+ )?(?:confirm|prove|verif|support)\w*", r"\b(?:confirmed|proved|proven|verified|supported) (?:by|with) SU2",
             r"\baccurate\b[^.]*\|E\|", r"\bbecause \|E\|", rf"\b(?:caused by|due to|because of|explained by) (?:the )?(?:{_TUNNEL}|walls?)\b", r"\b(?:tunnel|walls?|mounting)(?: \w+)? (?:causes?|explains?)\b",
             r"\bcompl(?:y|ies|iant|iance)\b", r"\bconform(?:s|ing|ant)?\b", r"\bcertified\b", r"\bfirst\b[^.]{0,30}\bM6 data ?set", r"\bguarante\w*",
             r"\b(?:holds?|valid|appl(?:y|ies)) (?:at|for) (?:all|every|any) Mach",
             r"\b(?:excellent|outstanding|remarkabl\w*|impressive\w*|superb|robust\w*|powerful|state[- ]of[- ]the[- ]art|high[- ]fidelity|world[- ]class|"
             r"flawless|perfect|highly accurate|very accurate|cutting[- ]edge|seamless\w*)\b"]


class ReportError(ValueError):
    pass


def lint_template(text):
    """Digits outside placeholders that are not on the allow list."""
    bare = TOKEN.sub(lambda m: "\n" if "\n" in m[0] else " ", text)
    bare = re.sub(r"<!--.*?-->", " ", bare, flags=re.S)
    for a in ALLOWED:
        bare = re.sub(a, " ", bare, flags=re.M)
    return [f"line {i}: {line.strip()[:100]}" for i, line in enumerate(bare.splitlines(), 1) if re.search(r"\d", line)]


def lint_claims(text, plan_text=None):
    """Wordings of forbidden claims in a finished text, found also across line breaks. The plan's own words, quoted in the appendix, are left out."""
    if plan_text:
        text = text.replace(plan_text, "")
    parts, new = [], True
    for i, line in enumerate(text.splitlines(), 1):
        line = re.sub(r"^\s*(?:>\s*)+", "", line).strip()
        if line and not new and not re.match(r"[|#*!-]", line):
            parts[-1][1] += " " + line                     # the same paragraph goes on
        elif line:
            parts.append([i, line])
        new = not line or line.startswith(("|", "#", "!"))
    out = []
    for i, p in parts:
        p = re.sub(r"\s+", " ", re.sub("|".join(ACCEPTED + PATHS), " ", p, flags=re.I))
        out += [f"line {i}: '{m[0]}'" for f in FORBIDDEN if (m := re.search(f, p, re.I))]
    return out


def dig(J, path):
    o = J
    for k in path.split("."):
        if isinstance(o, dict) and k in o:
            o = o[k]
        elif isinstance(o, list) and k.isdigit() and int(k) < len(o):
            o = o[int(k)]
        else:
            raise ReportError(f"no entry '{path}' in validation.json")
    return o


def value(J, key, spec=None):
    if key not in J["values"]:
        raise ReportError(f"placeholder '{key}' is not a value of validation.json")
    v = J["values"][key]
    if v["value"] is None:
        if not v.get("status"):
            raise ReportError(f"value '{key}' is missing and has no status")
        return v["status"]
    x = v["value"]
    if isinstance(x, str) or spec is None:
        return tables.fmt(x)
    return tables.fmt(x, spec)


def why(J, key):
    v = J["values"].get(key)
    if v is None:
        raise ReportError(f"placeholder 'why:{key}' is not a value of validation.json")
    if v["value"] is not None or not v.get("status"):
        raise ReportError(f"placeholder 'why:{key}' asks for the reason of a value that exists or has no status")
    return v["status"].split(": ", 1)[-1]


def _figure(J, name, caption):
    f = next((x for x in J.get("figures", []) if x["name"] == name), None)
    if f is None:
        raise ReportError(f"figure '{name}' is not listed in validation.json")
    if f.get("skipped"):
        return f"*Figure \"{caption}\" not drawn: {f['skipped']}.*"
    note = f" {tables.fmt(f['note'])}" if f.get("note") else ""
    return f"![{caption}]({f['png']})\n\n*{caption}.{note}*"


def _comment(comments, cid, question):
    if cid not in comments:
        raise ReportError(f"comment id '{cid}' is not in comments.json")
    a = (comments.get(cid) or "").strip()
    if not a:                                     # the release check looks for this mark
        return f"> **OPEN COMMENT {cid}.** {question.strip()}\n>\n> *(open: to be answered by the author)*"
    return f"> **Comment {cid}.** *{question.strip()}*\n>\n> " + a.replace("\n", "\n> ")


def _parse(text):
    """Turn the template into a tree of strings, tokens and blocks."""
    parts, pos, stack = [[]], 0, []
    for m in TOKEN.finditer(text):
        parts[-1].append(text[pos:m.start()])
        pos = m.end()
        t = m[1].strip()
        if t.startswith("#"):
            stack.append((t[1:], []))
            parts.append([])
        elif t == "else":
            if not stack or stack[-1][1]:
                raise ReportError("{{else}} without an open block")
            stack[-1][1].append(parts.pop())
            parts.append([])
        elif t.startswith("/"):
            if not stack:
                raise ReportError(f"{{{{{t}}}}} closes nothing")
            cond, first = stack.pop()
            if cond.split(":", 1)[0] != t[1:]:
                raise ReportError(f"{{{{{t}}}}} closes a '{cond.split(':', 1)[0]}' block")
            last = parts.pop()
            yes, no = (first[0], last) if first else (last, [])
            parts[-1].append(("block", cond, yes, no))
        else:
            parts[-1].append(("token", t))
    if stack:
        raise ReportError(f"block '{stack[-1][0]}' is not closed")
    parts[-1].append(text[pos:])
    return parts[0]


def _condition(J, cond):
    kind, arg = cond.split(":", 1)
    if kind == "has":
        if arg not in J["values"]:
            raise ReportError(f"condition on unknown value '{arg}'")
        return J["values"][arg]["value"] is not None
    if kind == "status":
        tid, want = arg.split("=")
        t = next((x for x in J["targets"] if x["id"] == tid), None)
        if t is None:
            raise ReportError(f"condition on unknown target '{tid}'")
        return t["status"] in want.replace("_", " ").split(",")
    if kind == "true":
        try:
            return bool(dig(J, arg))
        except ReportError:
            return False
    raise ReportError(f"unknown condition '{cond}'")


def _render(J, comments, nodes):
    out = []
    for n in nodes:
        if isinstance(n, str):
            out.append(n)
        elif n[0] == "block":
            out.append(_render(J, comments, n[2] if _condition(J, n[1]) else n[3]))
        else:
            out.append(_token(J, comments, n[1]))
    return "".join(out)


def _token(J, comments, t):
    head, _, rest = t.partition("|")
    head, rest = head.strip(), rest.strip()
    if head.startswith("table:"):
        name = head[6:]
        fn = tables.CSV_TABLES.get(name) or getattr(tables, name, None)
        if fn is None:
            raise ReportError(f"unknown table '{name}'")
        r = fn(J)
        return tables.md(*r) if r[1] else "*(nothing to list yet)*"
    if head.startswith("text:"):
        v = dig(J, head[5:])
        if isinstance(v, list):
            return "\n".join(f"- {x}" for x in v)
        if v is None:
            raise ReportError(f"text '{head[5:]}' is empty")
        return str(v) if head == "text:plan_text" else tables.fmt(str(v))          # the plan is quoted letter by letter
    if head.startswith("why:"):
        return why(J, head[4:])
    if head.startswith("figure:"):
        return _figure(J, head[7:], rest)
    if head.startswith("comment:"):
        return _comment(comments, head[8:], rest)
    return value(J, head, rest or None)


def generate(J, template, comments):
    """The finished report text. Raises ReportError for an unknown placeholder, a typed number or a forbidden claim."""
    bad = lint_template(template)
    if bad:
        raise ReportError("numbers typed in the template: " + "; ".join(bad[:10]))
    template = MARK_LINE.sub(r"\1", re.sub(r"<!--.*?-->\s*", "", template, flags=re.S))
    text = _render(J, comments, _parse(template))
    left = TOKEN.findall(text)
    if left:
        raise ReportError(f"unresolved placeholders: {left[:5]}")
    text = re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"
    bad = lint_claims(text, J.get("plan_text"))
    if bad:
        raise ReportError("forbidden claims in the report: " + "; ".join(bad[:10]))
    return text


def open_comments(comments, template):
    ids = [t.split("|", 1)[0].strip()[8:] for t in TOKEN.findall(template) if t.strip().startswith("comment:")]
    return [i for i in ids if not (comments.get(i) or "").strip()]
