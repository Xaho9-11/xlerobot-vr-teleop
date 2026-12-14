# XLeRobot VR Teleoperation

![Your robot, your way. A robot gripper holds a tissue.](docs/images/your-robot-your-way.jpg)

**Control a physical [XLeRobot](https://github.com/Vector-Wangel/XLeRobot) from a Meta Quest 3, then review the same movement from four camera angles.** The robot turns its camera head as you look around. A browser console shows the digital twin, joint data and recording timeline.

[Set up the robot](docs/setup.md) · [Explore the architecture](docs/architecture.md) · [Inspect a recording](docs/recording-format.md) · [Run the encoder](docs/encoding.md) · [Read the Demo Day study](docs/demo-day.md)

## Your Robot, Your Way

When a robot brings someone a tissue, a pause might give them time to reach for it. It might also be the moment the operator struggled with the controls. **How can we tell which details someone wants the robot to repeat?**

I built this platform for my MSc design research at TU/e Industrial Design and presented it at Demo Day in December 2026. Sixteen people used VR to demonstrate the same task in a relaxed situation and an urgent one. They watched their movements from across the table, tried changes and explained what they wanted to keep.

## From demonstration to motion

![Show the robot how. A Quest controller and a robot gripper lifting a napkin.](docs/images/show-the-robot-how.jpg)

The [encoder](robot/console/encoding.py) breaks a demonstration into phases and fits a dynamic movement primitive (DMP) to each moving segment. It stores pauses and gripper events explicitly. The robot can then reconstruct the motion from the encoding file. The demonstrator’s explanation stays separate, so you can check what survives without assuming every recorded detail was intentional.

[Try the synthetic example](docs/encoding.md) · [See the five layers in the study](docs/demo-day.md)

## Inside the console

### Robot view

Select an arm, check the target zone and follow the robot’s pose in the digital twin. The panel on the right shows individual joint positions when the hardware is connected.

![Dark Robot view showing the digital twin, target zone, teleoperation settings and joint controls.](docs/images/digital-twin.png)

### Playback view

Scrub through a recording to compare the third-person view with the head and wrist cameras. The timeline lets you mark events frame by frame without moving the physical arms.

![Dark Data view showing the researcher's own P00 demonstration with four synchronised camera views and an event timeline.](docs/images/playback.png)

The console opens in **dark mode** with English labels on a fresh browser profile. Use the theme and language controls to switch to light mode or Chinese. Preferences stay in the browser.

## What it does

| Component | Capabilities |
|---|---|
| **VR teleoperation** | Joint-correspondence arm mapping (the operator's upper arm, elbow and wrist map onto the robot's joints, so a stretched arm gives a stretched robot arm), clutch on the grip, gripper on the trigger, head follows the headset. One-gesture body calibration. ~50 Hz control loop. |
| **Headset view** | Head camera with both wrist cameras as picture-in-picture, streamed over WebRTC (H.264) to a patched Quest app; a minimal HUD for calibration prompts, recording state and confirmations. |
| **Robot core** | One process owns both servo buses: mode machine (idle → hold → ready → teleop → fold), smooth glides, fixed fold pose, joint limits, tracking-error stop, software e-stop. |
| **Console** | Browser UI with a live digital twin (URDF + MJCF in three.js), joint telemetry, recording controls, playback of recordings in the twin with synchronised videos, post-hoc event marking, export and training jobs. |
| **Behaviour encoding** | Segment, reconstruct and compare both arms and head. Review gripper events and annotate head movements on the timeline. |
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
  console/encoding.py   event segmentation, DMP fitting, reconstruction and comparison
  console/demo.py       Demo Day mode and recording filters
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
- The browser language switch does not translate saved labels, operator notes or the headset HUD.
- Show mode filters recordings for a demo. Keep the console on a trusted network and use a separate data directory for public demonstrations.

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
