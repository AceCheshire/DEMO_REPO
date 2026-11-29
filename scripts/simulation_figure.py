"""Draw the stair prototype's training and evaluation conditions."""

from html import escape

from report_language import CHINESE, ENGLISH


FIGURE_TEXT = {
    ENGLISH: (
        "Simulated evaluation stairs",
        "8 risers · 16 cm rise · 28 cm tread · 1.12 m wide",
        "Prototype training",
        "PPO iterations per run",
        "Simulated backpack",
        "128 GPU environments in the follow-up sweep",
    ),
    CHINESE: (
        "仿真评估楼梯",
        "共 8 级 · 台阶高 16 厘米 · 踏面深 28 厘米 · 梯段宽 1.12 米",
        "原型训练",
        "每轮 PPO 迭代次数",
        "仿真背包",
        "后续试验使用 128 个 GPU 并行环境",
    ),
}


def simulation_asset(language):
    suffix = ".zh-CN" if language == CHINESE else ""
    return f"assets/agibot-d1-sim{suffix}.svg"


def simulation_figure(language):
    stair_title, geometry, training_title, iterations, payload, environments = map(escape, FIGURE_TEXT[language])
    stairs = "M56 210H145v-14h30v-14h30v-14h30v-14h30v-14h30v-14h30v-14h30v-14h105"
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="280" viewBox="0 0 1000 280" role="img" aria-labelledby="title desc" xml:lang="{language}">
  <title id="title">{stair_title}</title>
  <desc id="desc">{geometry}. Isaac Sim 6.2 · PhysX. 1,000 · {iterations}. 5 kg · {payload}. {environments}.</desc>
  <defs>
    <linearGradient id="background" x2="1" y2="1">
      <stop stop-color="#101d36"/>
      <stop offset="1" stop-color="#10182b"/>
    </linearGradient>
    <linearGradient id="stairs" x2="1" y2="0" gradientUnits="objectBoundingBox">
      <stop stop-color="#56e4c7"/>
      <stop offset="1" stop-color="#86b5ff"/>
    </linearGradient>
  </defs>
  <style>
    text {{ font-family: system-ui, -apple-system, "Noto Sans CJK SC", sans-serif; fill: #eef4ff; }}
    .heading {{ font-size: 23px; font-weight: 650; }}
    .caption {{ font-size: 16px; fill: #bacbe4; }}
    .metric {{ font-size: 48px; font-weight: 700; }}
  </style>
  <rect x="1" y="1" width="998" height="278" rx="22" fill="url(#background)" stroke="#334461" stroke-width="2"/>
  <path d="M506 29v222M546 211h403" stroke="#334461"/>
  <path d="{stairs}V229H56z" fill="#213454"/>
  <path d="{stairs}" fill="none" stroke="url(#stairs)" stroke-width="4" stroke-linejoin="round" stroke-linecap="round"/>
  <text x="50" y="54" class="heading">{stair_title}</text>
  <text x="50" y="253" class="caption">{geometry}</text>
  <text x="546" y="54" class="heading">{training_title}</text>
  <text x="546" y="83" class="caption">Isaac Sim 6.2 · PhysX</text>
  <text x="546" y="155" class="metric" style="fill:#56e4c7">1,000</text>
  <text x="546" y="181" class="caption">{iterations}</text>
  <text x="790" y="155" class="metric" style="fill:#c7adff">5 kg</text>
  <text x="790" y="181" class="caption">{payload}</text>
  <text x="546" y="246" class="caption">{environments}</text>
</svg>
'''
