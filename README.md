# Robot Research Milestone

[Read the full report on GitHub Pages ↗](https://acecheshire.github.io/DEMO_REPO/)

## Agibot-D1 basic motion verification

![Schematic of the example walking route and the current milestone counts](assets/milestone.svg)

Waypoint walking has been validated, with optional AprilTag-guided approach available in ROS 2. A separate ROS 2 launch now runs the Stair 1 policy in Isaac Sim.

[Read the project report ↗](projects/agibot-d1/README.md)

## Agibot-D1 stair-climbing prototype verification

![Simulated stair geometry, payload, and training speed range](assets/agibot-d1-sim.svg)

Stair 0 training covered commands from 0.28 to 1.16 m/s with a 5 kg payload. Stair 1 adds an unloaded 14-riser flight with foot-support measurements.

[Read the project report ↗](projects/agibot-d1-sim/README.md)

## December 7, 2026 Research Meeting

![December 7 meeting illustration with a calendar, notes, and a staircase](assets/meeting-2026-12-07-overview.svg)

[Read the project report ↗](projects/meeting-2026-12-07/README.md)

## Expected Responsibility Division

![Research workstreams and team responsibilities](assets/responsibility-division.svg)

The team outlined a multi-quadruped stair-climbing benchmark for water delivery and agreed on responsibilities for simulation, algorithms, and hardware experiments.

[Read the project report ↗](projects/responsibility-division/README.md)

## Research log

**2026-12-07** · December 7 research meeting abstracts archived.

**2026-11-29** · Added a ROS 2 launch for Stair 1 in Isaac Sim. The runner loads the selected checkpoint and records ascent and foot-support data in headless simulation.

**2026-11-29** · Trained the Stair 0 policy with a simulated 5 kg payload at commanded speeds from 0.28 to 1.16 m/s. Added the unloaded 14-riser Stair 1 flight and collected front-foot support data during ascents.

**2026-11-28** · Discussed the research direction and outlined a public benchmark for multi-robot stair-climbing and water delivery.

**2026-11-27** · Validated waypoint walking and documented the ROS 2 mission setup. Offline tests cover motion logic, tag recognition, and launch configuration.

---

<!-- lang: zh-CN -->

# 机器人研究里程碑

[在 GitHub Pages 阅读完整报告 ↗](https://acecheshire.github.io/DEMO_REPO/index.zh-CN.html)

## Agibot-D1 基础运动验证

![步行路线示例与当前研究进展](assets/milestone.zh-CN.svg)

机器人已通过航点行走验证，ROS 2 任务也支持按需使用 AprilTag 引导接近目标。现在还可以通过独立的 ROS 2 启动入口，在 Isaac Sim 中运行 Stair 1 策略。

[查看项目报告 ↗](projects/agibot-d1/README.md)

## Agibot-D1 爬楼原型验证

![仿真楼梯尺寸、负载与训练速度范围](assets/agibot-d1-sim.zh-CN.svg)

Stair 0 的训练采用 5 公斤负载，指令速度覆盖 0.28 至 1.16 米/秒。Stair 1 新增了空载的 14 级楼梯场景，并测量足部支撑。

[查看项目报告 ↗](projects/agibot-d1-sim/README.md)

## 2026 年 12 月 7 日研究会议

![12 月 7 日会议图示：日历、会议记录与楼梯](assets/meeting-2026-12-07-overview.svg)

[查看项目报告 ↗](projects/meeting-2026-12-07/README.md)

## 研究分工

![研究任务分工示意图](assets/responsibility-division.zh-CN.svg)

团队初步拟定了多台四足机器人爬楼送水的基准测试方案，并明确了仿真、算法和真机实验的分工。

[查看项目报告 ↗](projects/responsibility-division/README.md)

## 研究日志

**2026-12-07** · 12 月 7 日研究会议的中英文摘要已归档。

**2026-11-29** · 为 Isaac Sim 中的 Stair 1 场景新增了 ROS 2 启动入口。启动程序会加载指定的策略权重，并在无界面仿真中记录爬楼与足部支撑数据。

**2026-11-29** · 在 Stair 0 场景中，机器人背负 5 公斤，按 0.28 至 1.16 米/秒的指令速度训练爬楼策略。我们还搭建了空载的 14 级楼梯场景 Stair 1，并记录了爬楼时的前足支撑数据。

**2026-11-28** · 团队讨论了下一阶段的研究方向，并初步拟定了多机器人爬楼送水的公开基准方案。

**2026-11-27** · 完成航点行走验证后，我们记录了 ROS 2 任务的配置方法。离线测试覆盖运动逻辑、标签识别和启动配置。
