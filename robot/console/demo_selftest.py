"""Self-test of demo.py (2026-12-09, spec section 7 acceptance for M1) on mock data in a temp folder:
P00, TEST_USER and DEMO recordings (+ a DEMO and a TEST_USER one in the trash, a look-alike "demo" participant, encode jobs and
teleop logs). Checks: with show mode on only DEMO / P00 are visible (episodes, trash, jobs, datasets, /data/ files);
the permanent delete removes exactly the DEMO recordings, their jobs and the show-mode teleop logs, and leaves every
other file byte-identical. Usage: python demo_selftest.py"""
import hashlib, json, os, sys, tempfile, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from demo import Demo

fails = 0


def check(ok, what):
    global fails
    print(("PASS  " if ok else "FAIL  ") + what)
    fails += 0 if ok else 1


def make_ep(root, session, ep, who):
    d = os.path.join(root, session, ep)
    os.makedirs(os.path.join(d, "encoding"))
    os.makedirs(os.path.join(d, "preview"))
    json.dump(dict(participant=who, scenario="s", t_start=time.time(), t_end=time.time() + 60), open(os.path.join(d, "meta.json"), "w"))
    for f, n in (("robot.csv", 2000), ("events.jsonl", 100), ("cam_head.mp4", 5000), ("encoding/encoding.json", 300),
                 ("preview/head.jpg", 400)):
        open(os.path.join(d, f), "wb").write(os.urandom(n))
    return d


def tree_hash(root):
    h = {}
    for r, _, fs in os.walk(root):
        for f in fs:
            p = os.path.join(r, f)
            h[os.path.relpath(p, root)] = hashlib.md5(open(p, "rb").read()).hexdigest()
    return h


with tempfile.TemporaryDirectory() as tmp:
    data, trash, jobs, logs = (os.path.join(tmp, x) for x in ("sessions", "trash", "jobs", "logs"))
    os.makedirs(jobs); os.makedirs(logs)
    p00 = make_ep(data, "SYNTHETIC_P00", "001_greeting_v1", "P00")
    test_user = make_ep(data, "SYNTHETIC_TEST_USER", "001_S1_v1", "TEST_USER")
    dm1 = make_ep(data, "SYNTHETIC_DEMO", "001_demoday_v1", "DEMO")
    dm2 = make_ep(data, "SYNTHETIC_DEMO", "002_demoday_v2", "DEMO")
    look = make_ep(data, "SYNTHETIC_demox", "001_x_v1", "demo")          # not exactly DEMO: must stay
    tdm = make_ep(trash, "SYNTHETIC_DEMO", "003_demoday_v3__trashed_x", "DEMO")
    tp1 = make_ep(trash, "SYNTHETIC_TEST_USER", "009_S1_v9__trashed_x", "TEST_USER")
    for jid, ep in (("j1_encode", "SYNTHETIC_DEMO/001_demoday_v1"), ("j2_encode", "SYNTHETIC_TEST_USER/001_S1_v1"),
                    ("j3_encode", "SYNTHETIC_P00/001_greeting_v1")):
        os.makedirs(os.path.join(jobs, jid))
        json.dump(dict(id=jid, kind="encode", episode=ep, title="编码重建 " + ep), open(os.path.join(jobs, jid, "job.json"), "w"))
    D = Demo(data, trash, jobs, os.path.join(tmp, "demo_mode.json"), os.path.join(logs, "demo_timing.log"), logs)

    # teleop logs: one before show mode, one during
    before = os.path.join(logs, "teleop_20200101_120000.csv"); open(before, "w").write("t\n")
    check(D.state()["on"] is False, "show mode off by default")
    D.set(on=True)
    during = os.path.join(logs, time.strftime("teleop_%Y%m%d_%H%M%S.csv")); open(during, "w").write("t\n")
    check(D.state()["on"] and Demo(data, trash, jobs, os.path.join(tmp, "demo_mode.json"), "", logs).on,
          "show mode persists (read back from the state file)")

    eps = [dict(id=os.path.relpath(d, data), participant=w) for d, w in ((p00, "P00"), (test_user, "TEST_USER"), (dm1, "DEMO"), (dm2, "DEMO"), (look, "demo"))]
    vis = D.filter_episodes(eps)
    check(sorted(e["participant"] for e in vis) == ["DEMO", "DEMO", "P00"], "episode list: only DEMO and P00")
    tr = [dict(id=os.path.relpath(d, trash)) for d in (tdm, tp1)]
    check([e["id"] for e in D.filter_trash(tr, trash)] == [os.path.relpath(tdm, trash)], "trash list: TEST_USER hidden")
    js = [json.load(open(os.path.join(jobs, j, "job.json"))) for j in sorted(os.listdir(jobs))]
    check(sorted(j["id"] for j in D.filter_jobs(js)) == ["j1_encode", "j3_encode"], "job list: TEST_USER job hidden")
    check(D.filter_datasets([dict(name="x")]) == [], "datasets hidden")
    check(not D.data_path_allowed("SYNTHETIC_TEST_USER/001_S1_v1/cam_head.mp4"), "/data/ file of TEST_USER refused")
    check(not D.data_path_allowed("SYNTHETIC_TEST_USER/../SYNTHETIC_TEST_USER/001_S1_v1/robot.csv"), "/data/ path trick refused")
    check(D.data_path_allowed("SYNTHETIC_DEMO/001_demoday_v1/robot.csv"), "/data/ file of DEMO served")
    check(D.data_path_allowed("SYNTHETIC_P00/001_greeting_v1/robot.csv"), "/data/ file of P00 served")

    keep_before = {k: v for k, v in tree_hash(tmp).items()
                   if not any(x in k for x in ("_DEMO", "j1_encode", os.path.basename(during), "demo_mode.json"))}
    pv = D.purge_preview()
    check(pv["count"] == 3 and len(pv["recordings"]) == 2 and len(pv["trash"]) == 1, f"preview lists 3 DEMO recordings ({pv['count']})")
    check(pv["jobs"] == ["j1_encode"] and pv["teleop_logs"] == [os.path.basename(during)], "preview lists the DEMO job and the show-mode teleop log")
    try:
        D.purge(expect_count=2); check(False, "purge refused when the confirmed count differs")
    except ValueError:
        check(True, "purge refused when the confirmed count differs")
    r = D.purge(expect_count=3)
    check(r["removed"] == 3 and r["jobs"] == 1 and r["teleop_logs"] == 1, f"purge removed 3 recordings, 1 job, 1 teleop log ({r})")
    check(not any(os.path.exists(d) for d in (dm1, dm2, tdm)) and not os.path.exists(os.path.join(data, "SYNTHETIC_DEMO")),
          "DEMO directories (and the empty session folder) are gone, nothing moved to trash")
    after = tree_hash(tmp)
    same = all(after.get(k) == v for k, v in keep_before.items())
    check(same and len([k for k in after if ("_P0" in k or "_TEST_USER" in k) or "_demo" in k]) == len([k for k in keep_before if ("_P0" in k or "_TEST_USER" in k) or "_demo" in k]),
          "P00, TEST_USER, the look-alike 'demo' and their trash/jobs are byte-identical, file counts unchanged")
    check(os.path.exists(before), "teleop log from before show mode kept")
    D.set(on=False)
    check(len(D.filter_episodes(eps)) == 5, "show mode off: every recording visible again")

print("\n" + ("ALL PASS" if not fails else f"{fails} FAILED"))
sys.exit(1 if fails else 0)
