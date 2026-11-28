# Repository Guidelines

## Project Structure

`scripts/` builds the public report from approved snapshots in `projects/` and authored notes in `docs/research/`. `assets/` contains the SVG figures, `config/sources.json` registers projects, and `tests/` covers the report generator. Keep local previews and deployment notes out of version control.

## Build, Test, and Run

Run `python3 scripts/build_demo.py` from the project root to regenerate the README, `project.md`, project pages, and figures. Install `requirements.txt` before running `python3 -m unittest discover -s tests` to check a change.

## Report layout and publishing

Keep each version of the README to linked section headings, figures, and the research log, with the Pages link at the top. Put the technical narrative in `project.md` and link to the full responsibility discussion from its heading. Place both figures immediately below their headings. Keep the branch shape on the left of the responsibility figure and summarize the roles on the right. Use the same heading level for **Research log** and **Expected Responsibility Division**, and put **Research log** last on the overview and project pages.

Build both GitHub Pages homepages (`index.html` and `index.zh-CN.html`) from `project.md`. Take the localized homepage titles from the same `docs/readme-intro.md` headings that supply the README titles. Put the GitHub repository link immediately below the homepage title. Keep the project, responsibility, and research-log headings at level 2. Link headings to their detail pages or their own section anchors. Render `README.md` as the linked overview. Check the titles, repository link, heading levels, and link destinations in both languages in the `readme-preview` artifact.

Write every Markdown file in English first and follow it with Simplified Chinese. Separate the versions with a horizontal rule and the `<!-- lang: zh-CN -->` marker. Add translations for new public progress text to `config/zh-CN.json`. Use natural Chinese phrasing that makes the sequence of events clear. Generate separate HTML pages for both languages, default to English, and use native HTML links in the language menu. Keep internal report links in the selected language.

GitHub Pages must publish automatically on each push to the default branch of the demo repository or a registered source repository. Keep both push triggers independent of changed paths. A source push sends approved progress through `repository_dispatch`. The demo workflow regenerates Markdown and builds and deploys both HTML versions in the same run. Keep the post-deployment check that confirms the live pages have the current build and language menu. Keep `docs/source-workflow.yml` aligned with the installed source workflows.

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

在项目根目录运行 `python3 scripts/build_demo.py`，重新生成 README、`project.md`、项目页面和图示。先安装 `requirements.txt` 中的依赖，再运行 `python3 -m unittest discover -s tests` 检查修改。

## 报告布局与发布

README 的每种语言版本只保留带链接的章节标题、图示及研究日志，并将 Pages 链接放在顶部。技术细节写在 `project.md` 中，点击分工标题可查看完整讨论。两幅图均放在对应标题的正下方。分工图左侧保留分支形状，右侧简述各自的职责。**研究日志**与**研究分工**采用同级标题。总览和项目页面都以**研究日志**结尾。

GitHub Pages 的英文和简体中文主页（`index.html` 和 `index.zh-CN.html`）均以 `project.md` 为内容来源。主页与 README 共用 `docs/readme-intro.md` 中对应语言的标题，并在主页标题正下方放置 GitHub 仓库链接。项目、分工和研究日志都使用二级标题，标题应链接到详情页或本节锚点。`README.md` 生成可从项目报告进入的总览页面。在 `readme-preview` 构建产物中检查两种语言的标题、仓库链接、标题层级和链接目标。

每份 Markdown 文件先写英文，再写简体中文，以水平分隔线和 `<!-- lang: zh-CN -->` 标记分隔。新增公开进展时，在 `config/zh-CN.json` 中补充中文译文，并按研究的先后顺序自然衔接。Pages 分别生成英文和简体中文页面，默认打开英文版。语言菜单使用原生 HTML 链接，切换到其他报告页面时保留当前语言。

演示仓库或已登记来源仓库的默认分支每次推送后，GitHub Pages 都应自动发布。两个触发器都不按文件路径筛选。来源仓库通过 `repository_dispatch` 发送经审核的进展，演示仓库在同一次运行中重新生成 Markdown 并部署两种语言的 HTML 页面。保留部署后的检查，确认线上页面包含当前构建及语言菜单。确保 `docs/source-workflow.yml` 与已安装的来源工作流保持一致。

## 编码风格

遵循所编辑文件的现有约定，并使用项目配置的格式化或检查工具。新增 Python 代码使用四个空格缩进，模块和函数使用 `snake_case`，类使用 `PascalCase`。将格式调整限制在本次修改涉及的行。

## 测试

Python 测试文件使用 `test_build_demo.py` 之类的名称。测试应覆盖本次修改的行为；修复缺陷时，尽量加入可复现该缺陷的回归用例。报告实际运行的检查，以及需要当前不可用的硬件或软件才能完成的检查。

## 提交与拉取请求

使用简短的祈使句编写提交标题，例如 `Update robot research report`。每次提交聚焦一项变更。拉取请求应说明变更、关联相关议题，并列出验证命令和结果。界面变更可附截图或录屏，方便审阅。
