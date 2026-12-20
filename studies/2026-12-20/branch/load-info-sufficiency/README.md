<a id="start"></a>

# D1 · Water in a fixed bottle

[English](#en) · [中文](#zh) · [Interactive HTML / 交互报告](index.html)

Download the folder and open `index.html` locally for the interactive version. GitHub displays the HTML source.
下载完整目录，在本地打开 `index.html` 即可使用交互版。GitHub 网页直接显示下方图文。

<a id="en"></a>

## When must D1 know which way the water is moving?

[Home](../../README.md#en) · [All studies](../README.md#en) · [Speed](../speed/README.md#en) · [Fixed load](../balance/README.md#en) · [Bottle in a basket](../basket-bottle/README.md#en) · [Restart](../midway-recovery/README.md#en)

The same reading can hide two different motions. Find out when a common first step is impossible under a strict deadline, and how a short preparation changes the answer.

<img src="pair.jpg" alt="Fixed bottle · equivalent liquid motion" width="570">

| Paired disturbances | Ambiguous and excluded | Also passed with memory | Also pass both velocity tests |
| --- | --- | --- | --- |
| 768 | 712 | 329 | 328 |

[The question](#en-intro) · [The bottle](#en-physics) · [Route evidence](#en-mission) · [First-foot test](#en-precision) · [Mechanical test](#en-bound) · [Memory & preparation](#en-tests) · [Sensitivity](#en-robust) · [FLAP comparison](#en-adaptive) · [Papers](#en-papers) · [Data & code](#en-evidence)

<a id="en-intro"></a>

### Same readings, different water motion

D1 is standing halfway up a flight. The front feet are on tread seven, the rear feet on tread six. In one run, water is moving left inside a bottle bolted to the back. In another, it is moving right. The robot’s recent measurements could look the same within their allowed errors. It has to release one foot now. Can it choose the same foot in both cases?

▶ [Earlier fixed-target example · phase 0. Watch the liquid motion relative to the shell.](phase-0.webm)

▶ [Same earlier test · phase 4. These clips illustrate a phase difference. The numerical pairs below come from a later test.](phase-4.webm)

#### If it must choose now

With a tight release test, the same foot can be ruled out in one of the two cases for every possible choice. The robot then needs some way to distinguish them.

#### If it may prepare

A brief movement on four feet can change the mechanics before D1 commits. In some trials this let it always lift the front right foot without measuring the water.

> **What this question can settle**
> The key is which information and actions the controller is allowed before a deadline. A memory of its own commands can help. Direct liquid sensing is only one possible source of information.

<a id="en-physics"></a>

### The bottle is fixed. The water has inertia.

This is the water-motion experiment from 6.3-movetilt. The shell cannot move relative to the robot. It differs from the basket experiment, where the entire rigid bottle can roll off. Here the water can keep moving after the back slows down and push on the shell as it changes direction.

[Compare the bottle in a basket](../basket-bottle/README.md#en)

| Quantity | Value | Interpretation |
| --- | --- | --- |
| Bottle and fill | 2 L · 40% | 0.80 kg water plus 0.15 kg shell. |
| Moving mode | ≈ 0.367 kg | Part of the water mass can move along two axes. The rest moves with the bottle. |
| Natural frequency | 16.13 rad/s | About 2.57 cycles per second or 0.39 s per cycle. |
| Damping and travel | 0.06 · ±39 mm | Certification excludes excursions reaching 38.9 mm. |

<details>
<summary>How the equivalent mass works</summary>

$$
\ddot q+2\zeta\omega_0\dot q+\omega_0^2 q=-a_{\mathrm{base}}
$$

For one axis under pure translation, q is the liquid mode’s displacement relative to the bottle. An acceleration of the bottle drives q in the opposite direction. The spring pulls it back and the damper dissipates motion. The mounted model also moves with the rotating base.

The moving mass is part of the stated 0.95 kg total. The illustrated surface is a visualization of a mechanical approximation. Real bottle geometry, wave breaking, splashing and measured damping are outside this model.

</details>

<a id="en-mission"></a>

### How often does the water change the mission?

A broad course check used 128 matched starts per condition, a 5 ms physics step and the inherited D1 controllers. The locked control kept the same mass while restraining the internal motion. After the first landing a separate replay restored physical states, with planner and contact history reinitialized.

| Milestone · /128 | Unloaded | Locked | Moving water |
| --- | --- | --- | --- |
| Stood up | 128 | 128 | 128 |
| Stable handoff | 126 | 105 | 85 |
| Reached tread 14 | 110 | 69 | 59 |
| Stopped on landing | 101 | 57 | 58 |
| Completed turn | 97 | 39 | 46 |
| First return tread | 17 | 6 | 5 |
| All feet reached the top | 4 | 0 | 0 |

Water motion coincided with 20 fewer stable transfers than a locked mass, a 15.6 percentage-point difference. By the landing the difference was one extra stop. Even without a load, only 17 starts reached the next first tread. Weak return entry confounds a claim that hidden water motion caused the route to fail.

#### Why move the question to a single step?

In a separate stopped-turn study, all 20 development poses admitted a right-front adjustment that worked across 24 imposed phases for that pose. A common adjustment could differ between poses. To isolate information, we need a test where each hidden history can succeed separately and a shared choice can be excluded.

<a id="en-precision"></a>

### What does it mean for two histories to look the same?

Starting from rest, we apply opposite sideways excitations for 50 control periods, one second in total. We then give both runs two identical target frames. One pair contains two different motion histories. Only the latest two readings and matching targets are available to the restricted selector. Earlier commands are deliberately withheld.

#### A shared reading is possible even if the true states differ

Suppose two positions are 1 mm and 4 mm. With ±2 mm measurement error, a sensor could report 2 mm in either case. We require this overlap for every component in both frames. The errors may vary at each reading within the assumed bounds. The test considers the worst case under assumed limits. The real distribution of sensor noise remains unknown.

| Measured component | Error each way | Measured component | Error each way |
| --- | --- | --- | --- |
| Base position | 2 mm | Base orientation | 0.006 rad |
| Linear velocity | 0.015 m/s | Angular velocity | 0.05 rad/s |
| Joint angle | 0.010 rad | Joint speed | 0.15 rad/s |

#### What counts as a successful step?

1. **Choose**  Commit to one of four first feet immediately. After commitment the controller can use feedback.
2. **Release · 80 ms**  The lifted foot must unload below 1 N and rise at least 5 mm. The other three stay above 5 N. Check body motion and the three precision limits below.
3. **Ascend · 1.62 s**  Advance ≥ 0.24 m and hold front feet on 8 and rear feet on 7 for the last 0.40 s. The released foot must avoid reloading its old tread.

The final hold also requires speed below 0.12 m/s and angular speed below 0.55 rad/s. Collision, joint, torque and internal travel checks remain enabled. Each pair must pass with both histories.

<a id="en-bound"></a>

### How can a foot be ruled out before trying a controller?

Picture the three remaining feet as a triangle. About the line through two contacts, the reaction forces acting directly through that line have no moment. The third contact must still carry weight. The robot, bottle and moving water already have angular momentum about that axis. Some choices leave too little room to finish the release within the stated limit.

| Release requirement | Limit | Meaning over 80 ms |
| --- | --- | --- |
| Terminal angular momentum h | 0.040 N·m·s | Maximum absolute projection at the end. |
| Mean displacement d | 0.75 mm | Norm of the average horizontal centre-of-mass shift from its starting point. |
| Support reserve r | 0.50 N·m | Minimum mean non-gravity moment in the prescribed direction, checked by impulse balance and contact measurements. |

#### Read the sign before the formula

For each possible first foot j and hidden history z, K is a lower bound on how far final signed momentum exceeds the allowed positive limit. A value above 0.0001 N·m·s rules out that foot in that history, even if feedback changes later. A smaller value leaves the foot undecided. Actual successful steps are checked separately.

<details>
<summary>Derive the bound and its assumptions</summary>

Fix a spatial unit axis eⱼ at release for each choice, with sign chosen for the supporting contact. H is total projected angular momentum, G is gravitational moment, M is total mass and g is gravitational acceleration. Over duration T the mean change in gravity moment is bounded in magnitude by the mass, gravity lever and allowed shift.

$$
a_j=M\lVert e_j\times g\rVert,\qquad T=0.080\ \mathrm{s}
$$

$$
H_j(T,z)\ge H_j(0,z)+T\,[G_j(0,z)+r-a_j d]
$$

$$
K_j(z)=H_j(0,z)-h+T\,[G_j(0,z)+r-a_j d]
$$

$$
D=\max\!\left(0,\min_j\max_z K_j(z)\right)
$$

Angular impulse equals the change in momentum. Integrate the moment, use the lower bound r for mean support and subtract the largest possible reduction in gravity moment. The inner maximum asks how bad each foot can be across the pair. The outer minimum keeps the best of those four worst cases.

If D exceeds the tolerance, every immediate choice is excluded for at least one history. At an admissible shared reading, a deterministic decision must choose the same foot. No such rule guarantees success for both. With disjoint feasible sets, even a randomized rule has worst-case success at most one half on that pair. This bound concerns the declared action, time and sensing model.

</details>

**Pair 321 at 5 ms. Lower bounds in N·m·s**

| History | FR | FL | RR | RL |
| --- | --- | --- | --- | --- |
| A | -0.09503 | +0.05318 | -0.07129 | +0.07694 |
| B | +0.03797 | -0.08369 | +0.06559 | -0.05607 |

Start with pair 321 at 5 ms. The worst margin for front right is +0.03797 N·m·s in history B. Front left is excluded by +0.05318 in A. The rear feet are also excluded in at least one row. The informed controller actually succeeded with front right in A and front left in B. This example is near the median margin among the 328 pairs.

<a id="en-tests"></a>

### Which piece of information actually helped?

In this deliberately constructed family the controller can recover the correct side from one old command. If the front-right hip abduction target 60 ms earlier was greater than 0.106 rad, lift front right. Otherwise lift front left. This single bit matched the liquid-velocity sign rule for all 1,536 histories at each physics step. It has not been validated for arbitrary disturbances.

#### The task definition changes the answer

| Immediate choice · /768 pairs | Ascent alone | Also clean release | Also precision |
| --- | --- | --- | --- |
| Memory · 5 ms | 768 | 499 | 483 |
| Always FR · 5 ms | 768 | 656 | 0 |
| Always FL · 5 ms | 190 | 93 | 0 |
| Memory · 2.5 ms | 768 | 573 | 572 |
| Always FR · 2.5 ms | 768 | 733 | 0 |
| Always FL · 2.5 ms | 768 | 408 | 0 |

> **Why the distinction matters**
> Always choosing front right completed the movement in every pair. It even passed the release contact checks more often than memory. Its advantage vanished at the three extra precision constraints. A practical application therefore has to justify those constraints.

#### Can waiting remove the need to decide immediately?

| Before the 80 ms release | 5 ms | 2.5 ms | Pass both |
| --- | --- | --- | --- |
| Choose now with memory | 483 | 572 | 357/768 |
| Hold 40 ms, read roll rate | 453 | 526 | 366/768 |
| Prepare 80 ms, always FR | 519 | 563 | 427/768 |

The 40 ms controller lets the two histories become easier to tell apart. The 80 ms controller uses a common four-foot preparation to change the physical state before committing. It then always releases the same foot. It adds 80 ms to the deadline. The two strategies passed together in 198 pairs, and each solved cases the other missed.

Of the 427 fixed-preparation passes, 411 showed an initial conflict within those continuous replays. Only 181 of the original 328 pair identifiers reappeared among those 411, and 51 matched all retained mechanical inputs exactly. The two counts come from different trials. Subtracting them would give a misleading improvement.

<details>
<summary>Did the water simply stop moving?</summary>

Across those 411 pairs the mean absolute lateral speed of the liquid mode was still 0.317 m/s at commitment. The main change in the bound came from system angular momentum. The relative liquid term contributed about 0.018 N·m·s of a roughly 0.081 N·m·s decrease. The controller changed how the whole robot was moving.

</details>

<details>
<summary>Watch a separate 0.48-second preparation experiment</summary>

These older 5 ms demonstrations use a longer preparation and a different success test. The final two videos receive the same twelve joint-angle targets on every tick. Local motor feedback remains active.

▶ [Immediate start · failed example.](step-direct.webm)

▶ [Prepare for 0.48 s · success.](phase-0.webm)

▶ [Opposite initial liquid motion · same targets · success.](phase-4.webm)

Extending that earlier motion to three steps yielded 160 of 512 stress replays. Every three-step replay reached the internal travel limit. The clips demonstrate the idea of preparation only.

</details>

<a id="en-robust"></a>

### Which assumption could erase the result?

#### Lock the same mass and replay the same commands

| Both physics steps · /768 | Moving | Locked |
| --- | --- | --- |
| No common foot survives the bound | 768 | 468 |
| Measurement ranges overlap | 712 | 0 |
| Both conditions and an executed solution per history | 329 | 0 |

Even a locked mass can create two states requiring different actions. In the locked comparison base velocities distinguished all pairs at the nominal error level. The moving mass made the difference harder to observe under the same commands. That is the informative comparison.

#### Tighten or loosen the sensor assumptions

| Error scale | Overlap and exclusion · moving | Locked |
| --- | --- | --- |
| 0.50× | 0 | 0 |
| 0.75× | 0 | 0 |
| 1.00× | 712 | 0 |
| 1.25× | 764 | 0 |
| 1.50× | 767 | 18 |
| 2.00× | 768 | 468 |

Reducing all assumed error bounds by one quarter removes the observed ambiguity. At double the error bounds it appears even with locked cargo. Measuring joint, base and timing errors on a real D1 is a prerequisite for transferring this claim.

#### Stress the three mechanical requirements independently

Keep sensing fixed. Vary the momentum limit, permitted drift and required support independently within the selected range. Count a pair only if the conclusion holds throughout that entire range. The two additional diagnostics delete or reverse the relative lateral velocity contribution in the calculation, without running a different physical bottle.

| Range | Excluded | Also passed | Both velocity checks |
| --- | --- | --- | --- |
| ±0% | 712 | 329 | 328 |
| ±5% | 712 | 319 | 290 |
| ±10% | 712 | 304 | 169 |
| ±15% | 712 | 282 | 28 |
| ±20% | 712 | 248 | 0 |
| ±30% | 697 | 171 | 0 |
| ±40% | 464 | 45 | 0 |
| ±50% | 53 | 0 | 0 |

> **What remains at ±20%**
> 248 pairs still show both exclusion and successful informed choices. Five satisfy the velocity deletion diagnostic and one satisfies reversal, with no overlap. The evidence for a decision conflict is stronger than the evidence for attributing it specifically to lateral water velocity.

<a id="en-adaptive"></a>

### When is adaptive load prediction worth testing?

FLAP predicts future joint behaviour and adjusts torque. The question here comes one step earlier. Before paying for prediction, could we keep a short memory, wait for a clearer reading or make one preparation work for every plausible history?

An earlier diagnostic compared a fixed adjustment with a locally adapted controller inspired by FLAP. Each stage used eight development states for tuning and 16 other states with eight phases per state. A pass required both simulation repeats to succeed. Both controllers acted on the same liquid model without a direct phase measurement.

| Controller | Brake /128 | Brake all phases /16 | Return entry /128 |
| --- | --- | --- | --- |
| Original | 74 | 4 | 3 |
| Fixed adjustment | 77 | 5 | 8 |
| Local adaptive | 98 | 8 | 1 |
| Both | 92 | 4 | 1 |

Adaptation recorded more brake successes. The fixed adjustment had seven more return entries, concentrated in only four starting states. No controller handled every phase at return entry for even one state. The local adaptation used ridge regression at 50 Hz and a torque correction capped at ±2 N·m through the position interface. Published FLAP uses a different predictor and control rate. These data cannot rank D1 against the published system.

> **Research recommendation**
> Keep the question conditional. First justify the release tolerance with a real delivery requirement. Measure sensor errors and count how often conflicting states arise during ordinary stairs. Compare preparation and memory against a predictive controller with the same decision deadline. A common movement that works within that deadline removes the need for an extra sensor in those cases.

<a id="en-papers"></a>

### What to read and what to compare

#### Why a small moving mass can represent liquid

[Analytical Representation of Lateral Sloshing by Equivalent Mechanical Models](https://ntrs.nasa.gov/citations/19670006562) · Dodge · NASA SP-106 · 1966

An equivalent oscillator can reproduce selected forces and moments generated by a moving fluid. A rigidly attached mass misses the oscillatory response. The two-axis approximation makes the mechanical calculation tractable. Its coefficients still need a bottle-specific experiment.

#### What an extra measurement could buy

[Observing Liquid Sloshing Based on a Multi-Degree-of-Freedom Pendulum Model and Free Surface Fluctuation Sensor](https://pmc.ncbi.nlm.nih.gov/articles/PMC10648129/) · Qi et al. · Sensors 2023

A multi-degree-of-freedom pendulum model is paired with a sensor that observes changes in free-surface height and inclination. An independent motion measurement could calibrate the simulated liquid mode and test whether the assumed differences are observable.

#### Predict the response before compensating

[Learning Forward Looking Adaptation to Dynamic Payloads for Quadruped Locomotion via Physics-Informed Neural Networks](https://hcrlab.gitlab.io/project/flap/) · Youngquist & Zhang · ICRA 2026

FLAP predicts joint states with a physics-informed model and applies anticipatory torque corrections. Its physical demonstrations include a five-liter liquid payload. A predictor is one possible response. Test it against one old command and a common preparation under equal time budgets.

#### Why identical observations constrain decisions

[The Complexity of Synthesizing Uniform Strategies](https://arxiv.org/abs/1303.0798) · Maubert, Pinchinat & Bozzelli · 2013

The authors formalize restrictions on strategies across related histories. A strategy that sees only observations must respect what those observations can distinguish. If two histories allow the same observations, the selected foot must agree for a deterministic rule.

#### What remains possible without observation?

[Eyes-Closed Safety Kernels: Safety for Autonomous Systems Under Loss of Observability](https://arxiv.org/abs/2005.07144) · Laine, Chiu & Tomlin · 2020

The authors formulate loss of observability as a game and characterize starting conditions from which one can maintain safety despite the unobserved factor. The D1 test specifies what feedback is missing at commitment. The inner servo is still active.

#### Acting to distinguish hypotheses

[Active Model Discrimination with Applications to Fraud Detection in Smart Buildings](https://web.eecs.umich.edu/~necmiye/pubs/HarirchiYJO_ifac17.pdf) · Harirchi et al. · IFAC 2017

A deliberately chosen input can separate the possible outputs of rival models. The original example concerns building systems. Waiting for a clearer reading and changing the mechanical state are two reasons a preparation can help. The tests separate these effects only partially.

These are reading recommendations. Each link opens the original publication, preprint or author page. All D1 scores come from this project’s simulations.

<a id="en-evidence"></a>

### Inspect the numerical evidence

Pair numbers run from 0 to 767. The flags in the pair table refer to waveform identities shared across experiments. A matching identifier does not imply an identical physical state. Each foot-margin row specifies one integration step for one pair. History 1 is A and history 2 is B in the interactive table.

[768 paired outcomes](pairs.csv) · [1,536 margin rows](foot-margins.csv) · [101 precision ranges](sensitivity.csv)

#### From model to measurement

[Bottle](../shared/bottle.py) · [Motion histories](method/excitation.py) · [Observation limits](method/observation_audit.py) · [Lift mechanics](method/lift_theory.py) · [Contact tests](method/catch_test.py) · [Bound and sensitivity](method/decision_gap.py) · [Delayed decision](method/wait_window.py)

The plots use the local records. Executing the original methods requires the simulation environment and additional recorded states. This evidence covers the tested waveforms, one liquid approximation and one stair geometry.

Simulation evidence only. Hardware qualification remains open. · [Top](#start)

---

<!-- lang: zh-CN -->

<a id="zh"></a>

## 先抬哪只脚，要看水往哪边晃吗？

[首页](../../README.md#zh) · [分支总览](../README.md#zh) · [提速](../speed/README.md#zh) · [固定偏载](../balance/README.md#zh) · [篮中的水瓶](../basket-bottle/README.md#zh) · [中途再起步](../midway-recovery/README.md#zh)

瓶子固定在机背上，里面的水却还在晃。水朝相反方向运动的两次试验，传感器读数可能几乎一样。此时若必须立刻抬脚，有时没有一只脚能兼顾两种情况。多给几十毫秒，D1 还有机会重新分配支撑。

| 成对施加的扰动 | 读数相近却无法选同一只脚 | 利用历史指令后两次都成功 | 同时通过两项速度检查 |
| --- | --- | --- | --- |
| 768 | 712 | 329 | 328 |

[核心问题](#zh-intro) · [瓶内怎样建模](#zh-physics) · [全程证据](#zh-mission) · [立即抬脚试验](#zh-precision) · [力学排除法](#zh-bound) · [记忆与准备动作](#zh-tests) · [假设有多重要](#zh-robust) · [与 FLAP 的关系](#zh-adaptive) · [延伸阅读](#zh-papers) · [数据与代码](#zh-evidence)

<a id="zh-intro"></a>

### 看起来一样的两次停步，水却向两边晃

D1 停在楼梯中段，前脚踩第 7 级，后脚踩第 6 级。第一次，背上瓶子里的水正往左晃。第二次，水正往右晃。考虑测量误差，机器人最近两次读数可能完全一样。现在必须立刻抬脚，两次都先抬同一只脚，行吗？

▶ [早期固定目标试验，相位 0。观察瓶内等效液面相对瓶身的运动。](phase-0.webm)

▶ [同一早期试验，相位 4。画面用来解释相位差。下方用于计算的配对数据来自后续试验。](phase-4.webm)

#### 必须马上选脚

若抬脚精度要求很高，四只脚中的任意一只，都可能在两种情形之一被排除。要保证成功，机器人得有办法分清两种情形。

#### 允许先调整

先让四脚继续着地，短暂调整机身，受力条件就会改变。部分试次因而可以统一先抬右前脚，无需测量水的状态。

> **这个问题能回答什么**
> 关键在于，截止时刻以前，控制器可以知道什么、可以做什么。记住自己稍早发出的指令也可能够用，直接测量水的状态只是其中一种办法。

<a id="zh-physics"></a>

### 瓶身绑紧了，为什么还有扰动？

这是 6.3-movetilt 的瓶内晃水实验。瓶身和机背刚性连接，瓶子不会像载物篮实验中那样滚落。但机身减速后，水因惯性还会继续运动，转向时又会反过来推瓶壁。

[对照篮中的水瓶](../basket-bottle/README.md#zh)

| 参数 | 取值 | 含义 |
| --- | --- | --- |
| 容积与装水量 | 2 L · 40% | 水重 0.80 千克，瓶壳重 0.15 千克。 |
| 等效运动质量 | ≈ 0.367 kg | 从水的总质量中划出一部分，允许它沿两个方向移动，其余随瓶身运动。 |
| 固有频率 | 16.13 rad/s | 每秒约 2.57 个周期，一个周期约 0.39 秒。 |
| 阻尼比与行程 | 0.06 · ±39 mm | 严格试验剔除位移达到 38.9 毫米的情况。 |

<details>
<summary>等效质量块怎样模拟水的晃动</summary>

$$
\ddot q+2\zeta\omega_0\dot q+\omega_0^2 q=-a_{\mathrm{base}}
$$

只考虑沿一个方向平移时，q 表示等效质量块相对瓶身的位移。瓶身加速，质量块便相对它向反方向运动。弹簧把它拉回，阻尼让振动逐渐减弱。安装在机器人上后，坐标系还会随机身转动。

活动质量已包含在 0.95 千克总重内。画面中的液面是力学近似的示意。实际瓶形、破波、飞溅和实测阻尼尚未纳入模型。

</details>

<a id="zh-mission"></a>

### 把水锁住，全程表现会更好吗？

先用原有 D1 控制器检查全程，每种条件匹配 128 个起点，物理步长为 5 毫秒。锁定组保留相同质量，只限制内部运动。到达中间平台后，另一次仿真恢复记录的物理状态，重新初始化规划器和接触历史。

| 到达阶段，每组 128 次 | 空载 | 锁定 | 晃水 |
| --- | --- | --- | --- |
| 起立 | 128 | 128 | 128 |
| 平稳交接 | 126 | 105 | 85 |
| 到达第一段第 14 级 | 110 | 69 | 59 |
| 平台停稳 | 101 | 57 | 58 |
| 完成折返 | 97 | 39 | 46 |
| 踏上第二段楼梯首级 | 17 | 6 | 5 |
| 四脚均曾登顶 | 4 | 0 | 0 |

与锁定组相比，晃水组少了 20 次平稳交接，相差 15.6 个百分点。到了中间平台，晃水组反而多停稳 1 次。即使空载，也只有 17 次踏上第二段楼梯首级。原控制器本身就不擅长折返后入梯，不能把全程失败都归因于水。

#### 为什么把问题缩小到迈出一步？

另一组试验让 D1 转身后先停稳。20 个开发停姿中，每个都能找到一种右前脚调整方式，应对该姿态下的 24 种相位。不同停姿可以用不同调整。要单独研究信息的价值，需要找到两种情形：各自知道状态时都能成功，读数相同却找不到共同选择。

<a id="zh-precision"></a>

### 怎样判断两次经历能否被分辨？

从静止开始，向两个相反方向施加横向激励，持续 50 个控制周期，共 1 秒。随后两次试验都给出相同的两帧关节目标。这样得到一对运动历史。受限的选脚器只能看到最后两次读数和对应指令，更早的指令被刻意隐藏。

#### 真实状态不同，读数仍可能相同

例如真实位置分别为 1 和 4 毫米。若测量误差允许 ±2 毫米，两次都可能读到 2 毫米。试验要求两帧中每个分量的误差区间都相交。误差可逐次变化，考察的是最坏情形，尚未用实机噪声分布校准。

| 观测量 | 单边允许误差 | 观测量 | 单边允许误差 |
| --- | --- | --- | --- |
| 机身位置 | 2 mm | 机身姿态 | 0.006 rad |
| 线速度 | 0.015 m/s | 角速度 | 0.05 rad/s |
| 关节角 | 0.010 rad | 关节角速度 | 0.15 rad/s |

#### 迈上一级需要满足哪些条件？

1. **选脚**  立即选一只脚先抬。选定之后，仍允许反馈控制。
2. **卸载 · 80 毫秒**  先抬脚的载荷降至 1 牛以下，抬高至少 5 毫米，其余三脚仍各承重 5 牛以上。还须检查机身运动和下文三项精度要求。
3. **登阶 · 1.62 秒**  前移至少 0.24 米，前脚上第 8 级，后脚上第 7 级，最后 0.40 秒四脚站稳。先抬的脚不能又踩回原踏面承重。

停稳阶段还要求速度低于 0.12 米/秒、角速度低于 0.55 弧度/秒。碰撞、关节速度、力矩和内部行程检查仍然生效。每对中的两次试验都成功才计通过。

<a id="zh-bound"></a>

### 没试遍所有控制器，为什么能排除一种抬脚选择？

把剩下三只脚想成一个支撑三角形。选其中两个接触点的连线为轴，通过轴线的力对它没有力矩。第三只脚仍要承重，而机身、瓶子和水绕这根轴已经有一定角动量。若起点就太接近上限，抬脚后可能来不及把角动量控制在规定范围内。

| 卸载要求 | 阈值 | 在 80 毫秒内的含义 |
| --- | --- | --- |
| 末端角动量 h | 0.040 N·m·s | 结束时，沿指定轴的角动量投影绝对值上限。 |
| 平均位移 d | 0.75 mm | 系统质心水平位移的时间平均向量长度。 |
| 支撑力矩下限 r | 0.50 N·m | 沿规定方向的平均非重力力矩下限，用角冲量平衡与接触测量交叉核对。 |

#### 先看符号，再看公式

对每只候选脚 j 和每段隐藏历史 z，计算结束时有向角动量超过正向上限的最小可能值 K。若 K 大于 0.0001 牛·米·秒，之后再怎样反馈，也无法同时满足这些条件。其余格子只能说尚未排除，能否成功还要另做仿真。

<details>
<summary>展开推导与适用条件</summary>

每种抬脚选择都在释放时刻确定一根空间单位轴 eⱼ，此后轴线固定，正向由支撑点决定。H 为系统角动量在该轴上的投影，G 为重力矩，M 为总质量，g 为重力加速度。时间 T 内，平均重力矩的变化可由质量、轴向和允许的质心位移给出上界。

$$
a_j=M\lVert e_j\times g\rVert,\qquad T=0.080\ \mathrm{s}
$$

$$
H_j(T,z)\ge H_j(0,z)+T\,[G_j(0,z)+r-a_j d]
$$

$$
K_j(z)=H_j(0,z)-h+T\,[G_j(0,z)+r-a_j d]
$$

$$
D=\max\!\left(0,\min_j\max_z K_j(z)\right)
$$

角动量的变化等于角冲量。对力矩积分，将平均支撑力矩的下限记为 r，再扣除重力矩可能产生的最大降幅。先对一只脚取两段历史里较坏的值，再从四只脚中选最有利的一只。

若 D 超过容差，每只脚至少在一种情形下被排除。面对一个合法的共同读数，确定性规则只能选同一只脚，因而无法保证两种情形都通过。两组可行脚互不相交时，即使随机选脚，最坏情形下成功概率也至多为一半。此结论只适用于这里规定的动作、时限和观测条件。

</details>

**第 321 号样本，步长为 5 毫秒。表中下界单位为牛·米·秒。**

| 历史 | 右前 | 左前 | 右后 | 左后 |
| --- | --- | --- | --- | --- |
| A | -0.09503 | +0.05318 | -0.07129 | +0.07694 |
| B | +0.03797 | -0.08369 | +0.06559 | -0.05607 |

默认展示第 321 号样本，步长 5 毫秒。历史 B 中，右前脚的下界为 +0.03797 牛·米·秒。历史 A 中，左前脚的下界为 +0.05318。两只后脚也各有一行被排除。实际仿真里，A 先抬右前脚、B 先抬左前脚，两次都成功。这对样本的排除余量接近 328 对中的中位数。

<a id="zh-tests"></a>

### 到底是哪一条信息起了作用？

对这组特意构造的激励，只需回看稍早的一条指令。若 60 毫秒前右前髋外展目标角大于 0.106 弧度，先抬右前脚，否则就先抬左前脚。两种步长下，各 1,536 段历史的判断都与按液体速度方向选脚一致。换成任意外来扰动，这条规律仍需重新检验。

#### 判据一变，答案也变

| 立即选脚，每组 768 对 | 只看登阶 | 再查卸载 | 再查精度 |
| --- | --- | --- | --- |
| 保留旧指令，5 毫秒 | 768 | 499 | 483 |
| 固定右前脚，5 毫秒 | 768 | 656 | 0 |
| 固定左前脚，5 毫秒 | 190 | 93 | 0 |
| 保留旧指令，2.5 毫秒 | 768 | 573 | 572 |
| 固定右前脚，2.5 毫秒 | 768 | 733 | 0 |
| 固定左前脚，2.5 毫秒 | 768 | 408 | 0 |

> **这张表说明什么**
> 固定先抬右前脚，每一对都能迈上一级。即使加上卸载接触检查，通过数还多于记忆方案。只有再加三项精度条件后，固定选脚才全部失败。因此，现实任务为什么需要这么高的精度，是这项研究必须回答的问题。

#### 推迟选脚，能否绕开眼前的两难？

| 在 80 毫秒卸载之前 | 5 毫秒 | 2.5 毫秒 | 两种均通过 |
| --- | --- | --- | --- |
| 立刻按旧指令选脚 | 483 | 572 | 357/768 |
| 维持 40 毫秒，读取横滚角速度 | 453 | 526 | 366/768 |
| 先调整 80 毫秒，固定抬右前脚 | 519 | 563 | 427/768 |

等 40 毫秒，是让两次运动的差别更容易从机身读数中看出来。先调 80 毫秒，则让两次试验都做同一段四脚支撑动作，先改变受力状态，再统一抬右前脚。后者多用了 80 毫秒。两种方法共同通过 198 对，也各有对方没能通过的样本。

固定准备动作通过的 427 对中，有 411 对在各自连续回放的起点就存在冲突。其中只有 181 对与原来 328 对的激励编号重合，进一步核对机械输入，完全一致的只有 51 对。两项统计来自不同试验，不能直接相减当作提升幅度。

<details>
<summary>是不是等水静下来就行？</summary>

这 411 对在选脚时，等效液体的横向相对速度绝对值平均仍有 0.317 米/秒。排除下界平均降低约 0.081 牛·米·秒，其中相对液体运动贡献约 0.018。主要变化来自整个系统的角动量，水还在晃。

</details>

<details>
<summary>观看另一组 0.48 秒准备动作试验</summary>

这是更早的一组 5 毫秒步长试验，准备时间更长，评分规则也不同。后两段每个时刻的 12 个目标关节角都相同，电机局部反馈仍然工作。

▶ [直接起步，失败示例。](step-direct.webm)

▶ [先调整 0.48 秒，成功。](phase-0.webm)

▶ [液体初始运动方向相反，执行相同目标，成功。](phase-4.webm)

旧方案连续迈三级时，512 次压力回放只成功 160 次，且全部触及内部行程限制。这几段录像只用来说明准备动作的思路。

</details>

<a id="zh-robust"></a>

### 什么条件一变，结论就不成立？

#### 把同一块质量锁住，再放一遍相同指令

| 两种步长均满足，共 768 对 | 可运动 | 锁定 |
| --- | --- | --- |
| 力学条件排除全部共同选择 | 768 | 468 |
| 两组读数范围相交 | 712 | 0 |
| 同时满足且各自实际迈步成功 | 329 | 0 |

即使锁住质量，两个状态也可能需要不同动作。关键差异在于能否看出来。按原误差范围，锁定组仅凭机身速度就能分清所有样本。内部质量活动后，同样的指令造成的差别反而更难从机身上辨认。

#### 改变传感器误差假设

| 误差倍率 | 晃水组，读数重叠且无共同选择 | 锁定组 |
| --- | --- | --- |
| 0.50× | 0 | 0 |
| 0.75× | 0 | 0 |
| 1.00× | 712 | 0 |
| 1.25× | 764 | 0 |
| 1.50× | 767 | 18 |
| 2.00× | 768 | 468 |

所有允许误差缩小四分之一，样本里的歧义就消失了。误差放大一倍，锁定组也出现歧义。要把结论用于真实 D1，首先要实测关节和机身信号的误差与时序。

#### 再看三项力学阈值的影响

固定观测误差，分别改变角动量上限、允许漂移和支撑力矩下限。只有整个范围内结论都成立，样本才计入。另外两项检验分别删去液体相对横向速度的贡献，或把它反向。两项都只改计算项，瓶子本身没有改变。

| 变化范围 | 排除共同选择 | 且分别成功 | 另通过两项速度检验 |
| --- | --- | --- | --- |
| ±0% | 712 | 329 | 328 |
| ±5% | 712 | 319 | 290 |
| ±10% | 712 | 304 | 169 |
| ±15% | 712 | 282 | 28 |
| ±20% | 712 | 248 | 0 |
| ±30% | 697 | 171 | 0 |
| ±40% | 464 | 45 | 0 |
| ±50% | 53 | 0 | 0 |

> **变化 ±20% 后还剩什么**
> 仍有 248 对排除了共同选脚，且知道区别后各自都能迈步成功。其中 5 对通过删除速度项检验，1 对通过反向检验，两组没有交集。选脚冲突的证据较强，若进一步断言冲突就来自水的横向速度，证据则脆弱得多。

<a id="zh-adaptive"></a>

### 什么时候值得引入负载预测？

FLAP 通过预测关节接下来的运动来调整力矩。这里先问一个更靠前的问题：在投入算力做预测前，能否记住一条旧指令、等待读数分开，或先做一段两种情形都适用的准备动作？

早期试验比较了固定动作修正和受 FLAP 启发的本地自适应控制器。每个阶段先用 8 个状态调参，再换 16 个状态，每个施加 8 种相位。每种组合重复两次，都成功才计入。两套控制器用同一水瓶模型，都不直接读取液体相位。

| 控制方式 | 制动 /128 | 制动全相位 /16 | 再次入梯 /128 |
| --- | --- | --- | --- |
| 原控制器 | 74 | 4 | 3 |
| 固定修正 | 77 | 5 | 8 |
| 本地自适应 | 98 | 8 | 1 |
| 两者结合 | 92 | 4 | 1 |

自适应组制动成功次数更多。固定修正组再次入梯多成功 7 次，但差异只来自 4 个起始状态。入梯时，没有任何方法能在某个起点上通过全部相位。本地版本采用 50 赫兹岭回归预测，经位置接口施加至多 ±2 牛·米的修正，预测模型与控制频率都和论文不同。这些结果无法判定本方法与原版 FLAP 孰优。

> **后续研究建议**
> 建议保留这个有条件的问题。先找出确实需要精细卸载的送货场景，实测传感误差，再统计日常爬楼中冲突出现的频率。让准备动作、短时记忆和预测控制在同一时限下比较。若一段通用动作已能按时完成任务，这些情形就没有加装传感器的必要。

<a id="zh-papers"></a>

### 相关论文解决了什么

#### 为什么能用活动质量块近似晃动的水

[Analytical Representation of Lateral Sloshing by Equivalent Mechanical Models](https://ntrs.nasa.gov/citations/19670006562) · Dodge · NASA SP-106 · 1966

用等效振子可以近似液体晃动产生的部分力和力矩。只把水的重量加在瓶身上，会漏掉随时间振荡的反力。 两轴等效模型便于做力学推导，系数仍需用实际瓶子标定。

#### 多装一个传感器，能测到什么

[Observing Liquid Sloshing Based on a Multi-Degree-of-Freedom Pendulum Model and Free Surface Fluctuation Sensor](https://pmc.ncbi.nlm.nih.gov/articles/PMC10648129/) · Qi 等 · Sensors 2023

论文把多自由度摆模型与液面传感器配合使用，通过液面高度和倾角变化估计晃动状态。 可用独立测量校准晃动模态，并验证假设中的状态差异能否观测到。

#### 预测关节响应，提前补偿

[Learning Forward Looking Adaptation to Dynamic Payloads for Quadruped Locomotion via Physics-Informed Neural Networks](https://hcrlab.gitlab.io/project/flap/) · Youngquist & Zhang · ICRA 2026

FLAP 用融入物理约束的模型预测关节状态，提前调整力矩。实机演示包括携带 5 升液体的户外行走。 预测是解决办法之一。公平比较时，应让它与短时记忆、统一准备动作享有相同时限。

#### 相同观测为何限制决策

[The Complexity of Synthesizing Uniform Strategies](https://arxiv.org/abs/1303.0798) · Maubert, Pinchinat & Bozzelli · 2013

该工作讨论不同历史之间的策略一致性。若策略只能看到观测，它能做出的区分就受观测信息限制。 若两段历史允许出现相同观测，确定性的选脚规则就只能给出同一结果。

#### 观测失效后还能保证什么

[Eyes-Closed Safety Kernels: Safety for Autonomous Systems Under Loss of Observability](https://arxiv.org/abs/2005.07144) · Laine, Chiu & Tomlin · 2020

作者把观测失效后的决策写成动态博弈，研究在看不到部分状态时，系统从哪些初态出发仍可维持安全。 D1 试验只限制选脚瞬间可见的信息，电机内环仍然工作。

#### 能否主动让差异显现

[Active Model Discrimination with Applications to Fraud Detection in Smart Buildings](https://web.eecs.umich.edu/~necmiye/pubs/HarirchiYJO_ifac17.pdf) · Harirchi 等 · IFAC 2017

通过选择输入，让不同候选模型产生可以区分的输出。原论文用建筑系统说明这一思想。 先准备一下，可能让读数更易分辨，也可能直接改变受力状态。现有试验只能部分区分两者。

链接指向原文、预印本或作者项目页。文中的 D1 成绩均来自本项目仿真。

<a id="zh-evidence"></a>

### 核对试验与计算

配对编号从 0 到 767，表示各实验共用的激励波形。编号相同不代表物理状态完全相同。力学余量表每行对应一对样本在一种物理步长下的结果。历史 1、2 分别对应上方交互表中的 A、B。

[768 对试验](pairs.csv) · [1,536 行力学余量](foot-margins.csv) · [101 档精度范围](sensitivity.csv)

#### 从建模到测量

[瓶体](../shared/bottle.py) · [激励历史](method/excitation.py) · [观测误差](method/observation_audit.py) · [抬脚力学](method/lift_theory.py) · [接触检查](method/catch_test.py) · [下界与敏感性](method/decision_gap.py) · [延迟决策](method/wait_window.py)

图表读取随附的本地记录。重新运行原实验还需仿真环境和完整状态存档。结论仅适用于所测激励波形、一种液体近似和一套楼梯几何。

以上均为仿真证据，实机验证尚未完成。 · [返回顶部](#start)
