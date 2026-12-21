(() => {
  "use strict";
  const zh = document.documentElement.lang === "zh-CN";
  const tr = (en, cn) => zh ? cn : en;

  for (const box of document.querySelectorAll(".trial-plot")) {
    const data = JSON.parse(box.querySelector('script[type="application/json"]').textContent);
    const control = name => box.querySelector('[name="' + name + '"]');
    const pose = box.dataset.plot === "posture";
    const route = box.dataset.plot === "routes";
    const total = route ? 1024 : 512;

    function showPostures() {
      const grid = data[control("gait").value + "-" + control("step").value];
      const body = box.querySelector("tbody");
      body.replaceChildren();
      grid.forEach((row, i) => {
        const line = body.insertRow();
        const heading = document.createElement("th");
        heading.scope = "row";
        heading.textContent = i * 30;
        line.append(heading);
        for (const successes of row) {
          const cell = line.insertCell();
          cell.textContent = successes;
          cell.style.setProperty("--fraction", successes / 128);
        }
      });
    }

    function recount() {
      const variant = route ? data[control("variant").value] : data;
      const strict = route && control("joints").checked;
      const ticks = Number(control("time").value);
      const cm = Number(control("cm").value);
      const unlimited = cm === Number(control("cm").max);
      const time = (ticks * .02).toFixed(2) + tr(" s", " 秒");
      const distance = unlimited ? tr("No limit", "不限距离") : cm + tr(" cm", " 厘米");
      for (const [name, formatted] of [["time", time], ["cm", distance]]) {
        const input = control(name);
        input.setAttribute("aria-valuetext", formatted);
        box.querySelector('output[for="' + input.id + '"]').value = formatted;
      }
      box.querySelectorAll("[data-time]").forEach(button => {
        const on = ticks === Number(button.dataset.time) && cm === Number(button.dataset.cm);
        button.setAttribute("aria-pressed", String(on));
      });
      box.querySelectorAll(".trial-bars > div").forEach((bar, i) => {
        let count = 0;
        for (const [requiredTime, travel, joints, starts] of variant[i]) {
          if (requiredTime <= ticks && (unlimited || travel <= cm) && (!strict || joints)) count += starts;
        }
        bar.querySelector("i").style.width = (100 * count / total) + "%";
        bar.querySelector("b").textContent = count + " · " + (100 * count / total).toFixed(1) + "%";
      });
    }

    const update = pose ? showPostures : recount;
    box.addEventListener("input", update);
    box.querySelectorAll("[data-time]").forEach(button => button.addEventListener("click", () => {
      control("time").value = button.dataset.time;
      control("cm").value = button.dataset.cm;
      update();
    }));
    update();
    box.hidden = false;
  }

  const all = Array.from(document.querySelectorAll(".replay-pair video"));
  // Show durations as the reader approaches a comparison, without fetching every film up front.
  if ("IntersectionObserver" in window) {
    const nearby = new IntersectionObserver(entries => {
      for (const {target, isIntersecting} of entries) {
        if (!isIntersecting) continue;
        if (target.preload === "none") target.preload = "metadata";
        nearby.unobserve(target);
      }
    }, {rootMargin: "300px 0px"});
    all.forEach(video => nearby.observe(video));
  }
  for (const pair of document.querySelectorAll(".replay-pair")) {
    const clips = Array.from(pair.querySelectorAll("video"));
    const actions = pair.querySelector(".actions");
    const scrubber = pair.querySelector(".clearance");
    function pauseAt(time) {
      for (const video of clips) {
        video.pause();
        if (video.readyState === 0) video.preload = "auto";
        video.currentTime = time;
      }
    }
    if (scrubber) {
      const frames = JSON.parse(scrubber.querySelector("script").textContent);
      const slider = scrubber.querySelector("input");
      // The clips begin before release. The outlines use seconds from release.
      const offset = Number(pair.dataset.seek) - frames[0][Number(slider.defaultValue)].t;
      function showFrame(seek) {
        const index = Number(slider.value);
        const time = frames[0][index].t;
        const stamp = time.toFixed(2) + tr(" s", " 秒");
        slider.setAttribute("aria-valuetext", stamp);
        scrubber.querySelector("output").value = stamp;
        pair.querySelectorAll(".clearance-frame").forEach((view, k) => {
          const frame = frames[k][index];
          for (const key of ["polygon", "outline", "foot"]) {
            view.querySelector("." + key).setAttribute("d", frame[key]);
          }
          const [mesh, hull] = view.querySelectorAll("b");
          mesh.textContent = frame.raw.toFixed(2) + " mm";
          hull.textContent = frame.hull.toFixed(2) + " mm";
          hull.classList.toggle("overlap", frame.hull < 0);
        });
        if (seek) pauseAt(offset + time);
      }
      slider.addEventListener("input", () => showFrame(true));
      actions.querySelector('[data-action="seek"]').addEventListener("click", () => {
        slider.value = slider.defaultValue;
        showFrame(false);
      });
      showFrame(false);
      scrubber.hidden = false;
    }
    actions.hidden = false;
    actions.addEventListener("click", event => {
      const action = event.target.closest("button")?.dataset.action;
      if (!action) return;
      if (action === "pause") {
        clips.forEach(video => video.pause());
        return;
      }
      all.forEach(video => video.pause());
      if (action === "seek") {
        pauseAt(Number(pair.dataset.seek));
        return;
      }
      for (const video of clips) {
        video.currentTime = 0;
        video.playbackRate = action === "slow" ? .5 : 1;
        video.play().catch(() => { video.controls = true; });
      }
    });
  }
})();
