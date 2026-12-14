"""Head events for annotation and RQ2 features (research line 2026-12-07; analysis-plan section 7, "头部事件规则").

The frozen encoding keeps every head movement (encoding.json head_moves, detected with the arm thresholds v_move and
pause_min, and every head joint in the reconstruction). For annotation and features that list is too fine: small turns
while operating (looking at the gripper, adjusting the view) dominate. This module derives HEAD EVENTS from it, without
changing the encoding or the reconstruction:

  1. merge: head movements less than GAP s apart form one event
  2. keep: largest head excursion within the event >= AMP deg, or >= STILL_AMP deg when both arms were still
  3. receiver: the event starts OUTSIDE the receiver zone and, before the next event starts, the head stays >= DWELL s
     in it (pan PAN_MIN..PAN_MAX deg, tilt <= TILT_MAX deg; tilt is positive downwards), i.e. it turned to the
     receiver; an event starting in the zone is a turn away (often back to work) or a small shift while looking
  3b. a demonstration that starts with the head already on the receiver (>= DWELL s) gets a held "receiver" event
  4. back to work: starts level (tilt <= LOW - AMP), ends low (tilt >= LOW), arms moving - returning to the task

Events with receiver or arms_still need an intent level; back-to-work ones do not; the others are listed (default
"unsure"). Thresholds were set on 2026-12-07 from the movement data alone (not from any intent annotation) and checked
against the interview passages where participants said the robot looked at them (see project log).

Written to <episode>/encoding/head_events.json after every successful encode (encoding.py) and by
    python head_events.py EPISODE_DIR [...]
"""
import json, os, sys, time

import numpy as np

GAP, AMP, STILL_AMP, LOW = 0.5, 15.0, 5.0, 30.0
PAN_MIN, PAN_MAX, TILT_MAX, DWELL = 12.0, 40.0, 12.0, 0.3
RULE = dict(version="head-events/1", set="2026-12-07", gap_s=GAP, amp_deg=AMP, still_amp_deg=STILL_AMP, low_tilt_deg=LOW,
            receiver_pan_deg=[PAN_MIN, PAN_MAX], receiver_tilt_max_deg=TILT_MAX, receiver_dwell_s=DWELL)


def head_goal(ep_dir):
    with open(os.path.join(ep_dir, "robot.csv")) as f:
        head = f.readline().strip().split(",")
        i1, i2 = head.index("head_motor_1.goal"), head.index("head_motor_2.goal")
        rows = [l.rstrip("\n").split(",") for l in f if l.strip()]
    num = lambda x: float(x) if x not in ("", "nan") else np.nan
    t = np.array([float(r[0]) for r in rows])
    return t - t[0], np.array([[num(r[i1]), num(r[i2])] for r in rows])


def derive(ep_dir):
    enc = json.load(open(os.path.join(ep_dir, "encoding", "encoding.json")))
    t, Y = head_goal(ep_dir)
    moves = [dict(h, n=i) for i, h in enumerate(enc.get("head_moves", []), 1)]
    groups = []
    for h in sorted(moves, key=lambda h: h["t_start"]):
        if groups and h["t_start"] - (groups[-1][-1]["t_start"] + groups[-1][-1]["duration"]) < GAP:
            groups[-1].append(h)
        else:
            groups.append([h])
    end_demo = enc["events"]["end"]
    zone = (Y[:, 0] >= PAN_MIN) & (Y[:, 0] <= PAN_MAX) & (Y[:, 1] <= TILT_MAX)
    dt = float(np.median(np.diff(t))) if len(t) > 1 else 0.02
    events = []
    for k, g in enumerate(groups):
        a, b = g[0]["t_start"], g[-1]["t_start"] + g[-1]["duration"]
        m = (t >= a) & (t <= b)
        i0, i1 = int(np.argmin(np.abs(t - a))), int(np.argmin(np.abs(t - b)))
        y0, y1 = Y[i0], Y[i1]
        exc = np.nanmax(np.abs(Y[m] - y0), axis=0) if m.any() else np.zeros(2)
        still = any(h["arms_still"] for h in g)
        keep = bool(max(exc) >= AMP or (still and max(exc) >= STILL_AMP))
        nxt = groups[k + 1][0]["t_start"] if k + 1 < len(groups) else end_demo
        w = zone[(t >= a) & (t <= nxt)]
        run = best = 0
        for x in w:
            run = run + 1 if x else 0
            best = max(best, run)
        start_in_zone = bool(zone[i0])  # an event that starts at the receiver is a turn AWAY (or a small shift there)
        receiver = bool(best * dt >= DWELL and not start_in_zone)
        back = bool(y0[1] <= LOW - AMP and y1[1] >= LOW and not still)
        kind = "receiver" if receiver else "still" if still else "back_to_work" if back else "other"
        events.append(dict(t_start=round(a, 3), t_end=round(b, 3), duration=round(b - a, 3), phase=g[0]["phase"],
                           moves=[h["n"] for h in g], keep=keep, kind=kind, receiver=receiver, arms_still=still,
                           receiver_dwell_s=round(best * dt, 2), excursion_pan_deg=round(float(exc[0]), 1),
                           excursion_tilt_deg=round(float(exc[1]), 1),
                           start_pose=[round(float(y0[0]), 1), round(float(y0[1]), 1)],
                           end_pose=[round(float(y1[0]), 1), round(float(y1[1]), 1)],
                           needs_intent=keep and kind in ("receiver", "still")))
    # the demonstration may START with the head already on the receiver (no turn, so no movement): a held look
    s0 = enc["events"]["motion_start"]
    i = int(np.searchsorted(t, s0))
    j = i
    while j < len(t) and zone[j] and t[j] <= end_demo:
        j += 1
    if j > i and (t[j - 1] - t[i]) >= DWELL:
        a, b = float(t[i]), float(t[j - 1])
        events.insert(0, dict(t_start=round(a, 3), t_end=round(b, 3), duration=round(b - a, 3), phase="Reach", moves=[],
                              keep=True, kind="receiver", receiver=True, arms_still=False, receiver_dwell_s=round(b - a, 2),
                              excursion_pan_deg=0.0, excursion_tilt_deg=0.0, start_pose=[round(float(Y[i, 0]), 1),
                              round(float(Y[i, 1]), 1)], end_pose=[round(float(Y[j - 1, 0]), 1), round(float(Y[j - 1, 1]), 1)],
                              needs_intent=True, held_at_start=True))
    kept = [e for e in events if e["keep"]]
    for i, e in enumerate(kept, 1):
        e["n"] = i
    return dict(rule=RULE, created=time.strftime("%Y-%m-%d %H:%M:%S"), raw_moves=len(moves), merged=len(events),
                events=kept, dropped=[e for e in events if not e["keep"]])


def write(ep_dir):
    out = derive(ep_dir)
    p = os.path.join(ep_dir, "encoding", "head_events.json")
    json.dump(out, open(p + ".tmp", "w"), indent=1)
    os.replace(p + ".tmp", p)
    return out


if __name__ == "__main__":
    for d in sys.argv[1:]:
        o = write(d)
        ks = [e["kind"] for e in o["events"]]
        print(f"{d}: {o['raw_moves']} moves -> {len(o['events'])} events "
              f"(receiver {ks.count('receiver')}, still {ks.count('still')}, back {ks.count('back_to_work')}, "
              f"other {ks.count('other')})")
