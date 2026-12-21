(() => {
  "use strict";
  const root = document.documentElement;
  const zh = root.lang === "zh-CN";
  const tr = (en, cn) => zh ? cn : en;
  const mast = document.querySelector(".mast");
  const menu = document.getElementById("report-language");
  const strip = mast.querySelector(".dates");
  const preview = mast.querySelector(".log-popover");
  // A backdrop filter inside the glass frame cannot sample the article behind it.
  document.body.append(preview);
  const rows = mast.querySelectorAll(".dates, .study-nav");
  const label = preview.querySelector("b");
  const article = document.querySelector(".report-card");
  let active = null;
  let hideTimer;

  // The popover is a sibling of the scrolling strip so that it can extend below the bar.
  function position() {
    if (!active) return;
    const box = active.getBoundingClientRect();
    const frame = mast.getBoundingClientRect();
    const x = Math.max(frame.left + 8, Math.min(box.left, frame.right - preview.offsetWidth - 8));
    preview.style.left = x + "px";
    const belowNav = frame.bottom + 6;
    preview.style.top = belowNav + "px";
    preview.style.setProperty("--log-anchor", (box.left + box.width / 2 - x) + "px");
    const paper = article.getBoundingClientRect();
    const top = belowNav - paper.top;
    article.style.setProperty("--left", x - paper.left + "px");
    article.style.setProperty("--right", x + preview.offsetWidth - paper.left + "px");
    article.style.setProperty("--top", top + "px");
    article.style.setProperty("--bottom", top + preview.offsetHeight + "px");
    article.classList.add("under-log");
  }
  function close() {
    clearTimeout(hideTimer);
    preview.hidden = true;
    article.classList.remove("under-log");
    active = null;
  }
  function deferClose() {
    clearTimeout(hideTimer);
    hideTimer = setTimeout(close, 125);
  }
  function show(tab) {
    if (menu.open) return;
    const description = document.getElementById(tab.getAttribute("aria-describedby"));
    clearTimeout(hideTimer);
    active = tab;
    label.textContent = tr("Research log", "研究日志") + "  /  " + tab.textContent;
    preview.querySelector("div").replaceChildren(...Array.from(description.children, n => n.cloneNode(true)));
    preview.hidden = false;
    position();
  }
  for (const tab of strip.querySelectorAll("a")) {
    tab.addEventListener("pointerenter", event => {
      if (event.pointerType === "mouse" || event.pointerType === "pen") show(tab);
    });
    tab.addEventListener("pointerleave", deferClose);
    tab.addEventListener("focus", () => {
      if (tab.matches(":focus-visible")) show(tab);
    });
    tab.addEventListener("blur", close);
    tab.addEventListener("click", close);
  }
  preview.addEventListener("pointerenter", () => clearTimeout(hideTimer));
  preview.addEventListener("pointerleave", deferClose);
  function stripEdges(row) {
    row.classList.toggle("fade-start", row.scrollLeft > 2);
    row.classList.toggle("fade-end", row.scrollWidth - row.scrollLeft - row.clientWidth > 2);
  }
  for (const row of rows) {
    row.addEventListener("scroll", () => stripEdges(row), {passive: true});
  }
  strip.addEventListener("scroll", () => {
    if (active && active === document.activeElement) position();
    else close();
  }, {passive: true});
  menu.addEventListener("toggle", close);
  document.addEventListener("keydown", event => {
    if (event.key === "Escape") {
      close();
      if (menu.open) {
        menu.open = false;
        menu.querySelector("summary").focus();
      }
    }
  });
  for (const name of ["pointerdown", "focusin"]) {
    document.addEventListener(name, event => {
      if (!menu.contains(event.target)) menu.open = false;
      if (!mast.contains(event.target) && !preview.contains(event.target)) close();
    });
  }

  let previousWidth;
  function measure() {
    root.style.setProperty("--mast-height", mast.offsetHeight + "px");
    for (const row of rows) {
      // Keep the selected date and study visible on entry and after a change in width.
      if (mast.offsetWidth !== previousWidth && row.scrollWidth > row.clientWidth) {
        const current = row.querySelector('[aria-current="page"]');
        if (current) {
          row.scrollLeft += current.getBoundingClientRect().left - row.getBoundingClientRect().left
            - (row.clientWidth - current.offsetWidth) / 2;
        }
      }
      stripEdges(row);
    }
    previousWidth = mast.offsetWidth;
    position();
  }
  measure();
  if ("ResizeObserver" in window) new ResizeObserver(measure).observe(mast);
  window.addEventListener("resize", measure, {passive: true});
  window.addEventListener("scroll", position, {passive: true});

  // The English and Chinese versions share section IDs, including those in the interactive studies.
  function keepSection() {
    const recording = strip.querySelector("[data-footage]");
    if (recording && ["#simulation-footage", "#" + encodeURIComponent("仿真录像")].includes(location.hash)) {
      location.replace(recording.href + "#simulation-footage");
      return;
    }
    for (const link of menu.querySelectorAll("a")) link.hash = location.hash;
  }
  keepSection();
  window.addEventListener("hashchange", keepSection);

  const jump = document.getElementById("jump");
  if (jump && !jump.querySelector("[data-e]")) {
    const toc = Array.from(document.querySelectorAll(".toc [data-to]"));
    const sections = toc.map(a => document.getElementById(a.dataset.to));
    function highlight() {
      const bottom = window.innerHeight + scrollY >= root.scrollHeight - 4;
      let selected = sections[0];
      for (const section of sections) {
        if (bottom || section.getBoundingClientRect().top <= mast.offsetHeight + 40) selected = section;
      }
      if (selected && document.activeElement !== jump) jump.value = selected.id;
      for (const link of toc) link.setAttribute("aria-current", String(link.dataset.to === selected?.id));
    }
    jump.addEventListener("change", () => { location.hash = jump.value; });
    window.addEventListener("scroll", highlight, {passive: true});
    highlight();
  }

  for (const box of document.querySelectorAll("[data-check][data-values]")) {
    const data = JSON.parse(box.dataset.values);
    const controls = Array.from(box.querySelectorAll("input,select"));
    const result = box.querySelector(".result");
    const numbers = box.querySelectorAll("output");
    function update() {
      const [value, angle] = controls.map(c => Number(c.value));
      numbers.forEach((output, i) => { output.value = controls[i].value; });
      switch (box.dataset.check) {
        case "route": {
          const arrived = value <= .08;
          const forward = !arrived && Math.abs(angle) < .30 ? Math.max(.06, Math.min(.25, value - .08)) : 0;
          const turn = !arrived && Math.abs(angle) > .04 ? Math.max(-.5, Math.min(.5, angle)) : 0;
          const state = arrived ? tr("Arrived", "已到达") : forward ? tr("Advance", "前进") : tr("Turn", "原地转向");
          result.textContent = `${state}   ·   ${forward.toFixed(2)} m/s   ·   ${turn.toFixed(2)} rad/s`;
          break;
        }
        case "flight": {
          const row = data[value];
          result.textContent = row.completed + "/" + row.attempts + tr(" ascents", " 次登顶")
            + "   ·   " + tr("Front load share ", "前足受力占比 ") + row.front_force_share_pct + "%";
          break;
        }
        case "policy": {
          const index = data.findIndex(d => Number(d.last_index) >= value);
          const name = zh ? ["机身角速度", "重力方向", "期望运动", "关节角度差", "关节角速度", "上一次动作"][index]
            : data[index].quantity.replaceAll("_", " ");
          result.textContent = name + "   ·   " + data[index].first_index + "–" + data[index].last_index
            + "   ·   × " + data[index].scale;
          break;
        }
      }
    }
    controls.forEach(control => control.addEventListener("input", update));
    update();
    box.hidden = false;
  }
})();
