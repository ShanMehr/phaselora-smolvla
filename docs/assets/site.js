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
    if (!Array.isArray(videos) || videos.length === 0) return;
    const screen = document.querySelector(".reel-screen");
    if (!screen) return;
    screen.classList.add("has-videos");
    screen.replaceChildren();
    const grid = document.createElement("div");
    grid.className = "video-grid";
    for (const clip of videos) {
      const card = document.createElement("article");
      card.className = "video-card";
      const video = document.createElement("video");
      video.controls = true;
      video.preload = "metadata";
      video.playsInline = true;
      video.src = clip.src;
      video.setAttribute("aria-label", clip.title || `LIBERO task ${clip.task_id} episode ${clip.episode}`);
      const title = document.createElement("h3");
      title.textContent = clip.title || `Task ${clip.task_id} · Episode ${clip.episode}`;
      const detail = document.createElement("p");
      detail.textContent = `${clip.success ? "Success" : "Unsuccessful"}${clip.seed === undefined ? "" : ` · Seed ${clip.seed}`}`;
      card.append(video, title, detail);
      grid.append(card);
    }
    screen.append(grid);
  } catch (_) {
    // Keep the explanatory media-empty state if the optional manifest is unavailable.
  }
}

loadResults();
loadVideos();
