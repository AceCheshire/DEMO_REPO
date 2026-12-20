<a id="start"></a>

# D1 · Speed

[English](#en) · [中文](#zh) · [Interactive HTML / 交互报告](index.html)

Download the folder and open `index.html` locally for the interactive version. GitHub displays the HTML source.
下载完整目录，在本地打开 `index.html` 即可使用交互版。GitHub 网页直接显示下方图文。

<a id="en"></a>

## Gait timing, ascent speed and braking on stairs

[Home](../../README.md#en) · [All studies](../README.md#en) · [Fixed load](../balance/README.md#en) · [Bottle in a basket](../basket-bottle/README.md#en) · [Restart](../midway-recovery/README.md#en) · [Water motion](../load-info-sufficiency/README.md#en)

**Abstract**  We compared walking and stair controllers for a simulated Agibot D1 commanded to travel at 0.50 m/s. With assistance that coordinates the legs in diagonal pairs, the walking policy labelled W300 produced repeated strides on all four legs in 59 of 60 trials. In the final 20 stair trials the candidate and reference stopped on the landing 16 and 17 times, respectively. Median ascent speeds on successful climbs differed by 0.006 m/s.

<img src="walk.jpg" alt="Diagonal gait · simulated approach" width="570">

| PPO updates | Candidate stops in the final batch | Reference stops in the final batch | Median on success |
| --- | --- | --- | --- |
| 12,000 | 16/20 | 17/20 | 1.126 m/s |

[01 Introduction](#en-read) · [02 Level strides](#en-stride) · [03 Approach selection](#en-budget) · [04 Stair trials](#en-recheck) · [05 Discussion](#en-discussion) · [06 Limitations](#en-limitations) · [07 Conclusion](#en-conclusion) · [08 Data and code](#en-evidence) · [09 References](#en-comparison)

<a id="en-read"></a>

### 01 Speed control on a short flight

A delivery robot approaching a staircase has a limited distance in which to settle into a gait. At the top it must slow down before it runs out of landing. We studied an unloaded D1 on fourteen 15 cm steps with 31.5 cm treads. The target was a repeatable approach and a controlled four-foot stop.

#### Command

The requested cruise speed goes into the controller. The reference here stays at 0.50 m/s.

#### Measured ascent

First average forward speed during ascent for each successful run. This study reports the median of those runs. Failed runs are shown separately.

The controller first raises D1, then walks it toward the stairs. A separate policy takes over in motion. We examined the stride on level ground, the effect of the simulation time step on approach selection, and the motor demand of completing the flight.

<a id="en-stride"></a>

### 02 Experiment 1 · Repeated strides on level ground

On a 12 m lane we compared W300 and W850, two saved walking policies with identical diagonal assistance. Each used the same 60 starting conditions. A transfer could succeed even when a foot made several short taps, so the test counted complete strides on each leg.

The front right and rear left legs swing together. The other diagonal pair follows half a period later. Inverse kinematics converts each planned foot path into three joint targets. A correction learned by proximal policy optimization (PPO) can change each target by up to 0.12 rad when assistance is fully active.

The scheduled reference has a 360 ms period, 56% stance fraction and 65 mm peak commanded lift before feedback.

A foot had to stay unloaded for 100–340 ms, clear 22 mm and move forward at least 45 mm. Each leg needed eight such strides in the scoring window. The least active leg needed at least 60% of the most active leg’s count. More than two short taps per foot per second failed the test.

| Same 60 starts | Assisted W300 | Assisted W850 |
| --- | --- | --- |
| Stable transfers | 59/60 | 60/60 |
| All four legs repeat strides | 59/60 | 11/60 |
| Mean right rear strides | 34.12 | 15.52 |
| Cruise speed | 0.486 m/s | 0.514 m/s |

W300 met the four-leg criterion in 59 trials, compared with 11 for W850. The right rear leg averaged 34.12 full strides with W300 and 15.52 with W850. We kept W300 for the approach because it recruited all four legs more consistently.

▶ [Walking reference · seed 530000. Follow the right rear foot for several cycles and check whether it travels forward.](diagonal.mp4)

<a id="en-budget"></a>

### 03 Experiment 2 · Approach training and time step

A walking policy chosen on flat ground still has to deliver D1 to the first step at the right moment. We tested whether the choice of policy held up when the simulator resolved foot contact more frequently. Starting from assisted W300, we trained the approach for 8,000 PPO updates and evaluated it with the same fixed stair policy. We compared the checkpoint at update 7,150 with W300 on 100 starts per setting. Halving the physics step from 5 to 2.5 ms doubled the number of contact calculations between control actions.

| Approach comparison | Update 7,150 | W300 reference | Difference |
| --- | --- | --- | --- |
| 5 ms | 85/100 | 83/100 | +2 |
| 2.5 ms | 91/100 | 97/100 | −6 |

At 5 ms the new approach completed two more runs than W300. At 2.5 ms it completed six fewer. We fixed the 7,150 checkpoint for both sides of the subsequent stair comparison, which used a 5 ms step.

<a id="en-recheck"></a>

### 04 Experiment 3 · Landing success and motor demand

On the final steps D1 has to slow down while its rear feet are still climbing. A faster approach leaves less time for that change. For each full-flight comparison D1 rose from the floor and used the same approach. We trained only the candidate stair policy for 4,000 updates. The reference kept the Climb & Stop weights fixed. Each training update sampled 24 control actions from each of 512 environments, with 20 ms between actions.

#### 4.1 Paired starts and controlled stops

Both runs start with the same yaw and sideways offset. Each point counts successful landings in 20 attempts on 15 cm steps. The horizontal axis follows the cumulative training budget. Each group of 20 uses fresh starts.

**Final 20 matched starts**

| Both passed | Candidate only | Frozen only | Neither |
| --- | --- | --- | --- |
| 14 | 2 | 3 | 1 |

Over 800 matched starts the candidates completed 658 climbs and the reference 654. There were 123 starts where only the candidate succeeded and 119 where only the reference did. In the final batch the candidate completed 16 of 20 and the reference 17. Their median successful ascent speeds were 1.126 and 1.120 m/s.

▶ [Final candidate · seed 980780. Both policies completed this start. Watch the change in pace at the first tread.](final.mp4)

<a id="en-motor"></a>

#### 4.2 Torque during the same runs

A drive can request more torque than the motor model will supply. We count a physics tick once if any joint’s requested and applied torques differ by more than 0.1 N·m. The whole episode includes a long quiet period during the rise, so an average can hide the peak demand on the stairs.

| Phase | Candidate ticks clipped | Share | Frozen share | Peak rad/s |
| --- | --- | --- | --- | --- |
| Passive | 0 / 2,000 | 0.0% | 0.0% | 9.30 |
| Rise | 0 / 21,360 | 0.0% | 0.0% | 4.79 |
| Level | 208 / 11,948 | 1.7% | 1.6% | 28.02 |
| Handoff | 1,580 / 11,806 | 13.4% | 14.0% | 28.80 |
| Ascent | 11,437 / 12,121 | 94.4% | 94.3% | 28.45 |
| Braking | 1,293 / 6,981 | 18.5% | 20.4% | 28.14 |

On the stairs, 11,437 of 12,121 ticks clipped. Peak requests reached 124.52 N·m while the model applied at most 33.50 N·m. Clipping occupied 21.93% of all candidate ticks and 23.04% of control ticks. Both still exceeded 94% during the climb. The largest candidate joint speed occurred during transfer.

[480 phase records](motor-phases.csv)

<a id="en-discussion"></a>

### 05 Discussion

A transfer succeeded on 60 of 60 W850 starts even though all four legs maintained repeated strides in only 11. On stairs, the measured speed was more than twice the command in both groups. All 40 candidate batches recorded joint speeds above 28.01 rad/s. During ascent at least one joint reached its torque limit on 94.36% of the candidate’s physics ticks.

<a id="en-limitations"></a>

### 06 Limitations

The 800 pairs span changing checkpoints. The final comparison covers only 20 starts, and the speed statistic excludes incomplete climbs. The approach ranking changed with the physics step. A command sweep on new starts at both time steps is needed to measure speed tracking. The motor values come from simulation.

<a id="en-conclusion"></a>

### 07 Conclusion

We retained W300 as the gait reference. With the present motor model, reducing sustained clipping during ascent and improving braking are the next control objectives before increasing the speed command.

<a id="en-evidence"></a>

### 08 Data and code

The review file lists 96 saved checks across approach and ascent, including a SHA‑256 identifier for each candidate. The paired file has 800 rows, one per matched stair start. Read across a row to compare the candidate and control. A 1 in the success column means the complete test passed.

[Matched starts](paired.csv) · [All reviews](reviews.csv)

[Foot arcs and inverse kinematics](method/gait_reference.py) · [Walking correction](method/pilot.py) · [Phase counters](method/course.py) · [Stair evaluation](method/flight.py)

<a id="en-comparison"></a>

### 09 Related work and references

#### 9.1 Published experiments

The following studies report results for their own robots and test conditions. Each citation links to the source.

- [Li et al. · Fig. 5](https://arxiv.org/pdf/2308.03273#page=6) · **1.1 m/s on stairs**  The first riser was 18 cm and the rest 13 cm. The policy learned from dog motion. Vicon located Max on a known height map. The paper demonstrates speed without reporting a matched landing-stop score.
- [TAMOLS · §VII-C](https://arxiv.org/pdf/2206.14049#page=13) · **0.45 m/s commanded, 0.37 m/s measured**  On 20 treads with 17 cm rise and 29 cm run, foothold options constrained stride length. This distinguishes the pace requested from the pace that the leg geometry permitted.
- [FastStair · Liu et al.](https://arxiv.org/abs/2601.10365) · **33 spiral steps in 12 s**  Each rise was 17 cm. The highest reported speed command for the humanoid was 1.65 m/s.

<a id="en-papers"></a>

#### 9.2 Methods and further reading

#### Progressive speed training

[Rapid Locomotion via Reinforcement Learning](https://arxiv.org/abs/2205.02824) · Margolis et al. · RSS 2022

An adaptive curriculum changes velocity commands as capability grows. Online system identification supports running and turning on the Mini Cheetah. For D1, a wider command curriculum only becomes meaningful once measured and commanded speed agree.

#### One controller, several ways of walking

[Walk These Ways: Tuning Robot Control for Generalization with Multiplicity of Behavior](https://arxiv.org/abs/2212.03238) · Margolis & Agrawal · 2022

A policy exposes controls for gait, swing, posture and speed. Different choices can work better on different terrain, including stairs. Our controller fixes one diagonal rhythm. A matched experiment could vary cadence and stance duration independently.

#### Training with constraint violations

[CaT: Constraints as Terminations for Legged Locomotion Reinforcement Learning](https://arxiv.org/abs/2403.18765) · Chane-Sane et al. · 2024

In CaT, violating a constraint introduces a probability of losing future reward. The choice of constraint changes what a long successful run is worth to the optimizer. D1 charged a training cost for motor saturation. Compare it with ending trials when excessive clipping persists.

#### A planner can guide early exploration

[FastStair: Learning to Run Up Stairs with Humanoid Robots](https://arxiv.org/abs/2601.10365) · Liu et al. · 2026 · humanoid preprint

The authors use feasible foothold plans during training, then specialize and combine policies for distinct speed ranges on a humanoid. Different morphology and task definitions rule out a direct speed ranking. Compare stair geometry, actuator effort and stopping rules first.

[Back to top](#start)

---

<!-- lang: zh-CN -->

<a id="zh"></a>

## 楼梯上的步态节奏、登阶速度与制动

[首页](../../README.md#zh) · [分支总览](../README.md#zh) · [固定偏载](../balance/README.md#zh) · [篮中的水瓶](../basket-bottle/README.md#zh) · [中途再起步](../midway-recovery/README.md#zh) · [液体晃动](../load-info-sufficiency/README.md#zh)

**摘要**  我们给仿真中的四足机器人 D1 下达 0.50 米/秒的速度指令，分别比较助走步态和登阶控制。我们给斜对角的两条腿提供协调摆动的辅助。采用编号为 W300 的行走策略时，60 次试验中有 59 次四条腿都能连续迈步。末轮各测 20 次，候选组和对照组分别在平台停稳 16 次和 17 次。两组成功登阶的速度中位数相差 0.006 米/秒。

| PPO 更新次数 | 末轮候选组停稳 | 末轮对照组停稳 | 成功登阶速度中位数 |
| --- | --- | --- | --- |
| 12,000 | 16/20 | 17/20 | 1.126 m/s |

[01 研究背景](#zh-read) · [02 平地步态](#zh-stride) · [03 助走策略选择](#zh-budget) · [04 登阶对照](#zh-recheck) · [05 讨论](#zh-discussion) · [06 局限性](#zh-limitations) · [07 结论](#zh-conclusion) · [08 数据与代码](#zh-evidence) · [09 参考文献](#zh-comparison)

<a id="zh-read"></a>

### 01 短梯段上的速度控制

送货机器人从平地走向楼梯时，要在有限的距离内形成稳定的步态。到了顶部，又得在平台尽头之前减速。我们让空载的 D1 攀登 14 级楼梯，每级高 15 厘米、踏面深 31.5 厘米，要求它在助走时连续迈步，登顶后四脚落稳。

#### 指令速度

控制器接收的目标巡航速度。本轮仍以 0.50 米/秒为基准。

#### 实测登阶速度

先求每次成功登阶时的前进均速，再取这些均速的中位数。失败次数另外列出。

控制器先让 D1 站起来，再带它走向楼梯，随后由独立的登阶策略在行进中接管。实验按顺序考察平地步幅、仿真步长对助走策略选择的影响，以及爬完整段楼梯时的电机负荷。

<a id="zh-stride"></a>

### 02 实验一 · 平地连续迈步

我们在 12 米长的平地上比较两份行走权重 W300 和 W850，两者都使用相同的对角步态辅助，并从同样的 60 个起点出发。脚尖反复点地时，机器人也可能顺利交接，因此我们逐条腿统计完整步幅。

右前腿与左后腿同时摆动，另一对腿晚半个周期。逆运动学将每只脚的规划轨迹转成三个关节目标角。对角辅助完全生效时，近端策略优化算法（PPO）学到的修正量最多可将每个目标角改变 0.12 弧度。

计划步态周期为 360 毫秒，支撑期占 56%。加入反馈前，脚的目标抬升高度为 65 毫米。

脚离地 100～340 毫秒、抬高至少 22 毫米且前移至少 45 毫米，才计一步。计分段内每条腿至少迈 8 步，最少的那条腿也要达到最多者的六成。每脚每秒点地超过两次同样不通过。

| 相同的 60 个起点 | W300 加辅助 | W850 加辅助 |
| --- | --- | --- |
| 交接平稳 | 59/60 | 60/60 |
| 四条腿都能连续迈步 | 59/60 | 11/60 |
| 右后脚平均迈步数 | 34.12 | 15.52 |
| 巡航速度 | 0.486 m/s | 0.514 m/s |

W300 有 59 次满足四足连续迈步要求，W850 只有 11 次。以右后腿为例，两组平均有效步数分别为 34.12 和 15.52。我们选择四条腿参与更稳定的 W300 作为后续助走基准。

▶ [助走参照，种子 530000。连续看几个周期，留意右后脚每次抬起后有没有往前迈。](diagonal.mp4)

<a id="zh-budget"></a>

### 03 实验二 · 助走训练与物理步长

平地上走得连贯，还要在合适的时刻迈到首级台阶前。我们缩短了仿真的物理步长，考察更频繁地计算足部接触时，两套助走策略的表现会怎样变化。以带辅助的 W300 为起点，我们训练助走策略 8,000 次，评估时沿用同一套登阶策略。在两种物理步长下，分别让第 7,150 次更新的权重和 W300 从 100 个相同起点出发。物理步长由 5 毫秒减至 2.5 毫秒后，相邻两次控制动作之间的接触计算次数翻倍。

| 只替换助走 | 第 7,150 次 | W300 参照 | 相差 |
| --- | --- | --- | --- |
| 5 ms | 85/100 | 83/100 | +2 |
| 2.5 ms | 91/100 | 97/100 | −6 |

在 5 毫秒下，新助走策略多完成两次。改用 2.5 毫秒后，它少完成六次。后续登阶对照采用 5 毫秒步长，两组均固定使用第 7,150 次更新的助走策略。

<a id="zh-recheck"></a>

### 04 实验三 · 平台停稳与电机负荷

登上最后几级时，后腿还在向上蹬，机身却已经需要减速。速度越快，留给制动的时间就越短。整段登阶对照从趴卧起身开始，两组共用同一套助走策略。我们只对候选组的登阶策略再训练 4,000 次，对照组沿用“登阶与停稳”的固定权重。每轮训练在 512 个仿真环境中各采集 24 步动作，控制间隔为 20 毫秒。

#### 4.1 配对起点与停稳结果

同一对试验的初始偏航角和横向偏移相同。横轴为累计训练次数，每轮另取 20 个起点。纵轴记录 15 厘米台阶上登上平台并停稳的次数。

**末轮 20 个配对起点**

| 均通过 | 仅候选通过 | 仅对照通过 | 均未通过 |
| --- | --- | --- | --- |
| 14 | 2 | 3 | 1 |

累计 800 个配对起点，候选组成功 658 次，对照组成功 654 次。其中 123 次只有候选组成功，119 次只有对照组成功。末轮各测 20 次，两组分别成功 16 次和 17 次，成功登阶的速度中位数分别为 1.126 和 1.120 米/秒。

▶ [末轮候选策略，种子 980780。两套策略都通过了这个起点。注意踏上第一级时的速度变化。](final.mp4)

<a id="zh-motor"></a>

#### 4.2 同一批试验中的力矩负荷

电机模型会截去超出能力范围的力矩。任一关节的请求值与实际施加值相差超过 0.1 牛·米，就把这一物理步记为限幅。起立阶段持续很久，限幅却很少，容易把爬楼段的高负担稀释掉。

| 阶段 | 候选限幅步数 | 占比 | 对照占比 | 候选峰值 rad/s |
| --- | --- | --- | --- | --- |
| 断力趴卧 | 0 / 2,000 | 0.0% | 0.0% | 9.30 |
| 起立 | 0 / 21,360 | 0.0% | 0.0% | 4.79 |
| 平地 | 208 / 11,948 | 1.7% | 1.6% | 28.02 |
| 交接 | 1,580 / 11,806 | 13.4% | 14.0% | 28.80 |
| 登阶 | 11,437 / 12,121 | 94.4% | 94.3% | 28.45 |
| 制动 | 1,293 / 6,981 | 18.5% | 20.4% | 28.14 |

登阶段共 12,121 步，其中 11,437 步发生限幅。请求力矩峰值达 124.52 牛·米，实际最多施加 33.50 牛·米。看全程，候选与对照的限幅占比分别为 21.93% 和 23.04%。单看登阶，两组都超过 94%。候选关节转速峰值则出现在交接段。

[480 条分阶段记录](motor-phases.csv)

<a id="zh-discussion"></a>

### 05 讨论

W850 的 60 次试验都能完成交接，但只有 11 次四条腿都能持续迈步。到了楼梯上，两组实测登阶速度都超过指令的两倍。候选组 40 轮评估的关节速度峰值均超过 28.01 弧度/秒。登阶时，94.36% 的物理仿真步里至少有一个关节触及力矩上限。

<a id="zh-limitations"></a>

### 06 局限性

800 组配对数据来自不同训练阶段，末轮只有 20 个起点，速度统计只包含成功登阶的试验。改变物理步长后，两套助走策略的名次发生了变化。要评估速度跟踪，还需在两种步长下换用新起点，逐档改变指令速度。电机负荷均为仿真值。

<a id="zh-conclusion"></a>

### 07 结论

我们保留 W300 作为步态基准。在当前电机模型下，下一步先减少登阶期间持续出现的力矩限幅，改善平台制动，再考虑提高指令速度。

<a id="zh-evidence"></a>

### 08 数据与代码

评估表汇集助走和登阶两阶段的 96 轮记录，列出候选权重的 SHA‑256 校验值。配对表共 800 行，每行对应一个登阶起点，左右两组字段可直接比较。成功列为 1 表示完成整项任务。

[逐次配对记录](paired.csv) · [历轮评估](reviews.csv)

[足端轨迹与逆运动学](method/gait_reference.py) · [助走修正](method/pilot.py) · [分阶段计数](method/course.py) · [登阶评估](method/flight.py)

<a id="zh-comparison"></a>

### 09 相关研究与参考文献

#### 9.1 文献中的实验

以下结果按各篇文献所用的机器人和实验条件列出，点击引文可查看原文。

- [Li 等 · 图 5](https://arxiv.org/pdf/2308.03273#page=6) · **上楼实测 1.1 米/秒**  首级高 18 厘米，其余高 13 厘米。Max 模仿犬类动作，借助 Vicon 动作捕捉系统在已知地形图上定位。论文展示了速度，未按 D1 的平台停稳标准计分。
- [TAMOLS · 第七节 C](https://arxiv.org/pdf/2206.14049#page=13) · **指令 0.45，实测平均 0.37 米/秒**  实梯共 20 级，高 17 厘米、深 29 厘米。可用落脚点限制了步幅，因此即使指令不变，实际速度也会受梯级尺寸影响。
- [FastStair · Liu 等](https://arxiv.org/abs/2601.10365) · **12 秒走完 33 级螺旋梯**  螺旋梯每级高 17 厘米。文中给这台人形机器人设置的速度指令最高为 1.65 米/秒。

<a id="zh-papers"></a>

#### 9.2 方法与延伸阅读

#### 逐级提速训练

[Rapid Locomotion via Reinforcement Learning](https://arxiv.org/abs/2205.02824) · Margolis 等 · RSS 2022

研究团队依据已有表现安排下一档速度指令，配合在线系统辨识，让 Mini Cheetah 学会高速奔跑和转向。 D1 要先做到实测速度跟得上指令变化，扩大指令范围才有意义。

#### 同一策略下的步态切换

[Walk These Ways: Tuning Robot Control for Generalization with Multiplicity of Behavior](https://arxiv.org/abs/2212.03238) · Margolis & Agrawal · 2022

策略给步态、摆腿、姿态和速度都留了调节空间。楼梯等不同地形可以选用不同的动作组合。 这里固定了一种对角节拍。可进一步分别改变步频与支撑时长，检验哪一项能改善登阶。

#### 训练中的约束与越限

[CaT: Constraints as Terminations for Legged Locomotion Reinforcement Learning](https://arxiv.org/abs/2403.18765) · Chane-Sane 等 · 2024

CaT 把违反约束与失去后续奖励的概率挂钩。这样，即使机器人跑得很远，途中频繁越限也会影响策略更新。 D1 训练时会惩罚电机饱和。可再比较另一种做法，连续限幅过久便提前结束试次。

#### 先用规划器教落脚，再练速度

[FastStair: Learning to Run Up Stairs with Humanoid Robots](https://arxiv.org/abs/2601.10365) · Liu 等 · 2026 · 人形机器人研究，预印本

FastStair 先用规划器引导人形机器人学习可行的落脚位置，再针对不同速度分别训练并融合策略。 机器人构型和任务定义不同。比较速度之前，先核对楼梯尺寸、电机负担和停车要求。

[返回页首](#start)
