<a id="start"></a>

# D1 · Midway recovery

[English](#en) · [中文](#zh) · [Interactive HTML / 交互报告](index.html)

Download the folder and open `index.html` locally for the interactive version. GitHub displays the HTML source.
下载完整目录，在本地打开 `index.html` 即可使用交互版。GitHub 网页直接显示下方图文。

<a id="en"></a>

## Stopping and restarting on a two-flight staircase

[Home](../../README.md#en) · [All studies](../README.md#en) · [Speed](../speed/README.md#en) · [Fixed load](../balance/README.md#en) · [Bottle in a basket](../basket-bottle/README.md#en) · [Water motion](../load-info-sufficiency/README.md#en)

**Abstract**  We simulated an unloaded Agibot D1 quadruped stopping on stairs with its front and rear feet on different treads. With two scheduled pauses, D1 finished 954 of 1,024 routes at a 5 ms physics step. For unexpected interruptions, we compared restart plans from nearby stopping poses and measured the effect of exchanging those plans.

<img src="route.jpg" alt="Two-flight route · no payload" width="570">

| Scheduled routes · 5 ms | Median restart time | Landing turn | Early pilot · joint choice |
| --- | --- | --- | --- |
| 954/1,024 | 2.24 s | 180° | 0/32 |

[01 Introduction](#en-why) · [02 Scheduled route](#en-route) · [03 Joint limits](#en-screen) · [04 Sudden stop](#en-cue) · [05 Plan exchange](#en-exchange) · [06 Discussion](#en-discussion) · [07 Limitations](#en-limitations) · [08 Conclusion](#en-conclusion) · [09 Data and code](#en-evidence) · [10 References](#en-comparison)

<a id="en-why"></a>

### 01 Planned pauses and unexpected interruptions

A delivery robot may have to yield to a pedestrian halfway up a flight. Two stops at nearly the same location can leave different feet close to a tread edge and different loads on the supporting legs. We examined how D1 resumed climbing from those poses in simulation.

#### A planned pause

The controller knows the stop location. It can arrange each preceding foothold, let the body settle and start the next stride from a familiar posture.

#### A sudden stop

D1 receives a stop command mid-climb, with no advance notice of where to stop. It must brake from its current stride, find support for all four feet and balance until it can move again.

The scheduled test follows D1 over two flights. The [sudden-stop replay](#en-cue) follows a single interruption from the command through the next few steps. Later experiments assess whether D1 can reach the landing and stop there.

<a id="en-route"></a>

### 02 Experiment 1 · Two scheduled stops and a turn

On a known delivery route, a robot can plan its stops before it reaches the staircase. We specified two pauses so the controller could prepare a stance for each restart. D1 starts upright and unloaded, about 2.8 m before the stairs. It climbs 14 risers, turns around the central rail on a 1.75 m landing and climbs 14 more. Each rise is 15 cm and each tread is 31.5 cm. Both flights are 1.55 m wide. The controller never resets the robot between stages.

<a id="en-rules"></a>

#### 2.1 Mapped controller and scoring

The controller receives a staircase map and the simulated position, heading and velocity of D1. We built a library of feedback motions by sampling gait parameters, keeping the most successful combinations and resampling around them. This procedure is called the cross-entropy method.

The library chooses footholds for each phase. Inverse kinematics gives joint targets, then estimated support loads and body feedback adjust them. A diagonal trot takes the turn. After the turn the controller aligns with the next flight before stepping. The body and contacts evolve continuously.

| Check | Required observation |
| --- | --- |
| Foot placement | Each assigned foot has three consecutive 50 Hz samples on its tread, clear of the edges. Upward force exceeds 5 N and the horizontal resultant. |
| Mid-flight hold | Front feet on step 7, rear feet on step 6. All four support throughout the last 0.40 s with speed below 0.12 m/s and angular speed below 0.55 rad/s. |
| Restart | Advance at least 0.63 m and load each foot at least one tread higher. Maintain this progress for ten readings by 2.30 s. |
| Turn and finish | Turn 180° within 12°, align with the return flight, then finish on its 14th tread. |
| Failure flags | Non-foot contact above 5 N, tilt above 0.65 rad, leaving the route, joint speed above 28.01 rad/s or torque above 33.501 N·m. |

#### 2.2 Route completions and timing

- Validation A · 5 ms  **479 / 512**
- Validation B · 5 ms  **475 / 512**
- Four planned pauses  **485 / 512**
- Longer approach and holds  **461 / 512**
- Replay A · 2.5 ms  **342 / 512**

The main result pools only A and B. D1 completed 954 of 1,024 routes, or 93.16%. The 95% Wilson interval is 91.45–94.55% for the sampled starts on this course. It completed 487/512 left turns through the full mission and 467/512 right-turn missions. The other rows are separate experiments.

At half the physics step, group A lost 137 completions. Of 149 runs failing a physical or hold check, the first non-foot contact was the right front knee in 138. Twenty-one more missed only the tread coverage rule. The numerical setting materially changes which contacts occur.

The primary batches required two stops, one on each flight. The median time to restart on each flight was 2.24 s, leaving 60 ms before the 2.30 s deadline. Additional runs varied the number of pauses, approach distance, duration of the holds and physics step.

#### 2.3 Foot loads during a scheduled hold

Route 188 follows one full run through both flights. At 19.88 s the torso was pitched by about 18.8° and the base moved at 0.026 m/s. The front feet carried about 44 and 53 N and the rear feet 24 and 27 N. The front pair supported nearly twice as much as the rear pair.

▶ [Validation A · slot 188 · 25 frames/s. The overhead view shows the return turn. Use the buttons to pause at a recorded instant.](route.webm)

[1,644 telemetry frames](route-188.csv)

<a id="en-screen"></a>

### 03 Experiment 2 · Joint limits and knee feedback

A robot can complete a route while briefly moving a joint beyond its specified range or speed. We checked the recorded joint trajectories from both flights against two additional limits. Joint position could exceed its limit by at most 0.001 rad, and peak joint speed had to stay within the motor model’s no-load reference of 21 rad/s. None of the original 954 completed routes passed both checks.

| Primary batches | Completed | Also ≤0.010 rad excess | Also ≤0.001 rad and ≤21 rad/s |
| --- | --- | --- | --- |
| A | 479/512 | 450 | 0 |
| B | 475/512 | 444 | 0 |

We then changed the controller. As a knee approached full extension, feedback from the measured angle and extension rate brought the bending command forward. The matched reference already shifted the top stance forward by 16 mm. Both variants used the same 256 starts.

| Controller | Route | Route and both extra checks |
| --- | --- | --- |
| Shifted stance · paired | 248/256 | 0/256 |
| Added knee adjustment · paired | 155/256 | 113/256 |
| Adjusted · independent | 304/512 | 233/512 |

The adjustment reduced matched route completions from 248 to 155. Of the 155, 113 passed both extra checks, compared with zero for the reference. On 512 independent starts the adjusted controller finished 304 routes, including 233 inside both limits.

<details>
<summary>Watch the knee-adjusted controller</summary>

▶ [Independent trial 470. Peak joint speed 19.61 rad/s with no measured position overshoot. The two restarts took 2.28 and 2.26 seconds.](adjusted.webm)

</details>

<a id="en-cue"></a>

### 04 Experiment 3 · Sudden stop and restart

In this simulation, a sudden stop means D1 receives a stop command mid-climb without advance warning. Its motors stay active as it brakes. D1 has 1.80 s to settle. For the final 0.40 s, all four feet must bear weight across at least two stair levels. We score the restart separately.

#### 4.1 Full replay from the stop command to the restart

▶ [Simulation seed 122066 · 4.10 s · 50 frames/s. The first frame marks the command. Watch the feet from 1.40 to 1.80 s, just before D1 pushes off.](sudden-stop-122066.webm)

[205 recorded positions · CSV](sudden-stop-122066.csv)

The simulator saved a pose every 20 ms, just before each control step. At 1.80 s it restored the stopped pose and velocities, then reset contact and controller history for the restart.

D1 was moving forward at 1.15 m/s when the command arrived. It continued its stride for 0.12 s, then shifted gradually into a balancing stance. D1 settled 0.401 m farther forward, with its front feet on tread 8 and its rear feet on tread 7. By the last recorded frame at 4.08 s, it had advanced another 2.09 m from that stance.

With a 2.5 ms physics step, we obtained 153 stable stops and tried eight ways to restart from each. Nine of the 1,224 attempts met the progress criterion. This replay shows one of the six that also passed the balance, contact, lateral position and joint speed checks.

<details>
<summary>Stop and restart criteria</summary>

- We check the four supporting feet 20 times during the final 0.40 s. At each check, body speed must stay below 0.12 m/s, angular speed below 0.55 rad/s and lateral distance from the flight centerline below 0.715 m.
- D1 may stop up to 5 cm behind or 63 cm ahead of its position at the command. Any contact above 5 N on a body part other than a foot, or a tilt above 0.65 rad, disqualifies the stop.
- After restarting, D1 has 2.30 s to advance at least 0.63 m from its stopped pose. Each foot must have borne weight at least one tread above its starting level. The progress condition must hold for 0.20 s. We also check for loss of balance, contact, lateral drift and joint speeds above 28.01 rad/s.

</details>

<details>
<summary>Before the command · Four approach snapshots</summary>

<img src="sudden-stop-122066-approach.jpg" alt="D1 crosses the floor, approaches the stairs, reaches the first riser and climbs the lower steps." width="720">

The same approach was saved at four points before the command. Read left to right, top row first. Relative to the first riser, D1 was 2.40 m, 1.26 m and 0.23 m away, then 0.57 m past it. At 1.85 m past the first riser, D1 received the stop command. From there, the simulator saved every control step.

</details>

#### 4.2 Direct restart and brief push-off

For the comparison at a 5 ms physics step, we issued the command midway through 64 recorded climbs and tried eight braking actions at each point. At least one action produced a stable stop on 52 climbs. Several actions worked at the same point, yielding 136 stopping poses.

▶ [Directly resume the stair policy. Peak forward progress was 0.062 m.](direct.webm)

▶ [A short push-off followed by the policy reached 2.174 m, with a joint-speed violation.](push.webm)

Same cue and brake, seed 122051. A selected example with a large difference. The branches restore the physical pose and velocities but reset contact and controller history.

Directly resuming the stair policy produced the required short advance from zero of 136 holds. Across eight continuations per hold, five of 1,088 attempts progressed and two stayed clear through the end. None also met the joint speed criterion. On a separate 32-cue test, choosing the stop first and choosing the stop and restart together each scored 0/32.

#### 4.3 Planning from a recorded stop

A second experiment tried eight restart methods on 16 recorded poses. It included direct resumption, blending, front- or rear-led crawl, push-off, random search, cross-entropy search and annealed search. Four replays per pose give 64 attempts per method. Only the last three methods produced any controlled landing across the complete set of timing combinations.

▶ [Seed 122060 · 5 ms replay. This landing exceeded the joint speed check at 28.028 rad/s.](plan-5.webm)

▶ [Same plan · 2.5 ms replay. This example finished at a peak of 25.994 rad/s.](plan-2p5.webm)

With a 5 ms physics step, annealed search produced 19 controlled landings in 64 replays. All 19 exceeded the joint speed threshold. At 2.5 ms, six replays of the same plans reached the landing within the threshold. Those six came from two initial poses.

<a id="en-exchange"></a>

### 05 Experiment 4 · Exchanging restart plans

Two stops only a few centimetres apart can leave different feet close to an edge. We tested whether a restart planned for one stance would work from the other. We chose 16 pairs of nearby stops. For each cue we braked earlier in one run and later in another. Both stops passed the hold and speed criteria, and the braking distances differed by at most 5 cm. We fitted a launch to each pose, then exchanged the launch parameters while keeping the feedback controller fixed.

| Launch used | 2.5 ms | 5 ms |
| --- | --- | --- |
| Fitted to its own stop | 51/256 | 3/256 |
| Borrowed from the other stop | 0/256 | 0/256 |

The criterion here is landing within the speed check. There are 16 cues × 2 poses × 8 replays per cell. Ten cues overlap the preceding benchmark.

At 2.5 ms, plans fitted to the actual stop completed 51 of 256 replays within the speed limit. At 5 ms the count fell to three. Exchanged plans scored zero at both time steps.

#### 5.1 Planning budget at a fixed cue

We allowed 192 simulated candidates per decision. The fixed-stop method searched twice from the chosen pose. The alternative searched once from each of two poses and chose a plan using a short-horizon score. Each row represents 16 cues with eight replays per cue.

| Allocation | 2.5 ms | 5 ms |
| --- | --- | --- |
| Early stop · two searches | 32/128 | 0/128 |
| Late stop · two searches | 45/128 | 2/128 |
| Choose stop · draw 1 | 39/128 | 0/128 |
| Choose stop · draw 2 | 24/128 | 2/128 |

At 2.5 ms the later fixed stop produced 45 completions. Choosing between both poses yielded 39 and 24 in two draws. At 5 ms each allocation completed at most two runs.

<a id="en-discussion"></a>

### 06 Discussion

The scheduled controller prepared the stance before the hold. After an unexpected interruption, even a small difference in braking distance changed the support available for the first step. The exchange test demonstrates the sensitivity of those launch parameters to the actual pose. The knee comparison illustrates a second trade-off between total completions and joint loading.

<a id="en-limitations"></a>

### 07 Limitations

All tests used simulated, unloaded D1 states. The comparisons use locally adapted components. Reproducing complete published systems such as QLIMB on D1 remains a separate task. The mapped route begins upright and uses the true pose. The 954 completions apply to batches A and B at 5 ms. Changing the integration step changes the contacts. A stricter filter on a stored run does not predict a new controller’s trajectory.

Restoring an interrupted pose resets contact and controller history. Several replays share one pose and ten exchange cues overlap the earlier test. A random-cue trial with continuous state and identical planning budgets would better assess unexpected stops.

<a id="en-conclusion"></a>

### 08 Conclusion

D1 completed 93.16% of scheduled routes under the primary criteria. In the interruption tests, fitting the restart to the observed stopping pose produced the strongest result in the exchange comparison.

<a id="en-evidence"></a>

### 09 Data and code

#### Scheduled route

The route file includes 3,584 rows. A row is one simulator slot within a batch. The matched top and knee controllers each use 256 slots in one shared batch. The recorded maximum position excess is measured beyond the nearest allowed joint range, in radians.

[All route trials](routes.csv) · [Replay telemetry](route-188.csv) · [Route](method/switchback.py) · [Steps](method/stride.py) · [Search](method/learn_stride.py) · [Knee control](method/extension_study.py) · [Audit](method/route_audit.py)

#### Interruption and plan exchange

The 512 search rows report four replays per method, recorded hold and pair of physics steps. The 32 exchange rows give the number of successes among eight replays for each pose and plan combination. These repeated replays share starting poses.

[Eight planners](restart-plans.csv) · [Plan exchange](exchanges.csv) · [Brake variants](method/restart_study.py) · [Launch search](method/solve_study.py) · [Pairing logic](method/paired_study.py)

The source files document the methods. Executing the studies requires the original simulation project and trained controllers. The implementation includes a component of an open-source force solver and locally adapted methods.

<a id="en-comparison"></a>

### 10 Related work and references

#### 10.1 Published experiments

The following studies report results for their own robots and test conditions. Each citation links to the source.

- [Ye et al. · 2021 · Fig. 2](https://linqi-ye.github.io/docs/2021Optimized%20Static%20Gait%20for%20Quadruped%20Robots%20Walking%20on%20Stairs.pdf#page=2) · **A standing pose with feet at different heights**  Ye models balanced stances and plans transitions between them. The front and rear leg pairs overlap in a side view that omits roll and yaw. Figures 16–17 show staircase traversals. They provide no timed, motionless hold initiated at an arbitrary mid-flight pose.
- [Yu et al. · ICRA 2026](https://pmc.ncbi.nlm.nih.gov/articles/PMC13663884/) · **A real pause at the first step**  The controller stops when the front feet reach the first step and continues when the user is ready. The entrance is predictable. A cue in the middle of an ongoing stride can leave fewer choices for foot placement.
- [QLIMB · Qian et al.](https://arxiv.org/html/2612.04860v1#S4.F4) · **Walk, pause for arm work, walk again**  Figure 4 shows walking and manipulation on 20 cm stairs, going up and down. Figure 5B shows a robot picking up an object on stairs. The arm can move and the body can crouch while the feet support the robot.
- [Huang et al. · Table 1](https://arxiv.org/pdf/2602.14473#page=6) · **89.5% reached the goal on U-shaped stairs**  The study averages levels 3 and 4. Its route includes the turn. In Figure 4, the authors set the velocity inputs to zero to plot the critic’s value map.

<a id="en-papers"></a>

#### 10.2 Methods and further reading

#### Walking from one static pose to the next

[Optimized Static Gait for Quadruped Robots Walking on Stairs](https://linqi-ye.github.io/docs/2021Optimized%20Static%20Gait%20for%20Quadruped%20Robots%20Walking%20on%20Stairs.pdf) · Ye et al. · 2021

The paper optimizes standing poses, the sequence of leg motions and step length on stairs, then tests the resulting static gait in simulation. The closest starting point for a deliberate, stable step. Our question adds braking from a moving approach and a deadline to resume.

#### Choose timing as well as placement

[Motion Planning for Quadrupedal Locomotion: Coupled Planning, Terrain Mapping and Whole-Body Control](https://arxiv.org/abs/2003.05481) · Mastalli et al. · 2020

The planner couples body motion, step duration and foot placement on a terrain cost map. It uses a derivative-free search over difficult terrain choices. Choosing body motion and footholds together is established work. The additional claim here would have to come from the value of looking past the stop.

#### Plan the body and feet together

[TAMOLS: Terrain-Aware Motion Optimization for Legged Systems](https://arxiv.org/abs/2206.14049) · Jenelten et al. · 2022

TAMOLS jointly optimizes base motion and footholds on height maps and uses feedback for disturbances. The demonstrations include stairs. An appropriate comparison would give the planner the same terrain and put its start at the measured held state.

#### A strong online planning alternative

[Full-Order Sampling-Based MPC for Torque-Level Locomotion Control via Diffusion-Style Annealing](https://arxiv.org/abs/2409.15610) · Xue et al. · 2024

DIAL-MPC refines a population of control sequences online using a full-order model and a diffusion-inspired annealing schedule. A stronger restart search is particularly important when the current planner succeeds on so few poses. The small search in this archive uses different dynamics and costs.

#### Motor limits on feasible stances

[Feasible Region: an Actuation-Aware Extension of the Support Region](https://arxiv.org/abs/1903.07999) · Orsolino et al. · 2019

A projected center of mass can sit inside a support polygon even when the required joint torques are infeasible. The paper adds actuation constraints to the support region. Use remaining joint effort after braking to judge the feasibility of transferring onto three feet.

#### A staircase that turns back on itself

[Learning Transferability: A Two-Stage Reinforcement Learning Approach for Enhancing Quadruped Robots' Performance in U-Shaped Stair Climbing](https://arxiv.org/abs/2602.14473) · Huang, Huang & Hou · 2026 · preprint

An Isaac Lab study starts with a Go2 on pyramid stairs, then transfers the policy to an indoor U-shaped staircase. A return flight tests turn and re-entry. The interruption test additionally changes when braking must begin.

[Back to top](#start)

---

<!-- lang: zh-CN -->

<a id="zh"></a>

## 折返楼梯上的中途停步与再起步

[首页](../../README.md#zh) · [分支总览](../README.md#zh) · [提速](../speed/README.md#zh) · [固定偏载](../balance/README.md#zh) · [篮中的水瓶](../basket-bottle/README.md#zh) · [液体晃动](../load-info-sufficiency/README.md#zh)

**摘要**  四足机器人 D1 在楼梯上停下时，前后脚往往分别踩在相邻两级台阶上。我们让空载的 D1 在仿真中按计划停步两次。物理步长为 5 毫秒时，1,024 条路线中有 954 条走完。另在临时停步的场景中，我们选取相近的停姿，互换起步方案，比较恢复行走的结果。

| 按计划停步并走完全程 | 再起步用时中位数 | 平台折返 | 早期联合选脚的独立测试 |
| --- | --- | --- | --- |
| 954/1,024 | 2.24 s | 180° | 0/32 |

[01 研究背景](#zh-why) · [02 计划路线](#zh-route) · [03 关节限位](#zh-screen) · [04 临时叫停](#zh-cue) · [05 方案互换](#zh-exchange) · [06 讨论](#zh-discussion) · [07 局限性](#zh-limitations) · [08 结论](#zh-conclusion) · [09 数据与代码](#zh-evidence) · [10 参考文献](#zh-comparison)

<a id="zh-why"></a>

### 01 计划停步与临时中断

送货机器人爬到一半，可能要停下来给行人让路。即使两次停步的位置只差几厘米，靠近台阶边缘的脚和各条腿的受力也可能不同。我们在仿真中考察 D1 从这些停姿重新上楼的过程。

#### 预定停步

事先知道停在哪一级，控制器可以提前安排落脚，让机身停在熟悉的姿态上，再从容起步。

#### 临时叫停

D1 正在上楼，事先并不知道要停在哪一级。指令可能在一条腿还悬空时传来，机器人得顺着这一步减速，让四只脚都踩稳，等候再次起步。

计划停步实验记录了 D1 走完两段楼梯的过程。[临时叫停回放](#zh-cue)则从发出指令开始，展示 D1 如何停稳、重新迈步并继续登阶。后续实验再检查它能否到达平台并停稳。

<a id="zh-route"></a>

### 02 实验一 · 两次计划停步与平台转身

如果送货路线已知，机器人可以提前安排停步。我们预先指定两个停步位置，让控制器有时间为再次起步调整站姿。D1 从距首级约 2.8 米处空载站立出发。先爬 14 级，在长 1.75 米的平台上绕过中间扶手折返，再爬 14 级。两段楼梯净宽均为 1.55 米，每级高 15 厘米、深 31.5 厘米。全程不重置机器人。

<a id="zh-rules"></a>

#### 2.1 地图控制器与计分规则

控制器可以读取楼梯地图，以及 D1 在仿真中的位置、朝向和速度。我们先采样多组步态参数，保留表现较好的组合，再在这些组合附近采样，逐步建立反馈动作库。这一搜索过程称为交叉熵法。

步态库按阶段指定落脚点，逆运动学把它们换算成关节目标，再根据支撑力估计和机身反馈进行调整。平台折返用对角小跑，随后对准第二段楼梯入口。切换动作时，机身和足底接触状态连续演化。

| 检查项 | 通过条件 |
| --- | --- |
| 踏面支撑 | 每只脚在指定踏面上连续 3 帧有效承重，采样频率 50 赫兹。接触点要避开边缘，竖直力超过 5 牛并大于水平合力。 |
| 中途停步 | 前脚在第 7 级，后脚在第 6 级。最后 0.40 秒四脚持续支撑，机身速度低于 0.12 米/秒，角速度低于 0.55 弧度/秒。 |
| 再起步 | 前进至少 0.63 米，四只脚都在更高一级或以上承过重。须在 2.30 秒内连续 10 帧满足进度条件。 |
| 折返与终点 | 转过 180°，允许偏差 12°，对准第二段楼梯，最后在第 14 级停稳。 |
| 失败条件 | 非足部接触超过 5 牛、倾角超过 0.65 弧度、越界、关节转速超过 28.01 弧度/秒或力矩超过 33.501 牛·米均判失败。 |

#### 2.2 全程完成率与起步用时

- 验证 A · 5 毫秒  **479 / 512**
- 验证 B · 5 毫秒  **475 / 512**
- 全程四次停步  **485 / 512**
- 延长助走与停驻  **461 / 512**
- 复测 A · 2.5 毫秒  **342 / 512**

主结果只合并 A、B 两组。1,024 次中完成 954 次，成功率 93.16%，按本楼梯的起点抽样方式计算，Wilson 95% 置信区间为 91.45%～94.55%。左转和右转各测 512 次，分别通过 487 次和 467 次。其余各行另做实验，分母不能相加。

物理步长减半后，A 组少通过 137 次。149 次未通过物理或停步检查的试验中，有 138 次最早的非足部碰撞发生在右前膝。另有 21 次只差踏面承重时长。步长改变后，实际发生的碰撞也随之改变。

主要评估批次在每段楼梯上各停一次。两段楼梯的再起步用时中位数均为 2.24 秒，距 2.30 秒的时限只剩 60 毫秒。其余批次分别改变了停步次数、助走距离、停留时间或物理步长。

#### 2.3 停步期间的足部受力

第 188 条路线完整记录了两段楼梯上的运动。第 19.88 秒时，机身俯仰角的大小约为 18.8°，基点速度为 0.026 米/秒。两只前脚分别承重约 44 和 53 牛，后脚约为 24 和 27 牛。两只前脚合计承受的力接近后脚的两倍。

▶ [验证 A 组，第 188 号环境。每秒 25 帧，转弯时切到俯视视角。点下方按钮可定位到关键时刻。](route.webm)

[1,644 帧同步记录](route-188.csv)

<a id="zh-screen"></a>

### 03 实验二 · 关节限位与膝部反馈

即使走完全程，机器人也可能在某一步短暂超出关节的角度或速度范围。我们调出两个梯段的关节运动记录，逐一核对这两项指标。关节位置越限量最多为 0.001 弧度，关节速度峰值不得超过电机模型的空载参考速度 21 弧度/秒。原先完成的 954 条路线中，没有一条同时满足这两项要求。

| 主验证 | 全程通过 | 另限制越限 ≤0.010 弧度 | 同时满足 ≤0.001 弧度及 ≤21 弧度/秒 |
| --- | --- | --- | --- |
| A | 479/512 | 450 | 0 |
| B | 475/512 | 444 | 0 |

随后我们修改了控制器。膝关节接近伸直时，依据实测角度和伸展速度提前给出屈膝指令。作为对照的版本已将顶部站姿前移 16 毫米，两种控制器使用相同的 256 个起点。

| 控制器 | 全程通过 | 全程通过且满足两项附加条件 |
| --- | --- | --- |
| 末级前移，配对 | 248/256 | 0/256 |
| 加入膝部修正，配对 | 155/256 | 113/256 |
| 膝部修正，独立验证 | 304/512 | 233/512 |

加入膝部反馈后，配对试验中走完全程的次数从 248 次降至 155 次。其中 113 次同时满足两项附加要求，对照组为零。另取 512 个独立起点，调整后的控制器走完 304 条路线，其中 233 条同时满足两项限制。

<details>
<summary>查看膝部修正后的全程回放</summary>

▶ [独立验证第 470 号环境。关节峰值 19.61 弧度/秒，未测得位置越限。两次再起步用时分别为 2.28 和 2.26 秒。](adjusted.webm)

</details>

<a id="zh-cue"></a>

### 04 实验三 · 临时叫停与再起步

仿真中的“临时叫停”指 D1 在登阶途中突然收到停步指令。电机继续出力，让 D1 顺着当前这一步减速，在 1.80 秒内站稳。最后 0.40 秒内，四只脚要持续承重，且至少分踩两级台阶。再起步单独计分。

#### 4.1 从接到指令到重新登阶的完整回放

▶ [仿真种子 122066，全长 4.10 秒，每秒 50 帧。第一帧对应发出指令的时刻。留意 1.40 至 1.80 秒间四只脚的落点，随后 D1 蹬地起步。](sudden-stop-122066.webm)

[205 帧机身位置 · CSV](sudden-stop-122066.csv)

仿真每隔 20 毫秒记录一次姿态，记录时刻在每个控制周期开始前。1.80 秒时，仿真器读取停稳时的姿态和速度，清空接触与控制器的历史记录，再执行起步动作。

指令发出时，D1 正以 1.15 米/秒的速度向前走。控制器让它沿原步态再走 0.12 秒，随后逐渐制动。停稳时，机身比接到指令时前移了 0.401 米，前脚踩在第 8 级，后脚踩在第 7 级。到 4.08 秒的最后一帧，D1 已从停稳处向前走了 2.09 米。

物理步长设为 2.5 毫秒时，我们得到了 153 个稳定停姿，每个停姿都试了八种起步方式。1,224 次尝试中，9 次达到推进要求，其中 6 次还通过了平衡、接触、横向位置和关节转速检查。回放展示的是这 6 次中的一次。

<details>
<summary>停稳与再起步的判据</summary>

- 最后 0.40 秒内，我们连续检查 20 次四脚的支撑情况。每次检查时，机身线速度须低于 0.12 米/秒，角速度低于 0.55 弧度/秒，与梯段中线的横向距离须小于 0.715 米。
- 与收到指令时相比，停稳时机身最多可后退 5 厘米或前移 63 厘米。制动过程中，若足部以外的部位受到超过 5 牛的接触力，或机身倾角超过 0.65 弧度，该次停步即判失败。
- 再起步后，D1 须在 2.30 秒内从停稳处前进至少 0.63 米。每只脚都要比起步时至少登高一级，并在更高的踏面上承重。达到上述条件后须保持 0.20 秒。另行检查失衡、碰撞、横向越界，以及关节转速是否超过 28.01 弧度/秒。

</details>

<details>
<summary>叫停前的四个瞬间</summary>

<img src="sudden-stop-122066-approach.jpg" alt="D1 从平地走向楼梯，接近第一级台阶，随后踏上梯段下部。" width="720">

叫停前，这次上楼只保存了四个时刻的姿态。按从左到右、先上后下的顺序看，D1 距第一级台阶还有 2.40 米、1.26 米、0.23 米，随后越过第一级向前走了 0.57 米。机身越过第一级 1.85 米时发出停步指令，逐帧记录从这里开始。

</details>

#### 4.2 直接恢复与短时蹬伸

在物理步长为 5 毫秒的对照试验中，我们选取 64 条登阶记录，在梯段中部发出停步指令，每次分别尝试八种制动动作。其中 52 条记录至少有一种动作能让 D1 停稳。部分记录有多种可行的制动方式，合计得到 136 个停姿。

▶ [直接恢复登阶策略，最大前进距离为 0.062 米。](direct.webm)

▶ [先短暂蹬地再恢复策略，最大前进距离达 2.174 米，但关节转速超限。](push.webm)

同一叫停时刻、同一制动动作，种子 122051。这里特意选了差异较大的一例。分支试验恢复了物理姿态与速度，接触和控制器历史则已重置。

直接恢复登阶策略时，136 个停姿都没有达到短距离推进要求。每个停姿尝试八种后续动作，共 1,088 次，其中五次达到推进要求，两次保持无碰撞至结束，没有一次同时满足关节速度限制。另取 32 个时刻测试，先选停姿和联合选择停姿与起步方案的成功次数均为零。

#### 4.3 从记录的停姿重新规划

随后在 16 个记录停姿上比较 8 种起步法，包括直接恢复、渐变交接、前腿或后腿先行的慢步、蹬地、随机搜索、交叉熵搜索和退火搜索。每个停姿回放 4 次，每种方法共 64 次。跨所有步长组合看，只有后三种方法出现过登顶停稳。

▶ [种子 122060，5 毫秒步长回放。登顶停稳，关节转速达 28.028 弧度/秒，略超阈值。](plan-5.webm)

▶ [同一方案，步长改为 2.5 毫秒。本次停稳，关节转速峰值为 25.994 弧度/秒。](plan-2p5.webm)

物理步长为 5 毫秒时，退火搜索在 64 次回放中有 19 次登顶停稳，19 次的关节速度均超限。改用 2.5 毫秒步长回放同一批方案，有 6 次在限速内登顶，均来自两个初始停姿。

<a id="zh-exchange"></a>

### 05 实验四 · 互换起步方案

两次停车相差几厘米，最靠近台阶边缘的就可能是不同的脚。我们让两次试验互换起步方案，考察同一套动作能否适应相近的停步姿态。我们选取 16 对相近的停姿。对同一个中断时刻，一次提前制动，另一次略晚制动。两个停姿都通过了停稳和限速检查，制动距离相差不超过 5 厘米。先为每个停姿分别优化起步方案，再固定反馈控制器，互换两组起步参数。

| 起步动作 | 2.5 毫秒 | 5 毫秒 |
| --- | --- | --- |
| 针对当前停姿求解 | 51/256 | 3/256 |
| 换用另一停姿的方案 | 0/256 | 0/256 |

统计的是登顶停稳且转速合格的次数。每格包含 16 个叫停时刻 × 2 个停姿 × 8 次回放，其中 10 个叫停时刻也用在前面的起步对照中。

在 2.5 毫秒步长下，按实际停姿优化的方案在 256 次回放中有 51 次在限速内完成任务。改为 5 毫秒后，只剩 3 次。互换方案后，两种步长下的成功次数均为零。

#### 5.1 相同中断时刻下的规划预算

每次决策允许模拟 192 个候选方案。一种方法固定停姿后搜索两次，另一种方法在两个停姿下各搜索一次，按短时评分选出方案。表中每行包含 16 个中断时刻，每个时刻回放八次。

| 算力分配 | 2.5 毫秒 | 5 毫秒 |
| --- | --- | --- |
| 固定早停，搜索两次 | 32/128 | 0/128 |
| 固定晚停，搜索两次 | 45/128 | 2/128 |
| 联合选择，第一组采样 | 39/128 | 0/128 |
| 联合选择，第二组采样 | 24/128 | 2/128 |

步长为 2.5 毫秒时，固定较晚停姿完成了 45 次。允许在两个停姿中选择时，两轮抽样分别完成 39 次和 24 次。步长为 5 毫秒时，各种分配方式最多只完成两次。

<a id="zh-discussion"></a>

### 06 讨论

计划停步时，控制器可以预先调整站姿。临时中断时，制动距离只差几厘米，重新迈步时的支撑条件就可能不同。互换试验显示，起步参数对实际停姿很敏感。膝部反馈试验还揭示了全程完成次数与关节负荷之间的取舍。

<a id="zh-limitations"></a>

### 07 局限性

各项测试都使用空载 D1 的仿真状态。对照实验选用了相关方法中的部分模块，若要在 D1 上完整复现 QLIMB 等系统，还需另做实验。已知地图的路线从站姿出发，并直接读取真实位姿。954 次完成对应物理步长为 5 毫秒的 A、B 两批试验。改变积分步长会影响接触过程，收紧记录筛选条件也无法预测修改控制器后的运动轨迹。

恢复中断姿态时会重置接触和控制器历史。同一停姿对应多次回放，互换试验中还有十个中断时刻与前一组重合。若要进一步评估临时停步，应保持状态连续，随机发出中断指令，并统一各组的规划预算。

<a id="zh-conclusion"></a>

### 08 结论

按主要判据，D1 完成了 93.16% 的计划路线。临时中断后的互换对照中，按实际停姿优化起步参数取得了更好的结果。

<a id="zh-evidence"></a>

### 09 数据与代码

#### 预定停步全程

全程表共 3,584 行，每行代表对应批次中的一个仿真环境。末级前移与膝部修正两组共享一批试验，各占 256 个环境。位置越限量记录关节超出允许角度范围的最大值，单位为弧度。

[全程逐次结果](routes.csv) · [回放数据](route-188.csv) · [折返路线](method/switchback.py) · [步态](method/stride.py) · [参数搜索](method/learn_stride.py) · [膝部反馈](method/extension_study.py) · [判据复核](method/route_audit.py)

#### 中断与互换起步方案

搜索表 512 行，按方法、停姿、求解和复测步长分组，每行汇总 4 次回放。互换表 32 行，分别给出每种停姿与方案组合在 8 次回放中的成功数。重复回放共享起始停姿。

[八种起步方法](restart-plans.csv) · [动作互换](exchanges.csv) · [制动方案](method/restart_study.py) · [起步搜索](method/solve_study.py) · [配对规则](method/paired_study.py)

代码供查阅实现细节，运行需要原仿真工程与控制器。对照实验使用了开源力分配器的部分实现和本地改写的方法。

<a id="zh-comparison"></a>

### 10 相关研究与参考文献

#### 10.1 文献中的实验

以下结果按各篇文献所用的机器人和实验条件列出，点击引文可查看原文。

- [Ye 等 · 2021 · 图 2](https://linqi-ye.github.io/docs/2021Optimized%20Static%20Gait%20for%20Quadruped%20Robots%20Walking%20on%20Stairs.pdf#page=2) · **前后脚分处两级台阶时的站姿**  图 2 画出了前后脚分处不同高度的站姿。侧视模型把左右腿重合，略去横滚和偏航，再规划姿态之间的过渡。图 16、17 展示过梯过程，未单独检验从任意中段停姿静止一段时间后再起步。
- [Yu 等 · ICRA 2026](https://pmc.ncbi.nlm.nih.gov/articles/PMC13663884/) · **前脚登上第一级，停下等人**  导盲机器人的前脚踏上第一级就停住，等使用者准备好再走。入口位置事先确定。若在梯段中途、摆腿时临时叫停，可选的落脚点可能更少。
- [QLIMB · Qian 等](https://arxiv.org/html/2612.04860v1#S4.F4) · **上楼途中停步作业，随后继续走**  图 4 展示机器人在 20 厘米台阶上行或下行时，如何在行走和作业间切换。图 5B 展示实机在楼梯上取物。脚踩稳以后，机械臂还可以动，机身也可下蹲。
- [Huang 等 · 表 1](https://arxiv.org/pdf/2602.14473#page=6) · **折返梯目标到达率 89.5%**  该数取第 3、4 档难度的平均值，路线包含平台折返。绘制图 4 的价值函数热图时，作者将输入速度设为零。

<a id="zh-papers"></a>

#### 10.2 方法与延伸阅读

#### 从一个静态站姿走到下一个

[Optimized Static Gait for Quadruped Robots Walking on Stairs](https://linqi-ye.github.io/docs/2021Optimized%20Static%20Gait%20for%20Quadruped%20Robots%20Walking%20on%20Stairs.pdf) · Ye 等 · 2021

论文先求楼梯上的静态站姿，再优化摆腿次序和步长，用仿真检查从一个站姿向下一个站姿过渡的过程。 可从这里了解怎样提前规划稳定的步态。本实验还要从行进中刹停，并在限时内恢复。

#### 落脚位置与时机

[Motion Planning for Quadrupedal Locomotion: Coupled Planning, Terrain Mapping and Whole-Body Control](https://arxiv.org/abs/2003.05481) · Mastalli 等 · 2020

该工作在同一张地形代价图上联合选择机身运动、步时和落脚点，用无导数搜索处理复杂地形带来的局部最优问题。 机身运动和落脚点联合规划已有先例。这里若要形成新贡献，需要证明提前考虑停后起步确有收益。

#### 让机身轨迹与落脚点配合

[TAMOLS: Terrain-Aware Motion Optimization for Legged Systems](https://arxiv.org/abs/2206.14049) · Jenelten 等 · 2022

TAMOLS 根据高程图联合优化机身运动和落脚点，再通过反馈应对扰动。楼梯是论文中的测试场景之一。 可让规划器获得同一份地形信息，从实测停姿开始重规划，作为强对照。

#### 可用于对照的在线规划方法

[Full-Order Sampling-Based MPC for Torque-Level Locomotion Control via Diffusion-Style Annealing](https://arxiv.org/abs/2409.15610) · Xue 等 · 2024

DIAL-MPC 使用全阶动力学模型，按照逐步收敛的采样计划，在线迭代改进一批候选控制序列。 当前搜索只在少数停姿上奏效，更有必要引入强力的续行规划器。这里的小规模搜索采用了不同的动力学与代价函数。

#### 电机约束下的可行站姿

[Feasible Region: an Actuation-Aware Extension of the Support Region](https://arxiv.org/abs/1903.07999) · Orsolino 等 · 2019

质心投影落在支撑多边形内，关节仍可能出不了足够的力。论文把力矩约束也算进去，缩小了真正能维持的支撑范围。 可用刹停后的关节余量判断能否转入三足支撑。

#### 折返楼梯已有直接先例

[Learning Transferability: A Two-Stage Reinforcement Learning Approach for Enhancing Quadruped Robots' Performance in U-Shaped Stair Climbing](https://arxiv.org/abs/2602.14473) · Huang, Huang & Hou · 2026 · 预印本

这项研究先让 Go2 在 Isaac Lab 的金字塔形楼梯上训练，再迁移到室内折返楼梯。 折返楼梯检验转弯和重新入梯。临时叫停还会改变必须开始制动的时刻。

[返回页首](#start)
