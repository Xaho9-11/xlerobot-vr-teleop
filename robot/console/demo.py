"""Demo Day show mode (demoday-console-spec.md section 7, 2026-12-09). Standard library only (tested without aiohttp).

- State in ~/fmp_data/demo_mode.json: {"on": bool, "greeting": "<episode id>" | null, "changed": time}. Kept on the
  server, so it survives a page reload and every screen shows the same thing.
- While it is on, only recordings whose participant is DEMO or P00 are visible anywhere in the console (episode list,
  trash, jobs, datasets, the /data/ files): filter_* below.
- purge(): permanently removes every recording whose meta.json participant is exactly "DEMO" (sessions and trash),
  plus the console's encode-job folders of those recordings and the teleoperation logs (~/fmp_logs/teleop_*.csv,
  which also hold the operator's motion) written while show mode was on. No trash, no backup (research line:
  visitors' recordings are not research data and are deleted the same day).
"""
import glob, json, os, shutil, time

DEMO = "DEMO"
SHOWN = ("DEMO", "P00")


class Demo:
    def __init__(self, data_root, trash_root, jobs_root, state_file, timing_log, logs_root=None):
        self.data, self.trash, self.jobs, self.logs = data_root, trash_root, jobs_root, logs_root
        self.state_file, self.timing_log = state_file, timing_log
        self._meta_cache = {}

    # ------------------------------------------------------------------ state
    def state(self):
        try:
            s = json.load(open(self.state_file))
        except (OSError, ValueError):
            s = {}
        return dict(on=bool(s.get("on")), greeting=s.get("greeting"), changed=s.get("changed"),
                    periods=s.get("periods") or [])

    def set(self, **kw):
        s = self.state()
        if "on" in kw and bool(kw["on"]) != s["on"]:  # periods with show mode on: their teleop logs are purged too
            if kw["on"]:
                s["periods"].append([time.time(), None])
            elif s["periods"] and s["periods"][-1][1] is None:
                s["periods"][-1][1] = time.time()
        for k in ("on", "greeting"):
            if k in kw:
                s[k] = bool(kw[k]) if k == "on" else (str(kw[k]) if kw[k] else None)
        s["changed"] = time.time()
        os.makedirs(os.path.dirname(self.state_file), exist_ok=True)
        tmp = self.state_file + ".tmp"
        json.dump(s, open(tmp, "w"), indent=1)
        os.replace(tmp, self.state_file)
        return self.state()

    @property
    def on(self):
        return self.state()["on"]

    # ------------------------------------------------------------------ visibility
    def participant_of(self, ep_dir):
        p = os.path.join(ep_dir, "meta.json")
        try:
            mt = os.path.getmtime(p)
        except OSError:
            return None
        hit = self._meta_cache.get(p)
        if hit and hit[0] == mt:
            return hit[1]
        try:
            who = json.load(open(p)).get("participant")
        except (OSError, ValueError):
            who = None
        self._meta_cache[p] = (mt, who)
        return who

    def visible(self, participant):
        return (not self.on) or participant in SHOWN

    def data_path_allowed(self, rel):
        """a /data/<session>/<episode>/... request; while on, only DEMO / P00 recordings"""
        if not self.on:
            return True
        parts = [p for p in rel.replace("\\", "/").split("/") if p]
        if len(parts) < 2:
            return False
        d = os.path.realpath(os.path.join(self.data, parts[0], parts[1]))
        if not d.startswith(os.path.realpath(self.data) + os.sep):
            return False
        return self.participant_of(d) in SHOWN

    def filter_episodes(self, eps):
        return eps if not self.on else [e for e in eps if e.get("participant") in SHOWN]

    def filter_trash(self, eps, trash_root):
        if not self.on:
            return eps
        return [e for e in eps if self.participant_of(os.path.join(trash_root, e["id"])) in SHOWN]

    def _job_participants(self, j):
        eps = [j["episode"]] if j.get("episode") else list(j.get("episodes") or [])
        return [self.participant_of(os.path.join(self.data, e)) for e in eps]

    def filter_jobs(self, jobs):
        """while on: only encode jobs of DEMO / P00 recordings (export and training name other sessions)"""
        if not self.on:
            return jobs
        out = []
        for j in jobs:
            ps = self._job_participants(j)
            if j.get("kind") == "encode" and ps and all(p in SHOWN for p in ps):
                out.append(j)
        return out

    def filter_datasets(self, ds):
        return ds if not self.on else []

    # ------------------------------------------------------------------ permanent delete
    def _demo_dirs(self, root):
        out = []
        if not os.path.isdir(root):
            return out
        for s in sorted(os.listdir(root)):
            sd = os.path.join(root, s)
            if not os.path.isdir(sd):
                continue
            for e in sorted(os.listdir(sd)):
                d = os.path.join(sd, e)
                try:
                    who = json.load(open(os.path.join(d, "meta.json"))).get("participant")
                except (OSError, ValueError):
                    continue
                if who == DEMO:  # exactly; "demo", "DEMO1", "TEST_USER" are not touched
                    out.append(d)
        return out

    def _demo_jobs(self, ids):
        out = []
        if not os.path.isdir(self.jobs):
            return out
        for jid in sorted(os.listdir(self.jobs)):
            try:
                j = json.load(open(os.path.join(self.jobs, jid, "job.json")))
            except (OSError, ValueError):
                continue
            if j.get("kind") == "encode" and str(j.get("episode", "")).replace("\\", "/") in ids:
                out.append(os.path.join(self.jobs, jid))
        return out

    def _demo_teleop_logs(self):
        """teleop_YYYYmmdd_HHMMSS.csv started inside a show-mode period"""
        if not self.logs:
            return []
        periods = [(a, b if b is not None else time.time()) for a, b in self.state()["periods"]]
        out = []
        for f in sorted(glob.glob(os.path.join(self.logs, "teleop_*.csv"))):
            try:
                t = time.mktime(time.strptime(os.path.basename(f)[7:22], "%Y%m%d_%H%M%S"))
            except ValueError:
                continue
            if any(a - 1 <= t <= b + 1 for a, b in periods):   # file names have whole seconds
                out.append(f)
        return out

    def _targets(self, recording=None):
        rec = self._demo_dirs(self.data)
        if recording:
            rec = [d for d in rec if os.path.relpath(d, self.data) != recording]
        tr = self._demo_dirs(self.trash)
        jobs = self._demo_jobs({os.path.relpath(d, self.data).replace(os.sep, "/") for d in rec})
        return rec, tr, jobs, self._demo_teleop_logs()

    def purge_preview(self, recording=None):
        rec, tr, jobs, logs = self._targets(recording)
        size = sum(os.path.getsize(os.path.join(r, f)) for d in rec + tr for r, _, fs in os.walk(d) for f in fs)
        return dict(recordings=[os.path.relpath(d, self.data) for d in rec],
                    trash=[os.path.relpath(d, self.trash) for d in tr],
                    jobs=[os.path.basename(j) for j in jobs], teleop_logs=[os.path.basename(f) for f in logs],
                    count=len(rec) + len(tr), mb=round(size / 1e6, 1))

    def purge(self, expect_count=None, recording=None):
        """delete every DEMO recording for good. expect_count: the number the user confirmed (refuse if it changed);
        recording: the episode id being recorded right now (never deleted)"""
        rec, tr, jobs, logs = self._targets(recording)
        if expect_count is not None and int(expect_count) != len(rec) + len(tr):
            raise ValueError("录制条数和确认时不同，请重新确认")
        removed = []
        for d in rec + tr:
            if self.participant_of(d) != DEMO:   # checked again right before deleting
                continue
            shutil.rmtree(d)
            removed.append(d)
            try:
                os.rmdir(os.path.dirname(d))     # the session folder, if now empty
            except OSError:
                pass
        for j in jobs:
            shutil.rmtree(j, ignore_errors=True)
        for f in logs:
            os.remove(f)
        self._meta_cache.clear()
        return dict(removed=len(removed), jobs=len(jobs), teleop_logs=len(logs))

    # ------------------------------------------------------------------ timing (spec: end of recording -> card)
    def log_timing(self, episode, seconds, ok, note=""):
        os.makedirs(os.path.dirname(self.timing_log), exist_ok=True)
        with open(self.timing_log, "a") as f:
            f.write(json.dumps(dict(at=time.strftime("%Y-%m-%d %H:%M:%S"), episode=episode,
                                    seconds=round(float(seconds), 2), ok=bool(ok), note=str(note)[:200])) + "\n")
