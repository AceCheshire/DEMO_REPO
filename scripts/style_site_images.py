"""Create glass-panel diagram variants in the Pages artifact, keeping source SVGs intact."""

import argparse
from pathlib import Path
import re
import xml.etree.ElementTree as ET


SVG = "{http://www.w3.org/2000/svg}"
IMAGE_NAMES = tuple(
    f"{name}{language}.svg"
    for name in ("milestone", "agibot-d1-sim", "responsibility-division")
    for language in ("", ".zh-CN")
) + ("meeting-2026-12-07-overview.svg", "meeting-2026-12-07-stairs.svg")
COLORS = {
    "#101d36": "surface", "#10182b": "surface",
    "#eef4ff": "text", "#e1ebfb": "text", "#bacbe4": "muted",
    "#56e4c7": "teal", "#86b5ff": "blue", "#c7adff": "gold", "#ff9d7e": "coral",
    "#334461": "rule", "#2e425f": "rule", "#243752": "grid",
    "#14243e": "inset", "#0f1d33": "cutout", "#213454": "stairs",
}
THEME = """
    :root {
      color-scheme: light dark;
      --diagram-surface: #e8f1e9; --diagram-text: #173f3b; --diagram-muted: #45665e;
      --diagram-teal: #176e61; --diagram-blue: #497d91; --diagram-gold: #98702f;
      --diagram-coral: #b95c44; --diagram-rule: #2b645c38; --diagram-grid: #4b7b6722;
      --diagram-inset: #dae8dfb3; --diagram-cutout: #e8f1e9; --diagram-stairs: #cadfd2;
    }
    @media (prefers-color-scheme: dark) {
      :root {
        --diagram-surface: #1b312c; --diagram-text: #e8f4ed; --diagram-muted: #b2cbc0;
        --diagram-teal: #88d9bc; --diagram-blue: #92c7d0; --diagram-gold: #d9bc7b;
        --diagram-coral: #eda88d; --diagram-rule: #b8d6c638; --diagram-grid: #a4c9b51c;
        --diagram-inset: #172f2dcc; --diagram-cutout: #17302c; --diagram-stairs: #24453d;
      }
    }
"""


def style_site_images(source, destination):
    if source.resolve() == destination.resolve():
        raise ValueError("Pages variants must be written separately from repository images.")
    destination.mkdir(parents=True, exist_ok=True)
    ET.register_namespace("", "http://www.w3.org/2000/svg")
    for name in IMAGE_NAMES:
        original = (source / name).read_text(encoding="utf-8")
        themed = re.sub(
            r"#[0-9a-fA-F]{6}\b",
            lambda match: f"var(--diagram-{COLORS[match[0].lower()]})"
            if match[0].lower() in COLORS else match[0],
            original,
        )
        image = ET.fromstring(themed)
        style = image.find(f"{SVG}style")
        if style is None:
            raise ValueError(f"Missing diagram stylesheet: {name}")
        style.text = THEME + (style.text or "")
        # The shared panel supplies the background; keep the diagram unframed.
        background = image.find(f"{SVG}rect")
        if background is not None and background.get("fill") == "url(#background)":
            background.set("fill", "none")
            background.set("stroke", "none")
        (destination / name).write_text(ET.tostring(image, encoding="unicode") + "\n", encoding="utf-8")
    return len(IMAGE_NAMES)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        count = style_site_images(args.source, args.destination)
    except ValueError as error:
        parser.error(str(error))
    print(f"Styled {count} Pages diagrams; repository images preserved.")


if __name__ == "__main__":
    main()
