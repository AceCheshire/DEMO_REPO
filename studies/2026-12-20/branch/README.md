<a id="start"></a>

# D1 · Research directions

[English](#en) · [中文](#zh) · [Interactive HTML / 交互报告](index.html)

Download the folder and open `index.html` locally for the interactive version. GitHub displays the HTML source.
下载完整目录，在本地打开 `index.html` 即可使用交互版。GitHub 网页直接显示下方图文。

<a id="en"></a>

## Five studies of stair climbing and payload delivery

[Home](../README.md#en) · [Robot & stairs](../model/README.md#en) · [Stand & Approach](../standup/README.md#en) · [Climb & Stop](../climb/README.md#en)

**Abstract**  We used the simulated Agibot D1 quadruped to study five demands on a delivery robot. Three experiments vary walking speed, the position of a fixed load and the retention of a loose bottle. Two others examine restarting on stairs and choosing a foot while water is moving.

<img src="midway-recovery/route.jpg" alt="D1 on the switchback course" width="570">

| PPO updates · first three studies | Paired stair starts | Scheduled route validations | Water-motion pairs |
| --- | --- | --- | --- |
| 36,000 | 3,200 | 1,024 | 768 |

[01 Introduction](#en-choose) · [02 Methods](#en-effort) · [03 Speed](#en-speed) · [04 Fixed load](#en-balance) · [05 Bottle delivery](#en-basket-bottle) · [06 Restart](#en-midway-recovery) · [07 Water motion](#en-load-info-sufficiency) · [08 Discussion](#en-discussion) · [09 Limitations](#en-limitations) · [10 Conclusion](#en-conclusion) · [11 Data and code](#en-evidence) · [12 References](#en-comparison)

<a id="en-choose"></a>

### 01 Delivery task and experimental design

A robot delivering a bottle must regulate its pace, carry a changing load and stop without losing the cargo. A pedestrian may also interrupt the climb. We took the fourteen-step flight from Climb & Stop as a starting point, where the selected D1 controller stopped on the first landing in 18 of 20 trials.

Each study changes a specific condition and measures a corresponding outcome. For the cargo studies, the key distinction is which part of the load can move relative to the robot.

1. **A fixed box**  Changing the position of a rigid box shifts the load. The box moves with D1.
2. **A fixed basket**  The basket stays on D1’s back. A loose bottle can slide, tip or fall out.
3. **A fixed bottle**  The bottle stays fixed to D1’s back. The simulated liquid mass moves inside it.

[Revisit Climb & Stop](../climb/README.md#en) · [Compare the stairs](../model/README.md#en-stairs)

<a id="en-effort"></a>

### 02 Controllers and comparison groups

The first three studies share the same approach to the stairs. A walking controller coordinates diagonal pairs of legs, then hands control to a stair policy. Each new policy is the candidate. Its reference keeps the previous stair policy fixed. We ran both from identical starting positions and orientations in groups of 20.

A training update uses proximal policy optimization (PPO) to adjust the policy from simulated motion. The paired trials in the table are separate evaluations.

| Study | Approach PPO | Stair PPO | Matched starts | Training condition |
| --- | --- | --- | --- | --- |
| Speed | 8,000 | 4,000 | 800 | Gait and stair policy |
| Fixed load | 6,000 | 6,000 | 1,200 | Infer load and correct joints |
| Basket | 6,000 | 6,000 | 1,200 | Entry, pitch, braking and basket geometry |

Together these pilots used 36,000 PPO updates, including blocks later rejected. A training rollout collected 24 actions in each of 512 parallel environments. The 3,200 paired starts were evaluation, separate from those training rollouts. Of the basket study’s 1,200 starts, only the last 200 used the revised geometry.

The last two studies use a mapped two-flight staircase and a model of liquid motion, respectively. They measure route completion and the feasibility of a first step.

<a id="en-speed"></a>

### 03 Study 1 · Speed and controlled stopping

On a 12 m level lane, D1 sometimes approached the stairs by rapidly tapping its feet. We counted complete strides under two walking policies before fixing the approach and comparing stair controllers at a 0.50 m/s command.

All four legs repeated full strides in 59 of 60 trials with W300 and 11 of 60 with W850. On the final stair batch the candidate stopped in 16 of 20 trials and the reference in 17. At least one motor reached its torque limit on 94.36% of the candidate’s ascent ticks.

**Motor limits during ascent** · [Full report](speed/README.md#en)

[Inspect the comparison](speed/README.md#en-motor) · [Related papers](speed/README.md#en-papers) · [Data and methods](speed/README.md#en-evidence)

<a id="en-balance"></a>

### 04 Study 2 · A fixed load in six positions

We fixed a 0.50 kg box to D1 and varied its position across six locations. A network used the previous 0.40 s of body and joint motion to correct the joint targets as the legs changed support.

Across training reviews the candidates completed 794 of 1,200 matched starts and the reference completed 790. In the final 20, the counts were 11 and 13. The direction of the difference varied with placement.

**Landing outcomes by position** · [Full report](balance/README.md#en)

[Inspect the comparison](balance/README.md#en-effects) · [Related papers](balance/README.md#en-papers) · [Data and methods](balance/README.md#en-evidence)

<a id="en-basket-bottle"></a>

### 05 Study 3 · A loose bottle in a fixed basket

A 0.30 kg bottle was free to slide and tip inside a basket bolted to D1’s back. We scored a delivery only after D1 stopped on the landing and the bottle settled inside the basket.

Of the 200 candidate trials with the revised geometry, 106 ended in a controlled stop, 23 of those retained the bottle and seven met the settling criterion. The reference completed 12 deliveries on those same starts.

**Bottle retention during braking** · [Full report](basket-bottle/README.md#en)

[Inspect the comparison](basket-bottle/README.md#en-funnel) · [Related papers](basket-bottle/README.md#en-papers) · [Data and methods](basket-bottle/README.md#en-evidence)

<a id="en-midway-recovery"></a>

### 06 Study 4 · Restarting on a staircase

On a mapped staircase, an upright D1 paused twice and turned 180° between flights. We evaluated the entire scheduled route, then interrupted separate climbs and exchanged restart plans between nearby stopping poses.

With a 5 ms physics step, D1 completed 954 of 1,024 scheduled routes. In the separate 2.5 ms exchange test, 51 of 256 plans succeeded from their original pose. None succeeded after exchange.

**Restart after a pause** · [Full report](midway-recovery/README.md#en)

[Full sudden-stop replay](midway-recovery/README.md#en-cue) · [Inspect the comparison](midway-recovery/README.md#en-exchange) · [Related papers](midway-recovery/README.md#en-papers) · [Data and methods](midway-recovery/README.md#en-evidence)

<a id="en-load-info-sufficiency"></a>

### 07 Study 5 · First-foot choice with moving water

With the bottle shell fixed to D1, two histories of water motion can produce indistinguishable readings at the instant of a step. We paired these histories and checked whether one choice of foot could satisfy the deadline in both cases.

At both time steps, 329 of 768 pairs excluded a common foot while the history-informed controller succeeded in both cases. With two additional liquid-velocity checks, 328 pairs remained.

**Foot choice with moving water** · [Full report](load-info-sufficiency/README.md#en)

[Inspect the comparison](load-info-sufficiency/README.md#en-bound) · [Related papers](load-info-sufficiency/README.md#en-papers) · [Data and methods](load-info-sufficiency/README.md#en-evidence)

<a id="en-discussion"></a>

### 08 Discussion

The first three studies trace different causes of an incomplete delivery. Repeated foot placement, support under a fixed mass and containment during braking require separate measurements. The other two studies show why a pause deserves a record of its own. The final stance and the motion of the load influence the next action.

<a id="en-limitations"></a>

### 09 Limitations

All results come from simulation. Training reviews combine successive candidates, and only 200 basket starts use the revised geometry. The two-flight controller starts upright on a known map. The water study uses a fixed shell and specified observation errors. No one run includes every stage of the proposed delivery.

<a id="en-conclusion"></a>

### 10 Conclusion

The planned route provides a repeatable test of stair motion. For delivery, the main loss occurred between stopping the robot and retaining the loose bottle. A carrier comparison on matched starts would address that loss directly.

<a id="en-evidence"></a>

### 11 Data and code

[Browse the reading list](../README.md#en-library) · [PPO for newcomers](../README.md#en-loop) · [Motor limits and torque clipping](../model/README.md#en-force)

<a id="en-comparison"></a>

### 12 Related work and references

#### 12.1 Published experiments

The following studies report results for their own robots and test conditions. Each citation links to the source.

- [Speed · Li et al.](https://arxiv.org/pdf/2308.03273#page=6) · **1.1 m/s on a physical staircase**  The first rise was 18 cm and later ones 13 cm. D1 must also follow several commanded speeds, retain torque margin and stop under control.
- [Fixed load · Lan et al.](https://www.mdpi.com/2313-7673/11/8/565) · **A 93.4% reduction in front–rear torque disparity**  The authors moved the trunk’s mass centre forward in straight running. D1 would need to show how accurately an unknown left or right load can be handled on the same stairs.
- [Loose bottle · LocoTouch](https://arxiv.org/html/2505.23175v1) · **Up to 60 m with a loose cylinder**  LocoTouch uses tactile sensing. In separate Go2 tests of stacked boxes, our recount of PAMORT’s Table VI gives 31/40 versus 30/40 on steps. D1 also requires a bottle to settle after a full flight.
- [Restart · QLIMB](https://arxiv.org/pdf/2612.04860#page=7) · **Planned transitions on 20 cm stairs**  Ye models split-level standing. With planned pauses for arm work, QLIMB completed 12 of 15 physical stair tasks. D1 asks whether choosing the braking posture helps when a stop comes unexpectedly.
- [Water motion · FLAP](https://hcrlab.gitlab.io/project/flap/static/pdf/FLAP_ICRA_2026.pdf#page=7) · **5 L transported over 65.45 m outdoors**  Prediction can help compensate for a shifting payload. The D1 study tests when a short command history or a brief adjustment already permits a shared first step.

<a id="en-papers"></a>

#### 12.2 Methods and further reading

#### One controller, several ways of walking

[Walk These Ways: Tuning Robot Control for Generalization with Multiplicity of Behavior](https://arxiv.org/abs/2212.03238) · Margolis & Agrawal · 2022

A policy exposes controls for gait, swing, posture and speed. Different choices can work better on different terrain, including stairs. A regular stride is a reference for studying speed, fixed loads and carrying.

#### Keep an object on a tray without grasping it

[Keep it Upright: Model Predictive Control for Nonprehensile Object Transportation with Obstacle Avoidance on a Mobile Manipulator](https://arxiv.org/abs/2305.17484) · Heins & Schoellig · 2023

A mobile manipulator plans its motion while enforcing balance and contact constraints for ungrasped objects. The controller also considers friction uncertainty. Transport is evaluated by the object as well as the robot.

#### Choose timing as well as placement

[Motion Planning for Quadrupedal Locomotion: Coupled Planning, Terrain Mapping and Whole-Body Control](https://arxiv.org/abs/2003.05481) · Mastalli et al. · 2020

The planner couples body motion, step duration and foot placement on a terrain cost map. It uses a derivative-free search over difficult terrain choices. For restart, an original claim needs a fair comparison with existing joint planning.

#### Predict the response before compensating

[Learning Forward Looking Adaptation to Dynamic Payloads for Quadruped Locomotion via Physics-Informed Neural Networks](https://hcrlab.gitlab.io/project/flap/) · Youngquist & Zhang · ICRA 2026

FLAP predicts joint states with a physics-informed model and applies anticipatory torque corrections. Its physical demonstrations include a five-liter liquid payload. For water, compare the information an adapted controller uses with the minimum available at the deadline.

[Back to top](#start)

---

<!-- lang: zh-CN -->

<a id="zh"></a>

## 楼梯行走与载物配送的五组实验

[首页](../README.md#zh) · [机器人与楼梯](../model/README.md#zh) · [起身与接近楼梯](../standup/README.md#zh) · [登阶与停稳](../climb/README.md#zh)

**摘要**  我们用四足机器人 D1 的仿真模型研究楼梯配送中的五项任务。前三组实验分别考察行走速度、固定载荷的位置和篮中水瓶的留存。后两组研究在台阶上停下后如何重新起步，以及瓶内水仍在晃动时如何选择迈出的第一只脚。

| 前三项 PPO 更新总数 | 用于配对比较的登阶起点 | 按计划停步的全程试验 | 水体晃动试验的配对数 |
| --- | --- | --- | --- |
| 36,000 | 3,200 | 1,024 | 768 |

[01 研究背景](#zh-choose) · [02 实验方法](#zh-effort) · [03 提速](#zh-speed) · [04 固定偏载](#zh-balance) · [05 水瓶配送](#zh-basket-bottle) · [06 再起步](#zh-midway-recovery) · [07 瓶内水晃动](#zh-load-info-sufficiency) · [08 讨论](#zh-discussion) · [09 局限性](#zh-limitations) · [10 结论](#zh-conclusion) · [11 数据与代码](#zh-evidence) · [12 参考文献](#zh-comparison)

<a id="zh-choose"></a>

### 01 配送任务与实验设计

机器人上楼送水时，需要控制速度、适应负载，并在停步时保住水瓶。楼梯上遇到行人，还可能需要中途让行。我们以“登阶与停稳”中的 14 级楼梯为起点。在那组实验中，选定的 D1 控制器在 20 次试验中有 18 次登上第一段平台并停稳。

每组实验选取一个具体条件，按相应的任务目标计分。涉及载物时，首先要分清负载的哪一部分可以相对机身运动。

1. **箱子固定**  箱子与机身连成一体。改变安装位置，就能测试不同的偏载。
2. **固定载物篮**  载物篮固定在机背上，篮里的水瓶没有绑紧，可能滑动、倾倒或掉出篮子。
3. **瓶身固定**  瓶身固定在机背上，瓶内用可移动的质量块模拟水的晃动。

[回看“登阶与停稳”](../climb/README.md#zh) · [对照楼梯模型](../model/README.md#zh-stairs)

<a id="zh-effort"></a>

### 02 控制器与对照方法

前三组实验采用相同的助走方式。行走控制器让对角的两条腿配合迈步，随后由登阶策略接管。每次评估都把新策略作为候选组，把此前固定权重的登阶策略作为对照组。两组从相同的位置和朝向起步，每轮各测 20 次。

每轮训练采用近端策略优化算法（PPO），依据仿真中采集的运动数据更新权重。表中的配对试验另行评估。

| 分支 | 准备更新 | 登阶更新 | 用于配对比较的登阶起点 | 主要改动 |
| --- | --- | --- | --- | --- |
| 提速 | 8,000 | 4,000 | 800 | 助走节拍及登阶策略 |
| 固定偏载 | 6,000 | 6,000 | 1,200 | 估计偏载并修正关节目标 |
| 载物篮 | 6,000 | 6,000 | 1,200 | 起步、俯仰、制动和载物篮几何 |

三项试验合计更新 36,000 次，包含后来回退的训练块。每次训练在 512 个并行环境中各采样 24 步。3,200 个配对起点单独用于评估。载物篮实验共 1,200 对，只有最后 200 对采用调整后的几何模型。

最后两组分别使用已知地图的折返楼梯和瓶内液体模型，考察全程完成率和第一步是否可行。

<a id="zh-speed"></a>

### 03 实验一 · 速度与平台停稳

D1 在 12 米平地上助走时，有时会频繁点地。我们先比较两份行走策略下四条腿的有效步数，再固定助走策略，以 0.50 米/秒的速度指令测试登阶。

采用 W300 时，60 次试验中有 59 次四条腿都能反复迈出完整步幅，W850 则为 11 次。末轮登阶各测 20 次，候选组停稳 16 次，对照组 17 次。候选组登阶期间，94.36% 的物理仿真步中至少有一个电机触及力矩上限。

**登阶时的电机负荷** · [阅读全文](speed/README.md#zh)

[查看关键对照](speed/README.md#zh-motor) · [相关论文](speed/README.md#zh-papers) · [数据与方法](speed/README.md#zh-evidence)

<a id="zh-balance"></a>

### 04 实验二 · 六个位置的固定偏载

我们将一个 0.50 公斤的箱子固定在机身上，依次测试六个安装位置。每当支撑腿发生变化，网络利用过去 0.40 秒的机身和关节运动修正目标角。

汇总各轮评估，候选组在 1,200 个起点上成功 794 次，对照组成功 790 次。末轮 20 个起点上，两组分别成功 11 次和 13 次。改变载荷位置后，表现较好的组别也会变化。

**不同偏载位置的停稳表现** · [阅读全文](balance/README.md#zh)

[查看关键对照](balance/README.md#zh-effects) · [相关论文](balance/README.md#zh-papers) · [数据与方法](balance/README.md#zh-evidence)

<a id="zh-basket-bottle"></a>

### 05 实验三 · 固定载物篮中的水瓶

一个 0.30 公斤的水瓶放在固定于机背的篮子里，可以滑动和倾倒。只有 D1 在平台停稳、瓶子也在篮中静止下来，才算送达。

采用修订后的安装方式，候选组共测试 200 次。D1 停稳 106 次，其中 23 次瓶子还在篮中，最终有 7 次达到静止要求。对照组在相同的起点上送达了 12 次。

**制动时水瓶在篮内的稳定性** · [阅读全文](basket-bottle/README.md#zh)

[查看关键对照](basket-bottle/README.md#zh-funnel) · [相关论文](basket-bottle/README.md#zh-papers) · [数据与方法](basket-bottle/README.md#zh-evidence)

<a id="zh-midway-recovery"></a>

### 06 实验四 · 楼梯中途再起步

D1 从站姿出发，在已知布局的两段楼梯上按计划停步两次，并在平台转身 180°。我们先评估完整路线，再在另一组登阶过程中临时发出停步指令，把相近停姿的再起步方案互换。

物理步长为 5 毫秒时，1,024 条计划路线中完成了 954 条。在另一组 2.5 毫秒的互换测试中，256 组里有 51 组按原停姿成功起步。互换方案后，成功次数为零。

**停步后的再起步** · [阅读全文](midway-recovery/README.md#zh)

[临时叫停完整回放](midway-recovery/README.md#zh-cue) · [查看关键对照](midway-recovery/README.md#zh-exchange) · [相关论文](midway-recovery/README.md#zh-papers) · [数据与方法](midway-recovery/README.md#zh-evidence)

<a id="zh-load-info-sufficiency"></a>

### 07 实验五 · 瓶内水晃动时的迈步选择

把瓶身固定在 D1 背上后，水的两段运动历史可能在迈步瞬间产生难以区分的读数。我们把这样的历史两两配对，检查同一只脚能否在两种情况下都按时迈出。

在两种仿真步长下，768 对中有 329 对找不到共同可行的起步脚，而利用历史信息的控制器在两种状态下都成功。加入两项液体速度检查后，还剩 328 对。

**水体晃动时的起步脚选择** · [阅读全文](load-info-sufficiency/README.md#zh)

[查看关键对照](load-info-sufficiency/README.md#zh-bound) · [相关论文](load-info-sufficiency/README.md#zh-papers) · [数据与方法](load-info-sufficiency/README.md#zh-evidence)

<a id="zh-discussion"></a>

### 08 讨论

前三组实验分别追踪配送中断的原因。足端能否连续有效落地、偏载时能否支撑身体、刹车时能否留住水瓶，都需要单独测量。后两组说明了为什么还要记录停步过程。停下时的姿态和负载的运动都会影响下一步动作。

<a id="zh-limitations"></a>

### 09 局限性

所有结果均来自仿真。训练评估汇总了多个候选版本，采用新版载物篮安装方式的只有 200 个起点。两段楼梯的控制器从站姿出发并使用已知地图。液体实验固定了瓶身，也预先设定了观测误差。目前尚未在同一次试验中完成全部配送环节。

<a id="zh-conclusion"></a>

### 10 结论

计划路线提供了可重复的楼梯行走测试。就配送而言，主要损失出现在机器人能停稳、瓶子却没留在篮中的环节。下一步可以固定起点和控制器，直接比较不同的载物结构。

<a id="zh-evidence"></a>

### 11 数据与代码

[浏览论文清单](../README.md#zh-library) · [PPO 入门](../README.md#zh-loop) · [电机上限与力矩限幅](../model/README.md#zh-force)

<a id="zh-comparison"></a>

### 12 相关研究与参考文献

#### 12.1 文献中的实验

以下结果按各篇文献所用的机器人和实验条件列出，点击引文可查看原文。

- [提速 · Li 等](https://arxiv.org/pdf/2308.03273#page=6) · **实梯上行 1.1 米/秒**  首级高 18 厘米，其余各级高 13 厘米。D1 还需在多档指令下跟准速度、留出力矩余量并按要求停稳。
- [固定偏载 · Lan 等](https://www.mdpi.com/2313-7673/11/8/565) · **前后腿力矩差缩小约 93.4%**  论文在直跑中前移机身质心。D1 要验证的是，同一楼梯上偏载换到左侧或右侧时，能否在不知道位置的情况下维持稳定。
- [未固定水瓶 · LocoTouch](https://arxiv.org/html/2505.23175v1) · **驮着未绑紧的圆柱体走了 60 米**  LocoTouch 利用背部触觉。另据 PAMORT 表六重算，Go2 驮叠箱过台阶为 31/40，对照为 30/40。D1 还要求连续登完整段楼梯，刹停后瓶子也要稳住。
- [中途起步 · QLIMB](https://arxiv.org/pdf/2612.04860#page=7) · **已能在 20 厘米台阶上停步作业再走**  Ye 已分析前后脚分踩两级的站姿。QLIMB 在楼梯上按计划停步作业，15 次实机试验完成 12 次。D1 要验证临时叫停时提前选停姿有没有用。
- [液体晃动 · FLAP](https://hcrlab.gitlab.io/project/flap/static/pdf/FLAP_ICRA_2026.pdf#page=7) · **实机载水 5 升，室外行走 65.45 米**  预测有助于补偿动态载荷。D1 要弄清，什么时候只需记住稍早的指令，或先调整一下姿态，就能在几种情况下都用同一只脚起步。

<a id="zh-papers"></a>

#### 12.2 方法与延伸阅读

#### 同一策略下的步态切换

[Walk These Ways: Tuning Robot Control for Generalization with Multiplicity of Behavior](https://arxiv.org/abs/2212.03238) · Margolis & Agrawal · 2022

策略给步态、摆腿、姿态和速度都留了调节空间。楼梯等不同地形可以选用不同的动作组合。 节拍稳定的基础步态，是研究提速、偏载和运送的共同参照。

#### 托盘上未固定物体的稳定性

[Keep it Upright: Model Predictive Control for Nonprehensile Object Transportation with Obstacle Avoidance on a Mobile Manipulator](https://arxiv.org/abs/2305.17484) · Heins & Schoellig · 2023

移动机械臂运送未夹紧的物品时，把平衡条件、接触约束和摩擦不确定性一起纳入运动规划。 运送任务还要检查物品到达时的状态。

#### 落脚位置与时机

[Motion Planning for Quadrupedal Locomotion: Coupled Planning, Terrain Mapping and Whole-Body Control](https://arxiv.org/abs/2003.05481) · Mastalli 等 · 2020

该工作在同一张地形代价图上联合选择机身运动、步时和落脚点，用无导数搜索处理复杂地形带来的局部最优问题。 研究再起步，要与已有的联合规划方法做同预算对照。

#### 预测关节响应，提前补偿

[Learning Forward Looking Adaptation to Dynamic Payloads for Quadruped Locomotion via Physics-Informed Neural Networks](https://hcrlab.gitlab.io/project/flap/) · Youngquist & Zhang · ICRA 2026

FLAP 用融入物理约束的模型预测关节状态，提前调整力矩。实机演示包括携带 5 升液体的户外行走。 研究晃水，要分清自适应控制器实际用了什么信息，以及截止时刻前最少需要什么信息。

[返回页首](#start)
