"""Shared language boundary and labels for the Markdown and Pages builds."""

ENGLISH = "en"
CHINESE = "zh-CN"
LANGUAGES = (ENGLISH, CHINESE)
DIVIDER = "\n\n---\n\n<!-- lang: zh-CN -->\n\n"

CHINESE_LABELS = {
    "Awaiting the first public progress update.": "等待首次公开进展更新。",
    "Blocked": "受阻",
    "Complete": "已完成",
    "Complete across registered projects": "所有登记项目的已完成里程碑",
    "Current status.": "当前状态",
    "Done": "已完成",
    "Evidence": "验证结果",
    "Example walking route": "步行路线示例",
    "Example walking route and research milestones": "步行路线与研究进展",
    "Expected Responsibility Division": "研究分工",
    "In progress": "进行中",
    "Milestone": "里程碑",
    "Milestone status": "里程碑进度",
    "Milestones": "里程碑",
    "Planned": "待验证",
    "Research log": "研究日志",
    "Research workstreams and team responsibilities": "研究任务分工示意图",
    "Schematic of the example walking route and the current milestone counts": "步行路线示例与当前研究进展",
    "Start": "起点",
    "Status": "状态",
    "Supporting material": "补充材料",
    "Three-waypoint ROS 2 example": "ROS 2 三航点示例",
    "View repository on GitHub ↗": "在 GitHub 查看仓库 ↗",
    "Waypoint 2": "航点 2",
    "Waypoint 3": "航点 3",
    "← Research overview": "← 返回研究总览",
    "A schematic of the Agibot-D1 three-waypoint example and a breakdown of public milestones. {done} of {total} are marked complete.": (
        "Agibot-D1 三航点步行路线与公开里程碑进度示意。共 {total} 项，其中 {done} 项已完成。"
    ),
}


def label(language, text):
    return CHINESE_LABELS[text] if language == CHINESE else text


def split_markdown(markdown):
    english, _, chinese = markdown.partition(DIVIDER)
    return english.strip(), chinese.strip()


def markdown_in(markdown, language):
    english, chinese = split_markdown(markdown)
    return (chinese or english) if language == CHINESE else english


def bilingual_markdown(english, chinese):
    return f"{english.rstrip()}{DIVIDER}{chinese.strip()}\n"


def milestone_asset(language):
    suffix = ".zh-CN" if language == CHINESE else ""
    return f"assets/milestone{suffix}.svg"
