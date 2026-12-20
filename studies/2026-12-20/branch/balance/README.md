<a id="start"></a>

# D1 · Off-centre loads

[English](#en) · [中文](#zh) · [Interactive HTML / 交互报告](index.html)

Download the folder and open `index.html` locally for the interactive version. GitHub displays the HTML source.
下载完整目录，在本地打开 `index.html` 即可使用交互版。GitHub 网页直接显示下方图文。

<a id="en"></a>

## Can D1 sense which side is heavier?

[Home](../../README.md#en) · [All studies](../README.md#en) · [Speed](../speed/README.md#en) · [Bottle in a basket](../basket-bottle/README.md#en) · [Restart](../midway-recovery/README.md#en) · [Water motion](../load-info-sufficiency/README.md#en)

Keep the mass fixed and change where it sits. Explore how the extra moment shifts with placement and see whether a correction learned from motion history helps D1 finish a flight.

<img src="final.jpg" alt="Fixed-load simulation · mass merged into body" width="570">

| Added mass | Placements | Final landings | Frozen landings |
| --- | --- | --- | --- |
| 0.50 kg | 6 | 11/20 | 13/20 |

[Off-centre mass](#en-why) · [Placement explorer](#en-moment) · [Learning from history](#en-learn) · [Paired trials](#en-recheck) · [Which side?](#en-effects) · [Papers](#en-papers) · [Data & code](#en-evidence)

<a id="en-why"></a>

### What changes when a rigid load moves to the right?

Carry a bag in your right hand and you can feel the pull even when standing still. The bag needs no moving parts to affect your balance. For D1, raising one foot also changes which legs can oppose that pull. The first experiment fixes the box to the body so we can study the effect of placement alone.

#### What changes

A 0.50 kg box sits 18 cm above the base origin. Its centre is 6 cm left or right and 8 cm forward, level with the origin or 8 cm behind.

#### What stays fixed

The box is 16 × 10 × 8 cm. Its mass and inertia are combined with the body. There is no sliding, tipping or fluid motion relative to the back.

> **Role in the project**
> Keep this as the simplest loaded control. If a policy fails here, loose cargo and internal water motion cannot explain that failure.

<a id="en-moment"></a>

### From a load position to a turning moment

Take x forward, y left and z up in the level base frame. Gravity pulls down. Multiplying the weight by the horizontal lever arm gives the extra moment around the body origin. Changing sides reverses roll. Moving the box forward changes pitch.

$$
\boldsymbol{\tau}=\mathbf r\times(0,0,-mg)
$$

$$
\tau_x=-mgy,\qquad\tau_y=mgx
$$

At the rear right, the magnitudes are 0.294 N·m in roll and 0.392 N·m in pitch. Predicting whether the next three feet can support that moment also requires the contact geometry, friction, body acceleration and joint limits. A static moment alone cannot tell us which foot to lift.

<a id="en-learn"></a>

### Can D1 feel the extra weight through its own joints?

A stance leg flexes differently under extra weight. The policy can look for this in the recent motion history. The simulator knows the true load and supplies training targets. At test time, the correction network only has the observations already available to the policy.

1. **Observe**  20 frames of 45 inputs cover 0.40 s. Average each group of five.
2. **Estimate**  Join four means and the newest frame. Encode 225 values into 64 features.
3. **Correct**  Join 10 estimator outputs to the features and predict a small adjustment for 12 joints.

Five supervised entries encode mass, two scaled horizontal first moments and two zero relative-motion terms. The preparation correction is bounded by 0.085 rad. Stair learning reuses the encoder but starts its action output at zero. A separate ±0.06 rad correction is blended into the inherited climb.

#### How the course was chosen

With the update 6,000 approach and a frozen climb, D1 stopped successfully in 12 of 20 trials at 15 cm but only one of 20 at 5 cm. Eighteen starts on the shorter steps ended in body contact. The controller had learned a particular flight. Lowering a step changed the timing of each contact.

The stair study spent another 6,000 PPO updates in 512 parallel environments, 24 steps per rollout. Nominal approach and flight commands were 0.50 and 0.35 m/s.

<a id="en-recheck"></a>

### Which starts did the correction change?

Both runs start with the same yaw and sideways offset. Each point counts successful landings in 20 attempts on 15 cm steps. The horizontal axis follows the cumulative training budget. Each group of 20 uses fresh starts.

**Final 20 matched starts**

| Both passed | Candidate only | Frozen only | Neither |
| --- | --- | --- | --- |
| 7 | 4 | 6 | 3 |

#### What the totals hide

Over 1,200 matched starts the candidates passed 794 times and the control 790. Only the candidate passed in 269 pairs. Only the control passed in 265. An apparent gain on one set of starts can disappear on the next. The candidate changes throughout training, so these totals cannot estimate the success rate of one deployed policy.

<a id="en-effects"></a>

### Does an encouraging batch survive another comparison?

▶ [Seed 811180. The final candidate fell before clearing a riser. The matched control reached the landing.](final.mp4)

The review at 11,600 finished 19/20 against 11/20, yet its peak joint speed was 28.38 rad/s. At 12,000, 18 transferred stably and 11 finished against 13 for the control. The final candidate reached 29.39 rad/s. Its median successful ascent speed of 1.032 m/s was nearly triple the 0.35 m/s command.

| Box centre | Starts | Candidate stops | Frozen stops | Difference |
| --- | --- | --- | --- | --- |
| Middle left | 240 | 172 | 178 | -6 |
| Middle right | 240 | 147 | 136 | +11 |
| Front left | 180 | 139 | 135 | +4 |
| Front right | 180 | 125 | 119 | +6 |
| Rear left | 180 | 117 | 115 | +2 |
| Rear right | 180 | 94 | 107 | -13 |

The middle-right count improved by 11, while rear right lost 13. Each review cycles through six placements for 20 trials, so each middle position appears four times and each corner three times. These are reconstructed positions from the evaluation order. Both controllers ran from the same start for each test. Different box positions used different starts.

> **Test before adding mass**
> Repeat each initial pose at all six positions. Hold out an offset and a turn direction. Compare frozen control, a policy told the true offset and the history estimator. If the true offset helps and history fails, estimation becomes a concrete bottleneck.

<a id="en-papers"></a>

### What to read and what to compare

#### Using recent motion to adapt

[RMA: Rapid Motor Adaptation for Legged Robots](https://arxiv.org/abs/2107.04034) · Kumar et al. · 2021

A base policy works with a learned adaptation module. The module summarizes recent experience so the policy can respond to changes in payload and terrain. Compare the effect of adding recent history while keeping the original gait fixed.

#### How to correct an existing gait under load

[MULE: Multi-terrain and Unknown Load Adaptation for Effective Quadrupedal Locomotion](https://arxiv.org/abs/2505.00488) · Kurva & Kolathaya · 2025

A nominal walking controller is combined with a learned correction. The Go1 experiments include stairs, varying loads and tracking of commanded height and velocity. A useful control for D1 would keep total mass fixed and mirror the lever arm.

#### Which stances can the motors actually hold?

[Feasible Region: an Actuation-Aware Extension of the Support Region](https://arxiv.org/abs/1903.07999) · Orsolino et al. · 2019

A projected center of mass can sit inside a support polygon even when the required joint torques are infeasible. The paper adds actuation constraints to the support region. A three-foot test for D1 must also check joint feasibility. This pilot measured outcomes without solving that problem online.

#### When the load itself moves

[Beyond Robustness: Learning Unknown Dynamic Load Adaptation for Quadruped Locomotion on Rough Terrain](https://arxiv.org/abs/2507.07825) · Chang et al. · 2025

The authors model classes of load dynamics, infer movement indirectly and train a controller to stabilize the robot and the load on rough terrain. Compare a fixed mass with moving cargo under the same outer geometry before attributing a gain to dynamic adaptation.

These are reading recommendations. Each link opens the original publication, preprint or author page. All D1 scores come from this project’s simulations.

<a id="en-evidence"></a>

### Check the result against the recorded trials

The review file lists 87 saved checks across approach and ascent, including a SHA‑256 identifier for each candidate. The paired file has 1,200 rows, one per matched stair start. Read across a row to compare the candidate and control. A 1 in the success column means the complete test passed.

[Matched starts](paired.csv) · [All reviews](reviews.csv)

#### Where the method lives

[Inertia and load placement](method/loads.py) · [History estimator](../shared/learning.py) · [Stair correction](method/ascent.py)

These source excerpts depend on the original Isaac Lab project. The report and its plots run offline. No hardware trial is included.

Simulation evidence only. Hardware qualification remains open. · [Top](#start)

---

<!-- lang: zh-CN -->

<a id="zh"></a>

## 哪边更重，D1 能感觉到吗？

[首页](../../README.md#zh) · [分支总览](../README.md#zh) · [提速](../speed/README.md#zh) · [篮中的水瓶](../basket-bottle/README.md#zh) · [中途再起步](../midway-recovery/README.md#zh) · [液体晃动](../load-info-sufficiency/README.md#zh)

把同一个箱子换到机背的六个位置，看看力矩怎样变化，再检验根据运动历史修正动作，能不能让 D1 更稳地爬完一段楼梯。

| 附加载荷 | 摆放位置 | 最后一轮登顶后停稳 | 固定权重的对照组停稳 |
| --- | --- | --- | --- |
| 0.50 kg | 6 | 11/20 | 13/20 |

[负载为何偏心](#zh-why) · [位置与力矩](#zh-moment) · [从运动历史估计负载](#zh-learn) · [逐轮对照](#zh-recheck) · [左右差异](#zh-effects) · [延伸阅读](#zh-papers) · [数据与代码](#zh-evidence)

<a id="zh-why"></a>

### 同一件货物，往右挪一点会怎样？

右手提着包，站着不动也会觉得身子往右偏。D1 抬脚时，能抵住这股力的支撑腿还会改变。先把箱子牢牢固定在机身上，便能单独考察货物摆放位置的影响。

#### 改变什么

箱子重 0.50 千克，中心高出机身坐标原点 18 厘米。沿左右各偏 6 厘米，前后取前移 8 厘米、居中、后移 8 厘米三档。

#### 固定什么

箱体尺寸为 16 × 10 × 8 厘米。仿真将其质量和惯量并入机身，货物不会相对机背滑动、倾倒，内部也没有液体晃动。

> **研究定位**
> 保留它作为最简单的带载对照。若固定箱子时就会失败，原因便不能归咎于货物滑动或瓶内晃水。

<a id="zh-moment"></a>

### 怎样从摆放位置算出翻转力矩？

机身水平时，取前方为 x 正向，左侧为 y 正向，上方为 z 正向。重力乘以水平力臂，就得到货物绕机身原点产生的附加力矩。左右换边会改变横滚力矩的方向，前后移动则会改变俯仰力矩。

$$
\boldsymbol{\tau}=\mathbf r\times(0,0,-mg)
$$

$$
\tau_x=-mgy,\qquad\tau_y=mgx
$$

放在右后方时，横滚和俯仰力矩的大小分别约为 0.294 和 0.392 牛·米。下一步能否靠三只脚撑住，还得看落脚位置、摩擦、机身加速度和关节能力。只算静力矩，无法判断该先抬哪只脚。

<a id="zh-learn"></a>

### D1 能从自身动作中察觉偏载吗？

支撑腿多承一点重量，关节的响应就可能不同。训练时，仿真器知道负载真值，可用来监督估计器。测试时，修正网络只能从原策略已有的观测中寻找这些线索。

1. **观测**  每帧 45 个量，连续 20 帧覆盖 0.40 秒，每 5 帧取一次均值。
2. **估计**  四组均值加上最新一帧，共 225 个输入，编码为 64 个特征。
3. **修正**  再拼入估计器的 10 个输出，为 12 个关节分别给出小幅修正。

参与监督的前五个输出分别对应质量、两个经缩放的水平质量一阶矩，以及两个恒为零的相对运动量。准备阶段的关节修正上限为 0.085 弧度。登阶阶段沿用编码器，动作输出从零开始，每个关节的修正幅度不超过 0.06 弧度，再按交接进度混入原登阶动作。

#### 为什么从 15 厘米台阶开始

采用第 6,000 次的助走权重，固定登阶策略后，15 厘米台阶有 12/20 次停稳，5 厘米台阶却只有 1/20，后者有 18 次因机身或腿部接触而终止。原策略适应了特定楼梯，降低台阶也会改变触地时机。

随后用 512 个并行环境继续训练登阶，共更新 6,000 次，每轮采样 24 步。助走和登阶指令分别为 0.50、0.35 米/秒。

<a id="zh-recheck"></a>

### 哪些起点因修正而改变了结果？

同一对试验的初始偏航角和横向偏移相同。横轴为累计训练次数，每轮另取 20 个起点。纵轴记录 15 厘米台阶上登上平台并停稳的次数。

**末轮 20 个配对起点**

| 均通过 | 仅候选通过 | 仅对照通过 | 均未通过 |
| --- | --- | --- | --- |
| 7 | 4 | 6 | 3 |

#### 为什么不能只看总数

1,200 对试验中，候选策略通过 794 次，冻结对照通过 790 次。细看有 269 对仅候选通过，另有 265 对仅对照通过。不同起点上的得失会相互抵消。候选权重也在变，这些总数不能当作某一套策略的成功率。

<a id="zh-effects"></a>

### 某一轮表现好，换一批起点还能保持吗？

▶ [种子 811180。末轮候选策略还没登上一级就跌倒了，同一起点下对照组顺利登顶。](final.mp4)

第 11,600 次评估，候选策略以 19/20 领先对照的 11/20，但关节转速已达 28.38 弧度/秒。到第 12,000 次，候选有 18 次平稳交接，最终只完成 11 次，对照完成 13 次。候选峰值升至 29.39 弧度/秒，成功登阶速度中位数为 1.032 米/秒，接近指令值的三倍。

| 货物位置 | 起点数 | 候选策略在平台停稳 | 对照停稳 | 相差 |
| --- | --- | --- | --- | --- |
| 居中偏左 | 240 | 172 | 178 | -6 |
| 居中偏右 | 240 | 147 | 136 | +11 |
| 左前 | 180 | 139 | 135 | +4 |
| 右前 | 180 | 125 | 119 | +6 |
| 左后 | 180 | 117 | 115 | +2 |
| 右后 | 180 | 94 | 107 | -13 |

居中偏右多完成 11 次，右后方反而少了 13 次。每轮 20 个起点依次轮换六个位置，中间两处各出现 4 次，四角各 3 次。表中位置按评估顺序还原。两套策略在同一起点上配对，各个摆放位置用的起点则不同。

> **加重前先做什么**
> 让同一个起点遍历六个位置，另留未训练过的偏移量和转弯方向。对照三组结果：冻结策略、直接告知负载位置、仅靠历史估计。若知道真值能改善表现，而估计组仍失败，就有依据把问题定位到估计环节。

<a id="zh-papers"></a>

### 相关论文解决了什么

#### 从最近的动作判断环境变化

[RMA: Rapid Motor Adaptation for Legged Robots](https://arxiv.org/abs/2107.04034) · Kumar 等 · 2021

RMA 用适应模块提取近期运动中的信息，让基础策略随负载和地面条件的变化调整动作。 保持原步态不变，单独检验加入历史观测有没有帮助。

#### 负重后怎样修正原有步态

[MULE: Multi-terrain and Unknown Load Adaptation for Effective Quadrupedal Locomotion](https://arxiv.org/abs/2505.00488) · Kurva & Kolathaya · 2025

MULE 在原步行控制器上叠加学习得到的修正量。Go1 的实验涵盖楼梯和载荷变化，也考察机身高度、速度能否跟随指令。 可在总质量不变的前提下左右对调力臂，专门检验 D1 能否辨别偏载方向。

#### 电机能撑住哪些姿态

[Feasible Region: an Actuation-Aware Extension of the Support Region](https://arxiv.org/abs/1903.07999) · Orsolino 等 · 2019

质心投影落在支撑多边形内，关节仍可能出不了足够的力。论文把力矩约束也算进去，缩小了真正能维持的支撑范围。 判断三脚支撑时还需检查各关节能否出力。本轮记录了试验结果，尚未在线求解支撑可行域。

#### 负载在动，机器人怎样适应

[Beyond Robustness: Learning Unknown Dynamic Load Adaptation for Quadruped Locomotion on Rough Terrain](https://arxiv.org/abs/2507.07825) · Chang 等 · 2025

研究者用不同的动力学特征描述负载，从机器人自身的运动间接推断负载变化，训练策略在崎岖地面上同时稳定机器人和载荷。 先保持外形和总质量一致，再比较固定与活动载荷，才能判断收益是否来自对动态变化的适应。

链接指向原文、预印本或作者项目页。文中的 D1 成绩均来自本项目仿真。

<a id="zh-evidence"></a>

### 从汇总数字查到每次试验

评估表汇集助走和登阶两阶段的 87 轮记录，列出候选权重的 SHA‑256 校验值。配对表共 1,200 行，每行对应一个登阶起点，左右两组字段可直接比较。成功列为 1 表示完成整项任务。

[逐次配对记录](paired.csv) · [历轮评估](reviews.csv)

#### 关键实现

[质量、惯量与偏置](method/loads.py) · [历史估计器](../shared/learning.py) · [登阶修正](method/ascent.py)

代码依赖原 Isaac Lab 工程。图表可在本地离线查看，所有成绩均来自仿真。

以上均为仿真证据，实机验证尚未完成。 · [返回顶部](#start)
