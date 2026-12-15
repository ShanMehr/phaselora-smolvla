async function loadResults() {
  const grid = document.querySelector("#task-summary");
  if (!grid) return;
  try {
    const response = await fetch("./data/results.json");
    if (!response.ok) throw new Error("Could not load result data");
    const data = await response.json();
    grid.replaceChildren(...data.tasks.map((task) => {
      const chip = document.createElement("div");
      chip.className = "task-chip";
      chip.textContent = `TASK ${task.id}`;
      const rate = document.createElement("b");
      rate.textContent = `${task.rate}%`;
      chip.append(rate);
      chip.title = `${task.successes} successes from ${task.episodes} episodes; 95% Wilson interval ${task.ci95[0].toFixed(1)}–${task.ci95[1].toFixed(1)}%`;
      return chip;
    }));
  } catch (error) {
    grid.textContent = "Evaluation metrics are unavailable.";
  }
}

async function loadVideos() {
  try {
    const response = await fetch("./data/videos.json");
    if (!response.ok) return;
    const videos = await response.json();
    const screen = document.querySelector(".reel-screen");
    const list = document.querySelector("#video-list");
    const count = document.querySelector("#video-count");
    const filter = document.querySelector("#video-filter");
    if (!screen || !list || !count || !Array.isArray(videos)) return;
    const playable = videos.filter((clip) => Array.isArray(clip.sources) && clip.sources.length && Number.isInteger(clip.task_id) && Number.isInteger(clip.episode));
    count.textContent = `${playable.length} clips · ${new Set(playable.map((clip) => clip.task_id)).size} tasks`;
    if (!playable.length) {
      count.textContent = "No video files found in this build.";
      return;
    }

    screen.classList.add("has-videos");
    const player = document.createElement("video");
    player.className = "active-video";
    player.controls = true;
    player.preload = "metadata";
    player.playsInline = true;
    player.setAttribute("aria-label", "Selected LIBERO Spatial rollout");
    const caption = document.createElement("figcaption");
    caption.className = "active-caption";
    let activeClip = null;
    player.addEventListener("error", () => {
      caption.replaceChildren(document.createTextNode("This clip could not be loaded. The file may not be published yet, or the server may be returning an error instead of an MP4. "));
      if (activeClip) {
        const direct = document.createElement("a");
        direct.href = new URL(activeClip.sources[0].src, document.baseURI).href;
        direct.textContent = "Open or download the clip";
        direct.className = "inline-link";
        caption.append(direct);
      }
    });
    screen.replaceChildren(player, caption);

    const renderList = () => {
      const mode = filter.value;
      const shown = playable.filter((clip) => mode === "all" || (mode === "success" ? clip.success : !clip.success));
      list.replaceChildren(...shown.map((clip, index) => {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "video-choice";
        button.setAttribute("aria-pressed", "false");
        const title = document.createElement("span");
        title.textContent = `Task ${clip.task_id} · Episode ${clip.episode}`;
        const badge = document.createElement("small");
        badge.textContent = clip.success ? "SUCCESS" : "INCOMPLETE";
        badge.className = clip.success ? "badge-success" : "badge-failure";
        button.append(title, badge);
        button.addEventListener("click", () => {
          activeClip = clip;
          const sources = clip.sources.map((item) => {
            const source = document.createElement("source");
            source.src = new URL(item.src, document.baseURI).href;
            source.type = item.type;
            return source;
          });
          player.replaceChildren(...sources);
          player.load();
          caption.textContent = `${title.textContent} · Seed ${clip.seed ?? "—"} · ${clip.success ? "Successful episode" : "Unsuccessful episode"}`;
          list.querySelectorAll(".video-choice").forEach((item) => item.setAttribute("aria-pressed", "false"));
          button.setAttribute("aria-pressed", "true");
        });
        if (index === 0) button.dataset.first = "true";
        return button;
      }));
      const first = list.querySelector('[data-first="true"]');
      if (first) first.click();
      count.textContent = `${shown.length} shown · ${playable.length} clips total`;
    };
    filter.addEventListener("change", renderList);
    renderList();
  } catch (_) {
    // Keep the explanatory media-empty state if the optional manifest is unavailable.
  }
}

loadResults();
loadVideos();
