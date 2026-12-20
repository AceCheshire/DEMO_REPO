# Taking a stair policy from simulation into ROS 2

A simulated controller has a precise idea of what its 45 inputs mean. Replay asks whether a stream of robot measurements can reproduce that view of the world. We connected two Stair 1 policies to the ROS 2 mission and made their joint targets observable without sending commands to the robot.

| Inputs per actor | Joint outputs | Offline checks passed | Packages tested |
| --- | --- | --- | --- |
| 45 | 12 | 43/43 | 6 |

## The handoff at the first step

The preparation actor, `stair_prep`, handles rising, approaching the flight and standing on the landing. The ascent actor, `stair`, takes over for climbing and braking. Each actor has its own ONNX file and JSON description. The loader checks joint order, default angles, action scales, limits and gains before it can carry targets across a switch.

| Stage | Policy | Evidence used to move on |
| --- | --- | --- |
| Rise from the recorded pose | Preparation | Vertical rise under a zero movement command |
| Approach and align | Preparation | A consistent entrance fit on the surveyed flight |
| Climb and brake | Ascent | Landing texture, height gain, travel and rear clearance |
| Hold and transfer | Preparation | A settled pose and the next surveyed segment |

Setting the velocity request to zero still allows the preparation actor to move the joints. That distinction matters at startup. The body must leave the floor before the coordinator can fix the origin of the walking route.

## Reconstructing the observation

Five streams supply replay. RGB and odometry describe the scene and pose. The IMU gives angular motion, joint feedback supplies positions and velocities, and battery state contributes to the health check. The coordinator checks timestamps and coordinate frames, transforms the estimator state to the body frame and matches each image to a preceding pose.

The camera and battery affect the mission decisions outside the actor. The 45 numbers entering the v9 network consist of six groups in a fixed order. Indexing starts at zero.

| Slots | Measurement | Conversion before inference |
| --- | --- | --- |
| 0–2 | Body angular velocity | Multiply by 0.25 |
| 3–5 | Gravity direction | Rotate the downward unit vector into the body |
| 6–8 | Desired motion | Forward, lateral and yaw commands |
| 9–20 | Joint positions | Subtract the 12 default angles |
| 21–32 | Joint velocities | Multiply by 0.05 |
| 33–44 | Previous action | Retain the 12 raw policy outputs |

Each input is bounded to ±100 before the listed scale is applied. There is no learned observation normalizer on this path. For example, a hip velocity of 4 rad/s enters the actor as 0.20. [Download the input layout](actor-layout.csv).

## From twelve numbers to a pose

The actor emits three actions for each leg, ordered front right, front left, rear right, rear left. Within a leg the order is abduction/adduction, hip, knee. For every joint the controller adds the scaled action to its default position, then enforces the action-term bounds and the joint's own limits. The next observation still records the raw action.

The [waypoint mission](../2026-11-27/report.md) sends a velocity request and leaves the choice of gait to the firmware. The twelve policy outputs describe individual joint actions. Selecting or averaging them cannot recover an equivalent velocity request.

## Where replay stops

The default replay accepts state and image-pose pairing ages up to 150 ms and limits position extrapolation to 40 ms. A target jump greater than 0.35 rad in a single tick is rejected. A stopped estimate from an earlier frame may look plausible numerically and still fail the time check.

With hardware output disabled, no SDK client is created. The resulting angles appear on `/stairs/policy_targets`. The model and phase appear on `/stairs/status`. A fault stops target updates and leaves an explicit status for inspection. This makes a discontinuity at the actor switch distinguishable from a missing sensor sample.

## What the December 11 tests covered

The six-package test run recorded 43 passes. The policy suite checked both observation layouts, command bounds, the terrain grid, the IMU offset and agreement between exported predictions and a reference fixture. The last test used the stair export. The records do not establish a separate numerical comparison for the preparation actor.

One layout check deliberately supplies an angular velocity of 120 rad/s. The code clips it to 100, then multiplies by 0.25. The expected value in slot 2 is 25. A joint velocity of −120 rad/s enters slot 21 as −5. These artificial inputs catch a subtle ordering mistake that ordinary walking values might never expose.

| Test area | Cases |
| --- | --- |
| Motion, tag recognition and approach | 7 |
| Stair mission | 13 |
| Policy and simulation runner | 11 |
| Launch configuration and dynamic linking | 12 |

[Inspect all 43 test cases](test-results.csv). The v9 deployment description limits these weights to offline inference. The later [Climb & Stop](../2026-12-20/climb/README.md#en) trials measure stopping and foot support in simulation. Balance on physical stairs remains unverified.

---

<!-- lang: zh-CN -->

# 把仿真里学到的登阶动作接入 ROS 2

在仿真里，策略每次拿到的 45 个数都排在固定位置，单位和尺度也约定好了。换成机器人记录下来的数据，这 45 个数还能不能按原样拼出来？我们把 Stair 1 的两套策略接入 ROS 2 回放，先逐帧检查关节目标角，暂不向真机发指令。

| 每套策略的输入 | 输出关节数 | 通过的离线检查 | 受测软件包 |
| --- | --- | --- | --- |
| 45 维 | 12 个 | 43/43 | 6 个 |

## 到第一级台阶前，谁来接手

准备策略 `stair_prep` 负责起身、走近楼梯和上平台后的站立。登阶策略 `stair` 负责爬楼，一直管到刹停。两套策略分别配有 ONNX 模型和 JSON 参数文件。加载时要核对关节顺序、默认角度、动作缩放、角度限位和控制增益，确认切换前后的关节指令含义一致。

| 阶段 | 使用的策略 | 进入下一阶段的依据 |
| --- | --- | --- |
| 从记录的趴卧姿态起身 | 准备策略 | 速度指令为零时，机身高度确实上升 |
| 接近楼梯并对正 | 准备策略 | 入口图像与实测楼梯连续吻合 |
| 登阶并刹停 | 登阶策略 | 平台纹理、高度增量、行程与后足余量都满足要求 |
| 站稳，转向下一梯段 | 准备策略 | 姿态稳定，下一段路线已确定 |

起身时速度指令为零，关节却要动起来。准备策略需要先把机身撑离地面，任务程序确认高度变化后，才能把此时的位置定为行走路线的原点。

## 怎样从五路反馈拼出 45 个数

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

## 12 个输出怎样变成关节目标角

四条腿依次为右前、左前、右后、左后。每条腿又按外展内收、髋、膝的顺序排列。程序把每个动作乘以对应的缩放系数，加到该关节的默认角度上，先按训练时的动作范围限幅，再核对关节自身的角度限位。下一帧回填的仍是策略最初给出的动作值。

[航点行走](../2026-11-27/report.md) 时，程序只需给出速度，由机载固件决定怎么迈步。登阶策略给出的 12 个数则分别控制各个关节。从中挑几个出来，或把它们取平均，都得不到一条等价的速度指令。

## 数据晚到一步，回放怎样处理

默认配置下，状态数据允许的最大时延为 150 毫秒，图像与配对位姿的时间差也不能超过 150 毫秒。位置最多向前推算 40 毫秒。单个控制周期内，目标角若跳变超过 0.35 弧度，程序会拒绝这次更新。即使上一帧的数值看上去很合理，时间太久也不能继续沿用。

关闭硬件输出时，回放不会创建 SDK 客户端。目标角发布到 `/stairs/policy_targets`，当前策略和任务阶段记录在 `/stairs/status`。遇到异常，目标角停止更新，状态里会写明原因。这样一来，切换策略时出现的角度跳变和传感器缺帧就能分开排查。

## 12 月 11 日这轮测试覆盖了什么

这轮测试涉及 6 个软件包，共有 43 项检查通过。策略测试核对了两版输入的排列方式、指令范围、地形采样顺序和惯性测量单元的安装偏移，还把导出模型的推理结果与参考值逐项比较。最后这项用的是登阶策略。现有记录不足以确认准备策略也单独做过同样的数值比对。

有一项测试故意把角速度设为每秒 120 弧度。程序要先把它截到 100，再乘以 0.25，因此序号 2 上应当得到 25。同理，关节角速度为每秒 −120 弧度时，序号 21 上应当得到 −5。若把限幅和缩放的顺序写反，普通行走数据未必能暴露问题，这两个特意放大的数值却能一眼看出差异。

| 测试内容 | 检查项数 |
| --- | --- |
| 行走、标签识别与接近 | 7 |
| 楼梯任务 | 13 |
| 策略与仿真启动程序 | 11 |
| 启动配置和动态链接 | 12 |

[查看全部 43 项测试记录](test-results.csv)。按部署说明，v9 权重目前仅用于离线推理。后续的[登阶与停稳](../2026-12-20/climb/README.md#zh)实验在仿真中检验足部支撑和平台停稳情况。真机能否在楼梯上保持平衡，还需要实地验证。
