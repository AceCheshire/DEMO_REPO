"""Draw the example route and current milestone counts as a standalone SVG."""

from collections import Counter
from functools import partial

from report_language import ENGLISH, label


MILESTONE_STYLES = {
    "done": ("Complete", "#56e4c7"),
    "in-progress": ("In progress", "#86b5ff"),
    "planned": ("Planned", "#c7adff"),
    "blocked": ("Blocked", "#ff9d7e"),
}


def milestone_figure(records, language=ENGLISH):
    translate = partial(label, language)
    counts = Counter(
        milestone["status"]
        for progress in records.values()
        for milestone in progress["milestones"]
    )
    total = counts.total()
    complete = counts["done"]
    legend = []
    bar = []
    offset = 558
    for index, (status, (caption, color)) in enumerate(MILESTONE_STYLES.items()):
        x = 558 + (index % 2) * 200
        y = 272 + (index // 2) * 37
        count = counts[status]
        legend.append(
            f'<circle cx="{x + 6}" cy="{y - 5}" r="6" fill="{color}"/>'
            f'<text x="{x + 22}" y="{y}" class="legend">{count} {translate(caption)}</text>'
        )
        if count:
            width = count * 388 / total
            bar.append(f'<rect x="{offset:.3f}" y="215" width="{width:.3f}" height="12" fill="{color}"/>')
            offset += width

    segments = "\n      ".join(bar)
    labels = "\n      ".join(legend)
    description = translate(
        "A schematic of the Agibot-D1 three-waypoint example and a breakdown of public milestones. "
        "{done} of {total} are marked complete."
    ).format(done=complete, total=total)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="362" viewBox="0 0 1000 362" role="img" aria-labelledby="title desc" xml:lang="{language}">
  <title id="title">{translate('Example walking route and research milestones')}</title>
  <desc id="desc">{description}</desc>
  <defs>
    <linearGradient id="background" x2="1" y2="1" gradientUnits="objectBoundingBox">
      <stop stop-color="#101d36"/>
      <stop offset="1" stop-color="#10182b"/>
    </linearGradient>
    <linearGradient id="route" x1="103" y1="247" x2="373" y2="99" gradientUnits="userSpaceOnUse">
      <stop stop-color="#56e4c7"/>
      <stop offset=".53" stop-color="#86b5ff"/>
      <stop offset="1" stop-color="#c7adff"/>
    </linearGradient>
    <pattern id="grid" width="24" height="24" patternUnits="userSpaceOnUse">
      <path d="M24 0H0V24" fill="none" stroke="#243752" stroke-width="1"/>
    </pattern>
    <clipPath id="bar"><rect x="558" y="215" width="388" height="12" rx="6"/></clipPath>
  </defs>
  <style>
    text {{ font-family: system-ui, -apple-system, "Noto Sans CJK SC", sans-serif; fill: #eef4ff; }}
    .heading {{ font-size: 24px; font-weight: 650; }}
    .label {{ font-size: 16px; font-weight: 600; }}
    .caption {{ font-size: 17px; fill: #bacbe4; }}
    .legend {{ font-size: 17px; fill: #e1ebfb; }}
    .count {{ font-size: 70px; font-weight: 700; letter-spacing: -3px; }}
  </style>
  <rect x="1" y="1" width="998" height="360" rx="22" fill="url(#background)" stroke="#334461" stroke-width="2"/>
  <path d="M509 32v298" stroke="#334461"/>
  <g>
    <text x="40" y="53" class="heading">{translate('Example walking route')}</text>
    <rect x="40" y="76" width="425" height="210" rx="14" fill="#14243e" stroke="#2e425f"/>
    <rect x="41" y="77" width="423" height="208" rx="13" fill="url(#grid)"/>
    <path d="M103 244H347Q363 244 363 228V119" fill="none" stroke="url(#route)" stroke-width="9" stroke-linecap="round"/>
    <path d="m228 236 8 8-8 8m127-73 8-8 8 8" fill="none" stroke="#0f1d33" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>
    <circle cx="103" cy="244" r="11" fill="#56e4c7" stroke="#14243e" stroke-width="4"/>
    <circle cx="363" cy="244" r="11" fill="#86b5ff" stroke="#14243e" stroke-width="4"/>
    <circle cx="363" cy="119" r="11" fill="#c7adff" stroke="#14243e" stroke-width="4"/>
    <text x="82" y="220" class="label">{translate('Start')}</text>
    <text x="324" y="273" class="label">{translate('Waypoint 2')}</text>
    <text x="249" y="125" class="label">{translate('Waypoint 3')}</text>
    <text x="40" y="323" class="caption">{translate('Three-waypoint ROS 2 example')}</text>
  </g>
  <g>
    <text x="558" y="53" class="heading">{translate('Milestone status')}</text>
    <text x="558" y="152" class="count">{complete} / {total}</text>
    <text x="558" y="187" class="caption">{translate('Complete across registered projects')}</text>
    <rect x="558" y="215" width="388" height="12" rx="6" fill="#334461"/>
    <g clip-path="url(#bar)">
      {segments}
    </g>
    <g>
      {labels}
    </g>
  </g>
</svg>
'''
