# Agibot-D1 basic motion verification

![Schematic of the example walking route and the current milestone counts](../../assets/milestone.svg)

[← Research overview](../../README.md)

## Question

Can the Agibot-D1 follow a predefined route and use a visual landmark to guide its final approach?

## Approach

The ROS 2 mission uses a configurable three-waypoint route to evaluate waypoint walking. The next experiment will add an AprilTag at a waypoint and test how the robot uses it to guide its final approach.

## Evidence

Waypoint walking has been validated. The ROS 2 mission also supports AprilTag detection and an optional tag-guided approach.

**Current status.** In progress

## Milestones

| Milestone | Status |
| --- | --- |
| Implement ROS 2 waypoint routing and a sample mission | Done |
| Implement AprilTag detection and optional tag approach | Done |
| Validate waypoint walking | Done |
| Validate AprilTag-guided approach on D1 hardware | Planned |

## Research log

**2026-11-28** · Discussed the research direction and outlined a public benchmark for multi-robot stair-climbing and water delivery.

**2026-11-27** · Validated waypoint walking and documented the ROS 2 mission setup. Offline tests cover motion logic, tag recognition, and launch configuration.

## Expected Responsibility Division

![Proposed dev branch and workstreams](../../assets/agibot-d1-responsibilities.svg)

**November 28 research discussion.** The next study will extend the motion work to a water-delivery task. A team of quadruped robots will carry water along routes that include stairs and deliver it to designated rooms. The robots will identify each destination by its door number or a visual marker such as an AprilTag.

The study will cover different stair configurations at ROHM Electronic Engineering Hall, Main Building, Zijing Building, Ziqiang Building, and No.6 Teaching Building. The team plans to integrate the simulated test environment as an Isaac plugin and release it as a public benchmark.

- **Tianle** will take minutes in Tencent Meeting, track and document progress on GitHub, develop a custom benchmark environment in the simulator, lead the hardware experiments, and write the paper’s experimental section.
- **Yafei and Baixiang** will design the stair-climbing algorithm and strategy for multiple quadrupeds, build the benchmark environment, take part in the hardware experiments, and write the paper’s algorithm section.
