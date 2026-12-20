<a id="start"></a>

# D1 · Midway recovery

[English](#en) · [中文](#zh) · [Interactive HTML / 交互报告](index.html)

Download the folder and open `index.html` locally for the interactive version. GitHub displays the HTML source.
下载完整目录，在本地打开 `index.html` 即可使用交互版。GitHub 网页直接显示下方图文。

<a id="en"></a>

## Can D1 climb again after stopping mid-flight?

[Home](../../README.md#en) · [All studies](../README.md#en) · [Speed](../speed/README.md#en) · [Fixed load](../balance/README.md#en) · [Bottle in a basket](../basket-bottle/README.md#en) · [Water motion](../load-info-sufficiency/README.md#en)

Follow a two-flight climb with two planned pauses. Then compare nearby stopping poses after an interruption to find out why a restart that works from one can fail from the other.

<img src="route.jpg" alt="Two-flight route · no payload" width="570">

| Scheduled routes · 5 ms | Median restart time | Landing turn | Early pilot · joint choice |
| --- | --- | --- | --- |
| 954/1,024 | 2.24 s | 180° | 0/32 |

[Two questions](#en-why) · [Route replay](#en-route) · [Controller & test](#en-rules) · [Route results](#en-screen) · [Unexpected stop](#en-cue) · [Exchanged plans](#en-exchange) · [Papers](#en-papers) · [Data & code](#en-evidence)

<a id="en-why"></a>

### Stopping safely leaves several ways to stand

Think of stopping halfway up a staircase. With one foot near the back of a tread, you can stand comfortably but your shin may hit the riser as soon as you try to leave. D1 has four feet. Its front and rear legs occupy different heights, and lifting one foot changes the support of the whole body.

#### A planned pause

The controller knows the stop location. It can arrange each preceding foothold, let the body settle and start the next stride from a familiar posture.

#### An unexpected cue

The cue can arrive mid-stride. A controller must choose how to brake with the legs where they happen to be. A better stopping pose might buy a better restart.

> **Finding**
> The known two-flight route is a useful benchmark. The paired experiment below shows that a short launch can depend on the pose. It gives no reliable evidence yet that choosing the brake and launch together beats a restart planner with the same search budget.

<a id="en-route"></a>

### One continuous climb through two scheduled restarts

D1 starts upright and unloaded, about 2.8 m before the stairs. It climbs 14 risers, turns around the central rail on a 1.75 m landing and climbs 14 more. Each rise is 15 cm and each tread is 31.5 cm. Both flights are 1.55 m wide. The controller never resets the robot between stages.

▶ [Validation A · slot 188 · 25 frames/s. The overhead view shows the return turn. Use the buttons to pause at a recorded instant.](route.webm)

Pause at 19.88 s. The body is pitched about 18.8° in magnitude, yet base speed is only 0.026 m/s. The front feet carry about 44 and 53 N and the rear feet about 24 and 27 N. D1 is standing still on a slope with very unequal loads. Simply asking it to level its back would change that balance.

[1,644 telemetry frames](route-188.csv)

<a id="en-rules"></a>

### How the robot earns a successful route

The controller has a map and knows its simulated position, heading and velocity. A search called the cross-entropy method samples gait settings, keeps the best performers and resamples near them. This produced a library of feedback motions for the approach, steps, holds and turn. It used no additional PPO updates.

The library chooses footholds for each phase. Inverse kinematics gives joint targets, then estimated support loads and body feedback adjust them. A diagonal trot takes the turn. After the turn the controller aligns with the next flight before stepping. The body and contacts evolve continuously.

| Check | Required observation |
| --- | --- |
| Foot placement | Each assigned foot has three consecutive 50 Hz samples on its tread, clear of the edges. Upward force exceeds 5 N and the horizontal resultant. |
| Mid-flight hold | Front feet on step 7, rear feet on step 6. All four support throughout the last 0.40 s with speed below 0.12 m/s and angular speed below 0.55 rad/s. |
| Restart | Advance at least 0.63 m and load each foot at least one tread higher. Maintain this progress for ten readings by 2.30 s. |
| Turn and finish | Turn 180° within 12°, align with the return flight, then finish on its 14th tread. |
| Failure flags | Non-foot contact above 5 N, tilt above 0.65 rad, leaving the route, joint speed above 28.01 rad/s or torque above 33.501 N·m. |

> **Only 60 ms to spare**
> In both validation batches the median time to meet the restart condition was 2.24 s on each flight. Delaying liftoff by a few control ticks could use up the remaining time.

<a id="en-screen"></a>

### How much does the result depend on the test?

- Validation A · 5 ms  **479 / 512**
- Validation B · 5 ms  **475 / 512**
- Four planned pauses  **485 / 512**
- Longer approach and holds  **461 / 512**
- Replay A · 2.5 ms  **342 / 512**

The main result pools only A and B. D1 completed 954 of 1,024 routes, or 93.16%. The 95% Wilson interval is 91.45–94.55% for the sampled starts on this course. It completed 487/512 left turns through the full mission and 467/512 right-turn missions. The other rows are separate experiments.

At half the physics step, group A lost 137 completions. Of 149 runs failing a physical or hold check, the first non-foot contact was the right front knee in 138. Twenty-one more missed only the tread coverage rule. The numerical setting materially changes which contacts occur.

| Primary batches | Completed | Also ≤0.010 rad excess | Also ≤0.001 rad and ≤21 rad/s |
| --- | --- | --- | --- |
| A | 479/512 | 450 | 0 |
| B | 475/512 | 444 | 0 |

21 rad/s is the motor model’s no-load speed. The nominal solver setting is 28 rad/s. These extra checks filter the recorded trials. They cannot simulate how a new limit would change the motion.

#### What if the controller anticipates knee extension?

As a knee approaches full extension the adjusted controller bends its reference slightly earlier, using measured angle and extension rate. It leaves the simulated state untouched. The paired reference below already moves the top stance forward by 16 mm. It differs from the original A/B controller.

| Controller | Route | Route and both extra checks |
| --- | --- | --- |
| Shifted stance · paired | 248/256 | 0/256 |
| Added knee adjustment · paired | 155/256 | 113/256 |
| Adjusted · independent | 304/512 | 233/512 |

<details>
<summary>Watch the knee-adjusted controller</summary>

▶ [Independent trial 470. Peak joint speed 19.61 rad/s with no measured position overshoot. The two restarts took 2.28 and 2.26 seconds.](adjusted.webm)

</details>

> **A trade-off worth keeping**
> The adjustment produced more completions inside a tighter envelope, at the cost of fewer overall finishes. The deployment question remains open even on the mapped staircase.

<a id="en-cue"></a>

### A surprise stop exposes a different problem

An earlier study interrupted 64 unloaded ascents that had already shown they could reach the upper flight markers. It replayed their recorded states, tried eight brakes and allowed 1.80 s to settle. At least one brake worked for 52 cues. This produced 136 acceptable holds because several brakes could work for one cue.

▶ [Directly resume the stair policy. Peak forward progress was 0.062 m.](direct.webm)

▶ [A short push-off followed by the policy reached 2.174 m, with a joint-speed violation.](push.webm)

Same cue and brake, seed 122051. A selected example with a large difference. The branches restore the physical pose and velocities but reset contact and controller history.

Direct restart made the required short progress on 0 of 136 holds. With eight continuations per hold, including controls and brief push-offs, five of 1,088 branches progressed, two remained clear to the end and none also stayed within the speed check. Selecting the stop and restart jointly and selecting the stop first both got 0/32 on held-out cues.

#### Would more planning solve the restart?

A second experiment tried eight restart methods on 16 recorded poses. It included direct resumption, blending, front- or rear-led crawl, push-off, random search, cross-entropy search and annealed search. Four replays per pose give 64 attempts per method. Only the last three methods produced any controlled landing across the complete set of timing combinations.

▶ [Seed 122060 · 5 ms replay. This landing exceeded the joint speed check at 28.028 rad/s.](plan-5.webm)

▶ [Same plan · 2.5 ms replay. This example finished at a peak of 25.994 rad/s.](plan-2p5.webm)

The 5 ms annealed plans reached 19 controlled landings in 64 replays. All 19 exceeded the speed threshold. At 2.5 ms the same plans gave six landings within the threshold, from just two starting poses. Four replays of one pose do not supply four independent arrivals.

<a id="en-exchange"></a>

### Would a different stop make the same launch fail?

Start from the same approach. Brake a little earlier on one run and a little later on the other. Both stops must pass the hold and speed checks, and their braking distances must differ by at most 5 cm. Sixteen cue pairs were chosen. We optimized a launch for each stop and exchanged the launch parameters, keeping the feedback controller fixed.

| Launch used | 2.5 ms | 5 ms |
| --- | --- | --- |
| Fitted to its own stop | 51/256 | 3/256 |
| Borrowed from the other stop | 0/256 | 0/256 |

The criterion here is landing within the speed check. There are 16 cues × 2 poses × 8 replays per cell. Ten cues overlap the preceding benchmark.

#### Should planning effort go into the stop or the restart?

Spend 192 simulated candidates for every decision. A fixed-stop controller searches twice at the chosen pose. The alternative searches once at each pose and picks by a short-horizon score. Each score below uses 16 cues and eight replays per cue.

| Allocation | 2.5 ms | 5 ms |
| --- | --- | --- |
| Early stop · two searches | 32/128 | 0/128 |
| Late stop · two searches | 45/128 | 2/128 |
| Choose stop · draw 1 | 39/128 | 0/128 |
| Choose stop · draw 2 | 24/128 | 2/128 |

> **Research decision**
> The plan depends on the pose. Choosing the pose in advance has yet to pay off consistently. A stronger next test would hold time, distance, motor limits and candidate count fixed, preserve the controller history and compare against replanning only after a random interruption.

<a id="en-papers"></a>

### What to read and what to compare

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

#### Which stances can the motors actually hold?

[Feasible Region: an Actuation-Aware Extension of the Support Region](https://arxiv.org/abs/1903.07999) · Orsolino et al. · 2019

A projected center of mass can sit inside a support polygon even when the required joint torques are infeasible. The paper adds actuation constraints to the support region. Use remaining joint effort after braking to judge the feasibility of transferring onto three feet.

#### A staircase that turns back on itself

[Learning Transferability: A Two-Stage Reinforcement Learning Approach for Enhancing Quadruped Robots' Performance in U-Shaped Stair Climbing](https://arxiv.org/abs/2602.14473) · Huang, Huang & Hou · 2026 · preprint

An Isaac Lab study starts with a Go2 on pyramid stairs, then transfers the policy to an indoor U-shaped staircase. A return flight tests turn and re-entry. The interruption test additionally changes when braking must begin.

These are reading recommendations. Each link opens the original publication, preprint or author page. All D1 scores come from this project’s simulations.

<a id="en-evidence"></a>

### Trace the three experiments separately

#### Scheduled route

The route file includes 3,584 rows. A row is one simulator slot within a batch. The matched top and knee controllers each use 256 slots in one shared batch. The recorded maximum position excess is measured beyond the nearest allowed joint range, in radians.

[All route trials](routes.csv) · [Replay telemetry](route-188.csv) · [Route](method/switchback.py) · [Steps](method/stride.py) · [Search](method/learn_stride.py) · [Knee control](method/extension_study.py) · [Audit](method/route_audit.py)

#### Interruption and plan exchange

The 512 search rows report four replays per method, recorded hold and pair of physics steps. The 32 exchange rows give the number of successes among eight replays for each pose and plan combination. These repeated replays share starting poses.

[Eight planners](restart-plans.csv) · [Plan exchange](exchanges.csv) · [Brake variants](method/restart_study.py) · [Launch search](method/solve_study.py) · [Pairing logic](method/paired_study.py)

The source files document the methods. Executing the studies requires the original simulation project and trained controllers. The comparison uses a component of an open-source force solver and locally adapted methods. Published systems have not been reproduced end to end.

Simulation evidence only. Hardware qualification remains open. · [Top](#start)

---

<!-- lang: zh-CN -->

<a id="zh"></a>

## 楼梯爬到一半停下，还能再起步吗？

[首页](../../README.md#zh) · [分支总览](../README.md#zh) · [提速](../speed/README.md#zh) · [固定偏载](../balance/README.md#zh) · [篮中的水瓶](../basket-bottle/README.md#zh) · [液体晃动](../load-info-sufficiency/README.md#zh)

按计划在途中停两次，D1 能继续走完两段楼梯。可一旦临时叫停，哪怕两次停下的位置只差几厘米，也可能要换一只脚先迈。我们把这两种停车方式放在一起，看看差别从哪里来。

| 按计划停步并走完全程 | 再起步用时中位数 | 平台折返 | 早期联合选脚的独立测试 |
| --- | --- | --- | --- |
| 954/1,024 | 2.24 s | 180° | 0/32 |

[两个问题](#zh-why) · [全程回放](#zh-route) · [控制与判据](#zh-rules) · [全程复核](#zh-screen) · [临时叫停](#zh-cue) · [互换起步方案](#zh-exchange) · [延伸阅读](#zh-papers) · [数据与代码](#zh-evidence)

<a id="zh-why"></a>

### 同样停得稳，下一步都迈得出去吗？

走到楼梯中段停下，脚若踩得太靠里，站着很稳，再起步时小腿却可能碰到上一级。D1 的前后脚还分处两级台阶。抬起其中一只，另外三条腿就得重新分担重量。

#### 预定停步

事先知道停在哪一级，控制器可以提前安排落脚，让机身停在熟悉的姿态上，再从容起步。

#### 临时叫停

临时叫停可能恰逢摆腿。控制器只能从当下的腿位开始制动。换一个停姿，下一步是否更容易，正是要检验的问题。

> **目前的判断**
> 已知路线上的两段楼梯可以作为基准。配对试验表明，起步动作对停姿很敏感。但给两种方法相同的计算预算后，暂未看到制动与起步联合规划的稳定优势。

<a id="zh-route"></a>

### 从起步到登顶，连续看完两次停步再出发

D1 从距首级约 2.8 米处空载站立出发。先爬 14 级，在长 1.75 米的平台上绕过中间扶手折返，再爬 14 级。两段楼梯净宽均为 1.55 米，每级高 15 厘米、深 31.5 厘米。全程不重置机器人。

▶ [验证 A 组，第 188 号环境。每秒 25 帧，转弯时切到俯视视角。点下方按钮可定位到关键时刻。](route.webm)

把进度条拖到 19.88 秒。机身俯仰角的绝对值约为 18.8°，速度只有 0.026 米/秒。两只前脚分别承受约 44、53 牛，两只后脚约 24、27 牛。D1 已经站稳，前后承重却相差近一倍。贸然把背调平，反而会改变原有的平衡。

[1,644 帧同步记录](route-188.csv)

<a id="zh-rules"></a>

### 一次全程成功，究竟要过哪些关？

控制器已知楼梯尺寸，也能读取仿真中的位置、朝向和速度。训练用交叉熵法反复抽取步态参数，保留表现较好的组合，再围绕它们采样，逐步得到覆盖助走、登阶、停步和转弯的反馈步态库。这一阶段没有追加 PPO 更新。

步态库按阶段指定落脚点，逆运动学把它们换算成关节目标，再根据支撑力估计和机身反馈进行调整。平台折返用对角小跑，随后对准第二段楼梯入口。切换动作时，机身和足底接触状态连续演化。

| 检查项 | 通过条件 |
| --- | --- |
| 踏面支撑 | 每只脚在指定踏面上连续 3 帧有效承重，采样频率 50 赫兹。接触点要避开边缘，竖直力超过 5 牛并大于水平合力。 |
| 中途停步 | 前脚在第 7 级，后脚在第 6 级。最后 0.40 秒四脚持续支撑，机身速度低于 0.12 米/秒，角速度低于 0.55 弧度/秒。 |
| 再起步 | 前进至少 0.63 米，四只脚都在更高一级或以上承过重。须在 2.30 秒内连续 10 帧满足进度条件。 |
| 折返与终点 | 转过 180°，允许偏差 12°，对准第二段楼梯，最后在第 14 级停稳。 |
| 失败条件 | 非足部接触超过 5 牛、倾角超过 0.65 弧度、越界、关节转速超过 28.01 弧度/秒或力矩超过 33.501 牛·米均判失败。 |

> **只余 60 毫秒**
> 两批验证中，两个梯段达到再起步条件的用时中位数都是 2.24 秒，距离截止时间只差 3 个控制周期。

<a id="zh-screen"></a>

### 换一种检查标准，还剩多少次成功？

- 验证 A · 5 毫秒  **479 / 512**
- 验证 B · 5 毫秒  **475 / 512**
- 全程四次停步  **485 / 512**
- 延长助走与停驻  **461 / 512**
- 复测 A · 2.5 毫秒  **342 / 512**

主结果只合并 A、B 两组。1,024 次中完成 954 次，成功率 93.16%，按本楼梯的起点抽样方式计算，Wilson 95% 置信区间为 91.45%～94.55%。左转和右转各测 512 次，分别通过 487 次和 467 次。其余各行另做实验，分母不能相加。

物理步长减半后，A 组少通过 137 次。149 次未通过物理或停步检查的试验中，有 138 次最早的非足部碰撞发生在右前膝。另有 21 次只差踏面承重时长。步长改变后，实际发生的碰撞也随之改变。

| 主验证 | 全程通过 | 另限制越限 ≤0.010 弧度 | 同时满足 ≤0.001 弧度及 ≤21 弧度/秒 |
| --- | --- | --- | --- |
| A | 479/512 | 450 | 0 |
| B | 475/512 | 444 | 0 |

21 弧度/秒是电机模型的空载转速，求解器设定为 28 弧度/秒。这里仅按新阈值筛选已有试次，无法据此推断修改限位后的运动结果。

#### 若提前预判膝关节伸展呢？

修正器根据膝角与伸展速度，预判膝关节快要伸直时，提前调小伸展目标。它只改目标角度，仿真状态保持连续。下表的配对参照已将末级站位前移 16 毫米，与最初 A、B 组的控制器有别。

| 控制器 | 全程通过 | 全程通过且满足两项附加条件 |
| --- | --- | --- |
| 末级前移，配对 | 248/256 | 0/256 |
| 加入膝部修正，配对 | 155/256 | 113/256 |
| 膝部修正，独立验证 | 304/512 | 233/512 |

<details>
<summary>查看膝部修正后的全程回放</summary>

▶ [独立验证第 470 号环境。关节峰值 19.61 弧度/秒，未测得位置越限。两次再起步用时分别为 2.28 和 2.26 秒。](adjusted.webm)

</details>

> **值得保留的取舍**
> 膝部修正让更多试次满足严格的关节条件，代价是全程完成次数减少。即使楼梯几何完全已知，离实机应用仍有距离。

<a id="zh-cue"></a>

### 临时叫停后，难点转到哪一步？

早期试验挑出 64 次原本能爬到较高位置的空载轨迹，在途中发出停车指令。对每个存档状态尝试 8 种制动方式，给 1.80 秒停稳。52 个起点至少有一种方法能停住。部分起点有多种可行制动方式，合计得到 136 个合格停姿。

▶ [直接恢复登阶策略，最大前进距离为 0.062 米。](direct.webm)

▶ [先短暂蹬地再恢复策略，最大前进距离达 2.174 米，但关节转速超限。](push.webm)

同一叫停时刻、同一制动动作，种子 122051。这里特意选了差异较大的一例。分支试验恢复了物理姿态与速度，接触和控制器历史则已重置。

136 个停姿直接恢复策略，没有一次达到短程进度要求。每个停姿再试 8 种续行方案，含对照和短促蹬地，共 1,088 个分支。只有 5 次达到进度，2 次保持到结束，兼顾转速限制的为 0。在另留的 32 个叫停时刻上，联合选择和先停后选也都没有成功。

#### 给起步规划更多算力，能解决吗？

随后在 16 个记录停姿上比较 8 种起步法，包括直接恢复、渐变交接、前腿或后腿先行的慢步、蹬地、随机搜索、交叉熵搜索和退火搜索。每个停姿回放 4 次，每种方法共 64 次。跨所有步长组合看，只有后三种方法出现过登顶停稳。

▶ [种子 122060，5 毫秒步长回放。登顶停稳，关节转速达 28.028 弧度/秒，略超阈值。](plan-5.webm)

▶ [同一方案，步长改为 2.5 毫秒。本次停稳，关节转速峰值为 25.994 弧度/秒。](plan-2p5.webm)

用 5 毫秒步长求得的退火方案，在相同步长下回放 64 次，有 19 次登顶停稳，但全部超速。把步长减半再试，6 次既停稳又达标，却只来自两个起始停姿。同一姿态回放 4 次，不能当作独立到达了 4 次。

<a id="zh-exchange"></a>

### 换个相近的停姿，原来的起步方案还管用吗？

从同一次助走出发，一次稍早刹车，一次稍晚。要求两者都能停稳并满足转速限制，制动距离相差不超过 5 厘米。选出 16 对这样的停姿，各自优化起步动作，然后互换起步参数，反馈控制器保持不变。

| 起步动作 | 2.5 毫秒 | 5 毫秒 |
| --- | --- | --- |
| 针对当前停姿求解 | 51/256 | 3/256 |
| 换用另一停姿的方案 | 0/256 | 0/256 |

统计的是登顶停稳且转速合格的次数。每格包含 16 个叫停时刻 × 2 个停姿 × 8 次回放，其中 10 个叫停时刻也用在前面的起步对照中。

#### 算力该用在选停姿，还是优化起步？

每次决策都试算 192 条候选轨迹。固定停姿的方法在同一姿态上搜索两次，联合方法则对早停、晚停各搜索一次，再按短期得分择优。下表每格为 16 个叫停时刻，每个回放 8 次。

| 算力分配 | 2.5 毫秒 | 5 毫秒 |
| --- | --- | --- |
| 固定早停，搜索两次 | 32/128 | 0/128 |
| 固定晚停，搜索两次 | 45/128 | 2/128 |
| 联合选择，第一组采样 | 39/128 | 0/128 |
| 联合选择，第二组采样 | 24/128 | 2/128 |

> **研究判断**
> 停姿确实会影响起步动作的适用性。至于提前挑选停姿值不值得，现有收益还不稳定。下一步应保留控制器历史，随机触发叫停，在相同时间、距离、电机限制与候选数量下，对照“停稳后再规划”能做到什么程度。

<a id="zh-papers"></a>

### 相关论文解决了什么

#### 从一个静态站姿走到下一个

[Optimized Static Gait for Quadruped Robots Walking on Stairs](https://linqi-ye.github.io/docs/2021Optimized%20Static%20Gait%20for%20Quadruped%20Robots%20Walking%20on%20Stairs.pdf) · Ye 等 · 2021

论文先求楼梯上的静态站姿，再优化摆腿次序和步长，用仿真检查从一个站姿向下一个站姿过渡的过程。 可从这里了解怎样提前规划稳定的步态。本实验还要从行进中刹停，并在限时内恢复。

#### 迈到哪里，还要看何时迈

[Motion Planning for Quadrupedal Locomotion: Coupled Planning, Terrain Mapping and Whole-Body Control](https://arxiv.org/abs/2003.05481) · Mastalli 等 · 2020

该工作在同一张地形代价图上联合选择机身运动、步时和落脚点，用无导数搜索处理复杂地形带来的局部最优问题。 机身运动和落脚点联合规划已有先例。这里若要形成新贡献，需要证明提前考虑停后起步确有收益。

#### 让机身轨迹与落脚点配合

[TAMOLS: Terrain-Aware Motion Optimization for Legged Systems](https://arxiv.org/abs/2206.14049) · Jenelten 等 · 2022

TAMOLS 根据高程图联合优化机身运动和落脚点，再通过反馈应对扰动。楼梯是论文中的测试场景之一。 可让规划器获得同一份地形信息，从实测停姿开始重规划，作为强对照。

#### 可用于对照的在线规划方法

[Full-Order Sampling-Based MPC for Torque-Level Locomotion Control via Diffusion-Style Annealing](https://arxiv.org/abs/2409.15610) · Xue 等 · 2024

DIAL-MPC 使用全阶动力学模型，按照逐步收敛的采样计划，在线迭代改进一批候选控制序列。 当前搜索只在少数停姿上奏效，更有必要引入强力的续行规划器。这里的小规模搜索采用了不同的动力学与代价函数。

#### 电机能撑住哪些姿态

[Feasible Region: an Actuation-Aware Extension of the Support Region](https://arxiv.org/abs/1903.07999) · Orsolino 等 · 2019

质心投影落在支撑多边形内，关节仍可能出不了足够的力。论文把力矩约束也算进去，缩小了真正能维持的支撑范围。 可用刹停后的关节余量判断能否转入三足支撑。

#### 折返楼梯已有直接先例

[Learning Transferability: A Two-Stage Reinforcement Learning Approach for Enhancing Quadruped Robots' Performance in U-Shaped Stair Climbing](https://arxiv.org/abs/2602.14473) · Huang, Huang & Hou · 2026 · 预印本

这项研究先让 Go2 在 Isaac Lab 的金字塔形楼梯上训练，再迁移到室内折返楼梯。 折返楼梯检验转弯和重新入梯。临时叫停还会改变必须开始制动的时刻。

链接指向原文、预印本或作者项目页。文中的 D1 成绩均来自本项目仿真。

<a id="zh-evidence"></a>

### 分开核查三组实验

#### 预定停步全程

全程表共 3,584 行，每行代表对应批次中的一个仿真环境。末级前移与膝部修正两组共享一批试验，各占 256 个环境。位置越限量记录关节超出允许角度范围的最大值，单位为弧度。

[全程逐次结果](routes.csv) · [回放数据](route-188.csv) · [折返路线](method/switchback.py) · [步态](method/stride.py) · [参数搜索](method/learn_stride.py) · [膝部反馈](method/extension_study.py) · [判据复核](method/route_audit.py)

#### 中断与互换起步方案

搜索表 512 行，按方法、停姿、求解和复测步长分组，每行汇总 4 次回放。互换表 32 行，分别给出每种停姿与方案组合在 8 次回放中的成功数。重复回放共享起始停姿。

[八种起步方法](restart-plans.csv) · [动作互换](exchanges.csv) · [制动方案](method/restart_study.py) · [起步搜索](method/solve_study.py) · [配对规则](method/paired_study.py)

代码供查阅实现细节，运行需要原仿真工程与控制器。对照中使用了开源力分配器的部分实现和本地改写的方法，没有端到端复现整套论文系统。

以上均为仿真证据，实机验证尚未完成。 · [返回顶部](#start)
