# Robot Research Milestone

[Read the full report on GitHub Pages ↗](https://acecheshire.github.io/DEMO_REPO/)

## Agibot-D1 basic motion verification

![Schematic of the example walking route and the current milestone counts](assets/milestone.svg)

Waypoint walking has been validated. The ROS 2 mission also supports AprilTag detection and an optional tag-guided approach.

[Read the project report ↗](projects/agibot-d1/README.md)

## Agibot-D1 stair-climbing prototype verification

![Simulated stair geometry, payload, and training speed range](assets/agibot-d1-sim.svg)

We trained the Agibot-D1 stair-climbing policy in PhysX at commanded speeds from 0.28 to 1.16 m/s.

[Read the project report ↗](projects/agibot-d1-sim/README.md)

## Expected Responsibility Division

![Research workstreams and team responsibilities](assets/responsibility-division.svg)

The team outlined a multi-quadruped stair-climbing benchmark for water delivery and agreed on responsibilities for simulation, algorithms, and hardware experiments.

[Read the project report ↗](projects/responsibility-division/README.md)

## Research log

**2026-11-29** · Trained the stair-climbing policy with a 5 kg simulated payload at commanded speeds from 0.28 to 1.16 m/s.

**2026-11-28** · Discussed the research direction and outlined a public benchmark for multi-robot stair-climbing and water delivery.

**2026-11-27** · Validated waypoint walking and documented the ROS 2 mission setup. Offline tests cover motion logic, tag recognition, and launch configuration.

---

<!-- lang: zh-CN -->

# 机器人研究里程碑

[在 GitHub Pages 阅读完整报告 ↗](https://acecheshire.github.io/DEMO_REPO/index.zh-CN.html)

## Agibot-D1 基础运动验证

![步行路线示例与当前研究进展](assets/milestone.zh-CN.svg)

机器人已通过航点行走验证。现有 ROS 2 任务也能检测 AprilTag，并在需要时利用它引导机器人接近目标。

[查看项目报告 ↗](projects/agibot-d1/README.md)

## Agibot-D1 爬楼原型验证

![仿真楼梯尺寸、负载与训练速度范围](assets/agibot-d1-sim.zh-CN.svg)

我们在 PhysX 中训练了 Agibot-D1 的爬楼策略，指令速度覆盖 0.28 至 1.16 米/秒。

[查看项目报告 ↗](projects/agibot-d1-sim/README.md)

## 研究分工

![研究任务分工示意图](assets/responsibility-division.zh-CN.svg)

团队初步拟定了多台四足机器人爬楼送水的基准测试方案，并明确了仿真、算法和真机实验的分工。

[查看项目报告 ↗](projects/responsibility-division/README.md)

## 研究日志

**2026-11-29** · 我们在仿真中让机器人背负 5 公斤，按 0.28 至 1.16 米/秒的指令速度训练爬楼策略。

**2026-11-28** · 团队讨论了下一阶段的研究方向，并初步拟定了多机器人爬楼送水的公开基准方案。

**2026-11-27** · 完成航点行走验证后，我们记录了 ROS 2 任务的配置方法。离线测试覆盖运动逻辑、标签识别和启动配置。
