# XLeRobot VR Teleoperation

![Show the robot how. A Quest controller and a robot gripper lifting a napkin.](docs/images/show-the-robot-how.jpg)

**Control a physical [XLeRobot](https://github.com/Vector-Wangel/XLeRobot) from a Meta Quest 3, then review the same movement from four camera angles.** The robot turns its camera head as you look around. A browser console shows the digital twin, joint data and recording timeline.

[Set up the robot](docs/setup.md) · [Explore the architecture](docs/architecture.md) · [Inspect a recording](docs/recording-format.md) · [Read the Demo Day study](docs/demo-day.md)

## Your Robot, Your Way

When a robot brings someone a tissue, a pause might give them time to reach for it. It might also be the moment the operator struggled with the controls. **How can we tell which details someone wants the robot to repeat?**

I built this platform for my MSc design research at TU/e Industrial Design and presented it at Demo Day in December 2026. Sixteen people used VR to demonstrate the same task in a relaxed situation and an urgent one. They watched their movements from across the table, tried changes and explained what they wanted to keep.

![Four-camera review in the browser console, with the third-person view enlarged and head and wrist views alongside.](docs/images/playback.jpg)

*Researcher calibration run. The timeline links the view from across the table to the head and wrist cameras. The screenshots show the English Demo Day interface. The UI in this checkout is in Chinese.*

The [study walkthrough](docs/demo-day.md) shows how the research prototype links a demonstrator’s explanation to a movement and reconstructs it from a five-layer behaviour pattern. This repository contains the teleoperation, recording and review software. The experimental encoder and study data are separate.

## Inside the console

![XLeRobot digital twin between the teleoperation settings and joint telemetry, shown with the hardware disconnected.](docs/images/digital-twin.jpg)

During a session the operator sees the head camera with two wrist views. The researcher can select an arm, follow the robot’s pose, start a recording and mark events from the browser. During review, the same console can play back a recording in the digital twin without moving the physical arms.

## What it does

| Component | Capabilities |
|---|---|
| **VR teleoperation** | Joint-correspondence arm mapping (the operator's upper arm, elbow and wrist map onto the robot's joints, so a stretched arm gives a stretched robot arm), clutch on the grip, gripper on the trigger, head follows the headset. One-gesture body calibration. ~50 Hz control loop. |
| **Headset view** | Head camera with both wrist cameras as picture-in-picture, streamed over WebRTC (H.264) to a patched Quest app; a minimal HUD for calibration prompts, recording state and confirmations. |
| **Robot core** | One process owns both servo buses: mode machine (idle → hold → ready → teleop → fold), smooth glides, fixed fold pose, joint limits, tracking-error stop, software e-stop. |
| **Console** | Browser UI with a live digital twin (URDF + MJCF in three.js), joint telemetry, recording controls, playback of recordings in the twin with synchronised videos, post-hoc event marking, export and training jobs. |
| **Recording** | Per-episode research record: robot state at the control rate, every headset message, events, and four cameras (head, two wrists, third-person) with per-frame capture times on one clock. |
| **Events** | Automatic study events, e.g. *arrived above the target* from forward kinematics and a calibrated zone, with hysteresis and dwell so edge jitter cannot create duplicates; manual and post-hoc marks kept separate from the raw record. |
| **Phone remote** | Large e-stop and long-press recording control for the experimenter's seat. |
| **Optional learning tools** | Export to LeRobot datasets; ACT training on the robot laptop with a live training page; offline evaluation of predicted vs. recorded actions. |

## Architecture

The demo uses two SO-101 arms and a pan–tilt camera head on an IKEA RÅSKOG cart. The base stays stationary during the study.

```mermaid
flowchart LR
    Q[Quest 3] -->|Head pose and controllers| C[Robot core]
    C -->|Joint targets| A[Arms and head]
    V[Four cameras] --> S[Video service]
    S -->|Head and wrist views| Q
    C -->|State and events| R[Episode]
    S -->|Timestamped video| R
    R -->|Review| B[Browser console]
    B -->|Controls| C
```

Four user services run on the onboard Ubuntu laptop. See [architecture](docs/architecture.md) for ports, processes and data flow, and [hardware notes](docs/hardware-notes.md) for the physical build.

## Repository layout

```
robot/              everything that runs on the robot laptop (deploy as ~/fmp_scripts)
  teleop.py         arm teleoperation pipeline (mapping, calibration, safety)
  head_follow.py    headset pose server (Reachy-Mini-daemon compatible) and head follow
  video_daemon.py   cameras, picture-in-picture, WebRTC, recording writers
  hud.py            headset HUD
  console/          robot core, recorder, console server, export, jobs, target zone, web UI, systemd units
  act_test/         ACT training runs, offline evaluation, training page
  tools/diagnostics bring-up and measurement scripts used while building the system
quest/              patch for the Quest app (HRI-EU/reachy-vr-quest) and a PC helper to control the headset over ADB
docs/               architecture, set-up, recording format, hardware notes
```

## Getting started

See [docs/setup.md](docs/setup.md). In short: assemble and calibrate the XLeRobot following its own
documentation, install LeRobot, copy `robot/` to `~/fmp_scripts`, create `xlerobot_ports.sh` from the example,
fetch the web libraries, enable the four services, and build the Quest app with the patch in `quest/`.

## Data and privacy

The images show project artwork, the console and the researcher’s own calibration run. Participant recordings, interviews and datasets are excluded. The recorder writes to `~/fmp_data` on the robot laptop. Keep recordings and exports outside the Git checkout.

## Status and limitations

- The e-stop in the console and the phone page is a **software** stop over Wi-Fi; add a hardware power switch for
  anything beyond supervised lab use.
- Calibrations, joint limits, camera ports and the twin's mounting offsets are specific to my robot; the files
  ending in `.example` show the format.
- User-facing text in the console and HUD is in Chinese (the language of the operators); code and documentation
  are in English.

## Acknowledgements

- [XLeRobot](https://github.com/Vector-Wangel/XLeRobot) hardware design and simulation assets (URDF/MJCF).
- [LeRobot](https://github.com/huggingface/lerobot) for servo drivers, datasets and ACT.
- The Quest app is [HRI-EU/reachy-vr-quest](https://github.com/HRI-EU/reachy-vr-quest) (MIT, Honda Research
  Institute Europe) with the changes in `quest/`.
- [three.js](https://threejs.org) and [urdf-loader](https://github.com/gkjohnson/urdf-loaders) for the digital twin.

See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

Developed with the help of AI coding assistants.

## License

MIT, see [LICENSE](LICENSE).
