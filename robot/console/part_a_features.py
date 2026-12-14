"""RQ2 feature table for the final takes (analysis-plan section 4; 2026-12-07, research line).

One row per final take, computed from the frozen encoding outputs only (encoding.json, report.json "original",
cycles.json, head_events.json) and robot.csv (commanded joints, as the encoding). Nothing is written into the
episode folders. Output: CSV on stdout.

    python part_a_features.py [--repeats] > features.csv   (--repeats: the repeat takes instead of the finals)
"""
import csv, glob, json, os, sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import encoding as E  # noqa: E402

D = os.path.expanduser("~/fmp_data/sessions")
PH = ("Reach", "Approach", "Place", "Retreat")


def main():
    out = []
    for m in sorted(glob.glob(os.path.join(D, "*", "*", "meta.json"))):
        meta = json.load(open(m)); ep = os.path.dirname(m)
        p = meta.get("participant", "").upper()
        want = "repeat_of_final" if "--repeats" in sys.argv else "final"
        if p == "P00" or not meta.get(want) or (want == "repeat_of_final" and meta.get("final")):
            continue
        cy = json.load(open(os.path.join(ep, "encoding", "cycles.json")))
        if not cy["ok"]:
            print(f"skip (encoding not complete): {ep}", file=sys.stderr); continue
        enc = json.load(open(os.path.join(ep, "encoding", "encoding.json")))
        rep = json.load(open(os.path.join(ep, "encoding", "report.json")))
        if os.path.getmtime(os.path.join(ep, "encoding", "report.json")) < os.path.getmtime(os.path.join(ep, "encoding", "encoding.json")) - 1:
            print(f"note: report older than encoding: {ep}", file=sys.stderr)
        o = rep["original"]; ev = enc["events"]
        sc = meta.get("scenario", "")
        row = dict(participant=p, scenario="S2" if "&" in sc else sc, episode=os.path.relpath(ep, D),
                   arms=meta.get("arms"), total_s=o["total"])
        for k in PH:
            row[f"{k}_s"] = o["phase_durations"][k]; row[f"{k}_ratio"] = o["phase_ratios"][k]
        row.update(pauses_n=o["pauses"], pause_total_s=o["pause_total"],
                   **{f"pause_{k}_s": o["pauses_by_phase"][k] for k in PH},
                   path_m=o["path_length_m"], max_height_m=o["max_height_m"], head_pan_range_deg=o["head_pan_range_deg"],
                   head_arm_onset_s=o["head_arm_onset_s"])
        # carrying arm: tool-point path straightness in Approach and speeds over the whole demonstration
        seg = E.segment(ep, None, enc["params"], E.merged_overrides(enc["edits"]))
        tt = seg["t"]
        obj = enc["object"]
        side = (obj.get("arrival") or {}).get("arm") or (obj.get("grasp") or {}).get("arm")
        if side not in ("left", "right"):
            side = max(("left", "right"), key=lambda s: o[f"path_{s}_m"])
        P = seg["tcp"][side]
        def span(a, b):
            k = (tt >= a) & (tt <= b)
            return P[k], tt[k]
        Pa, ta = span(ev["grasp"], ev["arrival"])
        path_a = float(np.linalg.norm(np.diff(Pa, axis=0), axis=1).sum()) if len(Pa) > 1 else np.nan
        straight_a = float(np.linalg.norm(Pa[-1] - Pa[0])) if len(Pa) > 1 else np.nan
        Pm, tm = span(ev["motion_start"], ev["end"])
        v = np.linalg.norm(np.diff(Pm, axis=0), axis=1) / np.diff(tm) if len(Pm) > 2 else np.array([np.nan])
        moving = v[v > 0.02] if np.isfinite(v).any() else v
        row.update(carry_arm=side, approach_path_m=round(path_a, 4), approach_straightness=round(path_a / straight_a, 3) if straight_a and straight_a > 0.01 else None,
                   speed_median_mps=round(float(np.median(moving)), 4) if len(moving) else None,
                   speed_p90_mps=round(float(np.percentile(moving, 90)), 4) if len(moving) else None)
        # gripper cycles other than grasp / release / handover, by phase
        extra = [c for c in cy["cycles"] if c["class"] == "cycle" and c.get("open") is not None]
        row["extra_cycles_n"] = len(extra)
        for k in PH:
            row[f"extra_cycles_{k}"] = sum(1 for c in extra if (c.get("phase") or "").startswith(k))
        # head events (head_events.py rule)
        hp = os.path.join(ep, "encoding", "head_events.json")
        he = json.load(open(hp))["events"] if os.path.exists(hp) else []
        rec = [e for e in he if e["kind"] == "receiver"]
        row.update(head_events_n=len(he), head_receiver_n=len(rec), head_still_n=sum(e["kind"] == "still" for e in he),
                   head_receiver_at_start=int(any(e.get("held_at_start") for e in rec)),
                   head_receiver_first_s=round(rec[0]["t_start"] - ev["motion_start"], 2) if rec else None,
                   **{f"head_receiver_{k}": sum(1 for e in rec if e["phase"] == k) for k in PH},
                   head_receiver_dwell_s=round(sum(e["receiver_dwell_s"] for e in rec), 2))
        out.append(row)
    w = csv.DictWriter(sys.stdout, fieldnames=list(out[0].keys()))
    w.writeheader(); w.writerows(out)


if __name__ == "__main__":
    main()
