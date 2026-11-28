# Agibot-D1 basic motion verification

![Schematic of the example walking route and the current milestone counts](../../assets/milestone.svg)

[← Research overview](../../README.md)

## Question

Can the Agibot-D1 follow a predefined route and use a visual landmark to guide its final approach?

## Approach

The ROS 2 mission uses a configurable three-waypoint route to evaluate waypoint walking. The next experiment will add an AprilTag at a waypoint and test how the robot uses it to guide its final approach.

## Evidence

Waypoint walking has been validated. The ROS 2 mission also supports AprilTag detection and an optional tag-guided approach.

**Current status.** In progress

## Milestones

| Milestone | Status |
| --- | --- |
| Implement ROS 2 waypoint routing and a sample mission | Done |
| Implement AprilTag detection and optional tag approach | Done |
| Validate waypoint walking | Done |
| Validate AprilTag-guided approach on D1 hardware | Planned |

## Expected Responsibility Division

![Research workstreams branching and rejoining](../../assets/agibot-d1-responsibilities.svg)

**November 28 research discussion.** The next study will extend the motion work to a water-delivery task. A team of quadruped robots will carry water along routes that include stairs and deliver it to designated rooms. The robots will identify each destination by its door number or a visual marker such as an AprilTag.

The study will cover different stair configurations at ROHM Electronic Engineering Hall, Main Building, Zijing Building, Ziqiang Building, and No.6 Teaching Building. The team plans to integrate the simulated test environment as an Isaac plugin and release it as a public benchmark.

- **Tianle** will take minutes in Tencent Meeting, track and document progress on GitHub, develop a custom benchmark environment in the simulator, lead the hardware experiments, and write the paper’s experimental section.
- **Yafei and Baixiang** will design the stair-climbing algorithm and strategy for multiple quadrupeds, build the benchmark environment, take part in the hardware experiments, and write the paper’s algorithm section.

## Research log

**2026-11-28** · Discussed the research direction and outlined a public benchmark for multi-robot stair-climbing and water delivery.

**2026-11-27** · Validated waypoint walking and documented the ROS 2 mission setup. Offline tests cover motion logic, tag recognition, and launch configuration.

---

<!-- lang: zh-CN -->

# Agibot-D1 基础运动验证

![步行路线示意及当前里程碑进度](../../assets/milestone.zh-CN.svg)

[← 返回研究总览](../../README.md)

## 研究问题

Agibot-D1 能否沿预设路线行走，并借助视觉地标完成最后一段接近？

## 实验方法

ROS 2 任务使用可配置的三航点路线评估航点步行。下一项实验将在一个航点设置 AprilTag，测试机器人能否借助该标签接近目标。

## 验证结果

航点步行已完成验证。ROS 2 任务还支持 AprilTag 检测，并可选择使用标签引导机器人接近目标。

**当前状态** 进行中

## 里程碑

| 里程碑 | 状态 |
| --- | --- |
| 实现 ROS 2 航点导航与示例任务 | 已完成 |
| 实现 AprilTag 检测与可选的标签引导接近功能 | 已完成 |
| 验证航点步行 | 已完成 |
| 在 D1 真机上验证 AprilTag 引导接近 | 已计划 |

## 拟定职责分工

![研究工作分流与汇合示意](../../assets/agibot-d1-responsibilities.svg)

**11 月 28 日研究讨论。** 下一阶段将把基础运动研究扩展到送水任务。多台四足机器人将沿包含楼梯的路线把水送到指定房间，并通过门牌号或 AprilTag 等视觉标记识别目的地。

研究计划覆盖 ROHM 电子工程馆、主楼、紫荆楼、自强楼和第 6 教学楼的不同楼梯场景。团队计划将仿真测试环境集成为 Isaac 插件，并作为公开基准发布。

- **Tianle** 负责整理腾讯会议纪要、在 GitHub 跟踪和记录进展、自建仿真基准测试环境、牵头真机实验，以及撰写论文的实验部分。
- **Yafei 和 Baixiang** 负责设计多四足机器人爬楼算法与策略、搭建基准测试环境、参与真机实验，以及撰写论文的算法部分。

## 研究日志

**2026-11-28** · 讨论了研究方向，并拟定了面向多机器人爬楼与送水任务的公开基准方案。

**2026-11-27** · 完成航点步行验证，并记录了 ROS 2 任务的配置方式。离线测试覆盖运动逻辑、标签识别和启动配置。
