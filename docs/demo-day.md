# Your Robot, Your Way

*Personalised Robot Behaviour Through VR Teleoperation · TU/e Industrial Design · M2.1 Final Master Project Preparation · December 2026*

![Your robot, your way. A robot gripper holds a tissue.](images/your-robot-your-way.jpg)

Imagine asking a robot to bring you a tissue. If you have just spilled a drink, you might want it to move straight to the table. Over a leisurely meal, you might welcome a glance in your direction before it lets go. The task has the same endpoint. What would you want the robot to do along the way?

## What people did

Sixteen people without robotics experience used the same physical robot in two situations with different levels of urgency. The robot placed a tissue on a mat within reach of a seated person. The mobile base stayed still.

1. **Demonstrate.** Look through the head camera and move the robot’s arm with a VR controller. The wrist cameras help with grasping.
2. **Review.** Watch the movement from the other side of the table. The outside view shows what the person receiving the tissue would see.
3. **Refine.** Try a change, select a preferred version and explain the choice. A detail that feels deliberate in the headset can look quite different from across the table.

The [recording format](recording-format.md) keeps camera timestamps, robot commands and measured joint positions together. This gives the researcher a way to locate the movement someone is describing.

## How a demonstration becomes a behaviour pattern

Consider a short pause. The joint trace can tell us when the arm stopped. To understand why, we also need the demonstrator’s account. I designed a five-layer representation that keeps both kinds of information linked to the same part of the movement.

![Five layers aligned to one timeline. The original and reconstructed right-elbow trajectories are plotted between task events and the demonstrator’s annotations.](images/behaviour-pattern.jpg)

*Example from my own calibration recording. The intention labels are draft annotations. The plot illustrates the method.*

| Layer | What it records | Example question |
|---|---|---|
| 0 · Context | Task, objects and situation | Was the person in a hurry? |
| 1 · Structure | Phases, grasp, release and pauses | Did the arm stop before or after release? |
| 2 · Trajectory | How the arm and head joints move within each segment | How did the elbow move as the tissue approached the mat? |
| 3 · Movement qualities | Measured features such as timing, speed and path | How long did the pause last? |
| 4 · Intention | The demonstrator’s explanation and any uncertainty | Did they want the robot to pause there? |

The research prototype splits the commanded joint trajectories at events and pauses, then fits a dynamic movement primitive (DMP) to each moving segment. Layers 1 and 2 supply the information for reconstruction. The other layers help evaluate the result. Labelling a pause as accidental does not automatically remove it from the motion.

## What the comparison can tell us

For a person who wanted the robot to pause before release, a useful check is whether that pause still occurs at the same moment relative to release. A small average joint error alone cannot answer that question. The study also asks whether people can recognise the intended differences between movements.

**Status at Demo Day.** Demonstration sessions were complete. Reconstruction and perceptual evaluation were still under investigation. This page describes the design and study procedure. It makes no claim that the robot has learned a personal style or can transfer it to a new task.

## Where to start in this repository

| To explore | Open |
|---|---|
| How a controller movement drives the arm | [Teleoperation pipeline](../robot/teleop.py) |
| How the headset gets its camera views | [Video service](../robot/video_daemon.py) |
| What gets stored during a demonstration | [Recorder](../robot/console/recorder.py) |
| How the console replays an episode | [Playback interface](../robot/console/web/playback.js) |

[Run the motion encoder](encoding.md) to reproduce the executable layers and inspect a comparison report. The optional ACT training tools support a separate workflow. Intent annotations come from human review.

[Back to the project](../README.md) · [Hardware](hardware-notes.md) · [Setup](setup.md)
