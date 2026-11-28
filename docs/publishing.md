# Publish progress to Agibot D1 Demo

The public README combines a hand-written introduction in `docs/readme-intro.md` with progress from `projects/<source-id>/progress.json`. GitHub Actions generates the README and project pages, renders `README.html`, and uploads the HTML in the `readme-preview` artifact. A manual **Update demo README** run previews what is currently published.

## Preview the first update

From the demo workspace, use Python 3.10 or newer. Create an approved `public-progress.json` using `docs/public-progress.example.json` as a guide. The example is synthetic. Use empty lists for milestones, updates, or links you do not have yet.

```bash
preview=$(mktemp -d)
python3 -m venv "$preview/venv"
"$preview/venv/bin/python" -m pip install -r requirements.txt
python3 scripts/demo_progress.py agibot-d1 /path/to/public-progress.json > "$preview/payload.json"
python3 scripts/build_demo.py --payload "$preview/payload.json" --output "$preview"
cp -R docs "$preview/"
"$preview/venv/bin/python" scripts/render_readme.py "$preview/README.md" "$preview/README.html"
```

Read `payload.json` to review exactly what will be sent to the public repo, then open `README.html`. The first link in `links` appears on the home page. All links appear on the project page.

## Connect `agibotD1_exe`

1. Put this demo workspace on the public GitHub repository's default branch so the receiving workflow is available. The demo workflow commits generated files using its `GITHUB_TOKEN`. The branch rules must allow that workflow to push for automatic publication.
2. In the GitHub repository for `../agibotD1_exe`, set these Actions variables and secret. The first source ID is already registered in `config/sources.json`.

   | Kind | Name | Value |
   | --- | --- | --- |
   | Variable | `DEMO_SOURCE_ID` | `agibot-d1` |
   | Variable | `DEMO_REPOSITORY` | The public demo's `owner/repository` |
   | Secret | `DEMO_DISPATCH_TOKEN` | Fine-grained token scoped to the public demo repository with Contents write permission |

3. From the demo workspace, copy the workflow template and validator into the source repository. Add the reviewed `public-progress.json` at the source repository root.

   ```bash
   mkdir -p ../agibotD1_exe/.github/workflows ../agibotD1_exe/scripts
   cp docs/source-workflow.yml ../agibotD1_exe/.github/workflows/publish-demo-progress.yml
   cp scripts/demo_progress.py ../agibotD1_exe/scripts/demo_progress.py
   ```

4. Merging a progress-file change to the source default branch sends the update. Use `revision: 1` for the first snapshot and increase it whenever the public content changes. For a retry, run **Send public demo progress** from the source default branch with **publish** selected. Leave it unchecked to download the exact payload from the source run for review.

The status values are `planned`, `in-progress`, `blocked`, and `done`. Use `YYYY-MM-DD` dates and public HTTPS links. Everything in the validated progress file, plus the source ID, is sent to the demo repository.

## Add another source repository

Add a unique ID and public name to `config/sources.json` on the demo's default branch. Install the same workflow and validator in the new source, then use its registered ID as `DEMO_SOURCE_ID`. The demo keeps that source's snapshot and page under `projects/<source-id>/` and adds its row to the shared README.
