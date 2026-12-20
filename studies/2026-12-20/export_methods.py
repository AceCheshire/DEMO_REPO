"""Copy the archived method examples into their original per-task directories."""

import argparse
from pathlib import Path
import shutil


ROOT = Path(__file__).resolve().parent


def export_methods(destination):
    # The simulator chooses the task by folder name, and each branch imports its own
    # local modules. Restore that layout in a fresh directory without editing the archive.
    destination = destination.resolve()
    if destination.is_relative_to(ROOT):
        raise ValueError("Choose a new directory outside the study.")
    destination.mkdir()

    def copy(source, target):
        path = destination / target
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / source, path)

    for stage in ("standup", "climb"):
        for task in ("stair", "stair_prep"):
            for name in ("d1_stairs.py", "show_d1.sh"):
                copy(f"{stage}/stair/{name}", f"{stage}/{task}/{name}")
            copy("standup/stair/stair_assets.py", f"{stage}/{task}/stair_assets.py")
    for name in ("climb/relay.py", "climb/train.sh", "climb/stair_prep/prep_gait.py"):
        copy(name, name)

    for path in (ROOT / "branch").glob("*/method/*.py"):
        copy(path, path.relative_to(ROOT))
    for study in ("balance", "basket-bottle"):
        copy("branch/shared/learning.py", f"branch/{study}/method/learning.py")
    for study in ("midway-recovery", "load-info-sufficiency"):
        for name in ("bottle.py", "landing.py", "stone.py"):
            copy(f"branch/shared/{name}", f"branch/{study}/method/{name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="New directory for the method files")
    try:
        export_methods(parser.parse_args().destination)
    except (OSError, ValueError) as error:
        parser.error(str(error))
