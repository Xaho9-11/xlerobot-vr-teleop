"""Executable encoding of a demonstration and reconstruction from it (Part B; research/analysis-plan.md section 7,
research decisions of 2026-11-23, forwarded to the technical line on 2026-11-24).

The robot executes only what generate() builds from the encoding file - never the recorded trajectory itself.

Signal: the COMMANDED joints of robot.csv (".goal", pose degrees; gripper in %), i.e. what the demonstrator asked the
robot to do. Part C's "original demonstration" is the replay of the same commands, so the two differ only by the
encoding. Joints (v3, 2026-11-26, research line: both arms may be used): both arms (5 joints + gripper each) and the
head (2), all in one encoding with one segmentation; the arm that does not hold the object is encoded too.

Symbolic layer (Billard et al. 2008): events are defined by the OBJECT, each tagged with its arm (classify_object):
grasp (first gripped and carried), handover (the other gripper takes it over), release (last let go in the zone).
Four phases between them, whichever arm holds the object:
    motion start      : first sample where any arm (or head) joint moves faster than v_move
    Reach -> Approach : the grasp
    Approach -> Place : the object above the target zone = the arm holding it inside its zone (zone.py, per arm)
    Place -> Retreat  : the release
    end               : both arms back within rest_tol and the head within head_rest_tol of the rest pose
GRIPPER (research line 2026-11-24): every close-open cycle of each commanded gripper (hysteresis grip_delta %) is kept
as a sub-event of the symbolic layer - time, levels and ramp of each transition - and the reconstruction's gripper is
rebuilt from these events (a DMP with a few basis functions would smooth short closes away). Operational classes
(names: research line 2026-11-25 - "grasp / release" and "gripper cycle"; no "effective grasp / attempt / regrasp"):
    grasp    : grasp / release, the pair that carries the object: closed >= grasp_hold_min s AND net tool-point
               displacement while closed >= grasp_travel_min m; with several, the one released in the target zone
    handover : the cycle of the arm that took the object over (its open = the release if it is the last one)
    cycle    : every other close-open (gripper cycle), labelled with its phase and arm ("开合 · Place · 左");
               repeated cycles can be expressive - their count, rate and timing are candidate features
    pending  : needs a human decision (to be confirmed): closed >= grasp_hold_min with review_travel_min..grasp_travel_min
               m of travel, or travel >= grasp_travel_min in under grasp_hold_min, or a second qualifying cycle.
               Resolved with --set c<n>=cycle --why "..." (or --set grasp=<n>); freeze is refused while any is pending.
No single grasp / release pair (none, or several qualifying) -> encoding refused until --set grasp=<n> --why "...".
These classes are OPERATIONAL; intent (intended / unintended) comes from the participant and is not set here.
The thresholds are provisional (development data) and are frozen before the formal sessions.
PAUSES: every run in which BOTH arms move slower than v_pause for at least pause_min s, stored explicitly (phase,
start, duration) and NOT given to the DMPs. HEAD MOVES are recorded on their own (phase, start, duration, pan / tilt,
whether the arms were still), since a still arm with a turning head can be a look at the receiver.

Trajectory layer (v2, research line 2026-11-25): every phase is cut into sub-segments at its pauses (kept as holds)
and gripper events; each moving sub-segment gets one discrete dynamic movement primitive (Ijspeert et al. 2013), arm
and head joints together, with K = max(basis_min, round(basis_density x duration)) basis functions. Density and lower
bound are chosen on development data (`sweep`: joint error, path-length ratio, parameters per raw value) and frozen
with the other thresholds (`freeze-rules`) before any formal participant is encoded. Forcing term without goal-start
scaling, so joints that end where they started are still represented. The reconstruction keeps the timeline exactly.

Manual adjustments (e.g. a corrected phase boundary) are passed as overrides with a reason and logged in the file.

CLI (run on the robot laptop, lerobot env):
    encoding.py stats    EPISODE_DIR [...]             velocity / pause statistics, to choose the thresholds
    encoding.py encode   EPISODE_DIR [--set approach=12.3 --why "..."]  -> EPISODE_DIR/encoding/encoding.json
    encoding.py generate EPISODE_DIR                   -> EPISODE_DIR/encoding/reconstruction.csv (from encoding.json only)
    encoding.py compare  EPISODE_DIR                   -> EPISODE_DIR/encoding/report.json + table
    encoding.py all      EPISODE_DIR [...]             encode + generate + compare
    encoding.py freeze   EPISODE_DIR [...] --why "..." mark the encoding final (re-encoding is then refused)
    encoding.py sweep    EPISODE_DIR [...] [--densities 0.5,1,2 --mins 3,5 --out f.json]   error vs basis density
    encoding.py freeze-rules - --basis_density D --basis_min M --why "..."   freeze the rules (before formal data)
    encoding.py exec-error EPISODE_DIR [...] [--out f.json]   robot execution error: commanded vs measured joints
    encoding.py sensitivity EPISODE_DIR [...] [--densities 3,6 --out f.json]   frozen rules with other basis densities
"""
import argparse, csv, json, math, os, sys, time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
FORMAT = "fmp-encoding/3"  # v2 2026-11-25: sub-segments; v3 2026-11-26: both arms, events defined by the object
ARM = ["shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll"]
HEAD = ["head_motor_1", "head_motor_2"]
PHASES = ["Reach", "Approach", "Place", "Retreat"]
SIDES = ("left", "right")
# v3 (2026-11-26): both arms and the head. Columns: left arm 0-4, left gripper 5, right arm 6-10, right gripper 11,
# head 12-13. The DMPs carry the arms and the head; the grippers are rebuilt from their events.
JOINTS_ALL = [f"left_arm_{j}" for j in ARM] + ["left_arm_gripper"] + [f"right_arm_{j}" for j in ARM] +     ["right_arm_gripper"] + HEAD
ARM_IDX = {"left": [0, 1, 2, 3, 4], "right": [6, 7, 8, 9, 10]}
GRIP_IDX = {"left": 5, "right": 11}
HEAD_IDX = [12, 13]
ARM_COLS = ARM_IDX["left"] + ARM_IDX["right"]
DMP_COLS = ARM_COLS + HEAD_IDX
CLASSES = ("grasp", "handover", "cycle", "pending")
OLD_CLASSES = {"attempt": "cycle", "regrasp": "cycle"}  # names before 2026-11-26, still accepted in old decisions
# Thresholds are PROVISIONAL until set from the pilot recordings (encoding.py stats); they are stored in every file.
DEFAULTS = dict(basis_density=2.0,   # basis functions per second of a moving sub-segment (provisional, see sweep)
                basis_min=4,         # ...but at least this many per sub-segment
                alpha_z=25.0, alpha_x=4.0, fs=100.0, smooth_s=0.10,
                v_move=8.0,          # deg/s: motion start
                v_pause=4.0,         # deg/s: all detection joints below this = still
                pause_min=0.30,      # s: shortest pause
                grip_delta=15.0,     # %: gripper close / open command
                grasp_hold_min=1.0,  # s: grasp / release pair closed at least this long (research line 2026-11-24, provisional)
                grasp_travel_min=0.15,   # m: ...and the tool point moved at least this far (net) while closed
                review_travel_min=0.05,  # m: closed >= grasp_hold_min with this..grasp_travel_min -> pending
                vz_descend=0.02,     # m/s: (v2 only: Approach -> Place by descent; unused since v3, kept for old rules)
                rest_tol=5.0,        # deg: back at rest (every arm joint)
                head_rest_tol=10.0,  # deg: the head back at rest (v3: the end needs both arms AND the head)
                head_hold_tol=1.0,   # deg: a head moving more than this during a pause gets its own DMP in the hold
                handover_max=5.0,    # s: handover = the giver opens within this after the taker closed
                head_in_detection=True)

# Rules (research line 2026-11-25): parameters chosen on development data are written to RULES_FILE and frozen
# (`freeze-rules`) before any formal participant is encoded. Until then only DEV_PARTICIPANTS can be encoded, and
# nothing is encoded or shown for formal participants (only recording and post-hoc marks).
RULES_FILE = os.path.expanduser("~/fmp_data/encoding_rules.json")
DEV_PARTICIPANTS = ("P00", "selftest")  # the user's own development recordings; the synthetic self-test


def load_rules():
    try:
        return json.load(open(RULES_FILE))
    except (OSError, ValueError):
        return {}


DEFAULTS.update(load_rules().get("params", {}))


def check_allowed(ep_dir, cfg):
    """formal participants only under frozen rules, and then without parameter changes"""
    who = json.load(open(os.path.join(ep_dir, "meta.json"))).get("participant")
    if who in DEV_PARTICIPANTS:
        return
    r = load_rules()
    if not r.get("frozen"):
        raise SystemExit(f"encoding rules are not frozen yet: data of participant {who} is not encoded "
                         "(research line 2026-11-25; only recording and post-hoc marks until the rules are frozen)")
    if cfg:
        raise SystemExit("rules are frozen: parameters cannot be changed for a formal participant")


# ----------------------------------------------------------------------------------------------- loading
def load_episode(ep_dir):
    meta = json.load(open(os.path.join(ep_dir, "meta.json")))
    rows = list(csv.DictReader(open(os.path.join(ep_dir, "robot.csv"))))
    events = []
    p = os.path.join(ep_dir, "events.jsonl")
    if os.path.exists(p):
        events = [json.loads(l) for l in open(p) if l.strip()]
    return meta, rows, events


def pick_arm(meta, arm=None):
    a = arm or meta.get("arms", "left")
    if a == "both":
        print("note: both arms recorded; encoding the left arm (pass --arm right for the other)")
        a = "left"
    return a


def signal(rows, joints, col="goal"):
    """uniform resampling of the chosen columns; returns t (s from the first row), Y (T x D)"""
    t_raw = np.array([float(r["t"]) for r in rows])
    Y_raw = np.array([[float(r[f"{j}.{col}"]) if r.get(f"{j}.{col}") not in (None, "") else np.nan for j in joints]
                      for r in rows])
    for d in range(Y_raw.shape[1]):  # fill gaps (joint not read on a tick) by interpolation
        ok = ~np.isnan(Y_raw[:, d])
        if ok.any() and not ok.all():
            Y_raw[~ok, d] = np.interp(t_raw[~ok], t_raw[ok], Y_raw[ok, d])
    return t_raw - t_raw[0], Y_raw, t_raw[0]


def resample(t, Y, fs):
    tt = np.arange(0.0, t[-1], 1.0 / fs)
    return tt, np.stack([np.interp(tt, t, Y[:, d]) for d in range(Y.shape[1])], axis=1)


def smooth(Y, n):
    if n <= 1:
        return Y
    k = np.ones(n) / n
    pad = np.pad(Y, ((n // 2, n - 1 - n // 2), (0, 0)), mode="edge")
    return np.stack([np.convolve(pad[:, d], k, mode="valid") for d in range(Y.shape[1])], axis=1)


def velocity(t, Y, smooth_n):
    return np.gradient(smooth(Y, smooth_n), t, axis=0)


def tcp_path(arm, joints, Y):
    """tool point (m, arm base frame) for every sample, from the commanded arm joints"""
    from zone import Kinematics
    kin = Kinematics()
    idx = [joints.index(f"{arm}_arm_{j}") for j in ARM]
    return np.array([kin.tcp(arm, list(Y[i, idx])) for i in range(len(Y))])


# ----------------------------------------------------------------------------------------------- symbolic layer
def runs(mask):
    """(start, end) index pairs of True runs, end exclusive"""
    out, s = [], None
    for i, m in enumerate(mask):
        if m and s is None:
            s = i
        elif not m and s is not None:
            out.append((s, i)); s = None
    if s is not None:
        out.append((s, len(mask)))
    return out


def gripper_cycles(tt, grip, i0, delta):
    """close-open cycles of the commanded gripper from index i0 (hysteresis delta %, as the live recorder). The event
    time is the crossing; each transition also keeps its ramp (start, end) and levels so the command can be rebuilt."""
    n = len(grip)
    cross = []  # (kind, crossing index, ramp start index)
    state, ext = "open", i0
    for i in range(i0, n):
        if state == "open":
            if grip[i] >= grip[ext]:
                ext = i
            elif grip[ext] - grip[i] >= delta:
                cross.append(("close", i, ext)); state, ext = "closed", i
        else:
            if grip[i] <= grip[ext]:
                ext = i
            elif grip[i] - grip[ext] >= delta:
                cross.append(("open", i, ext)); state, ext = "open", i
    out = []
    for k, (kind, i, s) in enumerate(cross):
        end = cross[k + 1][2] if k + 1 < len(cross) else n  # until the next ramp starts
        seg = grip[i:end] if end > i else grip[i:i + 1]
        if kind == "close":
            lvl = float(seg.min()); e = i + int(np.argmax(seg <= lvl + 1.0))
        else:
            lvl = float(seg.max()); e = i + int(np.argmax(seg >= lvl - 1.0))
        # the ramp starts where the command last sat at its previous level (the running extreme itself can lie
        # seconds earlier, which made the rebuilt close a slow drift - 002_test_v2, 2026-11-25)
        b = i
        while b > s and abs(grip[b - 1] - grip[s]) > 1.0:
            b -= 1
        tr = dict(t=float(tt[i]), ramp_start=float(tt[b]), ramp_end=float(tt[e]), from_level=float(grip[s]),
                  to_level=lvl)
        if kind == "close":
            out.append(dict(close=tr, open=None, i_close=i, i_open=None))
        else:
            out[-1].update(open=tr, i_open=i)
    return out


def gripper_lead(tt, grip, i0, cycles):
    """the change of the gripper command between motion start and the first close (typically opening from the
    folded, closed pose); not part of any close-open cycle, so it is kept as its own transition (None if flat)"""
    stop = int(np.searchsorted(tt, cycles[0]["close"]["ramp_start"])) if cycles else len(grip) - 1
    seg = grip[i0:stop + 1]
    if not len(seg):
        return None
    top = float(seg.max())
    if top - grip[i0] <= 1.0:
        return None
    a = i0 + int(np.argmax(seg > grip[i0] + 1.0)) - 1
    b = i0 + int(np.argmax(seg >= top - 1.0))
    return dict(ramp_start=float(tt[max(a, i0)]), ramp_end=float(tt[b]), from_level=float(grip[i0]), to_level=top)


class NoGrasp(ValueError):  # a segmentation error that still knows the gripper cycles
    def __init__(self, cycles, msg):
        super().__init__(msg)
        self.cycles = cycles


def write_cycles(ep_dir, cycles, error=None, events=None):
    """encoding/cycles.json: every gripper cycle (and why encoding stopped, if it did) for the console. events
    (2026-12-09, Demo Day card): on a failure, the object events found before it stopped (s from the first row)"""
    os.makedirs(os.path.join(ep_dir, "encoding"), exist_ok=True)
    keep = ("n", "side", "class", "why", "phase", "hold_s", "travel_m", "release")
    json.dump(dict(ok=error is None, error=error, at=time.strftime("%Y-%m-%d %H:%M:%S"),
                   events={k: round(float(v), 3) for k, v in (events or {}).items()},
                   cycles=[dict({k: cy.get(k) for k in keep}, close=round(cy["close"]["t"], 3),
                                open=round(cy["open"]["t"], 3) if cy["open"] else None) for cy in cycles]),
              open(os.path.join(ep_dir, "encoding", "cycles.json"), "w"), indent=1)


def classify_object(cycles, tcp, spans, c, ov):
    """v3 (research line 2026-11-26): events are defined by the OBJECT, each tagged with its arm.
      grasp    - the object first gripped by a gripper and carried (that arm closed >= grasp_hold_min s, its tool
                 point moving >= grasp_travel_min m while closed);
      release  - the object last released in the target zone (of the arm holding it), not carried afterwards;
      handover - between them, the other gripper closes on it and the first one opens (within handover_max s); the
                 other arm carries on. Found backwards from the release.
    Returns the carrying chain [cycle, ...] (first = grasp, later ones = handovers, last one's open = release)."""
    for n, cy in enumerate(cycles, 1):
        cy["n"] = n
        done = cy["open"] is not None
        cy["hold_s"] = round(cy["open"]["t"] - cy["close"]["t"], 3) if done else None
        cy["travel_m"] = round(float(np.linalg.norm(tcp[cy["side"]][cy["i_open"]] - tcp[cy["side"]][cy["i_close"]])), 3) \
            if done else None
    full = [cy for cy in cycles if cy["open"] is not None]
    byn = {cy["n"]: cy for cy in cycles}
    qual = [cy for cy in full if cy["hold_s"] >= c["grasp_hold_min"] and cy["travel_m"] >= c["grasp_travel_min"]]
    in_zone = lambda cy: any(a <= cy["open"]["t"] <= b for a, b in spans[cy["side"]])
    fed = lambda cy: any(p["side"] != cy["side"] and p["close"]["t"] < cy["close"]["t"] < p["open"]["t"] for p in qual)
    why = ""
    if "release" in ov:
        R = byn.get(int(float(ov["release"])))
        if R is None or R["open"] is None:
            raise ValueError(f"--set release={ov['release']}: no complete gripper cycle with that number")
        why = "release chosen by hand"
    else:
        cand = [cy for cy in full if in_zone(cy) and cy["hold_s"] >= c["grasp_hold_min"] and (cy in qual or fed(cy))]
        if cand:
            R = max(cand, key=lambda cy: cy["open"]["t"])
            why = "last release in the target zone"
        elif len(qual) == 1 and "grasp" not in ov:
            R, why = qual[0], "the only cycle meeting both thresholds (no release in the zone)"
        elif "grasp" in ov:
            R = byn.get(int(float(ov["grasp"])))
            why = "chosen by hand"
        else:
            rows = "; ".join(f"#{cy['n']} {cy['side'][0]} close {cy['close']['t']:.1f}s hold {cy['hold_s']}s "
                             f"travel {cy['travel_m']}m" for cy in full) or "none"
            raise NoGrasp(cycles, f"no single grasp / release pair ({len(qual)} cycles meet hold >= {c['grasp_hold_min']} s "
                                  f"and travel >= {c['grasp_travel_min']} m, none released in the zone). Cycles: {rows}. "
                                  "Choose with --set grasp=<n> [release=<m>] --why ...")
    chain, ambiguous = [R], []
    while True:  # handovers, backwards from the release
        cur = chain[0]
        preds = [p for p in full if p["side"] != cur["side"] and p["close"]["t"] < cur["close"]["t"] < p["open"]["t"]
                 and p["open"]["t"] - cur["close"]["t"] <= c["handover_max"] and p not in chain]
        if len(preds) != 1:
            ambiguous += preds
            break
        chain.insert(0, preds[0])
    if "grasp" in ov:
        G = byn.get(int(float(ov["grasp"])))
        if G is None or G["open"] is None:
            raise ValueError(f"--set grasp={ov['grasp']}: no complete gripper cycle with that number")
        chain = chain[chain.index(G):] if G in chain else ([G] if G is R else [G, R])
        why = "chosen by hand"
    for cy in cycles:
        cy.pop("release", None)
        if cy in chain:
            k = chain.index(cy)
            cy["class"] = "grasp" if k == 0 else "handover"
            cy["why"] = why if k == 0 else f"took the object over from the {chain[k - 1]['side']} arm"
            if k == len(chain) - 1:
                cy["release"] = True
            continue
        cy["class"], cy["why"] = "cycle", "not carrying the object"
        if cy["open"] is not None:
            long_short = cy["hold_s"] >= c["grasp_hold_min"] and \
                c["review_travel_min"] <= cy["travel_m"] < c["grasp_travel_min"]
            fast_far = cy["hold_s"] < c["grasp_hold_min"] and cy["travel_m"] >= c["grasp_travel_min"]
            during = any(x["side"] != cy["side"] and x["close"]["t"] < cy["open"]["t"] and cy["close"]["t"] < x["open"]["t"]
                         for x in chain) and cy["hold_s"] >= c["grasp_hold_min"] and cy["travel_m"] >= c["review_travel_min"]
            if cy in ambiguous:
                cy["class"], cy["why"] = "pending", "possible handover (more than one candidate)"
            elif cy in qual:
                cy["class"], cy["why"] = "pending", "also meets both grasp thresholds"
            elif during:
                cy["class"], cy["why"] = "pending", "closed and moving while the other arm carried the object"
            elif long_short:
                cy["class"], cy["why"] = "pending", f"held {cy['hold_s']:.1f} s but moved only {cy['travel_m'] * 100:.0f} cm"
            elif fast_far:
                cy["class"], cy["why"] = "pending", f"moved {cy['travel_m'] * 100:.0f} cm in only {cy['hold_s']:.1f} s"
        key = f"c{cy['n']}"
        if key in ov:  # a human decision, logged with its reason by encode()
            v = OLD_CLASSES.get(ov[key], ov[key])
            if v != "cycle":
                raise ValueError(f"--set {key}= must be cycle (to make it the grasp: --set grasp=<n>)")
            cy["auto"] = dict(cls=cy["class"], why=cy["why"])
            cy["class"], cy["why"] = v, "set by hand"
    return chain


def segment(ep_dir, arm=None, cfg=None, overrides=None):
    """v3: events, phases, pauses and head movements of one demonstration with both arms; times in s from the
    first robot.csv row. `arm` is ignored (both arms and the head are always encoded)."""
    c = dict(DEFAULTS, **(cfg or {}))
    meta, rows, events = load_episode(ep_dir)
    joints = list(JOINTS_ALL)
    t, Y, t0_wall = signal(rows, joints)
    t_rows = t
    tt, YY = resample(t, Y, c["fs"])
    n_s = max(1, int(round(c["smooth_s"] * c["fs"])))
    V = velocity(tt, YY, n_s)
    arm_speed = np.abs(V[:, ARM_COLS]).max(axis=1)
    head_speed = np.abs(V[:, HEAD_IDX]).max(axis=1)
    det_speed = np.maximum(arm_speed, head_speed) if c["head_in_detection"] else arm_speed
    ov = dict(overrides or {})
    ev = {}

    moving = np.nonzero(det_speed > c["v_move"])[0]
    if not len(moving):
        raise ValueError("no motion above v_move: nothing to encode")
    ev["motion_start"] = tt[moving[0]]
    i0 = moving[0]

    # target zone per arm: live events (side=) if recorded, else recomputed with the zone transformed to that arm
    zarm = (meta.get("target_zone") or {}).get("arm")
    spans = {}
    for side in SIDES:
        zev = [dict(kind=e["kind"], t=e["t"] - t0_wall) for e in events
               if e.get("kind") in ("target_arrive", "target_reenter", "target_leave") and (e.get("side") or zarm) == side]
        if not zev and meta.get("target_zone"):
            import zone
            _, zz = zone.recompute(ep_dir, **zone.zone_for_arm(meta["target_zone"], side))
            zev = [dict(kind=e["kind"], t=e["t"] - t0_wall) for e in zz]
        sp, a_t = [], None
        for e in sorted(zev, key=lambda e: e["t"]):
            if e["kind"] in ("target_arrive", "target_reenter"):
                a_t = e["t"]
            elif a_t is not None:
                sp.append((a_t, e["t"])); a_t = None
        if a_t is not None:
            sp.append((a_t, float(tt[-1])))
        spans[side] = sp
    tcp = {side: tcp_path(side, joints, YY) for side in SIDES}

    # gripper cycles of both arms, numbered in time order; the object chain gives the phase boundaries
    cycles, leads = [], {}
    for side in SIDES:
        g = YY[:, GRIP_IDX[side]]
        cs = gripper_cycles(tt, g, i0, c["grip_delta"])
        for cy in cs:
            cy["side"] = side
        leads[side] = gripper_lead(tt, g, i0, cs)
        cycles += cs
    cycles.sort(key=lambda cy: cy["close"]["t"])
    try:
        chain = classify_object(cycles, tcp, spans, c, ov)
    except NoGrasp as e:  # 2026-12-09: say how far it got (output only; the decision is unchanged)
        e.events = dict(motion_start=ev["motion_start"], last=float(tt[-1]))
        raise
    carry = []  # (side, from, to): who holds the object when (switch at the giver's release)
    for k, cy in enumerate(chain):
        a = cy["close"]["t"] if k == 0 else chain[k - 1]["open"]["t"]
        carry.append((cy["side"], a, cy["open"]["t"]))
    ev["grasp"], ev["release"] = chain[0]["close"]["t"], chain[-1]["open"]["t"]
    handovers = [dict(t=round(chain[k - 1]["open"]["t"], 3), from_arm=chain[k - 1]["side"], to_arm=chain[k]["side"],
                      giver=chain[k - 1]["n"], taker=chain[k]["n"]) for k in range(1, len(chain))]
    # Approach -> Place: the object above the zone = the arm holding it inside its zone
    arr = [(max(a, z0), side) for side, a, b in carry for z0, z1 in spans[side] if max(a, z0) < min(b, z1)]
    if arr:
        ev["arrival"], arrival_arm = min(arr)
    elif "place" not in ov:
        e = NoGrasp(cycles, "Approach -> Place not found: the object (the arm holding it) never came above the target "
                              "zone before the release; set it by hand with --set place=<s> --why ...")
        e.events = dict(motion_start=ev["motion_start"], grasp=ev["grasp"], release=ev["release"], last=float(tt[-1]))
        raise e
    else:
        arrival_arm = None

    # end: both arms (rest_tol) and the head (head_rest_tol) back at rest after the release
    io = int(np.searchsorted(tt, ev["release"]))
    ok = (np.abs(YY[io:, ARM_COLS]).max(axis=1) < c["rest_tol"]) & (np.abs(YY[io:, HEAD_IDX]).max(axis=1) < c["head_rest_tol"])
    near = np.nonzero(ok)[0]
    if len(near):
        ev["end"] = tt[io + near[0]]
    elif "end" not in ov:
        ev["end"] = tt[-1]
        print("note: arms and head never all back at rest after the release; end = last sample")

    keymap = {"start": "motion_start", "approach": "grasp", "place": "arrival", "retreat": "release", "end": "end"}
    for k, v in ov.items():
        if k in keymap:
            ev[keymap[k]] = float(v)
        elif not (k in ("grasp", "release") or (k[:1] == "c" and k[1:].isdigit())):
            raise ValueError(f"unknown override {k}")
    bounds = [ev["motion_start"], ev["grasp"], ev["arrival"], ev["release"], ev["end"]]
    if any(b2 <= b1 for b1, b2 in zip(bounds, bounds[1:])):
        raise NoGrasp(cycles, f"phase boundaries out of order: {[round(b, 2) for b in bounds]}")
    phase_at = lambda x: next((PHASES[k] for k in range(3, -1, -1) if x >= bounds[k]), "before") if x < bounds[-1] else "after"

    # pauses: BOTH arms still; head movements are recorded on their own (a still arm with a turning head can be a look)
    pauses = []
    for s, e in runs(arm_speed < c["v_pause"]):
        ts, te = tt[s], tt[min(e, len(tt) - 1)]
        if te - ts >= c["pause_min"] and ts >= bounds[0] and te <= bounds[-1]:
            pauses.append(dict(phase=phase_at(ts), t_start=round(ts, 3), duration=round(te - ts, 3)))
    head_moves = []
    for s, e in runs(head_speed > c["v_move"]):
        ts, te = tt[s], tt[min(e, len(tt) - 1)]
        if te - ts >= c["pause_min"] and ts >= bounds[0] and te <= bounds[-1]:
            during = any(p["t_start"] < te and ts < p["t_start"] + p["duration"] for p in pauses)
            head_moves.append(dict(phase=phase_at(ts), t_start=round(ts, 3), duration=round(te - ts, 3),
                                   pan_deg=round(float(YY[min(e, len(tt) - 1), HEAD_IDX[0]] - YY[s, HEAD_IDX[0]]), 1),
                                   tilt_deg=round(float(YY[min(e, len(tt) - 1), HEAD_IDX[1]] - YY[s, HEAD_IDX[1]]), 1),
                                   arms_still=during))
    for h in handovers:
        h["phase"] = phase_at(h["t"])
    for cy in cycles:
        cy["phase"] = "Reach|Approach" if cy is chain[0] else phase_at(cy["close"]["t"])
    # 2026-12-04 (research line: only the beginning and the end may be trimmed, --set start= / end=): gripper cycles
    # that close outside motion start .. end are not part of the demonstration - they are left out of the encoding,
    # its counts and its open decisions. Numbers n are kept, so earlier decisions (c<n>=, grasp=<n>) still apply.
    # A lead transition that ended before the (trimmed) start is dropped too: the initial level already holds it.
    cycles = [cy for cy in cycles if bounds[0] <= cy["close"]["t"] <= bounds[-1] or any(cy is x for x in chain)]
    for side in SIDES:
        if leads.get(side) and leads[side]["ramp_end"] <= bounds[0]:
            leads[side] = None
    obj = dict(grasp=dict(t=round(ev["grasp"], 3), arm=chain[0]["side"], cycle=chain[0]["n"]),
               release=dict(t=round(ev["release"], 3), arm=chain[-1]["side"], cycle=chain[-1]["n"]),
               arrival=dict(t=round(ev["arrival"], 3), arm=arrival_arm), handovers=handovers)
    return dict(meta=meta, arm="both", joints=joints, t=tt, Y=YY, V=V, tcp=tcp, events=ev, bounds=bounds,
                pauses=pauses, head_moves=head_moves, cycles=cycles, grip_lead=leads, object=obj, cfg=c,
                t0_wall=t0_wall, raw_samples=int(((t_rows >= bounds[0]) & (t_rows <= bounds[-1])).sum()))


# ----------------------------------------------------------------------------------------------- DMP
class DMP:
    """discrete DMP, all dimensions sharing one canonical system; forcing term f(x) = x * sum(psi w) / sum(psi)"""

    def __init__(self, K, alpha_z, alpha_x):
        self.K, self.az, self.bz, self.ax = K, alpha_z, alpha_z / 4.0, alpha_x
        self.c = np.exp(-alpha_x * np.linspace(0, 1, K))
        d = np.diff(self.c)
        # K = 1 (a very short sub-segment, 2026-11-26 sweep crash): one wide basis function
        self.h = 1.0 / np.append(d, d[-1]) ** 2 if K > 1 else np.array([1.0])

    def psi(self, x):
        return np.exp(-self.h * (x[:, None] - self.c) ** 2)

    def fit(self, s, Y):
        """s: time (s, from 0), Y: (T x D) -> dict with y0, goal, tau, weights (D x K)"""
        tau = s[-1] if s[-1] > 0 else 1e-3
        yd = np.gradient(Y, s, axis=0)
        ydd = np.gradient(yd, s, axis=0)
        y0, g = Y[0], Y[-1]
        x = np.exp(-self.ax * s / tau)
        f = tau ** 2 * ydd - self.az * (self.bz * (g - Y) - tau * yd)
        P = self.psi(x)
        xs = x[:, None] * P / P.sum(axis=1, keepdims=True)          # T x K design matrix
        W, *_ = np.linalg.lstsq(xs, f, rcond=None)                    # K x D
        return dict(tau=float(tau), y0=Y[0].tolist(), goal=g.tolist(), weights=W.T.tolist())

    def rollout(self, p, y0=None, dt=0.002):
        tau, g, W = p["tau"], np.array(p["goal"]), np.array(p["weights"]).T
        y = np.array(p["y0"] if y0 is None else y0, float)
        z = np.zeros_like(y); x = 1.0
        n = int(round(tau / dt))
        out = np.empty((n + 1, len(y))); out[0] = y
        for i in range(n):
            P = self.psi(np.array([x]))[0]
            f = x * (P @ W) / P.sum()
            zd = (self.az * (self.bz * (g - y) - z) + f) / tau
            yd = z / tau
            z = z + zd * dt; y = y + yd * dt
            x = x + (-self.ax * x / tau) * dt
            out[i + 1] = y
        return np.linspace(0, tau, n + 1), out


# ----------------------------------------------------------------------------------------------- encode / generate
# Sub-segments (v2, research line 2026-11-25): every phase is cut at its pauses and at the gripper events of BOTH
# arms; every moving sub-segment gets one DMP over both arms and the head, with
#     K = max(basis_min, round(basis_density * duration))   (and at most a third of its samples).
# Pauses (both arms still) are holds of the arms; if the head moves during a pause, the head gets its own DMP in that
# hold (v3, 2026-11-26), so a look while the arms wait is kept. The reconstruction keeps the original timeline exactly.
MIN_PIECE_S = 0.15  # s: a gripper event closer than this to a piece edge (or another split) does not split
HEAD_DMP = [len(DMP_COLS) - 2, len(DMP_COLS) - 1]  # the head inside the DMP vector


def pieces_of(seg):
    """per phase, the ordered pieces [{'kind': 'move'|'hold', 't0', 't1'}] (times in s from the first row)"""
    t_end = seg["bounds"][-1]
    holds = [(p["t_start"], min(p["t_start"] + p["duration"], t_end)) for p in seg["pauses"]]
    splits = sorted({tr["t"] for cy in seg["cycles"] for tr in (cy["close"], cy["open"]) if tr})
    out = []
    for k in range(4):
        a, b = seg["bounds"][k], seg["bounds"][k + 1]
        hs = sorted((max(h0, a), min(h1, b)) for h0, h1 in holds if h1 > a and h0 < b)
        cur, ph = a, []
        for h0, h1 in hs + [(b, b)]:
            if h0 - cur > 1e-6:  # a moving stretch, split at the gripper events inside it
                cuts = [cur]
                for s in splits:
                    if cuts[-1] + MIN_PIECE_S <= s <= h0 - MIN_PIECE_S:
                        cuts.append(s)
                cuts.append(h0)
                ph += [dict(kind="move", t0=x0, t1=x1) for x0, x1 in zip(cuts, cuts[1:])]
            if h1 - h0 > 1e-6:
                ph.append(dict(kind="hold", t0=h0, t1=h1))
            cur = max(cur, h1)
        out.append(ph)
    return out


def n_basis(c, duration, n_samples):
    k = max(int(c["basis_min"]), int(round(c["basis_density"] * duration)))
    return max(1, min(k, n_samples // 3))


_DMPS = {}


def dmp_k(K, c):
    key = (K, c["alpha_z"], c["alpha_x"])
    if key not in _DMPS:
        _DMPS[key] = DMP(K, c["alpha_z"], c["alpha_x"])
    return _DMPS[key]


def build_encoding(seg, c):
    """the trajectory layer for a segmented demonstration (no file written); used by encode() and sweep()"""
    t, Y = seg["t"], seg["Y"][:, DMP_COLS]
    phases, n_traj = [], 0
    for k, pcs in enumerate(pieces_of(seg)):
        enc_p = []
        for p in pcs:
            dur = p["t1"] - p["t0"]
            m = (t >= p["t0"]) & (t <= p["t1"])
            s, Yk = t[m] - p["t0"], Y[m]
            if p["kind"] == "hold":
                h = dict(kind="hold", t0=round(p["t0"], 3), duration=round(dur, 3), head=None)
                n_traj += 1
                if len(s) >= 4 and np.ptp(Yk[:, HEAD_DMP], axis=0).max() > c["head_hold_tol"]:
                    K = n_basis(c, dur, len(s))
                    fit = dmp_k(K, c).fit(s, Yk[:, HEAD_DMP]); fit.pop("y0")
                    h.update(head=fit, K=K)
                    n_traj += K * 2 + 2 + 1
                enc_p.append(h)
                continue
            if len(s) < 4:  # too short to fit: a straight blend to its end point
                enc_p.append(dict(kind="move", t0=round(p["t0"], 3), duration=round(dur, 3), K=0,
                                  dmp=dict(tau=float(dur), goal=Yk[-1].tolist() if len(Yk) else None, weights=None)))
                n_traj += Yk.shape[1] + 1
                continue
            K = n_basis(c, dur, len(s))
            fit = dmp_k(K, c).fit(s, Yk)
            fit.pop("y0")  # each piece starts where the previous one ended
            enc_p.append(dict(kind="move", t0=round(p["t0"], 3), duration=round(dur, 3), K=K, dmp=fit))
            n_traj += K * Yk.shape[1] + Yk.shape[1] + 1  # weights + goal + tau
        phases.append(dict(name=PHASES[k], t_start=round(seg["bounds"][k], 3),
                           duration=round(seg["bounds"][k + 1] - seg["bounds"][k], 3), pieces=enc_p))
    i0 = int(np.searchsorted(t, seg["bounds"][0]))
    n_sym = 5 + 2 * len(seg["pauses"]) + 4 * len(seg["head_moves"]) + 3 * len(seg["object"]["handovers"]) + \
        5 * sum((cy["open"] is not None) + 1 for cy in seg["cycles"]) + \
        sum(5 for v in seg["grip_lead"].values() if v) + 2
    return dict(start=Y[i0].tolist(), phases=phases,
                size=dict(trajectory_params=n_traj, symbolic_params=n_sym, start_params=len(DMP_COLS),
                          raw_samples=seg["raw_samples"], raw_values=seg["raw_samples"] * len(seg["joints"]),
                          pieces=sum(len(ph["pieces"]) for ph in phases),
                          moving_pieces=sum(p["kind"] == "move" for ph in phases for p in ph["pieces"])))


def gripper_part(seg):
    """the gripper events of both arms for the encoding file"""
    i0 = int(np.searchsorted(seg["t"], seg["bounds"][0]))
    out = {side: dict(initial=round(float(seg["Y"][i0, GRIP_IDX[side]]), 2), lead=seg["grip_lead"][side])
           for side in SIDES}
    out["cycles"] = [{k: v for k, v in cy.items() if k not in ("i_close", "i_open")} for cy in seg["cycles"]]
    out["counts"] = {k: sum(cy["class"] == k for cy in seg["cycles"]) for k in CLASSES}
    out["counts_by_arm_phase"] = {f"{cy['side']}|{cy['phase']}": 0 for cy in seg["cycles"] if cy["class"] == "cycle"}
    for cy in seg["cycles"]:
        if cy["class"] == "cycle":
            out["counts_by_arm_phase"][f"{cy['side']}|{cy['phase']}"] += 1
    return out


def merged_overrides(edits):
    """manual decisions in force: later edits win; the value "auto" withdraws an earlier decision for that key, so the
    program's own detection applies again (2026-12-04, research line; the withdrawal is logged like any decision)"""
    out = {}
    for e in edits or []:
        if isinstance(e.get("what"), dict):
            for k, v in e["what"].items():
                if v == "auto":
                    out.pop(k, None)
                else:
                    out[k] = v
    return out


def encode(ep_dir, arm=None, cfg=None, overrides=None, why=None):
    path = os.path.join(ep_dir, "encoding", "encoding.json")
    old = json.load(open(path)) if os.path.exists(path) else None
    if old and old.get("frozen"):
        raise SystemExit("encoding.json is frozen (Part C); write a new file instead of re-encoding")
    check_allowed(ep_dir, cfg)
    # earlier human decisions stay in force when re-encoding (new ones on top); each was logged with its reason.
    # 2026-12-04: a decision made while the encoding still fails (e.g. the grasp chosen, the place time still missing)
    # was lost, because only a successful encoding writes encoding.json; such decisions now wait in
    # pending_edits.json and join the edits of the first successful encoding
    pend_path = os.path.join(ep_dir, "encoding", "pending_edits.json")
    pending = json.load(open(pend_path)) if os.path.exists(pend_path) else []
    this = []
    if overrides:
        this = [dict(at=time.strftime("%Y-%m-%d %H:%M:%S"),
                     what={k: (v if (k[:1] == "c" and k[1:].isdigit()) or v == "auto" else float(v))
                           for k, v in overrides.items()}, why=why or "")]
    prior = merged_overrides([*(old or {}).get("edits", []), *pending])
    try:
        seg = segment(ep_dir, arm, cfg, merged_overrides([*(old or {}).get("edits", []), *pending, *this]))
    except (NoGrasp, ValueError) as e:
        write_cycles(ep_dir, getattr(e, "cycles", []), str(e), getattr(e, "events", None))
        if this:
            json.dump(pending + this, open(pend_path, "w"), ensure_ascii=False, indent=1)
        raise
    write_cycles(ep_dir, seg["cycles"])
    c = seg["cfg"]
    traj = build_encoding(seg, c)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    edits = (old or {}).get("edits", []) + pending + this
    rules = load_rules()
    enc = dict(format=FORMAT, created=time.strftime("%Y-%m-%d %H:%M:%S"),
               rules=dict(frozen=rules.get("frozen", False), frozen_at=rules.get("frozen_at"),
                          version=rules.get("version")),
               source=dict(episode=os.path.relpath(ep_dir, os.path.expanduser("~/fmp_data/sessions")),
                           arm="both", joints=seg["joints"], signal="commanded (robot.csv .goal), pose degrees",
                           t0_wall=seg["t0_wall"]),
               params={k: c[k] for k in DEFAULTS},
               events={k: round(v, 3) for k, v in seg["events"].items()}, object=seg["object"],
               pauses=seg["pauses"], head_moves=seg["head_moves"], dmp_joints=[seg["joints"][i] for i in DMP_COLS],
               **traj, gripper=gripper_part(seg),
               review=[f"c{cy['n']}" for cy in seg["cycles"] if cy["class"] == "pending"],
               edits=edits, frozen=False)
    json.dump(enc, open(path, "w"), indent=1)
    if os.path.exists(pend_path):  # now part of the edits above
        os.remove(pend_path)
    try:  # analysis layer (2026-12-07, head_events.py): head events derived from this encoding; never blocks it
        import head_events
        head_events.write(ep_dir)
    except Exception as err:
        print(f"note: head events not written ({err})")
    return enc, path


def generate(enc, hz=50.0):
    """reconstruction from the encoding alone: piece by piece, each DMP rolled out from where the previous piece
    ended; in holds the arms stay and the head follows its own DMP if it has one; the grippers from their events.
    Returns t (s from motion start), Y (all encoded joints)."""
    if enc.get("format") != FORMAT:
        raise SystemExit(f"{enc.get('format')} file: re-encode with this version ({FORMAT})")
    c = enc["params"]
    t0 = enc["events"]["motion_start"]
    y = np.array(enc["start"], float)
    ts, Ys = [np.array([0.0])], [y[None]]
    for ph in enc["phases"]:
        for p in ph["pieces"]:
            a = p["t0"] - t0
            if p["kind"] == "hold":
                if p.get("head"):
                    s, H = dmp_k(p["K"], c).rollout(dict(p["head"], y0=None), y0=y[HEAD_DMP])
                    Yp = np.repeat(y[None], len(s), axis=0); Yp[:, HEAD_DMP] = H
                    ts.append(a + s[1:]); Ys.append(Yp[1:]); y = Yp[-1]
                ts.append(np.array([a + p["duration"]])); Ys.append(y[None])
                continue
            d = p["dmp"]
            if not d["weights"] or p["duration"] <= 0:
                if d.get("goal"):
                    y = np.array(d["goal"], float)
                ts.append(np.array([a + p["duration"]])); Ys.append(y[None])
                continue
            s, Yp = dmp_k(p["K"], c).rollout(dict(d, y0=None), y0=y)
            ts.append(a + s[1:]); Ys.append(Yp[1:])
            y = Yp[-1]
    t, Y = np.concatenate(ts), np.concatenate(Ys)
    t, uniq = np.unique(np.round(t, 6), return_index=True)
    Y = Y[uniq]
    tt = np.arange(0.0, t[-1] + 1e-9, 1.0 / hz)
    out = np.empty((len(tt), len(enc["source"]["joints"])))
    out[:, DMP_COLS] = np.stack([np.interp(tt, t, Y[:, k]) for k in range(Y.shape[1])], axis=1)
    for side in SIDES:
        out[:, GRIP_IDX[side]] = gripper_command(enc, tt, side)
    return tt, out


def gripper_command(enc, tt, side):
    """one arm's gripper command rebuilt from its events (times from motion start): levels held, linear ramps"""
    t0 = enc["events"]["motion_start"]
    g = enc["gripper"][side]
    kt, kv = [0.0], [g["initial"]]
    trs = [g.get("lead")] + [x for cy in enc["gripper"]["cycles"] if cy["side"] == side for x in (cy["close"], cy["open"])]
    for tr in trs:  # the lead (e.g. opening from the folded pose before the first close), then every close and open
        if tr is None:
            continue
        a = max(tr["ramp_start"] - t0, kt[-1])
        b = max(tr["ramp_end"] - t0, a + 1e-3)
        kt += [a, b]; kv += [kv[-1], tr["to_level"]]
    return np.interp(tt, kt, kv)


def write_reconstruction(enc, path, hz=50.0):
    t, Y = generate(enc, hz)
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["t"] + [f"{j}.goal" for j in enc["source"]["joints"]])
        for i in range(len(t)):
            w.writerow([f"{t[i]:.3f}"] + [f"{v:.3f}" for v in Y[i]])
    return t, Y


# ----------------------------------------------------------------------------------------------- compare
def features(t, Y, joints, bounds, pauses, cfg):
    """analysis features (analysis-plan sections 4 and 7) between motion start and end, both arms and the head"""
    a, b = bounds[0], bounds[-1]
    m = (t >= a) & (t <= b)
    out = {}
    for side in SIDES:
        P = tcp_path(side, joints, Y)[m]
        out[f"path_{side}_m"] = round(float(np.linalg.norm(np.diff(P, axis=0), axis=1).sum()), 4) if len(P) > 1 else 0.0
        out[f"max_height_{side}_m"] = round(float(P[:, 2].max()), 4) if len(P) else None
        # cycles that CLOSE between motion start and end (2026-12-04: before, a trimmed end still counted the
        # original's cycles to the end of the recording, which looked like the encoding had lost them)
        out[f"gripper_cycles_{side}"] = sum(int(cy["close"]["t"] <= b) for cy in gripper_cycles(
            t, Y[:, GRIP_IDX[side]], int(np.searchsorted(t, a)), cfg["grip_delta"]))
    n_s = max(1, int(round(cfg["smooth_s"] * cfg["fs"])))
    dt = np.gradient(t)
    V = np.gradient(smooth(Y, n_s), axis=0) / dt[:, None]
    arm_on = next((t[i] for i in range(len(t)) if t[i] >= a and np.abs(V[i, ARM_COLS]).max() > cfg["v_move"]), None)
    head_on = next((t[i] for i in range(len(t)) if t[i] >= a and np.abs(V[i, HEAD_IDX]).max() > cfg["v_move"]), None)
    dur = [bounds[k + 1] - bounds[k] for k in range(4)]
    out.update(total=round(b - a, 3), phase_durations={PHASES[k]: round(dur[k], 3) for k in range(4)},
               phase_ratios={PHASES[k]: round(dur[k] / (b - a), 3) for k in range(4)},
               pauses=len(pauses), pause_total=round(sum(p["duration"] for p in pauses), 3),
               pauses_by_phase={ph: round(sum(p["duration"] for p in pauses if p["phase"] == ph), 3) for ph in PHASES},
               path_length_m=round(out["path_left_m"] + out["path_right_m"], 4),
               max_height_m=max(v for v in (out["max_height_left_m"], out["max_height_right_m"]) if v is not None),
               gripper_cycles=out["gripper_cycles_left"] + out["gripper_cycles_right"],
               head_pan_range_deg=round(float(np.ptp(Y[m, HEAD_IDX[0]])), 2) if m.any() else None,
               head_arm_onset_s=round(head_on - arm_on, 3) if (head_on is not None and arm_on is not None) else None)
    return out


def errors(seg, t_r, Y_r):
    """sample-by-sample error on the shared timeline, between motion start and end"""
    a, b = seg["bounds"][0], seg["bounds"][-1]
    m = (seg["t"] >= a) & (seg["t"] <= b)
    to, Yo = seg["t"][m], seg["Y"][m]
    Yr = np.stack([np.interp(to - a, t_r, Y_r[:, d]) for d in range(Y_r.shape[1])], axis=1)
    E = Yo - Yr
    rmse = {j: round(float(np.sqrt((E[:, d] ** 2).mean())), 3) for d, j in enumerate(seg["joints"])}
    arm = round(float(np.mean([rmse[seg["joints"][i]] for i in ARM_COLS])), 3)
    head = round(float(np.mean([rmse[seg["joints"][i]] for i in HEAD_IDX])), 3)
    return rmse, arm, head


def recon_pauses(enc):
    """the holds of the reconstruction; a pause that crosses a phase boundary is two holds, counted as one"""
    out = []
    for ph in enc["phases"]:
        for p in ph["pieces"]:
            if p["kind"] != "hold":
                continue
            t0 = p["t0"] - enc["events"]["motion_start"]
            if out and abs(out[-1]["t_start"] + out[-1]["duration"] - t0) < 1e-3:
                out[-1]["duration"] = round(out[-1]["duration"] + p["duration"], 3)
            else:
                out.append(dict(phase=ph["name"], t_start=round(t0, 3), duration=p["duration"]))
    return out


def evaluate(seg, enc):
    """reconstruction vs original: errors, features and size (shared by compare and sweep)"""
    t_r, Y_r = generate(enc, seg["cfg"]["fs"])
    b_r = [x - seg["bounds"][0] for x in seg["bounds"]]
    f_o = features(seg["t"], seg["Y"], seg["joints"], seg["bounds"], seg["pauses"], seg["cfg"])
    f_r = features(t_r, Y_r, seg["joints"], b_r, recon_pauses(enc), seg["cfg"])
    rmse, arm, head = errors(seg, t_r, Y_r)
    sz = enc["size"]
    total = sz["trajectory_params"] + sz["symbolic_params"] + sz["start_params"]
    ratio = lambda k: round(f_r[k] / f_o[k], 3) if f_o[k] else None
    return dict(rmse_deg=rmse, rmse_arm_mean_deg=arm, rmse_head_mean_deg=head, original=f_o, reconstruction=f_r,
                path_ratio=ratio("path_length_m"), path_ratio_left=ratio("path_left_m"),
                path_ratio_right=ratio("path_right_m"),
                height_diff_m=round(f_r["max_height_m"] - f_o["max_height_m"], 4),
                size=dict(sz, total_params=total, params_per_raw_value=round(total / sz["raw_values"], 4)))


def compare(ep_dir):
    enc = json.load(open(os.path.join(ep_dir, "encoding", "encoding.json")))
    seg = segment(ep_dir, None, enc["params"], merged_overrides(enc["edits"]))
    ev = evaluate(seg, enc)
    report = dict(episode=enc["source"]["episode"], format=enc["format"], rules=enc.get("rules"),
                  basis=f"{enc['params']['basis_density']}/s, min {enc['params']['basis_min']}", **ev,
                  object=enc["object"], head_moves=len(enc.get("head_moves", [])), edits=enc["edits"],
                  gripper=dict(counts=enc["gripper"]["counts"], counts_by_arm_phase=enc["gripper"]["counts_by_arm_phase"],
                               review=enc.get("review", []),
                               cycles=[dict(n=cy["n"], side=cy["side"], cls=cy["class"], release=cy.get("release", False),
                                            phase=cy.get("phase"), close=round(cy["close"]["t"], 2), hold_s=cy["hold_s"],
                                            travel_m=cy["travel_m"], why=cy["why"])
                                       for cy in enc["gripper"]["cycles"]]),
                  note="Error is sample by sample on the shared timeline. Task completion and grasp failures of the "
                       "robot execution are recorded separately.")
    json.dump(report, open(os.path.join(ep_dir, "encoding", "report.json"), "w"), indent=1)
    return report


def episode_name(d):
    return os.path.relpath(os.path.abspath(d), os.path.expanduser("~/fmp_data/sessions"))


def previous_overrides(d):
    """manual decisions already logged in the episode's encoding.json (boundaries, grasp=<n>, c<n>=cycle)"""
    old = os.path.join(d, "encoding", "encoding.json")
    if not os.path.exists(old):
        return {}
    pend = os.path.join(d, "encoding", "pending_edits.json")
    return merged_overrides(json.load(open(old)).get("edits", []) +
                            (json.load(open(pend)) if os.path.exists(pend) else []))


def variant(seg, c):
    """encode one segmentation with the parameters c and evaluate it (in memory; no file is written)"""
    seg_c = dict(seg, cfg=c)
    tr = build_encoding(seg_c, c)
    enc = dict(format=FORMAT, params=c, events={k: v for k, v in seg["events"].items()},
               source=dict(joints=seg["joints"]), **tr, gripper=gripper_part(seg))
    return evaluate(seg_c, enc)


def exec_error(ep_dirs, out=None, max_lag_s=0.5):
    """robot execution error (research line 2026-11-29): commanded (.goal) vs measured (.pos) joint angles in the
    same recording, between motion start and end, per joint and averaged - the reference for the 1 deg
    reconstruction criterion. Grippers (%) are left out, as in the reconstruction error. Also reported: the delay
    that best aligns measured with commanded, and the error after that shift (how much of the error is delay)."""
    idx = ARM_COLS + HEAD_IDX
    joints = [JOINTS_ALL[k] for k in idx]
    n_arm = len(ARM_COLS)
    rows = []
    for d in ep_dirs:
        check_allowed(d, None)
        try:
            seg = segment(d, None, None, previous_overrides(d))
        except ValueError as e:
            print(f"{d}: skipped ({e})"); continue
        a, b, fs = seg["bounds"][0], seg["bounds"][-1], seg["cfg"]["fs"]
        _, rows_csv, _ = load_episode(d)
        t, G, _ = signal(rows_csv, joints, "goal")
        _, P, _ = signal(rows_csv, joints, "pos")
        tt, G = resample(t, G, fs)
        m = (tt >= a) & (tt <= b)

        def err(lag, P=P):  # measured, shifted back by `lag` s, against commanded
            Ps = np.stack([np.interp(tt[m] + lag, t, P[:, k]) for k in range(len(joints))], axis=1)
            E = Ps - G[m]
            return np.sqrt(np.nanmean(E ** 2, axis=0)), np.nanmean(E, axis=0)

        r0, bias = err(0.0)
        lags = np.arange(0.0, max_lag_s + 1e-9, 1.0 / fs)
        arm_at = [float(np.nanmean(err(l)[0][:n_arm])) for l in lags]
        best = float(lags[int(np.argmin(arm_at))])
        rl, _ = err(best)
        rnd = lambda v: {j: round(float(x), 3) for j, x in zip(joints, v)}
        rows.append(dict(episode=episode_name(d), duration_s=round(b - a, 1),
                         rmse_deg=rnd(r0), bias_deg=rnd(bias),
                         rmse_arm_mean_deg=round(float(np.nanmean(r0[:n_arm])), 3),
                         rmse_head_mean_deg=round(float(np.nanmean(r0[n_arm:])), 3),
                         best_lag_ms=round(best * 1000), rmse_at_lag_deg=rnd(rl),
                         rmse_arm_mean_at_lag_deg=round(float(np.nanmean(rl[:n_arm])), 3),
                         rmse_head_mean_at_lag_deg=round(float(np.nanmean(rl[n_arm:])), 3)))
        r = rows[-1]
        print(f"{r['episode']:28s} arm {r['rmse_arm_mean_deg']:5.2f} deg  head {r['rmse_head_mean_deg']:5.2f} deg  |  "
              f"best lag {r['best_lag_ms']} ms: arm {r['rmse_arm_mean_at_lag_deg']:5.2f}  head "
              f"{r['rmse_head_mean_at_lag_deg']:5.2f}", flush=True)
    if rows:
        mean = lambda key: {j: round(float(np.mean([r[key][j] for r in rows])), 3) for j in joints}
        summary = dict(rmse_deg=mean("rmse_deg"), bias_deg=mean("bias_deg"), rmse_at_lag_deg=mean("rmse_at_lag_deg"),
                       rmse_arm_mean_deg=round(float(np.mean([r["rmse_arm_mean_deg"] for r in rows])), 3),
                       rmse_arm_mean_max_deg=round(float(np.max([r["rmse_arm_mean_deg"] for r in rows])), 3),
                       rmse_head_mean_deg=round(float(np.mean([r["rmse_head_mean_deg"] for r in rows])), 3),
                       rmse_arm_mean_at_lag_deg=round(float(np.mean([r["rmse_arm_mean_at_lag_deg"] for r in rows])), 3),
                       best_lag_ms=[r["best_lag_ms"] for r in rows])
        print("\nmean over recordings (deg): " + ", ".join(f"{j.replace('left_arm_', 'L.').replace('right_arm_', 'R.')} "
                                                       f"{v}" for j, v in summary["rmse_deg"].items()))
        print(f"arm mean {summary['rmse_arm_mean_deg']} (max {summary['rmse_arm_mean_max_deg']}), head mean "
              f"{summary['rmse_head_mean_deg']}; after the best delay: arm {summary['rmse_arm_mean_at_lag_deg']}")
        if out:
            json.dump(dict(created=time.strftime("%Y-%m-%d %H:%M:%S"), what="commanded (.goal) vs measured (.pos), "
                           "motion start to end, grippers excluded", rows=rows, summary=summary), open(out, "w"), indent=1)
            print(f"-> {out}")
    return rows


def sensitivity(ep_dirs, densities, out=None):
    """RQ3 technical comparison with other basis densities (research line 2026-11-29): the frozen rules with only
    the density changed; the frozen density runs too, as the reference. Nothing is written but the summary."""
    r = load_rules()
    if not r.get("frozen"):
        raise SystemExit("sensitivity runs on the frozen rules: freeze them first (freeze-rules)")
    ref = r["params"]["basis_density"]
    dens_all = [ref] + [x for x in densities if x != ref]
    rows = []
    for d in ep_dirs:
        check_allowed(d, None)
        try:
            seg = segment(d, None, None, previous_overrides(d))
        except ValueError as e:
            print(f"{d}: skipped ({e})"); continue
        for dens in dens_all:
            ev = variant(seg, dict(seg["cfg"], basis_density=dens))
            rows.append(dict(episode=episode_name(d), density=dens, reference=dens == ref, **ev))
            o, c = ev["original"], ev["reconstruction"]
            print(f"{episode_name(d):28s} dens {dens:>4}{' (frozen)' if dens == ref else '         '} arm "
                  f"{ev['rmse_arm_mean_deg']:5.2f} deg  path x{ev['path_ratio']}  height {ev['height_diff_m'] * 100:+.1f} cm  "
                  f"pauses {o['pauses']}->{c['pauses']} ({o['pause_total']}->{c['pause_total']} s)  "
                  f"head-arm onset {o['head_arm_onset_s']}->{c['head_arm_onset_s']} s", flush=True)
    if out:
        json.dump(dict(created=time.strftime("%Y-%m-%d %H:%M:%S"), format=FORMAT, frozen_density=ref,
                       densities=dens_all, rules_frozen_at=r.get("frozen_at"), rows=rows), open(out, "w"), indent=1)
        print(f"-> {out}")
    return rows


def sweep(ep_dirs, densities, mins, out=None):
    """reconstruction error vs basis density and lower bound, on development recordings (files are not written
    except the summary). Earlier manual decisions in each episode's encoding.json are applied."""
    rows = []
    for d in ep_dirs:
        check_allowed(d, None)
        try:
            seg = segment(d, None, None, previous_overrides(d))
        except ValueError as e:
            print(f"{d}: skipped ({e})"); continue
        for bmin in mins:
            for dens in densities:
                c = dict(seg["cfg"], basis_density=dens, basis_min=bmin)
                ev = variant(seg, c)
                rows.append(dict(episode=episode_name(d),
                                 duration_s=round(seg["bounds"][-1] - seg["bounds"][0], 1),
                                 density=dens, basis_min=bmin, rmse_arm_deg=ev["rmse_arm_mean_deg"],
                                 rmse_head_deg=ev["rmse_head_mean_deg"], path_ratio=ev["path_ratio"],
                                 path_ratio_left=ev["path_ratio_left"], path_ratio_right=ev["path_ratio_right"],
                                 height_diff_cm=round(ev["height_diff_m"] * 100, 2),
                                 params=ev["size"]["total_params"], raw_values=ev["size"]["raw_values"],
                                 params_per_raw=ev["size"]["params_per_raw_value"],
                                 moving_pieces=ev["size"]["moving_pieces"]))
                r = rows[-1]
                print(f"{r['episode']:28s} dens {dens:>4} min {bmin}  arm {r['rmse_arm_deg']:6.2f} deg  head "
                      f"{r['rmse_head_deg']:5.2f}  path x{r['path_ratio']}  height {r['height_diff_cm']:+.1f} cm  "
                      f"params/raw {r['params_per_raw']:.3f}  pieces {r['moving_pieces']}", flush=True)
    if out:
        json.dump(dict(created=time.strftime("%Y-%m-%d %H:%M:%S"), format=FORMAT, densities=densities, mins=mins,
                       rows=rows, params={k: v for k, v in DEFAULTS.items() if k not in ("basis_density", "basis_min")}),
                  open(out, "w"), indent=1)
        print(f"-> {out}")
    return rows


def print_report(r):
    print(f"\n{r['episode']}  (basis {r['basis']})")
    print(f"  RMSE arm mean {r['rmse_arm_mean_deg']} deg, head mean {r['rmse_head_mean_deg']} deg | "
          + ", ".join(f"{k.replace('left_arm_', 'L.').replace('right_arm_', 'R.')} {v}" for k, v in r["rmse_deg"].items()))
    z = r["size"]
    ob = r.get("object") or {}
    if ob:
        print(f"  object: grasp {ob['grasp']['arm']} {ob['grasp']['t']}s, arrival {ob['arrival']['arm']} {ob['arrival']['t']}s, "
              f"release {ob['release']['arm']} {ob['release']['t']}s, handovers "
              + (", ".join(f"{h['from_arm']}->{h['to_arm']} {h['t']}s ({h['phase']})" for h in ob["handovers"]) or "none"))
    print(f"  path left x{r.get('path_ratio_left')}, right x{r.get('path_ratio_right')}; head moves {r.get('head_moves')}")
    print(f"  path x{r['path_ratio']}, max height {r['height_diff_m'] * 100:+.1f} cm | {z['moving_pieces']} moving pieces, "
          f"{z['total_params']} parameters for {z['raw_values']} raw values ({z['params_per_raw_value']:.3f})")
    o, c = r["original"], r["reconstruction"]
    for key in ("total", "pauses", "pause_total", "gripper_cycles_left", "gripper_cycles_right", "path_left_m",
                "path_right_m", "max_height_m", "head_pan_range_deg", "head_arm_onset_s"):
        print(f"  {key:20s} original {o[key]!s:>8}   reconstruction {c[key]!s:>8}")
    for ph in PHASES:
        print(f"  {ph:20s} original {o['phase_durations'][ph]:>8}   reconstruction {c['phase_durations'][ph]:>8}")
    g = r.get("gripper") or {}
    for cy in g.get("cycles", []):
        print(f"  gripper #{cy['n']:<2} {cy['side'][0]} {cy['cls']:8s}{'+release' if cy.get('release') else '':8s} "
              f"{cy['phase'] or '':9s} close {cy['close']:6.1f}s hold {cy['hold_s']}s travel {cy['travel_m']}m  ({cy['why']})")
    if g.get("review"):
        print(f"  TO CONFIRM: {', '.join(g['review'])}  (--set c<n>=cycle or --set grasp=<n>, with --why ...)")


def stats(ep_dirs, cfg=None):
    """per episode: speed distribution while the arm is still vs moving, and the pauses the current thresholds find"""
    for d in ep_dirs:
        try:
            seg = segment(d, cfg=cfg)
        except ValueError as e:
            print(f"{d}: {e}"); continue
        V = seg["V"]
        sp = np.abs(V[:, DMP_COLS]).max(axis=1)
        a, b = seg["bounds"][0], seg["bounds"][-1]
        m = (seg["t"] >= a) & (seg["t"] <= b)
        q = np.percentile(sp[m], [5, 10, 25, 50, 75, 95])
        print(f"\n{d}\n  phases {[round(x, 2) for x in seg['bounds']]} s")
        print(f"  max joint speed during the demonstration (deg/s): p5 {q[0]:.1f} p10 {q[1]:.1f} p25 {q[2]:.1f} "
              f"median {q[3]:.1f} p75 {q[4]:.1f} p95 {q[5]:.1f}")
        print(f"  pauses with v_pause={seg['cfg']['v_pause']} deg/s, min {seg['cfg']['pause_min']} s: "
              + (", ".join(f"{p['phase']} {p['t_start']}s +{p['duration']}s" for p in seg["pauses"]) or "none"))
        for cy in seg["cycles"]:
            print(f"  gripper #{cy['n']:<2} {cy['side'][0]} {cy['class']:8s}{'+release' if cy.get('release') else '':8s} "
                  f"{cy['phase']:9s} close {cy['close']['t']:6.1f}s hold {cy['hold_s']}s travel {cy['travel_m']}m  ({cy['why']})")
        print(f"  object: {seg['object']}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("cmd", choices=["stats", "encode", "generate", "compare", "all", "freeze", "sweep", "freeze-rules",
                                    "exec-error", "sensitivity"])
    ap.add_argument("episodes", nargs="+")
    ap.add_argument("--arm")
    ap.add_argument("--densities", help="sweep (default 0.5,1,2,3,4,6,8) / sensitivity (default 3,6): basis per s")
    ap.add_argument("--mins", default="3,5", help="sweep: lower bounds on the basis count")
    ap.add_argument("--out", help="sweep: summary JSON")
    NUM = ("basis_density", "basis_min", "v_move", "v_pause", "pause_min", "grip_delta", "vz_descend", "rest_tol", "grasp_hold_min",
           "grasp_travel_min", "review_travel_min")
    for k in NUM:
        ap.add_argument("--" + k, type=float)
    ap.add_argument("--set", action="append", default=[],
                    help="boundary override, e.g. place=12.3 (s from first row); grasp=<n> chooses the grasp / release "
                         "gripper cycle; c<n>=cycle decides a cycle to confirm")
    ap.add_argument("--why", help="reason for the overrides (logged in encoding.json)")
    a = ap.parse_args()
    cfg = {k: getattr(a, k) for k in NUM if getattr(a, k) is not None}
    ov = dict(s.split("=", 1) for s in a.set)
    if ov and not a.why:
        raise SystemExit("every manual adjustment needs --why")
    if a.cmd == "stats":
        for d in a.episodes:
            check_allowed(d, None)
        return stats(a.episodes, cfg)
    if a.cmd == "sweep":
        return sweep(a.episodes, [float(x) for x in (a.densities or "0.5,1,2,3,4,6,8").split(",")],
                     [int(x) for x in a.mins.split(",")], a.out)
    if a.cmd == "sensitivity":
        return sensitivity(a.episodes, [float(x) for x in (a.densities or "3,6").split(",")], a.out)
    if a.cmd == "exec-error":
        return exec_error(a.episodes, a.out)
    if a.cmd == "freeze-rules":  # the episodes argument is not used: pass "-"
        if not a.why:
            raise SystemExit("freeze-rules needs --why")
        r = load_rules()
        if r.get("frozen"):
            raise SystemExit(f"rules already frozen at {r.get('frozen_at')}")
        params = dict(DEFAULTS, **cfg)
        json.dump(dict(frozen=True, frozen_at=time.strftime("%Y-%m-%d %H:%M:%S"), why=a.why,
                       version=FORMAT, dev_participants=list(DEV_PARTICIPANTS), params=params),
                  open(RULES_FILE, "w"), indent=1)
        print("rules frozen -> " + RULES_FILE)
        print(json.dumps(params, indent=1))
        return
    if a.cmd == "freeze":  # analysis-plan section 7: rules frozen before the Part C reconstructions are filmed
        if not a.why:
            raise SystemExit("freeze needs --why")
        for d in a.episodes:
            p = os.path.join(d, "encoding", "encoding.json")
            enc = json.load(open(p))
            if enc.get("review"):
                raise SystemExit(f"{p}: gripper cycles still to confirm: {', '.join(enc['review'])}")
            enc["frozen"] = True
            enc["edits"].append(dict(at=time.strftime("%Y-%m-%d %H:%M:%S"), what="frozen", why=a.why))
            json.dump(enc, open(p, "w"), indent=1)
            print(f"frozen {p}")
        return
    for d in a.episodes:
        if a.cmd in ("encode", "all"):
            enc, p = encode(d, a.arm, cfg, ov, a.why)
            print(f"encoded {d}: phases {[ph['duration'] for ph in enc['phases']]} s, {len(enc['pauses'])} pauses, "
                  f"{enc['size']['moving_pieces']} moving pieces -> {p}")
        if a.cmd in ("generate", "compare"):
            check_allowed(d, None)
        if a.cmd in ("generate", "all"):
            enc = json.load(open(os.path.join(d, "encoding", "encoding.json")))
            t, _ = write_reconstruction(enc, os.path.join(d, "encoding", "reconstruction.csv"))
            print(f"reconstruction {t[-1]:.2f} s -> {os.path.join(d, 'encoding', 'reconstruction.csv')}")
        if a.cmd in ("compare", "all"):
            print_report(compare(d))


if __name__ == "__main__":
    main()
