# Three waypoints and a left turn

A metre forward, then a metre to the left. This short walk asks D1 to recognize a point it already occupies, approach a second point without overshooting and turn toward a third. The waypoint walk was validated on the robot. We kept visual guidance separate so that an error in the camera model could not explain a turn.

| Waypoints | Arrival radius | Command rate | Forward limit |
| --- | --- | --- | --- |
| 3 | 8 cm | 20 Hz | 0.25 m/s |

## What the robot had to do

The route starts at (0, 0) with zero heading. The first target is the origin itself. Accepting that target without taking a step tests the arrival rule before the robot moves. The next two points are absolute positions in the same frame. Treating each as a fresh displacement would put the final target a metre too far forward.

![Route and recorded milestones](../../assets/milestone.svg)

| Target in metres | Expected response from the preceding point | What it tests |
| --- | --- | --- |
| (0, 0) | Hold position and advance the mission | An already satisfied goal |
| (1, 0) | Walk along positive X and slow near the target | Distance and stopping |
| (1, 1) | Turn left, then advance along positive Y | Heading and coordinate signs |

The nominal legs are one metre long. D1 can accept the second point anywhere inside its 8 cm circle, so the actual turn need not be exactly 90°. The diagram reconstructs the command sequence. No measured ground track was saved with this result.

## From position to a command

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

## Why the camera was left out

All three tag IDs were set to −1 on this route. With a tag enabled, the route first brings D1 near the landmark. The camera then estimates the pose of the requested tag from its four corners, the measured black-square width and calibrated intrinsics. A rigid transform carries that estimate into body coordinates.

The final approach uses a horizontal stand-off of 0.60 m. A frame older than 0.35 s makes the controller hold. The allowed loss interval is 5 s within a 45 s approach window. This separation matters when the robot is still turning and an old image places a door to one side.

## What the walk established

The robot completed the waypoint walk. Offline checks exercised motion logic, tag recognition and launch configuration. The route supplies no success rate, position-error distribution or measured tag stand-off. Testing a tagged destination on the robot remains a separate step.

The walk gives the stair mission a starting point. Once D1 reaches the foot of a flight, the next question is when to hand control to the climbing policy. The [ROS 2 replay study](../2026-12-11/report.md) follows that handoff.

---

<!-- lang: zh-CN -->

# 先直行一米，再向左转

我们给 D1 画了一条很短的折线。起点也算一个航点，机器人要先判断自己已经到达，再往前走一米，左转后再走一米。真机走完了这条路线。为了单独检验航点控制，这次没有让相机参与最后一段接近动作。

| 航点数 | 到达半径 | 控制频率 | 前进速度上限 |
| --- | --- | --- | --- |
| 3 | 8 厘米 | 20 Hz | 0.25 米/秒 |

## 为什么起点也算一个航点

刚站稳时，D1 位于原点，朝向 X 轴正方向。第一个目标恰好就在脚下。如果它还要往前迈一步，就说明到达判断出了问题。后两个目标也用这个原点来定位。若把坐标当作每一步的相对位移，终点就会向前多出一米。

![三航点路线与验证进度](../../assets/milestone.zh-CN.svg)

| 航点坐标（米） | 从前一处出发时的动作 | 检查重点 |
| --- | --- | --- |
| (0, 0) | 原地确认到达，切换目标 | 能否识别已经到达的航点 |
| (1, 0) | 沿 X 轴向前，接近目标时减速 | 距离估计与停车 |
| (1, 1) | 先左转，再沿 Y 轴前进 | 转向方向和坐标变换 |

图上两段各长一米，夹角恰好是直角。实际行走时，D1 进入第二个航点周围 8 厘米的圆内就可以换目标，因此下一次转身未必正好是 90°。图中画的是预设路线，本次记录没有附上实测轨迹。

## 距离决定走多快，方向决定何时转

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

## 如果最后一步要靠相机

本次三个标签编号都设为 −1。启用 AprilTag 后，D1 会先沿航点走到目标附近，再从图像中找出指定标签的四个角点，结合黑色方框的实测边长和相机内参估计位置，最后根据相机的安装位置与朝向换算到机身坐标系。

接近标签时，目标是与它保持 0.60 米的水平距离。图像一旦超过 0.35 秒，机器人便暂停，最多等待 5 秒重新找到标签。整个接近阶段限时 45 秒。转身时这一点尤其重要，上一帧里偏向一侧的门牌，此时可能已在正前方。

## 这次走完路线说明了什么

真机完成了航点行走。离线检查还覆盖了运动逻辑、标签识别和启动配置。目前没有足够的重复试验来估计成功率和定位误差，也没有真机在标签前停下时的实测距离。最后一段视觉引导还需要单独验证。

航点可以把 D1 带到楼梯前。接下来，什么时候该从行走切换到登阶？[ROS 2 回放报告](../2026-12-11/report.md) 记录了两套策略如何交接。
