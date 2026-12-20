# What carries D1 up a flight of stairs?

On Stair 0, D1 climbs eight steps with a 5 kg backpack. The longer, unloaded Stair 1 raises a different question. As the robot moves uphill, how much weight do its front feet actually carry? A replay can show the feet clearing an edge. Contact measurements reveal who is doing the work.

| Stair 0 load | Stair 0 rise | Early Stair 1 rise | Updates per stage |
| --- | --- | --- | --- |
| 5 kg | 1.28 m | 2.10 m | 1,000 |

## Two flights, two questions

We built both flights in Isaac Sim 6.2 with PhysX. Each is 1.12 m wide and begins 1.40 m uphill of the nominal start. The contact surface is a continuous triangle mesh with square edges. Dry static and dynamic friction coefficients are 0.80 and 0.65, with zero restitution. Physics advances every 5 ms. A joint-position command spans four physics steps.

![The loaded Stair 0 test and its training range](../../assets/agibot-d1-sim.svg)

| Feature | Stair 0 | Early Stair 1 |
| --- | --- | --- |
| Risers | 8 × 16 cm | 14 × 15 cm |
| Tread depth | 28 cm | 32 cm |
| Payload | Fixed 5 kg box | None |
| Main observation | Can all four feet clear the last edge? | How is vertical support shared on the flight? |

Stair 1 in this report uses the original 32 cm tread. The later [Stair 1 model](../2026-12-20/model/README.md#en) documents the revised geometry. Do not pool results from those layouts.

## Modelling the backpack and the finish

The pack is a uniform 24 × 18 × 10 cm box. Its centre lies 3 cm behind and 14.3 cm above the base-frame origin, on the centreline. Its mass shifts the combined centre of mass and changes angular inertia. Fixing it to the body isolates the effect of a load that cannot slip or spill.

The lower platform is 2.40 m long and the upper landing is 1.40 m long. The eighth riser is seven treads past the first, so its edge sits at 1.40 + 7 × 0.28 = 3.36 m. The base must travel to at least 3.91 m and all four feet must clear the last edge. Checking the rear feet closes the gap between a camera view of the body above the stairs and a completed ascent.

## Training and the recorded climb

The Stair 0 training sequence covered commanded speeds from 0.28 to 1.16 m/s. Each stage used 1,000 PPO updates with 128 parallel CUDA environments and seed 42. A continuation inherited the actor and critic weights and started a fresh optimizer. The terrain curriculum varied riser height while preserving the width and tread depth.

The camera follows the 1.12 m/s policy at the matching command, carrying the 5 kg box. Watch the rear feet as the body passes onto the upper landing. The number on the recording is the requested speed. Measuring actual ascent speed would require displacement and a defined timing interval.

[Watch the Stair 0 climb](../../assets/videos/d1-policy-1.12mps-cmd-1.12mps-5kg-physx.mp4)

## Measuring the front feet

For early Stair 1 the ROS 2 runner loaded the selected checkpoint and its metadata and recorded ascents without a display. We replayed three unchanged policies for ten full-height attempts each. At 50 Hz we sampled the vertical force on each foot during the flight, excluding reset and terminal samples. A front foot counted as supporting when its upward force exceeded 5 N.

| Command | Full ascents | Samples with neither front foot above 5 N | Front share of vertical foot force |
| --- | --- | --- | --- |
| 0.44 m/s | 6/10 | 98.2% | 0.41% |
| 0.48 m/s | 6/10 | 98.4% | 0.36% |
| 0.56 m/s | 9/10 | 97.1% | 0.70% |

The third column pools samples across attempts. The final column first divides the accumulated upward force on the front feet by that on all feet in each attempt, then weights the ratios by flight sample count. The two percentages have different denominators. [Download the support measurements](front-support.csv).

## Reading the result

The 0.56 m/s controller finished nine times. In 97.1% of its flight samples neither front foot cleared the support threshold. All three policies assigned less than one percent of measured upward foot force to the front pair. Counting finishes alone would hide that pattern.

These readings cannot distinguish tread contact from an impact on the edge. They also miss any support through a knee or another link. In the [later climb experiment](../2026-12-20/climb/README.md#en), the evaluation follows foot loading and a controlled stop on the landing. That stricter finish changes what a successful trial means.

---

<!-- lang: zh-CN -->

# D1 上楼时，究竟是哪几只脚在出力？

在 Stair 0 里，D1 背着 5 公斤的箱子爬上八级台阶。换到更长的 Stair 1，卸下背包以后，我们开始留意前脚。慢放录像能看清脚尖有没有越过台阶边缘，想知道前脚到底承担了多少重量，还得看接触力。

| Stair 0 负载 | Stair 0 总高 | 早期 Stair 1 总高 | 每阶段更新次数 |
| --- | --- | --- | --- |
| 5 公斤 | 1.28 米 | 2.10 米 | 1,000 |

## 两段楼梯分别测什么

两个场景都在 Isaac Sim 6.2 中用 PhysX 搭建。楼梯宽 1.12 米，起点距第一级台阶 1.40 米。踏面与立面由连续的三角网格拼接，边缘保留直角。接触面按干燥条件设置，静、动摩擦系数分别为 0.80 和 0.65，恢复系数为零。物理引擎每 5 毫秒推进一步，关节目标角每四步更新一次。

![Stair 0 的负载、楼梯尺寸与训练范围](../../assets/agibot-d1-sim.zh-CN.svg)

| 项目 | Stair 0 | 早期 Stair 1 |
| --- | --- | --- |
| 台阶 | 8 级，每级高 16 厘米 | 14 级，每级高 15 厘米 |
| 踏面深度 | 28 厘米 | 32 厘米 |
| 负载 | 固定 5 公斤箱体 | 空载 |
| 关注点 | 四只脚能否全部越过最后一级 | 登阶时前后足各承担多少竖直力 |

这次 Stair 1 采用早期的 32 厘米踏面。后续实测调整过楼梯尺寸，详见[新版楼梯模型](../2026-12-20/model/README.md#zh)。两版模型的结果需要分开比较。

## 背包怎么放，走到哪里才算登顶

背包简化成一个质量均匀的长方体，长、宽、高分别为 24、18、10 厘米。箱体中心在机身坐标系原点后方 3 厘米、上方 14.3 厘米，左右居中。装上背包后，整体重心和转动惯量都会改变。把箱体固定住，就能先把载荷自身滑动、液体晃动等因素排除在外。

下平台长 2.40 米，上平台长 1.40 米。从第一级到第八级之间有七个踏面，最后一级边缘距起点 1.40 + 7 × 0.28 = 3.36 米。机身基座至少要走到 3.91 米，四只脚也都要迈过最后一级。录像中机身刚探上平台时，后脚可能还留在楼梯上，这正是要逐足检查的原因。

## 从训练指令到爬楼录像

Stair 0 的训练指令速度从每秒 0.28 米逐步提高到 1.16 米。每个阶段在 128 个并行 CUDA 环境中完成 1,000 次 PPO 更新，随机种子为 42。切换阶段时沿用上一阶段的策略网络和价值网络权重，重新初始化优化器。训练过程中逐步增加台阶高度，踏面深度与楼梯宽度保持不变。

录像里，D1 背负 5 公斤，使用每秒 1.12 米的策略，速度指令也设为同一数值。可以留意机身上到平台后，两只后脚何时跟上。要算实际爬楼速度，还需明确计时的起止位置，再用这段时间内的位移计算。

[观看 Stair 0 爬楼录像](../../assets/videos/d1-policy-1.12mps-cmd-1.12mps-5kg-physx.mp4)

## 前足着地时承受了多大的力

早期 Stair 1 通过 ROS 2 加载选定的权重和配套参数，在无界面仿真中记录爬楼过程。我们选了三套策略，保持权重不变，分别在 15 厘米高的台阶上重复 10 次。登阶期间每秒采样 50 次，去掉重置和终止时刻。当前足所受的向上作用力超过 5 牛，才记作一次有效支撑。

| 指令速度 | 完整登顶 | 两只前足均未超过 5 牛的采样占比 | 前足竖直力占比 |
| --- | --- | --- | --- |
| 0.44 米/秒 | 6/10 | 98.2% | 0.41% |
| 0.48 米/秒 | 6/10 | 98.4% | 0.36% |
| 0.56 米/秒 | 9/10 | 97.1% | 0.70% |

第三列把各次登阶的采样点合在一起统计。最后一列先在每次试验里分别累加前足和四足受到的向上作用力，求出比值，再按该次登阶的采样数加权平均。前者看支撑出现得多不多，后者看实际承担了多少力。[下载前足支撑数据](front-support.csv)。

## 为什么只数登顶次数会漏掉问题

每秒 0.56 米的策略有 9 次完整登顶，但在 97.1% 的采样时刻，两只前脚都没达到支撑阈值。三套策略里，前足分担的竖直力都不到四足总量的百分之一。只看登顶次数，很难察觉前后足的分工如此悬殊。

现有测量还分不清脚是踩在踏面上，还是磕到了边缘。膝部等其他部位是否在借力，也需要另查。[后续登阶实验](../2026-12-20/climb/README.md#zh) 因此把各足受力和上平台后的停车过程一起纳入了判定。
