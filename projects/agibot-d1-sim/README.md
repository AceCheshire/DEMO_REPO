# Agibot-D1 stair-climbing prototype verification

![Simulated stair geometry, payload, and PPO training conditions](../../assets/agibot-d1-sim.svg)

[← Research overview](../../README.md)

## Prototype verification

Can a single Agibot-D1 carry a 5 kg payload up an entire stair flight in simulation? This prototype tests the stair-climbing component of the proposed water-delivery benchmark.

## Simulation conditions

| Condition | Setting |
| --- | --- |
| Simulator | Isaac Sim 6.2 with the PhysX backend |
| Evaluation stairs | Straight flight with eight 16 cm risers, 28 cm treads, and 1.12 m width |
| Payload and start | Simulated 5 kg backpack. The robot starts 1.40 m before the first riser. |
| Surface model | Rigid, dry stair mesh with static friction 0.80, dynamic friction 0.65, and zero restitution |
| Control rates | 200 Hz physics and 50 Hz joint-position control |
| Success criterion | The robot stays upright, clears the final riser with all four feet, and reaches the upper landing. |

## Training and evaluation

Each training run used 1,000 PPO iterations. The initial runs used 16 parallel environments and started from scratch at each speed. None of those policies completed a full ascent in evaluation.

The follow-up used 128 parallel GPU PhysX environments and a curriculum spanning flat ground, 2 cm risers, and stages up to 16 cm. We trained policies for ten speed commands from 0.20 to 0.56 m/s in sequence, using the previous checkpoint to initialize each run after the first. We evaluated each checkpoint in ten attempts on the full-size stairs.

At its final training command of 0.56 m/s, the checkpoint completed all ten ascents and averaged 0.548 m/s on the stairs. We then held that checkpoint fixed in CUDA PhysX. Commands of 0.60, 0.62, and 0.64 m/s yielded 9/10, 6/10, and 6/10 completed ascents, with corresponding mean stair speeds of 0.576, 0.588, and 0.606 m/s among successful trials. The 0.60 m/s command was the only one of the three to meet the repeatability criterion of at least eight ascents in ten attempts.

## Progress

We tested the Agibot-D1 stair-climbing prototype in PhysX with a 5 kg payload. Each training run used 1,000 PPO iterations.

**Current status.** In progress

## Milestones

| Milestone | Status |
| --- | --- |
| Build the loaded stair-climbing prototype in PhysX | Done |
| Train and evaluate the prototype on the simulated stair flight | Done |

## Research log

**2026-11-29** · Evaluated the fixed 0.56 m/s policy in CUDA PhysX with a 5 kg payload on 16 cm risers. At commands of 0.60, 0.62, and 0.64 m/s, it completed 9/10, 6/10, and 6/10 ascents, respectively. At 0.60 m/s, the policy met the repeatability threshold and averaged 0.576 m/s across completed ascents.

---

<!-- lang: zh-CN -->

# Agibot-D1 爬楼原型验证

![仿真楼梯尺寸、负载与 PPO 训练条件](../../assets/agibot-d1-sim.zh-CN.svg)

[← 返回研究总览](../../README.md)

## 原型验证

单台 Agibot-D1 能否背负 5 公斤，在仿真中走完一整段楼梯？我们先验证爬楼这一环节，为后续的送水任务基准测试打下基础。

## 仿真条件

| 条件 | 设置 |
| --- | --- |
| 仿真平台 | Isaac Sim 6.2，使用 PhysX 后端 |
| 评估楼梯 | 直跑楼梯，共八级。台阶高 16 厘米，踏面深 28 厘米，梯段宽 1.12 米。 |
| 负载与起点 | 仿真背包重 5 公斤，机器人从第一级台阶前 1.40 米处出发。 |
| 接触模型 | 刚性干燥楼梯网格，静摩擦系数 0.80，动摩擦系数 0.65，恢复系数为 0 |
| 控制频率 | 物理仿真 200 Hz，关节位置控制 50 Hz |
| 成功判据 | 机器人全程保持直立，四足越过最后一级台阶并抵达上方平台。 |

## 训练与评估

每轮训练进行 1,000 次 PPO 迭代。首轮试验使用 16 个并行环境，各速度对应的策略分别从头训练。评估时，这些策略均未能走完整段楼梯。

后续试验使用 128 个并行的 GPU PhysX 环境。训练从平地和 2 厘米台阶起步，最高难度设为 16 厘米台阶。我们依次训练 0.20 至 0.56 米/秒范围内的十个速度档位。从第二个档位起，沿用上一个档位的策略权重继续训练。每个策略都在全尺寸楼梯上接受了十次评估。

在最后一个训练档位 0.56 米/秒，机器人十次均成功登顶，楼梯段平均实测速度为 0.548 米/秒。随后，我们在 CUDA PhysX 中固定使用这组权重。在 0.60、0.62 和 0.64 米/秒的速度指令下，机器人十次分别成功 9、6 和 6 次，成功试次的楼梯段平均实测速度分别为 0.576、0.588 和 0.606 米/秒。三档中只有 0.60 米/秒达到了十次至少成功八次的重复性标准。

## 项目进展

我们在 PhysX 中验证了 Agibot-D1 爬楼原型的负载表现。训练负载为 5 公斤，每轮训练进行 1,000 次 PPO 迭代。

**当前状态** 进行中

## 里程碑

| 里程碑 | 状态 |
| --- | --- |
| 在 PhysX 中搭建负载爬楼原型 | 已完成 |
| 训练爬楼策略并在仿真楼梯上评估 | 已完成 |

## 研究日志

**2026-11-29** · 我们固定使用 0.56 米/秒阶段的策略，在 CUDA PhysX 中测试负重 5 公斤、台阶高 16 厘米时的爬楼表现。速度指令为 0.60、0.62 和 0.64 米/秒时，十次试验分别成功 9、6 和 6 次。其中仅 0.60 米/秒档位达到重复性标准，成功试次在楼梯段的平均实测速度为 0.576 米/秒。
