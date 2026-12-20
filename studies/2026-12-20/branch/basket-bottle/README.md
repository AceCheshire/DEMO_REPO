<a id="start"></a>

# D1 · Bottle in a basket

[English](#en) · [中文](#zh) · [Interactive HTML / 交互报告](index.html)

Download the folder and open `index.html` locally for the interactive version. GitHub displays the HTML source.
下载完整目录，在本地打开 `index.html` 即可使用交互版。GitHub 网页直接显示下方图文。

<a id="en"></a>

## Can D1 deliver a bottle without strapping it down?

[Home](../../README.md#en) · [All studies](../README.md#en) · [Speed](../speed/README.md#en) · [Fixed load](../balance/README.md#en) · [Restart](../midway-recovery/README.md#en) · [Water motion](../load-info-sufficiency/README.md#en)

The basket is fixed to D1’s back. One bottle sits loose inside. A delivery counts only when D1 stops on the landing and the bottle comes to rest in the basket.

<img src="delivered.jpg" alt="Selected delivery · earlier checkpoint" width="570">

| Revised starts per arm | Controlled stops | Stops with bottle | Settled deliveries |
| --- | --- | --- | --- |
| 200 | 106 | 23 | 7 |

[Delivery test](#en-delivery) · [Carrier geometry](#en-setup) · [Why delivery failed](#en-funnel) · [Paired trials](#en-recheck) · [Rim test](#en-rim) · [Papers](#en-papers) · [Data & code](#en-evidence)

<a id="en-delivery"></a>

### D1 has stopped. Is the delivery over?

Imagine carrying a loose bottle upstairs in a shallow basket. When you stop, the bottle can keep rolling and clear the rim. That is why this experiment records the robot and its cargo separately. The rigid basket is attached to the back. The bottle can tip, slide, roll and fall.

▶ [Earlier success · 11,100 updates · seed 911001. The bottle comes to rest on its side.](settled.mp4)

▶ [Final candidate · 12,000 updates · seed 911180. The bottle was lost and D1 cleared nine risers.](final.mp4)

These demonstrations use different starts. The synchronized play controls are for inspection. The matched comparison below uses the same start in each pair.

#### Three requirements for delivery

1. **Finish**  Handoff, load every foot on the stairs, clear all 14 risers and make a controlled stop.
2. **Keep aboard**  No ground strike, no exit past the basket rim and no drop below it. A recorded loss stays a loss.
3. **Settle**  At the end require upward support over 0.1 N and at least 0.50 s below 0.05 m/s relative to the basket during stopping.

> **A deliberate scoring choice**
> A bottle on its side can pass. Spin and final angle were recorded separately. An upright-only task would accept just one of the seven candidate deliveries. All 200 candidate bottles tipped at some point.

<a id="en-setup"></a>

### What moves and what is bolted down?

| Object | Revised model | Why it matters |
| --- | --- | --- |
| Basket base | 360 × 212 × 12 mm, 0.20 kg | Rigid collision geometry models the open basket. |
| Basket rim | 35 mm high | The rim can redirect a rolling bottle. |
| One centred bottle | 0.30 kg, 82 mm diameter, 120 mm tall | One free rigid object. Its contents move with its shell. |
| Carrier position | 220 mm above the base frame | The first mount could interfere with a knee. |

The project has a separate experiment with a bottle fixed to the back and water moving inside. This study asks whether a free bottle remains on its support, so the failure mechanism is different.

[Compare the internal water model](../load-info-sufficiency/README.md#en)

#### Why the first thousand starts are separate

Preparation used 6,000 updates. Checkpoint 5,650 supplied the frozen approach. The first 5,000 stair updates used 5 cm risers and a 110 mm mount. Neither arm delivered in 1,000 starts. A subsequent diagnostic found a knee collision. The final 1,000 updates used 15 cm risers, the raised basket and a 3 mm cargo contact offset.

Geometry and training changed together. The first later success cannot identify which change helped.

<a id="en-funnel"></a>

### What happened to 200 bottles?

In the revised setup, 197 of 200 candidate starts transferred stably. Controlled stops followed in 106. Of those stops, 23 still had the bottle aboard, and seven met the settling rule. Each row below is a separate final outcome. A robot that fell after losing the bottle appears only in the first row.

| Final outcome | Candidate | Frozen |
| --- | --- | --- |
| No controlled stop | 94 | 98 |
| Stopped after losing the bottle | 83 | 84 |
| Stopped with bottle still unsettled | 16 | 6 |
| Delivered and settled | 7 | 12 |

More candidate starts reached the landing with the bottle aboard, 23 versus 18. The control converted 12 of its 18 into deliveries, while the candidate converted only seven of 23. The groups reached the landing from different subsets of starts, so isolating a braking effect requires a separate test.

#### Which changes helped D1, and which helped the bottle?

| Updates | Training change | Stops | Deliveries |
| --- | --- | --- | --- |
| 11,100–11,200 | Reward rear-foot and four-foot progress | 21 / 18 | 4 / 6 |
| 11,300–11,400 | Stop rewarding motion after loss | 21 / 23 | 2 / 1 |
| 11,500–11,600 | Replay successful two-step entries | 20 / 22 | 1 / 1 |
| 11,700–11,800 | Learn pitch compensation | 26 / 21 | 0 / 2 |
| 11,900–12,000 | Replay entry and braking together | 18 / 18 | 0 / 2 |

Each cell reads candidate / frozen, out of 40 starts per arm. Each pair of reviews uses different starts. Eight later blocks restarted from update 11,200, so the budget does not describe one uninterrupted chain of learning.

<details>
<summary>What pitch compensation was meant to fix</summary>

When D1 lifts its nose on entry the basket slopes down toward the tail. An inspection at 11,500 found 11 rear exits and six side exits. A teacher derived small joint changes from pitch rate and gravity direction. Training used a reduced 0.051 rad target and suppressed labels on joints moving at 12 rad/s or faster. Evaluation relied on the learned correction alone.

The pitch blocks reached more stops but zero deliveries. Reducing basket tilt during entry may still leave too much bottle velocity at the stop. Recording relative velocity and available braking distance together could distinguish the two problems.

</details>

<a id="en-recheck"></a>

### Which starts did the correction change?

Both runs start with the same yaw and sideways offset. Each point counts settled deliveries in 20 attempts on 15 cm steps. The horizontal axis follows the cumulative training budget. Each group of 20 uses fresh starts.

**Final 20 matched starts**

| Both passed | Candidate only | Frozen only | Neither |
| --- | --- | --- | --- |
| 0 | 0 | 2 | 18 |

#### What the totals hide

Over 200 matched starts the candidates passed 7 times and the control 12. Only the candidate passed in 6 pairs. Only the control passed in 11. An apparent gain on one set of starts can disappear on the next. The candidate changes throughout training, so these totals cannot estimate the success rate of one deployed policy.

<a id="en-rim"></a>

### How much does rim height matter?

We raised the basket rim from 35 to 80 mm and replayed two checkpoints without retraining. The taller rim changes both the inertia of the basket and how the bottle collides with it. Retention here means the bottle had no recorded loss by the end of the trial, even if the robot failed to stop.

| Rim | Retained | Candidate deliveries | Frozen deliveries |
| --- | --- | --- | --- |
| 35 mm | 9/40 | 3/40 | 4/40 |
| 80 mm | 39/40 | 10/40 | 17/40 |

> **Recommendation**
> Measure the physical carrier first. Repeat the same starts with the measured geometry and train braking jointly with approach. Keep one 0.30 kg bottle until the controller consistently beats frozen control. A taller rim already helps both controllers.

These two checkpoints were 11,200 and 11,700. The ordinary final review at 12,000 used the 35 mm basket rim and recorded 12 stops, five stops with the bottle and no deliveries.

<a id="en-papers"></a>

### What to read and what to compare

#### Keep an object on a tray without grasping it

[Keep it Upright: Model Predictive Control for Nonprehensile Object Transportation with Obstacle Avoidance on a Mobile Manipulator](https://arxiv.org/abs/2305.17484) · Heins & Schoellig · 2023

A mobile manipulator plans its motion while enforcing balance and contact constraints for ungrasped objects. The controller also considers friction uncertainty. Translate the tray constraint into bottle motion relative to a pitching quadruped. Stair impacts and intermittent contact must be measured separately.

#### A load with unknown inertia

[Robust Nonprehensile Object Transportation with Uncertain Inertial Parameters](https://arxiv.org/abs/2411.07079) · Heins & Schoellig · 2024

The authors check transport plans against a family of inertial parameters consistent with an object’s shape. Vary bottle mass only after the same geometry has a stable control result.

#### When the load itself moves

[Beyond Robustness: Learning Unknown Dynamic Load Adaptation for Quadruped Locomotion on Rough Terrain](https://arxiv.org/abs/2507.07825) · Chang et al. · 2025

The authors model classes of load dynamics, infer movement indirectly and train a controller to stabilize the robot and the load on rough terrain. A load may disturb locomotion without leaving its mount. In this task an ejected bottle invalidates delivery even if D1 recovers.

#### Predict the response before compensating

[Learning Forward Looking Adaptation to Dynamic Payloads for Quadruped Locomotion via Physics-Informed Neural Networks](https://hcrlab.gitlab.io/project/flap/) · Youngquist & Zhang · ICRA 2026

FLAP predicts joint states with a physics-informed model and applies anticipatory torque corrections. Its physical demonstrations include a five-liter liquid payload. Predicting a load’s effect on the robot could help the climb. The prediction must also protect the unrestrained object during the stop.

These are reading recommendations. Each link opens the original publication, preprint or author page. All D1 scores come from this project’s simulations.

<a id="en-evidence"></a>

### Check the result against the recorded trials

The review file lists 93 saved checks across approach and ascent, including a SHA‑256 identifier for each candidate. The paired file has 1,200 rows, one per matched stair start. Read across a row to compare the candidate and control. A 1 in the success column means the complete test passed.

[Matched starts](paired.csv) · [All reviews](reviews.csv)

#### Where the method lives

[Rigid basket and bottle](method/cargo.py) · [Payload placement](method/loads.py) · [History features](../shared/learning.py) · [Delivery test](method/ascent.py) · [Progress reward](method/development.py) · [Entry replay](method/entry_replay.py) · [Braking replay](method/delivery_replay.py)

These source excerpts depend on the original Isaac Lab project. The report and its plots run offline. No hardware trial is included.

Simulation evidence only. Hardware qualification remains open. · [Top](#start)

---

<!-- lang: zh-CN -->

<a id="zh"></a>

## 不绑住水瓶，D1 能把它送上楼吗？

[首页](../../README.md#zh) · [分支总览](../README.md#zh) · [提速](../speed/README.md#zh) · [固定偏载](../balance/README.md#zh) · [中途再起步](../midway-recovery/README.md#zh) · [液体晃动](../load-info-sufficiency/README.md#zh)

载物篮固定在 D1 背上，水瓶直接放在篮里，不系绑带。只有 D1 在平台停稳，水瓶也在篮里静下来，才算送达。

| 调整后每组的起点数 | 候选策略在平台停稳 | 停稳时水瓶仍在篮中 | 水瓶留在篮中并静止 |
| --- | --- | --- | --- |
| 200 | 106 | 23 | 7 |

[什么叫送达](#zh-delivery) · [载物篮与水瓶](#zh-setup) · [送达失败的原因](#zh-funnel) · [逐轮对照](#zh-recheck) · [篮沿高度](#zh-rim) · [延伸阅读](#zh-papers) · [数据与代码](#zh-evidence)

<a id="zh-delivery"></a>

### 机器人停了，水瓶也停了吗？

想象你端着一瓶水上楼。人已经站稳，瓶子却可能还在往前滚。D1 遇到的也是这个问题。篮子固定在机背上，瓶子却能在篮里滑动、倾倒，甚至翻出篮沿。因此我们把机器人停稳和水瓶静止分开记录。

▶ [较早的一次成功，第 11,100 次更新，种子 911001。瓶子最终侧躺在篮内。](settled.mp4)

▶ [末轮候选策略，第 12,000 次更新，种子 911180。瓶子掉落，D1 通过了 9 级。](final.mp4)

两段录像的起点不同，同步播放只为方便观察。下方配对试验才是在同一起点上比较两套策略。

#### 送达要过三关

1. **到达**  顺利交接，四脚都在楼梯上承重，爬完 14 级并在平台停稳。
2. **留在篮内**  瓶子不能碰地，质心不能越界或落到篮底下方。一旦判为掉落，即使弹回也不算送达。
3. **放稳**  结束时向上支撑力须超过 0.1 牛。停车阶段，瓶子相对篮底的速度须连续至少 0.50 秒低于 0.05 米/秒。

> **怎样看待侧躺送达**
> 侧躺也可计作送达，转速和倾角单独记录。若要求水瓶最终直立，7 次送达中仅 1 次合格。200 次候选试验中，每个瓶子都曾倾倒。

<a id="zh-setup"></a>

### 哪些部分固定，哪些部分能动？

| 对象 | 调整后的模型 | 影响 |
| --- | --- | --- |
| 载物篮 | 360 × 212 × 12 毫米，0.20 千克 | 用刚性碰撞体近似敞口载物篮。 |
| 篮沿 | 高 35 毫米 | 篮沿会改变瓶子滚动的方向。 |
| 居中放置一瓶 | 0.30 千克，直径 82 毫米，高 120 毫米 | 整瓶视为一个自由刚体，内部没有单独流动的水。 |
| 安装高度 | 高出机身坐标原点 220 毫米 | 最初的位置可能与膝关节干涉。 |

另一个实验将瓶身锁紧，只让瓶内的水晃动。这里研究的是整瓶能否留在篮内，两者的失效机理不同。

[查看瓶内晃水实验](../load-info-sufficiency/README.md#zh)

#### 为什么前 1,000 次试验要另算

准备阶段训练 6,000 次，固定第 5,650 次的助走权重。前 5,000 次登阶更新采用 5 厘米台阶和 110 毫米安装高度，两组各试 1,000 次均未送达。随后排查到膝部碰撞。最后 1,000 次更新改用 15 厘米台阶，载物篮抬高，货物接触偏移量调至 3 毫米。

几何参数和训练方法同时改变，后面出现成功案例，也无法据此断定是哪一项改动起了作用。

<a id="zh-funnel"></a>

### 200 瓶水，最后送到了几瓶？

调整后的 200 次候选试验中，197 次平稳交接，106 次在平台停稳，其中只有 23 次还带着瓶子，最终 7 次符合静置要求。下表每次试验只计入一行。例如，先掉瓶再跌倒的试次只计入第一行。

| 最终结果 | 候选 | 冻结对照 |
| --- | --- | --- |
| 机器人未能停稳 | 94 | 98 |
| 机器人停稳，但瓶子已经掉落 | 83 | 84 |
| 瓶子仍在篮内，但没有放稳 | 16 | 6 |
| 水瓶留在篮中并静止 | 7 | 12 |

候选组有 23 次带瓶停稳，多于对照组的 18 次。可是对照组其中 12 次放稳了瓶子，候选组只有 7 次。两组进入停车阶段的起点并不完全相同，这个差异提示应重点排查制动，还不能断定原因就在制动。

#### 哪些调整帮了机器人，哪些帮了水瓶？

| 更新次数 | 训练调整 | 停稳 | 送达 |
| --- | --- | --- | --- |
| 11,100–11,200 | 奖励后脚跟进与四脚迈上新台阶 | 21 / 18 | 4 / 6 |
| 11,300–11,400 | 掉瓶后不再奖励前进 | 21 / 23 | 2 / 1 |
| 11,500–11,600 | 回放带瓶迈过头两级的动作 | 20 / 22 | 1 / 1 |
| 11,700–11,800 | 学习俯仰补偿 | 26 / 21 | 0 / 2 |
| 11,900–12,000 | 联合回放起步和制动 | 18 / 18 | 0 / 2 |

表中按“候选 / 对照”列出次数，每行每组各 40 次，行与行之间的起点不同。后八个训练块都从第 11,200 次的权重重新出发，累计更新数不能理解成一条连续的训练轨迹。

<details>
<summary>俯仰补偿想解决什么问题</summary>

D1 刚踏上楼梯时会抬头，篮底便向后倾。第 11,500 次的复查发现，11 瓶从后方滑出，6 瓶从侧面滑出。为此，用俯仰角速度和重力方向算出一小段调平动作，供策略模仿。训练时目标幅度降至 0.051 弧度，关节转速达到 12 弧度/秒时停用该关节的示范。评估时只运行学到的修正。

这两轮让 D1 多停稳了几次，却一次也没送达。即使上楼时篮底更平，停车时瓶子的余速仍可能太大。下一步可同时记录瓶子相对速度和剩余制动距离，分开判断这两个问题。

</details>

<a id="zh-recheck"></a>

### 哪些起点因修正而改变了结果？

同一对试验的初始偏航角和横向偏移相同。横轴为累计训练次数，每轮另取 20 个起点。纵轴记录 15 厘米台阶上送达且放稳的次数。

**末轮 20 个配对起点**

| 均通过 | 仅候选通过 | 仅对照通过 | 均未通过 |
| --- | --- | --- | --- |
| 0 | 0 | 2 | 18 |

#### 为什么不能只看总数

200 对试验中，候选策略通过 7 次，冻结对照通过 12 次。细看有 6 对仅候选通过，另有 11 对仅对照通过。不同起点上的得失会相互抵消。候选权重也在变，这些总数不能当作某一套策略的成功率。

<a id="zh-rim"></a>

### 把篮沿加高，效果来自哪里？

另取两个检查点，把篮沿从 35 毫米加高到 80 毫米后复测，无需重新训练。篮沿会同时改变惯量与碰撞。这里的“留在篮内”只表示试验结束前未判为掉落，即使 D1 没能停稳也可以计入。

| 篮沿 | 未掉落 | 候选送达 | 对照送达 |
| --- | --- | --- | --- |
| 35 mm | 9/40 | 3/40 | 4/40 |
| 80 mm | 39/40 | 10/40 | 17/40 |

> **建议**
> 先实测载物篮尺寸，再按实物建模，在相同起点上联合训练助走与制动。篮沿加高能让两套策略都受益。建议先固定一瓶、每瓶 0.30 千克，等新策略稳定超过冻结对照后再加重。

篮沿对照使用第 11,200 和 11,700 次的权重。第 12,000 次常规评估仍用 35 毫米篮沿，12 次停稳，其中 5 次还带着瓶子，最终送达 0 次。

<a id="zh-papers"></a>

### 相关论文解决了什么

#### 不夹不绑，怎样稳住托盘上的物体

[Keep it Upright: Model Predictive Control for Nonprehensile Object Transportation with Obstacle Avoidance on a Mobile Manipulator](https://arxiv.org/abs/2305.17484) · Heins & Schoellig · 2023

移动机械臂运送未夹紧的物品时，把平衡条件、接触约束和摩擦不确定性一起纳入运动规划。 把托盘约束转成瓶子相对机背的运动条件，还要另行测量踏步冲击和短暂离开篮底。

#### 货物惯量未知时如何规划

[Robust Nonprehensile Object Transportation with Uncertain Inertial Parameters](https://arxiv.org/abs/2411.07079) · Heins & Schoellig · 2024

给定物体外形后，研究者构造可能的惯性参数范围，检查同一条运输轨迹能否在这些条件下都满足约束。 固定几何条件并取得稳定的对照结果后，再改变瓶重。

#### 负载在动，机器人怎样适应

[Beyond Robustness: Learning Unknown Dynamic Load Adaptation for Quadruped Locomotion on Rough Terrain](https://arxiv.org/abs/2507.07825) · Chang 等 · 2025

研究者用不同的动力学特征描述负载，从机器人自身的运动间接推断负载变化，训练策略在崎岖地面上同时稳定机器人和载荷。 负载扰动步态时，仍可能留在安装位置。这里一旦掉瓶，D1 即使恢复平衡也算送货失败。

#### 预测关节响应，提前补偿

[Learning Forward Looking Adaptation to Dynamic Payloads for Quadruped Locomotion via Physics-Informed Neural Networks](https://hcrlab.gitlab.io/project/flap/) · Youngquist & Zhang · ICRA 2026

FLAP 用融入物理约束的模型预测关节状态，提前调整力矩。实机演示包括携带 5 升液体的户外行走。 预测负载对机身的影响可能有助于爬楼。送货还得考虑停车时水瓶会不会滑出。

链接指向原文、预印本或作者项目页。文中的 D1 成绩均来自本项目仿真。

<a id="zh-evidence"></a>

### 从汇总数字查到每次试验

评估表汇集助走和登阶两阶段的 93 轮记录，列出候选权重的 SHA‑256 校验值。配对表共 1,200 行，每行对应一个登阶起点，左右两组字段可直接比较。成功列为 1 表示完成整项任务。

[逐次配对记录](paired.csv) · [历轮评估](reviews.csv)

#### 关键实现

[载物篮与水瓶](method/cargo.py) · [载荷布置](method/loads.py) · [历史特征](../shared/learning.py) · [送达判据](method/ascent.py) · [进度奖励](method/development.py) · [起步回放](method/entry_replay.py) · [制动回放](method/delivery_replay.py)

代码依赖原 Isaac Lab 工程。图表可在本地离线查看，所有成绩均来自仿真。

以上均为仿真证据，实机验证尚未完成。 · [返回顶部](#start)
