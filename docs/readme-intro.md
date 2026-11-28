# Robot Research Milestone

[Read the project report on GitHub Pages ↗](https://acecheshire.github.io/DEMO_REPO/)

## Research question

Can the Agibot-D1 follow a short waypoint route and then use a visual landmark for a local approach? We start with waypoint walking as the baseline so that route following and tag-guided approach can be evaluated separately.

## Experimental approach

The first ROS 2 scenario uses a configurable three-waypoint route. At a waypoint, the mission can optionally use an AprilTag to guide the final approach. The case study follows the progression from implementing those behaviors to checking them on hardware.
