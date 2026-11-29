# Repository Guidelines

## Project Structure

Register public projects in `config/sources.json`. Each directory under `projects/` contains a generated `README.md`, an approved `progress.json` snapshot, and a `report.json` with narrative sections in English and Simplified Chinese. Edit `report.json` for project details and `config/zh-CN.json` for translations of progress text. Keep `deploy.md` and local previews outside version control.

## Build and Test

Run `python3 scripts/build_demo.py` to regenerate the overview, project reports, and SVGs. Install `requirements.txt` and run `python3 -m unittest discover -s tests`. Use `--site-markdown` with a temporary path to generate the combined Pages report for local rendering.

## Report Layout and Publishing

Keep the root README brief. Put the Pages link below the title. Give each project a level-two heading, its SVG, a short progress summary, and a report link at the end of the section. Each project report contains the full narrative. Build both Pages homepages from the same project data and put each report link at the end of its section there too. Use the same localized title as the README and place the repository link directly below it. Keep the research log at level two and put it last.

Add homepage recordings in `config/site.json` with captions in both languages. Display recordings in two columns. Keep each approved MP4 and its matching WebP poster in `assets/videos/`, and remove superseded clips and posters.

Keep project log entries with the project they describe. Use `research_log_exclusions` in `config/site.json` to omit a misfiled entry by its exact date and English text while preserving the source snapshot.

Write Markdown in English first, followed by natural Simplified Chinese after the horizontal rule and `<!-- lang: zh-CN -->` marker. Default Pages to English and preserve the selected language in local links. Keep the language menu in native HTML.

The demo workflow regenerates reports and deploys Pages on demo default-branch pushes and approved source dispatches. Source workflows dispatch on every default-branch push. Keep `docs/source-workflow.yml` aligned with the installed workflows. Check both languages and their links in the `readme-preview` artifact. Remove superseded reports from the repository and the deployment file list.

## Coding and Review

Use four spaces and `snake_case` in Python. Name tests `test_*.py`. Use short imperative commit subjects. In pull requests, describe the change, link related issues, list verification results, and attach screenshots for visual changes.

---

<!-- lang: zh-CN -->

# 仓库协作指南

## 项目结构

在 `config/sources.json` 中登记公开项目。`projects/` 下的每个项目目录包含自动生成的 `README.md`、经审核的进展快照 `progress.json`，以及存放中英文正文的 `report.json`。项目细节在 `report.json` 中维护，进展译文写入 `config/zh-CN.json`。`deploy.md` 和本地预览保留在版本控制之外。

## 构建与测试

运行 `python3 scripts/build_demo.py`，重新生成总览、项目报告和 SVG 图示。安装 `requirements.txt` 中的依赖后，运行 `python3 -m unittest discover -s tests`。本地预览时，可通过 `--site-markdown` 将 Pages 合并报告输出到临时路径。

## 报告布局与发布

首页 README 保持简洁。标题下方放置 Pages 链接。每个项目依次展示二级标题、SVG 图示和简短的进展摘要，在本节末尾附上报告链接。完整正文写入各自的项目报告。Pages 的中英文主页与项目报告共用同一份数据，各项目的报告链接同样放在本节末尾。主页与 README 使用相同的中英文标题，主页标题下方紧接仓库链接。研究日志使用二级标题，始终放在最后。

Pages 主页的录像在 `config/site.json` 中登记，填写中英文说明，并按两列排版。将审核后的 MP4 与同名的 WebP 封面一并放入 `assets/videos/`，替换后清理旧录像及其封面。

研究日志按项目归档。若某条记录归错项目，可在 `config/site.json` 的 `research_log_exclusions` 中按原日期和英文原文将其从页面移除，并保留来源仓库的进展快照。

Markdown 先写英文，再写自然流畅的简体中文，两版之间用水平分隔线和 `<!-- lang: zh-CN -->` 标记分开。Pages 默认打开英文版，使用原生 HTML 语言菜单。点击站内链接时保留当前语言。

演示仓库默认分支有推送，或收到来源仓库发来的经审核进展时，工作流会生成报告并部署 Pages。来源仓库默认分支的每次推送都应发送更新。确保 `docs/source-workflow.yml` 与实际安装的工作流一致。在 `readme-preview` 构建产物中检查中英文页面及其链接。淘汰的报告应同时从仓库和部署清单中移除。

## 编码与审阅

Python 使用四个空格缩进，函数和模块采用 `snake_case`，测试文件命名为 `test_*.py`。提交标题使用简短的祈使句。拉取请求应说明变更、关联相关议题、列出验证结果，并为界面变更附上截图。
