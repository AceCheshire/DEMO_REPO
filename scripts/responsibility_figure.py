"""Draw the branching workstreams beside a short overview of the team roles."""

from html import escape

from report_language import CHINESE


FIGURE_TEXT = {
    "en": (
        "Research responsibilities",
        "Tianle",
        "Simulator benchmark and hardware experiments",
        "Yafei and Baixiang",
        "Multi-robot stair-climbing strategy and benchmark",
    ),
    CHINESE: (
        "研究分工",
        "Tianle",
        "搭建仿真基准，牵头真机实验",
        "Yafei 和 Baixiang",
        "设计多机器人爬楼策略，搭建测试环境",
    ),
}


def responsibility_asset(source_id, language):
    suffix = ".zh-CN" if language == CHINESE else ""
    return f"assets/{source_id}-responsibilities{suffix}.svg"


def responsibility_figure(language):
    title, first_name, first_role, second_name, second_role = map(escape, FIGURE_TEXT[language])
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="224" viewBox="0 0 1000 224" role="img" aria-labelledby="title desc" xml:lang="{language}">
  <title id="title">{title}</title>
  <desc id="desc">{first_name}. {first_role}. {second_name}. {second_role}.</desc>
  <defs>
    <linearGradient id="background" x2="1" y2="1">
      <stop stop-color="#101d36"/>
      <stop offset="1" stop-color="#10182b"/>
    </linearGradient>
  </defs>
  <style>
    text {{ font-family: system-ui, -apple-system, "Noto Sans CJK SC", sans-serif; }}
    .title {{ font-size: 23px; font-weight: 650; fill: #eef4ff; }}
    .name {{ font-size: 17px; font-weight: 650; fill: #eef4ff; }}
    .role {{ font-size: 15px; fill: #bacbe4; }}
  </style>
  <rect x="1" y="1" width="998" height="222" rx="22" fill="url(#background)" stroke="#334461" stroke-width="2"/>
  <path d="M499 29v166" stroke="#334461"/>
  <g fill="none" stroke-width="6" stroke-linecap="round" stroke-linejoin="round">
    <path d="M62 112H146M369 112H446" stroke="#86b5ff"/>
    <path d="M146 112C189 112 191 63 239 63H275C323 63 326 112 369 112" stroke="#56e4c7"/>
    <path d="M146 112C189 112 191 161 239 161H275C323 161 326 112 369 112" stroke="#c7adff"/>
  </g>
  <g stroke="#14243e" stroke-width="4">
    <circle cx="62" cy="112" r="9" fill="#86b5ff"/>
    <circle cx="146" cy="112" r="10" fill="#86b5ff"/>
    <circle cx="257" cy="63" r="10" fill="#56e4c7"/>
    <circle cx="257" cy="161" r="10" fill="#c7adff"/>
    <circle cx="369" cy="112" r="10" fill="#86b5ff"/>
    <circle cx="446" cy="112" r="9" fill="#86b5ff"/>
  </g>
  <text x="534" y="57" class="title">{title}</text>
  <circle cx="541" cy="88" r="6" fill="#56e4c7"/>
  <text x="558" y="95" class="name">{first_name}</text>
  <text x="558" y="120" class="role">{first_role}</text>
  <circle cx="541" cy="151" r="6" fill="#c7adff"/>
  <text x="558" y="158" class="name">{second_name}</text>
  <text x="558" y="183" class="role">{second_role}</text>
</svg>
'''
