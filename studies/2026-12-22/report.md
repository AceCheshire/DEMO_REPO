# Quadruped recovery from sudden stops on switchback stairs

**Abstract** A quadruped stopped mid-stride needs room to set its feet down and enough clearance to climb again. We simulated an unloaded Agibot D1 receiving one unexpected stop command on each flight of a switchback staircase. With 380 and 100 ms pauses after the first two recovery steps, 672 of 1,024 starts completed the route at both physics step sizes. Tighter joint checks left 594 successes. With a 20 cm travel limit at each stop, 223 qualified.

| Matched starts | Finished at 5 and 2.5 ms | Tighter joint checks | Also within 20 cm |
| --- | --- | --- | --- |
| 1,024 | 65.6% | 58.0% | 21.8% |

## Introduction

A robot climbing a narrow staircase may need to yield to a person coming down. If the command arrives while two feet are swinging, the controller can complete their placement or try to bring them back. Finishing the step takes space. Bringing the feet back changes the posture from which the robot must lift a leg again.

A sudden stop in this study means a stop command issued without advance notice during ascent. The motors stay active. The controller has time to decelerate, establish support and wait for permission to move. The location of the next riser matters throughout this sequence.

[Ye et al.](https://linqi-ye.github.io/docs/2021Optimized%20Static%20Gait%20for%20Quadruped%20Robots%20Walking%20on%20Stairs.pdf) optimized the standing posture and leg sequence for static stair climbing. [Mastalli et al.](https://arxiv.org/abs/2003.05481) and [Jenelten et al.](https://arxiv.org/abs/2206.14049) coupled foothold selection with body motion on uneven terrain. We examine the transition between a moving stride and a stationary stance when the robot learns of the stop only after the stride has begun.

We first measure the space and time needed to stop. We then vary the stance at release, trace contacts that occur after a successful restart and test the complete climb under two numerical settings.

## Task and controller

### 2.1 Staircase and commands

We simulated an unloaded D1 EDU in Isaac Lab with GPU PhysX. The robot starts upright about 2.8 m before a mapped staircase. Each flight has fourteen 15 cm risers and 31.5 cm treads within a clear width of 1.55 m. D1 climbs the first flight, turns 180° on a 1.75 m landing, climbs the return flight and settles on the last tread.

On each flight we drew the intended rear-foot tread uniformly from treads 4 through 10. We sampled the command time uniformly from ticks 1 through 37 of a 38-tick stride. Each control tick lasted 20 ms. The physics engine advanced in increments of 5 or 2.5 ms between commands.

The two recordings follow the same continuous climb at 5 ms, batch A, environment 143. This trial used 360 and 120 ms pauses after the first two recovery steps. Two feet lacked qualifying support at each stop command. The video clock resets at the command and again at release, marked GO.

- [First flight · The command arrived on tick 13. D1 advanced 23.5 cm by release and met the restart criterion 2.24 s later.](stop-first.webm)
- [Return flight · The command arrived on tick 23. D1 advanced 9.9 cm by release and met the criterion 2.22 s later.](stop-second.webm)

### 2.2 From braking to the next stride

An ordinary climbing stride moves D1 forward by one tread in 0.76 s, followed by a 0.56 s pause. On receiving the command, the controller continues the current placement under feedback. It then holds the planted targets, with the front feet one tread above the rear feet. The simulator issues the release command 1.80 s after the stop command.

At release the controller uses a stored first stride and a second stride with a push-off. It shortens the pauses after these two steps and then restores the ordinary cadence. A correction based on knee position and extension rate bends the knee as it approaches its limit. A coupled hip adjustment changes the path of the lower leg. The controller reuses these references at every stop. We kept the learned policy weights fixed throughout.

## Evaluation protocol

**Stable stop.** During the last 0.40 s before release, all four feet must carry load on the assigned treads for 20 consecutive readings. Body speed must stay below 0.12 m/s and angular speed below 0.55 rad/s. At release the body may be up to 5 cm behind or 63 cm ahead of its position at the command.

**Timely restart.** Starting at release, D1 has 2.30 s to advance at least 0.63 m, the depth of two treads. Each foot must have carried weight at least one level above its starting tread. The combined condition must hold for ten consecutive readings, or 0.20 s. We continue checking the robot throughout the 2.30 s window.

**Route completion.** Both holds and restarts must qualify. D1 must also establish support on the prescribed treads, settle on the landing, turn and finish the return flight. The original checks reject non-foot contact above 5 N, tilt above 0.65 rad, boundary violations, joint speeds above 28.01 rad/s and torque above 33.501 N·m.

**Additional checks.** We separately require joint speeds of at most 21 rad/s and joint position excursions no more than 0.001 rad beyond a limit. We measure stopping travel as the largest forward displacement of the base origin between command and release. A distance limit applies to this peak, even if D1 moves back before release.

## Experiment 1 · Stopping distance

A controller that finishes the current stride can arrive at a familiar stance after either a planned or an unexpected command. We compared 512 pairs of approaches with the same gait. For the planned stop, the command came at the end of the stride. For the unexpected stop, it came during the stride. Each trial ended at the first landing.

| Measure | Planned | Unexpected |
| --- | ---: | ---: |
| Median peak travel | 3.0 cm | 15.7 cm |
| Median time to confirm stable support | 0.54 s | 0.92 s |
| Timely restart and landing | 504 / 512 | 504 / 512 |
| Also within 20 cm | 504 / 512 | 299 / 512 |
| Stable support confirmed by 1.00 s | 504 / 512 | 319 / 512 |

We computed the medians over the 506 pairs in which both stops qualified. In 385 pairs, at least one foot lacked support when the unexpected command arrived. At release, the median distance between the two recorded body positions was only 0.17 mm. The extra travel and settling time allowed the two approaches to converge on nearly the same stance.

<!-- recovery stops -->

The time and distance checks filter the recorded trajectories. The release time remains 1.80 s. The last two rows of the table apply each additional condition separately.

We next tested a way to conserve space. If the command arrived during the first seven ticks of a stride, within 140 ms, D1 brought the lifted feet back to their previous tread. It completed the placement for later commands. On 512 two-flight starts at 5 ms, the number of routes satisfying a 20 cm limit at both stops rose from 169 to 270. Without that limit, the count fell from 480 to 442.

- [Complete the step · The rear feet reach tread 10. Peak travel is 29.3 cm and the restart takes 2.22 s.](stop-finishFoot.webm)
- [Return the feet · The rear feet settle on tread 9. Peak travel is 3.0 cm and the restart takes 2.28 s.](stop-putBack.webm)

## Experiment 2 · Restart posture

A stable robot can still hit a riser on the next swing. We isolated this effect by reconstructing 128 planned stances at zero velocity. We shifted the entire stance forward, widened the front-foot spacing or applied both changes. The original stride restarted from all 128 unmodified stances at each physics step size. Moving the stance forward 60 mm or widening the front feet by 100 mm reduced that count to zero in both simulations.

Smaller changes interacted. At 5 ms, adding 30 mm to front-foot spacing left 124 successful restarts. A 30 mm forward shift alone left 63. Applying both changes left one. A stride adjusted to the stopped feet recovered 123 of those 128 cases.

<!-- recovery posture -->

We then examined stances reached by braking from a faster learned gait. Zeroing the body and joint velocities left the original stride with zero successful restarts in two sets of 52 and 320 holds. The result held at both physics steps on two repetitions. Removing residual motion left the foot positions unchanged.

For the faster approach, a predictor used the current motion to score up to 17 braking times, from immediately to 0.32 s after the command in 20 ms increments. D1 then shifted its weight into a supported stance. The 1.80 s interval still began at the command. At release, the controller blended measured foot positions with the reference stride, giving the measurements about 81% weight at the front and 69% at the rear. It blended the first five motor commands with the braking targets.

We compared four ways to resume climbing from the same 128 recorded stops. Directly restoring the learned policy, ramping the requested speed over 0.28 s and recalling the joint angles at the stop command each yielded zero timely restarts. The adjusted feedback gait succeeded in 114 cases. The four recordings illustrate a single brake, seed 715760. At release each replay restores the same measured pose and velocity. We counted each starting state once per method.

- [Direct return · The right rear lower leg hit the stair 0.52 s after release.](stop-direct.webm)
- [Adjusted stride · D1 passed the restart test at 2.22 s and settled on the landing at 11.96 s.](stop-adjust.webm)

The two other methods tried to recover the motion that preceded braking. A speed ramp changes the request to the policy. Recalling the joint angles changes the configuration of the legs. Neither action alone determines which feet can carry weight when the policy takes over.

- [Speed ramp · The right front lower leg made contact at 0.18 s, before the ramp ended.](stop-speed.webm)
- [Joint recall · The left rear lower leg struck the stair at 0.46 s.](stop-recall.webm)

In a separate handover test, switching back to the learned policy at 2.28 s gave 113 timely restarts in 128 trials. None reached the landing within all checks. Keeping the feedback gait through arrival gave 111 qualifying landings. In a continuous test starting from a lying posture, 1,395 of 1,536 starts reached the scheduled command, 1,122 held, 1,014 restarted on time and 980 reached the first landing within the prescribed checks.

## Experiment 3 · Contact after restart

A robot can pass the two-tread progress test and strike the staircase on the fourth step. To locate these failures, we replayed a fixed controller at physics steps of 5 ms and 2.5 ms while keeping commands 20 ms apart. A reference gait with 360 and 120 ms pauses, a second-step push-off and an adjusted final stance completed 955 of 1,024 routes at 5 ms. At 2.5 ms, the same starts yielded 562 completions. All 955 completions at 5 ms exceeded 21 rad/s at some point.

A separate test at 2.5 ms isolated the fourth step after release. Two trials received the command on tick 15 and stopped on treads 4 and 5. Both restarted on time. In replay A the right front lower leg cleared tread 9. In replay B the simulator registered contact 3.54 s after release.

The side views show the projected leg mesh in green and the extra area enclosed by its convex hull in orange. The hull bridges the curved inner edge of the leg. At 3.54 s the mesh in replay B cleared the step by 26.93 mm, while the reconstructed hull overlapped it by 0.39 mm. Negative clearance indicates overlap. The [recorded outlines](stop-clearance.json) are 40 ms apart. We used the simulator’s contact sensor to score each trial.

- [Replay A · D1 advanced 21.4 cm after the command, cleared the edge and reached the landing.](stop-legA.webm)
- [Replay B · D1 advanced 20.7 cm. The simulator detected right front lower-leg contact at 3.54 s.](stop-legB.webm)

We repeated the timing comparison with knee correction active. These two selected recordings show how the first two pauses affect clearance several steps later. We excluded these illustrative runs from the trial counts.

- [360 / 120 ms · D1 restarted in 2.14 s. Its right front lower leg struck the stair at 3.62 s.](stop-baseWait.webm)
- [400 / 100 ms · D1 restarted in 2.20 s and completed both flights within the tighter joint checks.](stop-slowWait.webm)

## Experiment 4 · Two-flight recovery

To measure repeatability, we tested three controller settings on the same 1,024 starts, in two batches of 512. We ran every setting at both physics step sizes. The initial perturbation, turn direction, target treads and command phases were matched across replays. A start counted as a paired success only when it passed at both step sizes. Starts lost before the first command remained in the denominator.

We varied the standing start with independent Gaussian perturbations. The standard deviations were 4, 6 and 1 mm in the three position coordinates, 0.008, 0.008 and 0.010 rad in roll, pitch and yaw, and 0.008 rad at each joint.

All three settings used a nose-up pitch of 0.360 rad on the first step onto each flight. The reference hip correction coefficient was −0.26. We increased its magnitude to −0.30 in one comparison. In another, we kept the reference coefficient and shortened the first pause from 400 to 380 ms. The second pause remained 100 ms.

| Paired successes out of 1,024 | Reference | Stronger hip correction | Shorter pause |
| --- | ---: | ---: | ---: |
| Full route | 669 | 675 | 672 |
| With tighter joint checks | 596 | 601 | 594 |
| Joint checks and 2.26 s deadline | 11 | 24 | 434 |
| Joint checks and 20 cm limit | 200 | 216 | 223 |

The last two comparisons each add one condition to the joint checks. The deadline applies to both restarts. The distance limit applies to both stops and keeps the original 2.30 s deadline.

### 7.1 Results by physics step

| Shorter first pause | 5 ms | 2.5 ms | Both | Paired rate |
| --- | ---: | ---: | ---: | ---: |
| Full route | 883 | 779 | 672 | 65.6% |
| With tighter joint checks | 793 | 777 | 594 | 58.0% |
| Joint checks and 2.26 s deadline | 663 | 671 | 434 | 42.4% |
| Joint checks and 20 cm limit | 290 | 289 | 223 | 21.8% |

<!-- recovery routes -->

The paired count depends on which starts succeeded. Under the tighter joint checks, 199 starts passed only at 5 ms and 183 only at 2.5 ms. That left 594 shared successes despite similar totals in the two columns.

### 7.2 Sensitivity to the deadline

Across the 400 starts that passed the tighter joint checks with both pause schedules at both physics steps, the median reduction in the slowest restart was 20 ms. Of the 434 paired starts that met the 2.26 s deadline with the shorter pause, 420 met it exactly. Moving the deadline one tick earlier, to 2.24 s, left 14. The large change in the count reflects how closely the restart times cluster around the cutoff.

## Discussion

The route imposes two distinct demands. During braking, completing the current step can preserve a repeatable stance at the expense of forward travel. At release, the stance determines how much clearance the lower leg has as the next foot swings forward. The paired approaches expose the first effect. The controlled shifts and changes in foot spacing isolate the second.

The choice of controller depends on the available space and time. The stronger hip correction yielded the most paired completions under the tighter joint checks, 601. The shorter pause yielded the most paired completions with 40 ms to spare, 434. A 20 cm travel limit reduced every setting to at most 223 paired successes. For a narrow staircase, the braking motion remains a central design problem.

## Limitations

All trials used a simulated, unloaded D1 on one mapped staircase. We supplied the stop commands directly and kept the motors powered. Perception, moving pedestrians, payload motion and power loss were outside the experiment. The 20 cm filter tracks the base origin at 50 Hz and excludes the reach of swinging feet and the body outline.

The restored and synthetic stances isolate individual mechanisms. A continuous climb also carries the preceding contact history and includes failures before the command. The first-landing tests have a shorter endpoint than the two-flight test. The two numerical settings replay the same starts and provide no independent hardware validation.

## Conclusion

On the mapped switchback, 672 of 1,024 starts completed both interruptions, the turn and the climb at both physics step sizes with the 380 / 100 ms schedule. Requiring tighter joint behavior left 594 starts. Requiring the robot to stay within 20 cm of each command position left 223. Improving recovery in restricted space will require controlling where the feet settle as well as when the next step begins.

## Data and reproducibility

Run [verify_results.py](verify_results.py) with `python3 -B verify_results.py` in the downloaded study directory. The checker uses the Python standard library. It matches starts by random seed and environment index, checks both command schedules and recounts the intersections. To reproduce the shorter pause result, select `aimFaster` and `aimFasterB` in the trial table for both physics steps.

- The [trial table](stop-options.csv), [paired outcomes](stop-physics.csv), [reference routes](stop-routes.csv) and [controller settings](stop-settings.json) contain the two-flight comparisons.
- The [matched approaches](stop-poses.csv), [stance interventions](stop-geometry.csv) and [velocity tests](stop-velocity.csv) document the stopping and posture experiments.
- The [restart trials](stop-branches.csv), [handover trials](stop-handover.csv), [position commands](stop-cues.csv) and [continuous starts](stop-live.csv) cover the faster approach.
- The [course controller](method/interrupt_course.py), [restart implementation](method/sudden_study.py), [timing predictor](method/cue_delay.py), [predictor parameters](stop-selector.npz) and [evaluation code](method/interrupt_audit.py) describe the simulation methods. Replaying the controllers requires Isaac Lab, the robot model, the task code and the trained policies.

## References

1. L. Ye et al. (2021). [Optimized Static Gait for Quadruped Robots Walking on Stairs](https://linqi-ye.github.io/docs/2021Optimized%20Static%20Gait%20for%20Quadruped%20Robots%20Walking%20on%20Stairs.pdf).
2. C. Mastalli et al. (2020). [Motion Planning for Quadrupedal Locomotion: Coupled Planning, Terrain Mapping and Whole-Body Control](https://arxiv.org/abs/2003.05481).
3. F. Jenelten et al. (2022). [TAMOLS: Terrain-Aware Motion Optimization for Legged Systems](https://arxiv.org/abs/2206.14049).

---

<!-- lang: zh-CN -->

# 四足机器人在折返楼梯上的临时停步与再起步

**摘要** 四足机器人在迈步途中被叫停，既要留出落脚的空间，也要让下一步能顺利迈过台阶。我们在仿真中让空载 Agibot D1 攀登折返楼梯，在每段楼梯上各临时叫停一次。再起步后的前两步分别停顿 380 和 100 毫秒时，1,024 个起点中有 672 个在两种物理步长下都走完了全程。加严关节检查后，仍有 594 个通过。若再要求每次叫停后机身前移不超过 20 厘米，则只剩 223 个。

| 配对起点 | 两种步长下均完成全程 | 加严关节检查后 | 再限距 20 厘米 |
| --- | --- | --- | --- |
| 1,024 | 65.6% | 58.0% | 21.8% |

## 引言

在狭窄的楼梯上，机器人爬到一半，可能需要停下来给下楼的行人让路。假如此时正有两只脚悬空，控制器可以让它们继续向前落地，也可以尝试把脚收回。前者需要留出一段距离，后者则会改变再起步时的支撑姿态。

本文所说的“临时叫停”，是指机器人事先不知道要停在哪一级，登阶途中才收到停步指令。此时电机仍在出力。机器人需要减速、站稳，等到允许通行后再迈步。从收到指令到重新起步，脚和下一级台阶边缘之间的距离始终影响着动作选择。

[Ye 等人](https://linqi-ye.github.io/docs/2021Optimized%20Static%20Gait%20for%20Quadruped%20Robots%20Walking%20on%20Stairs.pdf)研究了静态登阶时的站姿和迈腿顺序。[Mastalli 等人](https://arxiv.org/abs/2003.05481)和 [Jenelten 等人](https://arxiv.org/abs/2206.14049)则把落脚点与机身运动结合起来规划，以适应起伏地形。本文关注的是从行进到站稳、再从站稳到行进的过程。收到指令时，当前这一步已经开始。

我们先测量停稳需要的空间和时间，再改变起步时的站姿，追查机器人已经恢复前进却仍会撞上台阶的原因。最后，用两种物理步长复测整条路线，检查同一批起点能否重复通过。

## 任务与控制方法

### 2.1 楼梯与停步指令

我们在 Isaac Lab 中使用 GPU PhysX 仿真空载 D1 EDU。D1 从距第一级台阶约 2.8 米处站立出发。折返楼梯的尺寸已知，两段各有 14 级，每级高 15 厘米，踏面深 31.5 厘米，梯段净宽 1.55 米。D1 爬完第一段，在进深 1.75 米的平台上转身 180°，随后沿第二段上楼，在最后一级踏面上停稳。

在每段楼梯上，我们都从第 4 至第 10 级中等概率选定一级，作为后脚的目标落点。迈出这一步需要 38 个控制周期，停步指令在前 37 个周期中随机选一个发出，每个周期被选中的概率相同。控制周期固定为 20 毫秒，物理仿真的步长则分为 5 毫秒和 2.5 毫秒两种。

以下两段录像取自同一次连续仿真，物理步长为 5 毫秒，对应 A 组第 143 号环境。该次试验中，再起步的前两步分别停顿 360 和 120 毫秒。两次收到停步指令时，都有两只脚尚未形成有效支撑。画面中的计时器在叫停和放行时各归零一次，GO 表示允许通行。

- [第一段楼梯 · 第 13 个周期收到指令。到允许再起步时，机身前移了 23.5 厘米，随后用 2.24 秒达到再起步要求。](stop-first.webm)
- [折返后的第二段 · 第 23 个周期收到指令。机身前移了 9.9 厘米，再起步用时 2.22 秒。](stop-second.webm)

### 2.2 从减速到重新迈步

正常登阶时，D1 用 0.76 秒向前迈过一级，再停顿 0.56 秒。收到停步指令后，控制器根据反馈让 D1 迈完这一步，然后保持四脚落地时的目标姿态，前脚比后脚高一级。自叫停算起，仿真器在 1.80 秒后发出通行指令。

恢复通行后，控制器先调用预先设定的起步动作，第二步加入蹬伸。前两步落地后的停顿都缩短，随后恢复平时的节奏。膝关节接近伸展极限时，控制器根据膝关节角度和伸展速度提前屈膝，髋关节随之调整，改变小腿的摆动路径。每次起步都复用同一套参考动作。实验全程保持已训练的策略权重不变。

## 评价方法

**停稳。** 允许再起步前的最后 0.40 秒内，连续检查 20 次。每次检查时，四脚都须在指定踏面上承重，机身线速度低于 0.12 米/秒，角速度低于 0.55 弧度/秒。与收到停步指令时相比，恢复通行时的机身位置最多可后退 5 厘米或前移 63 厘米。

**按时再起步。** 从允许通行开始计时。D1 须在 2.30 秒内从停稳处向前移动至少 0.63 米，相当于两个踏面的进深。每只脚都要比起步时至少登高一级，并在更高的踏面上承重。上述进展须连续保持 10 个控制周期，即 0.20 秒。即使提前达标，仍要检查完整的 2.30 秒。

**完成全程。** 两次停步和两次再起步都要达标。D1 还须在指定台阶上形成支撑，在中间平台停稳、转身，再爬完第二段。按原有判据，若足部以外的部位受到超过 5 牛的接触力、机身倾角超过 0.65 弧度、运动越界、关节转速超过 28.01 弧度/秒，或力矩超过 33.501 牛·米，该次试验均判为失败。

**附加检查。** 加严关节检查时，要求关节转速不超过 21 弧度/秒，关节角度超出限位的幅度不超过 0.001 弧度。制动距离取叫停至允许通行期间，机身坐标原点沿上楼方向的最大前移量。即便停稳前又退回一段，仍按最远到达的位置计算。

## 实验一 · 停步所需的距离

如果允许机器人迈完当前一步，无论是否事先知道停步位置，它都有机会以熟悉的姿态站稳。我们让 D1 以相同步态上楼，做了 512 组配对试验。计划停步时，指令在一步结束时发出。临时叫停时，指令在迈步途中发出。两种情况下都以抵达第一段楼梯的平台为终点。

| 指标 | 计划停步 | 临时叫停 |
| --- | ---: | ---: |
| 最大前移量的中位数 | 3.0 厘米 | 15.7 厘米 |
| 确认站稳所需时间的中位数 | 0.54 秒 | 0.92 秒 |
| 按时再起步并抵达平台 | 504 / 512 | 504 / 512 |
| 另要求前移不超过 20 厘米 | 504 / 512 | 299 / 512 |
| 另要求在 1.00 秒内确认站稳 | 504 / 512 | 319 / 512 |

两种指令下都能停稳的共有 506 组，表中的中位数按这 506 组计算。其中 385 组在临时叫停的那一刻，至少有一只脚尚未形成有效支撑。等到允许再起步时，同组两次试验的机身位置已相当接近，相距仅 0.17 毫米（中位数）。D1 多向前走了一段，也多花了一些时间，最终站姿却与计划停步时十分接近。

<!-- recovery stops -->

调整时间和距离只会重新筛选已记录的轨迹。允许再起步的时刻始终是叫停后 1.80 秒。表格最后两行分别考察限距和限时的影响。

为了缩短制动距离，我们又测试了一条收脚规则。若在迈步的前 7 个周期内，也就是前 140 毫秒内收到指令，D1 就把悬空的脚收回原来的踏面。再晚一些收到指令，则继续向前落脚。物理步长为 5 毫秒时，在 512 个双梯段起点中，两次叫停后都能将前移量控制在 20 厘米以内并完成全程的起点从 169 个增至 270 个。撤去这项限距要求，完成全程的起点反而从 480 个降至 442 个。

- [继续迈步 · 后脚落在第 10 级。机身最多前移 29.3 厘米，再起步用时 2.22 秒。](stop-finishFoot.webm)
- [收回双脚 · 后脚回到第 9 级。机身最多前移 3.0 厘米，再起步用时 2.28 秒。](stop-putBack.webm)

## 实验二 · 停姿与再起步

机器人即使已经站稳，下一次摆腿时仍可能撞上台阶。为了单独考察停姿的影响，我们重建了 128 个计划停步后的站姿，并将初始速度清零。随后分别把整个站姿前移、增大两前脚间距，或同时做这两项调整。使用原步态时，未经改动的 128 个站姿在两种物理步长下都能成功起步。只要将站姿前移 60 毫米，或把前脚间距增大 100 毫米，两种步长下的成功次数就都降至零。

幅度更小的调整也会相互影响。物理步长为 5 毫秒时，仅将前脚间距增大 30 毫米，仍有 124 次成功。仅将站姿前移 30 毫米，有 63 次成功。两项改动叠加后，只剩 1 次成功。改用根据停稳时脚的位置调整过的步态，同样的 128 次试验中有 123 次能够重新起步。

<!-- recovery posture -->

随后，我们检查了 D1 用较快的学习策略登阶、制动后留下的站姿。两组试验分别有 52 和 320 个停姿。即使将机身和关节速度全部清零，原步态在两组中也都未能成功起步。两种物理步长各重复两次，结果一致。清除残余速度并没有改变脚与台阶边缘的相对位置。

快速登阶时，控制器先根据当前运动状态选定制动时机。从收到指令起，每隔 20 毫秒设一个候选时刻，最晚到 0.32 秒，预测器最多比较 17 个候选时刻。随后，D1 调整重心，逐渐转入四脚支撑。无论选择何时制动，放行时间都从叫停时算起，仍为 1.80 秒。再起步时，控制器将实测落脚位置与参考步态相结合。前脚位置约有 81% 取自实测值，后脚约为 69%。最初 5 个控制周期内，电机指令从制动目标逐渐过渡到迈步目标。

我们让四种方法分别从同一批 128 个快速登阶后的停姿出发。直接交还原策略、用 0.28 秒逐渐提高速度指令、恢复叫停时的关节角度，这三种做法都没有一次按时起步。采用调整后的反馈步态，有 114 次按时起步。以下四段录像使用同一次制动记录，随机种子为 715760。放行时，四次回放都恢复到同一组实测姿态和速度。每种方法下，同一个起点只计一次。

- [直接交还原策略 · 允许通行 0.52 秒后，右后小腿撞上台阶。](stop-direct.webm)
- [调整起步动作 · D1 在 2.22 秒时达到起步要求，并在 11.96 秒时于平台停稳。](stop-adjust.webm)

另两种方法都试图恢复制动前的运动。逐渐提速改变了策略收到的指令，恢复关节角度改变了腿的姿态。单靠其中任何一项，都无法确定策略接手时哪几只脚能够承重。

- [逐渐提速 · 还未完成提速，右前小腿便在 0.18 秒时碰到台阶。](stop-speed.webm)
- [恢复关节角度 · 允许通行 0.46 秒后，左后小腿撞上台阶。](stop-recall.webm)

另一组交接试验中，我们在允许通行 2.28 秒后开始切回学习策略。128 次试验中有 113 次按时起步，最终没有一次通过抵达平台时的全部检查。若持续使用反馈步态直至到达平台，则有 111 次通过。在从趴卧起身开始的连续试验中，1,536 次出发有 1,395 次走到了发出指令的时刻，1,122 次顺利停稳，1,014 次按时起步，980 次通过了第一段平台的到达检查。

## 实验三 · 起步后的碰撞

机器人前进两个踏面的距离、通过再起步检查后，仍可能在第四步撞上台阶。为了定位这些失败，我们固定控制器，将物理步长分别设为 5 毫秒和 2.5 毫秒，两种设置都每隔 20 毫秒发一次控制指令。参考步态在前两步落地后分别停顿 360 和 120 毫秒，第二步加入蹬伸，最后一级调整站姿。物理步长为 5 毫秒时，1,024 个起点有 955 个走完全程。步长减半后，同一批起点有 562 个完成。在前述 955 次完成记录中，每一次都曾出现关节转速超过 21 弧度/秒的情况。

我们又从一组物理步长为 2.5 毫秒的时序试验中，选出两次回放，观察放行后的第四步。两次都在第 15 个控制周期收到指令，停稳时四脚分站在第 4 级和第 5 级，也都按时重新起步。到了第 9 级，回放 A 中的右前小腿顺利越过台阶边缘，回放 B 却在放行后 3.54 秒发生了碰撞。

侧视图中，绿色勾勒出小腿模型的轮廓，橙色是重建碰撞凸包时填平的凹陷。放行后 3.54 秒，回放 B 中的小腿轮廓与台阶还相距 26.93 毫米，但凸包已与台阶重叠 0.39 毫米。图中的负值表示重叠。[轮廓记录](stop-clearance.json)每隔 40 毫秒采样一次，试验是否发生碰撞以仿真器的接触传感器记录为准。

- [回放 A · 叫停后机身前移 21.4 厘米，小腿顺利越过台阶边缘，D1 抵达平台。](stop-legA.webm)
- [回放 B · 机身前移 20.7 厘米。允许通行 3.54 秒后，仿真器记录到右前小腿与台阶接触。](stop-legB.webm)

开启膝关节修正后，我们又做了时序对照。下面两段录像展示前两次停顿如何影响几步之后小腿与台阶之间的间隙。用于展示的这两次仿真未计入统计结果。

- [停顿 360 / 120 毫秒 · D1 在 2.14 秒时达到起步要求，右前小腿却在 3.62 秒时撞上台阶。](stop-baseWait.webm)
- [停顿 400 / 100 毫秒 · D1 在 2.20 秒时达到起步要求，随后走完两段楼梯，并通过更严格的关节检查。](stop-slowWait.webm)

## 实验四 · 双梯段全程复测

为检验结果能否重复，我们分两批抽取 1,024 个起始状态，每批 512 个。每个起点都测试三种控制方案，每种方案又分别采用两种物理步长。各次仿真保持相同的初始扰动、转身方向、目标台阶和叫停时机。同一起点只有在两种步长下都通过，才计为配对成功。在第一次叫停前就失败的起点也计入分母。

每次出发前，我们都在初始站姿上加入相互独立的高斯扰动。机身沿三个坐标轴的位置扰动标准差依次为 4、6 和 1 毫米，横滚角、俯仰角和偏航角分别为 0.008、0.008 和 0.010 弧度，各关节角度均为 0.008 弧度。

三种方案在每段楼梯迈上第一级时，都将机身抬头角设为 0.360 弧度。参考方案的髋关节修正系数为 −0.26。第一种改动把系数调到 −0.30，加大髋关节的调整幅度。第二种改动保留原系数，将起步后第一次停顿从 400 毫秒缩短至 380 毫秒。第二次停顿均为 100 毫秒。

| 配对成功数（共 1,024 个起点） | 参考方案 | 加大髋关节修正 | 缩短首次停顿 |
| --- | ---: | ---: | ---: |
| 完成全程 | 669 | 675 | 672 |
| 加严关节检查 | 596 | 601 | 594 |
| 加严关节检查，另限时 2.26 秒 | 11 | 24 | 434 |
| 加严关节检查，另限距 20 厘米 | 200 | 216 | 223 |

最后两行分别在加严关节检查的基础上增加一项要求。限时要求两次再起步都在 2.26 秒内达标。限距要求两次停步的前移量都不超过 20 厘米，起步时限仍为 2.30 秒。

### 7.1 不同物理步长下的结果

| 缩短首次停顿后的表现 | 5 毫秒 | 2.5 毫秒 | 均通过 | 配对通过率 |
| --- | ---: | ---: | ---: | ---: |
| 完成全程 | 883 | 779 | 672 | 65.6% |
| 加严关节检查 | 793 | 777 | 594 | 58.0% |
| 加严关节检查，另限时 2.26 秒 | 663 | 671 | 434 | 42.4% |
| 加严关节检查，另限距 20 厘米 | 290 | 289 | 223 | 21.8% |

<!-- recovery routes -->

两列数字相近，背后通过的起点却有不少差异。加严关节检查后，199 个起点仅在 5 毫秒步长下通过，另有 183 个仅在 2.5 毫秒步长下通过。两组取交集，才得到 594 个在两次仿真中都通过的起点。

### 7.2 起步时限对计数的影响

有 400 个起点在两种停顿方案、两种物理步长下都通过了加严的关节检查。对每个起点取最慢的一次再起步，缩短停顿后，用时减少量的中位数为 20 毫秒。采用较短的停顿时，434 个起点在两种步长下都能赶上 2.26 秒的时限，其中 420 个恰好压线。若再提前一个控制周期，把时限收紧至 2.24 秒，就只剩 14 个。通过数之所以变化这样大，是因为再起步用时高度集中在时限附近。

## 讨论

制动时，顺势迈完一步可以让机器人回到熟悉的站姿，代价是多占用一段前方空间。起步时，停稳后的落脚位置又决定了小腿能否绕过下一级台阶的边缘。配对登阶试验量出了前一项代价，改变站姿位置和前脚间距的试验则揭示了后一项影响。

选择控制方案时，需要同时考虑可用的空间和时间。只加严关节检查时，加大髋关节修正的方案有 601 个配对起点通过，在三种方案中最多。若要求再起步时还留有 40 毫秒余量，缩短首次停顿的方案表现最好，有 434 个配对起点通过。一旦把前移量限制在 20 厘米以内，三种方案中最好的结果也只有 223 个。在空间有限的楼梯上，如何制动仍是需要解决的关键问题。

## 局限性

所有试验均在同一座尺寸已知的仿真楼梯上进行，D1 全程空载。停步指令由仿真器直接发出，电机始终通电。试验未涉及环境感知、行人移动、负载晃动或断电。20 厘米限距按每秒 50 次采样的机身坐标原点计算，未计入摆动时伸出的脚和机身轮廓。

恢复记录的停姿或人工改变站姿，有助于单独考察某个因素。连续登阶还会受到此前接触过程的影响，且机器人可能在收到指令前就失败。只统计到第一段平台的试验，终点也早于双梯段全程试验。两种物理步长复用了相同的起点，研究结果仍需实机验证。

## 结论

在这座折返楼梯上，采用 380 / 100 毫秒的停顿方案时，1,024 个起点中有 672 个在两种物理步长下都完成了两次停步与再起步、平台转身和全程登阶。加严关节检查后剩下 594 个，再要求两次叫停后机身前移都不超过 20 厘米，则剩下 223 个。要在狭窄空间里顺利恢复登阶，既要安排好下一步何时迈出，也要控制好停稳时四只脚落在何处。

## 数据与复算方法

下载本研究目录后，在目录内执行 `python3 -B verify_results.py --zh`，即可用 [复算脚本](verify_results.py) 核对结果。脚本只依赖 Python 标准库。它按随机种子和环境编号配对起点，核对两次叫停的位置和时机，再统计两种物理步长下均通过的起点。若要复算缩短首次停顿后的结果，在两种物理步长对应的试验表中选取 `aimFaster` 和 `aimFasterB` 两批记录即可。

- 双梯段全程对照见[试验明细](stop-options.csv)、[配对结果](stop-physics.csv)、[参考路线](stop-routes.csv)和[控制器参数](stop-settings.json)。
- 停步与站姿实验见[配对登阶记录](stop-poses.csv)、[站姿调整记录](stop-geometry.csv)和[速度清零试验](stop-velocity.csv)。
- 快速登阶后的恢复实验包括[再起步对照](stop-branches.csv)、[控制器交接](stop-handover.csv)、[按位置叫停](stop-cues.csv)和[从起身开始的连续试验](stop-live.csv)。
- 仿真实现见[全程控制器](method/interrupt_course.py)、[再起步方法](method/sudden_study.py)、[时机预测器](method/cue_delay.py)、[预测器参数](stop-selector.npz)和[评价程序](method/interrupt_audit.py)。重跑仿真还需 Isaac Lab、机器人模型、任务代码和训练好的策略。

## 参考文献

1. L. Ye 等（2021）。[Optimized Static Gait for Quadruped Robots Walking on Stairs](https://linqi-ye.github.io/docs/2021Optimized%20Static%20Gait%20for%20Quadruped%20Robots%20Walking%20on%20Stairs.pdf)。
2. C. Mastalli 等（2020）。[Motion Planning for Quadrupedal Locomotion: Coupled Planning, Terrain Mapping and Whole-Body Control](https://arxiv.org/abs/2003.05481)。
3. F. Jenelten 等（2022）。[TAMOLS: Terrain-Aware Motion Optimization for Legged Systems](https://arxiv.org/abs/2206.14049)。
