### Question

Can the Agibot-D1 follow a short waypoint route and then use a visual landmark for a local approach?

### Approach

The ROS 2 mission starts with a configurable three-waypoint walk. At a waypoint, the mission can use an AprilTag to guide the final approach. This lets us evaluate waypoint walking and tag-guided approach separately.
