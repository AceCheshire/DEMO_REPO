<a id="start"></a>

# D1 · Speed

[English](#en) · [中文](#zh) · [Interactive HTML / 交互报告](index.html)

Download the folder and open `index.html` locally for the interactive version. GitHub displays the HTML source.
下载完整目录，在本地打开 `index.html` 即可使用交互版。GitHub 网页直接显示下方图文。

<a id="en"></a>

## Can D1 climb faster and still stop on cue?

[Home](../../README.md#en) · [All studies](../README.md#en) · [Fixed load](../balance/README.md#en) · [Bottle in a basket](../basket-bottle/README.md#en) · [Restart](../midway-recovery/README.md#en) · [Water motion](../load-info-sufficiency/README.md#en)

A controller that reaches the landing quickly may still struggle to follow a speed command. Trace the result from one footfall to the torque demanded during a full flight.

<img src="walk.jpg" alt="Diagonal gait · simulated approach" width="570">

| PPO updates | Final landings | Frozen landings | Median on success |
| --- | --- | --- | --- |
| 12,000 | 16/20 | 17/20 | 1.126 m/s |

[The target](#en-read) · [Foot timing](#en-stride) · [Training history](#en-budget) · [Paired trials](#en-recheck) · [Motor limits](#en-motor) · [Papers](#en-papers) · [Data & code](#en-evidence)

<a id="en-read"></a>

### Two robots can cross the line at different costs

Imagine asking D1 to walk at 0.50 m/s. It takes short, rapid taps on the flat, lunges up the steps and reaches the landing too quickly. A stopwatch would reward the lunge. A useful controller must also maintain a regular stride, follow a chosen speed and leave room to stop.

#### Command

The requested cruise speed goes into the controller. The reference here stays at 0.50 m/s.

#### Measured ascent

First average forward speed during ascent for each successful run. This study reports the median of those runs. Failed runs are shown separately.

> **Decision**
> Keep the diagonal gait as a reference. The new stair controller finished one fewer start than the frozen one in the final batch and ran into motor limits throughout ascent. The experiment stops short of validating a faster command.

<a id="en-stride"></a>

### Why a clean walking handoff can hide a poor gait

▶ [Walking reference · seed 530000. Follow the right rear foot for several cycles and check whether it travels forward.](diagonal.mp4)

The original walking weights could trigger a stable handoff while tapping the ground in place. An added controller pairs front right with rear left. Half a period later, front left and rear right swing. Inverse kinematics converts each foot path to three joint targets. A correction trained by PPO can change those targets by up to 0.12 rad when the reference is fully active.

The scheduled reference has a 360 ms period, 56% stance fraction and 65 mm peak commanded lift before feedback.

#### What counted as a full stride?

A foot had to stay unloaded for 100–340 ms, clear 22 mm and move forward at least 45 mm. Each leg needed eight such strides in the scoring window. The least active leg needed at least 60% of the most active leg’s count. More than two short taps per foot per second failed the test.

| Same 60 starts | Assisted W300 | Assisted W850 |
| --- | --- | --- |
| Stable transfers | 59/60 | 60/60 |
| All four legs repeat strides | 59/60 | 11/60 |
| Mean right rear strides | 34.12 | 15.52 |
| Cruise speed | 0.486 m/s | 0.514 m/s |

W300 and W850 identify earlier walking checkpoints tested with the same diagonal controller on a 12 m lane. W300 was kept because of the far more consistent use of all four legs. The count measures repeatability. Animal-like motion would need a separate reference or human study.

<a id="en-budget"></a>

### Freeze the approach before changing the climb

1. **Start**  Use the frozen stand policy, assisted W300 and the selected stair policy from Climb & Stop.
2. **8,000 updates**  Train on a lane. Select the approach at 7,150 by full-course checks.
3. **4,000 updates**  Freeze that approach on both sides. Train only the climb and count rejected attempts against budget.

A small development advantage changed sign when physics ran twice as often. Reducing the time step changes how contact impulses are resolved. It also changes the next observation. These checks informed selection, so they cannot serve as an independent final test.

| Approach comparison | Update 7,150 | W300 reference | Difference |
| --- | --- | --- | --- |
| 5 ms | 85/100 | 83/100 | +2 |
| 2.5 ms | 91/100 | 97/100 | −6 |

Both variants used a frozen climb. All stair training reviews below use a 5 ms physics step with a 20 ms control interval, 512 parallel training environments and 24 actions per rollout.

<a id="en-recheck"></a>

### Which starts did the correction change?

Both runs start with the same yaw and sideways offset. Each point counts successful landings in 20 attempts on 15 cm steps. The horizontal axis follows the cumulative training budget. Each group of 20 uses fresh starts.

**Final 20 matched starts**

| Both passed | Candidate only | Frozen only | Neither |
| --- | --- | --- | --- |
| 14 | 2 | 3 | 1 |

#### What the totals hide

Over 800 matched starts the candidates passed 658 times and the control 654. Only the candidate passed in 123 pairs. Only the control passed in 119. An apparent gain on one set of starts can disappear on the next. The candidate changes throughout training, so these totals cannot estimate the success rate of one deployed policy.

<a id="en-motor"></a>

### The fastest-looking part has the least torque headroom

▶ [Final candidate · seed 980780. Both policies completed this start. Watch the change in pace at the first tread.](final.mp4)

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

> **Next comparison**
> Median speeds differed by just 0.006 m/s on successful runs, 1.126 versus 1.120. All 40 candidate batches crossed 28.01 rad/s. Before raising the command, compare two controllers on fresh starts at both time steps and cap sustained clipping separately during transfer, ascent and braking.

[480 phase records](motor-phases.csv)

<a id="en-papers"></a>

### What to read and what to compare

#### Which speed to train next

[Rapid Locomotion via Reinforcement Learning](https://arxiv.org/abs/2205.02824) · Margolis et al. · RSS 2022

An adaptive curriculum changes velocity commands as capability grows. Online system identification supports running and turning on the Mini Cheetah. For D1, a wider command curriculum only becomes meaningful once measured and commanded speed agree.

#### One controller, several ways of walking

[Walk These Ways: Tuning Robot Control for Generalization with Multiplicity of Behavior](https://arxiv.org/abs/2212.03238) · Margolis & Agrawal · 2022

A policy exposes controls for gait, swing, posture and speed. Different choices can work better on different terrain, including stairs. Our controller fixes one diagonal rhythm. A matched experiment could vary cadence and stance duration independently.

#### How a violation can change training

[CaT: Constraints as Terminations for Legged Locomotion Reinforcement Learning](https://arxiv.org/abs/2403.18765) · Chane-Sane et al. · 2024

In CaT, violating a constraint introduces a probability of losing future reward. The choice of constraint changes what a long successful run is worth to the optimizer. D1 charged a training cost for motor saturation. Compare it with ending trials when excessive clipping persists.

#### A planner can guide early exploration

[FastStair: Learning to Run Up Stairs with Humanoid Robots](https://arxiv.org/abs/2601.10365) · Liu et al. · 2026 · humanoid preprint

The authors use feasible foothold plans during training, then specialize and combine policies for distinct speed ranges on a humanoid. Different morphology and task definitions rule out a direct speed ranking. Compare stair geometry, actuator effort and stopping rules first.

These are reading recommendations. Each link opens the original publication, preprint or author page. All D1 scores come from this project’s simulations.

<a id="en-evidence"></a>

### Check the result against the recorded trials

The review file lists 96 saved checks across approach and ascent, including a SHA‑256 identifier for each candidate. The paired file has 800 rows, one per matched stair start. Read across a row to compare the candidate and control. A 1 in the success column means the complete test passed.

[Matched starts](paired.csv) · [All reviews](reviews.csv)

#### Where the method lives

[Foot arcs and inverse kinematics](method/gait_reference.py) · [Walking correction](method/pilot.py) · [Phase counters](method/course.py) · [Stair evaluation](method/flight.py)

These source excerpts depend on the original Isaac Lab project. The report and its plots run offline. No hardware trial is included.

Simulation evidence only. Hardware qualification remains open. · [Top](#start)

---

<!-- lang: zh-CN -->

<a id="zh"></a>

## 跑得更快，还能听令停稳吗？

[首页](../../README.md#zh) · [分支总览](../README.md#zh) · [固定偏载](../balance/README.md#zh) · [篮中的水瓶](../basket-bottle/README.md#zh) · [中途再起步](../midway-recovery/README.md#zh) · [液体晃动](../load-info-sufficiency/README.md#zh)

D1 能很快登上楼梯，到了平台却还要及时刹住。我们从一只脚的起落看起，再对照整段楼梯上的关节力矩，看看把速度指令调高以后，机器人还剩多少余力来控制落脚和停车。

| PPO 更新次数 | 最后一轮登顶后停稳 | 固定权重的对照组停稳 | 成功登阶速度中位数 |
| --- | --- | --- | --- |
| 12,000 | 16/20 | 17/20 | 1.126 m/s |

[怎样算提速](#zh-read) · [四脚节拍](#zh-stride) · [训练过程](#zh-budget) · [逐轮对照](#zh-recheck) · [电机限幅](#zh-motor) · [延伸阅读](#zh-papers) · [数据与代码](#zh-evidence)

<a id="zh-read"></a>

### 同样登顶，关节承受的负担有多大？

给 D1 下达 0.50 米/秒的指令，它可能在平地上碎步挪动，上楼时却突然前冲。只计用时，冲得越快越好。真正可控的提速还得看步子是否均匀、速度能否跟随指令，以及到了平台能否刹住。

#### 指令速度

控制器接收的目标巡航速度。本轮仍以 0.50 米/秒为基准。

#### 实测登阶速度

先求每次成功登阶时的前进均速，再取这些均速的中位数。失败次数另外列出。

> **判断**
> 保留对角步态作为参照。末轮新策略少成功 1 次，登阶时电机又频繁触及力矩上限，现有结果不足以支持调高指令速度。

<a id="zh-stride"></a>

### 交接顺利，为什么还要看每只脚？

▶ [助走参照，种子 530000。连续看几个周期，留意右后脚每次抬起后有没有往前迈。](diagonal.mp4)

原策略即使频繁点地，也能顺利交接。于是给四条腿安排节拍，右前与左后同步，半个周期后轮到左前与右后。先用逆运动学把足端轨迹换算成关节角，再由 PPO 微调。参照轨迹完全生效时，每个关节最多修正 0.12 弧度。

计划步态周期为 360 毫秒，支撑期占 56%。加入反馈前，脚的目标抬升高度为 65 毫米。

#### 怎样才算迈出一步？

脚离地 100～340 毫秒、抬高至少 22 毫米且前移至少 45 毫米，才计一步。计分段内每条腿至少迈 8 步，最少的那条腿也要达到最多者的六成。每脚每秒点地超过两次同样不通过。

| 相同的 60 个起点 | W300 加辅助 | W850 加辅助 |
| --- | --- | --- |
| 交接平稳 | 59/60 | 60/60 |
| 四条腿都能连续迈步 | 59/60 | 11/60 |
| 右后脚平均迈步数 | 34.12 | 15.52 |
| 巡航速度 | 0.486 m/s | 0.514 m/s |

W300、W850 是早期两个助走检查点，均配合同一套对角控制器在 12 米直道上测试。W300 的四条腿迈步更均衡，因而入选。这个指标能衡量步态是否规律，至于像不像动物，还需要动作参照或独立的人评。

<a id="zh-budget"></a>

### 先选定助走，再单独调整登阶

1. **起点**  固定起立策略，接入带辅助的 W300 和“登阶与停稳”中选定的登阶策略。
2. **助走 8,000 次**  直道训练后再跑全程，选用第 7,150 次的助走权重。
3. **登阶 4,000 次**  两组共用同一助走策略，只训练登阶。回退的尝试也计入预算。

把物理步长减半，开发集上的微弱优势就反转了。步长会影响接触冲量的求解，下一帧观测也随之改变。两组数据都参与过选型，不能再当独立测试集。

| 只替换助走 | 第 7,150 次 | W300 参照 | 相差 |
| --- | --- | --- | --- |
| 5 ms | 85/100 | 83/100 | +2 |
| 2.5 ms | 91/100 | 97/100 | −6 |

这组比较固定了登阶策略。下文的楼梯训练评估采用 5 毫秒物理步长、20 毫秒控制周期。训练时并行 512 个环境，每轮采样 24 步。

<a id="zh-recheck"></a>

### 哪些起点因修正而改变了结果？

同一对试验的初始偏航角和横向偏移相同。横轴为累计训练次数，每轮另取 20 个起点。纵轴记录 15 厘米台阶上登上平台并停稳的次数。

**末轮 20 个配对起点**

| 均通过 | 仅候选通过 | 仅对照通过 | 均未通过 |
| --- | --- | --- | --- |
| 14 | 2 | 3 | 1 |

#### 为什么不能只看总数

800 对试验中，候选策略通过 658 次，冻结对照通过 654 次。细看有 123 对仅候选通过，另有 119 对仅对照通过。不同起点上的得失会相互抵消。候选权重也在变，这些总数不能当作某一套策略的成功率。

<a id="zh-motor"></a>

### 上楼时冲得快，电机还剩多少余量？

▶ [末轮候选策略，种子 980780。两套策略都通过了这个起点。注意踏上第一级时的速度变化。](final.mp4)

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

> **下一步**
> 只看成功试次，两组登阶速度中位数分别为 1.126 和 1.120 米/秒，仅差 0.006。40 轮候选评估都出现过关节速度超过 28.01 弧度/秒的情况。建议先用新起点复测两种步长，分别约束交接、登阶和制动时的连续限幅时长，再考虑提速。

[480 条分阶段记录](motor-phases.csv)

<a id="zh-papers"></a>

### 相关论文解决了什么

#### 下一档速度该练多快

[Rapid Locomotion via Reinforcement Learning](https://arxiv.org/abs/2205.02824) · Margolis 等 · RSS 2022

研究团队依据已有表现安排下一档速度指令，配合在线系统辨识，让 Mini Cheetah 学会高速奔跑和转向。 D1 要先做到实测速度跟得上指令变化，扩大指令范围才有意义。

#### 同一套策略能否切换步态

[Walk These Ways: Tuning Robot Control for Generalization with Multiplicity of Behavior](https://arxiv.org/abs/2212.03238) · Margolis & Agrawal · 2022

策略给步态、摆腿、姿态和速度都留了调节空间。楼梯等不同地形可以选用不同的动作组合。 这里固定了一种对角节拍。可进一步分别改变步频与支撑时长，检验哪一项能改善登阶。

#### 怎样让越限直接影响训练

[CaT: Constraints as Terminations for Legged Locomotion Reinforcement Learning](https://arxiv.org/abs/2403.18765) · Chane-Sane 等 · 2024

CaT 把违反约束与失去后续奖励的概率挂钩。这样，即使机器人跑得很远，途中频繁越限也会影响策略更新。 D1 训练时会惩罚电机饱和。可再比较另一种做法，连续限幅过久便提前结束试次。

#### 先用规划器教落脚，再练速度

[FastStair: Learning to Run Up Stairs with Humanoid Robots](https://arxiv.org/abs/2601.10365) · Liu 等 · 2026 · 人形机器人研究，预印本

FastStair 先用规划器引导人形机器人学习可行的落脚位置，再针对不同速度分别训练并融合策略。 机器人构型和任务定义不同。比较速度之前，先核对楼梯尺寸、电机负担和停车要求。

链接指向原文、预印本或作者项目页。文中的 D1 成绩均来自本项目仿真。

<a id="zh-evidence"></a>

### 从汇总数字查到每次试验

评估表汇集助走和登阶两阶段的 96 轮记录，列出候选权重的 SHA‑256 校验值。配对表共 800 行，每行对应一个登阶起点，左右两组字段可直接比较。成功列为 1 表示完成整项任务。

[逐次配对记录](paired.csv) · [历轮评估](reviews.csv)

#### 关键实现

[足端轨迹与逆运动学](method/gait_reference.py) · [助走修正](method/pilot.py) · [分阶段计数](method/course.py) · [登阶评估](method/flight.py)

代码依赖原 Isaac Lab 工程。图表可在本地离线查看，所有成绩均来自仿真。

以上均为仿真证据，实机验证尚未完成。 · [返回顶部](#start)
