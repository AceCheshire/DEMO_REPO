# Repository Guidelines

## Project Structure

`scripts/` builds the public report from approved snapshots in `projects/` and authored notes in `docs/research/`. `assets/` contains the SVG figures, `config/sources.json` registers projects, and `tests/` covers the report generator. Keep local previews and deployment notes out of version control.

## Build, Test, and Run

Run `python3 scripts/build_demo.py` from the project root to regenerate the README, project pages, and milestone SVG. Use `python3 -m unittest discover -s tests` to check a change before committing.

## Report layout and publishing

In the overview, put the walking figure immediately below the Agibot-D1 project heading. Place the branching figure immediately below **Expected Responsibility Division** and keep the figure free of visible text. Use the same heading level for **Research log** and **Expected Responsibility Division**. Keep **Research log** last in every language on the overview and project pages.

Write every Markdown file in English first and follow it with Simplified Chinese. Separate the versions with a horizontal rule and the `<!-- lang: zh-CN -->` marker. Add translations for new public progress text to `config/zh-CN.json` under the source ID. Keep the Pages language selector defaulted to English. Preserve the selected language when navigating between report pages.

GitHub Pages must publish automatically on each push to the default branch of the demo repository or a registered source repository. Keep both push triggers independent of changed paths. A source push sends its approved progress through `repository_dispatch`, and the demo workflow builds and deploys Pages in the same run. Keep `docs/source-workflow.yml` aligned with the workflow installed in each source repository.

## Coding Style

Match the conventions of the file you edit and use any formatter or linter configured by the project. For new Python code, indent with four spaces. Use `snake_case` for modules and functions and `PascalCase` for classes. Keep formatting changes focused on the lines you touch.

## Testing

Use filenames such as `test_build_demo.py` for Python tests. Cover the behavior changed by your patch and include a regression case for bug fixes when practical. Report the checks you ran and mention any checks that require unavailable hardware or software.

## Commits and Pull Requests

Use short imperative commit subjects such as `Update robot research report`. Keep each commit focused. In pull requests, describe the change, link any related issue, and include validation commands and results. Attach a screenshot or recording when it helps reviewers assess a visible change.

---

<!-- lang: zh-CN -->

# 仓库协作指南

## 项目结构

`scripts/` 根据 `projects/` 中经审核的进展快照和 `docs/research/` 中编写的研究笔记生成公开报告。`assets/` 存放 SVG 图示，`config/sources.json` 登记项目，`tests/` 覆盖报告生成流程。本地预览和部署笔记应保存在版本控制之外。

## 构建与测试

在项目根目录运行 `python3 scripts/build_demo.py`，重新生成 README、项目页面和里程碑 SVG。提交前运行 `python3 -m unittest discover -s tests` 检查修改。

## 报告布局与发布

在总览中，将步行路线图放在 Agibot-D1 项目标题正下方。将分流示意图放在**拟定职责分工**标题正下方，图内仅保留图形。**研究日志**与**拟定职责分工**使用同级标题。总览和项目页面的每种语言版本均以**研究日志**结尾。

每份 Markdown 文件先写英文，再写简体中文。用水平分隔线与 `<!-- lang: zh-CN -->` 标记分隔两个版本。在 `config/zh-CN.json` 中按来源 ID 为新增的公开进展补充中文译文。Pages 语言选择器默认显示英文，在报告页面之间导航时保留所选语言。

演示仓库或已登记来源仓库的默认分支每次推送后，GitHub Pages 都应自动发布。两个推送触发器都应独立于文件路径。来源仓库通过 `repository_dispatch` 发送经审核的进展，演示仓库在同一次工作流运行中构建并部署 Pages。确保 `docs/source-workflow.yml` 与各来源仓库中安装的工作流保持一致。

## 编码风格

遵循所编辑文件的现有约定，并使用项目配置的格式化或检查工具。新增 Python 代码使用四个空格缩进，模块和函数使用 `snake_case`，类使用 `PascalCase`。将格式调整限制在本次修改涉及的行。

## 测试

Python 测试文件使用 `test_build_demo.py` 之类的名称。测试应覆盖本次修改的行为；修复缺陷时，尽量加入可复现该缺陷的回归用例。报告实际运行的检查，以及需要当前不可用的硬件或软件才能完成的检查。

## 提交与拉取请求

使用简短的祈使句编写提交标题，例如 `Update robot research report`。每次提交聚焦一项变更。拉取请求应说明变更、关联相关议题，并列出验证命令和结果。界面变更可附截图或录屏，方便审阅。
