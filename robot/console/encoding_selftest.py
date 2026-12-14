"""Self-test of encoding.py on a synthetic demonstration with known structure (2026-11-24).

Builds a fake episode (robot.csv, meta.json, events.jsonl) of one left-arm placing movement:
  1.0 s still | Reach 2.0 s | gripper closes | Approach 1.5 s incl. a 1.0 s pause | Place 1.2 s | gripper opens |
  Retreat 2.0 s back to the rest pose | 1.0 s still
then runs encode -> generate -> compare and checks that the phases, the pause and the trajectory come back.
The Approach -> Place boundary is given as an override (the synthetic arm has no real target zone).
Usage: encoding_selftest.py [--density 2 --basis_min 4]
"""
import argparse, csv, json, math, os, shutil, sys, tempfile

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import encoding as en  # noqa: E402

ARMJ = ["left_arm_" + j for j in en.ARM]
ARMR = ["right_arm_" + j for j in en.ARM]
ALL = en.HEAD + ARMJ + ["left_arm_gripper"] + ARMR + ["right_arm_gripper"]  # v3: both arms in robot.csv


def write_episode(dirpath, rows):
    """rows: (t, head[2], left[5], left grip, right[5], right grip)"""
    os.makedirs(dirpath, exist_ok=True)
    with open(os.path.join(dirpath, "robot.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["t", "mode"] + [f"{j}.{k}" for j in ALL for k in ("pos", "goal", "torque")])
        for ti, head, ql, gl, qr, gr in rows:
            vals = list(head) + list(ql) + [gl] + list(qr) + [gr]
            w.writerow([f"{1000 + ti:.4f}", "teleop"] + sum([[f"{v:.3f}", f"{v:.3f}", 1] for v in vals], []))
    json.dump(dict(arms="both", t_start=1000.0, episode=1, scenario="selftest", participant="selftest"),
              open(os.path.join(dirpath, "meta.json"), "w"))
    open(os.path.join(dirpath, "events.jsonl"), "w").close()


def build_handover(dirpath, hz=50.0):
    """v3: the left arm grasps (3.0 s) and carries; the right arm takes the object over (closes 4.4 s, the left opens
    4.8 s) and releases it (6.5 s); both arms back at rest by 8.5 s."""
    reach_to = np.array([20.0, -30.0, 40.0, 10.0, 15.0]); mid_l = np.array([-10.0, -10.0, 30.0, 20.0, 0.0])
    mid_r = np.array([10.0, -10.0, 30.0, 20.0, 0.0]); place_r = np.array([-30.0, 10.0, 10.0, 30.0, 0.0])
    rows = []
    for ti in np.arange(0, 9.7, 1 / hz):
        # left: reach 1-3, close 3.0, carry to mid 3.2-4.4, hold, open 4.8, back to rest 4.9-7.0
        ql = reach_to * ease((ti - 1.0) / 2.0) if ti < 3.2 else (reach_to + (mid_l - reach_to) * ease((ti - 3.2) / 1.2) if ti < 4.9
                                                                  else mid_l * (1 - ease((ti - 4.9) / 2.1)))
        gl = 60.0 if ti < 3.0 else (60.0 * (1 - ease((ti - 3.0) / 0.2)) if ti < 4.8 else 60.0 * ease((ti - 4.8) / 0.2))
        # right: rest until 3.0, to mid by 4.3, close 4.4, carry to the tray 4.9-6.4, open 6.5, back to rest 6.6-8.5
        qr = np.zeros(5) if ti < 3.0 else (mid_r * ease((ti - 3.0) / 1.3) if ti < 4.9 else
                                           (mid_r + (place_r - mid_r) * ease((ti - 4.9) / 1.5) if ti < 6.6 else
                                            place_r * (1 - ease((ti - 6.6) / 1.9))))
        gr = 60.0 if ti < 4.4 else (60.0 * (1 - ease((ti - 4.4) / 0.2)) if ti < 6.5 else 60.0 * ease((ti - 6.5) / 0.2))
        rows.append((ti, np.array([2.0 * math.sin(0.5 * ti), 0.0]), ql, gl, qr, gr))
    write_episode(dirpath, rows)


def ease(u):
    u = np.clip(u, 0, 1)
    return u * u * (3 - 2 * u)


def build(dirpath, hz=50.0):
    t = np.arange(0, 9.7, 1 / hz)
    reach_to = np.array([20.0, -30.0, 40.0, 10.0, 15.0])     # pose degrees at the object
    above = np.array([35.0, -20.0, 30.0, 20.0, 15.0])        # above the tray
    down = np.array([35.0, -5.0, 25.0, 30.0, 15.0])          # placing
    rows = []
    for ti in t:
        if ti < 1.0:
            q = np.zeros(5); g = 60.0
        elif ti < 3.0:                                         # Reach, with a 0.4 s gripper attempt at 1.5 s
            q = reach_to * ease((ti - 1.0) / 2.0)
            g = 60.0 * (1 - ease((ti - 1.5) / 0.15)) if ti < 1.9 else 60.0 * ease((ti - 1.9) / 0.15)
        elif ti < 4.5:                                         # Approach: move 0.5 s, pause 1.0 s
            u = (ti - 3.0) / 0.5
            q = reach_to + (above - reach_to) * ease(u); g = 60.0 * (1 - ease((ti - 3.0) / 0.2))
        elif ti < 5.7:                                         # Place
            q = above + (down - above) * ease((ti - 4.5) / 1.2); g = 0.0
        elif ti < 7.7:                                         # Retreat
            q = down * (1 - ease((ti - 5.7) / 2.0)); g = 60.0 * ease((ti - 5.7) / 0.2)
        else:
            q = np.zeros(5); g = 60.0
        head = np.array([2.0 * math.sin(0.5 * ti), 0.0])   # slow head sway (< 1 deg/s), below the pause threshold
        rows.append((ti, head, q, g, np.zeros(5), 60.0))  # the right arm stays at rest, gripper open
    write_episode(dirpath, rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--density", type=float, default=2.0)
    ap.add_argument("--basis_min", type=int, default=4)
    a = ap.parse_args()
    root = tempfile.mkdtemp(prefix="enc_selftest_")
    ep = os.path.join(root, "episode")
    try:
        build(ep)
        try:  # with the default 15 cm the synthetic grasp (10 cm) does not qualify: encoding must be refused
            en.encode(ep, "left", dict(basis_density=a.density, basis_min=a.basis_min), dict(place=4.5), "synthetic")
            refused = False
        except ValueError:
            refused = True
        # the synthetic arm moves less than a real one: grasp travel threshold 8 cm for the rest of the test
        enc, _ = en.encode(ep, "left", dict(basis_density=a.density, basis_min=a.basis_min, grasp_travel_min=0.08), dict(place=4.5),
                           "synthetic: no target zone")
        t, Y = en.write_reconstruction(enc, os.path.join(ep, "encoding", "reconstruction.csv"))
        r = en.compare(ep)
        en.print_report(r)
        durs = [p["duration"] for p in enc["phases"]]
        checks = [
            ("motion start ~1.0 s", abs(enc["events"]["motion_start"] - 1.0) < 0.25),
            ("4 phases with Reach ~2.0 s", abs(durs[0] - 2.0) < 0.3),
            ("one pause ~1.0 s in Approach", len(enc["pauses"]) == 1 and enc["pauses"][0]["phase"] == "Approach"
             and abs(enc["pauses"][0]["duration"] - 1.0) < 0.25),
            ("reconstruction keeps the pause", r["reconstruction"]["pauses"] == 1),
            ("total duration within 0.2 s", abs(r["reconstruction"]["total"] - r["original"]["total"]) < 0.2),
            ("arm RMSE below 3 deg", r["rmse_arm_mean_deg"] < 3.0),
            ("manual override logged with reason", enc["edits"] and enc["edits"][-1]["why"]),
            ("no qualifying grasp -> refused", refused),
            ("gripper cycle + grasp/release found", [cy["class"] for cy in enc["gripper"]["cycles"]] == ["cycle", "grasp"]),
            ("right arm (at rest) encoded too, error tiny", r["rmse_deg"]["right_arm_shoulder_lift"] < 0.5),
            ("Reach -> Approach at the grasp (~3.1 s)", abs(durs[0] + enc["events"]["motion_start"] - 3.1) < 0.2),
            ("reconstruction keeps both gripper cycles", r["reconstruction"]["gripper_cycles_left"] == 2),
            ("gripper RMSE below 3 %", r["rmse_deg"]["left_arm_gripper"] < 3.0),
        ]
        # v3: handover (left grasps, right takes over and releases); no zone in the synthetic data -> place by hand,
        # and the release chosen by hand (two cycles meet the thresholds and none is released in a zone)
        ep2 = os.path.join(root, "handover")
        build_handover(ep2)
        enc2, _ = en.encode(ep2, None, dict(basis_density=a.density, basis_min=a.basis_min, grasp_travel_min=0.05),
                            dict(place=5.6, grasp=1, release=2), "synthetic handover: no target zone")
        r2 = en.compare(ep2)
        print(); en.print_report(r2)
        ob = enc2["object"]
        checks += [
            ("handover found: left -> right at ~4.8 s", len(ob["handovers"]) == 1 and ob["handovers"][0]["from_arm"] == "left"
             and ob["handovers"][0]["to_arm"] == "right" and abs(ob["handovers"][0]["t"] - 4.8) < 0.2),
            ("grasp left, release right", ob["grasp"]["arm"] == "left" and ob["release"]["arm"] == "right"),
            ("classes: left grasp, right handover + release", [(cy["side"], cy["class"], bool(cy.get("release")))
                                                               for cy in enc2["gripper"]["cycles"]]
             == [("left", "grasp", False), ("right", "handover", True)]),
            # right arm within rest_tol (5 deg) at ~7.97 s, the left one already at ~6.4 s: the end waits for both
            ("end waits for both arms (~7.97 s)", abs(enc2["events"]["end"] - 7.97) < 0.15),
            ("both grippers rebuilt (left 1, right 1)", r2["reconstruction"]["gripper_cycles_left"] == 1
             and r2["reconstruction"]["gripper_cycles_right"] == 1),
            ("two-arm RMSE below 3 deg", r2["rmse_arm_mean_deg"] < 3.0),
        ]
        print()
        for name, ok in checks:
            print(f"  {'PASS' if ok else 'FAIL'}  {name}")
        sys.exit(0 if all(ok for _, ok in checks) else 1)
    finally:
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    main()
