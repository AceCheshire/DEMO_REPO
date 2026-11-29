# Agibot-D1 stair-climbing prototype verification

![Simulated stair geometry, payload, and training speed range](../../assets/agibot-d1-sim.svg)

[← Research overview](../../README.md)

## Prototype verification

The simulation models a single Agibot-D1 on two stair flights for the proposed water-delivery benchmark. Stair 0 is the loaded setup shown in the figure and video. Stair 1 uses a longer flight and measures front-foot support during the ascent.

## Simulation conditions

| Condition | Stair 0 | Stair 1 |
| --- | --- | --- |
| Stair flight | Eight 16 cm risers and 28 cm treads | Fourteen 15 cm risers and 32 cm treads |
| Payload | 5 kg backpack | Unloaded |

Both setups use Isaac Sim 6.2 with PhysX, a 1.12 m flight width, and a nominal start 1.40 m before the first riser. The rigid stair mesh uses dry contact with static friction 0.80, dynamic friction 0.65, and zero restitution. Physics runs at 200 Hz and joint-position control at 50 Hz.

## Progress

Stair 0 training covered commands from 0.28 to 1.16 m/s with a 5 kg payload. Stair 1 adds an unloaded 14-riser flight with foot-support measurements.

**Current status.** In progress

## Milestones

| Milestone | Status |
| --- | --- |
| Build the loaded stair-climbing prototype in PhysX | Done |
| Train the stair-climbing policy in simulation | Done |

## Research log

**2026-11-29** · Trained the Stair 0 policy with a simulated 5 kg payload at commanded speeds from 0.28 to 1.16 m/s. Added the unloaded 14-riser Stair 1 flight and collected front-foot support data during ascents.

---

<!-- lang: zh-CN -->

# Agibot-D1 爬楼原型验证

![仿真楼梯尺寸、负载与训练速度范围](../../assets/agibot-d1-sim.zh-CN.svg)

[← 返回研究总览](../../README.md)

## 原型验证

为后续的送水任务基准测试，我们在仿真中搭建了两种单台 Agibot-D1 爬楼场景。图示和录像展示的是负载场景 Stair 0。Stair 1 使用更长的梯段，并测量爬楼过程中的前足支撑。

## 仿真条件

| 条件 | Stair 0 | Stair 1 |
| --- | --- | --- |
| 梯段 | 8 级，台阶高 16 厘米，踏面深 28 厘米 | 14 级，台阶高 15 厘米，踏面深 32 厘米 |
| 负载 | 5 公斤背包 | 空载 |

两个场景均使用 Isaac Sim 6.2 和 PhysX。梯段宽 1.12 米，机器人从第一级台阶前约 1.40 米处出发。楼梯采用干燥刚性接触模型，静摩擦系数为 0.80，动摩擦系数为 0.65，恢复系数为 0。物理仿真频率为 200 Hz，关节位置控制频率为 50 Hz。

## 项目进展

Stair 0 的训练采用 5 公斤负载，指令速度覆盖 0.28 至 1.16 米/秒。Stair 1 新增了空载的 14 级楼梯场景，并测量足部支撑。

**当前状态** 进行中

## 里程碑

| 里程碑 | 状态 |
| --- | --- |
| 在 PhysX 中搭建负载爬楼原型 | 已完成 |
| 在仿真中训练爬楼策略 | 已完成 |

## 研究日志

**2026-11-29** · 在 Stair 0 场景中，机器人背负 5 公斤，按 0.28 至 1.16 米/秒的指令速度训练爬楼策略。我们还搭建了空载的 14 级楼梯场景 Stair 1，并记录了爬楼时的前足支撑数据。
