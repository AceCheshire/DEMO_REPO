# Replaying a stair-climbing policy in ROS 2

**Abstract** We connected two controllers trained in simulation to the Agibot D1 stair mission in ROS 2. In offline replay, the software turns recorded measurements into 45 inputs for each controller and publishes twelve joint targets for inspection. All 43 checks across six software packages passed with hardware output disabled.

| Inputs per actor | Joint outputs | Offline checks passed | Packages tested |
| --- | --- | --- | --- |
| 45 | 12 | 43/43 | 6 |

## The stair approach and handoff

Consider a quadruped that starts on the floor, walks toward a staircase and changes its gait at the first step. A policy is a learned function that maps the current measurements and a motion request to a set of actions. The ROS 2 mission program chooses which policy supplies the next set of joint targets.

The preparation policy, `stair_prep`, handles rising, approaching the flight and standing on the landing. The ascent policy, `stair`, takes over for climbing and braking. Each policy has its own ONNX file and JSON description. The loader checks joint order, default angles, action scales, limits and gains before it can carry targets across a switch.

| Stage | Policy | Evidence used to move on |
| --- | --- | --- |
| Rise from the recorded pose | Preparation | Vertical rise under a zero movement command |
| Approach and align | Preparation | A consistent entrance fit on the surveyed flight |
| Climb and brake | Ascent | Landing texture, height gain, travel and rear clearance |
| Hold and transfer | Preparation | A settled pose and the next surveyed segment |

Setting the velocity request to zero still allows the preparation actor to move the joints. That distinction matters at startup. The body must leave the floor before the coordinator can fix the origin of the walking route.

## From measurements to joint targets

Replay reads five streams. Camera images and odometry describe the scene and pose. An inertial measurement unit (IMU) records body rotation, joint sensors provide positions and velocities, and battery readings inform the health check. The program verifies timestamps and coordinate frames, converts the estimated state to body coordinates and pairs each image with a preceding pose.

The camera and battery inform mission decisions. The policy network, also called the actor, receives the six groups below. Both v9 policies use this 45-value layout, with indexing from zero.

| Slots | Measurement | Conversion before inference |
| --- | --- | --- |
| 0–2 | Body angular velocity | Multiply by 0.25 |
| 3–5 | Gravity direction | Rotate the downward unit vector into the body |
| 6–8 | Desired motion | Forward, lateral and yaw commands |
| 9–20 | Joint positions | Subtract the 12 default angles |
| 21–32 | Joint velocities | Multiply by 0.05 |
| 33–44 | Previous action | Retain the 12 raw policy outputs |

Each input is bounded to ±100 before the listed scale is applied. There is no learned observation normalizer on this path. For example, a hip velocity of 4 rad/s enters the actor as 0.20. [Download the input layout](actor-layout.csv).

The actor emits three actions for each leg, ordered front right, front left, rear right, rear left. Within a leg the order is abduction/adduction, hip, knee. For every joint the controller adds the scaled action to its default position, then enforces the action-term bounds and the joint's own limits. The next observation still records the raw action.

## Experiment · Offline replay and checks

A policy switch can produce an abrupt movement if either controller reads an old sample or expects a different joint order. We disabled hardware output and inspected the targets during replay. The test suite also included deliberately extreme inputs to check the arithmetic at the limits.

The default replay accepts state and image-pose pairing ages up to 150 ms and limits position extrapolation to 40 ms. A target jump greater than 0.35 rad in a single tick is rejected. A stopped estimate from an earlier frame may look plausible numerically and still fail the time check.

With hardware output disabled, no SDK client is created. The resulting angles appear on `/stairs/policy_targets`. The model and phase appear on `/stairs/status`. A fault stops target updates and leaves an explicit status for inspection. This makes a discontinuity at the actor switch distinguishable from a missing sensor sample.

One layout check deliberately supplies an angular velocity of 120 rad/s. The code clips it to 100, then multiplies by 0.25. The expected value in slot 2 is 25. A joint velocity of −120 rad/s enters slot 21 as −5. These artificial inputs catch a subtle ordering mistake that ordinary walking values might never expose.

**Result** All 43 checks passed. The policy tests covered both observation layouts, command bounds, the terrain sampling grid and the IMU offset. For the exported ascent policy, the tests also compared predictions with stored reference outputs.

| Test area | Cases |
| --- | --- |
| Motion, tag recognition and approach | 7 |
| Stair mission | 13 |
| Policy and simulation runner | 11 |
| Launch configuration and dynamic linking | 12 |

[Inspect all 43 test cases](test-results.csv).

## Discussion

The [waypoint mission](../2026-11-27/report.md) sends a velocity request to the robot firmware, which chooses the gait. The stair policies instead supply one action per joint. Replaying those actions alongside the mission status lets us trace a change in posture to the policy, the input timing or the moment of handoff.

## Limitations

The recorded prediction comparison covers the ascent policy. A separate numerical comparison for the preparation policy remains open. The v9 weights are designated for offline inference. Physical balance on stairs, actuation delays and landing stability require tests with the robot under load.

## Conclusion

The ROS 2 replay makes the input values, active policy and joint targets available for inspection at each handoff. The subsequent [Climb & Stop study](../2026-12-20/climb/README.md#en) follows the simulated robot through that transition and measures foot support and the final stop.

---

<!-- lang: zh-CN -->

# 在 ROS 2 中回放 D1 的登阶策略

**摘要** 我们把两套在仿真中训练的策略接入四足机器人 D1 的 ROS 2 楼梯任务程序。离线回放时，程序把记录的传感器数据整理成策略所需的 45 个输入，再输出 12 个关节目标角供检查。关闭真机指令输出后，6 个软件包的 43 项检查全部通过。

| 每套策略的输入 | 输出关节数 | 通过的离线检查 | 受测软件包 |
| --- | --- | --- | --- |
| 45 维 | 12 个 | 43/43 | 6 个 |

## 楼梯入口处的策略交接

设想 D1 从地面起身，走到楼梯前，再换一种步态开始登阶。这里的策略是一个经过训练的函数，根据当前测量值和运动指令给出各关节的动作。ROS 2 任务程序需要在恰当的时刻，选择由哪一套策略来计算下一组关节目标角。

准备策略 `stair_prep` 负责起身、走近楼梯和上平台后的站立。登阶策略 `stair` 负责爬楼，一直管到刹停。两套策略分别配有 ONNX 模型和 JSON 参数文件。加载时要核对关节顺序、默认角度、动作缩放、角度限位和控制增益，确认切换前后的关节指令含义一致。

| 阶段 | 使用的策略 | 进入下一阶段的依据 |
| --- | --- | --- |
| 从记录的趴卧姿态起身 | 准备策略 | 速度指令为零时，机身高度确实上升 |
| 接近楼梯并对正 | 准备策略 | 入口图像与实测楼梯连续吻合 |
| 登阶并刹停 | 登阶策略 | 平台纹理、高度增量、行程与后足余量都满足要求 |
| 站稳，转向下一梯段 | 准备策略 | 姿态稳定，下一段路线已确定 |

起身时速度指令为零，关节却要动起来。准备策略需要先把机身撑离地面，任务程序确认高度变化后，才能把此时的位置定为行走路线的原点。

## 从传感器读数到关节目标角

回放要读入五路数据。彩色图像和里程计提供场景与位姿，惯性测量单元记录机身转动，关节反馈提供角度和角速度，电池数据则用于检查运行状态。程序先核对时间戳和坐标系，再把估计位姿换算到机身坐标系，为每帧图像匹配拍摄前最近的一份位姿。

图像和电量会影响任务何时继续，却不会直接送进神经网络。v9 策略真正读入的是下面六组数，序号从 0 开始。

| 输入位置 | 物理量 | 送入网络前的处理 |
| --- | --- | --- |
| 0–2 | 机身角速度 | 乘以 0.25 |
| 3–5 | 重力方向 | 把竖直向下的单位向量转到机身坐标系 |
| 6–8 | 期望运动 | 前进、侧移和转向指令 |
| 9–20 | 关节角度 | 分别减去 12 个关节的默认角度 |
| 21–32 | 关节角速度 | 乘以 0.05 |
| 33–44 | 上一次动作 | 保留网络上一次的 12 个原始输出 |

每个输入先限制在 ±100 以内，再做表中的缩放。举例来说，髋关节角速度为每秒 4 弧度时，网络读到的是 0.20。这一路没有额外学习出来的观测归一化参数。[下载输入排列与缩放系数](actor-layout.csv)。

四条腿依次为右前、左前、右后、左后。每条腿又按外展内收、髋、膝的顺序排列。程序把每个动作乘以对应的缩放系数，加到该关节的默认角度上，先按训练时的动作范围限幅，再核对关节自身的角度限位。下一帧回填的仍是策略最初给出的动作值。

## 实验 · 离线回放与软件检查

切换策略时，只要其中一套读到了过期数据，或采用了不同的关节顺序，目标角就可能突然跳变。为此，我们关闭真机输出，在回放中检查目标角。测试还特意加入了远超日常行走范围的输入，用来核对限幅和缩放的计算顺序。

默认配置下，状态数据允许的最大时延为 150 毫秒，图像与配对位姿的时间差也不能超过 150 毫秒。位置最多向前推算 40 毫秒。单个控制周期内，目标角若跳变超过 0.35 弧度，程序会拒绝这次更新。即使上一帧的数值看上去很合理，时间太久也不能继续沿用。

关闭硬件输出时，回放不会创建 SDK 客户端。目标角发布到 `/stairs/policy_targets`，当前策略和任务阶段记录在 `/stairs/status`。遇到异常，目标角停止更新，状态里会写明原因。这样一来，切换策略时出现的角度跳变和传感器缺帧就能分开排查。

有一项测试故意把角速度设为每秒 120 弧度。程序要先把它截到 100，再乘以 0.25，因此序号 2 上应当得到 25。同理，关节角速度为每秒 −120 弧度时，序号 21 上应当得到 −5。若把限幅和缩放的顺序写反，普通行走数据未必能暴露问题，这两个特意放大的数值却能一眼看出差异。

**结果** 43 项检查全部通过。其中，策略测试核对了两版输入排列、指令范围、地形采样顺序和惯性测量单元的安装偏移。针对导出的登阶策略，还逐项比较了推理输出与预先保存的参考值。

| 测试内容 | 检查项数 |
| --- | --- |
| 行走、标签识别与接近 | 7 |
| 楼梯任务 | 13 |
| 策略与仿真启动程序 | 11 |
| 启动配置和动态链接 | 12 |

[查看全部 43 项测试记录](test-results.csv)。

## 讨论

[航点行走](../2026-11-27/report.md)时，程序发出速度指令，由机载固件决定怎么迈步。登阶策略则直接给出每个关节的动作。把目标角与任务状态放在同一条时间线上，便可以沿着策略输出、数据时间戳和交接时刻逐一排查姿态变化的原因。

## 局限性

现有记录中的推理数值比对只覆盖登阶策略，准备策略还需单独核对。按部署说明，v9 权重仅用于离线推理。真实楼梯上的平衡、执行器延迟和平台停稳表现，都需要在真机实际受力时另行验证。

## 结论

ROS 2 回放让我们能在每次交接时逐项核对策略输入、当前策略和关节目标角。后续的[登阶与停稳](../2026-12-20/climb/README.md#zh)实验在仿真中继续追踪交接后的运动，测量足部支撑和平台停稳情况。
