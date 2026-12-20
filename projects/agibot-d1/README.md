# Agibot-D1 basic motion verification

![Schematic of the example walking route and the current milestone counts](../../assets/milestone.svg)

[← Research overview](../../README.md)

## Question

Can the Agibot-D1 follow a predefined route and use a visual landmark to guide its final approach?

## Approach

The original ROS 2 mission follows three waypoints. An optional AprilTag can guide the final approach. The November 27 route test isolated walking by leaving all three tag IDs disabled.

A separate runner loads a Stair 1 checkpoint and records foot support in Isaac Sim. The subsequent ROS 2 replay pipeline pairs a preparation policy with an ascent policy, checks the stair entrance and landing against RGB and inertial measurements, and publishes twelve joint targets for inspection.

## From simulation to replay

On December 11 we connected the 45-input Stair 1 v9 policies to ROS 2. The six-package test run passed all 43 checks, including the input layout and a numerical comparison against the exported ascent policy.

The replay publishes joint targets with hardware output disabled. It tests the handoff between policies. A physical ascent remains to be verified. [Read the replay study](../../studies/2026-12-11/report.md).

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

**2026-12-11** · Adapted the 45-input Stair 1 v9 preparation and ascent policies for ROS 2 replay. The six-package test run passed 43 checks, including a comparison with an exported stair actor.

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

最初的 ROS 2 任务沿三个航点行走，接近目标时还可以借助 AprilTag 微调方向。11 月 27 日的测试关闭了三个航点的标签识别，单独验证机器人能否走完这条折线路线。

我们先在 Isaac Sim 里运行 Stair 1 策略，记录每只脚在台阶上的受力。随后把准备和登阶两套策略接入 ROS 2 回放流程，用相机和惯性测量核对楼梯入口与平台位置，逐帧检查策略输出的 12 个关节目标角。

## 从仿真走到回放

12 月 11 日，我们把 Stair 1 v9 的两套策略接入 ROS 2。当天 6 个软件包的 43 项检查全部通过，其中包括核对 45 个输入的排列顺序，以及逐项比对登阶策略导出前后的推理结果。

回放时，我们关闭真机控制输出，逐帧查看两套策略交接时的关节目标角。真机能否顺利登阶，还要另做实验。详见[策略回放报告](../../studies/2026-12-11/report.md)。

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

**2026-12-11** · 将 Stair 1 v9 的准备与登阶两套策略接入 ROS 2 回放。6 个软件包共通过 43 项检查，其中包括导出登阶策略后的推理结果比对。

**2026-11-29** · 现在可以从 ROS 2 启动 Stair 1 仿真，加载指定权重，记录每次爬到哪一级、各只脚承担了多少力。

**2026-11-27** · D1 沿预设航点走完了折线路线。我们整理了 ROS 2 的任务配置，并在离线环境中检查了行走逻辑、标签识别和启动流程。
