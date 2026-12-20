# Loaded stair climbing and front-foot support

**Abstract** We simulated two stair tasks for the Agibot D1 quadruped. On an eight-step flight D1 carried a fixed 5 kg load onto the landing. On a longer flight without cargo we measured the force under each foot. The best of three controllers finished nine of ten ascents, with the front pair carrying only 0.70% of the measured upward foot force.

| Stair 0 load | Stair 0 rise | Early Stair 1 rise | Updates per stage |
| --- | --- | --- | --- |
| 5 kg | 1.28 m | 2.10 m | 1,000 |

## Task and measurements

A delivery robot has to move its cargo beyond the last stair edge. The rear feet can still be on the stairs when the body reaches the landing, so we check the position of all four feet. A second concern is how the robot supports its weight along the flight. We used two staircases, called Stair 0 and Stair 1, to examine completion and support separately.

| Feature | Stair 0 | Early Stair 1 |
| --- | --- | --- |
| Risers | 8 × 16 cm | 14 × 15 cm |
| Tread depth | 28 cm | 32 cm |
| Payload | Fixed 5 kg box | None |
| Main observation | Clearance of all four feet | Distribution of vertical foot force |

## Simulation and stair geometry

We built both flights in Isaac Sim 6.2 with PhysX. Each is 1.12 m wide and begins 1.40 m uphill of the nominal start. The contact surface is a continuous triangle mesh with square edges. Dry static and dynamic friction coefficients are 0.80 and 0.65, with zero restitution. Physics advances every 5 ms. A joint-position command spans four physics steps.

In the first Stair 1 model each tread was 32 cm deep. The [revised Stair 1 model](../2026-12-20/model/README.md#en) uses a surveyed depth of 31.5 cm. All of the support measurements below refer to the original geometry.

## Experiment 1 · Loaded ascent

For a delivery with a rigidly attached load, we placed a 5 kg box on D1 and set the destination beyond the eighth riser of Stair 0. The flight rises 1.28 m from the approach platform to the landing.

![The loaded Stair 0 test and its training range](../../assets/agibot-d1-sim.svg)

The pack is a uniform 24 × 18 × 10 cm box. Its centre lies 3 cm behind and 14.3 cm above the base-frame origin, on the centreline. Its mass shifts the combined centre of mass and changes angular inertia. Fixing it to the body isolates the effect of a load that cannot slip or spill.

The lower platform is 2.40 m long and the upper landing is 1.40 m long. The eighth riser is seven treads past the first, so its edge sits at 1.40 + 7 × 0.28 = 3.36 m. The base must travel to at least 3.91 m and all four feet must clear the last edge. Checking the rear feet closes the gap between a camera view of the body above the stairs and a completed ascent.

The Stair 0 training sequence covered commanded speeds from 0.28 to 1.16 m/s. Each stage used 1,000 updates of the policy using proximal policy optimization (PPO) with 128 parallel CUDA environments and seed 42. At each new stage we kept the trained policy and value networks and reset the optimizer. The terrain curriculum varied riser height while preserving the width and tread depth.

**Result** The recorded climb shows D1 carrying the box onto the upper landing. Both the policy training command and the replay command were 1.12 m/s. The rear feet follow the body over the final edge, completing the ascent.

[Watch the Stair 0 climb](../../assets/videos/d1-policy-1.12mps-cmd-1.12mps-5kg-physx.mp4)

## Experiment 2 · Front-foot support

On a longer staircase a robot may repeatedly reach the top while relying on the rear legs. To examine that possibility we removed the pack and measured vertical foot forces on the 14 steps of early Stair 1, a 2.10 m climb.

For early Stair 1 the ROS 2 runner loaded the selected checkpoint and its metadata and recorded ascents without a display. We replayed three unchanged policies for ten full-height attempts each. At 50 Hz we sampled the vertical force on each foot during the flight, excluding reset and terminal samples. A front foot counted as supporting when its upward force exceeded 5 N.

| Command | Full ascents | Samples with neither front foot above 5 N | Front share of vertical foot force |
| --- | --- | --- | --- |
| 0.44 m/s | 6/10 | 98.2% | 0.41% |
| 0.48 m/s | 6/10 | 98.4% | 0.36% |
| 0.56 m/s | 9/10 | 97.1% | 0.70% |

The third column pools samples across attempts. The final column first divides the accumulated upward force on the front feet by that on all feet in each attempt, then weights the ratios by flight sample count. The two percentages have different denominators. [Download the support measurements](front-support.csv).

**Result** At a command of 0.56 m/s, D1 completed nine of ten ascents. Neither front foot exceeded 5 N in 97.1% of the samples. The front pair contributed less than 1% of the measured upward foot force in every command group.

## Discussion

Rear-foot clearance describes the end of the climb. Force measurements describe how the robot got there. On the longer flight, the group with the most completions still relied heavily on the rear feet. This observation motivated tracking support throughout the climb as well as the final pose.

## Limitations

The two staircases differ in height, depth and loading, so the results cannot isolate the effect of cargo. The recorded 1.12 m/s is a command. Estimating actual travel speed requires displacement over a timed interval. The force readings combine tread contact and edge impacts and omit support through the knees or other links. Both experiments took place in simulation.

## Conclusion

D1 completed the recorded loaded climb. On the longer unloaded flight, frequent completions coexisted with very little front-foot support. The subsequent [Climb & Stop study](../2026-12-20/climb/README.md#en) evaluates both foot loading and a controlled stop on the landing.

---

<!-- lang: zh-CN -->

# 负重登阶与前足支撑

**摘要** 我们在仿真中安排了两项登阶实验。四足机器人 D1 先背着固定的 5 公斤箱体走上八级台阶，随后卸下箱体，在更长的楼梯上接受足底受力测试。第二项实验中，登顶次数最多的一套策略在 10 次试验里完成了 9 次，前足分担的竖直力却只占四足总量的 0.70%。

| Stair 0 负载 | Stair 0 总高 | 早期 Stair 1 总高 | 每阶段更新次数 |
| --- | --- | --- | --- |
| 5 公斤 | 1.28 米 | 2.10 米 | 1,000 |

## 研究背景与评价指标

送货机器人要把货物送上平台。机身已经探过最后一级台阶时，后脚可能还留在楼梯上，因此判定登顶需要逐足检查。另一个值得关注的细节是，登阶途中机身的重量由哪些脚承担。我们搭建了两段楼梯，分别用 Stair 0 观察负重登顶，用早期的 Stair 1 测量足底受力。

| 项目 | Stair 0 | 早期 Stair 1 |
| --- | --- | --- |
| 台阶 | 8 级，每级高 16 厘米 | 14 级，每级高 15 厘米 |
| 踏面深度 | 28 厘米 | 32 厘米 |
| 负载 | 固定 5 公斤箱体 | 空载 |
| 关注点 | 四足越过最后一级的位置 | 前后足分担的竖直力 |

## 仿真环境与楼梯尺寸

两个场景都在 Isaac Sim 6.2 中用 PhysX 搭建。楼梯宽 1.12 米，起点距第一级台阶 1.40 米。踏面与立面由连续的三角网格拼接，边缘保留直角。接触面按干燥条件设置，静、动摩擦系数分别为 0.80 和 0.65，恢复系数为零。物理引擎每 5 毫秒推进一步，关节目标角每四步更新一次。

早期 Stair 1 的踏面深度为 32 厘米。后来的[新版楼梯模型](../2026-12-20/model/README.md#zh)根据实测将这一尺寸调整为 31.5 厘米。本报告中的前足受力数据都来自早期模型。

## 实验一 · 固定负载登阶

第一项实验模拟背负固定货物的情形。我们在 D1 背上固定一个 5 公斤的箱体，把终点设在 Stair 0 第八级台阶之后的平台上。机器人需要从下平台爬升 1.28 米。

![Stair 0 的负载、楼梯尺寸与训练范围](../../assets/agibot-d1-sim.zh-CN.svg)

背包简化成一个质量均匀的长方体，长、宽、高分别为 24、18、10 厘米。箱体中心在机身坐标系原点后方 3 厘米、上方 14.3 厘米，左右居中。装上背包后，整体重心和转动惯量都会改变。把箱体固定住，就能先把载荷自身滑动、液体晃动等因素排除在外。

下平台长 2.40 米，上平台长 1.40 米。从第一级到第八级之间有七个踏面，最后一级边缘距起点 1.40 + 7 × 0.28 = 3.36 米。机身基座至少要走到 3.91 米，四只脚也都要迈过最后一级。录像中机身刚探上平台时，后脚可能还留在楼梯上，这正是要逐足检查的原因。

Stair 0 的训练指令速度从每秒 0.28 米逐步提高到 1.16 米。每个阶段在 128 个并行 CUDA 环境中完成 1,000 次近端策略优化（PPO）更新，随机种子为 42。切换阶段时沿用上一阶段的策略网络和价值网络权重，重新初始化优化器。训练过程中逐步增加台阶高度，踏面深度与楼梯宽度保持不变。

**结果** 录像中的 D1 背着箱体登上了上平台。该策略训练和回放时的速度指令均为每秒 1.12 米。机身越过最后一级边缘后，两只后脚依次跟上，完成登顶。

[观看 Stair 0 爬楼录像](../../assets/videos/d1-policy-1.12mps-cmd-1.12mps-5kg-physx.mp4)

## 实验二 · 空载登阶时的前足支撑

在更长的楼梯上，即便机器人多次成功登顶，支撑力也可能主要来自后腿。为了看清这一点，我们卸下背包，让 D1 攀爬早期 Stair 1 的 14 级台阶，同时记录四只脚在爬升 2.10 米的过程中分别承担了多少竖直力。

早期 Stair 1 通过 ROS 2 加载选定的权重和配套参数，在无界面仿真中记录爬楼过程。我们选了三套策略，保持权重不变，分别在 15 厘米高的台阶上重复 10 次。登阶期间每秒采样 50 次，去掉重置和终止时刻。当前足所受的向上作用力超过 5 牛，才记作一次有效支撑。

| 指令速度 | 完整登顶 | 两只前足均未超过 5 牛的采样占比 | 前足竖直力占比 |
| --- | --- | --- | --- |
| 0.44 米/秒 | 6/10 | 98.2% | 0.41% |
| 0.48 米/秒 | 6/10 | 98.4% | 0.36% |
| 0.56 米/秒 | 9/10 | 97.1% | 0.70% |

第三列把各次登阶的采样点合在一起统计。最后一列先在每次试验里分别累加前足和四足受到的向上作用力，求出比值，再按该次登阶的采样数加权平均。前者看支撑出现得多不多，后者看实际承担了多少力。[下载前足支撑数据](front-support.csv)。

**结果** 在每秒 0.56 米的指令下，D1 在 10 次试验中有 9 次登顶。与此同时，97.1% 的采样时刻两只前脚都没有超过 5 牛的支撑阈值。三组试验中，前足分担的竖直力均不到四足总量的 1%。

## 讨论

逐足检查可以判断机器人是否完整登顶。沿途记录的受力数据又补充了一个细节：在较长的梯段上，即使是登顶次数最多的一组，支撑力也几乎都来自后足。因此，评价一次登阶既要看终点姿态，也要跟踪途中各足的受力。

## 局限性

两段楼梯的高度、踏面深度和负载都不同，无法单独估计背包的影响。录像标注的每秒 1.12 米是指令值，实际行进速度还要根据一段时间内的位移计算。足部测力也无法区分踩稳踏面和磕到边缘，更没有计入膝部等其他部位提供的支撑。两项实验均在仿真中完成。

## 结论

D1 在录像中完成了负重登顶。在较长的空载梯段上，即使多次登顶，前足承担的力依然很小。后续的[登阶与停稳](../2026-12-20/climb/README.md#zh)实验把足部支撑和平台停稳一起纳入了评价。
