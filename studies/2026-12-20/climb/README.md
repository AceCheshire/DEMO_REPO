<a id="start"></a>

# D1 · Climb & Stop

[English](#en) · [中文](#zh) · [Interactive HTML / 交互报告](index.html)

Download the folder and open `index.html` locally for the interactive version. GitHub displays the HTML source.
下载完整目录，在本地打开 `index.html` 即可使用交互版。GitHub 网页直接显示下方图文。

<a id="en"></a>

## A moving handoff to the first landing

[Home](../README.md#en) · [Robot & stairs](../model/README.md#en) · [Stand & Approach](../standup/README.md#en) · [Studies](../branch/README.md#en)

Three policies operate the same robot in one continuous episode. Compare two checkpoints on the same 20 starts, down to the last foot on the last tread.

<img src="../model/standing.jpg" alt="Reference pose · D1 EDU" width="570">

| Selected controlled stops | Last controlled stops | Successful ascent mean | Command |
| --- | --- | --- | --- |
| 18/20 | 16/20 | 1.122 m/s | 0.50 m/s |

[Policy handoff](#en-handoff) · [Lineage](#en-budget) · [Training curve](#en-curve) · [Matched starts](#en-trials) · [Speed & gait](#en-limits) · [Papers](#en-papers) · [Data & code](#en-evidence)

<a id="en-handoff"></a>

### Changing the controller without stopping

A walking policy approaches with one foot already swinging. If the next policy expects all four feet to be still, it can ask the same leg to move in the opposite direction. The handoff has to preserve momentum, contact and joint motion. A reset to a convenient stance would avoid the very transition we want to test.

1. **01 · Stand**  D1 rises using the frozen policy from Stand & Approach.
2. **02 · Walk**  The walking actor has 3,360 new relay updates.
3. **03 · Hand off**  About 1.64 m before the stair, blend joint targets for 60 ms.
4. **04 · Ascend**  Step, transfer weight and slow down on the landing.

The final leg uses a learned policy together with a step controller that knows the location of the stair. The controller checks foot loading, helps lift and place the foot and provides a braking cue. The selected settings include 0.10 m swing clearance and a 0.25 m braking distance parameter. The parameter is a command setting. Actual stopping distance depends on contact and speed.

<details>
<summary>How abrupt was the switch?</summary>

| Blend duration | Transfers | Peak target change | Measured change | Slip |
| --- | --- | --- | --- | --- |
| Direct | 20/20 | 1.103 rad | 0.362 rad | 0.148 m/s |
| 60 ms | 20/20 | 0.965 rad | 0.262 rad | 0.210 m/s |
| 100 ms | 20/20 | 1.002 rad | 0.225 rad | 0.210 m/s |

An early development comparison measured the first 25 control samples. Each change is the trial maximum across joints and steps, averaged over starts. A smoother joint transition coincided with more foot slip. The early comparison kept the direct switch. The later selected full-flight trial used 60 ms.

</details>

<a id="en-budget"></a>

### Why 60,000 updates left a 53,600-update actor

When a training stage ends, we can start the next stage from an earlier checkpoint. Later updates still count against the budget, even if that part of the training path is abandoned. The rows below count only the climbing actor.

| Stage | Spent | Retained | Cumulative | Hash prefix |
| --- | --- | --- | --- | --- |
| Stand & Approach | 20,000 | 20,000 | 20,000 | 9d55496995e6 |
| Climb & Stop · relay | 20,000 | 19,680 | 39,680 | 13ea754681cd |
| Climb & Stop · ascent | 20,000 | 13,920 | 53,600 | 104eca587e38 |

In the relay curriculum, the first pass at a new height required 18 of 20 starts to finish at least one step. For example at 10 cm, 18 cleared one step but just two finished the mission. At the 15 cm held-out test the selected relay policy loaded a front foot in 19 starts, completed one step in six and stopped on the landing in none.

> **The next experiment**
> Keep the stand and walking actors fixed. Spend a further 20,000 updates on the staircase. Check the entire sequence from belly down each time, including failures before the first riser.

<a id="en-curve"></a>

### When did the first full flight appear?

The first regular 15 cm review with a controlled landing appeared at +7,680. All 20 starts in that review got a front foot onto the stairs. Only one reached the finish. Later batches fluctuated even after the controller had learned to reach the top.

| Ascent update | Rise cm | Transfers | Loaded front | Stops |
| --- | --- | --- | --- | --- |
| 0 | 15.0 | 20 | 20 | 0 |
| 3040 | 15.0 | 19 | 18 | 0 |
| 6080 | 15.0 | 19 | 19 | 0 |
| 9280 | 15.0 | 20 | 20 | 13 |
| 12320 | 15.0 | 19 | 19 | 9 |
| 15360 | 15.0 | 20 | 20 | 14 |
| 18240 | 15.0 | 20 | 20 | 17 |
| 20000 | 15.0 | 20 | 19 | 12 |

The +13,920 routine review scored 13/20. A later review at +17,440 scored 17/20. Checkpoint selection also used controller comparisons during development. In the independent test below, the selected weight scored 18/20. Reading the highest point on a development curve as validation would conflate two different tests.

<a id="en-trials"></a>

### One foot short of a full flight

For each start the evaluator records the highest level reached under load by each foot. It takes the lowest of those four values and the number of risers passed by the base. At seed 200000 the base crossed 14 risers, but the rear left foot only reached 13. The left rear knee registered an 83.3 N contact.

| Seed | Selected risers | Last risers | Selected stop | Last stop |
| --- | --- | --- | --- | --- |
| 200000 | 13 | 14 | 0 | 1 |
| 200007 | 14 | 9 | 1 | 0 |
| 200014 | 14 | 1 | 1 | 0 |
| 200016 | 1 | 3 | 0 | 0 |
| 200017 | 14 | 2 | 1 | 0 |

| Policy | Transfer | Landing | Cruise | Ascent |
| --- | --- | --- | --- | --- |
| +13,920 · selected | 20/20 | 18/20 | 0.496 m/s | 1.122 m/s |
| +20,000 · last | 20/20 | 16/20 | 0.506 m/s | 1.077 m/s |

Fifteen starts passed with both policies. Three favored the selected one and one favored the last. Both failed at seed 200016. This small comparison supports keeping the selected checkpoint for reference. A two-finish lead on 20 starts is weak evidence about other stairs.

<a id="en-limits"></a>

### Two ways the score hides a problem

#### The climb outran its command

The target was 0.50 m/s. Horizontal ascent speed averaged 1.122 m/s on the 18 completed climbs, with a range of 1.097–1.153. The measurement uses forward world velocity from the first face to the last. Approach speed covers all starts during high cruise commands. The two averages have different denominators.

- **28.78 rad/s** Peak joint speed
- **33.5 N·m** Peak applied torque
- **23.65%** Mean ticks with clipping
- **43.35%** Cruise load on front feet

#### Smoother motion can still hide a poor stride

A later walking-only experiment tested the same 20 new starts for three walking actors. It measured how abruptly the body’s roll and pitch rates changed every 20 ms. Slower changes can make the body look smoother even when a leg barely leaves the ground.

| Prep updates | Transfers | Cruise | Rate change | Vertical RMS |
| --- | --- | --- | --- | --- |
| 3,360 | 20/20 | 0.490 m/s | 5.018 rad/s | 0.057 m/s |
| 7,160 | 18/20 | 0.506 m/s | 0.721 rad/s | 0.120 m/s |
| 10,000 | 20/20 | 0.547 m/s | 0.938 rad/s | 0.100 m/s |

Successful walks only. A clear stride needed 0.10–0.34 s unloaded, at least 22 mm clearance and a loaded touchdown. No walk met that test on all four feet. An additional 300-update branch from 7,160 with diagonal assistance became the later reference W300.

[See the assisted walking reference](../branch/speed/README.md#en) · Compare W300 with the later W850 using both transfer and stride quality.

<a id="en-papers"></a>

### What to read and what to compare

#### One controller, several ways of walking

[Walk These Ways: Tuning Robot Control for Generalization with Multiplicity of Behavior](https://arxiv.org/abs/2212.03238) · Margolis & Agrawal · 2022

A policy exposes controls for gait, swing, posture and speed. Different choices can work better on different terrain, including stairs. The D1 follow-up uses an explicit diagonal reference. Compare that design with exposing several behavior choices in one policy.

#### Learning to cross obstacles from depth

[Extreme Parkour with Legged Robots](https://arxiv.org/abs/2309.14341) · Cheng et al. · 2023

A camera-based policy learned dynamic obstacle skills in simulation and was tested on a physical quadruped navigating obstacle courses. The selected D1 actor gets assistance tied to a known stair location. An observation-matched comparison would have to remove this information or provide it to both systems.

#### Plan the body and feet together

[TAMOLS: Terrain-Aware Motion Optimization for Legged Systems](https://arxiv.org/abs/2206.14049) · Jenelten et al. · 2022

TAMOLS jointly optimizes base motion and footholds on height maps and uses feedback for disturbances. The demonstrations include stairs. This offers a concrete alternative to fixed swing guidance. Evaluate first contact and final stopping in the same run.

#### A staircase that turns back on itself

[Learning Transferability: A Two-Stage Reinforcement Learning Approach for Enhancing Quadruped Robots' Performance in U-Shaped Stair Climbing](https://arxiv.org/abs/2602.14473) · Huang, Huang & Hou · 2026 · preprint

An Isaac Lab study starts with a Go2 on pyramid stairs, then transfers the policy to an indoor U-shaped staircase. Our Climb & Stop trials end on the first landing. We test the turn separately in the midway recovery study.

These are reading recommendations. Each link opens the original publication, preprint or author page. All D1 scores come from this project’s simulations.

<a id="en-evidence"></a>

### Recheck the development and test batches

The selection record includes the hash for +13,920. The last evaluation did not embed a weight hash. Its local file, prefix `1f19bafe1ff9`, matches the recorded update, parents and controller settings. In the trial table, blanks in the ascent-speed column exclude incomplete climbs. Each clipping fraction is per trial.

[40 matched trials](trials.csv) · [67 training reviews](development.csv) · [Policy transfer code](relay.py) · [Gait scoring](stair_prep/prep_gait.py) · [Stair controller](stair/d1_stairs.py)

The relay copy looks for its archived parent in the sibling standup directory. Source files require the original simulator and training inputs.

Simulation evidence only. Hardware qualification remains open. · [Top](#start)

---

<!-- lang: zh-CN -->

<a id="zh"></a>

# D1 · 登阶与停稳

## 从助走到登阶，怎样边走边切换策略？

[首页](../README.md#zh) · [机器人与楼梯](../model/README.md#zh) · [起身与接近楼梯](../standup/README.md#zh) · [五个分支](../branch/README.md#zh)

从趴卧起身，到走近第一级，再到登上中间平台，三套策略接力控制同一台 D1。我们让两个训练阶段的策略从相同的 20 个起点出发，逐足核对受力，最后看机器人能否在平台上停稳。

| 选定策略在平台停稳 | 末轮策略在平台停稳 | 成功登阶均速 | 指令速度 |
| --- | --- | --- | --- |
| 18/20 | 16/20 | 1.122 m/s | 0.50 m/s |

[行进中交接](#zh-handoff) · [权重从哪来](#zh-budget) · [学习曲线](#zh-curve) · [同一起点对照](#zh-trials) · [速度与步态](#zh-limits) · [延伸阅读](#zh-papers) · [数据与代码](#zh-evidence)

<a id="zh-handoff"></a>

### 走着走着，怎样换控制器？

交接时，一只脚可能已经迈到半空。若登阶策略以为四脚都停在地上，就可能突然要求这条腿往回摆。交接时需要保留机器人的速度、关节角和足底接触，才能看出下一套策略能否在行进中平稳接管。

1. **起立**  沿用“起身与接近楼梯”中训练好的起身策略，权重保持不变。
2. **助走**  步行策略在原权重上续训 3,360 次。
3. **交接**  距首级约 1.64 米时，用 60 毫秒过渡到登阶指令。
4. **登阶**  逐级迈步、转移重心，在平台减速停稳。

登阶时，学习策略与已知台阶位置的迈步控制器配合。控制器检查足底承重，辅助抬脚和落脚，并在接近终点时提示制动。选定配置的摆腿净空为 0.10 米，制动距离参数为 0.25 米。实际能在多远内停下，还取决于接触和速度。

<details>
<summary>交接时关节会突然跳动吗？</summary>

| 过渡时间 | 交接成功 | 目标角最大变化 | 实际角最大变化 | 滑移速度 |
| --- | --- | --- | --- | --- |
| 直接切换 | 20/20 | 1.103 rad | 0.362 rad | 0.148 m/s |
| 60 ms | 20/20 | 0.965 rad | 0.262 rad | 0.210 m/s |
| 100 ms | 20/20 | 1.002 rad | 0.225 rad | 0.210 m/s |

早期对照取交接后的前 25 个控制采样点。角度数据先取每次试验中所有关节相邻两帧变化量的最大值，再对起点取平均。延长过渡时间减小了角度突变，却伴随更多脚底滑移。早期试验保留直接切换，后续选定的全程配置使用 60 毫秒。

</details>

<a id="zh-budget"></a>

### 花了六万次更新，为什么只继承了 53,600 次？

每个阶段结束时，都可以从更早的一份权重继续训练。之后没有被继承的更新也消耗了预算。下表只追踪登阶策略这一条线。

| 阶段 | 实际更新 | 本阶段继承 | 沿途累计 | 指纹前缀 |
| --- | --- | --- | --- | --- |
| 起身与接近楼梯 | 20,000 | 20,000 | 20,000 | 9d55496995e6 |
| 登阶与停稳 · 接力 | 20,000 | 19,680 | 39,680 | 13ea754681cd |
| 登阶与停稳 · 续训 | 20,000 | 13,920 | 53,600 | 104eca587e38 |

接力训练升档时，20 个起点至少要有 18 个迈完第一级。以 10 厘米的台阶为例，18 次过了首级，只有两次完成全程。换到 15 厘米的留出测试，选定的接力策略有 19 次前脚成功承重，6 次四只脚都上了一级，没有一次在平台停稳。

> **下一步怎么练**
> 冻结起立和步行策略，把接下来的两万次更新都用于登阶。评估仍从趴卧开始，碰到第一阶之前的失败也计入总数。

<a id="zh-curve"></a>

### 第一次完整登阶出现在哪一轮？

在第 7,680 次续训更新后的常规评估里，第一次出现了完整登阶并停稳的记录。那一轮 20 次都能让前脚在台阶上承重，最后只有一次完成任务。学会走到顶以后，各轮成绩仍有明显波动。

| 登阶续训次数 | 级高（厘米） | 平稳交接 | 前脚承重 | 停稳 |
| --- | --- | --- | --- | --- |
| 0 | 15.0 | 20 | 20 | 0 |
| 3040 | 15.0 | 19 | 18 | 0 |
| 6080 | 15.0 | 19 | 19 | 0 |
| 9280 | 15.0 | 20 | 20 | 13 |
| 12320 | 15.0 | 19 | 19 | 9 |
| 15360 | 15.0 | 20 | 20 | 14 |
| 18240 | 15.0 | 20 | 20 | 17 |
| 20000 | 15.0 | 20 | 19 | 12 |

第 13,920 次更新的常规评估是 13/20，之后第 17,440 次更新有过 17/20。挑选权重时还做了控制器参数比较。下方用另一批起点复测，选定权重得到 18/20。曲线最高点和独立评估用的并非同一批试验。

<a id="zh-trials"></a>

### 差一只脚，也算没爬完

每只脚都有一个记录，表示它最高曾在哪一级承重。评估器再把这四个数字和机身越过的级数放在一起，取最小值。种子 200000 的试验里，机身过了第 14 级，左后脚却只承重到第 13 级，左后膝碰撞峰值达到 83.3 牛。

| 种子 | 选定策略通过级数 | 末次策略通过级数 | 选定策略在平台停稳 | 末轮策略在平台停稳 |
| --- | --- | --- | --- | --- |
| 200000 | 13 | 14 | 0 | 1 |
| 200007 | 14 | 9 | 1 | 0 |
| 200014 | 14 | 1 | 1 | 0 |
| 200016 | 1 | 3 | 0 | 0 |
| 200017 | 14 | 2 | 1 | 0 |

| 策略 | 交接 | 到达停稳 | 助走均速 | 登阶均速 |
| --- | --- | --- | --- | --- |
| +13,920 选定 | 20/20 | 18/20 | 0.496 m/s | 1.122 m/s |
| +20,000 末次 | 20/20 | 16/20 | 0.506 m/s | 1.077 m/s |

相同的 20 个起点中，15 个两者都成功，3 个只有选定策略成功，1 个只有末次策略成功。种子 200016 下两者都失败。这足以解释为何保留选定权重，但多成功两次还难以说明换一座楼梯也有优势。

<a id="zh-limits"></a>

### 成功次数背后还有两个问题

#### 第一，爬得比指令快一倍多

指令是 0.50 米/秒。18 次成功登阶的水平前进速度平均为 1.122 米/秒，范围为 1.097 至 1.153 米/秒。测量区间从首级踢面到末级踢面。助走均速则统计全部起点在高速巡航指令下的表现。两项均值覆盖的试次不同。

- **28.78 rad/s** 关节峰值转速
- **33.5 N·m** 实加力矩峰值
- **23.65%** 平均力矩限幅占比
- **43.35%** 巡航前脚载荷占比

#### 第二，机身不抖了，四条腿未必迈开了

后续单独测步行时，三套策略共用另一批 20 个起点。研究者每隔 20 毫秒检查横滚和俯仰角速度变化。数值变小，机身看起来会平稳许多，但有的脚可能仍在地上轻点。

| 准备阶段更新 | 交接 | 巡航 | 角速度变化 | 竖直速度均方根 |
| --- | --- | --- | --- | --- |
| 3,360 | 20/20 | 0.490 m/s | 5.018 rad/s | 0.057 m/s |
| 7,160 | 18/20 | 0.506 m/s | 0.721 rad/s | 0.120 m/s |
| 10,000 | 20/20 | 0.547 m/s | 0.938 rad/s | 0.100 m/s |

速度指标只统计成功的步行。一次清晰的迈步要求离地 0.10 至 0.34 秒，净空至少 22 毫米，随后重新承重。没有一次试验能让四只脚都达标。后来从 7,160 次权重出发多练了 300 次，配合对角步态辅助，得到后续使用的 W300。

[查看加了步态辅助后的走法](../branch/speed/README.md#zh) · 比较 W300 和 W850 的交接成功率与持续迈步能力。

<a id="zh-papers"></a>

### 相关论文解决了什么

#### 同一套策略能否切换步态

[Walk These Ways: Tuning Robot Control for Generalization with Multiplicity of Behavior](https://arxiv.org/abs/2212.03238) · Margolis & Agrawal · 2022

策略给步态、摆腿、姿态和速度都留了调节空间。楼梯等不同地形可以选用不同的动作组合。 D1 后续另加了一条对角步态参考轨迹，可与同一策略内切换多种步态的做法对照。

#### 怎样从深度图推断越障动作

[Extreme Parkour with Legged Robots](https://arxiv.org/abs/2309.14341) · Cheng 等 · 2023

研究者用仿真训练基于深度相机的策略，再让四足实机在障碍场中完成跳跃、跨越等连续动作。 D1 的辅助控制会用到台阶位置。做公平比较时，应让两种方法获得同样的地形信息。

#### 让机身轨迹与落脚点配合

[TAMOLS: Terrain-Aware Motion Optimization for Legged Systems](https://arxiv.org/abs/2206.14049) · Jenelten 等 · 2022

TAMOLS 根据高程图联合优化机身运动和落脚点，再通过反馈应对扰动。楼梯是论文中的测试场景之一。 可把在线落脚规划与固定摆腿引导直接对比，并在同一次试验里同时检查首级落脚和平台停稳。

#### 折返楼梯已有直接先例

[Learning Transferability: A Two-Stage Reinforcement Learning Approach for Enhancing Quadruped Robots' Performance in U-Shaped Stair Climbing](https://arxiv.org/abs/2602.14473) · Huang, Huang & Hou · 2026 · 预印本

这项研究先让 Go2 在 Isaac Lab 的金字塔形楼梯上训练，再迁移到室内折返楼梯。在我们的“登阶与停稳”实验中，D1 只走到中间平台。平台上的转身动作另在途中再起步实验中测试。

链接指向原文、预印本或作者项目页。文中的 D1 成绩均来自本项目仿真。

<a id="zh-evidence"></a>

### 核对开发与测试数据

入选的第 13,920 次续训权重留有当时记录的哈希值。末次评估未写入权重哈希，现存文件指纹前缀为 `1f19bafe1ff9`，更新次数、父权重和控制参数均与记录相符。逐次试验表中，未完成登阶的速度留空。限幅占比按单次试验计算。

[40 条配对试验](trials.csv) · [67 轮开发评估](development.csv) · [策略交接代码](relay.py) · [步态评价](stair_prep/prep_gait.py) · [登阶控制器](stair/d1_stairs.py)

接力程序副本从同级的 standup 目录查找前代权重。运行代码仍需原仿真环境和训练输入。

以上均为仿真证据，实机验证尚未完成。 · [返回顶部](#start)
