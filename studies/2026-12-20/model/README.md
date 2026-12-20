<a id="start"></a>

# D1 EDU · Model and staircase

[English](#en) · [中文](#zh) · [Interactive HTML / 交互报告](index.html)

Download the folder and open `index.html` locally for the interactive version. GitHub displays the HTML source.
下载完整目录，在本地打开 `index.html` 即可使用交互版。GitHub 网页直接显示下方图文。

<a id="en"></a>

## D1 robot model and stair geometry

[Home](../README.md#en) · [Stand & Approach](../standup/README.md#en) · [Climb & Stop](../climb/README.md#en) · [Studies](../branch/README.md#en)

**Abstract**  We modelled a 15.19 kg quadruped on stairs with a 15 cm rise. Each step lifts the next foothold by about 45% of the standing body reference height. We relate this geometry to the initial pose, the twelve joint drives and the contact measurements used to score a climb.

<img src="standing.jpg" alt="EDU · nominal stance" width="570">

| Unloaded mass | Actuated joints | Rise | Tread depth |
| --- | --- | --- | --- |
| 15.186 kg | 12 | 15 cm | 31.5 cm |

[01 Body and posture](#en-anatomy) · [02 Stair layouts](#en-stairs) · [03 Joints](#en-joint) · [04 Drive model](#en-force) · [05 Discussion](#en-discussion) · [06 Limitations](#en-limitations) · [07 Conclusion](#en-conclusion) · [08 Data and code](#en-evidence) · [09 References](#en-comparison)

<a id="en-anatomy"></a>

### 01 Body dimensions and reference posture

A quadruped climbing from a level floor must raise a foot above the vertical face of the next step while the other legs support the body. Our model represents an unloaded Agibot D1 EDU. To compare the robot with the staircase we measured the height of a point fixed inside its torso, the origin of BASE_LINK.

<img width="470" src="passive.jpg" alt="Recorded belly-down reset. Orange marks the right front foot.">
Recorded belly-down reset. Orange marks the right front foot.

<img width="470" src="standing.jpg" alt="Nominal joint configuration. Both views are renders of the supplied EDU meshes.">
Nominal joint configuration. Both views are renders of the supplied EDU meshes.

| Height | Reference | Interpretation |
| --- | --- | --- |
| 0.05297 m | Belly-down reset | Minimum of the supplied high-level record used as a simulation input. Its frame was unverified. |
| 0.350 m | Upright reset | Initial placement before the joints and contacts settle. |
| 0.3303–0.3307 m | Measured stand | Simulated base height across ten Stand & Approach trials after 20,000 updates. |

On flat ground that point sits about 33 cm above the floor once D1 has settled. On an upper flight the world coordinate also includes the elevation already gained. We use the distance above the local support surface to compare poses across floors.

<a id="en-stairs"></a>

### 02 Stair geometry and surface contact

The first-flight tests use a straight approach. In the two-flight experiment D1 has to stop, turn on the landing and enter the return flight. Both layouts use the same step dimensions.

A riser is the vertical face. A tread is the horizontal surface a foot can land on. Fourteen rises of 0.15 m give 2.10 m of elevation. The first and last riser faces are separated by thirteen tread intervals of 0.315 m. The top tread blends into the landing.

The 4 m approach ends at x = 0. The fourteenth riser is at x = 4.095 m. A 1.75 m landing connects to the upper flight, whose final tread ends at x = 10.255 m. A 0.95 m rail sits outside the 1.55 m clear path. There is no upper-floor slab.

<img width="470" src="switchback.jpg" alt="D1 on the landing during route 188. The near wall is hidden for visibility.">
D1 on the landing during route 188. The near wall is hidden for visibility.

Two parallel flights share a 1.75 × 3.164 m landing. A 64 mm central divider supports the rails. D1 must turn 180° around the rail end before the second climb. The model can be mirrored for left and right turns.

We set the straight course’s initial static and dynamic friction coefficients to 0.80 and 0.65, with zero restitution. The rail lies outside the 1.55 m walking corridor. On the switchback, the rail end determines where D1 can begin the turn.

<a id="en-joint"></a>

### 03 Joint layout and initial conditions

The robot description file (URDF) contains 17 rigid links, 12 actuated joints and four fixed joints. On each leg the first joint moves the leg sideways, the hip swings it fore and aft, and the knee folds the lower leg. The foot is rigidly attached to the lower leg.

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

Three hip abduction angles in the recorded starting pose lay just outside the model limits. We projected them onto the nearest allowed values. The largest adjustment was 0.005953 rad, or about 0.34°.

[All 12 joint readings and limits](joints.csv)

<a id="en-force"></a>

### 04 From joint targets to motor torque

At each 20 ms control interval, a neural network reads 45 values describing motion, orientation, commands and joint state, then proposes 12 actions. The motor model calculates the torque needed to approach those joint targets.

1. **Observe**  Read velocity, gravity direction, commands and joint information.
2. **Act**  A 45-input actor emits 12 action values.
3. **Drive**  The explicit motor model converts target errors into torque.
4. **Integrate**  PhysX computes motion and contacts before the next decision.

The standard simulation uses four 5 ms physics steps per control interval. At 2.5 ms the solver runs eight times per interval. We set the built-in joint gains to zero and used the explicit motor model for torque.

$$
\tau_{\rm req}=20\,(q^\star-q)-0.5\,\dot q
$$

For a stationary target, q is the measured angle, q★ the target and the dotted q the joint rate. A 0.10 rad error at zero speed requests 2 N·m. Motion in the requested direction reduces that request through damping. The motor can clip the result.

| Layer | Settings | Interpretation |
| --- | --- | --- |
| URDF and PhysX | 48 N·m · 28 rad/s | Solver limits from the supplied joint description. Measured peaks can exceed them during contact. |
| Explicit motor | 33.5 N·m · 21 rad/s | Peak torque and no-load reference for the torque–speed model. |
| Learning | 45 / 235 / 12 | Policy inputs, training critic inputs and action count. The base networks use 512, 256 and 128 hidden units with ELU. |

<a id="en-discussion"></a>

### 05 Discussion

For D1, the 15 cm rise is large relative to standing height. Timing matters because a leg has to unload, clear the edge and carry weight again within the same stride. The 28 rad/s solver setting and the motor model’s 21 rad/s reference serve different roles in the subsequent motion checks.

<a id="en-limitations"></a>

### 06 Limitations

The initial pose uses an approximate coordinate frame and three adjusted joint angles. The contact coefficients and motor curves are simulation parameters. Encoder offsets, actuator latency and the grip of a physical stair surface were not measured. Determining the maximum climbable rise would require a controlled sweep over step heights.

<a id="en-conclusion"></a>

### 07 Conclusion

These two layouts and the shared drive model define the baseline for evaluating foot placement, body contact and motor demand throughout the stair studies.

<a id="en-evidence"></a>

### 08 Data and code

The source robot description is the supplied EDU URDF. Its effort and velocity attributes set the solver limits. Gains and the torque–speed assumptions come from the training configuration. The original mesh package lacks a completed license declaration, so this copy keeps the renders, dimensions and model fingerprint.

<details>
<summary>Model fingerprint</summary>

`edu_description/urdf/edu.urdf`

SHA-256 · `c7d5ad671cda322bcb5c949ae6c11acbb937eb2113a5feaa62b025c1e383e2c4`

Robot Lab · `26acb225aad129e222da7a34ba11f39e29b73e39`

</details>

[Straight stair generator](../standup/stair/stair_assets.py) · [Switchback geometry](../branch/shared/landing.py) · [Rail and surfaces](../branch/shared/stone.py)

<a id="en-comparison"></a>

### 09 Related work and references

#### 9.1 Published experiments

The following studies report results for their own robots and test conditions. Each citation links to the source.

- [Ye et al. · Figs. 16–17](https://linqi-ye.github.io/docs/2021Optimized%20Static%20Gait%20for%20Quadruped%20Robots%20Walking%20on%20Stairs.pdf#page=6) · **10 steps at 20 × 26 cm**  The simulated quadruped completed a symmetric staircase. A separate test used three narrow steps, each 18 cm high and 5 cm deep. Neither geometry describes a long flight of narrow steps.
- [TAMOLS · §VII-C](https://arxiv.org/pdf/2206.14049#page=13) · **20 treads at 17 × 29 cm**  ANYmal climbed a laboratory staircase at an average 0.37 m/s. The authors also rescaled simulated steps between robot versions to account for different leg lengths.
- [QLIMB · Fig. 1 and §IV-D](https://arxiv.org/html/2612.04860v1) · **Continuous 25 × 25 cm stairs**  The robot carried an arm up steep stairs. The paper separately shows a 43 cm curb. Clearing one curb provides different evidence from repeating the maneuver on successive treads.

<a id="en-papers"></a>

#### 9.2 Methods and further reading

#### Throughput in GPU simulation

[Isaac Gym: High Performance GPU-Based Physics Simulation For Robot Learning](https://arxiv.org/abs/2108.10470) · Makoviychuk et al. · 2021

Isaac Gym passes physics buffers to the learning code on the GPU. Cutting repeated transfers between the CPU and GPU makes large batches practical. This helps explain how contact-rich simulations can run in parallel. D1 used the later Isaac Lab stack.

#### Physics in the training loop

[Isaac Lab: A GPU-Accelerated Simulation Framework for Multi-Modal Robot Learning](https://arxiv.org/abs/2511.04831) · Mittal et al. · 2025

Isaac Lab combines GPU physics, rendering and modular task definitions. The framework lets researchers change the task while sharing a simulated robot. The switchback and straight courses illustrate how environment definitions change without replacing the robot.

#### Motor limits on feasible stances

[Feasible Region: an Actuation-Aware Extension of the Support Region](https://arxiv.org/abs/1903.07999) · Orsolino et al. · 2019

A projected center of mass can sit inside a support polygon even when the required joint torques are infeasible. The paper adds actuation constraints to the support region. When a foot lifts, the force demand on the others changes. Joint limits therefore matter even at zero speed.

#### Errors in terrain perception

[Learning robust perceptive locomotion for quadrupedal robots in the wild](https://arxiv.org/abs/2201.08117) · Miki et al. · 2022

The controller combines information about terrain with body sensing. It learns how to make use of terrain information even when the observations are degraded. The current restart controller has access to the known stair dimensions. A camera-only test would ask a harder perception question.

[Back to top](#start)

---

<!-- lang: zh-CN -->

<a id="zh"></a>

## D1 机器人模型与楼梯几何

[首页](../README.md#zh) · [起身与接近楼梯](../standup/README.md#zh) · [登阶与停稳](../climb/README.md#zh) · [五组实验](../branch/README.md#zh)

**摘要**  我们为一台质量约 15.19 公斤的四足机器人建立仿真模型。楼梯每级高 15 厘米，约为站立时机身参考点离地高度的 45%。本节从初始姿态、12 个关节的驱动方式和足部接触三个方面，说明模型如何描述一次登阶。

| 空载质量 | 主动关节 | 台阶高度 | 踏面深度 |
| --- | --- | --- | --- |
| 15.186 kg | 12 | 15 cm | 31.5 cm |

[01 机身姿态](#zh-anatomy) · [02 楼梯布局](#zh-stairs) · [03 关节初态](#zh-joint) · [04 驱动模型](#zh-force) · [05 讨论](#zh-discussion) · [06 局限性](#zh-limitations) · [07 结论](#zh-conclusion) · [08 数据与代码](#zh-evidence) · [09 参考文献](#zh-comparison)

<a id="zh-anatomy"></a>

### 01 机身尺寸与参考姿态

四足机器人从平地迈上第一级台阶时，摆动脚要越过台阶的立面，其余几条腿则要支撑机身。这里采用空载的 Agibot D1 EDU 模型。为了把台阶高度和机器人自身尺寸放在同一尺度上，我们选取机身内部的固定参考点，即 BASE_LINK 坐标系的原点。

<img width="470" src="passive.jpg" alt="按记录还原的趴卧初态。橙色标出右前脚。">
按记录还原的趴卧初态。橙色标出右前脚。

<img width="470" src="standing.jpg" alt="标称站姿。两图均用 D1 EDU 原始网格渲染。">
标称站姿。两图均用 D1 EDU 原始网格渲染。

| 高度 | 测量或设定时刻 | 含义 |
| --- | --- | --- |
| 0.05297 m | 趴卧初始化 | 取所提供记录中的最低读数作为仿真初值。该读数的参考坐标系尚未实测确认。 |
| 0.350 m | 站姿初始化 | 刚把模型放入场景时的基点高度，关节和接触尚未稳定。 |
| 0.3303–0.3307 m | 确认站稳时 | “起身与接近楼梯”中的准备策略训练两万次后，十次试验测得的基点离地高度。 |

在平地站稳后，这个参考点距地面约 33 厘米。到了第二段楼梯，世界坐标中的高度还包含已经爬过的高差。比较不同楼层的站姿时，我们取参考点相对脚下支撑面的高度。

<a id="zh-stairs"></a>

### 02 楼梯布局与接触参数

单段登阶测试从直线助走开始。两段折返实验还要求 D1 停步，在平台上转身，再进入反向的第二段楼梯。两种布局的单级尺寸相同。

踢面是竖直的，踏面才是脚踩的地方。每个梯段有 14 个踢面，总高度为 14 × 0.15 = 2.10 米。从第一个踢面量到第十四个踢面，中间只有 13 个间距，所以水平距离是 13 × 0.315 = 4.095 米。末级踏面与平台相接。

下平台长 4 米，首级踢面在 x = 0 处。第 14 级踢面位于 x = 4.095 米，之后通过 1.75 米长的中间平台接上第二段楼梯。最后一级踏面止于 x = 10.255 米，上端未加楼板。左侧扶手高 0.95 米，位于 1.55 米净宽以外。

<img width="470" src="switchback.jpg" alt="第 188 号样本中的 D1 正在平台转向。近侧墙体在画面中隐藏，方便观察。">
第 188 号样本中的 D1 正在平台转向。近侧墙体在画面中隐藏，方便观察。

两个梯段平行布置，共用 1.75 × 3.164 米的中间平台。扶手固定在两个梯段之间 64 毫米宽的中央分隔带上。D1 要绕过扶手端头转身 180°，才能继续上楼。镜像布置可分别测试左转和右转。

直梯的初始静摩擦系数为 0.80，动摩擦系数为 0.65，恢复系数为零。护栏位于 1.55 米宽的通道之外。换成折返梯后，护栏末端的位置决定了 D1 从哪里开始转身。

<a id="zh-joint"></a>

### 03 关节布局与初态设置

机器人描述文件（URDF）包含 17 个刚体、12 个驱动关节和 4 个固定关节。每条腿的第一个关节控制侧向摆动，髋关节带动腿前后摆动，膝关节控制小腿屈伸。足端与小腿刚性连接。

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

记录的初始姿态中，有三个髋外展角略超出模型限位。我们把它们调整到最近的允许值，最大改动为 0.005953 弧度，约合 0.34°。

[12 个关节读数与限位](joints.csv)

<a id="zh-force"></a>

### 04 从关节目标角到电机力矩

每隔 20 毫秒，神经网络读取反映运动、姿态、指令和关节状态的 45 个数，输出 12 个动作。电机模型再根据对应的关节目标角计算所需力矩。

1. **读取状态**  读取速度、重力方向、行走指令和关节状态。
2. **计算动作**  策略网络接收 45 个输入，输出 12 个动作值。
3. **电机出力**  显式电机模型根据角度和速度误差请求力矩。
4. **推进仿真**  PhysX 计算身体运动和足底接触。

常规仿真在每个控制周期内执行四次 5 毫秒的物理积分。将物理步长减到 2.5 毫秒后，每个控制周期执行八次积分。我们将内置关节增益设为零，统一由显式电机模型计算力矩。

$$
\tau_{\rm req}=20\,(q^\star-q)-0.5\,\dot q
$$

下式假定目标角不变。q 是实际角度，q★ 是目标角，带点的 q 表示角速度。若关节静止，角度差为 0.10 弧度，请求力矩就是 2 牛·米。关节向目标转动后，阻尼项会减小力矩请求，随后电机模型还会限幅。

| 层级 | 设定 | 参数含义 |
| --- | --- | --- |
| URDF 与 PhysX | 48 N·m · 28 rad/s | 原始关节描述给出的求解器限值。碰撞过程中，瞬时读数仍可能越界。 |
| 显式电机 | 33.5 N·m · 21 rad/s | 力矩与转速模型采用的峰值力矩和空载转速参考值。 |
| 策略学习 | 45 / 235 / 12 | 依次为策略输入、训练时价值网络输入和动作维数。基础网络三层隐层宽度为 512、256、128，采用 ELU 激活。 |

<a id="zh-discussion"></a>

### 05 讨论

相对 D1 站立时的机身高度，15 厘米的高差相当可观。一条腿要在同一步内完成卸力、越过棱边和重新承重，因而落脚时机十分关键。后续实验分别按求解器的 28 弧度/秒设置和电机模型的 21 弧度/秒参考值检查关节速度。

<a id="zh-limitations"></a>

### 06 局限性

初始姿态的参考坐标系仍有不确定性，三个关节角也经过限位修正。摩擦系数和电机曲线取自仿真设置，尚未实测编码器偏移、执行器延迟和真实楼梯的摩擦特性。若要确定可跨越的最大高度，还需在相同条件下逐级改变台阶高度。

<a id="zh-conclusion"></a>

### 07 结论

后续实验沿用这两种楼梯布局和同一套驱动模型，据此比较落脚位置、机身接触与电机负荷。

<a id="zh-evidence"></a>

### 08 数据与代码

求解器限值取自所提供的 EDU 机器人描述文件。控制增益和电机力矩与转速的关系由训练配置给出。原网格包未明确许可条款，展示包仅保留渲染图、尺寸和文件指纹。

<details>
<summary>机器人描述文件指纹</summary>

`edu_description/urdf/edu.urdf`

SHA-256 · `c7d5ad671cda322bcb5c949ae6c11acbb937eb2113a5feaa62b025c1e383e2c4`

Robot Lab · `26acb225aad129e222da7a34ba11f39e29b73e39`

</details>

[直跑楼梯生成程序](../standup/stair/stair_assets.py) · [折返楼梯几何](../branch/shared/landing.py) · [扶手和表面材料](../branch/shared/stone.py)

<a id="zh-comparison"></a>

### 09 相关研究与参考文献

#### 9.1 文献中的实验

以下结果按各篇文献所用的机器人和实验条件列出，点击引文可查看原文。

- [Ye 等 · 图 16、17](https://linqi-ye.github.io/docs/2021Optimized%20Static%20Gait%20for%20Quadruped%20Robots%20Walking%20on%20Stairs.pdf#page=6) · **10 级，每级高 20、深 26 厘米**  四足模型走完了上、下对称的楼梯。另一组仿真走的是三级窄台阶，每级高 18 厘米、深 5 厘米。窄梯试验只有三级，无法据此推断连续长梯的表现。
- [TAMOLS · 实机楼梯试验](https://arxiv.org/pdf/2206.14049#page=13) · **20 级，每级高 17、深 29 厘米**  ANYmal 在实验楼实梯上平均走到 0.37 米/秒。比较不同版本的机器人时，研究者还根据腿长调整了仿真台阶的尺寸。
- [QLIMB · 图 1、第四节 D](https://arxiv.org/html/2612.04860v1) · **连续台阶，每级高、深均为 25 厘米**  带机械臂的 Go2 能走连续陡梯。文中还展示了跨上 43 厘米高的单个路缘。单次越障与连续登阶对后脚落点的要求不同。

<a id="zh-papers"></a>

#### 9.2 方法与延伸阅读

#### GPU 仿真吞吐量

[Isaac Gym: High Performance GPU-Based Physics Simulation For Robot Learning](https://arxiv.org/abs/2108.10470) · Makoviychuk 等 · 2021

Isaac Gym 让物理引擎和学习程序直接在显存中交换数据，减少反复搬运的开销，因此能同时推进更多仿真环境。 可用来理解大量接触计算为何可以并行。D1 实际使用的是后续的 Isaac Lab 环境。

#### 训练循环中的物理仿真

[Isaac Lab: A GPU-Accelerated Simulation Framework for Multi-Modal Robot Learning](https://arxiv.org/abs/2511.04831) · Mittal 等 · 2025

Isaac Lab 把 GPU 物理仿真、渲染和任务定义接在一起。机器人模型可以复用，奖励、初态和成功判据则可分别设置。 本项目在同一台 D1 上切换直跑和折返楼梯，正好展示了环境与机器人模型分开配置的好处。

#### 电机约束下的可行站姿

[Feasible Region: an Actuation-Aware Extension of the Support Region](https://arxiv.org/abs/1903.07999) · Orsolino 等 · 2019

质心投影落在支撑多边形内，关节仍可能出不了足够的力。论文把力矩约束也算进去，缩小了真正能维持的支撑范围。 抬起一只脚，另外几条腿就得重新分担重量。即使机器人停住不动，也要检查关节能否提供所需力矩。

#### 地形感知误差

[Learning robust perceptive locomotion for quadrupedal robots in the wild](https://arxiv.org/abs/2201.08117) · Miki 等 · 2022

控制器把地形观测与机身感知结合起来，在地形读数缺失或失真时，仍能借助机身反馈调整动作。 再起步控制器已经知道楼梯尺寸。若换成相机现场测量，还得单独检验感知误差带来的影响。

[返回页首](#start)
