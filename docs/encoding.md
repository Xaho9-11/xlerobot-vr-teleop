# Reconstruct a demonstration

The [motion encoder](../robot/console/encoding.py) takes the joint **commands** stored in an episode and generates a new command trajectory from a compact representation. It works offline. You can compare the two trajectories without running the robot, training a policy or collecting study data.

## Run a synthetic example

Use Python with NumPy from the repository root. The kinematics code needs the XLeRobot URDF at `~/code/XLeRobot/simulation/xlerobot/xlerobot.urdf` and the two tracked JSON files in `robot/console/web/`. See [setup](setup.md) for the hardware repository. No cameras, headset or servo buses are needed.

```bash
python robot/console/encoding_selftest.py
python robot/console/demo_selftest.py
```

The first test makes temporary episodes including a pause and a transfer between arms. It checks segmentation, reconstruction error, gripper cycles and rejection of an invalid grasp. The second uses disposable mock files to check show-mode filtering and cleanup. Both exit with a nonzero status on failure. On Windows, use a temporary directory on the same drive as your home directory for the encoding test.

## From commands to reconstruction

1. **Find events.** Extract close/open cycles for each gripper. Track which arm carries the object, including transfers. Ambiguous grasps can require a recorded decision before encoding proceeds.
2. **Segment.** Use the grasp, target zone and release to separate reach, approach, place and retreat. Preserve pauses and gripper transitions separately.
3. **Fit.** Represent moving portions of the arms and head with discrete dynamic movement primitives. Keeping the grippers event-based prevents a brief closure from being smoothed away.
4. **Generate.** Reconstruct the commands from the saved representation. Compare them with the original commands before considering physical playback.

For your own development recording, point `EP` at a [recording directory](recording-format.md) outside the repository. Use a copy when experimenting, as these commands write derived files under the episode.

```bash
python robot/console/encoding.py encode "$EP"
python robot/console/encoding.py generate "$EP"
python robot/console/encoding.py compare "$EP"
```

The project reserves `P00` and `selftest` for development. Other recordings require a frozen configuration in `~/fmp_data/encoding_rules.json`. Choose and document parameters on your own development data before using `freeze-rules`. Freezing the rules fixes the settings across episodes. The separate `freeze` operation locks a particular encoding.

| Output under `encoding/` | Use |
|---|---|
| `cycles.json` | Inspect gripper cycles and any unresolved events. |
| `encoding.json` | Review phase boundaries, motion parameters, pauses and overrides. |
| `reconstruction.csv` | Inspect the reconstructed commands. |
| `report.json` | Compare timing, movement features and joint errors. |
| `head_events.json` | Review head movements derived by the optional [head event detector](../robot/console/head_events.py). |

The [feature extractor](../robot/console/part_a_features.py) writes a CSV summary of final takes to standard output. Keep that output private. A pause can be measured from the trajectory, but the reason for it needs human interpretation. See the [five-layer design](demo-day.md) for how these observations fit together.

## Browser tools

The Data view supports event review and encoding jobs. [Preview generation](../robot/console/make_previews.py) optionally creates easier-to-seek video copies using FFmpeg in the LeRobot environment. Originals remain the input for analysis.

Show mode narrows the console to demonstration and development recordings. Use an isolated, clean profile for exhibitions. It is a display filter, not an access-control system. The demo purge command permanently removes demo recordings and related files. The synthetic tests never require purging your own recordings.
