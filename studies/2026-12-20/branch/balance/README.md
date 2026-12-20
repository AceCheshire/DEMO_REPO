<a id="start"></a>

# D1 · Off-centre loads

[English](#en) · [中文](#zh) · [Interactive HTML / 交互报告](index.html)

Download the folder and open `index.html` locally for the interactive version. GitHub displays the HTML source.
下载完整目录，在本地打开 `index.html` 即可使用交互版。GitHub 网页直接显示下方图文。

<a id="en"></a>

## Stair ascent with an off-centre load

[Home](../../README.md#en) · [All studies](../README.md#en) · [Speed](../speed/README.md#en) · [Bottle in a basket](../basket-bottle/README.md#en) · [Restart](../midway-recovery/README.md#en) · [Water motion](../load-info-sufficiency/README.md#en)

**Abstract**  We fixed a 0.50 kg box in six positions on the back of a simulated Agibot D1 quadruped. A learned controller estimated load effects from recent motion and adjusted the joint targets. Across 1,200 matched starts the candidates completed 794 controlled stops and the fixed reference completed 790. The final batch favoured the reference by two stops.

<img src="final.jpg" alt="Fixed-load simulation · mass merged into body" width="570">

| Added mass | Placements | Candidate stops in the final batch | Reference stops in the final batch |
| --- | --- | --- | --- |
| 0.50 kg | 6 | 11/20 | 13/20 |

[01 Introduction](#en-why) · [02 Methods](#en-moment) · [03 Step height](#en-course) · [04 Paired ascents](#en-recheck) · [05 Discussion](#en-discussion) · [06 Limitations](#en-limitations) · [07 Conclusion](#en-conclusion) · [08 Data and code](#en-evidence) · [09 References](#en-comparison)

<a id="en-why"></a>

### 01 Load placement and support

A box fastened to one side of a robot pulls the body toward that side even while the robot is standing still. On a staircase, every lifted foot changes the set of legs available to resist that pull. We studied the effect of placement while holding the box mass and its attachment to the robot constant.

#### Mounting positions

A 0.50 kg box sits 18 cm above the base origin. Its centre is 6 cm left or right and 8 cm forward, level with the origin or 8 cm behind.

#### Box geometry and attachment

The box is 16 × 10 × 8 cm. Its mass and inertia are combined with the body. There is no sliding, tipping or fluid motion relative to the back.

<a id="en-moment"></a>

### 02 Mechanical model and load estimation

#### 2.1 Moment about the body origin

Take x forward, y left and z up in the level base frame. Gravity pulls down. Multiplying the weight by the horizontal lever arm gives the extra moment around the body origin. Changing sides reverses roll. Moving the box forward changes pitch.

$$
\boldsymbol{\tau}=\mathbf r\times(0,0,-mg)
$$

$$
\tau_x=-mgy,\qquad\tau_y=mgx
$$

At the rear-right position, gravity adds 0.294 N·m about the roll axis and 0.392 N·m about the pitch axis in magnitude. The support a leg can provide also depends on foot placement, friction, body acceleration and motor limits.

<a id="en-learn"></a>

#### 2.2 Estimating load from joint motion

The controller observes the motion of the body and joints over the last 0.40 s. The simulator provides the true load during training so the estimator can learn how the motion changes with placement. At evaluation time the estimator uses the robot observations alone.

1. **Observe**  20 frames of 45 inputs cover 0.40 s. Average each group of five.
2. **Estimate**  Join four means and the newest frame. Encode 225 values into 64 features.
3. **Correct**  Join 10 estimator outputs to the features and predict a small adjustment for 12 joints.

Five supervised entries encode mass, two scaled horizontal first moments and two zero relative-motion terms. The preparation correction is bounded by 0.085 rad. Stair learning reuses the encoder but starts its action output at zero. A separate ±0.06 rad correction is blended into the inherited climb.

<a id="en-course"></a>

### 03 Experiment 1 · Step height and approach

A foot following the same swing path will meet a lower tread later. With a box fixed off centre, that changes how long the other three legs must carry the load. We first examined how the existing stair policy responded to a change in step height with the new load. We fixed the walking controller at update 6,000, left the stair policy unchanged and tested 20 starts at each height.

D1 stopped on the landing in 12 trials on 15 cm steps and in one trial on 5 cm steps. The body hit a stair in 18 of the 20 low-step trials. Changing the rise altered the timing of contact. We used the original 15 cm rise for the subsequent controller comparison.

<a id="en-recheck"></a>

### 04 Experiment 2 · Matched tests with a fixed box

A delivery box may sit to either side of the spine. The robot must adjust its balance using the motion it senses during the approach. We placed the box at one of the six positions and compared two controllers on the same fourteen-step flight. Both began from the same offset with the same approach. Only the candidate applied the learned stair correction. A pass required a controlled stop with all four feet on the landing.

We trained the correction for 6,000 additional updates using proximal policy optimization (PPO), with 512 environments and 24 actions per rollout. The approach and ascent commands were 0.50 and 0.35 m/s. Each review paired 20 fresh starts, including the same box placement for each controller.

#### 4.1 Landing outcomes by review

**Final 20 matched starts**

| Both passed | Candidate only | Frozen only | Neither |
| --- | --- | --- | --- |
| 7 | 4 | 6 | 3 |

Across the 1,200 pairs, 269 starts succeeded only with the candidate and 265 only with the reference. The four-stop difference gave totals of 794 and 790. The size and direction of the difference changed over training.

The review at 11,600 finished 19/20 against 11/20, yet its peak joint speed was 28.38 rad/s. At 12,000, 18 transferred stably and 11 finished against 13 for the control. The final candidate reached 29.39 rad/s. Its median successful ascent speed of 1.032 m/s was nearly triple the 0.35 m/s command.

▶ [Seed 811180. The final candidate fell before clearing a riser. The matched control reached the landing.](final.mp4)

<a id="en-effects"></a>

#### 4.2 Results by mounting position

| Box centre | Starts | Candidate stops | Frozen stops | Difference |
| --- | --- | --- | --- | --- |
| Middle left | 240 | 172 | 178 | -6 |
| Middle right | 240 | 147 | 136 | +11 |
| Front left | 180 | 139 | 135 | +4 |
| Front right | 180 | 125 | 119 | +6 |
| Rear left | 180 | 117 | 115 | +2 |
| Rear right | 180 | 94 | 107 | -13 |

Relative to the reference, the candidates gained 11 stops with the box at middle right and lost 13 at rear right. The evaluation cycled through six positions per 20 starts, sampling each middle position four times and each corner three times.

<a id="en-discussion"></a>

### 05 Discussion

Load location changed the direction and magnitude of the extra moment. The largest gain and loss occurred on the same side of the robot. A comparison across the six offsets therefore captures differences that disappear in the overall total.

<a id="en-limitations"></a>

### 06 Limitations

We measured landing outcomes and did not solve for feasible three-foot support forces online. The placement labels were reconstructed from evaluation order. The two controllers shared a start within each pair, while different positions used different starts. The aggregate spans many checkpoints and one box mass in simulation.

A direct test of estimation accuracy would repeat every pose at all six locations and include a controller given the true offset. The present comparisons combine estimation and joint correction.

<a id="en-conclusion"></a>

### 07 Conclusion

The final candidate stopped 11 times in 20 trials and the reference stopped 13 times. We retained the fixed-box setup as a baseline for comparing rigid loads with moving cargo.

<a id="en-evidence"></a>

### 08 Data and code

The review file lists 87 saved checks across approach and ascent, including a SHA‑256 identifier for each candidate. The paired file has 1,200 rows, one per matched stair start. Read across a row to compare the candidate and control. A 1 in the success column means the complete test passed.

[Matched starts](paired.csv) · [All reviews](reviews.csv)

[Inertia and load placement](method/loads.py) · [History estimator](../shared/learning.py) · [Stair correction](method/ascent.py)

<a id="en-comparison"></a>

### 09 Related work and references

#### 9.1 Published experiments

The following studies report results for their own robots and test conditions. Each citation links to the source.

- [Lan et al. · 2026](https://www.mdpi.com/2313-7673/11/8/565) · **Changing weight distribution reduced a torque imbalance**  At 5 m/s, shifting the trunk’s inertial origin 15 cm forward reduced the absolute gap between median front and rear joint torques by about 93.4% from the centred case. This was straight running with a changed body model.
- [MULE · Figs. 5–6](https://arxiv.org/html/2505.00488v1) · **The adaptive controller kept moving on stairs**  In the stair simulation the baseline stalled under load while the adaptive controller tracked height and speed better. The authors also tested Go1 on stairs. The separate hardware load ramp reached 10 kg. That figure alone gives no 10 kg stair success rate.
- [Beyond Robustness · Fig. 6](https://arxiv.org/html/2507.07825v1) · **7 kg moving load on 5 cm steps**  At a 1 m/s forward command the authors report lower speed error and improved roll control relative to their baselines. Their cargo can move, and the risers are one third of D1’s height per step.

<a id="en-papers"></a>

#### 9.2 Methods and further reading

#### Using recent motion to adapt

[RMA: Rapid Motor Adaptation for Legged Robots](https://arxiv.org/abs/2107.04034) · Kumar et al. · 2021

A base policy works with a learned adaptation module. The module summarizes recent experience so the policy can respond to changes in payload and terrain. Compare the effect of adding recent history while keeping the original gait fixed.

#### Gait correction under load

[MULE: Multi-terrain and Unknown Load Adaptation for Effective Quadrupedal Locomotion](https://arxiv.org/abs/2505.00488) · Kurva & Kolathaya · 2025

A nominal walking controller is combined with a learned correction. The Go1 experiments include stairs, varying loads and tracking of commanded height and velocity. A useful control for D1 would keep total mass fixed and mirror the lever arm.

#### Motor limits on feasible stances

[Feasible Region: an Actuation-Aware Extension of the Support Region](https://arxiv.org/abs/1903.07999) · Orsolino et al. · 2019

A projected center of mass can sit inside a support polygon even when the required joint torques are infeasible. The paper adds actuation constraints to the support region. The three-foot support calculation links foot placement to the torque available at each joint.

#### Adaptation to a moving load

[Beyond Robustness: Learning Unknown Dynamic Load Adaptation for Quadruped Locomotion on Rough Terrain](https://arxiv.org/abs/2507.07825) · Chang et al. · 2025

The authors model classes of load dynamics, infer movement indirectly and train a controller to stabilize the robot and the load on rough terrain. Compare a fixed mass with moving cargo under the same outer geometry before attributing a gain to dynamic adaptation.

[Back to top](#start)

---

<!-- lang: zh-CN -->

<a id="zh"></a>

## 固定偏载下的楼梯行走

[首页](../../README.md#zh) · [分支总览](../README.md#zh) · [提速](../speed/README.md#zh) · [篮中的水瓶](../basket-bottle/README.md#zh) · [中途再起步](../midway-recovery/README.md#zh) · [液体晃动](../load-info-sufficiency/README.md#zh)

**摘要**  我们把一个 0.50 公斤的箱子依次固定在仿真四足机器人 D1 的背部六个位置。控制器根据近期运动估计偏载影响，再修正关节目标角。累计 1,200 个配对起点，候选组在平台停稳 794 次，对照组停稳 790 次。末轮对照组多停稳两次。

| 附加载荷 | 摆放位置 | 末轮候选组停稳 | 末轮对照组停稳 |
| --- | --- | --- | --- |
| 0.50 kg | 6 | 11/20 | 13/20 |

[01 研究背景](#zh-why) · [02 实验方法](#zh-moment) · [03 台阶高度](#zh-course) · [04 配对登阶](#zh-recheck) · [05 讨论](#zh-discussion) · [06 局限性](#zh-limitations) · [07 结论](#zh-conclusion) · [08 数据与代码](#zh-evidence) · [09 参考文献](#zh-comparison)

<a id="zh-why"></a>

### 01 载荷位置与足部支撑

把箱子装在机背一侧，即使机器人静止，箱子的重量也会使机身向这一侧倾斜。上楼时每抬起一只脚，能用来抵抗偏载的支撑腿都会变化。我们保持箱子的质量和固定方式不变，只调整安装位置。

#### 安装位置

箱子重 0.50 千克，中心高出机身坐标原点 18 厘米。沿左右各偏 6 厘米，前后取前移 8 厘米、居中、后移 8 厘米三档。

#### 箱体尺寸与固定方式

箱体尺寸为 16 × 10 × 8 厘米。仿真将其质量和惯量并入机身，货物不会相对机背滑动、倾倒，内部也没有液体晃动。

<a id="zh-moment"></a>

### 02 力学模型与负载估计

#### 2.1 载荷相对机身原点的力矩

机身水平时，取前方为 x 正向，左侧为 y 正向，上方为 z 正向。重力乘以水平力臂，就得到货物绕机身原点产生的附加力矩。左右换边会改变横滚力矩的方向，前后移动则会改变俯仰力矩。

$$
\boldsymbol{\tau}=\mathbf r\times(0,0,-mg)
$$

$$
\tau_x=-mgy,\qquad\tau_y=mgx
$$

箱子位于右后方时，重力在横滚轴和俯仰轴上产生的附加力矩大小分别为 0.294 和 0.392 牛·米。支撑腿能提供多大的反向力矩，还取决于落脚位置、摩擦、机身加速度和电机限位。

<a id="zh-learn"></a>

#### 2.2 根据关节运动估计负载

控制器读取过去 0.40 秒的机身和关节运动。训练时，仿真器提供真实载荷参数，让估计器学习不同安装位置如何影响运动。评估时，估计器只接收机器人自身的观测。

1. **观测**  每帧 45 个量，连续 20 帧覆盖 0.40 秒，每 5 帧取一次均值。
2. **估计**  四组均值加上最新一帧，共 225 个输入，编码为 64 个特征。
3. **修正**  再拼入估计器的 10 个输出，为 12 个关节分别给出小幅修正。

参与监督的前五个输出分别对应质量、两个经缩放的水平质量一阶矩，以及两个恒为零的相对运动量。准备阶段的关节修正上限为 0.085 弧度。登阶阶段沿用编码器，动作输出从零开始，每个关节的修正幅度不超过 0.06 弧度，再按交接进度混入原登阶动作。

<a id="zh-course"></a>

### 03 实验一 · 台阶高度与助走

沿相同的摆腿轨迹落脚，踏面越低，脚掌接触地面的时刻越晚。箱子偏在一侧时，另外三条腿也就需要多支撑一段时间。第一项实验检验装载箱子后，原登阶策略如何适应台阶高度的变化。我们固定第 6,000 次更新的助走权重，沿用原登阶策略，在两种高度下各测试 20 次。

台阶高 15 厘米时，D1 有 12 次在平台上停稳。台阶降到 5 厘米后，仅一次停稳，另有 18 次发生机身碰阶。台阶高度改变了足端接触的时机。后续控制器对照沿用原有的 15 厘米台阶。

<a id="zh-recheck"></a>

### 04 实验二 · 固定偏载下的配对登阶

送货时，箱子可能偏向机身的任意一侧。机器人需要根据助走时感受到的机身和关节运动来调整平衡。每次先选定六个位置中的一个装上箱子，再让两套控制器从相同的偏移位置出发，采用相同的助走方式攀登 14 级台阶。只有候选组在登阶时加入学习得到的修正量。四脚都踏上平台并停稳，才计为成功。

我们用近端策略优化算法（PPO）对修正策略再训练 6,000 次，每轮由 512 个环境各采集 24 步动作。助走和登阶的速度指令分别为 0.50 和 0.35 米/秒。每轮评估使用 20 个新起点，配对的两次试验采用同样的箱子位置。

#### 4.1 各轮停稳结果

**末轮 20 个配对起点**

| 均通过 | 仅候选通过 | 仅对照通过 | 均未通过 |
| --- | --- | --- | --- |
| 7 | 4 | 6 | 3 |

在 1,200 组配对中，有 269 组只有候选组成功，265 组只有对照组成功。两者相差四次，累计成功次数分别为 794 和 790。不同轮次中，两组的差距和领先的一方都在变化。

第 11,600 次评估，候选策略以 19/20 领先对照的 11/20，但关节转速已达 28.38 弧度/秒。到第 12,000 次，候选有 18 次平稳交接，最终只完成 11 次，对照完成 13 次。候选峰值升至 29.39 弧度/秒，成功登阶速度中位数为 1.032 米/秒，接近指令值的三倍。

▶ [种子 811180。末轮候选策略还没登上一级就跌倒了，同一起点下对照组顺利登顶。](final.mp4)

<a id="zh-effects"></a>

#### 4.2 按安装位置统计的结果

| 货物位置 | 起点数 | 候选策略在平台停稳 | 对照停稳 | 相差 |
| --- | --- | --- | --- | --- |
| 居中偏左 | 240 | 172 | 178 | -6 |
| 居中偏右 | 240 | 147 | 136 | +11 |
| 左前 | 180 | 139 | 135 | +4 |
| 右前 | 180 | 125 | 119 | +6 |
| 左后 | 180 | 117 | 115 | +2 |
| 右后 | 180 | 94 | 107 | -13 |

与对照组相比，箱子装在右侧中部时，候选组多停稳 11 次，移到右后方时则少了 13 次。每轮 20 个起点依次轮换六个安装位置，左右中部各出现四次，四个角各出现三次。

<a id="zh-discussion"></a>

### 05 讨论

安装位置改变了附加力矩的大小和方向。候选组相对对照组改善最多和退步最多的位置都在机身右侧。按六个位置分别统计，能看出总成绩中相互抵消的差异。

<a id="zh-limitations"></a>

### 06 局限性

本轮主要测量平台停稳表现，尚未在线求解三足支撑时各足可提供的支撑力范围。载荷安装位置根据评估顺序还原。每一对控制器共用同一起点，不同位置之间的起点则有差别。汇总成绩涵盖多个训练阶段，仿真中只使用了一种箱子质量。

要单独评估估计器的准确性，还需在六个位置重复相同初态，并增加一组直接读取真实偏移量的控制器。现有结果同时包含估计和关节修正两部分的影响。

<a id="zh-conclusion"></a>

### 07 结论

末轮各测 20 次，候选组在平台上停稳 11 次，对照组停稳 13 次。我们保留固定箱子的设置，作为后续研究活动货物时的参照。

<a id="zh-evidence"></a>

### 08 数据与代码

评估表汇集助走和登阶两阶段的 87 轮记录，列出候选权重的 SHA‑256 校验值。配对表共 1,200 行，每行对应一个登阶起点，左右两组字段可直接比较。成功列为 1 表示完成整项任务。

[逐次配对记录](paired.csv) · [历轮评估](reviews.csv)

[质量、惯量与偏置](method/loads.py) · [历史估计器](../shared/learning.py) · [登阶修正](method/ascent.py)

<a id="zh-comparison"></a>

### 09 相关研究与参考文献

#### 9.1 文献中的实验

以下结果按各篇文献所用的机器人和实验条件列出，点击引文可查看原文。

- [Lan 等 · 2026](https://www.mdpi.com/2313-7673/11/8/565) · **调整质量分布，减轻前后腿出力不均**  以 5 米/秒直跑时，研究者把机身质心从中央前移 15 厘米，前后腿关节力矩中位数的绝对差缩小约 93.4%。这里改变的是机身质量分布，测的是直跑时的出力差。
- [MULE · 图 5、6](https://arxiv.org/html/2505.00488v1) · **负载突变时，修正策略仍能登阶**  楼梯仿真中，基础策略因负载增大而停步，修正策略仍能前进，机身高度和速度跟踪也更好。论文另有实机爬楼和逐级加重试验。加重至 10 公斤这一结果不能换算成同负载登梯成功率。
- [Beyond Robustness · 图 6](https://arxiv.org/html/2507.07825v1) · **活动载荷 7 公斤，台阶高 5 厘米**  前进指令为 1 米/秒，研究者报告速度误差减小、横滚控制改善。货物可移动，级高只有 D1 试验的三分之一。

<a id="zh-papers"></a>

#### 9.2 方法与延伸阅读

#### 从最近的动作判断环境变化

[RMA: Rapid Motor Adaptation for Legged Robots](https://arxiv.org/abs/2107.04034) · Kumar 等 · 2021

RMA 用适应模块提取近期运动中的信息，让基础策略随负载和地面条件的变化调整动作。 保持原步态不变，单独检验加入历史观测有没有帮助。

#### 负载下的步态修正

[MULE: Multi-terrain and Unknown Load Adaptation for Effective Quadrupedal Locomotion](https://arxiv.org/abs/2505.00488) · Kurva & Kolathaya · 2025

MULE 在原步行控制器上叠加学习得到的修正量。Go1 的实验涵盖楼梯和载荷变化，也考察机身高度、速度能否跟随指令。 可在总质量不变的前提下左右对调力臂，专门检验 D1 能否辨别偏载方向。

#### 电机约束下的可行站姿

[Feasible Region: an Actuation-Aware Extension of the Support Region](https://arxiv.org/abs/1903.07999) · Orsolino 等 · 2019

质心投影落在支撑多边形内，关节仍可能出不了足够的力。论文把力矩约束也算进去，缩小了真正能维持的支撑范围。 三足支撑分析把落脚位置同各关节可提供的力矩联系起来。

#### 对移动负载的适应

[Beyond Robustness: Learning Unknown Dynamic Load Adaptation for Quadruped Locomotion on Rough Terrain](https://arxiv.org/abs/2507.07825) · Chang 等 · 2025

研究者用不同的动力学特征描述负载，从机器人自身的运动间接推断负载变化，训练策略在崎岖地面上同时稳定机器人和载荷。 先保持外形和总质量一致，再比较固定与活动载荷，才能判断收益是否来自对动态变化的适应。

[返回页首](#start)
