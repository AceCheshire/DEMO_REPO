# Agibot-D1 basic motion verification

![Schematic of the example walking route and the current milestone counts](../../assets/milestone.svg)

[← Research overview](../../README.md)

## Question

Can the Agibot-D1 follow a predefined route and use a visual landmark to guide its final approach?

## Approach

The ROS 2 mission uses a configurable three-waypoint route to evaluate waypoint walking. The next experiment will add an AprilTag at a waypoint and test how the robot uses it to guide its final approach.

The ROS 2 workspace now also launches the trained Stair 1 policy in Isaac Sim. The stair runner loads the checkpoint and its metadata, then records ascent and foot-support data during headless simulation.

## Evidence

Waypoint walking has been validated, with optional AprilTag-guided approach available in ROS 2. A separate ROS 2 launch now runs the Stair 1 policy in Isaac Sim.

**Current status.** In progress

## Milestones

| Milestone | Status |
| --- | --- |
| Implement ROS 2 waypoint routing and a sample mission | Done |
| Implement AprilTag detection and optional tag approach | Done |
| Validate waypoint walking | Done |
| Validate AprilTag-guided approach on D1 hardware | Planned |

## Research log

**2026-11-29** · Added a ROS 2 launch for Stair 1 in Isaac Sim. The runner loads the selected checkpoint and records ascent and foot-support data in headless simulation.

**2026-11-27** · Validated waypoint walking and documented the ROS 2 mission setup. Offline tests cover motion logic, tag recognition, and launch configuration.

---

<!-- lang: zh-CN -->

# Agibot-D1 基础运动验证

![步行路线示例与当前研究进展](../../assets/milestone.zh-CN.svg)

[← 返回研究总览](../../README.md)

## 研究问题

我们想验证两件事。Agibot-D1 能否沿预设路线行走？接近目标时，能否借助视觉地标调整方向？

## 实验方法

我们先在 ROS 2 中用一条可配置的三航点路线验证行走能力。接下来将在其中一个航点设置 AprilTag，测试机器人能否借助标签接近目标。

ROS 2 工作区现在也能在 Isaac Sim 中运行已训练的 Stair 1 策略。启动程序会读取策略权重和训练参数，并在无界面仿真中记录爬楼过程与足部支撑数据。

## 验证结果

机器人已通过航点行走验证，ROS 2 任务也支持按需使用 AprilTag 引导接近目标。现在还可以通过独立的 ROS 2 启动入口，在 Isaac Sim 中运行 Stair 1 策略。

**当前状态** 进行中

## 里程碑

| 里程碑 | 状态 |
| --- | --- |
| 实现 ROS 2 航点导航并编写示例任务 | 已完成 |
| 实现 AprilTag 检测与标签引导接近 | 已完成 |
| 验证机器人能否沿航点行走 | 已完成 |
| 在 D1 真机上验证机器人能否借助 AprilTag 接近目标 | 计划中 |

## 研究日志

**2026-11-29** · 为 Isaac Sim 中的 Stair 1 场景新增了 ROS 2 启动入口。启动程序会加载指定的策略权重，并在无界面仿真中记录爬楼与足部支撑数据。

**2026-11-27** · 完成航点行走验证后，我们记录了 ROS 2 任务的配置方法。离线测试覆盖运动逻辑、标签识别和启动配置。
