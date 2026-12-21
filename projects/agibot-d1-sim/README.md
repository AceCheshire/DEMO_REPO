# Agibot-D1 stair-climbing prototype verification

![Simulated stair geometry, payload, and training speed range](../../assets/agibot-d1-sim.svg)

[← Research overview](../../README.md)

## Prototype verification

The simulation models a single Agibot-D1 on two stair flights for the proposed water-delivery benchmark. Stair 0 is the loaded setup shown in the figure and video. Stair 1 uses a longer flight and measures front-foot support during the ascent.

## Early simulation conditions

| Condition | Stair 0 | Stair 1 |
| --- | --- | --- |
| Stair flight | Eight 16 cm risers and 28 cm treads | Fourteen 15 cm risers and 32 cm treads |
| Payload | 5 kg backpack | Unloaded |

Both setups use Isaac Sim 6.2 with PhysX, a 1.12 m flight width, and a nominal start 1.40 m before the first riser. The rigid stair mesh uses dry contact with static friction 0.80, dynamic friction 0.65, and zero restitution. Physics runs at 200 Hz and joint-position control at 50 Hz.

## Training and support

Stair 0 used 1,000 PPO updates per stage with a 5 kg load and commands from 0.28 to 1.16 m/s. On the early unloaded Stair 1, the 0.56 m/s controller reached the top in nine of ten runs. Across the flight the front feet carried just 0.70% of measured vertical foot force. Completion alone missed that difference.

## Stair 1 revisited

The [December 20 simulation study](../../studies/2026-12-20/README.md#en) follows D1 from [Stand & Approach](../../studies/2026-12-20/standup/README.md#en) to [Climb & Stop](../../studies/2026-12-20/climb/README.md#en). In the second study, the selected policy brought D1 to a controlled stop on the first landing in 18 of 20 paired starts. Five follow-up studies examine speed, fixed loads, a loose bottle in a basket, mid-flight restarts and moving water. Their success criteria differ.

## Recovery after a sudden stop

The [December 22 paper](../../studies/2026-12-22/report.md) examines how stopping distance, foot placement and restart timing affect an unloaded D1 on a switchback staircase. We issued one unannounced stop on each flight and replayed the same 1,024 starts at two physics step sizes.

## Progress

Stair 0 training covered commands from 0.28 to 1.16 m/s with a 5 kg payload. Stair 1 adds an unloaded 14-riser flight with foot-support measurements.

**Current status.** In progress

## Milestones

| Milestone | Status |
| --- | --- |
| Build the loaded stair-climbing prototype in PhysX | Done |
| Train the stair-climbing policy in simulation | Done |

## Research log

**2026-12-22** · An unloaded D1 faced one unexpected stop per flight on a switchback staircase. With 380 and 100 ms pauses after restart, 672 of 1,024 starts finished at both physics step sizes. Of those, 594 also passed the tighter joint checks.

**2026-12-20** · Stand \& Approach tested stopping before the stairs. In Climb \& Stop, D1 stopped on the first landing in 18 of 20 trials with the selected policy. Five follow-up studies examine speed, fixed loads, a bottle in a basket, restarts and water motion.

**2026-11-29** · Trained the Stair 0 policy with a simulated 5 kg payload at commanded speeds from 0.28 to 1.16 m/s. Added the unloaded 14-riser Stair 1 flight and collected front-foot support data during ascents.

---

<!-- lang: zh-CN -->

# Agibot-D1 爬楼原型验证

![仿真楼梯尺寸、负载与训练速度范围](../../assets/agibot-d1-sim.zh-CN.svg)

[← 返回研究总览](../../README.md)

## 原型验证

为后续的送水任务基准测试，我们在仿真中搭建了两种单台 Agibot-D1 爬楼场景。图示和录像展示的是负载场景 Stair 0。Stair 1 使用更长的梯段，并测量爬楼过程中的前足支撑。

## 早期仿真条件

| 条件 | Stair 0 | Stair 1 |
| --- | --- | --- |
| 梯段 | 8 级，台阶高 16 厘米，踏面深 28 厘米 | 14 级，台阶高 15 厘米，踏面深 32 厘米 |
| 负载 | 5 公斤背包 | 空载 |

两个场景均使用 Isaac Sim 6.2 和 PhysX。梯段宽 1.12 米，机器人从第一级台阶前约 1.40 米处出发。楼梯采用干燥刚性接触模型，静摩擦系数为 0.80，动摩擦系数为 0.65，恢复系数为 0。物理仿真频率为 200 Hz，关节位置控制频率为 50 Hz。

## 训练与足部支撑

Stair 0 背负 5 公斤，每个阶段训练 1,000 次 PPO 更新，指令速度从 0.28 米/秒逐步提高到 1.16 米/秒。换到早期的空载 Stair 1 后，0.56 米/秒策略在 10 次尝试中有 9 次登顶，但前足承担的竖直力只占四足测量总量的 0.70%。单看登顶次数，很容易忽略这种受力差异。

## 重新审视 Stair 1

[12 月 20 日的仿真报告](../../studies/2026-12-20/README.md#zh)分两步记录 D1 如何学会上楼。我们先测试[起身与接近楼梯](../../studies/2026-12-20/standup/README.md#zh)，再让 D1 边走边切换策略，完成[登阶与停稳](../../studies/2026-12-20/climb/README.md#zh)。在同一组 20 个起点上，选定的策略有 18 次让 D1 登上第一段楼梯并在平台上停稳。后续五组实验分别考察提速、固定偏载、篮中散放的水瓶、楼梯中途再起步和瓶内水的晃动。每组实验都按自己的任务目标判定成功。

## 临时停步与再起步

[12 月 22 日的论文](../../studies/2026-12-22/report.md)研究空载 D1 在折返楼梯上临时停步后，制动距离、落脚位置和再起步节奏如何影响后续登阶。两段楼梯各临时叫停一次，同一批 1,024 个起始状态分别用两种物理步长进行仿真。

## 项目进展

Stair 0 训练时，D1 背负 5 公斤，指令速度从每秒 0.28 米逐步提高到 1.16 米。Stair 1 换成 14 级楼梯，空载测量四只脚在登阶时的受力。

**当前状态** 进行中

## 里程碑

| 里程碑 | 状态 |
| --- | --- |
| 在 PhysX 中搭建负载爬楼原型 | 已完成 |
| 在仿真中训练爬楼策略 | 已完成 |

## 研究日志

**2026-12-22** · 空载 D1 在折返楼梯上每段各临时停步一次。再起步的前两步分别停顿 380 和 100 毫秒时，1,024 个仿真起点中有 672 个在两种物理步长下都走完全程，其中 594 个还通过了更严格的关节检查。

**2026-12-20** · “起身与接近楼梯”考察 D1 能否在楼梯前定点停稳。到了“登阶与停稳”，目标移至第一段楼梯的平台。采用选定策略后，D1 在 20 次试验中有 18 次登上平台并停稳。后续五组实验分别考察提速、固定偏载、篮中水瓶、途中再起步和瓶内水的晃动。

**2026-11-29** · Stair 0 负重 5 公斤，训练指令速度从每秒 0.28 米逐步提高到 1.16 米。换到 14 级的 Stair 1 后，我们卸下背包，专门检查登阶时前脚承担了多少重量。
