# Robot Research Milestone

[Read the project report on GitHub Pages ↗](https://acecheshire.github.io/DEMO_REPO/)

![Schematic of the example walking route and the current milestone counts](assets/milestone.svg)

## [Agibot-D1 basic motion verification](projects/agibot-d1/README.md)

### Question

Can the Agibot-D1 follow a short waypoint route and then use a visual landmark for a local approach?

### Approach

The ROS 2 mission starts with a configurable three-waypoint walk. At a waypoint, the mission can use an AprilTag to guide the final approach. This lets us evaluate waypoint walking and tag-guided approach separately.

### Evidence

Waypoint walking has been validated. The ROS 2 mission also implements AprilTag detection and optional tag-guided approach.

**In progress.** 3 of 4 verification milestones complete.

**Next verification step.** Validate AprilTag-guided approach on D1 hardware

### Research log

**2026-11-28** · Completed waypoint walking validation. AprilTag-guided approach is the next verification milestone.

**2026-11-27** · Added the waypoint mission and documented the ROS 2 setup. The workspace includes offline tests for motion logic, tag recognition, and launch configuration.
