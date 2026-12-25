#!/usr/bin/env python3
"""Tests of runner.py with stand-ins for the queue, the solver scripts and m6lab. Runs on Linux in about two minutes, uses no
solver and no queue slot:  python3 campaign/test_runner.py"""
import csv
import json
import os
import re
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import make_cases  # noqa: E402

T = tempfile.mkdtemp(prefix="m6runner_")
FAKES = {
    "bin/m6q": """#!/usr/bin/env bash
L=%(T)s/logs; case $1 in
submit) cat > $L/$2.sh; echo 1 > $L/$2.tsp
  setsid bash -c "echo \\$\\$ > $L/$2.p; mv $L/$2.p $L/$2.pid; bash $L/$2.sh > $L/$2.log 2>&1; echo \\$? > $L/$2.d; mv $L/$2.d $L/$2.done" > /dev/null 2>&1 < /dev/null & ;;
state) if [ -f $L/$2.done ]; then echo "FINISHED exit=0"; elif [ ! -f $L/$2.pid ]; then [ -f $L/$2.tsp ] && echo QUEUED || echo "NOT RUNNING"
  elif kill -0 $(cat $L/$2.pid) 2>/dev/null; then echo RUNNING; else echo "NOT RUNNING"; fi ;; esac
""",
    "hisa/make_case.py": """import argparse, json, os, sys
p = argparse.ArgumentParser()
for o in "grid mach alpha re re-length T-inf tag cores max-iter start out from cfl-max cfl-init behave".split(): p.add_argument("--" + o)
a = p.parse_args()
L = {"root": 0.810491484086, "mac": 0.64607}.get(a.re_length) or float(a.re_length)
c = f"{a.out}/hisa_{a.grid}_m{round(float(a.mach)*10000):05d}_a{round(float(a.alpha)*100):04d}_{a.tag}"
os.makedirs(c)
json.dump(dict(grid_id=a.grid, condition=dict(mach=float(a.mach), alpha_deg=float(a.alpha), re=float(a.re), re_length_m=L, T_inf=float(a.T_inf)),
     start={"type": a.start, "from": os.path.basename(a.__dict__["from"] or "")}, numerics=dict(cfl_max=float(a.cfl_max or 20)), behave=a.behave), open(c + "/conditions.json", "w"))
""",
    "hisa/run_case.sh": """b=$(python3 -c 'import json;print(json.load(open("conditions.json"))["behave"])'); n=$(ls -d [1-9]* 2>/dev/null | sort -n | tail -1); n=$((${n:-0}+100))
sleep 2; [ "$b" = slow ] && sleep 6; [ "$b" = nosummary ] && exit 1; s=converged; cl=0.25; rc=0
[ "$b" = never ] && s=not_converged; [ "$b" = second ] && [ $n = 100 ] && s=not_converged; [ "$b" = crash ] && { s=failed; rc=1; }; [ "$b" = nan ] && cl=NaN
rm -rf [1-9]*; mkdir $n; touch $n/U
echo "{\\"status\\":\\"$s\\",\\"iterations\\":$n,\\"run\\":{\\"wall_time_s\\":2},\\"coefficients_last\\":{\\"CL\\":$cl,\\"CD\\":0.02,\\"CMy\\":-0.1}}" > run_summary.json; exit $rc
""",
    "venv/bin/m6lab": """#!/usr/bin/env python3
import json, os, sys
a = sys.argv; o = a[a.index("--out") + 1]; os.makedirs(o); json.dump(dict(case_id=a[a.index("--case-id") + 1], coefficients=dict(CL=0.25, CD=0.02, CMy=-0.1)), open(o + "/case.json", "w"))
""",
    # m6lab's id check refuses s35_*; index_map.py fails for Mach 0.79
    "venv/bin/python": "#!/usr/bin/env bash\ncase \"$1$4$3\" in *s35_*) exit 1;; esac; case \"$2\" in *m07900*) echo bad >&2; exit 1;; esac\n",
    "wrap.py": """import sys; sys.path.insert(0, %(H)r); import runner as r
r.M6 = %(T)r; r.M6Q = r.M6 + "/bin/m6q"; r.LOGS = r.M6 + "/logs"; r.HISA = r.M6 + "/hisa"; r.GRIDS = r.M6 + "/grids"; r.REPO = r.M6 + "/repo"; r.POLL = 1
r.Runner.fix_slots = lambda s: None; r.main()
"""}
for n, t in FAKES.items():
    os.makedirs(os.path.dirname(f"{T}/{n}"), exist_ok=True)
    open(f"{T}/{n}", "w").write(t.replace("%(T)s", T).replace("%(T)r", repr(T)).replace("%(H)r", repr(HERE)))
    os.chmod(f"{T}/{n}", 0o755)
make_cases.LIMITS["s35_t1"] = make_cases.LIMITS["g1"]                # a grid whose name has an underscore; the campaign table does not use it
for g in ("g1", "g2", "s35_t1"):
    os.makedirs(f"{T}/grids/{g}")
    open(f"{T}/grids/{g}/surface.npz", "w").close()
os.makedirs(f"{T}/logs")
os.makedirs(f"{T}/repo/data/exp")
open(f"{T}/repo/data/exp/agard_ar138_m6.csv", "w").close()


STARTED = []


def kill_job(job, limit=60):
    """Cuts a job of the stand-in queue off, as soon as it has started."""
    f, t = f"{T}/logs/{job}.pid", time.time()
    while not os.path.exists(f):
        assert time.time() - t < limit, f"{job} has not started"
        time.sleep(0.1)
    os.killpg(int(open(f).read()), 9)


class Bench:
    def __init__(self, name):
        self.root, self.t, self.h = f"{T}/{name}", make_cases.Table(), make_cases.Table()
        os.makedirs(self.root)

    def add(self, prio, mach, behave="ok", table=None, grid="g1", **k):
        t = table or self.t
        k = {**dict(alpha=3.0, tag="swp", re=11.72e6, re_length="mac"), **k}
        cid = t.add("A", grid, mach, **k)
        t.rows[-1].update(priority=prio, machine=2, make_args=f"--behave {behave}")
        return cid

    def write(self):
        for n, t in (("a", self.t), ("b", self.h)):
            with open(f"{self.root}/{n}.csv", "w", newline="") as f:
                w = csv.DictWriter(f, make_cases.COLUMNS, lineterminator="\n")
                w.writeheader()
                w.writerows(t.rows)

    def start(self, *a):
        STARTED.append(subprocess.Popen([sys.executable, f"{T}/wrap.py", "--root", self.root, "run", "--machine", "2", "--tables",
                                 f"{self.root}/a.csv,{self.root}/b.csv", *a], stdout=subprocess.DEVNULL))
        return STARTED[-1]

    def call(self, *a):
        p = subprocess.run([sys.executable, f"{T}/wrap.py", "--root", self.root, *a], capture_output=True, text=True)
        assert p.returncode == 0, p.stderr
        return p.stdout

    def results(self, path="campaign/results.csv"):
        with open(f"{self.root}/{path}", newline="") as f:
            return {r["case_id"]: r for r in csv.DictReader(f)}

    def log(self):
        f = f"{self.root}/campaign/runner.log"
        return open(f).read() if os.path.exists(f) else ""

    def wait_for(self, text, limit=60):
        t = time.time()
        while text not in self.log():
            assert time.time() - t < limit, f"'{text}' did not appear:\n{self.log()}"
            time.sleep(0.3)


def test_outcomes_and_privacy():
    b = Bench("outcomes")
    ok, sec, nev = b.add(1, 0.70), b.add(2, 0.71, "second", start="nearest"), b.add(3, 0.72, "never", start="nearest")
    cr, na, no = b.add(4, 0.73, "crash", start="nearest"), b.add(5, 0.74, "nan"), b.add(6, 0.75, "nosummary")
    aft = b.add(7, 0.735, start="nearest")
    hid = b.add(0, 0.7123, table=b.h, alpha=1.23)
    s35 = b.add(1, 0.7234, table=b.h, alpha=2.34, grid="s35_t1", tag="scn_c1")
    b.write()
    assert b.start().wait(180) == 0
    r = b.results()
    assert set(r) == {ok, sec, nev, cr, na, no, aft}
    assert [r[k]["status"] for k in (ok, sec, nev, cr, na, no)] == ["converged"] * 2 + ["not_converged"] + ["failed"] * 3
    assert (r[sec]["runs"], r[nev]["runs"], r[cr]["runs"], r[cr]["cold_retries"]) == ("2", "2", "2", "1")
    # the hidden case at M 0.7123 is nearest to M 0.71 and 0.72, but a public case must not use or name it
    assert (r[sec]["start_used"], r[sec]["start_source"], r[aft]["start_source"]) == ("warm", ok, nev)
    assert "cfd" not in r[cr]["notes"] and "cfl_max 10" in r[cr]["notes"] and r[ok]["post"] == "ok"
    h = b.results("hidden/results_hidden.csv")
    assert set(h) == {hid, s35} and all(x["post"] == "ok" for x in h.values())
    assert json.load(open(f"{b.root}/hidden/cases/{s35}/case.json"))["case_id"] == s35
    out = b.log() + b.call("status") + b.call("run", "--machine", "2", "--tables", f"{b.root}/a.csv,{b.root}/b.csv", "--dry-run")
    for root, _, files in os.walk(b.root):
        if "/hidden" not in root:
            out += root + "".join(files) + "".join(open(f"{root}/{f}", errors="replace").read() for f in files if f != "b.csv")
    for f in os.listdir(f"{T}/logs"):
        out += f + open(f"{T}/logs/{f}", errors="replace").read()
    out = re.sub(r"pid\W{0,3}\d+", "pid", out)                            # a process number can hold the same digits by chance
    for s in ("7123", "0123", "7234", "0234", "1.23", "2.34"):
        assert s not in out, f"hidden value {s} is visible outside the hidden folder"
    b.call("redo", ok)
    assert b.start().wait(60) == 0 and "forgotten on request" in b.log() and b.results()[ok]["status"] == "converged"


def test_kill_and_lanes():
    b = Bench("lanes")
    a = b.add(1, 0.80, "slow")
    m = b.add(2, 0.80, start="mapped", start_from=a, grid="g2")          # must wait for a although a lane is free
    c, d = b.add(3, 0.81, "slow"), b.add(4, 0.82)
    b.write()
    p = b.start("--lanes", "2")
    b.wait_for(f"{c}: queued")
    q = subprocess.run([sys.executable, f"{T}/wrap.py", "--root", b.root, "run", "--machine", "2"], capture_output=True)
    assert q.returncode and b"already alive" in q.stderr
    p.kill()
    p.wait()
    # the job of c is cut off as well, that of a goes on without a runner
    kill_job(f"camptest_m2_{c}_1")
    b.t.rows[-1]["priority"] = 0
    b.write()
    assert b.start("--lanes", "2").wait(120) == 0
    r = b.results()
    assert {k: v["status"] for k, v in r.items()} == dict.fromkeys((a, m, c, d), "converged")
    assert (r[a]["runs"], r[a]["interruptions"], r[c]["interruptions"], r[m]["start_used"], r[m]["start_source"]) == ("1", "0", "1", "mapped", a)
    assert b.log().index(f"{d}: block") < b.log().index(f"{m}: block")


def test_adoption_stop_and_restart():
    b = Bench("adopt")
    fin, half, live, oth, new = (b.add(k + 2, 0.85 + k / 100, x) for k, x in enumerate(("ok", "never", "slow", "ok", "ok")))
    first = b.add(1, 0.84)
    b.write()
    rows = {r["case_id"]: r for r in b.t.rows}
    runs = f"{b.root}/runs"
    for c in (fin, half, live, oth):
        r = rows[c]
        subprocess.run([sys.executable, f"{T}/hisa/make_case.py", *"--grid g1 --re 1.172e7 --re-length mac --T-inf 300 --tag swp --start cold".split(),
                        "--mach", r["mach"] if c != oth else "0.88", "--alpha", r["alpha_deg"] if c != oth else "3.00", "--out", runs, *r["make_args"].split()], check=True)
        json.dump(dict(planned="nearest", used="warm", source="xyz", reason="lane"), open(f"{runs}/{c}/prelane.json", "w"))
        if c in (fin, half):
            subprocess.run(["bash", f"{T}/hisa/run_case.sh"], cwd=f"{runs}/{c}", check=True)
    j = json.load(open(f"{runs}/{oth}/conditions.json"))
    j["condition"]["re"] = 5e6
    json.dump(j, open(f"{runs}/{oth}/conditions.json", "w"))
    subprocess.run([f"{T}/bin/m6q", "submit", f"pre_{live}_1", "1"], input=f"cd {runs}/{live} && bash {T}/hisa/run_case.sh", text=True, check=True)
    hid = b.add(0, 0.8642, "slow", table=b.h, alpha=1.23)
    b.write()
    hr = f"{b.root}/hidden/runs"
    os.makedirs(hr)
    subprocess.run([sys.executable, f"{T}/hisa/make_case.py", *"--grid g1 --re 1.172e7 --re-length mac --T-inf 300 --tag swp --start cold --mach 0.8642 --alpha 1.23 --behave slow".split(), "--out", hr], check=True)
    os.rename(f"{hr}/{hid}", f"{hr}/h01")                          # the lanes name private rows by number
    subprocess.run([f"{T}/bin/m6q", "submit", "pre_h01_1", "1"], input=f"cd {hr}/h01 && bash {T}/hisa/run_case.sh", text=True, check=True)
    p = b.start()
    b.wait_for("hidden p01: adopted while")
    assert "8642" not in b.log() + b.call("status")
    b.wait_for(f"{fin}: DONE")
    open(f"{b.root}/campaign/STOP", "w").close()
    assert p.wait(60) == 0 and "STOP file found" in b.log() and new not in b.results()
    os.remove(f"{b.root}/campaign/STOP")
    s = json.load(open(f"{b.root}/campaign/state.json"))         # as after a machine restart: job unknown, other boot id
    assert b.start().wait(120) == 0 and s["cases"][fin]["phase"] == "final"
    r = b.results()
    assert (r[fin]["runs"], r[half]["runs"], r[live]["runs"], r[oth]["runs"], r[new]["runs"]) == ("1", "2", "1", "1", "1")
    assert (r[fin]["start_source"], r[half]["status"], r[live]["status"]) == ("xyz", "not_converged", "converged")
    assert os.path.exists(f"{runs}/{oth}.old1/conditions.json") and b.log().index(f"{live}: DONE") < b.log().index(f"{first}: block")


def test_restart_of_machine():
    b = Bench("boot")
    a = b.add(1, 0.90, "slow")
    b.write()
    p = b.start()
    b.wait_for(f"{a}: queued")
    p.kill()
    p.wait()
    f = f"{b.root}/campaign/state.json"
    s = json.load(open(f))
    s["cases"][a]["boot"] = "another boot"
    kill_job(f"camptest_m2_{a}_1")
    json.dump(s, open(f, "w"))
    assert b.start().wait(60) == 0
    r = b.results()[a]
    assert (r["status"], r["interruptions"]) == ("converged", "1") and "salvage.sh" in open(f"{T}/logs/camptest_m2_{a}_2.sh").read()


def test_mapping_failure_and_fast_settings():
    b = Bench("map")
    a = b.add(1, 0.79)
    m = b.add(2, 0.79, start="mapped", start_from=a, grid="g2")
    c = b.add(3, 0.78, "crash --cfl-init 1.0 --cfl-max 50")
    b.write()
    assert b.start().wait(90) == 0
    r = b.results()
    assert (r[m]["status"], r[m]["start_used"], r[m]["cold_retries"]) == ("converged", "cold", "0") and "index mapping failed" in r[m]["notes"]
    assert "retried cold with cfl_max 20" in r[c]["notes"] and r[c]["status"] == "failed"
    assert json.load(open(f"{b.root}/runs/{c}.failed2/conditions.json"))["numerics"]["cfl_max"] == 20


def test_copied_source():
    b = Bench("copied")
    src, a = b.add(1, 0.92), b.add(2, 0.93, start="nearest")
    b.t.rows[0]["machine"] = 1                                     # computed on the other machine, folder copied here
    b.write()
    d = f"{b.root}/runs/{src}"
    subprocess.run([sys.executable, f"{T}/hisa/make_case.py", *"--grid g1 --re 1.172e7 --re-length mac --T-inf 300 --tag swp --start cold --mach 0.92 --alpha 3 --behave ok".split(),
                    "--out", f"{b.root}/runs"], check=True)
    subprocess.run(["bash", f"{T}/hisa/run_case.sh"], cwd=d, check=True)
    assert b.start().wait(60) == 0
    r = b.results()
    assert set(r) == {a} and r[a]["start_source"] == src and os.path.exists(f"{d}/100/U")


def test_bad_tables():
    b = Bench("tables")
    a = b.add(1, 0.91)
    b.write()
    good = open(f"{b.root}/a.csv").read()
    open(f"{b.root}/a.csv", "w").write("case_id,block\nx,y\n")
    p = b.start()
    b.wait_for("lacks the columns")
    open(f"{b.root}/a.csv", "w").write(good + "rubbish\n" + good.splitlines()[1].replace("0.9100", "abc") + "\n")
    assert p.wait(60) == 0 and b.results()[a]["status"] == "converged" and b.log().count("malformed") == 2


if __name__ == "__main__":
    bad = 0
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            t = time.time()
            try:
                f()
                print(f"passed {n} ({time.time() - t:.0f} s)")
            except Exception as e:
                bad += 1
                import traceback
                traceback.print_exc()
                print(f"FAILED {n}: {e}")
    for p in STARTED:
        if p.poll() is None:
            p.kill()
    print("folder:", T)
    sys.exit(bad)
