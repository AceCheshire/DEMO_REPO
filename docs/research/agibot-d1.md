### Question

Can the Agibot-D1 follow a predefined route and use a visual landmark to guide its final approach?

### Approach

The ROS 2 mission uses a configurable three-waypoint route to evaluate waypoint walking. The next experiment will add an AprilTag at a waypoint and test how the robot uses it to guide its final approach.

---

<!-- lang: zh-CN -->

### 研究问题

我们想验证两件事。Agibot-D1 能否沿预设路线行走？接近目标时，能否借助视觉地标调整方向？

### 实验方法

我们先在 ROS 2 中用一条可配置的三航点路线验证行走能力。接下来将在其中一个航点设置 AprilTag，测试机器人能否借助标签接近目标。
