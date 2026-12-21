<a id="start"></a>

# D1 · Stair locomotion

[English](#en) · [中文](#zh) · [Interactive HTML / 交互报告](index.html)

Download the folder and open `index.html` locally for the interactive version. GitHub displays the HTML source.
下载完整目录，在本地打开 `index.html` 即可使用交互版。GitHub 网页直接显示下方图文。

<a id="en"></a>

## D1 stair locomotion from first rise to controlled landing

[Robot & stairs](model/README.md#en) · [Stand & Approach](standup/README.md#en) · [Climb & Stop](climb/README.md#en) · [Studies](branch/README.md#en)

**Abstract**  We used a simulated Agibot D1 quadruped to study the full journey from lying on the floor to standing on the first landing. D1 stood and walked in all ten initial trials but stopped short of the approach target. After we introduced a moving handoff and continued training, the selected controller completed 18 of 20 first flights.

<img src="model/switchback.jpg" alt="D1 on the intermediate landing" width="570">

| Successful rises from a prone start | First-flight stops with the selected policy | Two flights with scheduled stops | Follow-up studies |
| --- | --- | --- | --- |
| 10/10 | 18/20 | 954/1,024 | 5 |

[01 Task](#en-begin) · [02 Model and control](#en-loop) · [03 Stand & Approach](#en-path) · [04 Climb & Stop](#en-landing) · [05 Follow-up studies](#en-choose) · [06 Discussion](#en-discussion) · [07 Limitations](#en-limitations) · [08 Conclusion](#en-conclusion) · [09 Data and code](#en-evidence) · [10 References](#en-comparison) · [11 Bibliography](#en-library)

<a id="en-begin"></a>

### 01 Task and success criteria

Consider a delivery robot starting on the floor below an indoor staircase. Before it can carry anything upstairs, it must lift its body, walk to the first step, climb the flight and stop with room to turn. We studied that sequence in simulation with the Agibot D1 EDU, a four-legged robot weighing 15.19 kg without cargo.

A flight connects two level platforms. Our first flight has fourteen 15 cm rises, for a total climb of 2.10 m. Each tread is 31.5 cm deep. We score a landing from foot support, body contact and the final hold. The last rear foot must reach the platform even when the front of the body has already crossed its edge.

1. **Stand**  Recover from a recorded belly-down pose and hold a stable stance.
2. **Approach**  Build speed on level ground without losing foot support.
3. **Transfer**  Switch the source of joint targets without resetting the robot.
4. **Climb and stop**  Carry each foot up fourteen risers and stop on the landing.

<a id="en-loop"></a>

### 02 Robot model and control

Each leg has three motors. Every 20 milliseconds a controller reads the state of the robot and its motion command. A learned policy maps these inputs to twelve joint targets. Contact with the floor and the torque available at each motor determine how the body moves.

We trained the policies with proximal policy optimization (PPO). During training, many copies of D1 collect 24 actions each before a weight update. With 512 copies this produces 12,288 individual transitions per update. During evaluation the weights stay fixed. A checkpoint is a saved set of weights that can be tested on the same starting conditions as another checkpoint.

The [ROS 2 replay study](../2026-12-11/report.md) describes the software interface between the 45 measurements and commands that enter the policy and the twelve joint targets it produces.

[Robot model and stair layouts](model/README.md#en) · Dimensions, joint limits, motor model and the two courses.

<a id="en-path"></a>

### 03 Stand & Approach

In the first experiment, D1 started belly down 3.11 m from the first riser. We required one second of stable standing before walking and a controlled stop 1.05 m before the stairs. A separate stair policy trained from an upright start. This design let us locate the first failure along the route.

After 20,000 updates the preparation policy produced ten stable rises and ten walks. All ten runs ended before the target line. Even the closest stopped 9.81 mm short. This exposed a bottleneck at the point where walking was supposed to end and climbing was supposed to begin.

[Stand & Approach trial records](standup/README.md#en-shortfall) · The startup timing and stopping distance for each of the ten starts.

<a id="en-landing"></a>

### 04 Climb & Stop

The next experiment kept D1 moving. The walking policy passed control to the stair policy about 1.64 m before the first riser. For 60 ms the controller blended their joint targets. The robot then had to climb fourteen steps and hold a stable stop with all four feet on the landing.

We saved the controller at different points during training. Each saved version is a checkpoint. On the same 20 starts, the checkpoint selected during development achieved 18 controlled stops and the final checkpoint achieved 16. On trial 200000, the selected controller placed both front feet on the platform. The left rear knee struck a step and the left rear foot only reached step 13. The last checkpoint completed that same trial.

[Climb & Stop paired trials](climb/README.md#en-trials) · Foot support and final position for both checkpoints on each start.

<a id="en-choose"></a>

### 05 Five follow-up studies

Once D1 could reach the landing, we studied how speed, cargo and interruptions affected the climb. The first three rows compare two controllers on the same starts. The candidate is the newly trained controller and the reference keeps its original weights. The table gives the candidate result first.

| Study | Test condition | Recorded outcome |
| --- | --- | --- |
| [Speed](branch/speed/README.md#en) | 0.50 m/s command | Final stops 16/20 vs 17/20 |
| [Fixed load](branch/balance/README.md#en) | 0.50 kg in six positions | Final stops 11/20 vs 13/20 |
| [Bottle in a basket](branch/basket-bottle/README.md#en) | An unsecured 0.30 kg bottle | Settled deliveries 7/200 vs 12/200 |
| [Midway recovery](branch/midway-recovery/README.md#en) | Two scheduled stops and a turn | 954/1,024 routes completed |
| [Water motion](branch/load-info-sufficiency/README.md#en) | Paired liquid histories under strict limits | 328/768 pairs needed different first feet after both velocity checks |

For the [two-flight route](branch/midway-recovery/README.md#en-route), D1 started upright, paused twice and turned on the landing. In a separate climb, the [sudden-stop replay](branch/midway-recovery/README.md#en-cue) shows D1 braking mid-stride and setting off again. The water study examined a shorter interval, from a pause on the stairs to the first step after it.

[Design and results of the five studies](branch/README.md#en) · Each study defines its own starting condition, comparison and scoring rule.

<a id="en-discussion"></a>

### 06 Discussion

The two approaches place different demands on the controller. A stop before the stairs required precise positioning twice. Passing control during the approach allowed the stair policy to prepare the first footfall while preserving momentum. After that transfer, the relevant result was whether every foot reached stable support.

<a id="en-limitations"></a>

### 07 Limitations

The approach target, controller and training budget changed together. The two experiments use different finish lines and test sets. Their scores cannot isolate the effect of the handoff.

These are simulation results. The two-flight controller starts upright with a map. Standing from the floor, completing both flights and delivering water were tested separately. The ROS 2 replay checks how software passes measurements and commands. Hardware performance remains open.

<a id="en-conclusion"></a>

### 08 Conclusion

D1 completed a continuous rise, approach and first flight in 18 of 20 trials with the selected controller. The follow-up studies identify separate requirements for stopping, keeping cargo on board and selecting a step after a pause.

<a id="en-evidence"></a>

### 09 Data and code

The archive includes the tables, controller excerpts and interactive reports. The values below can be checked from the CSV files with the Python standard library.

The archive stores each shared script once. To reconstruct the original task folders, run `python3 -B export_methods.py ../d1-methods`.

Open a terminal in this directory and run `python3 -B verify_results.py` for English or `python3 -B verify_results.py --zh` for Chinese. It uses the Python standard library and reads the 18 local CSV tables. No GPU or network is needed.

[Result checker](verify_results.py) · [Export method files](export_methods.py) · [Repository guide](README.md#en) · [Research summary](branch/README.md#en)

<a id="en-comparison"></a>

### 10 Related work and references

For a comparison by research topic, see the [references for the five follow-up studies](branch/README.md#en-comparison).

#### 10.1 Published experiments

The following studies report results for their own robots and test conditions. Each citation links to the source.

- [Lee et al. · §III-A](https://arxiv.org/html/1901.07517v1) · **Recovery above 97%**  The authors recorded three failed recoveries in over 100 falls. D1 stood and walked on 10/10 simulated starts from one belly-down pose, yet missed its approach stop in all ten.
- [TAMOLS · Table III](https://arxiv.org/pdf/2206.14049#page=13) · **18/18 ascents on 12 treads**  TAMOLS could recover balance after some knee strikes. The selected D1 policy reached a controlled landing in 18/20 starts over 14 risers. Its contact checks can reject a climb even when the body reaches the top.
- [QLIMB · Figs. 4–6](https://arxiv.org/pdf/2612.04860#page=7) · **A planned pause on stairs followed by walking**  QLIMB completed a stair pick-and-place sequence in 12/15 hardware trials. D1 finished 954/1,024 simulated routes with two scheduled pauses. The open question is how to brake when an interruption comes unexpectedly.

<a id="en-papers"></a>

#### 10.2 Methods and further reading

#### Learning from a batch of attempts

[Proximal Policy Optimization Algorithms](https://arxiv.org/abs/1707.06347) · Schulman et al. · 2017

PPO alternates between collecting actions and outcomes and optimizing a surrogate objective. Its clipped form limits the incentive for large changes to the relative likelihood of sampled actions. Start here to understand why one PPO update can contain many gradient steps.

#### Parallel training across simulated robots

[Learning to Walk in Minutes Using Massively Parallel Deep Reinforcement Learning](https://proceedings.mlr.press/v164/rudin22a.html) · Rudin et al. · CoRL · PMLR 2022

Rudin and colleagues combine parallel simulation on one GPU with a terrain curriculum. They train ANYmal policies and check transfer to the physical robot. Compare its terrain curriculum with the four speed stages in Stand & Approach. Training time on ANYmal is specific to its setup.

#### Physics in the training loop

[Isaac Lab: A GPU-Accelerated Simulation Framework for Multi-Modal Robot Learning](https://arxiv.org/abs/2511.04831) · Mittal et al. · 2025

Isaac Lab combines GPU physics, rendering and modular task definitions. The framework lets researchers change the task while sharing a simulated robot. This is the framework used for the D1 experiments. The choices of robot, contact parameters and scoring rules belong to this project.

#### Getting up after a fall

[Robust Recovery Controller for a Quadrupedal Robot using Deep Reinforcement Learning](https://arxiv.org/abs/1901.07517) · Lee, Hwangbo & Hutter · 2019

Three learned recovery behaviors are coordinated by a fourth policy. The authors tested recovery on a physical ANYmal from different fallen configurations. The difference in starting poses is important. Our stand-up tests cover a recorded belly-down configuration.

<a id="en-library"></a>

### 11 Bibliography by topic

The offline article includes keyword and topic filters.

<details>
<summary>All 29 sources, grouped by topic</summary>

#### Training and recovery

- [Proximal Policy Optimization Algorithms](https://arxiv.org/abs/1707.06347) · Schulman et al. · 2017
  PPO alternates between collecting actions and outcomes and optimizing a surrogate objective. Its clipped form limits the incentive for large changes to the relative likelihood of sampled actions.
- [Learning to Walk in Minutes Using Massively Parallel Deep Reinforcement Learning](https://proceedings.mlr.press/v164/rudin22a.html) · Rudin et al. · CoRL · PMLR 2022
  Rudin and colleagues combine parallel simulation on one GPU with a terrain curriculum. They train ANYmal policies and check transfer to the physical robot.
- [Isaac Gym: High Performance GPU-Based Physics Simulation For Robot Learning](https://arxiv.org/abs/2108.10470) · Makoviychuk et al. · 2021
  Isaac Gym passes physics buffers to the learning code on the GPU. Cutting repeated transfers between the CPU and GPU makes large batches practical.
- [Isaac Lab: A GPU-Accelerated Simulation Framework for Multi-Modal Robot Learning](https://arxiv.org/abs/2511.04831) · Mittal et al. · 2025
  Isaac Lab combines GPU physics, rendering and modular task definitions. The framework lets researchers change the task while sharing a simulated robot.
- [Robust Recovery Controller for a Quadrupedal Robot using Deep Reinforcement Learning](https://arxiv.org/abs/1901.07517) · Lee, Hwangbo & Hutter · 2019
  Three learned recovery behaviors are coordinated by a fourth policy. The authors tested recovery on a physical ANYmal from different fallen configurations.
- [Adversarial Motion Priors Make Good Substitutes for Complex Reward Functions](https://arxiv.org/abs/2203.15103) · Escontrela et al. · 2022
  A learned style reward uses motion capture to favor realistic movement alongside the main task reward.

#### Gaits and speed

- [Walk These Ways: Tuning Robot Control for Generalization with Multiplicity of Behavior](https://arxiv.org/abs/2212.03238) · Margolis & Agrawal · 2022
  A policy exposes controls for gait, swing, posture and speed. Different choices can work better on different terrain, including stairs.
- [Rapid Locomotion via Reinforcement Learning](https://arxiv.org/abs/2205.02824) · Margolis et al. · RSS 2022
  An adaptive curriculum changes velocity commands as capability grows. Online system identification supports running and turning on the Mini Cheetah.
- [CaT: Constraints as Terminations for Legged Locomotion Reinforcement Learning](https://arxiv.org/abs/2403.18765) · Chane-Sane et al. · 2024
  In CaT, violating a constraint introduces a probability of losing future reward. The choice of constraint changes what a long successful run is worth to the optimizer.
- [FastStair: Learning to Run Up Stairs with Humanoid Robots](https://arxiv.org/abs/2601.10365) · Liu et al. · 2026 · humanoid preprint
  The authors use feasible foothold plans during training, then specialize and combine policies for distinct speed ranges on a humanoid.

#### Stair terrain and planning

- [Learning robust perceptive locomotion for quadrupedal robots in the wild](https://arxiv.org/abs/2201.08117) · Miki et al. · 2022
  The controller combines information about terrain with body sensing. It learns how to make use of terrain information even when the observations are degraded.
- [Extreme Parkour with Legged Robots](https://arxiv.org/abs/2309.14341) · Cheng et al. · 2023
  A camera-based policy learned dynamic obstacle skills in simulation and was tested on a physical quadruped navigating obstacle courses.
- [Optimized Static Gait for Quadruped Robots Walking on Stairs](https://linqi-ye.github.io/docs/2021Optimized%20Static%20Gait%20for%20Quadruped%20Robots%20Walking%20on%20Stairs.pdf) · Ye et al. · 2021
  The paper optimizes standing poses, the sequence of leg motions and step length on stairs, then tests the resulting static gait in simulation.
- [TAMOLS: Terrain-Aware Motion Optimization for Legged Systems](https://arxiv.org/abs/2206.14049) · Jenelten et al. · 2022
  TAMOLS jointly optimizes base motion and footholds on height maps and uses feedback for disturbances. The demonstrations include stairs.
- [Motion Planning for Quadrupedal Locomotion: Coupled Planning, Terrain Mapping and Whole-Body Control](https://arxiv.org/abs/2003.05481) · Mastalli et al. · 2020
  The planner couples body motion, step duration and foot placement on a terrain cost map. It uses a derivative-free search over difficult terrain choices.
- [Learning Transferability: A Two-Stage Reinforcement Learning Approach for Enhancing Quadruped Robots' Performance in U-Shaped Stair Climbing](https://arxiv.org/abs/2602.14473) · Huang, Huang & Hou · 2026 · preprint
  An Isaac Lab study starts with a Go2 on pyramid stairs, then transfers the policy to an indoor U-shaped staircase.
- [Full-Order Sampling-Based MPC for Torque-Level Locomotion Control via Diffusion-Style Annealing](https://arxiv.org/abs/2409.15610) · Xue et al. · 2024
  DIAL-MPC refines a population of control sequences online using a full-order model and a diffusion-inspired annealing schedule.

#### Load and support

- [Feasible Region: an Actuation-Aware Extension of the Support Region](https://arxiv.org/abs/1903.07999) · Orsolino et al. · 2019
  A projected center of mass can sit inside a support polygon even when the required joint torques are infeasible. The paper adds actuation constraints to the support region.
- [RMA: Rapid Motor Adaptation for Legged Robots](https://arxiv.org/abs/2107.04034) · Kumar et al. · 2021
  A base policy works with a learned adaptation module. The module summarizes recent experience so the policy can respond to changes in payload and terrain.
- [MULE: Multi-terrain and Unknown Load Adaptation for Effective Quadrupedal Locomotion](https://arxiv.org/abs/2505.00488) · Kurva & Kolathaya · 2025
  A nominal walking controller is combined with a learned correction. The Go1 experiments include stairs, varying loads and tracking of commanded height and velocity.
- [Beyond Robustness: Learning Unknown Dynamic Load Adaptation for Quadruped Locomotion on Rough Terrain](https://arxiv.org/abs/2507.07825) · Chang et al. · 2025
  The authors model classes of load dynamics, infer movement indirectly and train a controller to stabilize the robot and the load on rough terrain.

#### Carrying an object

- [Keep it Upright: Model Predictive Control for Nonprehensile Object Transportation with Obstacle Avoidance on a Mobile Manipulator](https://arxiv.org/abs/2305.17484) · Heins & Schoellig · 2023
  A mobile manipulator plans its motion while enforcing balance and contact constraints for ungrasped objects. The controller also considers friction uncertainty.
- [Robust Nonprehensile Object Transportation with Uncertain Inertial Parameters](https://arxiv.org/abs/2411.07079) · Heins & Schoellig · 2024
  The authors check transport plans against a family of inertial parameters consistent with an object’s shape.

#### Internal water motion

- [Learning Forward Looking Adaptation to Dynamic Payloads for Quadruped Locomotion via Physics-Informed Neural Networks](https://hcrlab.gitlab.io/project/flap/) · Youngquist & Zhang · ICRA 2026
  FLAP predicts joint states with a physics-informed model and applies anticipatory torque corrections. Its physical demonstrations include a five-liter liquid payload.
- [Analytical Representation of Lateral Sloshing by Equivalent Mechanical Models](https://ntrs.nasa.gov/citations/19670006562) · Dodge · NASA SP-106 · 1966
  An equivalent oscillator can reproduce selected forces and moments generated by a moving fluid. A rigidly attached mass misses the oscillatory response.
- [Observing Liquid Sloshing Based on a Multi-Degree-of-Freedom Pendulum Model and Free Surface Fluctuation Sensor](https://pmc.ncbi.nlm.nih.gov/articles/PMC10648129/) · Qi et al. · Sensors 2023
  A multi-degree-of-freedom pendulum model is paired with a sensor that observes changes in free-surface height and inclination.
- [Eyes-Closed Safety Kernels: Safety for Autonomous Systems Under Loss of Observability](https://arxiv.org/abs/2005.07144) · Laine, Chiu & Tomlin · 2020
  The authors formulate loss of observability as a game and characterize starting conditions from which one can maintain safety despite the unobserved factor.
- [The Complexity of Synthesizing Uniform Strategies](https://arxiv.org/abs/1303.0798) · Maubert, Pinchinat & Bozzelli · 2013
  The authors formalize restrictions on strategies across related histories. A strategy that sees only observations must respect what those observations can distinguish.
- [Active Model Discrimination with Applications to Fraud Detection in Smart Buildings](https://web.eecs.umich.edu/~necmiye/pubs/HarirchiYJO_ifac17.pdf) · Harirchi et al. · IFAC 2017
  A deliberately chosen input can separate the possible outputs of rival models. The original example concerns building systems.

</details>

[Back to top](#start)

---

<!-- lang: zh-CN -->

<a id="zh"></a>

## D1 楼梯行走研究：从趴卧起身到平台停稳

[机器人与楼梯](model/README.md#zh) · [起身与接近楼梯](standup/README.md#zh) · [登阶与停稳](climb/README.md#zh) · [五组实验](branch/README.md#zh)

**摘要**  我们在仿真中让四足机器人 D1 从趴卧姿势起身，走近楼梯，登上第一段平台并停稳。最初的十次试验中，D1 都能站起来向前走，却都提前停下。改为在行进中切换策略并继续训练后，选定的控制器在 20 次试验中有 18 次让 D1 登上平台并停稳。

| 从趴卧姿势站起 | 选定策略在首段平台停稳 | 按计划停两次后走完全程 | 后续实验 |
| --- | --- | --- | --- |
| 10/10 | 18/20 | 954/1,024 | 5 |

[01 任务](#zh-begin) · [02 模型与控制](#zh-loop) · [03 起身与接近楼梯](#zh-path) · [04 登阶与停稳](#zh-landing) · [05 后续实验](#zh-choose) · [06 讨论](#zh-discussion) · [07 局限性](#zh-limitations) · [08 结论](#zh-conclusion) · [09 数据与代码](#zh-evidence) · [10 参考文献](#zh-comparison) · [11 文献索引](#zh-library)

<a id="zh-begin"></a>

### 01 任务与成功判据

设想一台送货机器人趴在室内楼梯前的平地上。要把货物送上楼，它首先得撑起身体、走到楼梯前、逐级登上平台，再稳稳停住，为转身留出空间。我们用空载质量约 15.19 公斤的四足机器人 Agibot D1 EDU，在仿真中研究了这段过程。

两个平台之间的一段楼梯称为一个梯段。这里的第一段楼梯有 14 级，每级高 15 厘米，踏面深 31.5 厘米，累计升高 2.10 米。判定登顶时，我们检查四足支撑、机身接触和最后的停稳状态。即使机身前部已经越过平台边缘，落在最后的后脚也要真正踏上平台。

1. **起身**  从实测趴卧姿态起身，连续站稳。
2. **走近楼梯**  在平地逐渐加速，保持有效支撑。
3. **交接**  保留身体状态，切换关节目标的来源。
4. **登阶停稳**  四足逐级上移，到达平台后停稳。

<a id="zh-loop"></a>

### 02 机器人模型与控制方法

每条腿由三个电机驱动。控制器每隔 20 毫秒读取机器人状态和运动指令，由训练得到的策略计算 12 个关节的目标角。脚下的接触情况和电机能提供的力矩共同决定身体怎样运动。

训练采用近端策略优化算法（PPO）。多台虚拟 D1 并行采样，每台执行 24 次动作后再更新权重。例如，512 台机器人一轮共采集 12,288 次状态转移。评估时固定权重。训练中保存的一份权重称为检查点，便于让不同阶段的策略从同一起点出发，逐次比较。

[ROS 2 回放实验](../2026-12-11/report.md)介绍了控制软件如何把传感器读数和运动指令整理成 45 个输入，再将策略输出换算成 12 个关节目标角。

[机器人模型与楼梯布局](model/README.md#zh) · 查看机身尺寸、关节限位、电机模型和两种楼梯布局。

<a id="zh-path"></a>

### 03 起身与接近楼梯

第一组实验中，D1 趴在距首级台阶 3.11 米处。它要先连续站稳一秒，再向前走，在距楼梯 1.05 米的位置停稳。另一套登阶策略单独从站姿开始训练。分开测试后，就能定位机器人最早在哪一步遇到了困难。

准备策略训练两万次后，十次试验中 D1 都站稳并向前走了，但没有一次越过目标线。最接近的一次仍差 9.81 毫米。原先要求先停稳再换策略，恰好在行走和登阶的衔接处卡住了。

[起身与接近楼梯的试验记录](standup/README.md#zh-shortfall) · 逐次查看起身时序和距目标线的距离。

<a id="zh-landing"></a>

### 04 登阶与停稳

第二组实验让 D1 保持行进。距离首级台阶约 1.64 米时，控制器用 60 毫秒将行走策略的关节目标逐渐过渡到登阶策略的输出。随后，D1 要连续迈上 14 级台阶，四脚都踏上平台并停稳。

我们在训练途中多次保存策略参数，每次保存的版本称为检查点。从相同的 20 个起点出发，开发阶段选定的版本成功停稳 18 次，训练结束时的版本成功 16 次。在编号为 200000 的试验中，选定策略让两只前脚踏上了平台，左后膝却撞到了台阶，左后脚只踩到第 13 级。末次检查点在同一起点上完成了任务。

[登阶与停稳的配对试验](climb/README.md#zh-trials) · 对照两份权重在同一起点上的足部受力和最终位置。

<a id="zh-choose"></a>

### 05 五组后续实验

D1 能够登上平台后，我们进一步考察速度、货物和途中停步对登阶的影响。下表前三组在相同起点上比较两套策略。每行先列出新训练的候选策略成绩，再列出权重固定的对照策略成绩。

| 实验 | 实验条件 | 记录结果 |
| --- | --- | --- |
| [提速](branch/speed/README.md#zh) | 速度指令为 0.50 米/秒 | 末轮停稳 16/20 对 17/20 |
| [固定偏载](branch/balance/README.md#zh) | 0.50 公斤，六个安装位置 | 末轮停稳 11/20 对 13/20 |
| [篮中的水瓶](branch/basket-bottle/README.md#zh) | 篮中放一个未绑紧的 0.30 公斤水瓶 | 水瓶随机器人停稳 7/200 对 12/200 |
| [中途再起步](branch/midway-recovery/README.md#zh) | 两次计划停步和一次转身 | 完成 954/1,024 条路线 |
| [瓶内水晃动](branch/load-info-sufficiency/README.md#zh) | 严格约束下的成对液体运动历史 | 经过两项速度检查，768 对中有 328 对需要选择不同的起步脚 |

在[双梯段路线](branch/midway-recovery/README.md#zh-route)中，D1 从站姿出发，途中按计划停步两次，在平台上转身。另一次登阶中，D1 在迈步时突然收到停步指令。[临时叫停回放](branch/midway-recovery/README.md#zh-cue)记录了它从制动到重新登阶的全过程。瓶内水晃动实验则聚焦在更短的一段时间，从台阶上停住到重新迈出第一步。

[五组实验的设计与结果](branch/README.md#zh) · 各组分别说明初始条件、对照方法和计分规则。

<a id="zh-discussion"></a>

### 06 讨论

单段登阶实验的一个关键变化是策略切换的时机。若在楼梯前先停一次，机器人就得在梯前和平台上两次精确定位。改为边走边交接后，登阶策略可以借助已有的前进速度为第一步做准备。此后，判断成败的关键在于四只脚能否最终获得稳定支撑。

<a id="zh-limitations"></a>

### 07 局限性

两组实验同时改变了到达目标、控制器和训练量，终点和测试样本也不同。仅凭两组成绩，无法单独估计交接方式带来的影响。

以上结果来自仿真。两段楼梯实验从站姿出发，控制器已知楼梯地图。趴卧起身、走完两段楼梯和送水分别测试。ROS 2 回放只核对软件中的观测与指令传递，实机表现仍待验证。

<a id="zh-conclusion"></a>

### 08 结论

选定的控制器让 D1 在 20 次试验中有 18 次从趴卧连续完成起身、接近、登阶和停稳。后续实验进一步区分了平台停稳、货物留在篮中和停步后重新迈步这几项要求。

<a id="zh-evidence"></a>

### 09 数据与代码

归档文件包含数据表、控制器代码节选和交互报告。使用 Python 标准库即可根据 CSV 文件核对统计结果。

共用的程序只保留一份。需要按原来的任务目录查看代码时，运行 `python3 -B export_methods.py ../d1-methods`。

在本目录打开终端，运行 `python3 -B verify_results.py --zh` 即可查看中文核对结果。去掉 `--zh` 可切换为英文。程序只用 Python 标准库读取随附的 18 份 CSV 表，无需显卡或网络。

[结果核对程序](verify_results.py) · [导出实验程序](export_methods.py) · [仓库说明](README.md#zh) · [分支总览](branch/README.md#zh)

<a id="zh-comparison"></a>

### 10 相关研究与参考文献

[五组后续实验的相关文献](branch/README.md#zh-comparison)按研究主题列出了各项工作对应的实验条件。

#### 10.1 文献中的实验

以下结果按各篇文献所用的机器人和实验条件列出，点击引文可查看原文。

- [Lee 等 · 第三节 A](https://arxiv.org/html/1901.07517v1) · **跌倒恢复率超过 97%**  ANYmal 在百余次跌倒中仅有三次未能恢复。D1 从同一种趴卧姿态出发，仿真中 10 次都能起身行走，却都没能在楼梯前按要求停好。
- [TAMOLS · 表三](https://arxiv.org/pdf/2206.14049#page=13) · **12 级楼梯，18 次全部登顶**  TAMOLS 在部分膝碰后仍能保持平衡。D1 的选定策略爬 14 级，20 次有 18 次在平台停稳。机身即使登顶，也可能因触碰台阶而失分。
- [QLIMB · 图 4–6](https://arxiv.org/pdf/2612.04860#page=7) · **在楼梯上停步作业，再恢复行走**  QLIMB 在 15 次实机楼梯试验中完成了 12 次取放任务。D1 在仿真中每趟预定停步两次，1,024 趟中完成了 954 趟。突然叫停时该怎样刹车，仍值得研究。

<a id="zh-papers"></a>

#### 10.2 方法与延伸阅读

#### 同一批训练数据的重复利用

[Proximal Policy Optimization Algorithms](https://arxiv.org/abs/1707.06347) · Schulman 等 · 2017

PPO 先收集动作及其后果，再分批优化策略。裁剪目标函数后，单纯大幅改变某个已采样动作的概率，能获得的额外收益就会受到限制。 先读这篇，就能分清一次 PPO 更新和一次梯度更新。

#### 多台机器人并行训练

[Learning to Walk in Minutes Using Massively Parallel Deep Reinforcement Learning](https://proceedings.mlr.press/v164/rudin22a.html) · Rudin 等 · CoRL · PMLR 2022

研究团队让大量虚拟机器人在同一块 GPU 上并行采样，逐步增加地形难度，最后把学到的策略放到 ANYmal 实机上验证。这套地形训练方法可以和“起身与接近楼梯”中的四阶段提速训练对照来看。文中的训练用时对应 ANYmal 的软硬件设置。

#### 训练循环中的物理仿真

[Isaac Lab: A GPU-Accelerated Simulation Framework for Multi-Modal Robot Learning](https://arxiv.org/abs/2511.04831) · Mittal 等 · 2025

Isaac Lab 把 GPU 物理仿真、渲染和任务定义接在一起。机器人模型可以复用，奖励、初态和成功判据则可分别设置。 D1 实验使用了这一框架。机器人模型、接触参数和任务判据由本项目设定。

#### 跌倒后的起身策略

[Robust Recovery Controller for a Quadrupedal Robot using Deep Reinforcement Learning](https://arxiv.org/abs/1901.07517) · Lee, Hwangbo & Hutter · 2019

三个策略分别学习不同的恢复动作，第四个策略负责选择。作者在 ANYmal 实机上测试了从不同倒地姿态起身的能力。 对照时先看起始姿态。D1 的起立试验只覆盖记录下来的趴卧初态。

<a id="zh-library"></a>

### 11 分主题文献索引

本地 HTML 版支持按关键词或研究方向检索。

<details>
<summary>展开 29 篇资料，按问题分类</summary>

#### 训练与起立

- [Proximal Policy Optimization Algorithms](https://arxiv.org/abs/1707.06347) · Schulman 等 · 2017
  PPO 先收集动作及其后果，再分批优化策略。裁剪目标函数后，单纯大幅改变某个已采样动作的概率，能获得的额外收益就会受到限制。
- [Learning to Walk in Minutes Using Massively Parallel Deep Reinforcement Learning](https://proceedings.mlr.press/v164/rudin22a.html) · Rudin 等 · CoRL · PMLR 2022
  研究团队让大量虚拟机器人在同一块 GPU 上并行采样，逐步增加地形难度，最后把学到的策略放到 ANYmal 实机上验证。
- [Isaac Gym: High Performance GPU-Based Physics Simulation For Robot Learning](https://arxiv.org/abs/2108.10470) · Makoviychuk 等 · 2021
  Isaac Gym 让物理引擎和学习程序直接在显存中交换数据，减少反复搬运的开销，因此能同时推进更多仿真环境。
- [Isaac Lab: A GPU-Accelerated Simulation Framework for Multi-Modal Robot Learning](https://arxiv.org/abs/2511.04831) · Mittal 等 · 2025
  Isaac Lab 把 GPU 物理仿真、渲染和任务定义接在一起。机器人模型可以复用，奖励、初态和成功判据则可分别设置。
- [Robust Recovery Controller for a Quadrupedal Robot using Deep Reinforcement Learning](https://arxiv.org/abs/1901.07517) · Lee, Hwangbo & Hutter · 2019
  三个策略分别学习不同的恢复动作，第四个策略负责选择。作者在 ANYmal 实机上测试了从不同倒地姿态起身的能力。
- [Adversarial Motion Priors Make Good Substitutes for Complex Reward Functions](https://arxiv.org/abs/2203.15103) · Escontrela 等 · 2022
  研究者从动作捕捉样本中学习步态风格，再把风格得分与任务奖励结合，让机器人既朝目标走，又保留自然的动作特征。

#### 步态与速度

- [Walk These Ways: Tuning Robot Control for Generalization with Multiplicity of Behavior](https://arxiv.org/abs/2212.03238) · Margolis & Agrawal · 2022
  策略给步态、摆腿、姿态和速度都留了调节空间。楼梯等不同地形可以选用不同的动作组合。
- [Rapid Locomotion via Reinforcement Learning](https://arxiv.org/abs/2205.02824) · Margolis 等 · RSS 2022
  研究团队依据已有表现安排下一档速度指令，配合在线系统辨识，让 Mini Cheetah 学会高速奔跑和转向。
- [CaT: Constraints as Terminations for Legged Locomotion Reinforcement Learning](https://arxiv.org/abs/2403.18765) · Chane-Sane 等 · 2024
  CaT 把违反约束与失去后续奖励的概率挂钩。这样，即使机器人跑得很远，途中频繁越限也会影响策略更新。
- [FastStair: Learning to Run Up Stairs with Humanoid Robots](https://arxiv.org/abs/2601.10365) · Liu 等 · 2026 · 人形机器人研究，预印本
  FastStair 先用规划器引导人形机器人学习可行的落脚位置，再针对不同速度分别训练并融合策略。

#### 地形与规划

- [Learning robust perceptive locomotion for quadrupedal robots in the wild](https://arxiv.org/abs/2201.08117) · Miki 等 · 2022
  控制器把地形观测与机身感知结合起来，在地形读数缺失或失真时，仍能借助身体反馈调整动作。
- [Extreme Parkour with Legged Robots](https://arxiv.org/abs/2309.14341) · Cheng 等 · 2023
  研究者用仿真训练基于深度相机的策略，再让四足实机在障碍场中完成跳跃、跨越等连续动作。
- [Optimized Static Gait for Quadruped Robots Walking on Stairs](https://linqi-ye.github.io/docs/2021Optimized%20Static%20Gait%20for%20Quadruped%20Robots%20Walking%20on%20Stairs.pdf) · Ye 等 · 2021
  论文先求楼梯上的静态站姿，再优化摆腿次序和步长，用仿真检查从一个站姿向下一个站姿过渡的过程。
- [TAMOLS: Terrain-Aware Motion Optimization for Legged Systems](https://arxiv.org/abs/2206.14049) · Jenelten 等 · 2022
  TAMOLS 根据高程图联合优化机身运动和落脚点，再通过反馈应对扰动。楼梯是论文中的测试场景之一。
- [Motion Planning for Quadrupedal Locomotion: Coupled Planning, Terrain Mapping and Whole-Body Control](https://arxiv.org/abs/2003.05481) · Mastalli 等 · 2020
  该工作在同一张地形代价图上联合选择机身运动、步时和落脚点，用无导数搜索处理复杂地形带来的局部最优问题。
- [Learning Transferability: A Two-Stage Reinforcement Learning Approach for Enhancing Quadruped Robots' Performance in U-Shaped Stair Climbing](https://arxiv.org/abs/2602.14473) · Huang, Huang & Hou · 2026 · 预印本
  这项研究先让 Go2 在 Isaac Lab 的金字塔形楼梯上训练，再迁移到室内折返楼梯。
- [Full-Order Sampling-Based MPC for Torque-Level Locomotion Control via Diffusion-Style Annealing](https://arxiv.org/abs/2409.15610) · Xue 等 · 2024
  DIAL-MPC 使用全阶动力学模型，按照逐步收敛的采样计划，在线迭代改进一批候选控制序列。

#### 承重与偏载

- [Feasible Region: an Actuation-Aware Extension of the Support Region](https://arxiv.org/abs/1903.07999) · Orsolino 等 · 2019
  质心投影落在支撑多边形内，关节仍可能出不了足够的力。论文把力矩约束也算进去，缩小了真正能维持的支撑范围。
- [RMA: Rapid Motor Adaptation for Legged Robots](https://arxiv.org/abs/2107.04034) · Kumar 等 · 2021
  RMA 用适应模块提取近期运动中的信息，让基础策略随负载和地面条件的变化调整动作。
- [MULE: Multi-terrain and Unknown Load Adaptation for Effective Quadrupedal Locomotion](https://arxiv.org/abs/2505.00488) · Kurva & Kolathaya · 2025
  MULE 在原步行控制器上叠加学习得到的修正量。Go1 的实验涵盖楼梯和载荷变化，也考察机身高度、速度能否跟随指令。
- [Beyond Robustness: Learning Unknown Dynamic Load Adaptation for Quadruped Locomotion on Rough Terrain](https://arxiv.org/abs/2507.07825) · Chang 等 · 2025
  研究者用不同的动力学特征描述负载，从机器人自身的运动间接推断负载变化，训练策略在崎岖地面上同时稳定机器人和载荷。

#### 物品运送

- [Keep it Upright: Model Predictive Control for Nonprehensile Object Transportation with Obstacle Avoidance on a Mobile Manipulator](https://arxiv.org/abs/2305.17484) · Heins & Schoellig · 2023
  移动机械臂运送未夹紧的物品时，把平衡条件、接触约束和摩擦不确定性一起纳入运动规划。
- [Robust Nonprehensile Object Transportation with Uncertain Inertial Parameters](https://arxiv.org/abs/2411.07079) · Heins & Schoellig · 2024
  给定物体外形后，研究者构造可能的惯性参数范围，检查同一条运输轨迹能否在这些条件下都满足约束。

#### 液体晃动与决策

- [Learning Forward Looking Adaptation to Dynamic Payloads for Quadruped Locomotion via Physics-Informed Neural Networks](https://hcrlab.gitlab.io/project/flap/) · Youngquist & Zhang · ICRA 2026
  FLAP 用融入物理约束的模型预测关节状态，提前调整力矩。实机演示包括携带 5 升液体的户外行走。
- [Analytical Representation of Lateral Sloshing by Equivalent Mechanical Models](https://ntrs.nasa.gov/citations/19670006562) · Dodge · NASA SP-106 · 1966
  用等效振子可以近似液体晃动产生的部分力和力矩。只把水的重量加在瓶身上，会漏掉随时间振荡的反力。
- [Observing Liquid Sloshing Based on a Multi-Degree-of-Freedom Pendulum Model and Free Surface Fluctuation Sensor](https://pmc.ncbi.nlm.nih.gov/articles/PMC10648129/) · Qi 等 · Sensors 2023
  论文把多自由度摆模型与液面传感器配合使用，通过液面高度和倾角变化估计晃动状态。
- [Eyes-Closed Safety Kernels: Safety for Autonomous Systems Under Loss of Observability](https://arxiv.org/abs/2005.07144) · Laine, Chiu & Tomlin · 2020
  作者把观测失效后的决策写成动态博弈，研究在看不到部分状态时，系统从哪些初态出发仍可维持安全。
- [The Complexity of Synthesizing Uniform Strategies](https://arxiv.org/abs/1303.0798) · Maubert, Pinchinat & Bozzelli · 2013
  该工作讨论不同历史之间的策略一致性。若策略只能看到观测，它能做出的区分就受观测信息限制。
- [Active Model Discrimination with Applications to Fraud Detection in Smart Buildings](https://web.eecs.umich.edu/~necmiye/pubs/HarirchiYJO_ifac17.pdf) · Harirchi 等 · IFAC 2017
  通过选择输入，让不同候选模型产生可以区分的输出。原论文用建筑系统说明这一思想。

</details>

[返回页首](#start)
