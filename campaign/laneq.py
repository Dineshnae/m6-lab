#!/usr/bin/env python3
"""One production lane that takes its next case from a shared list. Python standard library only; runs on a machine.

    laneq.py <list> [--cores 4] [--after <queue job>] [--first <entry>]

Several lanes may read the same list: none stands idle while the list has entries, and the order can be changed while they
run. List, one entry per line, lines starting with # are ignored:

    hisa_g2_m07071_a0521_swp        case of the public table, run by prelane.py
    hidden h03                      hidden case by number, run by prelane.py --hidden
    job <name> <script>             any other 4-core job: the script goes to the queue as it is

The lane removes the line it takes (under a lock) and notes it with the time in <list>.taken. With an empty list it looks
again every 30 seconds. ~/m6/runs/campaign/STOP_PRELANE ends every lane after its current case, STOP_LANES too.
Change the list with "laneq.py <list> --put <entry> ..." (at the end), "--top <entry> ..." (at the front), "--drop <entry> ..."
and "--show"; these use the same lock.
"""
import fcntl
import os
import subprocess
import sys
import time

M6 = os.path.expanduser("~/m6")
HERE = os.path.dirname(os.path.abspath(__file__))


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def say(*a):
    print(now(), *a, flush=True)


class Locked:
    """The list, read and written under a lock."""

    def __init__(self, path):
        self.path = path

    def __enter__(self):
        self.lock = open(self.path + ".lock", "w")
        fcntl.flock(self.lock, fcntl.LOCK_EX)
        self.lines = open(self.path).read().splitlines() if os.path.exists(self.path) else []
        return self

    def save(self):
        tmp = self.path + ".tmp"
        with open(tmp, "w") as f:
            f.write("".join(x + "\n" for x in self.lines))
        os.replace(tmp, self.path)

    def __exit__(self, *a):
        self.lock.close()


def take(path):
    with Locked(path) as q:
        for k, x in enumerate(q.lines):
            if x.strip() and not x.strip().startswith("#"):
                del q.lines[k]
                q.save()
                with open(path + ".taken", "a") as f:
                    f.write(f"{now()} {x.strip()}\n")
                return x.strip()
    return None


def job(name, script, cores):
    logs = f"{M6}/logs"
    for e in ("done", "tsp", "pid", "log"):
        if os.path.exists(f"{logs}/{name}.{e}"):
            os.remove(f"{logs}/{name}.{e}")
    p = subprocess.run([f"{M6}/bin/m6q", "submit", name, str(cores)], input=open(os.path.expanduser(script)).read(), text=True,
                       capture_output=True, timeout=600)
    if p.returncode:
        return say(name, "queue refused:", (p.stderr or p.stdout).strip()[:300])
    say(name, "queued")
    while not os.path.exists(f"{logs}/{name}.done"):
        time.sleep(5)
    say(name, "exit", open(f"{logs}/{name}.done").read().strip())


def run(entry, cores):
    w = entry.split()
    if w[0] == "job":
        return job(w[1], w[2], cores)
    a = [sys.executable, f"{HERE}/prelane.py", "--cores", str(cores)]
    a += ["--hidden", w[1]] if w[0] == "hidden" else [w[0]]
    p = subprocess.run(a)
    if p.returncode:
        say(entry, "lane driver ended with", p.returncode)


def main():
    a = sys.argv[1:]
    path = os.path.expanduser(a[0])
    opt = lambda k, d=None: a[a.index(k) + 1] if k in a else d
    for k in ("--put", "--top", "--drop"):
        if k in a:
            new = a[a.index(k) + 1:]
            with Locked(path) as q:
                q.lines = [x for x in q.lines if x.strip() not in new]
                q.lines = q.lines + new if k == "--put" else new + q.lines if k == "--top" else q.lines
                q.save()
            a.append("--show")
    if "--show" in a:
        with Locked(path) as q:
            print("\n".join(q.lines))
        return
    cores = int(opt("--cores", 4))
    if opt("--after"):
        say("waiting for", opt("--after"))
        while not os.path.exists(f"{M6}/logs/{opt('--after')}.done"):
            time.sleep(5)
        time.sleep(2)
    entry, idle = opt("--first"), False
    while True:
        if any(os.path.exists(f"{M6}/runs/campaign/{x}") for x in ("STOP_PRELANE", "STOP_LANES")):
            return say("stop file found, lane ends")
        entry = entry or take(path)
        if entry:
            say("next:", entry)
            run(entry, cores)
            entry, idle = None, False
        else:
            if not idle:
                say("list empty, waiting")
            idle = True
            time.sleep(30)


if __name__ == "__main__":
    main()
