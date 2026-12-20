<a id="start"></a>

# D1 · Climb & Stop

[English](#en) · [中文](#zh) · [Interactive HTML / 交互报告](index.html)

Download the folder and open `index.html` locally for the interactive version. GitHub displays the HTML source.
下载完整目录，在本地打开 `index.html` 即可使用交互版。GitHub 网页直接显示下方图文。

<a id="en"></a>

## A moving handoff from level walking to stair ascent

[Home](../README.md#en) · [Robot & stairs](../model/README.md#en) · [Stand & Approach](../standup/README.md#en) · [Studies](../branch/README.md#en)

**Abstract**  We tested whether a simulated Agibot D1 could rise, approach a flight of fourteen stairs and stop on the landing in one continuous run. The controller blended joint targets as D1 walked. On 20 matched starts the selected checkpoint completed 18 controlled stops and the final checkpoint completed 16.

<img src="../model/standing.jpg" alt="Reference pose · D1 EDU" width="570">

| Selected controlled stops | Last controlled stops | Successful ascent mean | Command |
| --- | --- | --- | --- |
| 18/20 | 16/20 | 1.122 m/s | 0.50 m/s |

[01 Introduction](#en-handoff) · [02 Methods](#en-budget) · [03 Training results](#en-curve) · [04 Paired landings](#en-trials) · [05 Level walking](#en-gait) · [06 Discussion](#en-discussion) · [07 Limitations](#en-limitations) · [08 Conclusion](#en-conclusion) · [09 Data and code](#en-evidence) · [10 References](#en-comparison)

<a id="en-handoff"></a>

### 01 Continuous ascent task

D1 approaches the first stair with one foot already swinging. A controller trained to start on four planted feet may reverse that motion when it takes over. In Climb & Stop, we transferred control while preserving body velocity, joint motion and foot contact. The goal was a controlled stop after fourteen 15 cm rises.

Three policies successively control the same robot. A policy is a learned rule that turns the robot’s measurements into joint targets. We kept the standing and walking policies fixed during the final ascent training.

1. **Stand**  D1 rises using the frozen policy from Stand & Approach.
2. **Walk**  The walking policy received 3,360 additional updates to practise the approach.
3. **Hand off**  About 1.64 m before the stair, blend joint targets for 60 ms.
4. **Ascend**  Step, transfer weight and slow down on the landing.

The final leg uses a learned policy together with a step controller that knows the location of the stair. The controller checks foot loading, helps lift and place the foot and provides a braking cue. The selected settings include 0.10 m swing clearance and a 0.25 m braking distance parameter. The parameter is a command setting. Actual stopping distance depends on contact and speed.

<a id="en-budget"></a>

### 02 Training and checkpoint selection

We trained the stair policy in three successive stages using proximal policy optimization (PPO). A checkpoint stores the weights after an update. Starting the next stage from an earlier checkpoint leaves later updates in the compute budget but outside the selected controller’s training history.

| Stage | Spent | Retained | Cumulative | Hash prefix |
| --- | --- | --- | --- | --- |
| Stand & Approach | 20,000 | 20,000 | 20,000 | 9d55496995e6 |
| Climb & Stop · relay | 20,000 | 19,680 | 39,680 | 13ea754681cd |
| Climb & Stop · ascent | 20,000 | 13,920 | 53,600 | 104eca587e38 |

The climbing policy used 60,000 updates in total. The selected checkpoint inherited 53,600. The hash prefix in the last column identifies the corresponding weights. In the table, “relay” means practising the transition from walking to the first step.

#### 2.1 Joint targets during the transfer

To choose the transfer timing, we first compared three blend durations from matching starts. We measured the change in joint targets and foot slip over the first 25 control samples after the handoff.

<details>
<summary>Joint target changes during handoff</summary>

| Blend duration | Transfers | Peak target change | Measured change | Slip |
| --- | --- | --- | --- | --- |
| Direct | 20/20 | 1.103 rad | 0.362 rad | 0.148 m/s |
| 60 ms | 20/20 | 0.965 rad | 0.262 rad | 0.210 m/s |
| 100 ms | 20/20 | 1.002 rad | 0.225 rad | 0.210 m/s |

An early development comparison measured the first 25 control samples. Each change is the trial maximum across joints and steps, averaged over starts. A smoother joint transition coincided with more foot slip. The early comparison kept the direct switch. The later selected full-flight trial used 60 ms.

</details>

<a id="en-curve"></a>

### 03 Experiment 1 · Training on a full flight

A controller that places one foot on a step still has thirteen more steps to negotiate. We therefore recorded both initial foot loading and the final stop in each 20-start development batch. Each run began with D1 lying on the floor. It had to rise and walk to the first riser before the ascent could begin.

In the relay curriculum, the first pass at a new height required 18 of 20 starts to finish at least one step. For example at 10 cm, 18 cleared one step but just two finished the mission. At the 15 cm held-out test the selected relay policy loaded a front foot in 19 starts, completed one step in six and stopped on the landing in none.

We continued training on the full sequence with the approach controller fixed. On the 15 cm stairs the first successful landing in the regular reviews appeared after 7,680 additional updates. All 20 starts in that batch reached front-foot loading and one ended in a controlled stop.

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

The +13,920 checkpoint scored 13/20 in its routine review. A later batch at +17,440 scored 17/20. We used development comparisons to select +13,920 and reserved a fresh set of starts for comparison with the last checkpoint at +20,000.

<a id="en-trials"></a>

### 04 Experiment 2 · Matched landing trials

Small changes in the approach angle can put a rear foot close to a stair edge even when both front feet reach the landing. Starting from the floor on the same 20 combinations of heading and lateral offset, both controllers had to complete the transfer and stop on the first landing. The evaluator tracks the highest step on which each foot carried load. The ascent score is the smallest of five counts, one for each foot and one for the number of risers the body crossed.

| Policy | Transfer | Landing | Cruise | Ascent |
| --- | --- | --- | --- | --- |
| +13,920 · selected | 20/20 | 18/20 | 0.496 m/s | 1.122 m/s |
| +20,000 · last | 20/20 | 16/20 | 0.506 m/s | 1.077 m/s |

Both policies completed all 20 transfers. Fifteen starts ended in a controlled stop with both policies. Three succeeded only with the selected policy and one only with the final policy. Both failed on start 200016.

| Seed | Selected risers | Last risers | Selected stop | Last stop |
| --- | --- | --- | --- | --- |
| 200000 | 13 | 14 | 0 | 1 |
| 200007 | 14 | 9 | 1 | 0 |
| 200014 | 14 | 1 | 1 | 0 |
| 200016 | 1 | 3 | 0 | 0 |
| 200017 | 14 | 2 | 1 | 0 |

Start 200000 illustrates the scoring rule. With the selected checkpoint the body crossed all fourteen risers. The left rear foot carried weight only up to step 13, and the left rear knee struck the stair with an 83.3 N peak contact force. The final checkpoint completed all fourteen steps on that start.

<a id="en-limits"></a>

#### 4.1 Speed and motor demand

The target was 0.50 m/s. Horizontal ascent speed averaged 1.122 m/s on the 18 completed climbs, with a range of 1.097–1.153. The measurement uses forward world velocity from the first face to the last. Approach speed covers all starts during high cruise commands. The two averages have different denominators.

- **28.78 rad/s** Peak joint speed
- **33.5 N·m** Peak applied torque
- **23.65%** Mean ticks with clipping
- **43.35%** Cruise load on front feet

<a id="en-gait"></a>

### 05 Experiment 3 · Level walking and foot clearance

A robot can look steady as it walks even when a foot barely leaves the ground. To compare body motion with foot clearance, we tested three walking policies on the same 20 new starts. We measured the change in roll and pitch rates every 20 ms.

| Prep updates | Transfers | Cruise | Rate change | Vertical RMS |
| --- | --- | --- | --- | --- |
| 3,360 | 20/20 | 0.490 m/s | 5.018 rad/s | 0.057 m/s |
| 7,160 | 18/20 | 0.506 m/s | 0.721 rad/s | 0.120 m/s |
| 10,000 | 20/20 | 0.547 m/s | 0.938 rad/s | 0.100 m/s |

Successful walks only. A clear stride needed 0.10–0.34 s unloaded, at least 22 mm clearance and a loaded touchdown. No walk met that test on all four feet. An additional 300-update branch from 7,160 with diagonal assistance became the later reference W300.

[See the assisted walking reference](../branch/speed/README.md#en) · Compare W300 with the later W850 using both transfer and stride quality.

<a id="en-discussion"></a>

### 06 Discussion

A moving handoff was repeatable for both checkpoints. The difference in the final scores arose later, during stair contact and completion of the landing. The walking trials also explain why the next study counts strides for each leg alongside the rate of successful handoffs.

<a id="en-limitations"></a>

### 07 Limitations

The paired set contains 20 simulated starts on a known staircase. A two-stop difference is sensitive to the chosen starts. Training duration, reset conditions and controller timing differ from the earlier independent-policy experiment.

Ascent speed averages successful climbs only. The stair controller uses known geometry, and the simulation omits real actuator delays. The measured speed and the 0.50 m/s command describe different quantities. The final evaluation omitted the weight hash, so its checkpoint was identified from the update number, parent weights and controller settings.

<a id="en-conclusion"></a>

### 08 Conclusion

The selected checkpoint achieved 18 controlled landings in 20 uninterrupted runs. We retained it as the reference for subsequent tests of gait, motor demand and cargo transport.

<a id="en-evidence"></a>

### 09 Data and code

The selection record includes the hash for +13,920. The archived final checkpoint, prefix `1f19bafe1ff9`, matches the recorded update, parents and controller settings. In the trial table, blanks in the ascent-speed column exclude incomplete climbs. Each clipping fraction is per trial.

[40 matched trials](trials.csv) · [67 training reviews](development.csv) · [Policy transfer code](relay.py) · [Gait scoring](stair_prep/prep_gait.py) · [Stair controller](stair/d1_stairs.py)

The relay copy looks for its archived parent in the sibling standup directory. Source files require the original simulator and training inputs.

<a id="en-comparison"></a>

### 10 Related work and references

#### 10.1 Published experiments

The following studies report results for their own robots and test conditions. Each citation links to the source.

- [TAMOLS · Table III](https://arxiv.org/pdf/2206.14049#page=13) · **18/18 up and 18/18 down at a trot**  On a 12-tread staircase, the planner sometimes recovered from knee contact with a step edge. With a crawl the ascent score was 16/18. The score depends on both gait and the treatment of a knee strike.
- [Huang et al. · Table 1](https://arxiv.org/pdf/2602.14473#page=6) · **97.2% straight, 89.5% U-shaped**  A policy trained on U-shaped stairs reached the goal on L-shaped and spiral stairs at 73.9% and 35.3%. These are averages of difficulty levels 3 and 4. The endpoint is goal reaching, with no timed stop midway.

<a id="en-papers"></a>

#### 10.2 Methods and further reading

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

[Back to top](#start)

---

<!-- lang: zh-CN -->

<a id="zh"></a>

# D1 · 登阶与停稳

## 从平地行走到登阶的策略交接

[首页](../README.md#zh) · [机器人与楼梯](../model/README.md#zh) · [起身与接近楼梯](../standup/README.md#zh) · [五组实验](../branch/README.md#zh)

**摘要**  在同一次仿真中，四足机器人 D1 从趴卧起身，走向 14 级楼梯，登上平台后停稳。控制器在行进中逐步切换关节目标。我们用相同的 20 个起点比较两份权重，选定的检查点成功停稳 18 次，末次检查点成功 16 次。

| 选定策略在平台停稳 | 末轮策略在平台停稳 | 成功登阶均速 | 指令速度 |
| --- | --- | --- | --- |
| 18/20 | 16/20 | 1.122 m/s | 0.50 m/s |

[01 研究背景](#zh-handoff) · [02 实验方法](#zh-budget) · [03 训练结果](#zh-curve) · [04 配对登阶](#zh-trials) · [05 平地步态](#zh-gait) · [06 讨论](#zh-discussion) · [07 局限性](#zh-limitations) · [08 结论](#zh-conclusion) · [09 数据与代码](#zh-evidence) · [10 参考文献](#zh-comparison)

<a id="zh-handoff"></a>

### 01 连续登阶任务

接近第一级台阶时，D1 往往已有一只脚在空中摆动。如果下一套策略习惯从四脚着地的姿态起步，刚一接管就可能让这只脚反向运动。在“登阶与停稳”实验中，交接时保留机身速度、关节运动和足部接触状态，目标是连续爬上 14 级、每级高 15 厘米的楼梯并在平台上停稳。

三套策略依次控制同一台机器人。每套策略都根据机器人测得的状态计算关节目标角。最后一轮登阶训练期间，起身和行走策略的权重保持不变。

1. **起立**  沿用“起身与接近楼梯”中训练好的起身策略，权重保持不变。
2. **助走**  行走策略为助走阶段追加训练 3,360 次。
3. **交接**  距首级约 1.64 米时，用 60 毫秒过渡到登阶指令。
4. **登阶**  逐级迈步、转移重心，在平台减速停稳。

登阶时，学习策略与已知台阶位置的迈步控制器配合。控制器检查足底承重，辅助抬脚和落脚，并在接近终点时提示制动。选定配置的摆腿净空为 0.10 米，制动距离参数为 0.25 米。实际能在多远内停下，还取决于接触和速度。

<a id="zh-budget"></a>

### 02 训练与检查点选择

登阶策略分三个阶段训练，采用近端策略优化算法（PPO）。每个检查点保存一份更新后的权重。下一阶段若从较早的检查点继续训练，之后的更新仍计入计算开销，最终选定的策略则只继承起点之前的训练。

| 阶段 | 实际更新 | 本阶段继承 | 沿途累计 | 指纹前缀 |
| --- | --- | --- | --- | --- |
| 起身与接近楼梯 | 20,000 | 20,000 | 20,000 | 9d55496995e6 |
| 登阶与停稳 · 接力 | 20,000 | 19,680 | 39,680 | 13ea754681cd |
| 登阶与停稳 · 续训 | 20,000 | 13,920 | 53,600 | 104eca587e38 |

登阶策略共消耗六万次更新，选定的检查点沿用了其中 53,600 次。末列的哈希前缀用于辨认具体权重。表中的“接力”阶段专门练习从行走过渡到迈上第一级台阶。

#### 2.1 交接时的关节目标

为确定交接时长，我们先在相同的起点上比较三种过渡时间，统计交接后前 25 个控制周期的关节目标变化和足部滑移。

<details>
<summary>交接时的关节目标变化</summary>

| 过渡时间 | 交接成功 | 目标角最大变化 | 实际角最大变化 | 滑移速度 |
| --- | --- | --- | --- | --- |
| 直接切换 | 20/20 | 1.103 rad | 0.362 rad | 0.148 m/s |
| 60 ms | 20/20 | 0.965 rad | 0.262 rad | 0.210 m/s |
| 100 ms | 20/20 | 1.002 rad | 0.225 rad | 0.210 m/s |

早期对照取交接后的前 25 个控制采样点。角度数据先取每次试验中所有关节相邻两帧变化量的最大值，再对起点取平均。延长过渡时间减小了角度突变，却伴随更多脚底滑移。早期试验保留直接切换，后续选定的全程配置使用 60 毫秒。

</details>

<a id="zh-curve"></a>

### 03 实验一 · 整段楼梯训练

踏上第一级后，机器人还要走完余下的 13 级。为此，每轮开发评估都从 20 个起点出发，同时记录前脚首次承重和最后在平台停稳的次数。D1 从趴卧姿势开始，每次都需要自己完成助走才能到达楼梯。

接力训练升档时，20 个起点至少要有 18 个迈完第一级。以 10 厘米的台阶为例，18 次过了首级，只有两次完成全程。换到 15 厘米的留出测试，选定的接力策略有 19 次前脚成功承重，6 次四只脚都上了一级，没有一次在平台停稳。

随后固定助走控制器，继续训练完整流程。在 15 厘米台阶的常规评估中，追加训练 7,680 次后首次出现成功停稳的记录。这一轮 20 次试验都有前脚上阶承重，其中一次在平台上停稳。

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

追加训练 13,920 次时，常规评估成功 13 次。到 17,440 次时，另一批试验成功 17 次。结合开发阶段的多组对照，我们选定了 +13,920 检查点，另取一批新起点与末次的 +20,000 检查点比较。

<a id="zh-trials"></a>

### 04 实验二 · 同一起点的登阶对照

即使两只前脚都踏上平台，起步朝向略有差异，也可能让后脚落在台阶边缘。我们将起始朝向和横向偏移组合成 20 个起点，两套控制器都从地面起身，完成交接并在第一段平台上停稳。评估器记录每只脚最高在哪一级承过重，再与机身越过的级数一起取最小值，作为有效登阶数。

| 策略 | 交接 | 到达停稳 | 助走均速 | 登阶均速 |
| --- | --- | --- | --- | --- |
| +13,920 选定 | 20/20 | 18/20 | 0.496 m/s | 1.122 m/s |
| +20,000 末次 | 20/20 | 16/20 | 0.506 m/s | 1.077 m/s |

两套策略各完成 20 次交接。其中 15 个起点上两者都停稳，3 个起点只有选定策略成功，1 个起点只有末次策略成功。编号 200016 的起点上，两者都未完成任务。

| 种子 | 选定策略通过级数 | 末次策略通过级数 | 选定策略在平台停稳 | 末轮策略在平台停稳 |
| --- | --- | --- | --- | --- |
| 200000 | 13 | 14 | 0 | 1 |
| 200007 | 14 | 9 | 1 | 0 |
| 200014 | 14 | 1 | 1 | 0 |
| 200016 | 1 | 3 | 0 | 0 |
| 200017 | 14 | 2 | 1 | 0 |

编号 200000 的试验说明了这条规则的作用。选定策略让机身越过 14 级台阶，左后脚却只在第 13 级承过重，左后膝还撞到了台阶，接触力峰值为 83.3 牛。末次检查点在同一起点走完了全部 14 级。

<a id="zh-limits"></a>

#### 4.1 速度与电机负荷

指令是 0.50 米/秒。18 次成功登阶的水平前进速度平均为 1.122 米/秒，范围为 1.097 至 1.153 米/秒。测量区间从首级踢面到末级踢面。助走均速则统计全部起点在高速巡航指令下的表现。两项均值覆盖的试次不同。

- **28.78 rad/s** 关节峰值转速
- **33.5 N·m** 实加力矩峰值
- **23.65%** 平均力矩限幅占比
- **43.35%** 巡航前脚载荷占比

<a id="zh-gait"></a>

### 05 实验三 · 平地步态与足部离地

后续单独测步行时，三套策略共用另一批 20 个起点。研究者每隔 20 毫秒检查横滚和俯仰角速度变化。数值变小，机身看起来会平稳许多，但有的脚可能仍在地上轻点。

| 准备阶段更新 | 交接 | 巡航 | 角速度变化 | 竖直速度均方根 |
| --- | --- | --- | --- | --- |
| 3,360 | 20/20 | 0.490 m/s | 5.018 rad/s | 0.057 m/s |
| 7,160 | 18/20 | 0.506 m/s | 0.721 rad/s | 0.120 m/s |
| 10,000 | 20/20 | 0.547 m/s | 0.938 rad/s | 0.100 m/s |

速度指标只统计成功的步行。一次清晰的迈步要求离地 0.10 至 0.34 秒，净空至少 22 毫米，随后重新承重。没有一次试验能让四只脚都达标。后来从 7,160 次权重出发多练了 300 次，配合对角步态辅助，得到后续使用的 W300。

[查看加了步态辅助后的走法](../branch/speed/README.md#zh) · 比较 W300 和 W850 的交接成功率与持续迈步能力。

<a id="zh-discussion"></a>

### 06 讨论

两份权重都能反复完成行进中的交接。最终成绩的差异出现在随后的踏阶和平台停稳阶段。平地实验还说明了为什么后续提速研究在统计交接成功率的同时，也逐条腿计算有效步数。

<a id="zh-limitations"></a>

### 07 局限性

配对测试只有同一段已知楼梯上的 20 个仿真起点，两次停稳的差距容易受到起点选择影响。与早期独立训练的实验相比，训练时长、初态设置和切换时机均有变化。

登阶均速只统计成功登顶的试验。控制器使用已知的楼梯几何，仿真中也没有加入真实执行器的延迟。实测登阶速度与 0.50 米/秒的指令分别反映运动结果和控制目标。末次评估没有保存权重哈希值，核对该检查点时依据的是更新次数、上游权重和控制参数。

<a id="zh-conclusion"></a>

### 08 结论

选定的检查点在 20 次连续试验中完成了 18 次平台停稳，后续步态、电机负荷和载物实验以这份权重作为参照。

<a id="zh-evidence"></a>

### 09 数据与代码

入选的第 13,920 次续训权重留有当时记录的哈希值。末次检查点的本地文件指纹前缀为 `1f19bafe1ff9`，更新次数、父权重和控制参数均与记录相符。逐次试验表中，未完成登阶的速度留空。限幅占比按单次试验计算。

[40 条配对试验](trials.csv) · [67 轮开发评估](development.csv) · [策略交接代码](relay.py) · [步态评价](stair_prep/prep_gait.py) · [登阶控制器](stair/d1_stairs.py)

接力程序副本从同级的 standup 目录查找前代权重。运行代码仍需原仿真环境和训练输入。

<a id="zh-comparison"></a>

### 10 相关研究与参考文献

#### 10.1 文献中的实验

以下结果按各篇文献所用的机器人和实验条件列出，点击引文可查看原文。

- [TAMOLS · 表三](https://arxiv.org/pdf/2206.14049#page=13) · **小跑上楼和下楼，分别 18 次全过**  在 12 级楼梯上，小跑时偶尔碰到台阶边缘，机器人仍能保持平衡。换用慢爬步态，上楼为 16/18。步态和膝碰判法都会影响结果。
- [Huang 等 · 表 1](https://arxiv.org/pdf/2602.14473#page=6) · **直梯 97.2%，折返梯 89.5%**  在折返梯上训练的策略迁移到 L 形梯和螺旋梯，到达率分别为 73.9% 和 35.3%。四项均取第 3、4 档难度的平均值，按到达目标计分，途中没有限时停驻考核。

<a id="zh-papers"></a>

#### 10.2 方法与延伸阅读

#### 同一策略下的步态切换

[Walk These Ways: Tuning Robot Control for Generalization with Multiplicity of Behavior](https://arxiv.org/abs/2212.03238) · Margolis & Agrawal · 2022

策略给步态、摆腿、姿态和速度都留了调节空间。楼梯等不同地形可以选用不同的动作组合。 D1 后续另加了一条对角步态参考轨迹，可与同一策略内切换多种步态的做法对照。

#### 基于深度图的越障动作学习

[Extreme Parkour with Legged Robots](https://arxiv.org/abs/2309.14341) · Cheng 等 · 2023

研究者用仿真训练基于深度相机的策略，再让四足实机在障碍场中完成跳跃、跨越等连续动作。 D1 的辅助控制会用到台阶位置。做公平比较时，应让两种方法获得同样的地形信息。

#### 让机身轨迹与落脚点配合

[TAMOLS: Terrain-Aware Motion Optimization for Legged Systems](https://arxiv.org/abs/2206.14049) · Jenelten 等 · 2022

TAMOLS 根据高程图联合优化机身运动和落脚点，再通过反馈应对扰动。楼梯是论文中的测试场景之一。 可把在线落脚规划与固定摆腿引导直接对比，并在同一次试验里同时检查首级落脚和平台停稳。

#### 折返楼梯已有直接先例

[Learning Transferability: A Two-Stage Reinforcement Learning Approach for Enhancing Quadruped Robots' Performance in U-Shaped Stair Climbing](https://arxiv.org/abs/2602.14473) · Huang, Huang & Hou · 2026 · 预印本

这项研究先让 Go2 在 Isaac Lab 的金字塔形楼梯上训练，再迁移到室内折返楼梯。在我们的“登阶与停稳”实验中，D1 只走到中间平台。平台上的转身动作另在途中再起步实验中测试。

[返回页首](#start)
