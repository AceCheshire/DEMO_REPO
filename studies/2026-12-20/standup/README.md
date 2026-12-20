<a id="start"></a>

# D1 · Stand & Approach

[English](#en) · [中文](#zh) · [Interactive HTML / 交互报告](index.html)

Download the folder and open `index.html` locally for the interactive version. GitHub displays the HTML source.
下载完整目录，在本地打开 `index.html` 即可使用交互版。GitHub 网页直接显示下方图文。

<a id="en"></a>

## D1 stood up. Why did it stop short?

[Home](../README.md#en) · [Robot & stairs](../model/README.md#en) · [Climb & Stop](../climb/README.md#en) · [Studies](../branch/README.md#en)

A ten-trial study separates getting up, walking and stopping. The nearest miss is small enough to hide in a video.

<img src="../model/passive.jpg" alt="Recorded belly-down configuration" width="570">

| Updates per workflow | Confirmed stand | Stood and walked | Met the arrival test |
| --- | --- | --- | --- |
| 20,000 | 5.84 s | 10/10 | 0/10 |

[Two tasks](#en-question) · [Startup clock](#en-sequence) · [Training schedule](#en-training) · [Ten starts](#en-shortfall) · [Reward and outcome](#en-lesson) · [Papers](#en-papers) · [Data & code](#en-evidence)

<a id="en-question"></a>

### Standing up was the first test

The lower platform is flat. D1 starts with its belly touching it, 3.11 m from the first riser. The first controller must unfold the legs, take the weight off the body, stand still, walk forward and stop. Letting it walk before it can support itself would hide a failed rise.

<img width="470" src="../model/passive.jpg" alt="The starting joint angles come from a recorded pose.">
The starting joint angles come from a recorded pose.

<img width="470" src="../model/standing.jpg" alt="Nominal posture for orientation. These are model views, separate from the trials.">
Nominal posture for orientation. These are model views, separate from the trials.

In Stand & Approach, we trained a second policy to climb the stairs from a separate upright start. Splitting the tasks let us separate failed rises from failed first steps. It left an unanswered question. Would the stair policy know what to do with a moving robot from the first policy?

| Workflow | Starting state | Finish condition |
| --- | --- | --- |
| stair_prep | Belly down | Pass x = −1.05 m. Stay upright and slow for 0.5 s without body support. |
| stair | Separate upright start | Establish stable walking, climb 14 risers and stop with all feet on the landing. |

<a id="en-sequence"></a>

### From zero torque to a walking command

1. **0–0.50 s**  Hold motor torque at zero while the body settles.
2. **0.50–3.50 s**  Ramp gains while holding the joint angles found at startup.
3. **3.50–4.10 s**  Blend towards the stand policy’s joint targets.
4. **After the rise**  Release the forward command after one continuous second of stable standing.

The confirmation clock resets when any required condition fails. At 20,000 updates all ten preparation runs passed at 5.84 s. Their base heights then ranged from 0.3303 to 0.3307 m. This is an observed confirmation time. The code does not start walking at a preset 5.84 s.

| Standing check | Required throughout the second |
| --- | --- |
| Translation | ≤ 0.12 m/s |
| Rotation | ≤ 0.40 rad/s |
| Tilt from vertical | < 0.20 rad ≈ 11.5° |
| Base height above surface | ≥ 0.27 m |
| Support | No detected non-foot support |

Standing is an initial condition for walking. The later 0.5 s arrival test has its own speed threshold of 0.15 m/s.

<a id="en-training"></a>

### How the task got harder

Both workflows used seed 42, 128 GPU environments and 24-step PPO rollouts. Training mixed starting poses so the policy could practice walking before it had mastered the entire rise. Evaluation always used the specified starting pose for that workflow.

| End update | Prep command | Prep training starts | Stair practice heights |
| --- | --- | --- | --- |
| 2,000 | 0.30 m/s | 20% belly down | 0 / 2 / 4 cm |
| 4,500 | 0.40 m/s | 35% belly down | 4 / 7 / 10 cm |
| 7,000 | 0.50 m/s | 60% belly down | 4 / 7 / 10 / 13 / 15 cm |
| 10,000 | 0.50 m/s | 45% belly down | 15 cm |
| 12,500 | 0.35 m/s | 75% belly down · 1 m goal | 4 / 8 / 12 / 15 cm |
| 15,000 | 0.45 m/s | 85% belly down · 1.50 m goal | 4 / 7 / 10 / 15 cm |
| 20,000 | 0.50 m/s | 100% belly down · 2.06 m goal | 15 cm |

For the second 10,000 preparation updates the stand-up actor stayed fixed. The walking actor inherited its weights and learned to approach. This allowed walking experiments to change without relearning how to stand. Stair training continued independently with rewards for weight-bearing foot contact and progress up each riser.

> **Budget per workflow**
> Each workflow spent 20,000 updates. Continuing from 10,000 adds another 10,000. The independent actors do not form a single 40,000-update policy.

<a id="en-shortfall"></a>

### The closest miss was 9.81 mm

The first face of the staircase defines x = 0. As D1 walks toward the stairs, x increases. The approach goal was at −1.05 m. The planned transition back to standing lay 6 cm farther, at −0.99 m. No trial crossed even the first of these two lines.

| Seed | Standing at s | Peak forward position m | Missed by mm |
| --- | --- | --- | --- |
| 43 | 5.84 | -1.062079 | 12.08 |
| 44 | 5.84 | -1.074123 | 24.12 |
| 45 | 5.84 | -1.069684 | 19.68 |
| 46 | 5.84 | -1.082023 | 32.02 |
| 47 | 5.84 | -1.071865 | 21.87 |
| 48 | 5.84 | -1.070467 | 20.47 |
| 49 | 5.84 | -1.07186 | 21.86 |
| 50 | 5.84 | -1.082617 | 32.62 |
| 51 | 5.84 | -1.073524 | 23.52 |
| 52 | 5.84 | -1.059807 | 9.81 |

| Checkpoint | What passed | Full goal | What was missing |
| --- | --- | --- | --- |
| Prep · 10,000 | 10/10 stood | 0/10 | No sustained approach. |
| Prep · 20,000 | 10/10 stood and walked | 0/10 | Reached 1.960–1.990 m of travel after standing. |
| Stair · 10,000 | 10/10 walked | 0/10 | Base remained 9.3–9.7 cm from the first face. |
| Stair · 20,000 | 10/10 walked | 0/10 | Base remained 10.6–20.4 cm away. No loaded front foot on tread one. |

At 20,000 updates the two mean cruise speeds were 0.435 and 0.468 m/s. Both were measured on level ground. The shortfall identifies where the approach stalled. Because the stop controller never engaged, these trials cannot tell us whether it would have worked.

<a id="en-lesson"></a>

### Why a rising reward did not settle the question

Between two reviews at 17,837 and 18,417 updates, mean episode length grew from 616 to 894 steps. Reward rose from −27.3 to +15.4, while the logged arrival metric fell from 92.5% to 71.0%. The training metric averages recent batches and includes the training distribution. It cannot replace the ten final trials.

A longer episode can collect credit repeatedly for posture and tracking. That is one plausible explanation. The logs cannot isolate which reward term caused the change. The useful next step was to test whether the next controller could accept the robot before the stall.

[Follow the handoff in Climb & Stop](../climb/README.md#en) · The next test keeps the same physical episode through the first landing.

<a id="en-papers"></a>

### What to read and what to compare

#### Getting up after a fall

[Robust Recovery Controller for a Quadrupedal Robot using Deep Reinforcement Learning](https://arxiv.org/abs/1901.07517) · Lee, Hwangbo & Hutter · 2019

Three learned recovery behaviors are coordinated by a fourth policy. The authors tested recovery on a physical ANYmal from different fallen configurations. Both projects separate skills. Our trigger is the measured stand condition, and the initial pose is limited to the recorded belly-down case.

#### Learning from a batch of attempts

[Proximal Policy Optimization Algorithms](https://arxiv.org/abs/1707.06347) · Schulman et al. · 2017

PPO alternates between collecting actions and outcomes and optimizing a surrogate objective. Its clipped form limits the incentive for large changes to the relative likelihood of sampled actions. The reward controls which experiences look valuable during an update. A separate mission test protects against mistaking a better training score for a better outcome.

#### Why many robots can learn together

[Learning to Walk in Minutes Using Massively Parallel Deep Reinforcement Learning](https://proceedings.mlr.press/v164/rudin22a.html) · Rudin et al. · CoRL · PMLR 2022

Rudin and colleagues combine parallel simulation on one GPU with a terrain curriculum. They train ANYmal policies and check transfer to the physical robot. Compare how this curriculum changes reset poses as well as terrain. Giving the robot easier starts allows it to practice later parts of a task.

#### What makes a gait look natural?

[Adversarial Motion Priors Make Good Substitutes for Complex Reward Functions](https://arxiv.org/abs/2203.15103) · Escontrela et al. · 2022

A learned style reward uses motion capture to favor realistic movement alongside the main task reward. A natural-looking recovery or stride needs its own test. The present rise is assessed by support, posture and time.

These are reading recommendations. Each link opens the original publication, preprint or author page. All D1 scores come from this project’s simulations.

<a id="en-evidence"></a>

### Read the 40 independent trial records

Each checkpoint had one nominal attempt per seed from 43 to 52, with no payload. In the CSV, workflow `stand` measures remaining distance to the approach goal. Workflow `stair` measures distance to the first riser face. Blank measurements were unavailable or inapplicable.

| Role in Climb & Stop | Source | SHA-256 · 12 |
| --- | --- | --- |
| Rise actor | 10,000 | 52730f3e17ff |
| Walking initialization | 20,000 | 10f6b4124115 |
| Climbing initialization | 20,000 | 9d55496995e6 |

[Four evaluation batches](trials.csv) · [Preparation and climbing code](stair/d1_stairs.py) · [Terrain & initial pose](stair/stair_assets.py)

Preparation and climbing use the same program. The task directory selects the behaviour. Training also requires the original pose inputs, simulator and weights.

Simulation evidence only. Hardware qualification remains open. · [Top](#start)

---

<!-- lang: zh-CN -->

<a id="zh"></a>

# D1 · 起身与接近楼梯

## 站稳了，为什么还是差几厘米？

[首页](../README.md#zh) · [机器人与楼梯](../model/README.md#zh) · [登阶与停稳](../climb/README.md#zh) · [五个分支](../branch/README.md#zh)

10 次试验里，D1 每次都能站起来往前走，却没有一次在指定位置停稳。最接近目标的一次只差 9.81 毫米。把起立、接近和停车拆开来看，才能找出录像里几乎察觉不到的偏差。

| 每项任务的更新数 | 确认站稳时刻 | 起立并行走 | 到达并停稳 |
| --- | --- | --- | --- |
| 20,000 | 5.84 s | 10/10 | 0/10 |

[两项任务](#zh-question) · [起身时序](#zh-sequence) · [训练安排](#zh-training) · [十次停在哪里](#zh-shortfall) · [奖励与结果](#zh-lesson) · [延伸阅读](#zh-papers) · [数据与代码](#zh-evidence)

<a id="zh-question"></a>

### 先过起立这一关

D1 趴在平地上，腹部贴地，距首级台阶 3.11 米。它要先伸开腿，把重量从腹部转移到脚上，站稳后才允许往前走。否则，贴着地面往前挪也可能被误判成成功起步。

<img width="470" src="../model/passive.jpg" alt="起点按记录的关节角还原。">
起点按记录的关节角还原。

<img width="470" src="../model/standing.jpg" alt="标称站姿。两张图用于说明姿态，试验结果见下方记录。">
标称站姿。两张图用于说明姿态，试验结果见下方记录。

在“起身与接近楼梯”实验中，我们还单独训练了一套登阶策略，让 D1 从站姿出发，助走后尝试上楼。两项任务分开测，便于判断问题出在起身还是迈上首级。随之而来的疑问是，换成正在行走的机器人，登阶策略还能顺利接管吗？

| 任务 | 起点 | 终点条件 |
| --- | --- | --- |
| stair_prep | 腹部着地 | 越过 x = −1.05 米，保持直立低速 0.5 秒，机身不能触地借力。 |
| stair | 独立的站姿初态 | 先稳定行走，再上 14 级。四脚都越过末级后在平台停稳。 |

<a id="zh-sequence"></a>

### 从零力矩到迈出第一步

1. **0 至 0.50 秒**  电机不出力，让机身自然沉降。
2. **0.50 至 3.50 秒**  保持启动时测得的关节角，逐步提高控制增益。
3. **3.50 至 4.10 秒**  用 0.6 秒平滑过渡到起立策略的目标角。
4. **起身后**  连续站稳 1 秒，再给前进指令。

只要有一项不达标，站稳计时就会清零。准备策略训练两万次后，十次试验都在第 5.84 秒通过检查，此时机身基点离地 0.3303 至 0.3307 米。5.84 秒是实测结果，程序里没有写死这个起步时间。

| 站稳条件 | 连续 1 秒内的要求 |
| --- | --- |
| 机身平移速度 | ≤ 0.12 m/s |
| 机身角速度 | ≤ 0.40 rad/s |
| 偏离竖直方向的倾角 | < 0.20 rad ≈ 11.5° |
| 基点离地高度 | ≥ 0.27 m |
| 支撑方式 | 未检测到足端以外的支撑 |

起立后的一秒检查决定能否开始走。到达目标后另做半秒停稳检查，速度上限为 0.15 米/秒。

<a id="zh-training"></a>

### 训练难度如何逐步增加

两项任务都使用种子 42，128 个 GPU 环境并行，每轮采样 24 步。训练时混合不同起始姿态，让机器人在还没完全学会起立时，也有机会练习行走。最终测试则严格按各自规定的初态开始。

| 累计更新 | 准备速度 | 准备任务的训练初态 | 登阶练习高度 |
| --- | --- | --- | --- |
| 2,000 | 0.30 m/s | 20% 趴卧 | 0 / 2 / 4 cm |
| 4,500 | 0.40 m/s | 35% 趴卧 | 4 / 7 / 10 cm |
| 7,000 | 0.50 m/s | 60% 趴卧 | 4 / 7 / 10 / 13 / 15 cm |
| 10,000 | 0.50 m/s | 45% 趴卧 | 15 cm |
| 12,500 | 0.35 m/s | 75% 趴卧，目标 1 米 | 4 / 8 / 12 / 15 cm |
| 15,000 | 0.45 m/s | 85% 趴卧，目标 1.50 米 | 4 / 7 / 10 / 15 cm |
| 20,000 | 0.50 m/s | 全部趴卧，目标 2.06 米 | 15 cm |

后半程把已训练一万次的起立策略固定下来。另一套策略继承这份权重，专门学习走近楼梯。这样调整步行时，不必反复重学起身。登阶策略独立续训，奖励逐级前进和脚掌承重。

> **更新次数如何计算**
> 两个任务各更新 20,000 次，其中后 10,000 次由前半程续训而来。两个策略相互独立，不能把它们写成一个训练了 40,000 次的策略。

<a id="zh-shortfall"></a>

### 最接近的一次，还差 9.81 毫米

以首级踢面为 x = 0，机器人向楼梯走时，x 越来越大。目标线在 −1.05 米处，切回站姿策略的触发线还要再往前 6 厘米，位于 −0.99 米处。十次试验连前一条线都没越过。

| 种子 | 确认站稳用时（秒） | 最远位置（米） | 距目标还差（毫米） |
| --- | --- | --- | --- |
| 43 | 5.84 | -1.062079 | 12.08 |
| 44 | 5.84 | -1.074123 | 24.12 |
| 45 | 5.84 | -1.069684 | 19.68 |
| 46 | 5.84 | -1.082023 | 32.02 |
| 47 | 5.84 | -1.071865 | 21.87 |
| 48 | 5.84 | -1.070467 | 20.47 |
| 49 | 5.84 | -1.07186 | 21.86 |
| 50 | 5.84 | -1.082617 | 32.62 |
| 51 | 5.84 | -1.073524 | 23.52 |
| 52 | 5.84 | -1.059807 | 9.81 |

| 权重 | 已通过 | 全任务 | 还差什么 |
| --- | --- | --- | --- |
| 准备 · 10,000 | 10/10 站稳 | 0/10 | 未能持续前行。 |
| 准备 · 20,000 | 10/10 起立行走 | 0/10 | 站稳后前进 1.960 至 1.990 米，仍未到线。 |
| 登阶 · 10,000 | 10/10 稳定助走 | 0/10 | 机身基点距首级还差 9.3 至 9.7 厘米。 |
| 登阶 · 20,000 | 10/10 稳定助走 | 0/10 | 机身基点距首级还差 10.6 至 20.4 厘米，前脚未在第一级形成承重。 |

训练两万次后，两项任务的巡航均速分别为 0.435 和 0.468 米/秒，测的都是平地速度。这些记录说明机器人在目标线前停滞。由于没有触发制停控制，尚无法判断制停本身是否有效。

<a id="zh-lesson"></a>

### 训练得分提高了，为什么成功率反而下降？

从第 17,837 次到第 18,417 次更新，平均每回合由 616 步延长到 894 步，回报从 −27.3 升至 +15.4，训练日志里的到达指标却从 92.5% 降至 71.0%。这个指标汇总了最近一批训练回合，初态也随训练变化，不能拿它代替最终十次试验的成功率。

机器人只要多站一会儿，就可能继续获得姿态与速度跟踪奖励。这能解释一部分现象，但日志不足以确定是哪项奖励造成了变化。下一步更值得验证的是，在机器人停滞前，让登阶策略接管是否可行。

[看“登阶与停稳”如何在行进中切换策略](../climb/README.md#zh) · 从趴卧到平台全程连续，中途不重置机器人。

<a id="zh-papers"></a>

### 相关论文解决了什么

#### 摔倒后如何选择起身动作

[Robust Recovery Controller for a Quadrupedal Robot using Deep Reinforcement Learning](https://arxiv.org/abs/1901.07517) · Lee, Hwangbo & Hutter · 2019

三个策略分别学习不同的恢复动作，第四个策略负责选择。作者在 ANYmal 实机上测试了从不同倒地姿态起身的能力。 两项研究都把恢复过程分成几个动作。D1 按站稳条件切换策略，测试起点限于记录中的趴卧姿态。

#### 一批经验怎样用于多次更新

[Proximal Policy Optimization Algorithms](https://arxiv.org/abs/1707.06347) · Schulman 等 · 2017

PPO 先收集动作及其后果，再分批优化策略。裁剪目标函数后，单纯大幅改变某个已采样动作的概率，能获得的额外收益就会受到限制。 奖励决定哪些动作在训练中值得鼓励。任务另设成功判据，才能发现得分上涨而结果变差的情况。

#### 上千台虚拟机器人怎样一起学走路

[Learning to Walk in Minutes Using Massively Parallel Deep Reinforcement Learning](https://proceedings.mlr.press/v164/rudin22a.html) · Rudin 等 · CoRL · PMLR 2022

研究团队让大量虚拟机器人在同一块 GPU 上并行采样，逐步增加地形难度，最后把学到的策略放到 ANYmal 实机上验证。 这里除地形外还改变起始姿态，让机器人先有机会练到任务的后半段。

#### 怎样让步态更接近动物

[Adversarial Motion Priors Make Good Substitutes for Complex Reward Functions](https://arxiv.org/abs/2203.15103) · Escontrela 等 · 2022

研究者从动作捕捉样本中学习步态风格，再把风格得分与任务奖励结合，让机器人既朝目标走，又保留自然的动作特征。 动作是否自然需要另作评估。这里检验的是有无稳定支撑、姿态是否合格以及能否维持足够长的时间。

链接指向原文、预印本或作者项目页。文中的 D1 成绩均来自本项目仿真。

<a id="zh-evidence"></a>

### 核对四组共 40 条试验记录

每份权重分别用 43 至 52 号种子各测一次，全部空载。CSV 的 `stand` 行记录离准备目标线还有多远，`stair` 行量到首级踢面。空白字段表示没有记录或该指标不适用。

| 在“登阶与停稳”中的用途 | 来源 | SHA-256 · 12 |
| --- | --- | --- |
| 起立策略 | 10,000 | 52730f3e17ff |
| 步行初值 | 20,000 | 10f6b4124115 |
| 登阶初值 | 20,000 | 9d55496995e6 |

[四组评估数据](trials.csv) · [起身与登阶共用程序](stair/d1_stairs.py) · [地形与初态](stair/stair_assets.py)

起身和登阶共用一份程序，运行时按目录名选择任务。重新训练还需要初始姿态数据、仿真环境和权重。

以上均为仿真证据，实机验证尚未完成。 · [返回顶部](#start)
