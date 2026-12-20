<a id="start"></a>

# D1 · Research directions

[English](#en) · [中文](#zh) · [Interactive HTML / 交互报告](index.html)

Download the folder and open `index.html` locally for the interactive version. GitHub displays the HTML source.
下载完整目录，在本地打开 `index.html` 即可使用交互版。GitHub 网页直接显示下方图文。

<a id="en"></a>

## Where should the next experiment go?

[Home](../README.md#en) · [Robot & stairs](../model/README.md#en) · [Stand & Approach](../standup/README.md#en) · [Climb & Stop](../climb/README.md#en)

Five studies grew from one stair controller. Compare their aims, the tests already run and the evidence that could change each recommendation.

<img src="midway-recovery/route.jpg" alt="D1 on the switchback course" width="570">

| PPO updates · first three studies | Paired stair starts | Scheduled route validations | Water-motion pairs |
| --- | --- | --- | --- |
| 36,000 | 3,200 | 1,024 | 768 |

[Which study?](#en-choose) · [Effort & controls](#en-effort) · [Speed](#en-speed) · [Fixed load](#en-balance) · [Basket and bottle](#en-basket-bottle) · [Restart](#en-midway-recovery) · [Water motion](#en-load-info-sufficiency) · [Papers](#en-papers) · [Data & code](#en-evidence)

<a id="en-choose"></a>

### Five tests of what happens after D1 learns to climb

In Climb & Stop, the selected controller brought D1 to a stop on the first landing in 18 of 20 trials. Now change one part of the task. Ask it to move faster, load one side of the body, carry an object that can leave the robot, stop halfway, or choose the next foot while water moves inside a bottle. Each question has a different definition of success.

| Open a study | What counts | Current evidence | Recommendation |
| --- | --- | --- | --- |
| [Speed](speed/README.md#en) | Controlled landing and motor limits | 16 vs 17 stops /20 | Hold speed increase |
| [Fixed load](balance/README.md#en) | Matched payload placement | 11 vs 13 stops /20 | Keep as a control |
| [Bottle in a basket](basket-bottle/README.md#en) | Robot and bottle both settle | 7 vs 12 /200 | Revise the carrier |
| [Mid-flight restart](midway-recovery/README.md#en) | Two stops and both flights | 954/1,024 scheduled | Keep the benchmark |
| [Water in a fixed bottle](load-info-sufficiency/README.md#en) | Conflicts with measured solutions | 329/768 pairs | Test assumptions first |

For the first three rows the candidate comes first and frozen control second. A high count in the water study means more decision conflicts. The recovery count measures completed routes.

#### Three loads that look similar on video

1. **A fixed box**  Changing the position of a rigid box shifts the load. The box moves with D1.
2. **A fixed basket**  The basket stays on D1’s back. A loose bottle can slide, tip or fall out.
3. **A fixed bottle**  The bottle stays fixed to D1’s back. The simulated liquid mass moves inside it.

[Revisit Climb & Stop](../climb/README.md#en) · [Compare the stairs](../model/README.md#en-stairs)

<a id="en-effort"></a>

### Which parts of the controller changed?

The first three studies use the same D1 lineage. The approach combines assisted diagonal stepping with a walking actor. A separate stair actor takes over while D1 is moving. For a paired stair review, the preparation controller and starting offsets are shared. The frozen arm leaves the new stair change out. Each review uses 20 matched starts.

| Study | Approach PPO | Stair PPO | Matched starts | What changed |
| --- | --- | --- | --- | --- |
| Speed | 8,000 | 4,000 | 800 | Gait and stair policy |
| Fixed load | 6,000 | 6,000 | 1,200 | Infer load and correct joints |
| Basket | 6,000 | 6,000 | 1,200 | Entry, pitch, braking and basket geometry |

Together these pilots used 36,000 PPO updates, including blocks later rejected. A training rollout collected 24 actions in each of 512 parallel environments. The 3,200 paired starts were evaluation, separate from those training rollouts. Of the basket study’s 1,200 starts, only the last 200 used the revised geometry.

#### Recovery used a different method

A feedback library was fitted for a mapped staircase. Separate checks restore interrupted ascents and compare launch plans.

#### Water used a decision test

Two histories receive the same recent command. A mechanical bound and actual replays test whether one foot works for both.

<a id="en-speed"></a>

### Can the robot speed up without losing control?

**Hold the speed increase** · [Full report](speed/README.md#en)

The original actor could move through repeated taps. Pairing diagonal legs restored more balanced strides. At W300, 59 of 60 starts achieved repeated strides on every leg, against 11 at W850.

The final stair candidate reached 1.126 m/s on the median successful climb. In the climbing phase, at least one joint clipped torque on 94.36% of physics ticks.

#### What we learned

Fast forward motion can be the consequence of a poorly controlled lunge. A command sweep needs a measured speed response and reliable braking. All 40 candidate stair batches exceeded the joint-speed criterion.

> **What would change this decision?**
> Repeat speed bins on unseen starts at 5 ms and 2.5 ms. Require faster motion with equally reliable stops, comparable slip and bounded sustained clipping.

[Inspect the comparison](speed/README.md#en-motor) · [Related papers](speed/README.md#en-papers) · [Data and methods](speed/README.md#en-evidence)

<a id="en-balance"></a>

### Does load estimation help before a foot leaves the stair?

**Keep as a reference** · [Full report](balance/README.md#en)

A half-kilogram payload occupies six mirrored positions. A network reads 0.40 s of motion history and adjusts the inherited joint targets.

The candidates completed 794 of 1,200 matched starts against 790 for frozen control. Some placements gained while others lost.

#### What we learned

The study has not established a repeatable advantage for this estimator. The fixed mass still gives a necessary comparison for any experiment about cargo movement.

> **What would change this decision?**
> Repeat each pose at all six positions. If a policy with the true offset succeeds while estimation fails, improve inference before expanding the mass range.

[Inspect the comparison](balance/README.md#en-effects) · [Related papers](balance/README.md#en-papers) · [Data and methods](balance/README.md#en-evidence)

<a id="en-basket-bottle"></a>

### Can an unstrapped bottle arrive with the robot?

**Revise the carrier first** · [Full report](basket-bottle/README.md#en)

D1 carries one 0.30 kg bottle in a fixed basket. The revised trials tested a higher mount, rear-foot progress, pitch compensation and braking.

Among 106 controlled stops, 23 still had the bottle and seven met the settling rule. The control delivered 12 bottles on the same 200 starts.

#### What we learned

Taller sides improved retention from 9 to 39 of 40 without learning. The frozen controller also benefited. Any policy claim must first separate mechanical retention from braking control.

> **What would change this decision?**
> Measure the real carrier. If training reduces relative bottle speed and improves deliveries on matched unseen starts at the same rim height, try a heavier single bottle.

[Inspect the comparison](basket-bottle/README.md#en-funnel) · [Related papers](basket-bottle/README.md#en-papers) · [Data and methods](basket-bottle/README.md#en-evidence)

<a id="en-midway-recovery"></a>

### Can posture at the stop determine the next step?

**Retain the two-flight benchmark** · [Full report](midway-recovery/README.md#en)

A mapped two-flight route includes two prescribed holds and a 180° landing turn. A second study restores interrupted ascents and exchanges restart plans across similar poses.

At 5 ms, 954 of 1,024 scheduled routes passed. In the separate exchange test at 2.5 ms, plans matched to the actual stop passed 51/256 times. Swapped plans passed none.

#### What we learned

The launch can depend on the stopped pose, but selecting the stop jointly with the launch did not reliably beat a fixed stop with an equal search budget.

> **What would change this decision?**
> Run random interruptions against a strong restart-only planner, retain controller history and compare both turn directions at fixed deadlines.

[Inspect the comparison](midway-recovery/README.md#en-exchange) · [Related papers](midway-recovery/README.md#en-papers) · [Data and methods](midway-recovery/README.md#en-evidence)

<a id="en-load-info-sufficiency"></a>

### When does a common first step cease to exist?

**Retain under explicit assumptions** · [Full report](load-info-sufficiency/README.md#en)

Two histories can produce the same possible readings. With a fixed bottle and tight release limits, a mechanical bound can rule out every shared foot.

At both physics steps, 329 of 768 pairs showed this conflict while the informed action succeeded for both histories. Adding two liquid-velocity checks left 328.

#### What we learned

The result disappears on these samples when the observation errors shrink by 25%. An 80 ms preparation can also restore a fixed-foot solution in many replays. The useful research question is when preparation time and memory are insufficient.

> **What would change this decision?**
> Measure the real error bounds and the cost of a delayed step. If the robot can always prepare in time, this task offers little practical reason to sense water directly.

[Inspect the comparison](load-info-sufficiency/README.md#en-bound) · [Related papers](load-info-sufficiency/README.md#en-papers) · [Data and methods](load-info-sufficiency/README.md#en-evidence)

<a id="en-papers"></a>

### What to read and what to compare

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

These are reading recommendations. Each link opens the original publication, preprint or author page. All D1 scores come from this project’s simulations.

<a id="en-evidence"></a>

### How to use this comparison

Start with a single question. Open its full article for the definitions, a replay, the measured comparison and proposed next test. Every branch includes its own methods and selected CSV records. The full reading list groups related work by problem.

[Browse the reading list](../README.md#en-library) · [PPO for newcomers](../README.md#en-loop) · [How to read motor limits](../model/README.md#en-force)

All results are simulated. The recommendations concern research priorities and are separate from hardware qualification. No physical deployment is authorized by these tests.

Simulation evidence only. Hardware qualification remains open. · [Top](#start)

---

<!-- lang: zh-CN -->

<a id="zh"></a>

## 下一轮实验，最值得先做什么？

[首页](../README.md#zh) · [机器人与楼梯](../model/README.md#zh) · [起身与接近楼梯](../standup/README.md#zh) · [登阶与停稳](../climb/README.md#zh)

学会登阶之后，D1 还要应对提速、偏载、运送水瓶和途中停车。这里把五组实验的起点、对照和结果放在一起，看哪些改动真的起了作用，哪些还需要换个办法再试。

| 前三项 PPO 更新总数 | 用于配对比较的登阶起点 | 按计划停步的全程试验 | 水体晃动试验的配对数 |
| --- | --- | --- | --- |
| 36,000 | 3,200 | 1,024 | 768 |

[如何选读](#zh-choose) · [投入与对照](#zh-effort) · [提速](#zh-speed) · [固定偏载](#zh-balance) · [载物篮与水瓶](#zh-basket-bottle) · [中途再起步](#zh-midway-recovery) · [瓶内晃水](#zh-load-info-sufficiency) · [延伸阅读](#zh-papers) · [数据与代码](#zh-evidence)

<a id="zh-choose"></a>

### 学会登阶之后，还有哪五个问题？

在“登阶与停稳”实验中，D1 使用选定策略从 20 个起点出发，有 18 次登上中间平台并停稳。接下来，分别试试提速、偏载、运送未捆绑的物品、中途停车，以及背着会晃动的水重新迈步。问题一变，成功的含义也跟着变。

| 查看分支 | 怎样计数 | 关键证据 | 建议 |
| --- | --- | --- | --- |
| [提速](speed/README.md#zh) | 停稳与电机负担 | 末轮停稳 16 比 17，共 20 对 | 暂缓提速 |
| [固定偏载](balance/README.md#zh) | 相同载荷位置配对 | 末轮停稳 11 比 13，共 20 对 | 保留作对照 |
| [篮中的水瓶](basket-bottle/README.md#zh) | 机器人与水瓶都停稳 | 送达 7 比 12，共 200 对 | 先改载物篮 |
| [中途再起步](midway-recovery/README.md#zh) | 两次停步后完成两个梯段 | 按计划停步 954/1,024 | 保留全程基准 |
| [瓶内晃水](load-info-sufficiency/README.md#zh) | 无共同选脚且分别可行 | 329/768 对 | 优先检验前提 |

前三行按候选、冻结对照的顺序列出。水瓶晃动一行统计选脚冲突，数值越大表示冲突越多。中途再起步一行统计全程成功。

#### 录像里的三种载荷有何区别

1. **箱子固定**  箱子与机身连成一体。改变安装位置，就能测试不同的偏载。
2. **固定载物篮**  载物篮固定在机背上，篮里的水瓶没有绑紧，可能滑动、倾倒或掉出篮子。
3. **瓶身固定**  瓶身固定在机背上，瓶内用可移动的质量块模拟水的晃动。

[回看“登阶与停稳”](../climb/README.md#zh) · [对照楼梯模型](../model/README.md#zh-stairs)

<a id="zh-effort"></a>

### 实验中哪些部分发生了变化？

前三个分支沿用同一套 D1 基础控制器。助走阶段由对角步态辅助行走策略，登阶策略在运动中接管。每轮登阶评估用 20 个配对起点，共用相同的准备策略与初始偏移。冻结对照保留原登阶控制方式，便于单独查看新改动的效果。

| 分支 | 准备更新 | 登阶更新 | 用于配对比较的登阶起点 | 主要改动 |
| --- | --- | --- | --- | --- |
| 提速 | 8,000 | 4,000 | 800 | 助走节拍及登阶策略 |
| 固定偏载 | 6,000 | 6,000 | 1,200 | 估计偏载并修正关节目标 |
| 载物篮 | 6,000 | 6,000 | 1,200 | 起步、俯仰、制动和载物篮几何 |

三项试验合计更新 36,000 次，包含后来回退的训练块。每次训练在 512 个并行环境中各采样 24 步。3,200 个配对起点单独用于评估。载物篮实验共 1,200 对，只有最后 200 对采用调整后的几何模型。

#### 中途再起步采用参数搜索

用参数搜索拟合已知楼梯上的反馈步态库，另从中断时刻恢复状态，对照不同起步方案。

#### 瓶内晃水考察决策条件

让两段运动历史收到相同的近期指令，再用力学下界和实际回放判断能否统一选脚。

<a id="zh-speed"></a>

### 速度提高以后，还能按指令停车吗？

**暂缓提速** · [阅读全文](speed/README.md#zh)

原策略会靠反复点地前进。加入对角步态后，W300 在 60 次中有 59 次做到四条腿都能连续迈步，而 W850 只有 11 次。

末轮成功登阶的速度中位数达 1.126 米/秒。登阶期间，94.36% 的物理步都至少有一个关节出现力矩限幅。

#### 这说明什么

前进很快也可能是控制不住地前冲。要证明提速有效，实测速度应随指令变化，并且能可靠减速。40 轮候选登阶评估全都出现过关节超速。

> **什么结果会改变判断？**
> 在新起点和两种物理步长下分档调速。若提速后仍能同样可靠地停稳，打滑没有恶化，连续限幅也在允许范围内，再提高上限。

[查看关键对照](speed/README.md#zh-motor) · [相关论文](speed/README.md#zh-papers) · [数据与方法](speed/README.md#zh-evidence)

<a id="zh-balance"></a>

### 抬脚前估计偏载，能否减少失衡？

**保留作对照** · [阅读全文](balance/README.md#zh)

半千克重物固定在左右镜像的六个位置。网络读取最近 0.40 秒的运动记录，修正基础策略给出的关节目标。

1,200 对起点中，候选完成 794 次，对照 790 次。不同摆放位置上的得失相互抵消。

#### 这说明什么

这种估计方法的优势还不能稳定复现。研究货物运动时，固定偏载仍是重要的参照条件。

> **什么结果会改变判断？**
> 同一个起点遍历六个位置。若直接告知偏移量能成功，靠估计却做不到，就先改进估计器，再增加负载。

[查看关键对照](balance/README.md#zh-effects) · [相关论文](balance/README.md#zh-papers) · [数据与方法](balance/README.md#zh-evidence)

<a id="zh-basket-bottle"></a>

### 机器人到了，没绑带的瓶子还在吗？

**先核实载物篮设计** · [阅读全文](basket-bottle/README.md#zh)

D1 背着一只固定的载物篮，里面放一瓶 0.30 千克的水。调整安装高度后，又试了后脚跟进奖励、俯仰补偿和制动训练。

106 次停稳中，23 次瓶子还在，只有 7 次符合静置要求。相同的 200 个起点上，对照组送达 12 次。

#### 这说明什么

单把篮沿加高，40 次中未掉瓶的次数就从 9 增至 39。对照组也有改善。要论证策略的作用，得先区分载物篮挡住瓶子的效果与制动控制的效果。

> **什么结果会改变判断？**
> 实测载物篮尺寸，保持篮沿高度一致，用未见过的配对起点复测。若能减小瓶子的相对速度并提高送达率，再增加单瓶重量。

[查看关键对照](basket-bottle/README.md#zh-funnel) · [相关论文](basket-bottle/README.md#zh-papers) · [数据与方法](basket-bottle/README.md#zh-evidence)

<a id="zh-midway-recovery"></a>

### 停在哪个姿态，会改变下一步吗？

**保留双梯段全程基准** · [阅读全文](midway-recovery/README.md#zh)

已知路线包含两次预定停步和一次平台折返。另一组试验从中断状态开始，让相近的停姿互换起步方案。

物理步长为 5 毫秒时，1,024 次预定停步试验有 954 次完成全程。另做互换试验，在 2.5 毫秒步长下，原配动作通过 51/256，互换后为 0。

#### 这说明什么

起步动作确实可能依赖停姿。可在相同搜索预算下，提前联合选择停姿和起步动作，还没能稳定胜过固定停姿后再规划。

> **什么结果会改变判断？**
> 保留控制器历史，随机发出停车指令。在相同时限和两个折返方向上，与只在停车后做强力重规划的方法比较。

[查看关键对照](midway-recovery/README.md#zh-exchange) · [相关论文](midway-recovery/README.md#zh-papers) · [数据与方法](midway-recovery/README.md#zh-evidence)

<a id="zh-load-info-sufficiency"></a>

### 什么情况下，找不到通用的第一步？

**保留，但须验证前提** · [阅读全文](load-info-sufficiency/README.md#zh)

瓶身固定，瓶内水的运动方向不同，机身读数却可能相同。若严格限制卸载动作，有时可以从力学上逐一排除四只脚的共同选择。

两种物理步长下，共 329/768 对出现这一冲突，且掌握额外信息后两次都能成功。再加两项液体速度检验，剩 328 对。

#### 这说明什么

把观测误差范围缩小四分之一，这批样本中的歧义就消失了。先用 80 毫秒调整姿态，也能在许多试次中统一抬脚。值得追问的是，什么时候连准备时间和短时记忆都不够用？

> **什么结果会改变判断？**
> 实测误差范围，再量化延迟迈步的代价。若总能及时做好准备，直接测量液体状态的实际收益就很有限。

[查看关键对照](load-info-sufficiency/README.md#zh-bound) · [相关论文](load-info-sufficiency/README.md#zh-papers) · [数据与方法](load-info-sufficiency/README.md#zh-evidence)

<a id="zh-papers"></a>

### 相关论文解决了什么

#### 同一套策略能否切换步态

[Walk These Ways: Tuning Robot Control for Generalization with Multiplicity of Behavior](https://arxiv.org/abs/2212.03238) · Margolis & Agrawal · 2022

策略给步态、摆腿、姿态和速度都留了调节空间。楼梯等不同地形可以选用不同的动作组合。 节拍稳定的基础步态，是研究提速、偏载和运送的共同参照。

#### 不夹不绑，怎样稳住托盘上的物体

[Keep it Upright: Model Predictive Control for Nonprehensile Object Transportation with Obstacle Avoidance on a Mobile Manipulator](https://arxiv.org/abs/2305.17484) · Heins & Schoellig · 2023

移动机械臂运送未夹紧的物品时，把平衡条件、接触约束和摩擦不确定性一起纳入运动规划。 运送任务还要检查物品到达时的状态。

#### 迈到哪里，还要看何时迈

[Motion Planning for Quadrupedal Locomotion: Coupled Planning, Terrain Mapping and Whole-Body Control](https://arxiv.org/abs/2003.05481) · Mastalli 等 · 2020

该工作在同一张地形代价图上联合选择机身运动、步时和落脚点，用无导数搜索处理复杂地形带来的局部最优问题。 研究再起步，要与已有的联合规划方法做同预算对照。

#### 预测关节响应，提前补偿

[Learning Forward Looking Adaptation to Dynamic Payloads for Quadruped Locomotion via Physics-Informed Neural Networks](https://hcrlab.gitlab.io/project/flap/) · Youngquist & Zhang · ICRA 2026

FLAP 用融入物理约束的模型预测关节状态，提前调整力矩。实机演示包括携带 5 升液体的户外行走。 研究晃水，要分清自适应控制器实际用了什么信息，以及截止时刻前最少需要什么信息。

链接指向原文、预印本或作者项目页。文中的 D1 成绩均来自本项目仿真。

<a id="zh-evidence"></a>

### 如何使用这些结果

选一个关心的问题，打开对应分支，依次查看判据、回放、实测对照与下一步实验。每个分支都附有实现代码和精选 CSV 记录。总阅读清单按问题归类，方便从实验追到相关论文。

[浏览论文清单](../README.md#zh-library) · [PPO 入门](../README.md#zh-loop) · [电机限幅怎么读](../model/README.md#zh-force)

所有数据均来自仿真。这里的建议只讨论研究取舍，尚未完成实机验证。

以上均为仿真证据，实机验证尚未完成。 · [返回顶部](#start)
