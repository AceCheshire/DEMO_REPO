# Waypoint control on a right-angle route

**Abstract** We tested whether an Agibot D1 quadruped could follow a short indoor route using position and heading alone. The planned route consisted of two one-metre legs joined by a left turn. The robot accepted its starting point, walked to the corner and reached the final waypoint with visual guidance disabled.

| Waypoints | Arrival radius | Command rate | Forward limit |
| --- | --- | --- | --- |
| 3 | 8 cm | 20 Hz | 0.25 m/s |

## Indoor navigation task

Consider a robot leaving a starting area and rounding a corner on the way to a staircase. Its route is a list of waypoints, each a position in the same floor coordinate system. At each point the controller must decide when to advance to the next target and when to turn in place.

![Route and recorded milestones](../../assets/milestone.svg)

## Experiment on a two-leg route

We started D1 at (0, 0), facing the positive X direction. We assigned −1 to all three tag IDs to disable camera guidance. The first waypoint coincided with the starting position. The two remaining targets were absolute coordinates, so D1 had to retain its original reference frame after turning.

| Target in metres | Expected response from the preceding point | Control objective |
| --- | --- | --- |
| (0, 0) | Hold position and advance the mission | An already satisfied goal |
| (1, 0) | Walk along positive X and slow near the target | Distance and stopping |
| (1, 1) | Turn left, then advance along positive Y | Heading and coordinate signs |

The controller waits five seconds after standing, then checks the route every 50 ms. It expresses the displacement to the next point in the robot's current frame. Positive forward means ahead of the body and positive lateral error means left. Distance sets the forward request. The angle to the target sets the turn rate.

Within 8 cm the request is zero. Outside the circle the controller subtracts that radius from the range and limits the result to 0.06–0.25 m/s. Once the heading error reaches 0.30 rad, forward motion pauses. Turning has its own dead band of 0.04 rad and a limit of 0.50 rad/s in either direction.

| Distance | Heading error | Forward request | Turn request |
| --- | --- | --- | --- |
| 1.00 m | 0 | 0.25 m/s | 0 |
| 1.00 m | +1.57 rad | 0 | +0.50 rad/s |
| 0.20 m | −0.10 rad | 0.12 m/s | −0.10 rad/s |
| 0.10 m | 0 | 0.06 m/s | 0 |
| 0.08 m | 0 | 0 | 0 |

These are outputs calculated from the controller rules. The low-speed floor applies only while the target is outside the arrival circle. A 90 s phase timeout bounds the wait for a waypoint.

**Result** D1 accepted the starting waypoint, approached the corner and completed the left turn and final approach. The 8 cm arrival radius allows a handoff anywhere inside the circle around the second waypoint. As a result, the two planned legs meet at 90° even when the robot turns through a slightly different angle.

## Discussion of the final approach

The controller separates travel along the corridor from precise alignment at a destination. At the corner, a large heading error interrupts forward motion. Near a destination, the arrival radius sets the stopping tolerance. A doorway marked with an AprilTag would introduce a second reference for that last manoeuvre.

In that optional mode the camera estimates the tag pose from its four corners, the measured black-square width and the camera calibration. The controller converts the estimate to body coordinates and aims for a horizontal distance of 0.60 m. Images older than 0.35 s trigger a hold. Reacquisition is allowed for 5 s within a 45 s approach window.

## Limitations

The record contains the planned route and the completion result. A measured ground track and repeated trials would be needed to estimate path error, turning angle and success rate. Tag recognition and launch configuration were checked offline. The final stand-off distance still needs a separate test on the robot.

## Conclusion

The physical D1 completed a route that required both an immediate waypoint change and a turn. To extend this approach to a staircase, the controller must transfer from velocity commands to individual joint targets. The [ROS 2 replay study](../2026-12-11/report.md) examines that interface.

---

<!-- lang: zh-CN -->

# D1 真机航点行走与直角转弯

**摘要** 我们在室内为四足机器人 D1 规划了一条直角路线，两段各长一米。机器人需要识别自己已经位于起点，向前走到拐点，再左转前往终点。关闭视觉引导后，D1 仅凭位置和朝向信息在真机上走完了这条路线。

| 航点数 | 到达半径 | 控制频率 | 前进速度上限 |
| --- | --- | --- | --- |
| 3 | 8 厘米 | 20 Hz | 0.25 米/秒 |

## 室内行走任务

设想 D1 要从出发区沿走廊拐一个弯，走到楼梯口。我们把途中要经过的位置逐一标在同一张平面图上，每个位置就是一个航点。机器人既要判断何时可以切换到下一处目标，也要决定转弯时是否应先停下脚步。

![三航点路线与验证进度](../../assets/milestone.zh-CN.svg)

## 真机实验与行走结果

实验开始时，D1 位于原点，面向 X 轴正方向。三个航点的标签编号都设为 −1，关闭相机引导。第一个目标就在脚下，机器人原地即可确认到达。后两个航点采用绝对坐标，转过弯后仍要沿用出发时的坐标系。

| 航点坐标（米） | 从前一处出发时的动作 | 检查重点 |
| --- | --- | --- |
| (0, 0) | 原地确认到达，切换目标 | 能否识别已经到达的航点 |
| (1, 0) | 沿 X 轴向前，接近目标时减速 | 距离估计与停车 |
| (1, 1) | 先左转，再沿 Y 轴前进 | 转向方向和坐标变换 |

D1 起立后先等 5 秒，再每隔 50 毫秒检查一次目标。控制器把目标相对机器人的位移换算到机身坐标系，向前和向左分别取正值。这样即使机身已经转过弯，仍能直接判断目标在左前方还是右前方。

进入 8 厘米的到达范围，前进和转向指令同时归零。在范围外，控制器先从距离中扣掉这 8 厘米，把所得数值限制在每秒 0.06 至 0.25 米。偏角达到 0.30 弧度时先原地转向。偏角不超过 0.04 弧度时无需修正，左右转速最大均为每秒 0.50 弧度。

| 目标距离 | 偏角（弧度） | 前进速度（米/秒） | 转速（弧度/秒） |
| --- | --- | --- | --- |
| 1.00 米 | 0 | 0.25 | 0 |
| 1.00 米 | +1.57 | 0 | +0.50 |
| 0.20 米 | −0.10 | 0.12 | −0.10 |
| 0.10 米 | 0 | 0.06 | 0 |
| 0.08 米 | 0 | 0 | 0 |

表中各行按控制规则计算。最后两行只差 2 厘米，动作却从低速前进变为停止。最低速度只在到达范围以外生效。每个航点阶段最多等待 90 秒。

**结果** D1 在起点确认到达后向前行走，到拐点附近左转，最终走完了整条路线。只要进入第二个航点周围 8 厘米的范围，机器人就会切换目标。因此，两段预设路线虽成直角，实际转身的角度却会随切换位置略有变化。

## 讨论与末段定位

拐弯和靠近目的地需要两种判断。转角较大时，机器人先原地调整朝向。临近终点时，则由到达半径决定何时停车。如果门旁设有 AprilTag 视觉标签，最后一段还可以借助门牌的位置来精确对正。

启用这一模式后，相机根据标签的四个角点、黑色方框的实测边长和相机内参估计标签位姿。程序把结果换算到机身坐标系，目标是停在距标签水平距离 0.60 米处。图像超过 0.35 秒便暂停行走，最多等待 5 秒重新找到标签。整个接近阶段限时 45 秒。

## 局限性

本次保留了预设路线和完成记录，缺少实测轨迹和重复试验数据，尚无法估计行走误差、实际转角和成功率。标签识别与启动配置只做了离线检查。机器人靠近门牌后能停在多远的位置，还要另做真机试验。

## 结论

D1 在真机上完成了起点确认、直行和左转。把路线延伸到楼梯上时，还要从发送行走速度切换到逐个控制关节。[ROS 2 回放实验](../2026-12-11/report.md)接着考察了这一接口。
