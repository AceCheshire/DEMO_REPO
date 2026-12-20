<a id="start"></a>

# D1 EDU · Model and staircase

[English](#en) · [中文](#zh) · [Interactive HTML / 交互报告](index.html)

Download the folder and open `index.html` locally for the interactive version. GitHub displays the HTML source.
下载完整目录，在本地打开 `index.html` 即可使用交互版。GitHub 网页直接显示下方图文。

<a id="en"></a>

## What D1 can reach and support

[Home](../README.md#en) · [Stand & Approach](../standup/README.md#en) · [Climb & Stop](../climb/README.md#en) · [Studies](../branch/README.md#en)

The same robot drives several experiments. Understand the base height, leg geometry and motor settings before reading the results.

<img src="standing.jpg" alt="EDU · nominal stance" width="570">

| Unloaded mass | Actuated joints | Rise | Tread depth |
| --- | --- | --- | --- |
| 15.186 kg | 12 | 15 cm | 31.5 cm |

[Body & legs](#en-anatomy) · [Joint inspector](#en-joint) · [Actuation](#en-force) · [Layouts](#en-stairs) · [Papers](#en-papers) · [Data & code](#en-evidence)

<a id="en-anatomy"></a>

### A 15 cm step, seen from the robot

The unloaded D1 weighs 15.19 kg. On level ground the base origin sits about 33 cm high once the robot stands. Each stair raises the next foothold by 15 cm, roughly 45% of that reference height. The knee has to clear the vertical face while the supporting legs carry the body. This comparison illustrates the scale of a step. It cannot predict the maximum height D1 can climb.

<img width="470" src="passive.jpg" alt="Recorded belly-down reset. Orange marks the right front foot.">
Recorded belly-down reset. Orange marks the right front foot.

<img width="470" src="standing.jpg" alt="Nominal joint configuration. Both views are renders of the supplied EDU meshes.">
Nominal joint configuration. Both views are renders of the supplied EDU meshes.

| Height | Reference | Interpretation |
| --- | --- | --- |
| 0.05297 m | Belly-down reset | Minimum of the supplied high-level record used as a simulation input. Its frame was unverified. |
| 0.350 m | Upright reset | Initial placement before the joints and contacts settle. |
| 0.3303–0.3307 m | Measured stand | Simulated base height across ten Stand & Approach trials after 20,000 updates. |

> **Where the height is measured**
> On level ground, measure vertically to the origin of BASE_LINK inside the torso. It differs from the underside, center of mass and top of the shell. A world-height trace on the second flight includes the rise already climbed.

<a id="en-joint"></a>

### Twelve actions for four legs

The URDF describes 17 rigid links, 12 rotating joints and four fixed joints. Each leg has one joint that moves it sideways, a hip joint for forward swing and a knee that folds the leg. The foot is fixed to the lower leg. The policy issues actions in the order shown below.

| Joint | Recorded | Reset | Standing reference | Range in radians |
| --- | --- | --- | --- | --- |
| FR_ABAD | -0.4907 | -0.4887 | +0.000 | -0.4887 … 0.4887 |
| FR_HIP | +1.0968 | +1.0968 | +0.800 | -1.1519 … 2.967 |
| FR_KNEE | -2.7194 | -2.7194 | -1.500 | -2.723 … -0.602 |
| FL_ABAD | +0.4947 | +0.4887 | +0.000 | -0.4887 … 0.4887 |
| FL_HIP | +1.0869 | +1.0869 | +0.800 | -1.1519 … 2.967 |
| FL_KNEE | -2.7209 | -2.7209 | -1.500 | -2.723 … -0.602 |
| RR_ABAD | -0.4899 | -0.4887 | +0.000 | -0.4887 … 0.4887 |
| RR_HIP | +1.0987 | +1.0987 | +0.800 | -1.1519 … 2.967 |
| RR_KNEE | -2.7201 | -2.7201 | -1.500 | -2.723 … -0.602 |
| RL_ABAD | +0.4779 | +0.4779 | +0.000 | -0.4887 … 0.4887 |
| RL_HIP | +1.0983 | +1.0983 | +0.800 | -1.1519 … 2.967 |
| RL_KNEE | -2.7175 | -2.7175 | -1.500 | -2.723 … -0.602 |

Three recorded hip abduction angles fell just outside the model range. Those three values were moved to the nearest limit. The largest adjustment was 0.005953 rad, about 0.34°. This is a reset approximation. No encoder offsets were estimated.

[All 12 joint readings and limits](joints.csv)

<a id="en-force"></a>

### A commanded angle is only a request

1. **Observe**  Read velocity, gravity direction, commands and joint information.
2. **Act**  A 45-input actor emits 12 action values.
3. **Drive**  The explicit motor model converts target errors into torque.
4. **Integrate**  PhysX computes motion and contacts before the next decision.

At the ordinary 5 ms physics step, four integrations fit into one 20 ms decision. The 2.5 ms sensitivity tests use eight. Native joint drives have zero gains so that the explicit model supplies the torque. No artificial command delay is added. Low-level device latency was never measured in these trials.

$$
\tau_{\rm req}=20\,(q^\star-q)-0.5\,\dot q
$$

For a stationary target, q is the measured angle, q★ the target and the dotted q the joint rate. A 0.10 rad error at zero speed requests 2 N·m. Motion in the requested direction reduces that request through damping. The motor can clip the result.

| Layer | Settings | What to check |
| --- | --- | --- |
| URDF and PhysX | 48 N·m · 28 rad/s | Solver limits from the supplied joint description. Measured peaks can exceed them during contact. |
| Explicit motor | 33.5 N·m · 21 rad/s | Peak torque and no-load reference for the torque–speed model. |
| Learning | 45 / 235 / 12 | Policy inputs, training critic inputs and action count. The base networks use 512, 256 and 128 hidden units with ELU. |

> **Why the reports show two speed checks**
> 28 rad/s is a solver setting. The restart study also asks how many successful runs stayed below the stricter 21 rad/s reference. A momentary contact-driven peak and a sustained motor command are different measurements.

<a id="en-stairs"></a>

### Which stairs did each controller see?

####

The 4 m approach ends at x = 0. The fourteenth riser is at x = 4.095 m. A 1.75 m landing connects to the upper flight, whose final tread ends at x = 10.255 m. A 0.95 m rail sits outside the 1.55 m clear path. There is no upper-floor slab.

####

<img width="470" src="switchback.jpg" alt="D1 on the landing during route 188. The near wall is hidden for visibility.">
D1 on the landing during route 188. The near wall is hidden for visibility.

Two parallel flights share a 1.75 × 3.164 m landing. A 64 mm central divider supports the rails. D1 must turn 180° around the rail end before the second climb. The model can be mirrored for left and right turns.

A riser is the vertical face. A tread is the horizontal surface a foot can land on. Fourteen rises of 0.15 m give 2.10 m of elevation. The first and last riser faces are separated by thirteen tread intervals of 0.315 m. The top tread blends into the landing.

The photographed stone informs the visual material. In the straight model, the initial coefficients of static and dynamic friction are 0.80 and 0.65 with zero restitution. The landing layout, rail dimensions and surface coefficients are modeling choices. A texture cannot establish the grip of a real floor.

<a id="en-papers"></a>

### What to read and what to compare

#### Where the training throughput comes from

[Isaac Gym: High Performance GPU-Based Physics Simulation For Robot Learning](https://arxiv.org/abs/2108.10470) · Makoviychuk et al. · 2021

Isaac Gym passes physics buffers to the learning code on the GPU. Cutting repeated transfers between the CPU and GPU makes large batches practical. This helps explain how contact-rich simulations can run in parallel. D1 used the later Isaac Lab stack.

#### How a simulator becomes a learning environment

[Isaac Lab: A GPU-Accelerated Simulation Framework for Multi-Modal Robot Learning](https://arxiv.org/abs/2511.04831) · Mittal et al. · 2025

Isaac Lab combines GPU physics, rendering and modular task definitions. The framework lets researchers change the task while sharing a simulated robot. The switchback and straight courses illustrate how environment definitions change without replacing the robot.

#### Which stances can the motors actually hold?

[Feasible Region: an Actuation-Aware Extension of the Support Region](https://arxiv.org/abs/1903.07999) · Orsolino et al. · 2019

A projected center of mass can sit inside a support polygon even when the required joint torques are infeasible. The paper adds actuation constraints to the support region. When a foot lifts, the force demand on the others changes. Joint limits therefore matter even at zero speed.

#### When a map can be misleading

[Learning robust perceptive locomotion for quadrupedal robots in the wild](https://arxiv.org/abs/2201.08117) · Miki et al. · 2022

The controller combines information about terrain with body sensing. It learns how to make use of terrain information even when the observations are degraded. The current restart controller has access to the known stair dimensions. A camera-only test would ask a harder perception question.

These are reading recommendations. Each link opens the original publication, preprint or author page. All D1 scores come from this project’s simulations.

<a id="en-evidence"></a>

### Where these settings come from

The source robot description is the supplied EDU URDF. Its effort and velocity attributes set the solver limits. Gains and the torque–speed assumptions come from the training configuration. The original mesh package lacks a completed license declaration, so this copy keeps the renders, dimensions and model fingerprint.

<details>
<summary>Model fingerprint</summary>

`edu_description/urdf/edu.urdf`

SHA-256 · `c7d5ad671cda322bcb5c949ae6c11acbb937eb2113a5feaa62b025c1e383e2c4`

Robot Lab · `26acb225aad129e222da7a34ba11f39e29b73e39`

</details>

[Straight stair generator](../standup/stair/stair_assets.py) · [Switchback geometry](../branch/shared/landing.py) · [Rail and surfaces](../branch/shared/stone.py)

Simulation evidence only. Hardware qualification remains open. · [Top](#start)

---

<!-- lang: zh-CN -->

<a id="zh"></a>

## D1 怎样迈上一级台阶

[首页](../README.md#zh) · [起身与接近楼梯](../standup/README.md#zh) · [登阶与停稳](../climb/README.md#zh) · [五个分支](../branch/README.md#zh)

跨过一级台阶，抬起的脚要越过边缘，留在地上的几条腿还得托住机身。把 D1 的关节活动范围、腿长和电机力矩放到同一张图里，就能看清两种楼梯各自难在哪一步。

| 空载质量 | 主动关节 | 台阶高度 | 踏面深度 |
| --- | --- | --- | --- |
| 15.186 kg | 12 | 15 cm | 31.5 cm |

[机身和四肢](#zh-anatomy) · [逐关节查看](#zh-joint) · [电机和求解器](#zh-force) · [楼梯布局](#zh-stairs) · [延伸阅读](#zh-papers) · [数据与代码](#zh-evidence)

<a id="zh-anatomy"></a>

### 15 厘米的台阶，对 D1 有多高？

D1 空载约 15.19 千克。站稳后，机身基坐标系原点离地约 33 厘米。上一级台阶，脚就要抬高 15 厘米，相当于这个高度的约 45%。抬脚时膝盖要避开竖直的踢面，其余几条腿还得撑住身体。这个比例只用来说明尺度，无法推算最大越障高度。

<img width="470" src="passive.jpg" alt="按记录还原的趴卧初态。橙色标出右前脚。">
按记录还原的趴卧初态。橙色标出右前脚。

<img width="470" src="standing.jpg" alt="标称站姿。两图均用 D1 EDU 原始网格渲染。">
标称站姿。两图均用 D1 EDU 原始网格渲染。

| 高度 | 测量或设定时刻 | 含义 |
| --- | --- | --- |
| 0.05297 m | 趴卧初始化 | 取所提供记录中的最低读数作为仿真初值。该读数的参考坐标系尚未实测确认。 |
| 0.350 m | 站姿初始化 | 刚把模型放入场景时的基点高度，关节和接触尚未稳定。 |
| 0.3303–0.3307 m | 确认站稳时 | “起身与接近楼梯”中的准备策略训练两万次后，十次试验测得的基点离地高度。 |

> **高度量到哪里**
> 在平地上，从地面竖直量到机身内部 BASE_LINK 的原点。腹部离地间隙、质心高度和背部高度是另外三个量。若看世界坐标系下的高度曲线，还要算上已经爬过的楼梯。

<a id="zh-joint"></a>

### 四条腿、十二个动作

URDF 是机器人的结构说明文件，记录了 17 个刚性连杆、12 个转动关节和 4 个固定关节。每条腿有三个主动自由度，分别控制腿向侧方张合、髋部前后摆动和膝部屈伸。脚与小腿之间为固定连接。

| 关节 | 记录值 | 复位值 | 站姿目标 | 范围（弧度） |
| --- | --- | --- | --- | --- |
| FR_ABAD | -0.4907 | -0.4887 | +0.000 | -0.4887 … 0.4887 |
| FR_HIP | +1.0968 | +1.0968 | +0.800 | -1.1519 … 2.967 |
| FR_KNEE | -2.7194 | -2.7194 | -1.500 | -2.723 … -0.602 |
| FL_ABAD | +0.4947 | +0.4887 | +0.000 | -0.4887 … 0.4887 |
| FL_HIP | +1.0869 | +1.0869 | +0.800 | -1.1519 … 2.967 |
| FL_KNEE | -2.7209 | -2.7209 | -1.500 | -2.723 … -0.602 |
| RR_ABAD | -0.4899 | -0.4887 | +0.000 | -0.4887 … 0.4887 |
| RR_HIP | +1.0987 | +1.0987 | +0.800 | -1.1519 … 2.967 |
| RR_KNEE | -2.7201 | -2.7201 | -1.500 | -2.723 … -0.602 |
| RL_ABAD | +0.4779 | +0.4779 | +0.000 | -0.4887 … 0.4887 |
| RL_HIP | +1.0983 | +1.0983 | +0.800 | -1.1519 … 2.967 |
| RL_KNEE | -2.7175 | -2.7175 | -1.500 | -2.723 … -0.602 |

右前、左前和右后腿的髋外展角略超模型范围，初始化时分别取最近的关节限位。最大修正约 0.005953 弧度，即 0.34°。这里只修正仿真初态，未据此标定编码器零点。

[12 个关节读数与限位](joints.csv)

<a id="zh-force"></a>

### 给出目标角，电机就一定能做到吗？

1. **读取状态**  读取速度、重力方向、行走指令和关节状态。
2. **计算动作**  策略网络接收 45 个输入，输出 12 个动作值。
3. **电机出力**  显式电机模型根据角度和速度误差请求力矩。
4. **推进仿真**  PhysX 计算身体运动和足底接触。

策略每 20 毫秒输出一次动作。物理步长为 5 毫秒时，每次决策之间算 4 步，改用 2.5 毫秒复测时则算 8 步。原生关节驱动增益清零，由显式电机模型负责出力。仿真未额外加入指令延迟，真实底层延迟仍未知。

$$
\tau_{\rm req}=20\,(q^\star-q)-0.5\,\dot q
$$

下式假定目标角不变。q 是实际角度，q★ 是目标角，带点的 q 表示角速度。若关节静止，角度差为 0.10 弧度，请求力矩就是 2 牛·米。关节向目标转动后，阻尼项会减小力矩请求，随后电机模型还会限幅。

| 层级 | 设定 | 怎么看 |
| --- | --- | --- |
| URDF 与 PhysX | 48 N·m · 28 rad/s | 原始关节描述给出的求解器限值。碰撞过程中，瞬时读数仍可能越界。 |
| 显式电机 | 33.5 N·m · 21 rad/s | 力矩与转速模型采用的峰值力矩和空载转速参考值。 |
| 策略学习 | 45 / 235 / 12 | 依次为策略输入、训练时价值网络输入和动作维数。基础网络三层隐层宽度为 512、256、128，采用 ELU 激活。 |

> **为何报告里有两种关节速度检查**
> 28 弧度/秒是求解器设定。再起步研究还按更严的 21 弧度/秒参考值重算成功次数。外力碰撞造成的瞬时转速与电机持续主动驱动的转速要分开看。

<a id="zh-stairs"></a>

### 每个控制器走的是哪座楼梯？

####

下平台长 4 米，首级踢面在 x = 0 处。第 14 级踢面位于 x = 4.095 米，之后通过 1.75 米长的中间平台接上第二段楼梯。最后一级踏面止于 x = 10.255 米，上端未加楼板。左侧扶手高 0.95 米，位于 1.55 米净宽以外。

####

<img width="470" src="switchback.jpg" alt="第 188 号样本中的 D1 正在平台转向。近侧墙体在画面中隐藏，方便观察。">
第 188 号样本中的 D1 正在平台转向。近侧墙体在画面中隐藏，方便观察。

两个梯段平行布置，共用 1.75 × 3.164 米的中间平台。扶手固定在两个梯段之间 64 毫米宽的中央分隔带上。D1 要绕过扶手端头转身 180°，才能继续上楼。镜像布置可分别测试左转和右转。

踢面是竖直的，踏面才是脚踩的地方。每个梯段有 14 个踢面，总高度为 14 × 0.15 = 2.10 米。从第一个踢面量到第十四个踢面，中间只有 13 个间距，所以水平距离是 13 × 0.315 = 4.095 米。末级踏面与平台相接。

石材纹理由现场照片提供。直跑模型初始静、动摩擦系数分别为 0.80 和 0.65，恢复系数为零。平台布局、扶手尺寸和摩擦系数属于建模假设。地面看上去像石材，不能据此确定实地抓地力。

<a id="zh-papers"></a>

### 相关论文解决了什么

#### 训练吞吐量从哪里来

[Isaac Gym: High Performance GPU-Based Physics Simulation For Robot Learning](https://arxiv.org/abs/2108.10470) · Makoviychuk 等 · 2021

Isaac Gym 让物理引擎和学习程序直接在显存中交换数据，减少反复搬运的开销，因此能同时推进更多仿真环境。 可用来理解大量接触计算为何可以并行。D1 实际使用的是后续的 Isaac Lab 环境。

#### 怎样把物理仿真接入训练循环

[Isaac Lab: A GPU-Accelerated Simulation Framework for Multi-Modal Robot Learning](https://arxiv.org/abs/2511.04831) · Mittal 等 · 2025

Isaac Lab 把 GPU 物理仿真、渲染和任务定义接在一起。机器人模型可以复用，奖励、初态和成功判据则可分别设置。 本项目在同一台 D1 上切换直跑和折返楼梯，正好展示了环境与机器人模型分开配置的好处。

#### 电机能撑住哪些姿态

[Feasible Region: an Actuation-Aware Extension of the Support Region](https://arxiv.org/abs/1903.07999) · Orsolino 等 · 2019

质心投影落在支撑多边形内，关节仍可能出不了足够的力。论文把力矩约束也算进去，缩小了真正能维持的支撑范围。 抬起一只脚，另外几条腿就得重新分担重量。即使机器人停住不动，也要检查关节能否提供所需力矩。

#### 地形感知也会出错

[Learning robust perceptive locomotion for quadrupedal robots in the wild](https://arxiv.org/abs/2201.08117) · Miki 等 · 2022

控制器把地形观测与机身感知结合起来，在地形读数缺失或失真时，仍能借助机身反馈调整动作。 再起步控制器已经知道楼梯尺寸。若换成相机现场测量，还得单独检验感知误差带来的影响。

链接指向原文、预印本或作者项目页。文中的 D1 成绩均来自本项目仿真。

<a id="zh-evidence"></a>

### 参数从哪里来

求解器限值取自所提供的 EDU 机器人描述文件。控制增益和电机力矩与转速的关系由训练配置给出。原网格包未明确许可条款，展示包仅保留渲染图、尺寸和文件指纹。

<details>
<summary>机器人描述文件指纹</summary>

`edu_description/urdf/edu.urdf`

SHA-256 · `c7d5ad671cda322bcb5c949ae6c11acbb937eb2113a5feaa62b025c1e383e2c4`

Robot Lab · `26acb225aad129e222da7a34ba11f39e29b73e39`

</details>

[直跑楼梯生成程序](../standup/stair/stair_assets.py) · [折返楼梯几何](../branch/shared/landing.py) · [扶手和表面材料](../branch/shared/stone.py)

以上均为仿真证据，实机验证尚未完成。 · [返回顶部](#start)
