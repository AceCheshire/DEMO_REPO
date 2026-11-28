# Repository Guidelines

## Project Structure

`agibotD1_demo/` is the project root. This workspace currently exposes no source, test, or asset directories. As those files are added, document their locations and the demo entry point in the root README. Keep generated output and machine-specific settings out of version control.

## Build, Test, and Run

Use the commands and working directory documented in the README or build configuration once they are available. When adding the first runnable demo, document its prerequisites and provide copyable commands for setup, build if applicable, test, and launch. Include any required hardware or simulator setup.

## Coding Style

Match the conventions of the file you edit and use any formatter or linter configured by the project. For new Python code, indent with four spaces. Use `snake_case` for modules and functions and `PascalCase` for classes. Keep formatting changes focused on the lines you touch.

## Testing

Use the project's test runner once configured. For Python tests, use filenames such as `test_demo.py`. Cover the behavior changed by your patch and include a regression case for bug fixes when practical. Report the checks you ran and mention any checks that require unavailable hardware or software.

## Commits and Pull Requests

Git history is unavailable in this workspace. Until a convention can be verified, use short imperative commit subjects such as `Document demo setup`. Keep each commit focused. In pull requests, describe the change, link any related issue, and include validation commands and results. Attach a screenshot or recording when it helps reviewers assess a visible change.
