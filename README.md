# Robot Research Milestone

[Read the project report on GitHub Pages ↗](https://acecheshire.github.io/DEMO_REPO/)

## Research question

Can the Agibot-D1 follow a short waypoint route and then use a visual landmark for a local approach? We start with waypoint walking as the baseline so that route following and tag-guided approach can be evaluated separately.

## Experimental approach

The first ROS 2 scenario uses a configurable three-waypoint route. At a waypoint, the mission can optionally use an AprilTag to guide the final approach. The case study follows the progression from implementing those behaviors to checking them on hardware.

![Schematic of the example walking route and the current milestone counts](assets/milestone.svg)

## Verification and evidence

### [Agibot-D1 basic motion verification](projects/agibot-d1/README.md)

The AgiBot D1 ROS 2 workspace supports waypoint walking, AprilTag detection, and optional tag approach. It includes a configurable three-waypoint walking example.

**In progress.** 2 of 3 verification milestones complete.

**Next verification step.** Validate the demo route and tag approach on D1 hardware

## Research log

### 2026-11-27 · [Agibot-D1 basic motion verification](projects/agibot-d1/README.md)

Added the waypoint mission and documented the ROS 2 setup. The workspace includes offline tests for motion logic, tag recognition, and launch configuration.
