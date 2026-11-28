# Robot Research Milestone

[View repository on GitHub ↗](https://github.com/AceCheshire/DEMO_REPO)

## [Agibot-D1 basic motion verification](projects/agibot-d1/README.md)

![Schematic of the example walking route and the current milestone counts](assets/milestone.svg)

[← Research overview](README.md)

### Question

Can the Agibot-D1 follow a predefined route and use a visual landmark to guide its final approach?

### Approach

The ROS 2 mission uses a configurable three-waypoint route to evaluate waypoint walking. The next experiment will add an AprilTag at a waypoint and test how the robot uses it to guide its final approach.

### Evidence

Waypoint walking has been validated. The ROS 2 mission also supports AprilTag detection and an optional tag-guided approach.

**Current status.** In progress

### Milestones

| Milestone | Status |
| --- | --- |
| Implement ROS 2 waypoint routing and a sample mission | Done |
| Implement AprilTag detection and optional tag approach | Done |
| Validate waypoint walking | Done |
| Validate AprilTag-guided approach on D1 hardware | Planned |

## [Expected Responsibility Division](docs/research/agibot-d1/responsibilities.md)

![Research workstreams and team responsibilities](assets/agibot-d1-responsibilities.svg)

## Research log

**2026-11-28** · Discussed the research direction and outlined a public benchmark for multi-robot stair-climbing and water delivery.

**2026-11-27** · Validated waypoint walking and documented the ROS 2 mission setup. Offline tests cover motion logic, tag recognition, and launch configuration.

---

<!-- lang: zh-CN -->

# 机器人研究里程碑

[在 GitHub 查看仓库 ↗](https://github.com/AceCheshire/DEMO_REPO)

## [Agibot-D1 基础运动验证](projects/agibot-d1/README.md)

![步行路线示例与当前研究进展](assets/milestone.zh-CN.svg)

[← 返回研究总览](README.md)

### 研究问题

我们想验证两件事。Agibot-D1 能否沿预设路线行走？接近目标时，能否借助视觉地标调整方向？

### 实验方法

我们先在 ROS 2 中用一条可配置的三航点路线验证行走能力。接下来将在其中一个航点设置 AprilTag，测试机器人能否借助标签接近目标。

### 验证结果

机器人已通过航点行走验证。现有 ROS 2 任务也能检测 AprilTag，并在需要时利用它引导机器人接近目标。

**当前状态** 进行中

### 里程碑

| 里程碑 | 状态 |
| --- | --- |
| 实现 ROS 2 航点导航并编写示例任务 | 已完成 |
| 实现 AprilTag 检测与标签引导接近 | 已完成 |
| 验证机器人能否沿航点行走 | 已完成 |
| 在 D1 真机上验证机器人能否借助 AprilTag 接近目标 | 待验证 |

## [研究分工](docs/research/agibot-d1/responsibilities.md)

![研究任务分工示意图](assets/agibot-d1-responsibilities.zh-CN.svg)

## 研究日志

**2026-11-28** · 团队讨论了下一阶段的研究方向，并初步拟定了多机器人爬楼送水的公开基准方案。

**2026-11-27** · 完成航点行走验证后，我们记录了 ROS 2 任务的配置方法。离线测试覆盖运动逻辑、标签识别和启动配置。
