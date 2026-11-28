# Repository Guidelines

## Project Structure

`scripts/` builds the public report from approved snapshots in `projects/` and authored notes in `docs/research/`. `assets/` contains the SVG figures, `config/sources.json` registers projects, and `tests/` covers the report generator. Keep local previews and deployment notes out of version control.

## Build, Test, and Run

Run `python3 scripts/build_demo.py` from the project root to regenerate the README, project pages, and milestone SVG. Use `python3 -m unittest discover -s tests` to check a change before committing.

## Report layout and publishing

In the overview, put the walking figure immediately below the Agibot-D1 project heading. Use the same heading level for **Research log** and **Expected Responsibility Division**. Place the development-branch figure immediately below the responsibility heading. Keep the corresponding project page in the same order.

GitHub Pages must publish automatically on each push to the default branch of the demo repository or a registered source repository. Keep both push triggers independent of changed paths. A source push sends its approved progress through `repository_dispatch`, and the demo workflow builds and deploys Pages in the same run. Keep `docs/source-workflow.yml` aligned with the workflow installed in each source repository.

## Coding Style

Match the conventions of the file you edit and use any formatter or linter configured by the project. For new Python code, indent with four spaces. Use `snake_case` for modules and functions and `PascalCase` for classes. Keep formatting changes focused on the lines you touch.

## Testing

Use filenames such as `test_build_demo.py` for Python tests. Cover the behavior changed by your patch and include a regression case for bug fixes when practical. Report the checks you ran and mention any checks that require unavailable hardware or software.

## Commits and Pull Requests

Use short imperative commit subjects such as `Update robot research report`. Keep each commit focused. In pull requests, describe the change, link any related issue, and include validation commands and results. Attach a screenshot or recording when it helps reviewers assess a visible change.
