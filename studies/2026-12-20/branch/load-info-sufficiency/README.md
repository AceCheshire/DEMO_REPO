<a id="start"></a>

# D1 · Water in a fixed bottle

[English](#en) · [中文](#zh) · [Interactive HTML / 交互报告](index.html)

Download the folder and open `index.html` locally for the interactive version. GitHub displays the HTML source.
下载完整目录，在本地打开 `index.html` 即可使用交互版。GitHub 网页直接显示下方图文。

<a id="en"></a>

## Choosing the first foot under a moving water load

[Home](../../README.md#en) · [All studies](../README.md#en) · [Speed](../speed/README.md#en) · [Fixed load](../balance/README.md#en) · [Bottle in a basket](../basket-bottle/README.md#en) · [Restart](../midway-recovery/README.md#en)

**Abstract**  We simulated an Agibot D1 quadruped paused on stairs with a partly filled bottle fixed to its back. We compared 768 pairs of trials in which the water moved differently before the first step. In 329 pairs, the two trials required different first feet under the specified motion limits. A controller using an earlier command completed both trials in each of those pairs. We also tested whether a brief pause before stepping improved the outcome.

<img src="pair.jpg" alt="Fixed bottle · equivalent liquid motion" width="570">

| Paired disturbances | Similar readings, no shared foot choice | Both trials passed using earlier commands | Pairs remaining after two velocity checks |
| --- | --- | --- | --- |
| 768 | 712 | 329 | 328 |

[01 Introduction](#en-intro) · [02 Physical model](#en-physics) · [03 Route comparison](#en-mission) · [04 Immediate step](#en-precision) · [05 Preparation](#en-prepare) · [06 Sensitivity](#en-robust) · [07 Adaptive control](#en-adaptive) · [08 Discussion](#en-discussion) · [09 Limitations](#en-limitations) · [10 Conclusion](#en-conclusion) · [11 Data and code](#en-evidence) · [12 References](#en-comparison)

<a id="en-intro"></a>

### 01 A first step with a moving load

D1 stands with its front feet on tread seven and rear feet on tread six. Its body has slowed, yet water can still move sideways inside a bottle fastened to its back. If two runs leave the water moving in opposite directions, the same leg may be easy to unload in one run and difficult to unload in the other.

We studied three ways to start. The controller can commit to a foot immediately, consult a recent command to infer the load state, or spend time adjusting its stance with all four feet down. The first decision changes which three feet must support the robot during liftoff.

<a id="en-physics"></a>

### 02 Bottle and liquid model

The shell is attached to D1. We represent the part of the water that moves relative to the shell by a mass on a damped spring along two horizontal axes. The mass continues to move after braking and exerts a force on the bottle as it changes direction.

| Quantity | Value | Interpretation |
| --- | --- | --- |
| Bottle and fill | 2 L · 40% | 0.80 kg water plus 0.15 kg shell. |
| Moving mode | ≈ 0.367 kg | Part of the water mass can move along two axes. The rest moves with the bottle. |
| Natural frequency | 16.13 rad/s | About 2.57 cycles per second or 0.39 s per cycle. |
| Damping and travel | 0.06 · ±39 mm | Certification excludes excursions reaching 38.9 mm. |

<details>
<summary>Equivalent mass dynamics</summary>

$$
\ddot q+2\zeta\omega_0\dot q+\omega_0^2 q=-a_{\mathrm{base}}
$$

For one axis under pure translation, q is the liquid mode’s displacement relative to the bottle. An acceleration of the bottle drives q in the opposite direction. The spring pulls it back and the damper dissipates motion. The mounted model also moves with the rotating base.

The moving mass is part of the stated 0.95 kg total. The illustrated surface is a visualization of a mechanical approximation.

</details>

The two clips show opposite phases of an earlier fixed-target run. The shell stays on the robot in both. In the separate basket study the entire bottle can move relative to the carrier.

▶ [Earlier fixed-target example · phase 0. Watch the liquid motion relative to the shell.](phase-0.webm)

▶ [Same earlier test · phase 4. These clips illustrate a phase difference. The numerical pairs below come from a later test.](phase-4.webm)

[Compare the bottle in a basket](../basket-bottle/README.md#en)

<a id="en-mission"></a>

### 03 Experiment 1 · Water motion over a full route

On a delivery route, the water in a partly filled bottle shifts as the robot climbs, brakes and turns. We separated the effect of carrying the bottle from the effect of its contents moving. We compared three load conditions on the same 128 simulated starts. D1 carried no bottle, a bottle with its internal mass locked, or a bottle with the same mass free to move. We used the original walking and stair controllers and a 5 ms physics step. After the first landing a replay restored the physical state for the turn and return flight.

| Milestone · /128 | Unloaded | Locked | Moving water |
| --- | --- | --- | --- |
| Stood up | 128 | 128 | 128 |
| Stable handoff | 126 | 105 | 85 |
| Reached tread 14 | 110 | 69 | 59 |
| Stopped on landing | 101 | 57 | 58 |
| Completed turn | 97 | 39 | 46 |
| First return tread | 17 | 6 | 5 |
| All feet reached the top | 4 | 0 | 0 |

Allowing the water to move reduced stable transfers from 105 to 85. By the first landing the counts were 57 and 58. The main loss on the return flight occurred even in the unloaded case, where only 17 of 128 starts reached the first return tread.

#### 3.1 A controlled turn from rest

To isolate the first movement after a pause we also tested 20 stopped turning poses with 24 imposed phases of the water per pose. For each pose, at least one adjustment with the right front leg worked across all 24 phases. We next narrowed the decision to an immediate step with an explicit release deadline.

<a id="en-precision"></a>

### 04 Experiment 2 · Immediate foot choice

After an abrupt stop, two robots can appear equally still while the water in their bottles is moving in opposite directions. We tested whether the same foot could lift first in both cases within the time and motion limits. For each of 768 pairs we started D1 at rest on two adjacent treads. We drove it sideways in opposite directions for 50 control periods, lasting one second, then issued identical joint targets for two frames. A restricted controller could inspect only those two frames. Each pair was evaluated at 5 ms and 2.5 ms physics steps.

#### 4.1 Observation overlap

Two states can give the same reading when their measurement intervals overlap. For instance, positions of 1 mm and 4 mm can both give a reading of 2 mm with a ±2 mm error bound. We required overlap for every measured component in both frames.

| Measured component | Error each way | Measured component | Error each way |
| --- | --- | --- | --- |
| Base position | 2 mm | Base orientation | 0.006 rad |
| Linear velocity | 0.015 m/s | Angular velocity | 0.05 rad/s |
| Joint angle | 0.010 rad | Joint speed | 0.15 rad/s |

#### 4.2 Release and ascent criteria

1. **Choose**  Commit to one of four first feet immediately. After commitment the controller can use feedback.
2. **Release · 80 ms**  The lifted foot must unload below 1 N and rise at least 5 mm. The other three stay above 5 N. Check body motion and the three precision limits below.
3. **Ascend · 1.62 s**  Advance ≥ 0.24 m and hold front feet on 8 and rear feet on 7 for the last 0.40 s. The released foot must avoid reloading its old tread.

The final hold also requires speed below 0.12 m/s and angular speed below 0.55 rad/s. Collision, joint, torque and internal travel checks remain enabled. Each pair must pass with both histories.

<a id="en-bound"></a>

#### 4.3 Checking each candidate foot

When one foot lifts, the other three form a support triangle. About the line through two supporting feet, their contact forces have zero moment. The third foot must supply support while the angular momentum of the robot, bottle and water changes. This gives a lower bound on the final momentum for each proposed first foot.

| Release requirement | Limit | Meaning over 80 ms |
| --- | --- | --- |
| Terminal angular momentum h | 0.040 N·m·s | Maximum absolute projection at the end. |
| Mean displacement d | 0.75 mm | Norm of the average horizontal centre-of-mass shift from its starting point. |
| Support reserve r | 0.50 N·m | Minimum mean non-gravity moment in the prescribed direction, checked by impulse balance and contact measurements. |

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

If D exceeds the tolerance, every immediate choice is excluded for at least one history. At an admissible shared reading, a deterministic decision must choose the same foot. No such rule guarantees success for both. With disjoint feasible sets, even a randomized rule has worst-case success at most one half on that pair.

</details>

#### 4.4 An example of two different first feet

In the diagrams, FR and FL indicate the front right and front left feet. RR and RL indicate the rear right and rear left. A positive excess above the tolerance rules a foot out. The replay checks whether the remaining choice completes the step.

**Pair 321 at 5 ms. Lower bounds in N·m·s**

| History | FR | FL | RR | RL |
| --- | --- | --- | --- | --- |
| A | -0.09503 | +0.05318 | -0.07129 | +0.07694 |
| B | +0.03797 | -0.08369 | +0.06559 | -0.05607 |

Start with pair 321 at 5 ms. The worst margin for front right is +0.03797 N·m·s in history B. Front left is excluded by +0.05318 in A. The rear feet are also excluded in at least one row. The informed controller actually succeeded with front right in A and front left in B. This example is near the median margin among the 328 pairs.

<a id="en-tests"></a>

#### 4.5 Measured outcomes with and without memory

The history-based rule read one command from 60 ms earlier. It selected the front right foot when the right hip abduction target exceeded 0.106 rad, and the front left otherwise. This matched the direction-based liquid velocity rule for all 1,536 histories at both time steps.

| Immediate choice · /768 pairs | Ascent alone | Also clean release | Also precision |
| --- | --- | --- | --- |
| Memory · 5 ms | 768 | 499 | 483 |
| Always FR · 5 ms | 768 | 656 | 0 |
| Always FL · 5 ms | 190 | 93 | 0 |
| Memory · 2.5 ms | 768 | 573 | 572 |
| Always FR · 2.5 ms | 768 | 733 | 0 |
| Always FL · 2.5 ms | 768 | 408 | 0 |

Always lifting the front right foot completed the ascent in all 768 pairs at each physics step. With all three precision criteria enabled, neither fixed foot passed a pair. The memory rule passed 483 pairs at 5 ms and 572 at 2.5 ms, with 357 pairs in common.

Applying the overlap and mechanical tests at both time steps left 712 pairs with no common immediate choice. In 329 of these, the informed controller also completed both motions. Two additional calculations removed or reversed the lateral liquid velocity term. Of the 329 pairs, 328 met both diagnostic criteria.

<a id="en-prepare"></a>

### 05 Experiment 3 · Waiting and preparing to step

A robot that can pause briefly has two options. It can wait for a more informative measurement or move its body on four feet before committing. We compared immediate choice from memory, a 40 ms wait followed by a roll-rate measurement, and an 80 ms preparation followed by lifting the front right foot.

| Before the 80 ms release | 5 ms | 2.5 ms | Pass both |
| --- | --- | --- | --- |
| Choose now with memory | 483 | 572 | 357/768 |
| Hold 40 ms, read roll rate | 453 | 526 | 366/768 |
| Prepare 80 ms, always FR | 519 | 563 | 427/768 |

Across both physics steps the three rules passed 357, 366 and 427 pairs, respectively. Waiting and preparing both succeeded on 198 pairs. Of the 427 pairs that passed after preparation, 411 had an initial conflict in those continuous replays.

<details>
<summary>Residual motion after waiting</summary>

Across those 411 pairs the mean absolute lateral speed of the liquid mode was still 0.317 m/s at commitment. The main change in the bound came from system angular momentum. The relative liquid term contributed about 0.018 N·m·s of a roughly 0.081 N·m·s decrease. The controller changed how the whole robot was moving.

</details>

#### 5.1 Longer preparation in the earlier replay

We also examined a separate 5 ms recording in which the robot had 0.48 s to prepare. This earlier test used the same target sequence for opposite liquid directions and scored the subsequent ascent.

<details>
<summary>Watch a separate 0.48-second preparation experiment</summary>

These older 5 ms demonstrations use a longer preparation and a different success test. The final two videos receive the same twelve joint-angle targets on every tick. Local motor feedback remains active.

▶ [Immediate start · failed example.](step-direct.webm)

▶ [Prepare for 0.48 s · success.](phase-0.webm)

▶ [Opposite initial liquid motion · same targets · success.](phase-4.webm)

Extending that earlier motion to three steps yielded 160 of 512 stress replays. Every three-step replay reached the internal travel limit. The clips demonstrate the idea of preparation only.

</details>

<a id="en-robust"></a>

### 06 Experiment 4 · Mass, sensor errors and release limits

A pair of stops calls for different first feet only if the controller cannot tell the two motions apart and no foot meets the release limits in both. Sensor accuracy and the allowed motion during release both affect this test. To identify the conditions behind the conflict, we changed one feature of the immediate-choice test at a time. Each comparison used the same set of 768 disturbance pairs.

#### 6.1 Locking the moving mass

| Both physics steps · /768 | Moving | Locked |
| --- | --- | --- |
| No common foot survives the bound | 768 | 468 |
| Measurement ranges overlap | 712 | 0 |
| Both conditions and an executed solution per history | 329 | 0 |

With the mass locked and the same commands applied, the bound excluded a shared foot in 468 pairs. At the nominal sensor errors, base velocities distinguished the histories in every locked pair. With water moving, 712 pairs retained overlapping readings.

#### 6.2 Measurement error ranges

| Error scale | Overlap and exclusion · moving | Locked |
| --- | --- | --- |
| 0.50× | 0 | 0 |
| 0.75× | 0 | 0 |
| 1.00× | 712 | 0 |
| 1.25× | 764 | 0 |
| 1.50× | 767 | 18 |
| 2.00× | 768 | 468 |

With all error bounds reduced to 75% of the nominal values, no pair satisfied both overlap and exclusion. Doubling the bounds produced 468 such pairs even with the mass locked.

#### 6.3 Perturbing the three release requirements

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

When each requirement varied independently by up to 20%, 248 pairs retained both exclusion and successful execution from memory. Five satisfied the velocity deletion diagnostic and one the reversal diagnostic across that range, with no overlap.

<a id="en-adaptive"></a>

### 07 Experiment 5 · Braking and return entry

D1 must first shed speed on the landing, then shift its weight to enter the next flight. The water can keep moving across both manoeuvres. A separate controller comparison examined braking and the first step onto the return flight. The local adaptive controller fitted a model of recent motion at 50 Hz and applied a torque correction capped at ±2 N·m through the position interface. We compared it with the original controller, a fixed adjustment and their combined corrections.

Each stage used eight development states for tuning and 16 separate evaluation states with eight phases per state. Each of the 128 combinations required two successful simulation repeats. No controller received a direct measurement of liquid phase.

| Controller | Brake /128 | Brake all phases /16 | Return entry /128 |
| --- | --- | --- | --- |
| Original | 74 | 4 | 3 |
| Fixed adjustment | 77 | 5 | 8 |
| Local adaptive | 98 | 8 | 1 |
| Both | 92 | 4 | 1 |

Local adaptation raised successful braking from 74 to 98 of 128 combinations. At return entry, fixed correction succeeded eight times and local adaptation once. The seven extra successes came from four starting states. None of the four controllers completed return entry across all eight phases for any one state.

<a id="en-discussion"></a>

### 08 Discussion

The same front foot completed the ascent for every pair when scoring movement alone. The need to distinguish histories appeared after adding release precision. A brief preparation changed the momentum of the whole system before liftoff. As a result, the preparation trials could succeed with a fixed foot even while water was moving.

<a id="en-limitations"></a>

### 09 Limitations

The first-foot result depends on the allowed actions, time limits and sensor errors. Reducing each assumed error by 25% left no pair with both overlapping readings and mutually exclusive foot choices. The rule based on earlier commands also depends on the disturbance waveforms we tested.

We modelled one staircase and represented the moving water with a single equivalent mass. The model omits the shape of the real bottle, breaking waves and splashing. Damping, release times and motion thresholds require measurements on a physical robot carrying the bottle.

The waiting and preparation trials add time before release. Of the 411 initial conflicts, 181 share an identifier with the 328 diagnostic pairs and only 51 match all retained mechanical inputs. The locked-mass and velocity checks address different interventions. The turn replay reinitializes contact and planner history.

<a id="en-conclusion"></a>

### 10 Conclusion

With the specified immediate release deadline, earlier commands resolved a foot-choice conflict in 329 of 768 pairs at both physics steps. The time available to prepare and the accuracy of the measurements are central to deciding when extra load sensing is useful.

<a id="en-evidence"></a>

### 11 Data and code

Pair numbers run from 0 to 767. The flags in the pair table refer to waveform identities shared across experiments. The same waveform can lead to different physical states across experiments. Each foot-margin row specifies one integration step for one pair. History 1 is A and history 2 is B in the interactive table.

[768 paired outcomes](pairs.csv) · [1,536 margin rows](foot-margins.csv) · [101 precision ranges](sensitivity.csv)

#### From model to measurement

[Bottle](../shared/bottle.py) · [Motion histories](method/excitation.py) · [Observation limits](method/observation_audit.py) · [Lift mechanics](method/lift_theory.py) · [Contact tests](method/catch_test.py) · [Bound and sensitivity](method/decision_gap.py) · [Delayed decision](method/wait_window.py)

The plots use the local records. Executing the original methods requires the simulation environment and additional recorded states.

<a id="en-comparison"></a>

### 12 Related work and references

#### 12.1 Published experiments

The following studies report results for their own robots and test conditions. Each citation links to the source.

- [FLAP · Fig. 7](https://hcrlab.gitlab.io/project/flap/static/pdf/FLAP_ICRA_2026.pdf#page=7) · **5 L of water over 65.45 m in 88.79 s**  The outdoor course included grass, pavement and a wood-chip incline. The baseline failed at the first terrain transition. FLAP predicted joint states to compensate for disturbances. The test reports no first-foot decision on a staircase.
- [FLAP · Table I](https://hcrlab.gitlab.io/project/flap/static/pdf/FLAP_ICRA_2026.pdf#page=5) · **6 failures in 160 trials, versus 105 for WBIC**  Four payload conditions and four maneuvers were tested on level ground. In the 4 kg condition neither controller failed in 40 attempts. Whether an adaptation helps depends on the disturbance and which outcome is measured.
- [Laine et al. · 2020](https://arxiv.org/abs/2005.07144) · **A shared action with missing observations**  Eyes-Closed Safety Kernels characterizes states from which control can maintain safety despite an unobserved factor. In the D1 study, the controller chooses one of four feet under a deadline and a force limit.

<a id="en-papers"></a>

#### 12.2 Methods and further reading

#### Equivalent mass models for liquid motion

[Analytical Representation of Lateral Sloshing by Equivalent Mechanical Models](https://ntrs.nasa.gov/citations/19670006562) · Dodge · NASA SP-106 · 1966

An equivalent oscillator can reproduce selected forces and moments generated by a moving fluid. A rigidly attached mass misses the oscillatory response. The two-axis model describes the displacement and damping of the moving water along two horizontal directions.

#### Additional sensing for moving loads

[Observing Liquid Sloshing Based on a Multi-Degree-of-Freedom Pendulum Model and Free Surface Fluctuation Sensor](https://pmc.ncbi.nlm.nih.gov/articles/PMC10648129/) · Qi et al. · Sensors 2023

A multi-degree-of-freedom pendulum model is paired with a sensor that observes changes in free-surface height and inclination. An independent motion measurement could calibrate the simulated liquid mode and test whether the assumed differences are observable.

#### Predict the response before compensating

[Learning Forward Looking Adaptation to Dynamic Payloads for Quadruped Locomotion via Physics-Informed Neural Networks](https://hcrlab.gitlab.io/project/flap/) · Youngquist & Zhang · ICRA 2026

FLAP predicts joint states with a physics-informed model and applies anticipatory torque corrections. Its physical demonstrations include a five-liter liquid payload. A predictor is one possible response. Test it against one old command and a common preparation under equal time budgets.

#### Decision making under identical observations

[The Complexity of Synthesizing Uniform Strategies](https://arxiv.org/abs/1303.0798) · Maubert, Pinchinat & Bozzelli · 2013

The authors formalize restrictions on strategies across related histories. A strategy that sees only observations must respect what those observations can distinguish. If two histories allow the same observations, the selected foot must agree for a deterministic rule.

#### Planning under observation loss

[Eyes-Closed Safety Kernels: Safety for Autonomous Systems Under Loss of Observability](https://arxiv.org/abs/2005.07144) · Laine, Chiu & Tomlin · 2020

The authors formulate loss of observability as a game and characterize starting conditions from which one can maintain safety despite the unobserved factor. The D1 test specifies what feedback is missing at commitment. The inner servo is still active.

#### Acting to distinguish hypotheses

[Active Model Discrimination with Applications to Fraud Detection in Smart Buildings](https://web.eecs.umich.edu/~necmiye/pubs/HarirchiYJO_ifac17.pdf) · Harirchi et al. · IFAC 2017

A deliberately chosen input can separate the possible outputs of rival models. The original example concerns building systems. Waiting for a clearer reading and changing the mechanical state are two reasons a preparation can help. The tests separate these effects only partially.

[Back to top](#start)

---

<!-- lang: zh-CN -->

<a id="zh"></a>

## 瓶内水晃动时的起步选脚

[首页](../../README.md#zh) · [分支总览](../README.md#zh) · [提速](../speed/README.md#zh) · [固定偏载](../balance/README.md#zh) · [篮中的水瓶](../basket-bottle/README.md#zh) · [中途再起步](../midway-recovery/README.md#zh)

**摘要**  我们把一只没有装满水的瓶子固定在四足机器人 D1 背上，让它在仿真的楼梯中段停下，再重新起步。实验共设 768 对试验，每对中两次试验的水体晃动过程不同。在给定的观测误差和离地要求下，有 329 对试验需要选择不同的起步脚，控制器借助此前的指令，两次都能顺利迈步。我们还考察了起步前多留一点准备时间的效果。

| 成对施加的扰动 | 读数相近却无法选同一只脚 | 借助历史指令两次都成功 | 再经两项速度检查后保留的配对 |
| --- | --- | --- | --- |
| 768 | 712 | 329 | 328 |

[01 研究背景](#zh-intro) · [02 物理模型](#zh-physics) · [03 全程对照](#zh-mission) · [04 立即选脚](#zh-precision) · [05 起步准备](#zh-prepare) · [06 敏感性分析](#zh-robust) · [07 自适应控制](#zh-adaptive) · [08 讨论](#zh-discussion) · [09 局限性](#zh-limitations) · [10 结论](#zh-conclusion) · [11 数据与代码](#zh-evidence) · [12 参考文献](#zh-comparison)

<a id="zh-intro"></a>

### 01 负载仍在运动时的第一步

D1 在楼梯中段停下，前脚踩在第七级，后脚踩在第六级。机身已经减速，背上瓶子里的水却可能仍在横向晃动。假如两次停步后水的运动方向相反，同一条腿在一种状态下很容易卸力，在另一种状态下就可能很难抬起。

我们研究三种起步方式。控制器可以立即选脚，可以回看之前的控制指令推断负载状态，也可以先保持四脚着地，花一点时间调整姿态。选定起步脚后，其余三只脚就要在抬脚期间支撑机器人。

<a id="zh-physics"></a>

### 02 瓶身与液体模型

瓶身固定在 D1 背上。对于能相对瓶身运动的那部分水，我们用一个可沿两个水平轴运动的弹簧阻尼质量块近似。制动后，质量块仍会继续运动，在改变方向时对瓶身施加作用力。

| 参数 | 取值 | 含义 |
| --- | --- | --- |
| 容积与装水量 | 2 L · 40% | 水重 0.80 千克，瓶壳重 0.15 千克。 |
| 等效运动质量 | ≈ 0.367 kg | 从水的总质量中划出一部分，允许它沿两个方向移动，其余随瓶身运动。 |
| 固有频率 | 16.13 rad/s | 每秒约 2.57 个周期，一个周期约 0.39 秒。 |
| 阻尼比与行程 | 0.06 · ±39 mm | 严格试验剔除位移达到 38.9 毫米的情况。 |

<details>
<summary>等效质量块的动力学</summary>

$$
\ddot q+2\zeta\omega_0\dot q+\omega_0^2 q=-a_{\mathrm{base}}
$$

只考虑沿一个方向平移时，q 表示等效质量块相对瓶身的位移。瓶身加速，质量块便相对它向反方向运动。弹簧把它拉回，阻尼让振动逐渐减弱。安装在机器人上后，坐标系还会随机身转动。

活动质量已包含在 0.95 千克总重内。画面中的液面是力学近似的示意。

</details>

两段录像展示早期固定目标实验中两种相反的晃动相位。两次试验都将瓶身固定在机背上。另一组载物篮实验则允许整个瓶子相对篮子运动。

▶ [早期固定目标试验，相位 0。观察瓶内等效液面相对瓶身的运动。](phase-0.webm)

▶ [同一早期试验，相位 4。画面用来解释相位差。下方用于计算的配对数据来自后续试验。](phase-4.webm)

[对照篮中的水瓶](../basket-bottle/README.md#zh)

<a id="zh-mission"></a>

### 03 实验一 · 全程登阶中的液体运动

上楼送水时，登阶、制动和转弯都会让瓶中的水晃动。我们把背负水瓶带来的变化和瓶内水晃动带来的变化分开考察。我们从相同的 128 个起点分别测试空载、锁定瓶内质量块和允许质量块运动三种情况。后两组总质量相同。实验沿用原有的行走和登阶控制器，物理步长为 5 毫秒。到达第一段平台后，回放程序恢复物理状态，继续测试转弯和进入第二段楼梯的过程。

| 到达阶段，每组 128 次 | 空载 | 锁定 | 晃水 |
| --- | --- | --- | --- |
| 起立 | 128 | 128 | 128 |
| 平稳交接 | 126 | 105 | 85 |
| 到达第一段第 14 级 | 110 | 69 | 59 |
| 平台停稳 | 101 | 57 | 58 |
| 完成折返 | 97 | 39 | 46 |
| 踏上第二段楼梯首级 | 17 | 6 | 5 |
| 四脚均曾登顶 | 4 | 0 | 0 |

允许水晃动后，稳定交接从 105 次降到 85 次。到第一段平台时，两组停稳次数却很接近，分别为 57 次和 58 次。进入第二段楼梯是各组共同的难点。即使空载，128 个起点中也只有 17 次踏上第二段的第一级。

#### 3.1 从静止开始的转身对照

为了单独观察停步后的第一个动作，我们另取 20 个静止的转身姿态，每个姿态施加 24 种水的初始相位。每个姿态都能找到一种适用于全部 24 种相位的右前腿调整方式。接下来，我们把动作限定为立即迈出一步，并规定足端离地的时限。

<a id="zh-precision"></a>

### 04 实验二 · 立即选脚

急停后，即使两次试验中的机身看起来同样平稳，瓶内的水也可能朝相反方向运动。我们限定了抬脚时间，考察两次试验中先迈同一只脚能否都满足离地要求。我们构造 768 对试验。每对都从前后脚分处相邻两级台阶的静止姿态开始，沿相反方向施加横向激励，持续 50 个控制周期，共一秒。随后两次试验连续两帧使用相同的关节目标。受限控制器只能读取这两帧。每对试验都以 5 毫秒和 2.5 毫秒两种物理步长评估。

#### 4.1 观测范围重叠

两个状态的测量区间有重叠，就可能产生相同读数。例如，位置分别为 1 毫米和 4 毫米，若误差允许达到正负 2 毫米，两次都可能读到 2 毫米。判定一对试验难以区分时，我们要求两帧中每个分量的测量区间都重叠。

| 观测量 | 单边允许误差 | 观测量 | 单边允许误差 |
| --- | --- | --- | --- |
| 机身位置 | 2 mm | 机身姿态 | 0.006 rad |
| 线速度 | 0.015 m/s | 角速度 | 0.05 rad/s |
| 关节角 | 0.010 rad | 关节角速度 | 0.15 rad/s |

#### 4.2 足端离地与上阶判据

1. **选脚**  立即选一只脚先抬。选定之后，仍允许反馈控制。
2. **卸载 · 80 毫秒**  先抬脚的载荷降至 1 牛以下，抬高至少 5 毫米，其余三脚仍各承重 5 牛以上。还须检查机身运动和下文三项精度要求。
3. **登阶 · 1.62 秒**  前移至少 0.24 米，前脚上第 8 级，后脚上第 7 级，最后 0.40 秒四脚站稳。先抬的脚不能又踩回原踏面承重。

停稳阶段还要求速度低于 0.12 米/秒、角速度低于 0.55 弧度/秒。碰撞、关节速度、力矩和内部行程检查仍然生效。每对中的两次试验都成功才计通过。

<a id="zh-bound"></a>

#### 4.3 逐足检查可行性

抬起一只脚后，其余三只脚形成支撑三角形。以两个支撑点之间的连线为轴，这两处接触力对该轴的力矩为零。第三只脚需要继续提供支撑，同时机器人、瓶子和水组成的系统还在改变角动量。由此可以为每种起步选择计算离地结束时的角动量下界。

| 卸载要求 | 阈值 | 在 80 毫秒内的含义 |
| --- | --- | --- |
| 末端角动量 h | 0.040 N·m·s | 结束时，沿指定轴的角动量投影绝对值上限。 |
| 平均位移 d | 0.75 mm | 系统质心水平位移的时间平均向量长度。 |
| 支撑力矩下限 r | 0.50 N·m | 沿规定方向的平均非重力力矩下限，用角冲量平衡与接触测量交叉核对。 |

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

若 D 超过容差，每只脚至少在一种情形下被排除。面对一个合法的共同读数，确定性规则只能选同一只脚，因而无法保证两种情形都通过。两组可行脚互不相交时，即使随机选脚，最坏情形下成功概率也至多为一半。

</details>

#### 4.4 一对需要不同起步脚的试验

图中 FR、FL 分别指右前脚和左前脚，RR、RL 分别指右后脚和左后脚。超出容差的正值可以排除相应的脚。剩余选择能否完成上阶，再用回放检查。

**第 321 号样本，步长为 5 毫秒。表中下界单位为牛·米·秒。**

| 历史 | 右前 | 左前 | 右后 | 左后 |
| --- | --- | --- | --- | --- |
| A | -0.09503 | +0.05318 | -0.07129 | +0.07694 |
| B | +0.03797 | -0.08369 | +0.06559 | -0.05607 |

默认展示第 321 号样本，步长 5 毫秒。历史 B 中，右前脚的下界为 +0.03797 牛·米·秒。历史 A 中，左前脚的下界为 +0.05318。两只后脚也各有一行被排除。实际仿真里，A 先抬右前脚、B 先抬左前脚，两次都成功。这对样本的排除余量接近 328 对中的中位数。

<a id="zh-tests"></a>

#### 4.5 使用历史指令与固定选脚的结果

历史策略读取 60 毫秒前的一条指令。若右前髋外展目标角大于 0.106 弧度，就选择右前脚，否则选择左前脚。在两种物理步长下，这条规则对全部 1,536 段历史的选择都与依据水的运动方向选脚一致。

| 立即选脚，每组 768 对 | 只看登阶 | 再查卸载 | 再查精度 |
| --- | --- | --- | --- |
| 保留旧指令，5 毫秒 | 768 | 499 | 483 |
| 固定右前脚，5 毫秒 | 768 | 656 | 0 |
| 固定左前脚，5 毫秒 | 190 | 93 | 0 |
| 保留旧指令，2.5 毫秒 | 768 | 573 | 572 |
| 固定右前脚，2.5 毫秒 | 768 | 733 | 0 |
| 固定左前脚，2.5 毫秒 | 768 | 408 | 0 |

固定先抬右前脚时，两种物理步长下的 768 对试验都完成了上阶。加上三项精度要求后，固定选右前脚或左前脚都没有一对通过。历史策略在 5 毫秒下通过 483 对，在 2.5 毫秒下通过 572 对，两组共同通过 357 对。

在两种步长下同时检查观测重叠和力学约束，共有 712 对找不到共同可行的即时选择。其中 329 对在利用历史信息后，两种状态都实际完成了动作。随后在计算中分别去掉或反转液体横向速度项，329 对里有 328 对同时满足这两项诊断要求。

<a id="zh-prepare"></a>

### 05 实验三 · 等待与起步准备

如果允许稍作停留，D1 可以等到观测更容易区分，也可以在四脚仍然支撑身体时先调整姿态。我们比较三种方法：利用记忆立即选脚、等待 40 毫秒后读取横滚角速度，以及先准备 80 毫秒再固定抬右前脚。

| 在 80 毫秒卸载之前 | 5 毫秒 | 2.5 毫秒 | 两种均通过 |
| --- | --- | --- | --- |
| 立刻按旧指令选脚 | 483 | 572 | 357/768 |
| 维持 40 毫秒，读取横滚角速度 | 453 | 526 | 366/768 |
| 先调整 80 毫秒，固定抬右前脚 | 519 | 563 | 427/768 |

同时通过两种物理步长测试的数量依次为 357、366 和 427 对。等待和提前调整都成功的有 198 对。在准备后通过的 427 对中，有 411 对在同一次连续回放开始时存在选脚冲突。

<details>
<summary>等待后的残余晃动</summary>

这 411 对在选脚时，等效液体的横向相对速度绝对值平均仍有 0.317 米/秒。排除下界平均降低约 0.081 牛·米·秒，其中相对液体运动贡献约 0.018。主要变化来自整个系统的角动量，水还在晃。

</details>

#### 5.1 早期回放中的长时准备

我们还检查了另一组较早的录像。物理步长为 5 毫秒，机器人有 0.48 秒做准备。面对两种相反的液体运动方向，控制器给出相同的目标序列，再检查后续上阶结果。

<details>
<summary>观看另一组 0.48 秒准备动作试验</summary>

这是更早的一组 5 毫秒步长试验，准备时间更长，评分规则也不同。后两段每个时刻的 12 个目标关节角都相同，电机局部反馈仍然工作。

▶ [直接起步，失败示例。](step-direct.webm)

▶ [先调整 0.48 秒，成功。](phase-0.webm)

▶ [液体初始运动方向相反，执行相同目标，成功。](phase-4.webm)

旧方案连续迈三级时，512 次压力回放只成功 160 次，且全部触及内部行程限制。这几段录像只用来说明准备动作的思路。

</details>

<a id="zh-robust"></a>

### 06 实验四 · 质量分布、观测误差与离地约束

判定选脚冲突要同时满足两个条件。一是传感器读数不足以区分两次停步，二是找不到一只脚能在两次试验中都按要求离地。传感器精度和允许的离地偏差都会影响这一判断。为查清选脚冲突出现在什么条件下，我们从即时选脚实验出发，依次改变一类条件，每组仍使用同一批 768 对扰动。

#### 6.1 锁定活动质量块

| 两种步长均满足，共 768 对 | 可运动 | 锁定 |
| --- | --- | --- |
| 力学条件排除全部共同选择 | 768 | 468 |
| 两组读数范围相交 | 712 | 0 |
| 同时满足且各自实际迈步成功 | 329 | 0 |

锁定质量块后，继续施加相同的指令，仍有 468 对无法共用一只起步脚。但在标称误差下，机身速度足以区分锁定组的全部配对。放开质量块后，仍有 712 对的观测范围重叠。

#### 6.2 测量误差范围

| 误差倍率 | 晃水组，读数重叠且无共同选择 | 锁定组 |
| --- | --- | --- |
| 0.50× | 0 | 0 |
| 0.75× | 0 | 0 |
| 1.00× | 712 | 0 |
| 1.25× | 764 | 0 |
| 1.50× | 767 | 18 |
| 2.00× | 768 | 468 |

把各项误差上限降至标称值的 75% 后，没有一对同时满足观测重叠和力学排除条件。若把误差上限扩大到两倍，即使锁定质量块，也有 468 对同时满足这两个条件。

#### 6.3 改变三项离地要求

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

三项离地要求各自独立变化、幅度达到正负 20% 时，仍有 248 对既排除了共同选择，又能借助记忆成功执行。在整个范围内，五对满足去掉横向速度项的诊断条件，一对满足反转速度项的条件，两者没有重叠。

<a id="zh-adaptive"></a>

### 07 实验五 · 制动与进入折返梯段

D1 先在平台上减速，接着要转移重心，迈上第二段楼梯。这两段动作衔接时，瓶内的水可能还在晃动。另一组对照分别考察制动和踏上第二段楼梯的第一步。局部自适应控制器以 50 赫兹拟合近期运动，通过位置接口施加不超过正负 2 牛·米的力矩修正。我们对比原控制器、固定修正、局部自适应修正和两种修正联用的效果。

每个阶段先用八个开发状态调参，再取 16 个评估状态，每个状态测试八种相位，共 128 种组合。每种组合重复仿真两次，两次都成功才算通过。所有控制器均未直接读取液体相位。

| 控制方式 | 制动 /128 | 制动全相位 /16 | 再次入梯 /128 |
| --- | --- | --- | --- |
| 原控制器 | 74 | 4 | 3 |
| 固定修正 | 77 | 5 | 8 |
| 本地自适应 | 98 | 8 | 1 |
| 两者结合 | 92 | 4 | 1 |

局部自适应修正使 128 种组合中的制动成功次数从 74 次增至 98 次。进入第二段楼梯时，固定修正成功 8 次，局部自适应成功 1 次。相差的 7 次集中在四个起始状态。四种控制方式都未能在任一状态下通过全部八种相位的折返起步测试。

<a id="zh-discussion"></a>

### 08 讨论

只看上阶动作时，固定选择右前脚就能完成所有配对。加入离地精度要求后，才出现必须区分运动历史的情形。短暂的起步准备会在抬脚前改变整个系统的角动量，因此即使水仍在晃动，也有机会固定选择同一只脚并完成上阶。

<a id="zh-limitations"></a>

### 09 局限性

起步脚的选择受可用动作、离地时限和传感器误差的共同影响。把各项误差缩小四分之一后，样本中就没有一对既可能得到相同读数，又必须选择不同的脚。借助先前指令选脚的规则也与本次使用的扰动波形有关。

实验只用了一种楼梯几何，用一个等效质量块近似瓶内水的晃动，省略了实际瓶形、破波和飞溅。阻尼、离地时限和运动阈值还需要在真机背负水瓶时测量和标定。

等待和预备动作都延长了选脚前的时间。411 对初始冲突中，只有 181 对与前述 328 对诊断样本编号相同，保留的力学输入完全相同的只有 51 对。锁定质量块和改动速度项对应不同干预。折返试验的回放还重置了接触和规划器历史。

<a id="zh-conclusion"></a>

### 10 结论

按设定的即时离地时限，借助此前的控制指令，768 对中有 329 对在两种物理步长下都解决了选脚冲突。判断是否需要额外感知负载，首先要弄清实际允许的准备时间和传感器的测量精度。

<a id="zh-evidence"></a>

### 11 数据与代码

配对编号从 0 到 767，表示各实验共用的激励波形。同一波形在不同实验中可能产生不同的物理状态。力学余量表每行对应一对样本在一种物理步长下的结果。历史 1、2 分别对应上方交互表中的 A、B。

[768 对试验](pairs.csv) · [1,536 行力学余量](foot-margins.csv) · [101 档精度范围](sensitivity.csv)

#### 从建模到测量

[瓶体](../shared/bottle.py) · [激励历史](method/excitation.py) · [观测误差](method/observation_audit.py) · [抬脚力学](method/lift_theory.py) · [接触检查](method/catch_test.py) · [下界与敏感性](method/decision_gap.py) · [延迟决策](method/wait_window.py)

图表读取随附的本地记录。重新运行原实验还需仿真环境和完整状态存档。

<a id="zh-comparison"></a>

### 12 相关研究与参考文献

#### 12.1 文献中的实验

以下结果按各篇文献所用的机器人和实验条件列出，点击引文可查看原文。

- [FLAP · 图 7](https://hcrlab.gitlab.io/project/flap/static/pdf/FLAP_ICRA_2026.pdf#page=7) · **实机载水 5 升，88.79 秒走完 65.45 米**  室外路线经过铺装路、草地和木屑坡。基础控制器在第一次地形切换时失败。FLAP 通过预测关节状态提前补偿扰动，试验未考察在楼梯上应先抬哪只脚。
- [FLAP · 表一](https://hcrlab.gitlab.io/project/flap/static/pdf/FLAP_ICRA_2026.pdf#page=5) · **每种方法各 160 次，FLAP 失败 6 次，WBIC 失败 105 次**  平地试验覆盖四种负载条件、四类动作。仅看 4 公斤组，两种控制器各试 40 次，均未失败。补偿能否带来可见收益，取决于扰动条件和考核指标。
- [Laine 等 · 2020](https://arxiv.org/abs/2005.07144) · **观测缺失时的共同可行动作**  该研究刻画了失去部分观测后仍可保持安全的初态集合。在 D1 的实验中，控制器需要在规定的时限和受力范围内，从四只脚中选出先迈的一只。

<a id="zh-papers"></a>

#### 12.2 方法与延伸阅读

#### 液体晃动的等效质量模型

[Analytical Representation of Lateral Sloshing by Equivalent Mechanical Models](https://ntrs.nasa.gov/citations/19670006562) · Dodge · NASA SP-106 · 1966

用等效振子可以近似液体晃动产生的部分力和力矩。只把水的重量加在瓶身上，会漏掉随时间振荡的反力。 双轴等效模型分别描述了水在两个水平方向上的位移与阻尼。

#### 运动负载的附加观测

[Observing Liquid Sloshing Based on a Multi-Degree-of-Freedom Pendulum Model and Free Surface Fluctuation Sensor](https://pmc.ncbi.nlm.nih.gov/articles/PMC10648129/) · Qi 等 · Sensors 2023

论文把多自由度摆模型与液面传感器配合使用，通过液面高度和倾角变化估计晃动状态。 可用独立测量校准晃动模态，并验证假设中的状态差异能否观测到。

#### 预测关节响应，提前补偿

[Learning Forward Looking Adaptation to Dynamic Payloads for Quadruped Locomotion via Physics-Informed Neural Networks](https://hcrlab.gitlab.io/project/flap/) · Youngquist & Zhang · ICRA 2026

FLAP 用融入物理约束的模型预测关节状态，提前调整力矩。实机演示包括携带 5 升液体的户外行走。 预测是解决办法之一。公平比较时，应让它与短时记忆、统一准备动作享有相同时限。

#### 相同观测下的动作选择

[The Complexity of Synthesizing Uniform Strategies](https://arxiv.org/abs/1303.0798) · Maubert, Pinchinat & Bozzelli · 2013

该工作讨论不同历史之间的策略一致性。若策略只能看到观测，它能做出的区分就受观测信息限制。 若两段历史允许出现相同观测，确定性的选脚规则就只能给出同一结果。

#### 观测缺失时的规划

[Eyes-Closed Safety Kernels: Safety for Autonomous Systems Under Loss of Observability](https://arxiv.org/abs/2005.07144) · Laine, Chiu & Tomlin · 2020

作者把观测失效后的决策写成动态博弈，研究在看不到部分状态时，系统从哪些初态出发仍可维持安全。 D1 试验只限制选脚瞬间可见的信息，电机内环仍然工作。

#### 通过主动试探区分不同状态

[Active Model Discrimination with Applications to Fraud Detection in Smart Buildings](https://web.eecs.umich.edu/~necmiye/pubs/HarirchiYJO_ifac17.pdf) · Harirchi 等 · IFAC 2017

通过选择输入，让不同候选模型产生可以区分的输出。原论文用建筑系统说明这一思想。 先准备一下，可能让读数更易分辨，也可能直接改变受力状态。现有试验只能部分区分两者。

[返回页首](#start)
