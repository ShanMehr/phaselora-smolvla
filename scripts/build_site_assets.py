"""Generate the static GitHub Pages metrics data and SVG chart from eval JSON."""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "video_outputs/eval_info_lora16_spatial.json"
DOCS = ROOT / "docs"


def main():
    if shutil.which("ffmpeg") is None:
        sys.exit("ffmpeg is required to generate browser-compatible WebM clips; install ffmpeg and rerun this script")
    source = json.loads(SOURCE.read_text())
    overall = source["overall"]
    data = {
        "suite": "LIBERO Spatial",
        "episodes": overall["n_episodes"],
        "successes": overall["n_success"],
        "success_rate": overall["pc_success"],
        "ci95": overall["pc_success_ci95"],
        "tasks": [
            {
                "id": task["task_id"],
                "episodes": task["n_episodes"],
                "successes": task["n_success"],
                "rate": task["pc_success"],
                "ci95": task["pc_success_ci95"],
            }
            for task in source["per_task"]
        ],
        "run": {
            "model": source["evaluation_config"]["model_id"],
            "checkpoint": source["evaluation_config"]["checkpoint"].split("/")[-1],
            "device": source["evaluation_config"]["device"],
            "seed_start": source["evaluation_config"]["start_seed"],
        },
    }
    (DOCS / "data").mkdir(parents=True, exist_ok=True)
    (DOCS / "assets").mkdir(parents=True, exist_ok=True)
    (DOCS / "videos").mkdir(parents=True, exist_ok=True)
    (DOCS / "data/results.json").write_text(json.dumps(data, indent=2) + "\n")

    # Keep Pages' static site self-contained by copying the submitted clips into docs.
    videos = []
    source_videos = ROOT / "video_outputs/videos"
    site_videos = DOCS / "videos"
    for source_video in sorted(source_videos.glob("libero_spatial_*/eval_episode_*.mp4")):
        match = re.fullmatch(r"libero_spatial_(\d+)/eval_episode_(\d+)\.mp4", source_video.relative_to(source_videos).as_posix())
        if match is None:
            continue
        task_id, episode = map(int, match.groups())
        task_data = next((task for task in source["per_task"] if task["task_id"] == task_id), None)
        episode_data = next(
            (
                item
                for item in (task_data or {}).get("metrics", {}).get("per_episode", [])
                if item["episode_ix"] == episode
            ),
            {},
        )
        relative_video = source_video.relative_to(source_videos)
        destination = site_videos / relative_video
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_video, destination)
        # Firefox builds without an H.264 system decoder cannot play the source
        # MP4. Publish a WebM alternative so the browser can select a supported
        # codec, while retaining the original MP4 for Safari and other clients.
        webm_destination = destination.with_suffix(".webm")
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", str(source_video), "-an",
                "-c:v", "libvpx-vp9", "-deadline", "realtime", "-cpu-used", "8",
                "-crf", "32", "-b:v", "0",
                str(webm_destination),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        videos.append(
            {
                "sources": [
                    {"src": f"./videos/{relative_video.with_suffix('.webm').as_posix()}", "type": "video/webm"},
                    {"src": f"./videos/{relative_video.as_posix()}", "type": "video/mp4"},
                ],
                "title": f"Task {task_id} · Episode {episode}",
                "task_id": task_id,
                "episode": episode,
                "seed": episode_data.get("seed"),
                "success": episode_data.get("success"),
            }
        )
    (DOCS / "data/videos.json").write_text(json.dumps(videos, indent=2) + "\n")

    width, height = 1040, 380
    left, right, top, bottom = 64, 18, 25, 48
    plot_width = width - left - right
    plot_height = height - top - bottom

    def y(value):
        return top + plot_height * (1 - value / 100)

    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">',
        "<title id=\"title\">LIBERO Spatial PhaseLoRA success rate per task</title>",
        '<desc id="desc">Success rates across ten LIBERO Spatial tasks. Overall success was 63 percent.</desc>',
        "<style>text{font-family:Arial,sans-serif;fill:#70807d}.axis{font-size:12px}.label{font-size:12px}.value{font-size:12px;font-weight:700;fill:#263c38}.grid{stroke:#e9ede8;stroke-width:1}.ci{stroke:#284d42;stroke-width:2}</style>",
    ]
    for tick in (0, 20, 40, 60, 80, 100):
        y_tick = y(tick)
        svg.append(
            f'<line class="grid" x1="{left}" x2="{width-right}" y1="{y_tick:.1f}" y2="{y_tick:.1f}"/>'
            f'<text class="axis" x="{left-12}" y="{y_tick+4:.1f}" text-anchor="end">{tick}%</text>'
        )
    overall_y = y(data["success_rate"])
    svg.append(
        f'<line x1="{left}" x2="{width-right}" y1="{overall_y:.1f}" y2="{overall_y:.1f}" stroke="#e58f67" stroke-width="2" stroke-dasharray="6 5"/>'
        f'<text x="{width-right-3}" y="{overall_y-7:.1f}" text-anchor="end" font-size="11" fill="#b66847">overall {data["success_rate"]:.0f}%</text>'
    )
    slot = plot_width / len(data["tasks"])
    bar_width = slot * 0.49
    for index, task in enumerate(data["tasks"]):
        x = left + index * slot + (slot - bar_width) / 2
        top_y = y(task["rate"])
        bar_height = top + plot_height - top_y
        lo, hi = task["ci95"]
        center = x + bar_width / 2
        color = "#4d8b75" if task["rate"] >= data["success_rate"] else "#92b8a1"
        svg.append(
            f'<rect x="{x:.1f}" y="{top_y:.1f}" width="{bar_width:.1f}" height="{bar_height:.1f}" rx="3" fill="{color}"/>'
            f'<line class="ci" x1="{center:.1f}" x2="{center:.1f}" y1="{y(hi):.1f}" y2="{y(lo):.1f}"/>'
            f'<line class="ci" x1="{center-5:.1f}" x2="{center+5:.1f}" y1="{y(hi):.1f}" y2="{y(hi):.1f}"/>'
            f'<line class="ci" x1="{center-5:.1f}" x2="{center+5:.1f}" y1="{y(lo):.1f}" y2="{y(lo):.1f}"/>'
            f'<text class="value" x="{center:.1f}" y="{top_y-10:.1f}" text-anchor="middle">{task["rate"]:.0f}%</text>'
            f'<text class="label" x="{center:.1f}" y="{height-17}" text-anchor="middle">{task["id"]}</text>'
        )
    svg.append(f'<text class="axis" x="14" y="18">SUCCESS</text></svg>')
    (DOCS / "assets/task-success.svg").write_text("".join(svg) + "\n")


if __name__ == "__main__":
    main()
