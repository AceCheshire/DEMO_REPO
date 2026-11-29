# Agibot-D1 stair-climbing prototype verification

![Simulated stair geometry, payload, and training speed range](../../assets/agibot-d1-sim.svg)

[← Research overview](../../README.md)

## Prototype verification

The simulation models a single Agibot-D1 carrying a 5 kg payload on a stair flight for the proposed water-delivery benchmark.

## Simulation conditions

| Condition | Setting |
| --- | --- |
| Simulator | Isaac Sim 6.2 with the PhysX backend |
| Stair flight | Eight 16 cm risers, 28 cm treads, and 1.12 m width |
| Payload and start | Simulated 5 kg backpack. The robot starts 1.40 m before the first riser. |
| Surface model | Rigid, dry stair mesh with static friction 0.80, dynamic friction 0.65, and zero restitution |
| Control rates | 200 Hz physics and 50 Hz joint-position control |

## Progress

We trained the Agibot-D1 stair-climbing policy in PhysX at commanded speeds from 0.28 to 1.16 m/s.

**Current status.** In progress

## Milestones

| Milestone | Status |
| --- | --- |
| Build the loaded stair-climbing prototype in PhysX | Done |
| Train the stair-climbing policy in simulation | Done |

## Research log

**2026-11-29** · Trained the stair-climbing policy with a 5 kg simulated payload at commanded speeds from 0.28 to 1.16 m/s.

---

<!-- lang: zh-CN -->

# Agibot-D1 爬楼原型验证

![仿真楼梯尺寸、负载与训练速度范围](../../assets/agibot-d1-sim.zh-CN.svg)

[← 返回研究总览](../../README.md)

## 原型验证

为后续的送水任务基准测试，我们在仿真中搭建了单台 Agibot-D1 背负 5 公斤的爬楼场景。

## 仿真条件

| 条件 | 设置 |
| --- | --- |
| 仿真平台 | Isaac Sim 6.2，使用 PhysX 后端 |
| 楼梯 | 共八级台阶，高 16 厘米，踏面深 28 厘米，梯段宽 1.12 米。 |
| 负载与起点 | 仿真背包重 5 公斤，机器人从第一级台阶前 1.40 米处出发。 |
| 接触模型 | 刚性干燥楼梯网格，静摩擦系数 0.80，动摩擦系数 0.65，恢复系数为 0 |
| 控制频率 | 物理仿真 200 Hz，关节位置控制 50 Hz |

## 项目进展

我们在 PhysX 中训练了 Agibot-D1 的爬楼策略，指令速度覆盖 0.28 至 1.16 米/秒。

**当前状态** 进行中

## 里程碑

| 里程碑 | 状态 |
| --- | --- |
| 在 PhysX 中搭建负载爬楼原型 | 已完成 |
| 在仿真中训练爬楼策略 | 已完成 |

## 研究日志

**2026-11-29** · 我们在仿真中让机器人背负 5 公斤，按 0.28 至 1.16 米/秒的指令速度训练爬楼策略。
