<a id="start"></a>

# D1 · Bottle in a basket

[English](#en) · [中文](#zh) · [Interactive HTML / 交互报告](index.html)

Download the folder and open `index.html` locally for the interactive version. GitHub displays the HTML source.
下载完整目录，在本地打开 `index.html` 即可使用交互版。GitHub 网页直接显示下方图文。

<a id="en"></a>

## Retaining a loose bottle during stair ascent

[Home](../../README.md#en) · [All studies](../README.md#en) · [Speed](../speed/README.md#en) · [Fixed load](../balance/README.md#en) · [Restart](../midway-recovery/README.md#en) · [Water motion](../load-info-sufficiency/README.md#en)

**Abstract**  We simulated an Agibot D1 carrying a loose 0.30 kg bottle in a rigid basket. A delivery required both the robot and the bottle to settle on the landing. With the revised mount, the candidate controllers stopped D1 in 106 of 200 trials. The bottle remained aboard in 23 of those trials and settled in seven.

<img src="delivered.jpg" alt="Selected delivery · earlier checkpoint" width="570">

| Trials per group with the raised basket | Controlled stops | Stops with bottle | Settled deliveries |
| --- | --- | --- | --- |
| 200 | 106 | 23 | 7 |

[01 Introduction](#en-delivery) · [02 Initial mounting](#en-setup) · [03 Delivery trials](#en-funnel) · [04 Rim height](#en-rim) · [05 Discussion](#en-discussion) · [06 Limitations](#en-limitations) · [07 Conclusion](#en-conclusion) · [08 Data and code](#en-evidence) · [09 References](#en-comparison)

<a id="en-delivery"></a>

### 01 Delivery task and scoring

When a robot slows down on a landing, a bottle can keep moving relative to its carrier. We considered a fourteen-step ascent with an open basket rigidly attached to D1’s back. The bottle is a free rigid object. It can slide, tip and roll over the rim. The liquid moves with the shell in this model.

We scored each run in three stages. This separates a missed landing from a loss during transport or continued rolling after the robot stops.

1. **Finish**  Handoff, load every foot on the stairs, clear all 14 risers and make a controlled stop.
2. **Keep aboard**  No ground strike, no exit past the basket rim and no drop below it. A recorded loss stays a loss.
3. **Settle**  At the end require upward support over 0.1 N and at least 0.50 s below 0.05 m/s relative to the basket during stopping.

A bottle lying on its side counted if it stayed supported and met the relative speed criterion. We also recorded its final angle and spin.

<a id="en-setup"></a>

### 02 Experiment 1 · Basket clearance

A low basket keeps the load close to D1’s back, where a bent knee can reach it as a leg swings forward. The first setup placed the basket 110 mm above the body reference point and used 5 cm risers. We trained the approach for 6,000 policy updates, fixed its weights at update 5,650 and trained the stair controller for a further 5,000 updates. Each candidate was tested against the fixed reference from the same starting pose.

Neither group completed a delivery in 1,000 starts. Inspection of the model revealed contact between a knee and the low carrier. We raised the basket to 220 mm and repeated the delivery test on the 15 cm staircase with a 3 mm cargo contact offset.

<a id="en-funnel"></a>

### 03 Experiment 2 · Delivery with the raised basket

Raising the basket gave the knees more clearance. We then followed the loose bottle through the climb and the stop on the landing. For the revised carrier we centred the bottle on the basket floor at the start. We used the last 1,000 updates of the training budget for this configuration and tested 200 matched starts per controller group. The rim remained 35 mm high.

| Object | Revised model | Role in the experiment |
| --- | --- | --- |
| Basket base | 360 × 212 × 12 mm, 0.20 kg | Rigid collision geometry models the open basket. |
| Basket rim | 35 mm high | The rim can redirect a rolling bottle. |
| One centred bottle | 0.30 kg, 82 mm diameter, 120 mm tall | One free rigid object. Its contents move with its shell. |
| Carrier position | 220 mm above the base frame | The first mount could interfere with a knee. |

#### 3.1 From landing to delivery

In the revised setup, 197 of 200 candidate starts transferred stably. Controlled stops followed in 106. Of those stops, 23 still had the bottle aboard, and seven met the settling rule. Each row below is a separate final outcome. A robot that fell after losing the bottle appears only in the first row.

| Final outcome | Candidate | Frozen |
| --- | --- | --- |
| No controlled stop | 94 | 98 |
| Stopped after losing the bottle | 83 | 84 |
| Stopped with bottle still unsettled | 16 | 6 |
| Delivered and settled | 7 | 12 |

The candidate group retained the bottle at 23 stops and the reference at 18. Seven of those 23 candidate runs met the settling rule, compared with 12 of 18 for the reference. Every candidate bottle tipped at some point. Requiring an upright finish would leave one candidate delivery.

#### 3.2 Recorded examples

The first recording shows a completed delivery. The second shows the final candidate losing the bottle. They use different starting poses. The paired results below compare controllers from identical starts.

▶ [Earlier success · 11,100 updates · seed 911001. The bottle comes to rest on its side.](settled.mp4)

▶ [Final candidate · 12,000 updates · seed 911180. The bottle was lost and D1 cleared nine risers.](final.mp4)

<a id="en-recheck"></a>

#### 3.3 Paired outcomes and training changes

Both runs start with the same yaw and sideways offset. Each point counts settled deliveries in 20 attempts on 15 cm steps. The horizontal axis follows the cumulative training budget. Each group of 20 uses fresh starts.

**Final 20 matched starts**

| Both passed | Candidate only | Frozen only | Neither |
| --- | --- | --- | --- |
| 0 | 0 | 2 | 18 |

Six starts succeeded only with a candidate and eleven only with the reference. One succeeded with both. The ordinary final batch at update 12,000 produced 12 candidate stops, five stops with the bottle and zero settled deliveries.

| Updates | Training change | Stops | Deliveries |
| --- | --- | --- | --- |
| 11,100–11,200 | Reward rear-foot and four-foot progress | 21 / 18 | 4 / 6 |
| 11,300–11,400 | Stop rewarding motion after loss | 21 / 23 | 2 / 1 |
| 11,500–11,600 | Replay successful two-step entries | 20 / 22 | 1 / 1 |
| 11,700–11,800 | Learn pitch compensation | 26 / 21 | 0 / 2 |
| 11,900–12,000 | Replay entry and braking together | 18 / 18 | 0 / 2 |

Each cell lists the candidate first and the fixed reference second. Each group used 40 starts, with new starts for each pair of reviews. Eight later training blocks began again at update 11,200. The total counts every block.

<details>
<summary>Pitch compensation during braking</summary>

When D1 lifts its nose on entry the basket slopes down toward the tail. An inspection at 11,500 found 11 rear exits and six side exits. A teacher derived small joint changes from pitch rate and gravity direction. Training used a reduced 0.051 rad target and suppressed labels on joints moving at 12 rad/s or faster. Evaluation relied on the learned correction alone.

The pitch blocks reached more stops but zero deliveries. Reducing basket tilt during entry may still leave too much bottle velocity at the stop. Recording relative velocity and available braking distance together could distinguish the two problems.

</details>

<a id="en-rim"></a>

### 04 Experiment 3 · Effect of rim height

When D1 brakes, the bottle can roll towards the front lip of the basket. To isolate the effect of that lip, we varied only its height during replay. We replayed checkpoints 11,200 and 11,700 with 35 mm and 80 mm rims, keeping the weights fixed. Each configuration included 40 starts. Retention here means that the bottle remained in the basket until the end of a run, even if the robot failed to stop.

| Rim | Retained | Candidate deliveries | Frozen deliveries |
| --- | --- | --- | --- |
| 35 mm | 9/40 | 3/40 | 4/40 |
| 80 mm | 39/40 | 10/40 | 17/40 |

The taller rim raised retention from 9 to 39 of 40 starts. Candidate deliveries rose from three to ten and reference deliveries from four to seventeen.

<a id="en-discussion"></a>

### 05 Discussion

The main loss in the revised trials occurred before settling. D1 stopped without its bottle in 83 candidate runs. The rim replay suggests a practical sequence for the next design iteration. First measure the carrier and fix its geometry, then train entry and braking together on that carrier.

In this experiment the entire bottle could move. In the [water motion study](../load-info-sufficiency/README.md#en), the bottle stays fixed while the liquid moves inside it.

<a id="en-limitations"></a>

### 06 Limitations

The initial and revised trials differ in mount height, stair height, contact settings and policy history. The rim replay used two checkpoints, and the taller rim changed both inertia and collision geometry. These comparisons cannot separate the effect of each change.

This is a rigid-bottle simulation. Internal liquid motion, measured carrier friction and physical delivery remain outside the test. The groups retained the bottle on different subsets of starts, which limits comparisons of braking alone.

<a id="en-conclusion"></a>

### 07 Conclusion

Seven of 200 candidate starts and twelve reference starts met all three criteria with the revised basket. The carrier experiment identified rim height as a design variable that affected retention in both controller groups.

<a id="en-evidence"></a>

### 08 Data and code

The review file lists 93 saved checks across approach and ascent, including a SHA‑256 identifier for each candidate. The paired file has 1,200 rows, one per matched stair start. Read across a row to compare the candidate and control. A 1 in the success column means the complete test passed.

[Matched starts](paired.csv) · [All reviews](reviews.csv)

[Rigid basket and bottle](method/cargo.py) · [Payload placement](method/loads.py) · [History features](../shared/learning.py) · [Delivery test](method/ascent.py) · [Progress reward](method/development.py) · [Entry replay](method/entry_replay.py) · [Braking replay](method/delivery_replay.py)

<a id="en-comparison"></a>

### 09 Related work and references

#### 9.1 Published experiments

The following studies report results for their own robots and test conditions. Each citation links to the source.

- [LocoTouch · §6, Table 1](https://arxiv.org/html/2505.23175v1) · **Up to 60 m without dropping a cylinder**  A sensor array on the back tracks cargo contact. In the separate 10 s simulated transport test the tactile student achieved 96.4% across 8,000 trajectories. Removing tactile input gave 0% in that test. The metric has no D1 landing requirement.
- [PAMORT · Namura et al.](https://arxiv.org/abs/2610.05819) · **85.0% versus 67.5% across eight tasks**  A Go2 carried stacked boxes on an edgeless board. It used its own motion to balance walking and cargo stability. Each hardware test included an ascent and a descent. The pooled result includes both slopes and individual steps.
- [Teimoorzadeh et al. · 2026](https://arxiv.org/abs/2610.07245) · **About 50% less sliding**  Optimizing the cargo trajectory under uncertain inertia reduced sliding by about 50% relative to a fixed orientation and 30% relative to a straight line. The comparison measured cargo slip along the path.

<a id="en-papers"></a>

#### 9.2 Methods and further reading

#### Keep an object on a tray without grasping it

[Keep it Upright: Model Predictive Control for Nonprehensile Object Transportation with Obstacle Avoidance on a Mobile Manipulator](https://arxiv.org/abs/2305.17484) · Heins & Schoellig · 2023

A mobile manipulator plans its motion while enforcing balance and contact constraints for ungrasped objects. The controller also considers friction uncertainty. Translate the tray constraint into bottle motion relative to a pitching quadruped. Stair impacts and intermittent contact must be measured separately.

#### A load with unknown inertia

[Robust Nonprehensile Object Transportation with Uncertain Inertial Parameters](https://arxiv.org/abs/2411.07079) · Heins & Schoellig · 2024

The authors check transport plans against a family of inertial parameters consistent with an object’s shape. Vary bottle mass only after the same geometry has a stable control result.

#### Adaptation to a moving load

[Beyond Robustness: Learning Unknown Dynamic Load Adaptation for Quadruped Locomotion on Rough Terrain](https://arxiv.org/abs/2507.07825) · Chang et al. · 2025

The authors model classes of load dynamics, infer movement indirectly and train a controller to stabilize the robot and the load on rough terrain. A load may disturb locomotion without leaving its mount. In this task an ejected bottle invalidates delivery even if D1 recovers.

#### Predict the response before compensating

[Learning Forward Looking Adaptation to Dynamic Payloads for Quadruped Locomotion via Physics-Informed Neural Networks](https://hcrlab.gitlab.io/project/flap/) · Youngquist & Zhang · ICRA 2026

FLAP predicts joint states with a physics-informed model and applies anticipatory torque corrections. Its physical demonstrations include a five-liter liquid payload. Predicting a load’s effect on the robot could help the climb. The prediction must also protect the unrestrained object during the stop.

[Back to top](#start)

---

<!-- lang: zh-CN -->

<a id="zh"></a>

## 登阶与制动时篮中水瓶的留存

[首页](../../README.md#zh) · [分支总览](../README.md#zh) · [提速](../speed/README.md#zh) · [固定偏载](../balance/README.md#zh) · [中途再起步](../midway-recovery/README.md#zh) · [液体晃动](../load-info-sufficiency/README.md#zh)

**摘要**  我们在四足机器人 D1 的背部固定一个载物篮，把一个 0.30 公斤的水瓶放在篮中，模拟上楼送水。机器人在平台停稳、水瓶也在篮内静止，才算送达。调整安装位置后，候选组共测试 200 次。D1 停稳了 106 次，其中 23 次水瓶仍在篮内，最终有 7 次达到静止要求。

| 抬高载物篮后每组试验次数 | 候选策略在平台停稳 | 停稳时水瓶仍在篮中 | 水瓶留在篮中并静止 |
| --- | --- | --- | --- |
| 200 | 106 | 23 | 7 |

[01 研究背景](#zh-delivery) · [02 初始安装](#zh-setup) · [03 配送试验](#zh-funnel) · [04 篮沿高度](#zh-rim) · [05 讨论](#zh-discussion) · [06 局限性](#zh-limitations) · [07 结论](#zh-conclusion) · [08 数据与代码](#zh-evidence) · [09 参考文献](#zh-comparison)

<a id="zh-delivery"></a>

### 01 配送任务与计分规则

机器人在平台上减速时，水瓶可能仍在篮子里向前滚动。我们让 D1 背着固定的敞口载物篮爬上 14 级楼梯。瓶子作为一个独立刚体，可以滑动、倾倒，也可能翻过篮沿。这个模型中，瓶内液体随瓶身一起运动。

每次试验依次检查三项条件，借此区分机器人未停稳、途中丢瓶和停下后水瓶仍在滚动这几种情形。

1. **到达**  顺利交接，四脚都在楼梯上承重，爬完 14 级并在平台停稳。
2. **留在篮内**  瓶子不能碰地，质心不能越界或落到篮底下方。一旦判为掉落，即使弹回也不算送达。
3. **放稳**  结束时向上支撑力须超过 0.1 牛。停车阶段，瓶子相对篮底的速度须连续至少 0.50 秒低于 0.05 米/秒。

瓶子侧躺时，只要仍有支撑且相对速度达标，也计为送达。我们另行记录了瓶子的最终倾角和转速。

<a id="zh-setup"></a>

### 02 实验一 · 载物篮与膝部间隙

载物篮装得低，货物更贴近机背，向前摆腿时弯起的膝关节也更容易碰到篮底。初始设置将载物篮安装在机身参考点上方 110 毫米处，台阶高 5 厘米。助走阶段共训练 6,000 次，选用第 5,650 次更新的权重并固定下来，随后对登阶策略再训练 5,000 次。每次评估让候选组和固定权重的对照组从相同姿态出发。

两组各测 1,000 次，均未完成配送。检查模型时发现，位置过低的载物篮会与膝部发生碰撞。于是我们把载物篮抬高到 220 毫米，货物接触偏移量设为 3 毫米，换用 15 厘米台阶再测。

<a id="zh-funnel"></a>

### 03 实验二 · 抬高载物篮后的配送

载物篮抬高后，膝关节有了更多活动空间。接下来，我们从登阶一直跟踪到平台制动，观察瓶子何时滑出篮子，又能否随机器人一起停稳。第二组实验开始时，水瓶置于篮底中央。我们把剩余的 1,000 次训练更新用于新安装方式，两组各测试 200 个配对起点。篮沿高度保持在 35 毫米。

| 对象 | 调整后的模型 | 影响 |
| --- | --- | --- |
| 载物篮 | 360 × 212 × 12 毫米，0.20 千克 | 用刚性碰撞体近似敞口载物篮。 |
| 篮沿 | 高 35 毫米 | 篮沿会改变瓶子滚动的方向。 |
| 居中放置一瓶 | 0.30 千克，直径 82 毫米，高 120 毫米 | 整瓶视为一个自由刚体，内部没有单独流动的水。 |
| 安装高度 | 高出机身坐标原点 220 毫米 | 最初的位置可能与膝关节干涉。 |

#### 3.1 从停稳到送达

调整后的 200 次候选试验中，197 次平稳交接，106 次在平台停稳，其中只有 23 次还带着瓶子，最终 7 次符合静置要求。下表每次试验只计入一行。例如，先掉瓶再跌倒的试次只计入第一行。

| 最终结果 | 候选 | 冻结对照 |
| --- | --- | --- |
| 机器人未能停稳 | 94 | 98 |
| 机器人停稳，但瓶子已经掉落 | 83 | 84 |
| 瓶子仍在篮内，但没有放稳 | 16 | 6 |
| 水瓶留在篮中并静止 | 7 | 12 |

机器人停稳时，候选组有 23 次瓶子仍在篮中，对照组有 18 次。进一步检查水瓶是否静止，候选组有 7 次达标，对照组有 12 次。候选组的水瓶在途中都曾倾倒，若要求最后直立，就只剩一次送达。

#### 3.2 两次试验的录像

第一段录像记录了一次成功送达，第二段展示末轮候选策略丢瓶的过程。两段录像的初始姿态不同，下方的配对统计则在同一起点比较两套策略。

▶ [较早的一次成功，第 11,100 次更新，种子 911001。瓶子最终侧躺在篮内。](settled.mp4)

▶ [末轮候选策略，第 12,000 次更新，种子 911180。瓶子掉落，D1 通过了 9 级。](final.mp4)

<a id="zh-recheck"></a>

#### 3.3 配对结果与训练调整

同一对试验的初始偏航角和横向偏移相同。横轴为累计训练次数，每轮另取 20 个起点。纵轴记录 15 厘米台阶上送达且放稳的次数。

**末轮 20 个配对起点**

| 均通过 | 仅候选通过 | 仅对照通过 | 均未通过 |
| --- | --- | --- | --- |
| 0 | 0 | 2 | 18 |

只有候选组成功的起点有 6 个，只有对照组成功的有 11 个，另有 1 个起点两组都成功。第 12,000 次更新后的常规末轮评估中，候选组停稳 12 次，5 次保住了瓶子，最终送达次数为零。

| 更新次数 | 训练调整 | 停稳 | 送达 |
| --- | --- | --- | --- |
| 11,100–11,200 | 奖励后脚跟进与四脚迈上新台阶 | 21 / 18 | 4 / 6 |
| 11,300–11,400 | 掉瓶后不再奖励前进 | 21 / 23 | 2 / 1 |
| 11,500–11,600 | 回放带瓶迈过头两级的动作 | 20 / 22 | 1 / 1 |
| 11,700–11,800 | 学习俯仰补偿 | 26 / 21 | 0 / 2 |
| 11,900–12,000 | 联合回放起步和制动 | 18 / 18 | 0 / 2 |

表中按“候选 / 对照”列出次数，每行每组各 40 次，行与行之间的起点不同。后八个训练块都从第 11,200 次的权重重新出发，累计更新数不能理解成一条连续的训练轨迹。

<details>
<summary>制动时的俯仰补偿</summary>

D1 刚踏上楼梯时会抬头，篮底便向后倾。第 11,500 次的复查发现，11 瓶从后方滑出，6 瓶从侧面滑出。为此，用俯仰角速度和重力方向算出一小段调平动作，供策略模仿。训练时目标幅度降至 0.051 弧度，关节转速达到 12 弧度/秒时停用该关节的示范。评估时只运行学到的修正。

这两轮让 D1 多停稳了几次，却一次也没送达。即使上楼时篮底更平，停车时瓶子的余速仍可能太大。下一步可同时记录瓶子相对速度和剩余制动距离，分开判断这两个问题。

</details>

<a id="zh-rim"></a>

### 04 实验三 · 篮沿高度的影响

D1 制动时，瓶子可能向前滚到篮沿。为了单独考察篮沿的阻挡作用，我们在回放中只改变篮沿高度。第三项实验选用第 11,200 次和第 11,700 次更新的检查点，固定权重，用 35 毫米和 80 毫米两种篮沿各回放 40 次。这里单独统计留存次数，只要试验结束时瓶子还在篮中且途中未丢失，就计入留存，即使机器人没有停稳。

| 篮沿 | 未掉落 | 候选送达 | 对照送达 |
| --- | --- | --- | --- |
| 35 mm | 9/40 | 3/40 | 4/40 |
| 80 mm | 39/40 | 10/40 | 17/40 |

抬高篮沿后，40 次试验中瓶子留在篮里的次数从 9 次增加到 39 次。候选组送达次数从 3 次增至 10 次，对照组从 4 次增至 17 次。

<a id="zh-discussion"></a>

### 05 讨论

新安装方式下，任务损失主要发生在水瓶静止之前。候选组有 83 次机器人虽已停稳，瓶子却早已掉出。篮沿回放给出了下一轮设计的顺序。先实测并固定载物结构，再在同一个篮子上联合训练上阶和制动。

这项实验允许整个水瓶在篮内移动。后续的[瓶内水晃动实验](../load-info-sufficiency/README.md#zh)把瓶身固定在机背上，单独考察水在瓶内的运动。

<a id="zh-limitations"></a>

### 06 局限性

前后两轮同时改变了安装高度、台阶高度、接触参数和训练历史。篮沿回放只选用了两份权重，抬高篮沿也同时改变了惯量和碰撞几何，难以分离各项改动的影响。

仿真将水瓶视为刚体。瓶内水的晃动、真实篮底摩擦和实机配送仍需另测。两组保住水瓶的起点并不完全相同，因而也难以单独比较制动效果。

<a id="zh-conclusion"></a>

### 07 结论

抬高载物篮后，两组各测试 200 次，候选组 7 次、对照组 12 次同时满足全部三项判据。篮沿高度是后续设计中值得优先考察的变量。

<a id="zh-evidence"></a>

### 08 数据与代码

评估表汇集助走和登阶两阶段的 93 轮记录，列出候选权重的 SHA‑256 校验值。配对表共 1,200 行，每行对应一个登阶起点，左右两组字段可直接比较。成功列为 1 表示完成整项任务。

[逐次配对记录](paired.csv) · [历轮评估](reviews.csv)

[载物篮与水瓶](method/cargo.py) · [载荷布置](method/loads.py) · [历史特征](../shared/learning.py) · [送达判据](method/ascent.py) · [进度奖励](method/development.py) · [起步回放](method/entry_replay.py) · [制动回放](method/delivery_replay.py)

<a id="zh-comparison"></a>

### 09 相关研究与参考文献

#### 9.1 文献中的实验

以下结果按各篇文献所用的机器人和实验条件列出，点击引文可查看原文。

- [LocoTouch · 第六节、表 1](https://arxiv.org/html/2505.23175v1) · **未固定圆柱体，实机最远运送 60 米**  背部触觉阵列能感知货物接触。另做 8,000 条轨迹的仿真运输试验，持续 10 秒的成功率为 96.4%，去掉触觉后为 0%。该项没有 D1 的登顶停稳要求。
- [PAMORT · Namura 等](https://arxiv.org/abs/2610.05819) · **八项任务平均成功率 85.0%，基线 67.5%**  Go2 在无挡边托板上驮运叠箱，根据自身运动兼顾行走和稳货。每次实机试验都先上后下。八项平均成绩混合了坡道与单级台阶。
- [Teimoorzadeh 等 · 2026](https://arxiv.org/abs/2610.07245) · **相对固定朝向，滑移约减半**  考虑惯性参数的不确定性后，优化轨迹相对固定朝向和直线路径，分别少滑约 50% 和 30%。这里的评价指标是货物沿途的滑移量。

<a id="zh-papers"></a>

#### 9.2 方法与延伸阅读

#### 托盘上未固定物体的稳定性

[Keep it Upright: Model Predictive Control for Nonprehensile Object Transportation with Obstacle Avoidance on a Mobile Manipulator](https://arxiv.org/abs/2305.17484) · Heins & Schoellig · 2023

移动机械臂运送未夹紧的物品时，把平衡条件、接触约束和摩擦不确定性一起纳入运动规划。 把托盘约束转成瓶子相对机背的运动条件，还要另行测量踏步冲击和短暂离开篮底。

#### 货物惯量未知时的运动规划

[Robust Nonprehensile Object Transportation with Uncertain Inertial Parameters](https://arxiv.org/abs/2411.07079) · Heins & Schoellig · 2024

给定物体外形后，研究者构造可能的惯性参数范围，检查同一条运输轨迹能否在这些条件下都满足约束。 固定几何条件并取得稳定的对照结果后，再改变瓶重。

#### 对移动负载的适应

[Beyond Robustness: Learning Unknown Dynamic Load Adaptation for Quadruped Locomotion on Rough Terrain](https://arxiv.org/abs/2507.07825) · Chang 等 · 2025

研究者用不同的动力学特征描述负载，从机器人自身的运动间接推断负载变化，训练策略在崎岖地面上同时稳定机器人和载荷。 负载扰动步态时，仍可能留在安装位置。这里一旦掉瓶，D1 即使恢复平衡也算送货失败。

#### 预测关节响应，提前补偿

[Learning Forward Looking Adaptation to Dynamic Payloads for Quadruped Locomotion via Physics-Informed Neural Networks](https://hcrlab.gitlab.io/project/flap/) · Youngquist & Zhang · ICRA 2026

FLAP 用融入物理约束的模型预测关节状态，提前调整力矩。实机演示包括携带 5 升液体的户外行走。 预测负载对机身的影响可能有助于爬楼。送货还得考虑停车时水瓶会不会滑出。

[返回页首](#start)
